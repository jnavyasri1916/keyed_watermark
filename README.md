# Keyed Text Watermarking — Milestone 1

Detector, watermarker, and calibration/evaluation pipeline for the word-level
HMAC watermark. Pure Python standard library: no packages to install.

## Requirements

* Python 3.10 or newer.
* Internet access once, to download the public-domain books.

## Quick start (run in this order)

```bash
python -m unittest discover -s tests -v      # unit tests; all should pass
python -m wm keygen                          # ONCE: writes secrets/watermark_key.hex
python -m wm download                        # ~28 books from Project Gutenberg into data/raw/
python -m wm build-passages                  # 315 passages + split + the 5 query-forgery ids
git add -A && git commit -m "Data and split fixed before scoring"

# ---- calibration (repeat as often as you like; every run is kept) ----
python -m wm calibrate                       # writes results/calibration/cal-001/
python -m wm review-pack --phase calibration --run cal-001
python -m wm review      --phase calibration --run cal-001 --reviewer "Teammate Karthik"
#   edit config/candidate_settings.json and/or data/synonyms.txt, re-run calibrate ...

# ---- fix the settings ----
python -m wm freeze --threshold 0.60 --calibration-run cal-003 \
    --reason "At 0.60: 2/150 unmarked flagged, 0/5 outputs unflagged; at 0.575: 9/150 ..."
git add -A && git commit -m "Freeze settings"

# ---- evaluation (once) ----
python -m wm evaluate --editor "Teammate A"
python -m wm review-pack --run eval-v1
python -m wm review      --run eval-v1 --reviewer "Teammate B"
python -m wm report --annual-volume 10000 --annual-volume 50000
git add -A && git commit -m "Evaluation results"
```

`results/evaluation/eval-v1/summary.md` then has every number the report
needs. `report/milestone1_report_template.md` is the report outline with a
draft threat model.

## Other commands

```bash
python -m wm detect passage.txt                  
python -m wm detect --text "Some text" --words   # also show each word's colour
python -m wm watermark passage.txt --interactive --out marked.txt
```

## What each step does

| Step | Command | Output | Spec section |
|---|---|---|---|
| Key | `keygen` | `secrets/watermark_key.hex`; refuses to overwrite | 2, 4.2 |
| Data | `download`, `build-passages` | `data/raw/`, `data/passages/passages.jsonl`, `manifest.json` | 4.1 |
| Calibrate | `calibrate` | unmarked scores, 5 watermark attempts, threshold sweep | 4.2 steps 1–3 |
| Freeze | `freeze` | `config/frozen_settings.json` | 4.2 step 4 |
| Evaluate | `evaluate` | 150 unmarked scores, 10 original scores, 10 watermark attempts | 4.2 step 5 |
| Review | `review-pack`, `review` | blind packet; `reviews.csv` | 4.2 quality check |
| Report | `report` | `summary.md`, `metrics.json` | 4.2 measurements |

### Safeguards

* `build-passages` never loads the key. The split and the 5 query-forgery
  passages are fixed before any score exists.
* Whole books go to one side, so no book is in both sets. `manifest.json`
  records the seed, method, per-book counts and the hash of the passage file.
* `freeze` refuses a target that is not strictly above the threshold.
* `evaluate` refuses to run if the key fingerprint, word-rule version,
  synonym-list hash or passage-file hash changed after freezing.
* Result directories are never overwritten. A post-evaluation design change
  needs `freeze --force`, which archives the old settings, and a new
  `evaluate --label eval-v2`. Both runs stay in the repository.
* `review` refuses a reviewer who edited that passage. The packet contains
  only shuffled original/edited pairs with random ids.

## Watermarking: automated vs interactive

`config/candidate_settings.json` → `"mode"`:

* **auto** swaps red words for the first green synonym in `data/synonyms.txt`.
  It is reproducible and fast, but list coverage limits how far the score
  rises. Expect several attempts to miss a 0.70 target.
* **interactive** shows each proposal in context: `y` accept, `n` next
  synonym, `s` skip this word, `q` quit. Once the list runs out, the editor
  types their own replacement for remaining red content words, and the tool
  accepts it only if it is one green word. This usually reaches the target
  while keeping the meaning, and it records effort (time, proposals,
  rejections, editor-typed words). Pass `--editor NAME` so the reviewer check
  works.

Choose the mode during calibration, then freeze it.

## Repository layout

```
wm/textproc.py      tokenization + normalization (docs/word_processing.md)
wm/keys.py          key generation/loading, word_color (spec code), fingerprint
wm/detector.py      green fraction, exact threshold comparison, empty-input error
wm/synonyms.py      synonym list loader
wm/watermarker.py   red->green substitution, stopping rule, effort record
wm/diffs.py         changed-word counting
wm/corpus.py        download, passage extraction, source-level split
wm/experiments.py   calibrate / freeze / evaluate
wm/review.py        blind quality check
wm/report.py        measurements, uncertainty, repetition, annual false flags
wm/stats.py         Clopper-Pearson, Wilson, source-cluster bootstrap, n_eff
config/             sources.json, candidate_settings.json, frozen_settings.json
data/synonyms.txt   hand-built synonym list
results/            every calibration and evaluation run (commit these)
tests/              unit tests
```

## Data sources

Books are listed in `config/sources.json` with Gutenberg ids, titles,
authors and URLs. All are public domain in the USA via Project Gutenberg.
`data/raw/download_manifest.json` records the SHA-256 of each downloaded
file. `data/passages/manifest.json` gives the number of source documents and
the per-book passage counts.

## Key handling

`secrets/watermark_key.hex` is a **demonstration key** (spec §7).

## Contribution statement

### Milestone 1
- **Navya:** data collection and split, calibration runs, evaluation, watermarking edits. Commits: ecd74c1 (calibration run cal-005), d4d02d3 (evaluation run eval-v1)
- **Karthik:** detector review, blind quality checks, threat model. Commits: 4f4e278 (review of cal-005), 098361b (review of eval-v1)

### Milestone 2
- **Navya:** service, driver, CLI; Attack 1 (removal) and Attack 3 (query forgery); attack analysis. Commits:  a741a23 (restore attack quality verdicts), 25e3da6 (policy memo numbers and per-account-key arithmetic)
- **Karthik:** Attack 2 (key forgery); blind quality checks; policy memo. Commits: 6b946a9 (run Attack 2), 80a6ee7 (blind quality verdicts for all attacks), 927c1a2 (policy memo skeleton)