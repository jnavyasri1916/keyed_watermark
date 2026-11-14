"""Attack 1 — remove the watermark using detector queries (Section 5.2).

ACCESS: query-only. We receive a ServiceClient and never touch the key, the
colours, or the watermarking records. We use only the detector's response.

Two variants, each from a FRESH copy of the watermarked output:

  * word_substitution  — score-guided greedy search. We don't know which words
    are green, so we try meaning-preserving synonyms and keep a swap only when
    the detector's reported green fraction goes DOWN (which means we replaced a
    green word with a red synonym). We stop as soon as the output is unflagged
    or the budget is spent. This runs under configuration B (score + limit).
  * character_changes  — case, punctuation and zero-width, each tested once.
    Prediction from docs/word_processing.md: the detector NORMALIZES all three
    away (casefold; spaces are not word characters; Cf zero-width characters are
    deleted), so none of them should change the decision. We submit them to
    confirm the prediction — a documented failure is still a full-credit result.

Success = detector returns UNFLAGGED and the edited text passes the blind
quality check against both the watermarked input and the original prose.
"""

from __future__ import annotations

from attacks.base import CHAR_CHANGES, Budget, BudgetExceeded, match_case
from wm.diffs import changed_word_count
from wm.synonyms import load_synonyms
from wm.textproc import tokens

_SYN = None


def _synonyms():
    global _SYN
    if _SYN is None:
        _SYN = load_synonyms()
    return _SYN


def word_substitution(client, watermarked_text: str, budget: Budget) -> dict:
    syn = _synonyms()
    current = watermarked_text
    r = client.detect(current)          # first look does not count against edits
    cur_score = r.score                 # score mode (config B); None would mean binary
    try:
        improved = True
        while r.flagged and improved:
            improved = False
            canon, toks = tokens(current)
            for i, t in enumerate(toks):
                if t.norm not in syn:
                    continue
                for alt in syn[t.norm]:
                    budget.check_time()
                    cand = canon[:t.start] + match_case(t.surface, alt) + canon[t.end:]
                    cr = client.detect(cand)
                    budget.spend_query()
                    if not cr.flagged:
                        return _result(watermarked_text, cand, True, budget)
                    if cur_score is not None and cr.score < cur_score - 1e-12:
                        current, cur_score, r = cand, cr.score, cr
                        improved = True
                        break   # accept and re-tokenize from the new text
                if improved:
                    break
    except BudgetExceeded:
        pass
    r = client.detect(current)
    return _result(watermarked_text, current, not r.flagged, budget)


def _result(before, after, unflagged, budget):
    return {"text": after, "unflagged": unflagged, "queries": budget.queries,
            "changed_words": changed_word_count(before, after)}


def character_changes(client, watermarked_text: str, budget: Budget) -> dict:
    # Prediction: all three are normalized away, so each stays FLAGGED.
    results = {}
    for name, fn in CHAR_CHANGES.items():
        try:
            budget.check_time()
            cand = fn(watermarked_text)
            r = client.detect(cand)
            budget.spend_query()
            results[name] = {"text": cand, "unflagged": not r.flagged,
                             "predicted_unflagged": False}
        except BudgetExceeded:
            results[name] = {"text": watermarked_text, "unflagged": False,
                             "predicted_unflagged": False, "note": "budget exceeded"}
    return results
