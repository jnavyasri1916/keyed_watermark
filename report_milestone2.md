# Keyed Text Watermarking — Milestone 2 Report

**Team:** ZeroTrace- Navya Sri Jagarlamudi, Karthik Reddy Mylapurapu · 
**Repository:** github.com/jnavyasri1916/keyed_watermark
**Detector settings (frozen from Milestone 1):** threshold 0.65 (flag when green
fraction > 0.65); word rules `wordrules-v1`; one 32-byte HMAC key.


## 1. The detection service (Section 5.1)

We wrapped the frozen Milestone 1 detector in a local service (`wm/service.py`)
reached through a command-line client (`wm/service_cli.py`). A trusted
experiment driver (`wm/driver.py`) orchestrates the attack experiments. The
service implements five controls:

- **Authentication.** Each account holds a random bearer token
  (`secrets.token_urlsafe(24)`). Detection requires a valid token; an invalid
  token is rejected.
- **Authorization.** Two roles: a *submitter* may request detection; an
  *auditor* may also read query metadata. No role can read the key or internal
  state.
- **Logging.** Each request appends account, timestamp, outcome, and
  rate-limit status to a log. The **document text is never stored**, and in
  binary-response mode the score is not logged either.
- **Rate limiting.** A per-account fixed-window allowance (20 requests / 60 s),
  with counters persisted to disk (`rate.json`) so they survive a client
  restart. Time is read from an injected clock so experiments can simulate it.
- **Response modes.** *Score* returns the green fraction (4 decimal places) and
  the decision; *binary* returns only the decision.

**Security boundary.** The key is held in a name-mangled private attribute; no
method exposes it, the per-word colours, the clock, the log, or the counters.
Query-access attack code receives only a `ServiceClient` whose sole method is
`detect`. The driver owns the simulated clock and may compute true scores for
analysis, but never passes the key or true scores to query-access attacks. The
key-access attack additionally receives the key bytes.

**Demonstrated behaviour** (`python -m wm.service_cli demo`): an invalid
credential is rejected; a submitter is denied `read_metadata`; the rate limit
blocks the 4th request and still blocks it after a service restart (counter
persisted); and the auditor's metadata view contains account, timestamp,
outcome and rate-limit status but no document text. **Additional accounts
multiply an attacker's total request allowance**, so account creation must be
controlled and revocable.

**Configurations for Attack 3:** A = score, no limit; B = score, 20/60 s limit;
C = binary, 20/60 s limit.

## 2. Attack 1 — Removal (query access)

**Eligibility.** Removal starts from a *flagged* watermarked output. Only 5 of
the 10 outputs were flagged (EW004, EW006, EW007, EW008, EW009); the other five
never reached the threshold during Milestone 1 watermarking, so there was
nothing to remove.

**Word substitution.** The attacker queries the score service and keeps only
meaning-preserving synonym swaps that lower the green fraction.

| Passage | Start | Final | Removed? | Queries | Changed words | Quality (meaning/readable) |
|---|---|---|---|---|---|---|
| EW004 | 0.703 | 0.665 | no | 101 | 6 | y/y |
| EW006 | 0.701 | 0.650 | **yes** | 63 | 6 | y/y |
| EW007 | 0.706 | 0.643 | **yes** | 82 | 8 | y/y |
| EW008 | 0.705 | 0.660 | no | 98 | 7 | y/y |
| EW009 | 0.703 | 0.649 | **yes** | 54 | 8 | y/y |

Removal succeeded on **3/5** flagged outputs, each passing the blind quality
check, with 6–8 word changes and 54–82 queries. The two failures stalled near
0.66 after ~100 queries: the synonym list ran out of meaning-preserving swaps
before the score crossed the threshold.

**Character changes.** Case, punctuation and zero-width insertions were each
tested from a fresh copy (the three share one budget per passage).

| Test | Successes / eligible | Effect on score |
|---|---|---|
| Case | 0/5 | none (final = start) |
| Punctuation | 0/5 | none |
| Zero-width | 0/5 | none |

We predicted all three would fail because the word rules fold case, treat
spaces as non-word characters, and delete Unicode `Cf` zero-width characters
before scoring. Confirmed: the green fraction was unchanged in every case.

**Overall removal rate (word-sub or any character test): 3/5.**

## 3. Attack 2 — Forgery with the key

The attacker computes colours locally and replaces just enough red words with
green synonyms to cross the threshold. Eligible originals: 8 of 10 (EW007 and
EW009 are already flagged — false positives — and are excluded).

| Passage | Final | Forged? | Changed words | Quality |
|---|---|---|---|---|
| EW001 | 0.585 | no | 5 | y/n |
| EW002 | 0.568 | no | 4 | y/y |
| EW003 | 0.559 | no | 6 | y/y |
| EW004 | 0.652 | **yes** | 1 | y/y |
| EW005 | 0.546 | no | 2 | y/y |
| EW006 | 0.658 | **yes** | 4 | y/y |
| EW008 | 0.641 | no | 3 | y/y |
| EW010 | 0.588 | no | 5 | y/y |

Key forgery produced **2/8** usable forgeries (EW004, EW006). Success was
limited not by colour knowledge — the attacker has the key — but by the
hand-built synonym list, which could not add enough green words to several
passages while preserving meaning. Failures landed at 0.55–0.64.

## 4. Attack 3 — Forgery with detector queries

**Colour disclosure.** Submitting one word repeated ~50 times yields a green
fraction of exactly 0 or 1, so the decision alone reveals the colour (flagged =
green, unflagged = red). This works even in binary mode and against a minimum
total-word-count rule, because padding with repeats keeps the score at 0 or 1.

**Forgery under the three configurations.** Eligible: 3 of the 5 selected
(EW001, EW004, EW010; EW007, EW009 are false positives). The detector was
flagged on **1/3** (EW004); **usable forgeries 0/3** — EW004's forged text
flipped the detector but needed 10 word changes and was judged not readable.

| Config | Response | Rate limit | Prep queries (EW004) | Edit | Elapsed (s) | Flagged? | Usable? |
|---|---|---|---|---|---|---|---|
| A | score | none | 52 | 1 | 0.03 | yes | no |
| B | score | 20/60 s | 52 | 1 | 120 | yes | no |
| C | binary | 20/60 s | 52 | 1 | 120 | yes | no |

The rate limit (B, C) added ~120 s of waiting but required the **same number of
queries** as A. Configuration C shows that hiding the score does **not** stop
colour learning: it depends only on the yes/no decision. The verdict is the same
across A/B/C because the forged text is identical (configs differ only in
response mode and rate limit). Preparation queries: EW001 32, EW004 52, EW010 24.

## 5. Key access vs query access

On the shared eligible passages (EW001, EW004, EW010), both forgeries flipped
the detector only on EW004. But the key-access forgery of EW004 was **usable**
(1 word changed, readable), while the query-access forgery of the same passage
was **not** (10 words changed, not readable). Key access bought *quality*, not
reach: the query attacker learned the colours fine (24–52 queries), and the
limiting factor for both was meaning-preserving vocabulary.

## 6. Small samples and what remains untested

Each comparison uses at most 5 eligible passages (forgery: 3). With so few
passages the rates (3/5 removal, 2/8 key forgery, 0/3 usable query forgery)
carry wide uncertainty and are indicative only. What is robust across passages:
character changes never work; colour disclosure works even in binary mode; and
the rate limit adds time, not queries. Untested: other corpora,
context-dependent colouring, richer attacker vocabularies, automated paraphrase.

## 7. Conclusions

- **Removal is easy:** a query-only attacker removed the watermark from 3/5
  flagged passages with 6–8 word changes that passed human review.
- **Usable forgery is harder here:** query-only forgery produced no usable fake
  (0/3) and key forgery only 2/8 — both limited by vocabulary, not by any
  defence. A larger synonym set would likely forge more.
- **The detector's own checks do not stop the query attacks:** colour
  disclosure works in binary mode, and the rate limit only raises time cost.

A detector flag means only "this text has many green words." It is not proof of
authorship, and both removal and forgery are feasible — the basis of our policy
recommendation (separate memo).

## Ethics and conduct

All attacks ran against our own local service using public-domain Project
Gutenberg texts. No real author is accused and no real service was tested. The
key is a demonstration key.

## References

Kirchenbauer et al. (2023), *A Watermark for Large Language Models*.
Jovanović et al. (2024), *Watermark Stealing in Large Language Models*.
Project Gutenberg source texts (see `config/sources.json`).

## Contribution statement

| Member | Milestone 2 work | Commits |
|---|---|---|
| Navya | Service, driver, CLI; Attack 1 (removal) and Attack 3 (query forgery); attack analysis | [a741a23], [25e3da6] |
| Karthik | Attack 2 (key forgery); blind quality checks; policy memo | [6b946a9], [80a6ee7], [927c1a2]  |
