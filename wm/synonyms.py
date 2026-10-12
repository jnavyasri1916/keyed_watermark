"""Hand-built synonym list loader.

File format (data/synonyms.txt), one entry per line:

    big, large, great          # a group: every word may replace every other
    said -> remarked, replied  # one-way: "said" may become the others, not back
    # comment lines and blank lines are ignored

Words must be single words under the tokenization rules and are stored in
normalized (casefolded) form. Order within a group/list is preference order:
earlier alternatives are tried first.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from .textproc import normalized_words

DEFAULT_SYNONYMS = Path("data/synonyms.txt")


def _check_word(w: str, path: Path, lineno: int) -> str:
    parts = normalized_words(w)
    if len(parts) != 1:
        raise ValueError(f"{path}:{lineno}: '{w}' is not exactly one word under the rules")
    return parts[0]


def load_synonyms(path: Path = DEFAULT_SYNONYMS) -> dict[str, list[str]]:
    path = Path(path)
    table: dict[str, list[str]] = {}

    def add(src: str, alts: list[str]) -> None:
        lst = table.setdefault(src, [])
        for a in alts:
            if a != src and a not in lst:
                lst.append(a)

    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "->" in line:
            left, right = line.split("->", 1)
            src = _check_word(left.strip(), path, lineno)
            alts = [_check_word(x.strip(), path, lineno) for x in right.split(",") if x.strip()]
            add(src, alts)
        else:
            group = [_check_word(x.strip(), path, lineno) for x in line.split(",") if x.strip()]
            for w in group:
                add(w, group)
    return table


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
