"""Blind quality check (Section 4.2 "Quality check").

`review-pack` builds a packet from a run's watermarking outputs that contains
ONLY the original and edited text under a random item id. Scores, flags,
target status and passage ids are left out and the order is shuffled, so the
reviewer cannot see detector results before answering.

Two ways to review:
  * interactive:  python -m wm review --phase evaluation --run eval-v1 --reviewer NAME
  * spreadsheet:  fill in review_sheet.csv from the packet, then
                  python -m wm review --phase evaluation --run eval-v1 --reviewer NAME --import FILE

Rules enforced: the reviewer must not be the person recorded as the editor of
that passage, answers must be y/n, and each item is reviewed once per
reviewer. Answers are written to reviews.csv in the run directory.

Procedural part (cannot be enforced by code; describe it in the report): the
reviewer should not open the run's other files (watermark_results.csv,
*.json) until their answers are recorded.
"""

from __future__ import annotations

import csv
import json
import random
import secrets
import textwrap
from datetime import datetime, timezone
from pathlib import Path

from .experiments import RESULTS

REVIEW_FIELDS = ["item_id", "passage_id", "reviewer", "meaning_preserved", "readable",
                 "usable", "notes", "reviewed_utc"]


def run_dir(phase: str, run: str) -> Path:
    d = RESULTS / phase / run
    if not d.exists():
        raise FileNotFoundError(d)
    return d


def pack(phase: str, run: str) -> Path:
    d = run_dir(phase, run)
    rdir = d / "review"
    if (rdir / "packet.jsonl").exists():
        raise FileExistsError(f"{rdir/'packet.jsonl'} exists; keep the original packet.")
    rdir.mkdir(parents=True, exist_ok=True)
    recs = [json.loads(p.read_text()) for p in sorted((d / "watermark").glob("*.json"))]
    random.Random(secrets.randbits(64)).shuffle(recs)
    mapping, items = {}, []
    for i, rec in enumerate(recs, 1):
        item = f"R{i:02d}-{secrets.token_hex(2)}"
        mapping[item] = {"passage_id": rec["passage_id"], "editor": rec["editor"]}
        items.append({"item_id": item, "original": rec["original_text"], "edited": rec["output_text"]})
    with (rdir / "packet.jsonl").open("w", encoding="utf-8") as fh:
        for it in items:
            fh.write(json.dumps(it, ensure_ascii=False) + "\n")
    (rdir / "item_map.json").write_text(json.dumps(mapping, indent=2))
    with (rdir / "review_sheet.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["item_id", "original", "edited", "meaning_preserved (y/n)", "readable (y/n)", "notes"])
        for it in items:
            w.writerow([it["item_id"], it["original"], it["edited"], "", "", ""])
    print(f"Packet with {len(items)} items written to {rdir}. Give the reviewer packet.jsonl "
          "or review_sheet.csv only.")
    return rdir


def _load(rdir: Path):
    items = [json.loads(l) for l in (rdir / "packet.jsonl").read_text(encoding="utf-8").splitlines() if l]
    mapping = json.loads((rdir / "item_map.json").read_text())
    return items, mapping


def _existing(d: Path) -> list[dict]:
    f = d / "reviews.csv"
    if not f.exists():
        return []
    with f.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _append(d: Path, rows: list[dict]) -> None:
    f = d / "reviews.csv"
    new = not f.exists()
    with f.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=REVIEW_FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)


def _yn(v: str) -> str:
    v = (v or "").strip().lower()
    if v in ("y", "yes"):
        return "y"
    if v in ("n", "no"):
        return "n"
    raise ValueError(f"answer must be y or n, got {v!r}")


def _row(item, mapping, reviewer, meaning, readable, notes):
    m, r = _yn(meaning), _yn(readable)
    return {"item_id": item, "passage_id": mapping[item]["passage_id"], "reviewer": reviewer,
            "meaning_preserved": m, "readable": r, "usable": "y" if m == r == "y" else "n",
            "notes": notes, "reviewed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def review(phase: str, run: str, reviewer: str, import_csv: str | None = None, ask=input) -> None:
    d = run_dir(phase, run)
    items, mapping = _load(d / "review")
    done = {(r["item_id"], r["reviewer"]) for r in _existing(d)}
    rows = []
    if import_csv:
        with open(import_csv, encoding="utf-8") as fh:
            for rec in csv.DictReader(fh):
                item = rec["item_id"]
                if mapping[item]["editor"] == reviewer:
                    raise ValueError(f"{reviewer} edited {item}; another teammate must review it")
                if (item, reviewer) in done:
                    continue
                rows.append(_row(item, mapping, reviewer, rec["meaning_preserved (y/n)"],
                                 rec["readable (y/n)"], rec.get("notes", "")))
    else:
        for it in items:
            item = it["item_id"]
            if (item, reviewer) in done:
                continue
            if mapping[item]["editor"] == reviewer:
                print(f"skipping {item}: you edited it")
                continue
            print("\n" + "=" * 78 + f"\nITEM {item}\n--- ORIGINAL ---")
            print(textwrap.fill(it["original"], 78))
            print("--- EDITED ---")
            print(textwrap.fill(it["edited"], 78))
            while True:
                try:
                    rows.append(_row(item, mapping, reviewer,
                                     ask("Is the main meaning preserved? [y/n] "),
                                     ask("Is the prose readable? [y/n] "),
                                     ask("Notes (optional): ")))
                    break
                except ValueError as e:
                    print(e)
            _append(d, rows[-1:])
        print(f"\nRecorded reviews in {d/'reviews.csv'}")
        return
    _append(d, rows)
    print(f"Imported {len(rows)} reviews into {d/'reviews.csv'}")


def usable_map(d: Path) -> dict[str, bool | None]:
    """passage_id -> True/False (usable per the review), None if unreviewed.
    With several reviewers an output is usable only if every reviewer said yes."""
    out: dict[str, bool | None] = {}
    for r in _existing(d):
        ok = r["usable"] == "y"
        out[r["passage_id"]] = ok if r["passage_id"] not in out else (out[r["passage_id"]] and ok)
    return out
