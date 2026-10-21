"""Calibrate -> freeze -> evaluate (Section 4.2).

Every run writes to its own directory and never overwrites an earlier one:

    results/calibration/<label>/   one directory per calibration attempt
    results/evaluation/<label>/    one directory per evaluation run
    config/frozen_settings.json    written once by `freeze`

Evaluation refuses to start unless the frozen key fingerprint, word-rules
version, synonym-list hash and passage-file hash all still match, so the
settings provably did not change between freezing and evaluating.
"""

from __future__ import annotations

import csv
import hashlib
import json
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

from .corpus import PASSAGES_FILE, load_passages
from .detector import as_fraction, detect
from .keys import DEFAULT_KEY_PATH, key_fingerprint, load_key
from .stats import effective_word_count
from .synonyms import DEFAULT_SYNONYMS, file_sha256, load_synonyms
from .textproc import RULES_VERSION
from .watermarker import WatermarkSettings, watermark

CANDIDATE_SETTINGS = Path("config/candidate_settings.json")
FROZEN_SETTINGS = Path("config/frozen_settings.json")
RESULTS = Path("results")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def git_commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return None


def environment() -> dict:
    return {"python": sys.version.split()[0], "platform": platform.platform(),
            "git_commit": git_commit()}


def next_label(base: Path, prefix: str) -> str:
    base.mkdir(parents=True, exist_ok=True)
    nums = [int(p.name.split("-")[-1]) for p in base.glob(f"{prefix}-*")
            if p.name.split("-")[-1].isdigit()]
    return f"{prefix}-{(max(nums) + 1) if nums else 1:03d}"


def new_run_dir(base: Path, label: str, resume: bool = False) -> Path:
    d = base / label
    if d.exists():
        if resume:
            if (d / "run.json").exists():
                raise FileExistsError(f"{d} is already complete; nothing to resume.")
            return d
        raise FileExistsError(f"{d} already exists; results are never overwritten. Pick a new --label, "
                              "or add --resume to continue an unfinished run.")
    if resume:
        raise FileNotFoundError(f"{d} does not exist; nothing to resume.")
    d.mkdir(parents=True)
    return d


def check_resume_settings(d: Path, current: dict) -> None:
    """Record the settings when a run starts; on resume, refuse if they changed."""
    f = d / "run_settings.json"
    if f.exists():
        old = json.loads(f.read_text())
        if old != current:
            raise RuntimeError(f"Settings changed since {d.name} started; cannot resume. "
                               f"Started with {old}, now {current}.")
    else:
        write_json(f, current)


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def score_rows(passages, key, threshold) -> list[dict]:
    rows = []
    for p in passages:
        d = detect(p["text"], key, threshold)
        rows.append({
            "id": p["id"], "set": p["set"], "collection": p["collection"],
            "length_group": p["length_group"], "source_id": p["source_id"],
            "title": p["title"], "total_words": d.total, "distinct_words": d.distinct,
            "green": d.green, "green_fraction": round(d.score, 6),
            "green_fraction_exact": f"{d.fraction.numerator}/{d.fraction.denominator}",
            "repetition_ratio": round(d.total / d.distinct, 4),
            "effective_words": round(effective_word_count(d.counts), 2),
            "flagged": d.flagged,
        })
    return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def run_watermarking(passages, key, synonyms, settings, threshold, out_dir: Path, editor: str) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for k, p in enumerate(passages, 1):
        saved = out_dir / f"{p['id']}.json"
        if saved.exists():  # finished in an earlier session (resume)
            rec = json.loads(saved.read_text(encoding="utf-8"))
            print(f"{p['id']}: already done, skipping")
        else:
            if settings.mode == "interactive":
                print(f"\n=== {p['id']} ({p['title']}) — passage {k} of {len(passages)} ===")
            rec = watermark(p["text"], key, synonyms, settings, threshold)
            rec.update({"passage_id": p["id"], "editor": editor, "source_id": p["source_id"],
                        "title": p["title"], "query_forgery": p.get("query_forgery", False),
                        "created_utc": now()})
            (out_dir / f"{p['id']}.original.txt").write_text(rec["original_text"], encoding="utf-8")
            (out_dir / f"{p['id']}.watermarked.txt").write_text(rec["output_text"], encoding="utf-8")
            write_json(saved, rec)  # written last: its presence means "passage finished"
            if settings.mode == "interactive" and k < len(passages):
                print(f"\n{p['id']} saved. You can stop here (Ctrl+C) and continue later with --resume.")
        rows.append({
            "id": p["id"], "editor": rec["editor"], "query_forgery": rec["query_forgery"],
            "total_words": rec["before"]["total"],
            "score_before": rec["before"]["green_fraction"],
            "flagged_before": rec["before"]["flagged"],
            "score_after": rec["after"]["green_fraction"],
            "flagged_after": rec["after"]["flagged"],
            "reached_target": rec["reached_target"], "stop_reason": rec["stop_reason"],
            "candidate_occurrences": rec["candidate_occurrences"],
            "substitutions": len(rec["substitutions"]), "changed_words": rec["changed_words"],
            "elapsed_s": rec["effort"]["elapsed_s"],
            "proposals_shown": rec["effort"]["proposals_shown"],
            "proposals_rejected": rec["effort"]["proposals_rejected"],
        })
    return rows


def threshold_sweep(unmarked_rows, wm_rows, candidates) -> list[dict]:
    out = []
    groups = sorted({r["length_group"] for r in unmarked_rows})
    for c in candidates:
        t = as_fraction(c)
        fp = [r for r in unmarked_rows if Fraction(r["green_fraction_exact"]) > t]
        unfl = [r for r in wm_rows if Fraction(r["score_after_exact"]) <= t]
        row = {"threshold": c, "unmarked_flagged": len(fp), "unmarked_tested": len(unmarked_rows)}
        for g in groups:
            row[f"flagged_{g}"] = sum(1 for r in fp if r["length_group"] == g)
            row[f"tested_{g}"] = sum(1 for r in unmarked_rows if r["length_group"] == g)
        row["watermark_outputs_unflagged"] = len(unfl)
        row["watermark_outputs_tested"] = len(wm_rows)
        out.append(row)
    return out


def _settings_fingerprint(key, synonyms_path=DEFAULT_SYNONYMS, passages_path=PASSAGES_FILE) -> dict:
    return {
        "key_fingerprint": key_fingerprint(key),
        "rules_version": RULES_VERSION,
        "synonyms_sha256": file_sha256(synonyms_path),
        "passages_sha256": hashlib.sha256(Path(passages_path).read_bytes()).hexdigest(),
    }


# ---------------------------------------------------------------- calibrate
def calibrate(label: str | None = None, editor: str = "automated", key_path=DEFAULT_KEY_PATH,
              resume: bool = False) -> Path:
    if FROZEN_SETTINGS.exists():
        print("NOTE: settings are already frozen; this calibration run is recorded but "
              "cannot change the frozen settings without `freeze --force`.")
    cfg = json.loads(CANDIDATE_SETTINGS.read_text())
    key = load_key(key_path)
    synonyms = load_synonyms()
    settings = WatermarkSettings.from_dict(cfg["watermark"])
    working = cfg["working_threshold"]
    passages = load_passages()
    cu = [p for p in passages if p["set"] == "calibration" and p["collection"] == "unmarked"]
    cw = [p for p in passages if p["set"] == "calibration" and p["collection"] == "watermark"]

    base = RESULTS / "calibration"
    if resume and not label:
        raise ValueError("--resume needs --label, e.g. --label cal-005 --resume")
    label = label or next_label(base, "cal")
    d = new_run_dir(base, label, resume)
    check_resume_settings(d, {"candidate_settings": cfg, "editor": editor,
                              **_settings_fingerprint(key)})

    unmarked = score_rows(cu, key, working)
    write_csv(d / "unmarked_scores.csv", unmarked)
    wm_rows = run_watermarking(cw, key, synonyms, settings, working, d / "watermark", editor)
    for r in wm_rows:
        rec = json.loads((d / "watermark" / f"{r['id']}.json").read_text())
        r["score_after_exact"] = rec["after"]["green_fraction_exact"]
    write_csv(d / "watermark_results.csv", wm_rows)
    sweep = threshold_sweep(unmarked, wm_rows, cfg["threshold_candidates"])
    write_csv(d / "threshold_sweep.csv", sweep)
    write_json(d / "run.json", {
        "phase": "calibration", "label": label, "created_utc": now(),
        "candidate_settings": cfg, "stopping_rule": settings.describe_stopping_rule(),
        "editor": editor, **_settings_fingerprint(key), "environment": environment(),
    })
    print_sweep(sweep)
    print(f"\nCalibration run saved to {d}")
    return d


def print_sweep(sweep):
    hdr = f"{'threshold':>9} | {'unmarked flagged':>16} | {'short':>6} {'medium':>6} {'long':>6} | {'WM outputs unflagged':>20}"
    print(hdr)
    print("-" * len(hdr))
    for r in sweep:
        print(f"{r['threshold']:>9} | {r['unmarked_flagged']:>7}/{r['unmarked_tested']:<8} | "
              f"{r.get('flagged_short', 0):>6} {r.get('flagged_medium', 0):>6} {r.get('flagged_long', 0):>6} | "
              f"{r['watermark_outputs_unflagged']:>9}/{r['watermark_outputs_tested']:<10}")


# ---------------------------------------------------------------- freeze
def freeze(threshold: str, calibration_label: str, reason: str, force: bool = False,
           key_path=DEFAULT_KEY_PATH) -> Path:
    if FROZEN_SETTINGS.exists():
        if not force:
            raise FileExistsError(f"{FROZEN_SETTINGS} exists. Settings are fixed for evaluation. "
                                  "Use --force only for a documented post-evaluation design change; "
                                  "the old file is archived and earlier results are kept.")
        hist = Path("config/frozen_history")
        hist.mkdir(exist_ok=True)
        shutil.copy(FROZEN_SETTINGS, hist / f"frozen_settings.{datetime.now():%Y%m%dT%H%M%S}.json")
    run = json.loads((RESULTS / "calibration" / calibration_label / "run.json").read_text())
    key = load_key(key_path)
    fp_now = _settings_fingerprint(key)
    for k in ("key_fingerprint", "rules_version", "synonyms_sha256", "passages_sha256"):
        if run[k] != fp_now[k]:
            raise RuntimeError(f"{k} changed since calibration run {calibration_label}; "
                               "re-run calibration with the current files first.")
    wm = WatermarkSettings.from_dict(run["candidate_settings"]["watermark"])
    thr = as_fraction(threshold)
    if not as_fraction(wm.target) > thr:
        raise ValueError(f"target {wm.target} must be strictly above threshold {threshold}")
    frozen = {
        "frozen_utc": now(),
        "key_path": str(key_path),
        **fp_now,
        "threshold": threshold,
        "comparison": "flag when green_fraction > threshold (exact rational comparison)",
        "watermark": run["candidate_settings"]["watermark"],
        "stopping_rule": wm.describe_stopping_rule(),
        "calibration_run": calibration_label,
        "threshold_reason": reason,
        "environment": environment(),
    }
    write_json(FROZEN_SETTINGS, frozen)
    print(json.dumps(frozen, indent=2))
    return FROZEN_SETTINGS


def load_frozen(key) -> dict:
    if not FROZEN_SETTINGS.exists():
        raise FileNotFoundError("No frozen settings. Run `python -m wm freeze ...` after calibration.")
    frozen = json.loads(FROZEN_SETTINGS.read_text())
    fp_now = _settings_fingerprint(key)
    bad = [k for k in fp_now if frozen[k] != fp_now[k]]
    if bad:
        raise RuntimeError(f"Settings changed after freezing: {bad}. Evaluation refused.")
    return frozen


# ---------------------------------------------------------------- evaluate
def evaluate(label: str = "eval-v1", editor: str = "automated", key_path=DEFAULT_KEY_PATH,
             resume: bool = False) -> Path:
    key = load_key(key_path)
    frozen = load_frozen(key)
    synonyms = load_synonyms()
    settings = WatermarkSettings.from_dict(frozen["watermark"])
    thr = frozen["threshold"]
    passages = load_passages()
    eu = [p for p in passages if p["set"] == "evaluation" and p["collection"] == "unmarked"]
    ew = [p for p in passages if p["set"] == "evaluation" and p["collection"] == "watermark"]

    d = new_run_dir(RESULTS / "evaluation", label, resume)
    check_resume_settings(d, {"frozen_settings": frozen, "editor": editor})
    unmarked = score_rows(eu, key, thr)
    write_csv(d / "unmarked_scores.csv", unmarked)
    originals = score_rows(ew, key, thr)
    for r, p in zip(originals, ew):
        r["query_forgery"] = p["query_forgery"]
    write_csv(d / "watermark_original_scores.csv", originals)
    wm_rows = run_watermarking(ew, key, synonyms, settings, thr, d / "watermark", editor)
    write_csv(d / "watermark_results.csv", wm_rows)
    write_json(d / "run.json", {
        "phase": "evaluation", "label": label, "created_utc": now(),
        "frozen_settings": frozen, "editor": editor, "environment": environment(),
    })
    fp = sum(r["flagged"] for r in unmarked)
    det = sum(r["flagged_after"] for r in wm_rows)
    print(f"Unmarked evaluation passages flagged: {fp}/{len(unmarked)}")
    print(f"Watermarking outputs flagged:          {det}/{len(wm_rows)}")
    print(f"Reached target:                         {sum(r['reached_target'] for r in wm_rows)}/{len(wm_rows)}")
    print(f"\nEvaluation saved to {d}\nNext: python -m wm review-pack --run {label}  (quality check by a teammate)")
    return d
