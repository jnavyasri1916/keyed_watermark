# Keyed Text Watermarking — Milestone 2 Report

**Team:** ZeroTrace- Navya Sri Jagarlamudi(811387780), Karthik Reddy Mylapurapu(811356790) · 
**Repository:** github.com/jnavyasri1916/keyed_watermark
**Detector settings (frozen from Milestone 1):** threshold 0.65 (flag when green
fraction > 0.65); word rules `wordrules-v1`; one 32-byte HMAC key.


## 1. The detection service (Section 5.1)

We wrapped the frozen Milestone 1 detector with a local service (`wm/service.py`) via command-line client (`wm/service_cli.py`). The attack experiments are orchestrated by a trusted experiment driver (`wm/driver.py`). The service has five controls:

- **Authentication.** Every account has a random bearer token (`secrets.token_urlsafe(24)`). Without a valid token, it will not be detected.
  token is rejected.
Two roles: submitter can request detection, auditor can read the query metadata. There is no role that can read the key or internal state.
- **Logging.** For each request, they add account, timestamp, outcome and rate-limit status to a log. In the document-text mode, the document text is never stored and for the binary-response mode, the score is never logged.
- **Rate limiting.** Fixed window allowance per account (20 requests / 60 s), counters are persisted to disk, (rate.json) allowing them to be retained after the client re-starts. Experiments can be performed using time from an injected clock.
The following are the possible response modes: *score* provides the green fraction (4 decimal places) and the decision, and *binary* provides the decision alone.

**Security boundary.** The key is stored in private attribute mangled with the name, and none of its methods expose it, the per-word colours, the clock, the log or the counters. A query-access attack code is only passed a `ServiceClient` with only a `ServiceClient.detect` method. Simulated clock is owned by driver who can compute the true scores for analysis, but never passes key and/or true scores to query-access attacks. The key bytes are also sent to the key-access attack.

**Demonstrative behaviour** An invalid credential is rejected; a submitter is denied the right to `read_metadata;` the rate limit blocks the 4th request and keeps blocking it even after the restart of a service (counter persisted); the auditor's metadata view includes account, timestamp, outcome and rate-limit status, but no document text. When more accounts are added to an attacker's account, the amount of requests they can make increases. Creation of additional accounts must be controllable and reversible.

**Configurations for Attack 3**: A = score, no limit; B = score, 20/60 s limit;
C = binary, 20/60 s limit.

## 2. Attack 1 — Removal (query access)

**Eligibility.**The removal begins from a watermarked output, which has been flagged. Five of the 10 outputs were flagged (EW004, EW006, EW007, EW008, EW009) and the other 5 were never flagged during Milestone 1 watermarking so there was no output to remove.

**Word substitution.** The attacker asks the score service and only records the synonyms with the same meaning that reduce the green fraction.

| Passage | Start | Final | Removed? | Queries | Changed words | Quality (meaning/readable) |
|---|---|---|---|---|---|---|
| EW004 | 0.703 | 0.665 | no | 101 | 6 | y/y |
| EW006 | 0.701 | 0.650 | **yes** | 63 | 6 | y/y |
| EW007 | 0.706 | 0.643 | **yes** | 82 | 8 | y/y |
| EW008 | 0.705 | 0.660 | no | 98 | 7 | y/y |
| EW009 | 0.703 | 0.649 | **yes** | 54 | 8 | y/y |

Each flagged output was removed successfully with a blind quality check, and with 6-8 word changes and 54-82 queries. Both failures got stuck at ~100 queries near 0.66, before reaching the threshold.

**Character changes.** Each of the three test types (case, punctuation, insertions, all zero-width) had its own copy of the document.

The results are shown, with successes / eligible, and their effect on the score.

| Test | Successes / eligible | Effect on score |
|---|---|---|
| Case | 0/5 | none (final = start) |
| Punctuation | 0/5 | none |
| Zero-width | 0/5 | none |

We hypothesized that all of them would fail, since they all fold case, interpret spaces as non-word characters and remove Unicode `Cf` zero-width characters before scoring. Confirmed: In all cases, the green fraction remained the same.

**Overall removal rate (word-sub or any character test): 3/5.**


## 3. Attack 2 — Forgery with the key

The attacker does local computation of the colours, and changes only a few red words to green synonyms to get past the threshold. Valid originals: 8 of 10 (flagged but invalid (false positives): EW007 and EW009)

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


The key forgery resulted in **2/8** useable forgeries (EW004, EW006). The problem wasn't with the knowledge of color, but with the synonym list that the attacker had built, which was not large enough to add in the additional green words in several passages without losing the meaning. Failures landed at 0.55–0.64.

## 4. Attack 3 — Forgery with detector queries

**Colour disclosure:** If you submit the same word, repeated ~50 times, then the colour is simply revealed by the decision (flagged=green, unflagged=red). Even in binary mode, against a minimal number of words per line, it works as long as there are lines padded with repeats; then the score is 0 or 1.

**Eligible:** 3 of the 5 selected (EW001, EW004, EW010; EW007, EW009 are false positive). The detector was flagged on **1/3** (EW004); **usable forgeries 0/3** — The detector flipped on EW004, but required 10 word changes and was not readable.

| Config | Response | Rate limit | Prep queries (EW004) | Edit | Elapsed (s) | Flagged? | Usable? |
|---|---|---|---|---|---|---|---|
| A | score | none | 52 | 1 | 0.03 | yes | no |
| B | score | 20/60 s | 52 | 1 | 120 | yes | no |
| C | binary | 20/60 s | 52 | 1 | 120 | yes | no |

A rate limit (B, C) introduced ~120 s of delay, but used the **same number of query operations** as A; hiding the score did **NOT** prevent colour learning as it is only a yes/no decision. The verdict is the same for all three variants (A, B, C) since they are exactly the same (only the response mode and rate limits are different). Preparation queries: EW001 32, EW004 52, EW010 24.

## 5. Key access vs query access

For both the forgeries, the detector only changed on the shared eligible passages (EW001, EW004, EW010). However, the key-access forgery of EW004 was **usable** (1 word changed, readable), whereas the query-access forgery of the same passage was **not** (10 words changed, not readable). Key access acquired quality, not reach: the query attacker learned the colours fine (24–52 queries) – and for both, limiting was meaning-preserving vocabulary.

## 6. Small samples and what remains untested

At least 5 (and at most 10) eligible passages are used for each comparison (3 forgery). The rates (3/5 removal, 2/8 key forgery, 0/3 usable query forgery) are indicative and have a wide degree of uncertainty due to the few passages. Across passages, what is robust: colour disclosure works, character changes never, rate limit adds time, not queries. Untested: Other corpora, colouring based on context, richer attacker vocabularies and automated paraphrase.

## 7. Conclusions

- **Removal is easy:** An attacker who only queries could remove the watermark from 3/5 passages that passed the human review, with 6–8 word changes.
- **Usable forgery is harder here:** Here, though, the forgery results will be less useful (0/3 for query-only, 2/8 for key-forgery — both due to vocabulary, not defense measures). More words would be more likely to be forged in a larger synonym set.
- **Colour disclosure is not prevented by detector's checks:** colour disclosure is possible in binary mode.- **Rate-limit does not increase time cost with query attacks:*

A detector flag is simply "this text has many green words. Should not be viewed as proof of authorship; removal and forgery are possible (see our policy recommendation in separate memo).

## Ethics and conduct

All attacks were conducted on our local service with public domain Project Gutenberg texts. No actual author is being accused, there's no actual service being tested. A demonstration key is the key.

## References

Kirchenbauer et al. (2023), *A Watermark for Large Language Models*.
Jovanović et al. (2024), *Watermark Stealing in Large Language Models*.
Project Gutenberg source texts (see `config/sources.json`).

## Contribution statement

| Member | Milestone 2 work | Commits |
|---|---|---|
| Navya | Service, driver, CLI; Attack 1 (removal) and Attack 3 (query forgery); attack analysis | [a741a23], [25e3da6] |
| Karthik | Attack 2 (key forgery); blind quality checks; policy memo | [6b946a9], [80a6ee7], [927c1a2]  |
