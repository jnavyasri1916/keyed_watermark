# Milestone 1 Report — Keyed Text Watermarking

*Team: … · Repository: … · Key fingerprint: (from `config/frozen_settings.json`)*

> Template. Fill every `[…]` from `results/evaluation/eval-v1/summary.md`.
> Keep to 6 pages excluding references and the contribution statement.
> Rubric points are noted beside each section.

## 1. Detector (10 pts)

**Scheme.** A 32-byte random key `K` colours each normalized word with
`HMAC-SHA256(K, word)[-1] & 1` (1 = green). Score = green occurrences / all
occurrences; flag when score **>** threshold. Comparison uses exact fractions,
so a score equal to the threshold is unflagged (unit test
`test_equal_to_threshold_is_unflagged`). Text with no words raises
`EmptyInputError` (CLI exit status 2). The detector reports total and
distinct word counts.

**Word processing.** Summarize `docs/word_processing.md`: NFKC → apostrophe
unification → delete Unicode `Cf` characters → tokenize
`[^\W_]+(?:'[^\W_]+)*` → casefold. Give one example each for case,
punctuation and Unicode.

**Watermarking procedure.** Hand-built synonym list (`data/synonyms.txt`,
[N] source words), round-robin red→green substitution, capitalization kept,
[auto / interactive with editor-typed words]. Target [0.xx] (strictly above
threshold [0.xx]); stopping rule: [copy from frozen settings].

## 2. Evaluation (15 pts)

**2.1 Data and split (5).** [315] passages from [N] public-domain books
(table in summary §1). Books, not passages, were assigned to sides, so no
book appears in both sets. The split and the choice of the 5 query-forgery
passages ([ids]) were made by `build-passages`, which never loads the key, so
they were fixed before any score existed. Seed: [seed].

**2.2 Calibration and threshold choice.** Paste the sweep table (summary §2).
Explain the choice using the counts, e.g. "At 0.60, [k]/150 unmarked passages
were flagged and [m]/5 watermarking outputs were unflagged; at 0.65 …; we
chose […] because …". List each calibration run and what changed between
runs (`results/calibration/cal-*`).

**2.3 Results with fixed settings (5).**

| Measurement | Result |
|---|---|
| Unmarked false-positive rate | [k]/150 = [x]% |
| Detection rate on watermarking outputs | [d]/10 |
| Usable watermarking success rate | [u]/10 |
| Attempts that reached the target | [r]/10 |

Paste the per-passage table (summary §4) including failures, outputs that
changed meaning and outputs that missed the target. State the changed-word
counting method (difflib alignment of normalized words).

**Quality check.** Reviewer [name] did not edit the passages and saw only a
shuffled packet of original/edited pairs with random ids (`review-pack`), no
scores or flags. Bias to discuss: the reviewer knows edits are synonym swaps
and may look for them (harsher) or may accept slightly awkward wording because
they know the project (more lenient); one reviewer's standard is not a
reader's standard.

**2.4 Length, repetition and uncertainty (5).**

* Length table (summary §3): flagged/tested per group, mean and SD of scores.
  Short passages have fewer effective words, so their scores spread more and
  they are flagged more often.
* Repetition example (summary §5): passage [id], [N] words / [D] distinct;
  "[word]" alone is [x]% of the words, so one colour decision moves the score
  by [y]. Repeating one word 1000 times scores exactly 0 or 1.
* Key-level bias: the 15 most common words are [x]% of all text and their
  colours are fixed for this key ([list green ones]); this shifts every
  passage's score the same way, so passages are not independent coin flips.
* Uncertainty: [k]/150 flagged; exact one-sided 95% upper bound [x]% (rule of
  three gives 2.0% when k = 0). The source-cluster bootstrap interval
  [a–b]% is wider because passages from the same book share vocabulary;
  with only [N] evaluation books the effective sample is closer to [N] than to 150.
* Annual false flags: at [volume] submissions/year, [point] expected
  (≤ [upper] at the 95% bound). Our passages are 19th/early-20th-century
  published prose; modern submissions differ in vocabulary and length.

## 3. Threat model (20 pts)

All entries are **predictions** unless marked *measured*. Milestone 2 tests
the three cells marked ★.

| Goal \ Access | None (algorithm only) | Query (detector responses) | Key (computes colours locally) |
|---|---|---|---|
| **Removal** | *Attack:* blind paraphrase: rewrite many words; each changed word lands green or red at random, so the score drifts toward the unmarked mean (≈ [0.5x]). Character tricks (case, punctuation, Cf zero-width) predicted to fail because the rules remove them. *Cost:* 0 queries; to move a passage from [0.70] to below [0.60] needs roughly [n] changed words with no feedback. *Quality:* heavy rewriting hurts meaning. *Defense:* threshold margin; human paraphrase is costly; quality check. | ★ *Attack:* submit the text, swap words, keep swaps that lower the score (score mode) or flip the decision (binary mode). Character tricks tested separately. *Cost:* about one query per tried swap; ~[n] queries for [k] swaps; binary mode gives feedback only at the boundary. *Quality:* targeted, few words changed. *Defense:* rate limits, binary responses, per-account budgets, logging repeated near-duplicate submissions. | *Attack:* change only green words to red synonyms, verified offline; minimal edits. *Cost:* 0 queries; ~[n] substitutions. *Quality:* best of the three. *Defense:* none inside the scheme; key secrecy and rotation. |
| **Forgery** | *Attack:* guess: frequent function words decide much of the score, but without colours the attacker cannot steer. *Cost:* 0 queries, success ≈ the false-positive rate. *Quality:* unaffected. *Defense:* low false-positive threshold. | ★ *Attack:* learn colours by submitting one word repeated (score = 0 or 1; works even in binary mode), then substitute green synonyms. *Cost:* 1 query per word learned; ~[n] for a passage's red words + candidate synonyms. *Quality:* as for keyed watermarking. *Defense:* minimum distinct-word count, rejecting low-diversity inputs, rate limits, accounts tied to identity, monitoring. | ★ *Attack:* exactly the legitimate watermarking procedure. *Cost:* 0 queries, same effort as our watermarking ([x] changed words). *Quality:* same as ours. *Defense:* none once the key leaks; forged and genuine marks are indistinguishable. |

**Key distribution.** Only the operator's watermarking service holds the key;
detection runs as a service, not as a distributed library, because anyone
who can detect locally can compute colours and forge or remove marks. Users
submit queries through authenticated, rate-limited accounts. The operator
sees the full submitted text during detection, so retention must be limited
(log metadata, not text). An independent reviewer can check a disputed
result by receiving the key under escrow (or the per-word colours of the
disputed text only) and re-running the published, deterministic rules;
releasing per-word colours discloses part of the key's function.

**Context dependence.** If a word's colour depends on the preceding token(s),
(a) the repeated-word trick reveals only the colour of the pair (w, w), not of
w in general, so learning colours needs a query per context pair — far more
queries; (b) substitutions also change the colour of the *next* word, so each
edit has two effects and attackers must re-score more often; (c) removal by
paraphrase works even better, because changing one word re-randomizes its
neighbour too; (d) our hand-built synonym watermarking becomes harder for the
same reason.

**Digital signatures.** A signature over the exact bytes proves the holder of
the private key signed that text and that it has not changed since. Any edit,
even one character, breaks it (no robustness), and stripping it is trivial
(delete the signature) but cannot be confused with a valid one; forgery
requires the private key, and verification uses a public key, so verifiers
cannot forge. A watermark survives light editing and travels inside the
text, but detection and forging use the same secret key, it can be
removed by paraphrase, and a positive result shows only an unusual fraction
of green words — not who wrote the text. Neither establishes authorship:
a signature shows who signed, not who composed. If a signing key leaks, its
certificate is revoked and earlier signatures can be timestamped; if a
watermark key leaks, all past and future marks become forgeable.

## 4. Limitations and ethics

Single key; [N] books from one era and register; one reviewer; small samples
(10 watermarking attempts); automated synonym choices. All texts are public
domain; no real person is accused; the key is a demonstration key.

## References

Kirchenbauer et al. (2023), *A Watermark for Large Language Models*. Project
Gutenberg texts listed in `config/sources.json`.

## Contribution statement

| Member | Work | Commits |
|---|---|---|
| … | … | links |
