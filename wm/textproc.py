"""Tokenization and normalization rules (Section 2 of the project spec).

These rules are used by BOTH the watermarker and the detector, so a word means
exactly the same thing in both places. Bump RULES_VERSION whenever a rule
changes; the frozen settings record it and evaluation refuses to run if the
rules changed after the settings were frozen.

Rules, applied in this order (see docs/word_processing.md for the rationale):

1. Unicode NFKC normalization. Compatibility characters become their plain
   forms: the "fi" ligature becomes "fi", full-width letters become ASCII,
   non-breaking spaces become spaces.
2. Apostrophe unification. Typographic apostrophes and primes
   (U+2018, U+2019, U+02BC, U+2032, U+FF07) become ASCII "'".
3. Format-character removal. Every character in Unicode category "Cf"
   is deleted: zero-width space U+200B, zero-width non-joiner U+200C,
   zero-width joiner U+200D, word joiner U+2060, byte-order mark U+FEFF,
   soft hyphen U+00AD and the bidi controls. They are invisible, so deleting
   them makes the detector see what a human reader sees.
4. Tokenization. A word is a maximal run of Unicode letters or digits,
   optionally joined by single internal apostrophes:
       [^\\W_]+(?:'[^\\W_]+)*
   Consequences: "don't" and "o'clock" are one word; "well-known" is two
   words; leading/trailing quote marks are dropped; punctuation and
   underscores (Gutenberg italics markup) are separators; "1847" is a word.
5. Case folding with str.casefold(): "Book", "BOOK" and "book" are one word;
   German "ß" folds to "ss".

Steps 1-3 together are `canonicalize`; steps 4-5 produce normalized words.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

RULES_VERSION = "wordrules-v1"

_APOSTROPHES = {
    "‘": "'",  # left single quotation mark
    "’": "'",  # right single quotation mark (typographic apostrophe)
    "ʼ": "'",  # modifier letter apostrophe
    "′": "'",  # prime
    "＇": "'",  # full-width apostrophe (NFKC already maps this)
}
_APOS_TABLE = str.maketrans(_APOSTROPHES)

WORD_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)*")


class EmptyInputError(ValueError):
    """Raised when a text contains no words under the rules above."""


def canonicalize(text: str) -> str:
    """Steps 1-3: NFKC, apostrophe unification, removal of Cf characters."""
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_APOS_TABLE)
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf")


def normalize_word(surface: str) -> str:
    """Step 5 applied to one already-tokenized surface word."""
    return surface.casefold()


@dataclass(frozen=True)
class Token:
    surface: str      # the word as it appears in the canonical text
    norm: str         # normalized form passed to word_color
    start: int        # character offsets into the canonical text
    end: int


def tokens(text: str) -> tuple[str, list[Token]]:
    """Return (canonical_text, tokens with offsets into canonical_text)."""
    canon = canonicalize(text)
    toks = [
        Token(m.group(), normalize_word(m.group()), m.start(), m.end())
        for m in WORD_RE.finditer(canon)
    ]
    return canon, toks


def normalized_words(text: str) -> list[str]:
    """All normalized word occurrences, in order (repeats included)."""
    return [t.norm for t in tokens(text)[1]]


def word_count(text: str) -> int:
    return len(normalized_words(text))
