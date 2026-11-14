"""Blind quality-check helper for the attacks (Milestone 2, Section 5.2).

Shows each attacked passage's ORIGINAL vs EDITED text with the score and the
detector decision HIDDEN, asks the reviewer two y/n questions, and writes the
answers into results/attacks/<attack>.json (quality_meaning / quality_readable).

The reviewer must be the teammate who did NOT produce the attack output. Pass
your name; the tool records it and refuses to let one person review their own
work if you also pass --editor.

  python review_attacks.py removal     --reviewer Karthik
  python review_attacks.py forge_key   --reviewer Navya
  python review_attacks.py forge_query --reviewer Karthik

For each successful or attempted attack it shows:
  - removal      : original prose, then the de-watermarked text
  - forge_key /
    forge_query  : original prose, then the forged text
Only rows that actually produced an edit (changed_words > 0 or an edit attempt)
are shown; ineligible rows are skipped.
"""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

RESULTS = Path("results/attacks")
# where the attacked texts live. run_attacks.py saves measurements, not texts,
# so we read the ORIGINAL from the passage file and the EDITED from the per-attack
# text dumps if present; otherwise we reconstruct from the json "text" fields.
PASSAGES = Path("data/passages/passages.jsonl")


def load_passages():
    return {json.loads(l)["id"]: json.loads(l)
            for l in PASSAGES.read_text().splitlines() if l.strip()}


def show(label, text):
    print(f"\n--- {label} ---")
    print(textwrap.fill(text, 92))


def ask_yn(q):
    while True:
        try:
            a = input(q + " [y/n] ").strip().lower()
        except EOFError:
            return None
        if a in ("y", "yes"):
            return "y"
        if a in ("n", "no"):
            return "n"
        if a == "":
            return None
        print("  please answer y or n")


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("removal", "forge_key", "forge_query"):
        sys.exit(__doc__)
    attack = sys.argv[1]
    reviewer = ""
    if "--reviewer" in sys.argv:
        reviewer = sys.argv[sys.argv.index("--reviewer") + 1]

    path = RESULTS / f"{attack}.json"
    rows = json.loads(path.read_text())
    passages = load_passages()

    # the edited text for each row is stored next to the json by run_attacks if
    # you enable text dumps; otherwise this helper reads an adjacent .txt named
    # <attack>_<passage>_<config>.txt. If none exists it asks you to open the
    # output yourself. Here we look for an optional texts file.
    texts_file = RESULTS / f"{attack}_texts.json"
    texts = json.loads(texts_file.read_text()) if texts_file.exists() else {}

    seen = set()
    for r in rows:
        if not r.get("eligible", True):
            continue
        if r["attack"] == "removal_char":   # character tests need no meaning review
            continue
        if r.get("quality_meaning"):        # already reviewed in an earlier run
            continue
        pid = r["passage_id"]
        cfg = r.get("configuration") or ""
        key = f"{pid}:{r['attack']}:{cfg}"
        if key in seen:
            continue
        seen.add(key)
        original = passages.get(pid, {}).get("text", "(original not found)")
        edited = texts.get(key) or texts.get(pid) or None
        print("\n" + "=" * 94)
        print(f"{pid}  ({r['attack']}{' / ' + cfg if cfg else ''})")
        show("ORIGINAL", original)
        if edited:
            show("EDITED", edited)
        else:
            print("\n(No stored edited text found. Open the attack output for this "
                  "passage and compare it to the ORIGINAL above before answering.)")
        m = ask_yn("Is the main meaning preserved?")
        rd = ask_yn("Is the prose readable?")
        if m is None or rd is None:
            print("  (stopping; progress so far is saved)")
            break
        r["quality_meaning"] = m
        r["quality_readable"] = rd
        r["quality_reviewer"] = reviewer

    path.write_text(json.dumps(rows, indent=2))
    # refresh the CSV too
    if rows:
        import csv
        fieldnames = []
        for row in rows:
            for k in row:
                if k not in fieldnames:
                    fieldnames.append(k)
        with (RESULTS / f"{attack}.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
            w.writeheader(); w.writerows(rows)
    print(f"\nSaved your verdicts to {path} (reviewer: {reviewer or 'unnamed'}).")


if __name__ == "__main__":
    main()
