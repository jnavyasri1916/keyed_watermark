"""Download public-domain books, cut them into passages, and split the
passages into calibration and evaluation sets (Section 4.1).

Nothing in this module touches the key or the detector, so the split and the
choice of the 5 query-forgery passages are made "before seeing detector
scores" by construction.

Split design
------------
* Whole SOURCES (books) are assigned to one side: all passages from a book,
  including watermarking passages, land in the same set.
* Sources are shuffled with a recorded seed and dealt alternately to the
  calibration and evaluation sides.
* Within a side, passages are requested round-robin over that side's books so
  no single book dominates (this limits correlation between passages).
* Each passage is a run of consecutive whole sentences, preferably starting
  at a paragraph boundary; paragraph breaks are kept. Passages never overlap.

Passage extraction
------------------
* Only the text between Gutenberg's "*** START OF" and "*** END OF" markers.
* The first 3% of paragraphs (title page, contents) are skipped.
* Paragraphs that look like headings, illustrations, tables or license text are
  dropped: fewer than 60% letters, mostly upper-case, or starting with
  CHAPTER/BOOK/PART/etc.
* Gutenberg italics underscores (_word_) are removed.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .textproc import RULES_VERSION, canonicalize, normalized_words

RAW_DIR = Path("data/raw")
PASSAGES_DIR = Path("data/passages")
PASSAGES_FILE = PASSAGES_DIR / "passages.jsonl"
MANIFEST_FILE = PASSAGES_DIR / "manifest.json"

LENGTH_GROUPS = {"short": (30, 99), "medium": (100, 199), "long": (200, 400)}
WATERMARK_RANGE = (100, 200)

# per side: unmarked passages per length group, watermark passages
PLAN = {
    "calibration": {"unmarked_per_group": 50, "watermark": 5},
    "evaluation": {"unmarked_per_group": 50, "watermark": 10},
}
QUERY_FORGERY_COUNT = 5

_HEADING_RE = re.compile(
    r"^(chapter|book|part|volume|section|letter|stave|act|scene|contents|preface|"
    r"introduction|footnote|transcriber|illustration|\[illustration|appendix)\b",
    re.I,
)
_SENT_RE = re.compile(r"(?<=[.!?])[\"'”’)\]]*\s+(?=[\"'“‘(\[]?[A-Z])")


# --------------------------------------------------------------- download
def download_sources(sources_cfg: dict, raw_dir: Path = RAW_DIR, delay_s: float = 2.0) -> list[dict]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for book in sources_cfg["books"]:
        dest = raw_dir / f"{book['id']}.txt"
        url = sources_cfg["url_template"].format(id=book["id"])
        if not dest.exists():
            req = urllib.request.Request(url, headers={"User-Agent": "course-project-watermark/1.0"})
            print(f"downloading {book['id']} {book['title']} ...", flush=True)
            with urllib.request.urlopen(req, timeout=60) as r:
                dest.write_bytes(r.read())
            time.sleep(delay_s)  # be polite to Project Gutenberg
        out.append({"id": book["id"], "file": str(dest), "url": url,
                    "sha256": hashlib.sha256(dest.read_bytes()).hexdigest()})
    (raw_dir / "download_manifest.json").write_text(json.dumps(out, indent=2))
    return out


# --------------------------------------------------------------- extraction
def strip_gutenberg(raw: str) -> str:
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    start = re.search(r"^\*\*\* ?START OF.*$", raw, re.M | re.I)
    end = re.search(r"^\*\*\* ?END OF.*$", raw, re.M | re.I)
    return raw[start.end() if start else 0: end.start() if end else len(raw)]


def _is_prose(par: str) -> bool:
    letters = sum(ch.isalpha() for ch in par)
    if not par or letters / len(par) < 0.6:
        return False
    alpha = [ch for ch in par if ch.isalpha()]
    if sum(ch.isupper() for ch in alpha) / len(alpha) > 0.5:
        return False
    if _HEADING_RE.match(par) or "gutenberg" in par.lower():
        return False
    return True


def paragraphs(raw: str) -> list[str]:
    body = strip_gutenberg(raw)
    pars = []
    for block in re.split(r"\n\s*\n", body):
        par = re.sub(r"\s+", " ", block.replace("_", "")).strip()
        pars.append(par)
    skip = max(1, int(len(pars) * 0.03))
    return [p for p in pars[skip:] if _is_prose(p)]


def sentences(par: str) -> list[str]:
    return [s.strip() for s in _SENT_RE.split(par) if s.strip()]


@dataclass
class SourceText:
    meta: dict
    sents: list[tuple[int, str, int]]   # (paragraph index, sentence, word count)
    used: list[bool]                    # sentence already consumed?
    starts: list[int]                   # candidate start sentences, in try order
    cursor: int = 0


def make_source(meta: dict, pars: list[str], seed) -> SourceText:
    sents = [(pi, s, len(normalized_words(s))) for pi, par in enumerate(pars) for s in sentences(par)]
    rnd = random.Random(seed)
    para_starts = [i for i, x in enumerate(sents) if i == 0 or sents[i - 1][0] != x[0]]
    ps = set(para_starts)
    others = [i for i in range(len(sents)) if i not in ps]
    rnd.shuffle(para_starts)
    rnd.shuffle(others)
    # prefer passages that begin at a paragraph; fall back to any sentence start
    return SourceText(meta, sents, [False] * len(sents), para_starts + others)


def try_passage(src: SourceText, lo: int, hi: int, rng: random.Random) -> dict | None:
    """Take the next unused start sentence that yields a passage of [lo, hi] words.

    A passage is a run of consecutive unused sentences; paragraph breaks inside
    it are kept. Its sentences are then marked used, so passages never overlap.
    """
    goal = rng.randint(lo, hi)
    while src.cursor < len(src.starts):
        i0 = src.starts[src.cursor]
        src.cursor += 1
        n, i = 0, i0
        while i < len(src.sents) and not src.used[i]:
            k = src.sents[i][2]
            if n + k > hi:
                break
            n += k
            i += 1
            if n >= goal:
                break
        if lo <= n <= hi and i > i0:
            for j in range(i0, i):
                src.used[j] = True
            parts, prev = [], None
            for pi, s, _ in src.sents[i0:i]:
                if prev is not None and pi != prev:
                    parts.append("\n\n")
                elif prev is not None:
                    parts.append(" ")
                parts.append(s)
                prev = pi
            return {"text": "".join(parts),
                    "paragraph_range": [src.sents[i0][0], src.sents[i - 1][0]]}
    return None


# --------------------------------------------------------------- build + split
def build_passages(sources_cfg: dict, seed: int, raw_dir: Path = RAW_DIR,
                   out_dir: Path = PASSAGES_DIR, force: bool = False) -> dict:
    out_dir = Path(out_dir)
    pfile, mfile = out_dir / "passages.jsonl", out_dir / "manifest.json"
    if pfile.exists() and not force:
        raise FileExistsError(f"{pfile} exists; the split must not change after scoring. "
                              "Use --force only if no detector has been run yet.")
    rng = random.Random(seed)

    srcs: list[SourceText] = []
    for book in sources_cfg["books"]:
        f = Path(raw_dir) / f"{book['id']}.txt"
        if not f.exists():
            raise FileNotFoundError(f"missing {f}; run `python -m wm download` first")
        pars = paragraphs(f.read_text(encoding="utf-8", errors="replace"))
        meta = dict(book, url=sources_cfg["url_template"].format(id=book["id"]),
                    license=sources_cfg.get("license", ""))
        srcs.append(make_source(meta, pars, f"{seed}:{book['id']}"))

    order = list(range(len(srcs)))
    rng.shuffle(order)
    sides = {"calibration": [srcs[i] for i in order[0::2]],
             "evaluation": [srcs[i] for i in order[1::2]]}

    passages, seen_hashes = [], set()
    for side, plan in PLAN.items():
        requests = [("watermark", "medium", WATERMARK_RANGE)] * plan["watermark"]
        for _ in range(plan["unmarked_per_group"]):
            for g, rng_ in LENGTH_GROUPS.items():
                requests.append(("unmarked", g, rng_))
        pool = sides[side]
        turn = 0
        for collection, group, (lo, hi) in requests:
            got = None
            for attempt in range(len(pool)):
                src = pool[(turn + attempt) % len(pool)]
                cand = try_passage(src, lo, hi, rng)
                if cand is None:
                    continue
                h = hashlib.sha256(" ".join(normalized_words(cand["text"])).encode()).hexdigest()
                if h in seen_hashes:
                    continue
                seen_hashes.add(h)
                got = (src, cand)
                turn = (turn + attempt + 1) % len(pool)
                break
            if got is None:
                raise RuntimeError(f"ran out of text for {side}/{collection}/{group}; add more books")
            src, cand = got
            words = normalized_words(cand["text"])
            passages.append({
                "set": side, "collection": collection,
                "length_group": group if collection == "unmarked" else "watermark_100_200",
                "source_id": src.meta["id"], "title": src.meta["title"],
                "author": src.meta["author"], "url": src.meta["url"],
                "paragraph_range": cand["paragraph_range"],
                "total_words": len(words), "distinct_words": len(set(words)),
                "text": canonicalize(cand["text"]),
            })

    # stable ids
    counters: dict[str, int] = {}
    prefix = {("calibration", "unmarked"): "CU", ("evaluation", "unmarked"): "EU",
              ("calibration", "watermark"): "CW", ("evaluation", "watermark"): "EW"}
    for p in passages:
        k = prefix[(p["set"], p["collection"])]
        counters[k] = counters.get(k, 0) + 1
        p["id"] = f"{k}{counters[k]:03d}"
        p["query_forgery"] = False

    # choose the 5 query-forgery passages BEFORE any scoring
    ew = sorted(p["id"] for p in passages if p["set"] == "evaluation" and p["collection"] == "watermark")
    qf = sorted(random.Random(f"{seed}:query-forgery").sample(ew, QUERY_FORGERY_COUNT))
    for p in passages:
        if p["id"] in qf:
            p["query_forgery"] = True

    out_dir.mkdir(parents=True, exist_ok=True)
    with pfile.open("w", encoding="utf-8") as fh:
        for p in passages:
            fh.write(json.dumps({"id": p.pop("id"), **p}, ensure_ascii=False) + "\n")

    manifest = summarize(load_passages(pfile))
    manifest.update({
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "seed": seed, "rules_version": RULES_VERSION,
        "passages_sha256": hashlib.sha256(pfile.read_bytes()).hexdigest(),
        "split_method": ("Books shuffled with random.Random(seed) and dealt alternately to "
                         "calibration/evaluation; every passage of a book stays on its book's side; "
                         "passages requested round-robin over a side's books."),
        "query_forgery_ids": qf,
        "query_forgery_method": (f"random.Random('{seed}:query-forgery').sample(sorted evaluation "
                                 f"watermark ids, {QUERY_FORGERY_COUNT}); done in build-passages, "
                                 "which never loads the key, so before any detector score existed."),
        "calibration_sources": sorted(s.meta["id"] for s in sides["calibration"]),
        "evaluation_sources": sorted(s.meta["id"] for s in sides["evaluation"]),
    })
    mfile.write_text(json.dumps(manifest, indent=2))
    return manifest


def load_passages(path: Path = PASSAGES_FILE) -> list[dict]:
    with Path(path).open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def summarize(passages: list[dict]) -> dict:
    by = {}
    for p in passages:
        k = f"{p['set']}/{p['collection']}/{p['length_group']}"
        by[k] = by.get(k, 0) + 1
    per_source: dict[str, dict] = {}
    for p in passages:
        s = per_source.setdefault(str(p["source_id"]), {"title": p["title"], "set": p["set"], "passages": 0})
        s["passages"] += 1
    sets_of_source = {}
    for p in passages:
        sets_of_source.setdefault(p["source_id"], set()).add(p["set"])
    leaks = [s for s, v in sets_of_source.items() if len(v) > 1]
    return {
        "total_passages": len(passages),
        "counts": dict(sorted(by.items())),
        "source_documents": len(per_source),
        "per_source": per_source,
        "sources_in_both_sets": leaks,
    }
