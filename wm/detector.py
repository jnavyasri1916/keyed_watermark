"""The detector: green_fraction = green occurrences / total occurrences.

A document is flagged when green_fraction > threshold (strictly greater).
The comparison uses exact rational arithmetic (fractions.Fraction), so a score
of exactly 0.60 against a threshold of "0.60" is reliably UNflagged; floating
point would make e.g. 3/5 > 0.6 depend on rounding.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction

from .keys import word_color
from .textproc import EmptyInputError, normalized_words


def as_fraction(threshold) -> Fraction:
    """Parse a threshold given as str ('0.60'), int, Fraction or float.

    Strings are parsed exactly; floats go through repr() so 0.6 means 3/5.
    """
    if isinstance(threshold, Fraction):
        t = threshold
    elif isinstance(threshold, float):
        t = Fraction(repr(threshold))
    else:
        t = Fraction(str(threshold))
    if not (0 <= t <= 1):
        raise ValueError(f"threshold must be in [0, 1], got {threshold}")
    return t


@dataclass
class Detection:
    green: int                 # green word occurrences
    total: int                 # all word occurrences (repeats counted)
    distinct: int              # distinct normalized words
    distinct_green: int        # distinct normalized words that are green
    fraction: Fraction         # exact green fraction
    threshold: Fraction
    flagged: bool
    counts: Counter = field(repr=False, default_factory=Counter)

    @property
    def score(self) -> float:
        return float(self.fraction)

    def to_dict(self, include_counts: bool = False) -> dict:
        d = {
            "green": self.green,
            "total": self.total,
            "distinct": self.distinct,
            "distinct_green": self.distinct_green,
            "green_fraction": round(float(self.fraction), 6),
            "green_fraction_exact": f"{self.fraction.numerator}/{self.fraction.denominator}",
            "threshold": str(float(self.threshold)),
            "flagged": self.flagged,
        }
        if include_counts:
            d["counts"] = dict(self.counts)
        return d


def detect(text: str, key: bytes, threshold) -> Detection:
    """Score `text` under `key`. Raises EmptyInputError if it has no words."""
    thr = as_fraction(threshold)
    words = normalized_words(text)
    if not words:
        raise EmptyInputError("input contains no words under the tokenization rules")
    counts = Counter(words)
    colors = {w: word_color(w, key) for w in counts}
    green = sum(c for w, c in counts.items() if colors[w] == 1)
    frac = Fraction(green, len(words))
    return Detection(
        green=green,
        total=len(words),
        distinct=len(counts),
        distinct_green=sum(colors.values()),
        fraction=frac,
        threshold=thr,
        flagged=frac > thr,
        counts=counts,
    )
