# Local detection service and attacks (Milestone 2)

`wm/service.py` wraps the frozen Milestone 1 detector behind five access
controls; `wm/service_cli.py` is the command-line client; `wm/driver.py` is the
trusted experiment driver; `attacks/` holds the three attacks; `run_attacks.py`
runs them and records measurements to `results/attacks/`.

## The five controls (spec 5.1)

| Control | Where | Notes |
|---|---|---|
| Authentication | `add_account`, `_authenticate` | Random `token_urlsafe(24)` bearer tokens. |
| Authorization | `ROLES`, `_authorized` | submitter → detect; auditor → detect + read_metadata. |
| Logging | `_log` | account, timestamp, outcome, rate-limit status. **No document text.** |
| Rate limiting | `RateLimiter` | per-account fixed window, counters persisted to `rate.json`. |
| Response modes | `mode`, `Response` | score → green fraction (4 dp) + decision; binary → decision only. |

**Why the log omits document text:** a stored corpus of submissions would be a
standing privacy breach and subpoena target, while a detector flag proves
nothing about authorship; the log keeps only what an auditor needs (who, when,
outcome, throttled?).

**Why binary mode hides the score everywhere:** if the score reached the log,
an auditor could recover what binary mode is meant to hide, defeating
configuration C of Attack 3.

**Score precision:** `SCORE_DIGITS = 4`; more digits would leak per-swap changes.

## Security boundary (spec 5.1, 5.2)

The key is stored in a name-mangled private attribute; no method exposes it, the
colours, the clock, the log, or the counters. Query-access attacks receive only
a `ServiceClient` (method: `detect`). The driver owns the simulated clock and may
compute true scores via the key for analysis, but never hands either to
query-access attacks. The key-access attack additionally receives the key bytes.

## Configurations for Attack 3

| Config | Response | Rate limit |
|---|---|---|
| A | score | none |
| B | score | 20 / 60 s |
| C | binary | 20 / 60 s |

When a rate-limited attacker (B, C) is throttled, `run_attacks.PatientClient`
has the **driver** advance simulated time by one window and retries — modelling
the attacker waiting. This adds elapsed time without adding required queries,
and the attacker never advances the clock itself.

## The three attacks (spec 5.2)

* **Attack 1 — removal** (`attacks/removal.py`, query-only): `word_substitution`
  is a score-guided greedy search keeping only swaps that lower the green
  fraction; `character_changes` tests case/punctuation/zero-width and predicts
  (correctly) that the word rules normalize all three away.
* **Attack 2 — key forgery** (`attacks/forge_key.py`, key-access): compute
  colours locally, replace just enough red words with green synonyms to cross
  the threshold; the same operation as legitimate watermarking.
* **Attack 3 — query forgery** (`attacks/forge_query.py`, query-only):
  `learn_color` submits one word repeated ~50× — the score is 0 or 1, so even a
  yes/no answer reveals the colour (works in binary mode and against a minimum
  word-count rule); `forge_with_queries` reuses learned colours to substitute.

## Quality check (spec 5.2)

`run_attacks.py` records whether the detector was fooled. Success also requires
the **blind quality check**: a teammate who did not produce the output reviews
it for meaning and readability, recorded in each measurement's
`quality_meaning` / `quality_readable` fields.
