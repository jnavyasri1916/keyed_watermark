from __future__ import annotations
import time
from dataclasses import dataclass


class BudgetExceeded(Exception):
    pass


@dataclass
class Budget:
    max_queries: int = 100
    max_seconds: float = 15 * 60
    queries: int = 0
    _t0: float | None = None

    def start(self):
        self._t0 = time.monotonic(); return self

    def spend_query(self, n=1):
        self.queries += n
        if self.queries > self.max_queries:
            raise BudgetExceeded(f"query budget {self.max_queries} exceeded")

    def check_time(self):
        if self._t0 is not None and time.monotonic() - self._t0 > self.max_seconds:
            raise BudgetExceeded("time budget exceeded")

    @property
    def elapsed(self):
        return 0.0 if self._t0 is None else time.monotonic() - self._t0


ZERO_WIDTH = "​"


def change_case(text): return text.swapcase()
def change_punctuation(text): return text.replace(" ", "  ")


def insert_zero_width(text, every=5):
    out = []
    for i, ch in enumerate(text):
        out.append(ch)
        if ch.isalpha() and (i + 1) % every == 0:
            out.append(ZERO_WIDTH)
    return "".join(out)


CHAR_CHANGES = {"case": change_case, "punctuation": change_punctuation,
                "zero_width": insert_zero_width}


def match_case(template: str, word: str) -> str:
    """Give `word` the capitalization of `template`, so substitutions keep case."""
    if len(template) > 1 and template.isupper():
        return word.upper()
    if template[:1].isupper():
        return word[:1].upper() + word[1:]
    return word


def eligible_for_removal(client, watermarked_text):
    return client.detect(watermarked_text).flagged


def eligible_for_forgery(client, original_text):
    return not client.detect(original_text).flagged
