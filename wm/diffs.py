"""Changed-word counting (used for watermarking now and attacks in Milestone 2).

Method: tokenize both versions with the project rules (so case-only or
punctuation-only edits do not count), align the two normalized word sequences
with difflib.SequenceMatcher (autojunk disabled), and for every non-equal
opcode count max(len(old span), len(new span)). A one-for-one substitution
counts 1; inserting or deleting a word counts 1; replacing 2 words with 3
counts 3.
"""

from __future__ import annotations

import difflib

from .textproc import normalized_words


def changed_word_count(before: str, after: str) -> int:
    a, b = normalized_words(before), normalized_words(after)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    return sum(
        max(i2 - i1, j2 - j1)
        for tag, i1, i2, j1, j2 in sm.get_opcodes()
        if tag != "equal"
    )


def changed_pairs(before: str, after: str) -> list[tuple[str, str]]:
    """Human-readable list of (old words, new words) for each changed span."""
    a, b = normalized_words(before), normalized_words(after)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    return [
        (" ".join(a[i1:i2]), " ".join(b[j1:j2]))
        for tag, i1, i2, j1, j2 in sm.get_opcodes()
        if tag != "equal"
    ]
