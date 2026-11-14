# Policy Memo — Keyed Text Watermarking Detection Service

**To:** [hypothetical operator, e.g. "Integrity Office, Example University"]
**From:** [Navya and Karthik]
**Date:** [date]
**Re:** Whether and how to deploy the keyed word-watermark detection service

> HOW TO USE THIS SKELETON
> - Fill every `[...]`. Delete these quoted prompt lines before you submit.
> - The memo must be **at most 2 pages** (references and contribution
>   statement don't count).
> - Every number must trace to a file in the repo. Sources are named under each
>   section. Do not state a number from memory.
> - Keep it decision-focused: an operator should be able to act on each section.

---

## 1. Recommended use

> WRITE: One clear recommendation — deploy, deploy only for certain uses, or do
> not deploy — and the uses you would refuse. A recommendation AGAINST
> deployment can earn full marks if your own results justify it.
> BASE IT ON: your false-positive rate (Section 2) and your attack results
> (removal, key forgery, query forgery). Point to the specific results.
> COVER AT LEAST:
> - Is the detector fit to be the sole basis of any decision? (No — a flag only
>   means "many green words"; it is not proof of authorship.)
> - Which uses you refuse (e.g. disciplinary action, grading, accusations) and
>   which, if any, are acceptable (e.g. a low-stakes advisory signal).

[Your recommendation and refused uses.]

## 2. Detection errors

> WRITE: the chosen threshold, the measured error counts, the uncertainty, and
> the annual false-flag estimate.
> SOURCE: results/evaluation/eval-v1/summary.md (Sections 3 and 6) and
> results/evaluation/eval-v1/metrics.json.
> FILL THE TABLE from summary.md:

| Quantity | Value | Source |
|---|---|---|
| Threshold | 0.65 | frozen settings |
| Unmarked passages flagged (false positives) | [k]/150 | summary.md §3 |
| False-positive rate | [x]% | summary.md §3 |
| 95% upper bound on the rate | [x]% | summary.md §3 |
| Assumed annual unmarked submissions | [volume] | you choose |
| Expected false flags per year (point) | [n] | summary.md §6 |
| Expected false flags per year (95% upper bound) | [n] | summary.md §6 |

> THEN WRITE 2–3 sentences: explain that your test passages are 19th/early-20th
> century public-domain prose, so real submissions (modern student/workplace
> text) differ in vocabulary and length, and the true rate could differ in
> either direction.

[Paragraph on what the error numbers mean for this operator.]

## 3. Access

> WRITE: who may submit text and who may inspect logs, and how the service
> enforces it.
> SOURCE: docs/service.md and wm/service.py (roles).
> COVER: random-token authentication; the submitter role (detect only) vs the
> auditor role (detect + read metadata); that detection requires a valid
> account; and how adding more accounts increases an attacker's total request
> allowance (so account creation must be controlled).

[Who gets which role, and how access is enforced.]

## 4. Retention

> WRITE: what data and query metadata are stored, for how long, and who can
> read it.
> SOURCE: docs/service.md ("Why the log omits document text") and wm/service.py
> (the _log method).
> COVER: the log stores account, timestamp, outcome and rate-limit status but
> NOT the document text; in binary mode the score is not logged either; propose
> a retention period and say who (the auditor role) may read the log and why
> storing submissions would itself be a privacy and subpoena risk.

[Retention policy and its justification.]

## 5. Review and appeals

> WRITE: how an affected person can learn the basis of a flag and appeal it, and
> what additional evidence a cheating allegation would require.
> BASE IT ON: the fact that a flag is only a green-word fraction, that forgery
> is possible (your attack results), and that an independent reviewer could
> re-run the deterministic rules on the disputed text.
> COVER: what the person is told; who reviews; that a flag alone cannot support
> an accusation; what other evidence (drafts, process, interview) is needed.

[Appeals process and evidence standard.]

## 6. Key disclosure

> WRITE: what the operator should do if someone obtains the secret key,
> including how to reassess earlier detection results.
> BASE IT ON: your key-forgery attack (Attack 2) — once the key leaks, anyone
> can forge a mark indistinguishable from a genuine one, and can remove marks.
> COVER: stop relying on the detector; rotate to a new key; treat all past
> results as unreliable (forgeable and removable); notify affected people;
> preserve logs.

[Incident response for a leaked key.]

## 7. Assessment of the per-account-key proposal

> WRITE: an assessment of the proposal to give each account its own watermark
> key and test documents against all keys to identify the matching account.
> This is REQUIRED and worth its own marks.
> COVER EACH RISK:
> - Tracking: per-account keys turn the detector into a surveillance tool that
>   can trace who wrote a document.
> - Copying: a document written by one account can be copied by another; the key
>   match shows the key, not the author.
> - Forgery: anyone with an account's key can forge that account's mark (your
>   Attack 2), framing them.
> - False positives: testing against MANY keys multiplies the chance of a chance
>   match — if one key gives a p% false-positive rate, testing N keys raises the
>   chance that SOME key matches roughly toward N×p (your Section 2 rate × number
>   of keys). Give the arithmetic with your measured rate.
> - Conclusion: recommend for or against, with the reason.

[Your assessment of the per-account-key scheme.]

---

## References

[Kirchenbauer et al. (2023); any others you cite.]

## Contribution statement

[Who wrote which sections, with commit links — kept outside the 2-page limit.]
