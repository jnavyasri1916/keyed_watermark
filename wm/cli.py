"""Command-line entry point: python -m wm <command> ...

Pipeline order (Milestone 1):
  keygen -> download -> build-passages -> calibrate (repeat) -> review (calibration)
  -> freeze -> evaluate -> review-pack/review (evaluation) -> report
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m wm", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("keygen", help="generate the experiment key ONCE (secrets/watermark_key.hex)")

    s = sub.add_parser("download", help="download the books listed in config/sources.json")
    s.add_argument("--sources", default="config/sources.json")

    s = sub.add_parser("build-passages", help="cut passages and make the calibration/evaluation split")
    s.add_argument("--sources", default="config/sources.json")
    s.add_argument("--seed", type=int, default=20261001)
    s.add_argument("--force", action="store_true")

    s = sub.add_parser("detect", help="score text from a file, --text, or stdin")
    s.add_argument("file", nargs="?")
    s.add_argument("--text")
    s.add_argument("--threshold", help="default: frozen threshold, else 0.60")
    s.add_argument("--words", action="store_true", help="also print per-word colours")

    s = sub.add_parser("watermark", help="watermark one text file with the candidate settings")
    s.add_argument("file")
    s.add_argument("--out")
    s.add_argument("--interactive", action="store_true")

    s = sub.add_parser("calibrate", help="score calibration passages, watermark the 5, sweep thresholds")
    s.add_argument("--label")
    s.add_argument("--editor", default="automated", help="name of the person editing (interactive mode)")
    s.add_argument("--resume", action="store_true", help="continue an unfinished run (needs --label)")

    s = sub.add_parser("freeze", help="fix threshold + watermark settings before evaluation")
    s.add_argument("--threshold", required=True)
    s.add_argument("--calibration-run", required=True, help="e.g. cal-003")
    s.add_argument("--reason", required=True, help="why this threshold, citing the sweep counts")
    s.add_argument("--force", action="store_true")

    s = sub.add_parser("evaluate", help="run the frozen settings on the evaluation passages")
    s.add_argument("--label", default="eval-v1")
    s.add_argument("--editor", default="automated")
    s.add_argument("--resume", action="store_true", help="continue an unfinished evaluation run")

    for name in ("review-pack", "review"):
        s = sub.add_parser(name, help="blind quality-check packet" if name == "review-pack"
                           else "record a teammate's blind quality check")
        s.add_argument("--phase", choices=["calibration", "evaluation"], default="evaluation")
        s.add_argument("--run", required=True)
        if name == "review":
            s.add_argument("--reviewer", required=True)
            s.add_argument("--import", dest="import_csv")

    s = sub.add_parser("report", help="write summary.md + metrics.json for an evaluation run")
    s.add_argument("--run", default="eval-v1")
    s.add_argument("--annual-volume", type=int, action="append",
                   help="assumed unmarked submissions per year (repeatable)")

    a = ap.parse_args(argv)

    if a.cmd == "keygen":
        from .keys import generate_key, key_fingerprint, DEFAULT_KEY_PATH
        k = generate_key()
        print(f"Key written to {DEFAULT_KEY_PATH} (fingerprint {key_fingerprint(k)}). Never regenerate it.")
    elif a.cmd == "download":
        from .corpus import download_sources
        download_sources(json.loads(Path(a.sources).read_text()))
    elif a.cmd == "build-passages":
        from .corpus import build_passages
        m = build_passages(json.loads(Path(a.sources).read_text()), a.seed, force=a.force)
        print(json.dumps({k: m[k] for k in ("total_passages", "counts", "source_documents",
                                            "sources_in_both_sets", "query_forgery_ids")}, indent=2))
    elif a.cmd == "detect":
        from .detector import detect
        from .keys import load_key, word_color
        from .textproc import EmptyInputError, normalized_words
        text = a.text if a.text is not None else (Path(a.file).read_text(encoding="utf-8")
                                                  if a.file else sys.stdin.read())
        thr = a.threshold
        if thr is None:
            f = Path("config/frozen_settings.json")
            thr = json.loads(f.read_text())["threshold"] if f.exists() else "0.60"
        key = load_key()
        try:
            r = detect(text, key, thr)
        except EmptyInputError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 2
        print(json.dumps(r.to_dict(), indent=2))
        if a.words:
            for w in normalized_words(text):
                print(("G " if word_color(w, key) else "r ") + w)
    elif a.cmd == "watermark":
        from .experiments import CANDIDATE_SETTINGS
        from .keys import load_key
        from .synonyms import load_synonyms
        from .watermarker import WatermarkSettings, watermark
        cfg = json.loads(CANDIDATE_SETTINGS.read_text())
        st = WatermarkSettings.from_dict(cfg["watermark"])
        if a.interactive:
            st.mode = "interactive"
        rec = watermark(Path(a.file).read_text(encoding="utf-8"), load_key(), load_synonyms(),
                        st, cfg["working_threshold"])
        if a.out:
            Path(a.out).write_text(rec["output_text"], encoding="utf-8")
        print(json.dumps({k: rec[k] for k in ("before", "after", "stop_reason", "reached_target",
                                              "changed_words", "substitutions")}, indent=2))
    elif a.cmd == "calibrate":
        from .experiments import calibrate
        calibrate(a.label, a.editor, resume=a.resume)
    elif a.cmd == "freeze":
        from .experiments import freeze
        freeze(a.threshold, a.calibration_run, a.reason, a.force)
    elif a.cmd == "evaluate":
        from .experiments import evaluate
        evaluate(a.label, a.editor, resume=a.resume)
    elif a.cmd == "review-pack":
        from .review import pack
        pack(a.phase, a.run)
    elif a.cmd == "review":
        from .review import review
        review(a.phase, a.run, a.reviewer, a.import_csv)
    elif a.cmd == "report":
        from .report import build
        build(a.run, a.annual_volume or [1_000, 10_000, 100_000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
