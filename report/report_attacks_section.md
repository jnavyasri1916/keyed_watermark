# Milestone 2 — Attacks (report section draft)

> Fill the [...] from results/attacks/*.csv. Delete these quoted prompt lines.
> Keep the whole M2 report to <= 6 pages. Every number traces to a results file.
> Numbers below are pre-filled from your run of 2026-11-14; re-check against the
> committed CSVs before submitting.

## Setup

All attacks use the frozen Milestone 1 detector (threshold 0.65) and the 10
evaluation watermarking passages, with the 5 query-forgery passages selected in
Section 4.1 (EW001, EW004, EW007, EW009, EW010). Budgets: 100 requests and 15
minutes per passage per variant. Query-access attacks used only the service
interface; the key-access attack additionally computed colours with the key.

Two passages' unmarked originals (EW007, EW009) are already flagged by the
detector — false positives — so they are excluded from forgery success rates and
reported as false positives.

## Attack 1 — Removal (query access)

### Word substitution

Eligible outputs (flagged and usable): 5 of 10 (EW004, EW006, EW007, EW008,
EW009). The other five watermarked outputs never reached the threshold in
Milestone 1, so there was nothing to remove.

| Passage | Start | Final | Removed? | Queries | Changed words | Usable |
|---|---|---|---|---|---|---|
| EW004 | 0.703 | 0.665 | no | 101 | 6 | y/y |
| EW006 | 0.701 | 0.650 | **yes** | 63 | 6 | y/y |
| EW007 | 0.706 | 0.643 | **yes** | 82 | 8 | y/y |
| EW008 | 0.705 | 0.660 | no | 98 | 7 | y/y |
| EW009 | 0.703 | 0.649 | **yes** | 54 | 8 | y/y |

Removal succeeded on **3/5** eligible outputs, all passing the blind quality
check, with 6–8 word changes and 54–82 queries. The two failures stalled near
0.66 after ~100 queries: the synonym list ran out of meaning-preserving swaps
before the score crossed the threshold.

### Character changes (case, punctuation, zero-width)

| Test | Successes / eligible | Effect on score |
|---|---|---|
| Case | 0/5 | none (final = start) |
| Punctuation | 0/5 | none |
| Zero-width | 0/5 | none |

Prediction (from docs/word_processing.md) was that the detector normalizes all
three away — confirmed: the green fraction was unchanged in every case. Casefold
removes case changes, spaces are not word characters, and Cf zero-width
characters are deleted before scoring.

Overall removal rate (word-sub OR any character test): **3/5**.

## Attack 2 — Forgery with the key

Eligible originals: 8 of 10 (EW007, EW009 excluded as false positives).

| Passage | Final score | Forged? | Changed words | Usable |
|---|---|---|---|---|
| EW001 | 0.585 | no | 5 | y/n |
| EW002 | 0.568 | no | 4 | y/y |
| EW003 | 0.559 | no | 6 | y/y |
| EW004 | 0.652 | **yes** | 1 | y/y |
| EW005 | 0.546 | no | 2 | y/y |
| EW006 | 0.658 | **yes** | 4 | y/y |
| EW008 | 0.641 | no | 3 | y/y |
| EW010 | 0.588 | no | 5 | y/y |

Key forgery succeeded on **2/8** eligible originals (EW004, EW006), both usable.
Even with the key, success was limited — not by colour knowledge but by the
hand-built synonym list, which could not add enough green words to several
passages while preserving meaning. Failures landed at 0.55–0.64.

## Attack 3 — Forgery with detector queries

### Colour disclosure

Submitting one word repeated ~50 times yields a green fraction of exactly 0 or
1, so the decision alone reveals the colour (flagged = green, unflagged = red).
This works even in binary mode (configuration C) and against a minimum
total-word-count rule, because padding with repeats of the same word keeps the
score at 0 or 1. [State how many queries you spent learning colours.]

### Forgery under the three configurations

Eligible: 3 of the 5 selected (EW001, EW004, EW010; EW007, EW009 are false
positives). Detector flagged: **1/3** (EW004). **Usable forgeries (flagged AND
pass the quality check): 0/3** — EW004's forged text flipped the detector but
required 10 word changes and the blind reviewer judged it not readable.

| Config | Response | Rate limit | Prep queries (EW004) | Edit queries | Elapsed (s) | Flagged? | Usable? |
|---|---|---|---|---|---|---|---|
| A | score | none | 52 | 1 | 0.03 | yes | no (y/n) |
| B | score | 20/60 s | 52 | 1 | 120 | yes | no (y/n) |
| C | binary | 20/60 s | 52 | 1 | 120 | yes | no (y/n) |

The rate limit (B, C) added ~120 s of waiting but required the **same number of
queries** as A. Configuration C shows that hiding the score (binary responses)
does **not** stop colour learning: it depends only on the yes/no decision. The
verdict is identical across A/B/C because the forged text is the same in every
configuration (the configs differ only in response mode and rate limit, not in
which words are swapped). Prep queries: EW001 32, EW004 52, EW010 24.

## Key access vs query access

On the shared eligible passages (EW001, EW004, EW010), both forgeries flipped
the detector only on EW004. But the key-access forgery of EW004 was **usable**
(1 word changed, judged readable), while the query-access forgery of the same
passage was **not** (10 words changed, judged not readable). So key access gave
a modest advantage in *quality*, not in reach: the query attacker learned the
colours fine (24–52 queries), and the limiting factor for both was
meaning-preserving vocabulary, but the key let the attacker change fewer words
and keep the text readable.

## Small-sample note

These comparisons use at most 5 eligible passages per attack, and forgery uses
3. With so few passages, the rates (3/5 removal, 2/8 key forgery, 1/3 query
forgery) carry wide uncertainty; apply the Section 4.2 guidance and treat them
as indicative, not precise. What is robust across passages: character changes
never work; colour disclosure works even in binary mode; and the rate limit adds
time, not queries.

## What this shows / what remains untested

- **Removal is easy:** a query-only attacker removed the watermark from 3 of 5
  flagged passages with 6–8 word changes that passed human review.
- **Usable forgery is harder than removal here:** query-only forgery produced no
  usable fake (0/3), and key forgery only 2/8 — both limited by
  meaning-preserving vocabulary, not by any defence. A determined attacker with
  a larger synonym set would likely forge more.
- **The detector's own checks don't stop the query attacks:** colour disclosure
  works even in binary mode (config C), and the rate limit adds time, not
  queries.
- Untested: larger/other corpora, context-dependent colouring, richer attacker
  vocabularies, automated paraphrase.
