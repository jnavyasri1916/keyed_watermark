"""Attack 2 — forge a watermark using the key (Section 5.2).

ACCESS: key-access. We may compute colours locally with word_color(w, key).
This is the same operation as legitimate watermarking, which is the point:
after the key leaks, a forged mark is indistinguishable from a genuine one.

Method: compute the green fraction locally; replace just enough red words with
green synonyms to push it above the threshold, spread across distinct word
types to keep the edits light; confirm with one query. Minimizing swaps helps
the forged text pass the blind quality check.
"""

from __future__ import annotations

from collections import defaultdict
from math import floor

from attacks.base import Budget, match_case
from wm.detector import as_fraction
from wm.diffs import changed_word_count
from wm.keys import word_color
from wm.synonyms import load_synonyms
from wm.textproc import tokens

_SYN = None


def _synonyms():
    global _SYN
    if _SYN is None:
        _SYN = load_synonyms()
    return _SYN


def forge_with_key(client, key: bytes, original_text: str, budget: Budget,
                   threshold=None) -> dict:
    if threshold is None:
        import json, pathlib
        threshold = json.loads(pathlib.Path("config/frozen_settings.json").read_text())["threshold"]
    syn = _synonyms()
    thr = as_fraction(threshold)
    canon, toks = tokens(original_text)
    n = len(toks)
    green = sum(word_color(t.norm, key) for t in toks)
    # one more green than the largest count that is still <= threshold
    needed = floor(thr * n) + 1
    to_add = max(0, needed - green)

    # candidate red occurrences (one per occurrence) that have a green synonym,
    # grouped by type and visited round-robin so edits are spread out
    by_type = defaultdict(list)
    for i, t in enumerate(toks):
        if word_color(t.norm, key) == 0 and t.norm in syn:
            greens = [a for a in syn[t.norm] if word_color(a, key) == 1]
            if greens:
                by_type[t.norm].append((i, greens[0]))
    order = []
    rank = 0
    while any(rank < len(v) for v in by_type.values()):
        for v in by_type.values():
            if rank < len(v):
                order.append(v[rank])
        rank += 1

    replacements = dict(order[:to_add]) if to_add else {}
    out = canon
    for i in sorted(replacements, reverse=True):
        t = toks[i]
        out = out[:t.start] + match_case(t.surface, replacements[i]) + out[t.end:]

    r = client.detect(out)      # single confirming query
    budget.spend_query()
    return {"text": out, "flagged": r.flagged, "queries": budget.queries,
            "changed_words": changed_word_count(original_text, out),
            "swaps_attempted": len(replacements), "swaps_available": len(order)}
