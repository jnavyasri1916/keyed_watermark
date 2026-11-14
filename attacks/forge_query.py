"""Attack 3 — forge a watermark using detector queries (Section 5.2).

ACCESS: query-only. We never touch the key. We learn colours through the
service and reuse them across passages within one configuration.

learn_color: submit ONE word repeated many times. The green fraction of that
text is 0 (word red) or 1 (word green), nothing in between, because every
occurrence shares one colour. For any threshold 0 <= t < 1 the decision alone
reveals the colour: flagged => 1 => green; unflagged => 0 => red. So this
leaks the colour even in BINARY mode (configuration C), and a minimum
total-word-count rule does not help, since we can pad with repeats of the same
word and the score is still 0 or 1.

forge_with_queries: learn the colour of each original word and of candidate
synonyms, then replace red words with green synonyms. Preparation queries
(colour learning) and editing queries (checking the evolving text) are counted
separately; learned colours are reused across passages in the configuration.
"""

from __future__ import annotations

from attacks.base import Budget, BudgetExceeded, match_case
from wm.diffs import changed_word_count
from wm.synonyms import load_synonyms
from wm.textproc import tokens

_SYN = None


def _synonyms():
    global _SYN
    if _SYN is None:
        _SYN = load_synonyms()
    return _SYN


def learn_color(client, word: str, budget: Budget, repeats: int = 50) -> int:
    """Return 1 (green) or 0 (red) for one normalized word, via one query."""
    probe = " ".join([word] * repeats)
    r = client.detect(probe)
    budget.spend_query()
    return 1 if r.flagged else 0


def forge_with_queries(client, original_text: str, budget: Budget,
                       learned: dict | None = None) -> dict:
    syn = _synonyms()
    learned = dict(learned or {})
    prep = 0
    edit = 0

    def colour(w):
        nonlocal prep
        if w not in learned:
            learned[w] = learn_color(client, w, budget)
            prep += 1
        return learned[w]

    canon, toks = tokens(original_text)
    out = canon
    flagged = False
    try:
        # decide replacements using only learned colours
        replacements = {}
        for i, t in enumerate(toks):
            if t.norm in syn and colour(t.norm) == 0:
                for alt in syn[t.norm]:
                    if colour(alt) == 1:
                        replacements[i] = alt
                        break
        for i in sorted(replacements, reverse=True):
            t = toks[i]
            out = out[:t.start] + match_case(t.surface, replacements[i]) + out[t.end:]
        r = client.detect(out)      # editing query: check the forged text
        budget.spend_query()
        edit += 1
        flagged = r.flagged
    except BudgetExceeded:
        pass

    return {"text": out, "flagged": flagged,
            "changed_words": changed_word_count(original_text, out),
            "prep_queries": prep, "edit_queries": edit, "learned": learned}
