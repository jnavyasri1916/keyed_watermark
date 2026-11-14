# Policy Memo — Keyed Text Watermarking Detection Service

**To:** [operator, e.g. "Academic Integrity Office, Example University"]
**From:** Navya and Karthik
**Date:** [date]
**Re:** Whether and how to deploy the keyed word-watermark detection service

> This is a complete draft built from your measured results. Replace the two
> numbers marked **[from summary.md]** with your Milestone 1 figures, adjust the
> wording to your own voice, and delete these quoted lines. Keep to 2 pages.

## 1. Recommended use

We recommend **against deploying this detector as evidence of authorship or as
the basis for any disciplinary or grading decision.** Our own results show why:

- A query-only attacker removed the watermark from **3 of 5** flagged passages
  with 6–8 word changes that a blind reviewer judged to preserve meaning and
  readability (Attack 1).
- A watermark can be **forged**: with the key, 2 of 8 unmarked passages were
  made to flag (Attack 2), and the same was achieved through detector queries
  alone (Attack 3). A flag therefore does not establish who wrote a text, or
  even that the legitimate service produced the mark.
- **2 of 10** unmarked originals were already flagged — false positives — before
  any attack.

A defensible use is a **low-stakes, advisory signal** that prompts a human to
look more closely, never an automated or accusatory one. We would refuse any use
that treats a flag as proof: misconduct findings, grade penalties, or public
accusations.

## 2. Detection errors

| Quantity | Value |
|---|---|
| Threshold | 0.65 (flag when green fraction > 0.65) |
| Unmarked evaluation passages flagged | **[from summary.md: k/150]** |
| False-positive rate | **[from summary.md: x%]** |
| 95% upper bound on the rate | **[from summary.md: x%]** |
| Assumed annual unmarked submissions | [choose, e.g. 10,000] |
| Expected false flags per year | [volume × rate] |
| Expected false flags per year (95% upper bound) | [volume × upper bound] |

Our test passages are 19th / early-20th-century public-domain prose. Real
submissions (modern student or workplace writing) differ in vocabulary and
length, so the true false-positive rate could be higher or lower; the annual
estimate above should be read as indicative, not exact.

## 3. Access

Detection runs as an authenticated service, not as a shared library, because
anyone who can detect locally also holds the key and can forge or remove marks.

- **Authentication:** each account has a random bearer token; detection requires
  a valid token.
- **Roles:** *submitter* accounts may request detection; *auditor* accounts may
  also read query metadata. No account can read the key or internal state.
- **Account control:** each additional account increases an attacker's total
  request allowance under the rate limit, so account creation must be
  controlled and tied to an identity. The operator should issue accounts
  sparingly and be able to revoke them.

## 4. Retention

- The request log stores **account, timestamp, outcome, and rate-limit status
  only** — never the submitted document text. In binary-response mode the score
  is not logged either.
- Storing submissions would make the service the largest privacy risk it
  creates: a flag proves little, but a stored corpus of everyone's writing is a
  standing breach and subpoena target.
- Proposed retention: keep metadata for [e.g. 90 days] for abuse and
  rate-limit auditing, then delete. Only auditor accounts may read it.

## 5. Review and appeals

Because a flag is only a statement about the fraction of "green" words, and
because forgery and removal are both possible, an affected person must be able
to contest a flag:

- They are told that a flag was raised and what it means (a word-pattern score,
  not proof of authorship).
- An independent reviewer can re-run the deterministic rules on the disputed
  text to confirm the score, without the result depending on any hidden judgment.
- A flag **alone cannot support a misconduct allegation.** Any such claim
  requires separate evidence — drafts, version history, an interview — exactly
  as it would without the detector.

## 6. Key disclosure

If the secret key is exposed, the operator should:

1. **Stop relying on the detector immediately.** Our Attack 2 shows that anyone
   with the key can forge a mark indistinguishable from a genuine one, and can
   also remove marks.
2. **Rotate to a new key** and re-issue it only to the detection service.
3. **Treat all past results as unreliable:** any earlier flag could have been
   forged, and any earlier non-flag could have been a removed mark. Re-assess
   decisions that relied on the detector.
4. **Notify affected people** and preserve the logs for investigation.

## 7. Assessment of the per-account-key proposal

The proposal — give each account its own key and test a document against all
keys to find the "author" — should **not** be adopted.

- **Tracking:** per-account keys turn the detector into a surveillance tool that
  claims to trace who wrote a document, which it cannot reliably do.
- **Copying:** a document written by one account can be copied and submitted by
  another; a key match shows which key marked the text, not who authored it.
- **Forgery:** anyone holding an account's key (Attack 2) can forge that
  account's mark and frame them.
- **False positives multiply:** testing one document against N keys raises the
  chance that *some* key matches by chance. If one key has a false-positive rate
  p, testing N keys pushes the chance of at least one false match toward
  roughly **N × p** for small values (e.g. p = [from summary.md] and N = [number
  of accounts] gives ≈ [N×p]). With many accounts this becomes unacceptably
  high.

A single key with strict access control and human review of any flag is safer
than many keys used to point at individuals.

## References

Kirchenbauer et al. (2023), *A Watermark for Large Language Models*. [others]

## Contribution statement

[Who wrote which sections, with commit links — outside the 2-page limit.]
