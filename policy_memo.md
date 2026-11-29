We recommend using the detector only as an advisory prompt for human review, never as proof of authorship, and rejecting the per-account-key proposal.

1. Recommended use:

We recommend against deploying this detector as evidence of authorship or as the basis for any disciplinary or grading decision. Our own results show why:
• Removal is cheap. A query-only attacker removed the watermark from 3 of 5 flagged passages with 6–8 word changes, which a blind reviewer judged to preserve meaning and readability (Attack 1).
• Forgery is possible. With the key, 2 of 8 unmarked passages were made to flag (Attack 2), and the same was achieved through detector queries alone (Attack 3). A flag therefore shows neither who wrote a text nor that the legitimate service produced the mark.
• Innocent text is flagged. In Milestone 1, 2 of the 10 unmarked originals in the watermarking set (EW007, EW009) were already flagged before anyone edited them.
A defensible use is a low-stakes, advisory signal that prompts a person to look more closely, never an automated or accusatory one. We would refuse any use that treats a flag as proof: misconduct findings, grade penalties or public accusations.

2. Detection errors:

At our frozen threshold, about 1 in 25 innocent submissions would be flagged, which is 400 false flags a year at 10,000 submissions.
| quantity |	value |
|---|---|
| threshold	| 0.65 (flag when green fraction > 0.65) |
| unmarked | evaluation passages flagged	6 / 150 |
| false-positive rate |	4.00% |
| 95% upper bound on the rate (Clopper–Pearson)	 | 7.74% |
| expected false flags per year at 10,000 submissions	| 400 (up to 774 at the 95% bound) |
| expected false flags per year at 50,000 submissions	| 2,000 (up to 3,871 at the 95% bound) |

Our test passages are 19th- and early-20th-century public-domain prose of 30–400 words. Modern student or workplace writing differs in vocabulary and length, so the true rate could be higher or lower; read the annual figures as indicative. Short passages were flagged most often (4 of 50 short versus 1 of 50 medium and 1 of 50 long). Even at the point estimate, hundreds of innocent submissions would be flagged each year, which is why a flag must never be treated as proof.

3. Access:

Detection runs as an authenticated service, not as a shared library, because anyone who can detect locally also holds the key and can forge or remove marks.
• Authentication: each account has a random bearer token, and detection requires a valid token.
• Roles: submitter accounts may request detection; auditor accounts may also read query metadata. No account can read the key or internal state.
• Account control: each extra account raises an attacker's total request allowance under the rate limit, so accounts must be issued sparingly, tied to an identity, and revocable.
• Low-diversity input: submitting one word repeated returns a score of exactly 0 or 1 and reveals that word's colour (Milestone 1: "the" repeated 1,000 times scored 1). The service should reject inputs below a minimum number of distinct words.

4. Retention:

• The request log stores account, timestamp, outcome and rate-limit status only, never the submitted text. In binary-response mode the score is not logged either.
• Storing submissions would make the service its own largest privacy risk: a flag proves little, but a stored corpus of everyone's writing is a standing breach and subpoena target.
• Metadata is kept for 90 days for abuse and rate-limit auditing, then deleted. Only auditor accounts may read it.

5. Review and appeals:

A flag only says that a text has an unusual fraction of "green" words, and both forgery and removal are possible, so an affected person must be able to contest it:
• They are told that a flag was raised and what it means: a word-pattern score, not proof of authorship.
• An independent reviewer can re-run the published, deterministic word rules on the disputed text to confirm the score, so the result does not depend on any hidden judgement.
• A flag alone cannot support a misconduct allegation. Any such claim needs separate evidence, such as drafts, version history or an interview, exactly as it would without the detector.

6. Key disclosure:

If the secret key is exposed, the operator should:
1.  Stop relying on the detector immediately. Attack 2 shows that anyone with the key can forge a mark indistinguishable from a genuine one, and can also remove marks.
2.  Rotate to a new key and give it only to the detection service.
3.  Treat all past results as unreliable: any earlier flag could have been forged, and any earlier non-flag could have been a removed mark. Re-assess decisions that relied on the detector.
4.  Notify affected people and preserve the logs for investigation.


7. Assessment of the per-account-key proposal:

The proposal is to give each account its own key and test a document against every key to find its "author". It should not be adopted.
• Tracking: per-account keys turn the detector into a surveillance tool that claims to trace who wrote a document, which it cannot reliably do.
• Copying: a document marked by one account can be copied and submitted by another; a key match shows which key marked the text, not who wrote it.
• Forgery: anyone holding an account's key can forge that account's mark (Attack 2) and frame its owner.
• False positives multiply: testing one document against N keys raises the chance that some key matches by accident. At our measured 4% per-key rate, the chance of at least one false match is 1 − (1 − 0.04)^N:

|keys tested (N) |	chance an innocent document matches some key
|---|---|
| 2	| 7.8% |
| 10 | 33.5% |
| 25	| 64.0% |
| 100	| 98.3% |


With only ten accounts, about a third of innocent documents would match some key, so the scheme produces more false accusations as accounts grow. A single key with strict access control and human review of every flag is safer than many keys used to point at individuals.

References:

• Kirchenbauer, J., Geiping, J., Wen, Y., Katz, J., Miers, I. and Goldstein, T. (2023). A Watermark for Large Language Models. ICML 2023.
• Clopper, C. J. and Pearson, E. S. (1934). The use of confidence or fiducial limits illustrated in the case of the binomial. Biometrika 26(4).
• Navya and Karthik (2026). Milestone 1 Report: Keyed Text Watermarking, evaluation run eval-v1 (results/evaluation/eval-v1/summary.md).
• Navya and Karthik (2026). Milestone 2 attack results (Attacks 1–3).

Contribution statement:

| member	| work behind this memo	| memo sections |
|---|---|---|
| Navya (P1) |	data split, calibration and threshold choice, all watermarking edits, false-positive measurements and annual estimates |	2 (detection errors), 7 (per-account keys, including the false-match calculation), editing of 1 |
| Karthik (P2) |	detector and word-processing rules, blind quality review of all outputs, threat model	| 3 (access), 4 (retention), 5 (review and appeals), first draft of 1 |
| Both	| attack results and recommendation	| 6 (key disclosure), proofreading to stay within 2 pages |

