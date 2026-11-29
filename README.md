# Keyed Text Watermarking — Milestones 1 and 2
## Team ZeroTrace
## Team Members Navya Sri Jagarlamudi (811387780), Karthik Reddy Mylapurapu (811356790)

Detector, watermarker and calibration/evaluation pipeline for the word-level
HMAC watermark (Milestone 1), plus a local detection service and three attacks
against it (Milestone 2). Pure Python standard library: no packages to install.

## Requirements

* Python 3.10 or newer.
* Internet access once, to download the public-domain books.

## Milestone 1: quick start (run in this order)

```bash
python -m unittest discover -s tests -v      # unit tests; all should pass
python -m wm keygen                          # ONCE: writes secrets/watermark_key.hex
python -m wm download                        # ~28 books from Project Gutenberg into data/raw/
python -m wm build-passages                  # 315 passages + split + the 5 query-forgery ids
git add -A && git commit -m "Data and split fixed before scoring"

# ---- calibration (repeat as often as you like; every run is kept) ----
python -m wm calibrate                       # writes results/calibration/cal-001/
python -m wm review-pack --phase calibration --run cal-001
python -m wm review      --phase calibration --run cal-001 --reviewer Karthik
#   edit config/candidate_settings.json and/or data/synonyms.txt, re-run calibrate ...

# ---- fix the settings (what we ran) ----
python -m wm freeze --threshold 0.65 --calibration-run cal-005 \
    --reason "At 0.65: 5/150 unmarked flagged, 4/5 outputs unflagged; at 0.625: 10/150"
git add -A && git commit -m "Freeze settings"

# ---- evaluation (once) ----
python -m wm evaluate --editor Navya
python -m wm review-pack --run eval-v1
python -m wm review      --run eval-v1 --reviewer Karthik
python -m wm report --annual-volume 10000 --annual-volume 50000
git add -A && git commit -m "Evaluation results"
```

`results/evaluation/eval-v1/summary.md` then has every number the report
needs. `report/milestone1_report_template.md` is the report outline with a
draft threat model.

## Other commands

```bash
python -m wm detect passage.txt                  # score a file with the frozen threshold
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

## Milestone 2: detection service and attacks

The frozen Milestone 1 detector runs behind a local service with five controls:
token authentication, submitter/auditor roles, a request log that never stores
document text, a per-account rate limit (20 requests / 60 s) persisted to
`rate.json`, and score or binary responses. See `docs/service.md`.

```bash
python -m unittest discover -s tests -v              # detector + service tests
python -m wm.service_cli demo                        # shows each control working
python -m wm.service_cli init                        # create accounts, print tokens
python -m wm.service_cli detect --token T --file passage.txt
python -m wm.service_cli detect --token T --text "..." --binary
python -m wm.service_cli metadata --token T          # auditor only

# ---- attacks (outputs in results/attacks/) ----
python run_attacks.py removal                        # Attack 1: query-access removal
python run_attacks.py forge_key                      # Attack 2: key-access forgery
python run_attacks.py forge_query                    # Attack 3: query forgery, configs A/B/C
python run_attacks.py all

# ---- blind quality check (reviewer = teammate who did not produce the output) ----
python review_attacks.py removal     --reviewer Karthik
python review_attacks.py forge_key   --reviewer Navya
python review_attacks.py forge_query --reviewer Karthik
python fix_ew004.py                                  # copy EW004's A verdict to B and C
```

**Note:** re-running `run_attacks.py` rewrites `results/attacks/*.json` and
clears the quality verdicts. To reproduce the numbers only, compare against the
committed files with `git diff`; to keep the verdicts, restore them with
`git checkout results/attacks/` or run `review_attacks.py` again.

| Attack | Access | Configuration | Result file |
|---|---|---|---|
| 1 Removal (word swaps; case, punctuation, zero-width) | query | A: score, no rate limit | `results/attacks/removal.json` |
| 2 Forgery with the key | key | local colours | `results/attacks/forge_key.json` |
| 3 Forgery with queries | query | A: score, none; B: score, 20/60 s; C: binary, 20/60 s | `results/attacks/forge_query.json` |

Each result row records eligibility, start and final score, success, queries,
changed words, elapsed (simulated) time, and the blind reviewer's meaning and
readability verdicts. The edited texts are in `results/attacks/*_texts.json`.
The written analysis is in `report_milestone2.md` and the policy memo in
`policy_memo.md`.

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
wm/service.py       detection service: accounts, roles, log, rate limit, response modes
wm/service_cli.py   command-line client and service admin
wm/driver.py        trusted experiment driver (simulated clock, configs A/B/C)
attacks/            removal.py, forge_key.py, forge_query.py, base.py (budgets)
run_attacks.py      runs the three attacks, writes results/attacks/
review_attacks.py   blind quality check of attack outputs
fix_ew004.py        makes EW004's query-forgery verdict identical across A/B/C
service_state/      accounts, request logs and rate counters
report/, report_milestone2.md, policy_memo.md   written reports
tests/              unit tests (detector and service)
```

## Data sources

Books are listed in `config/sources.json` with Gutenberg ids, titles,
authors and URLs. All are public domain in the USA via Project Gutenberg.
`data/raw/download_manifest.json` records the SHA-256 of each downloaded
file. `data/passages/manifest.json` gives the number of source documents and
the per-book passage counts.

## Key handling

`secrets/watermark_key.hex` is a **demonstration key** (spec §7), committed so
graders can reproduce every score. Query-access attacks never receive it: they
get only a `ServiceClient` with a `detect` method. Only the key-access attack
(Attack 2) and the trusted driver load it.

## Contribution statement

### Milestone 1
- **Navya:** data collection and split, calibration runs, evaluation, watermarking edits. Commits: [ecd74c1](https://github.com/jnavyasri1916/keyed_watermark/commit/ecd74c1) (calibration run cal-005), [d4d02d3](https://github.com/jnavyasri1916/keyed_watermark/commit/d4d02d3) (evaluation run eval-v1)
- **Karthik:** detector review, blind quality checks, threat model. Commits: [4f4e278](https://github.com/jnavyasri1916/keyed_watermark/commit/4f4e278) (review of cal-005), [098361b](https://github.com/jnavyasri1916/keyed_watermark/commit/098361b) (review of eval-v1)

### Milestone 2
- **Navya:** service, driver, CLI; Attack 1 (removal) and Attack 3 (query forgery); attack analysis. Commits: [a741a23](https://github.com/jnavyasri1916/keyed_watermark/commit/a741a23) (restore attack quality verdicts), [25e3da6](https://github.com/jnavyasri1916/keyed_watermark/commit/25e3da6) (policy memo numbers and per-account-key arithmetic)
- **Karthik:** Attack 2 (key forgery); blind quality checks; policy memo. Commits: [6b946a9](https://github.com/jnavyasri1916/keyed_watermark/commit/6b946a9) (run Attack 2), [80a6ee7](https://github.com/jnavyasri1916/keyed_watermark/commit/80a6ee7) (blind quality verdicts for all attacks), [927c1a2](https://github.com/jnavyasri1916/keyed_watermark/commit/927c1a2) (policy memo skeleton)
