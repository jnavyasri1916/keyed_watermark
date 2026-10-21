"""Watermark prose by replacing red words with green synonyms (Section 2).

Procedure (all settings live in config/candidate_settings.json during
calibration and are copied into config/frozen_settings.json before evaluation):

1. Tokenize the passage with the project rules and score it.
2. Collect candidates: every RED word occurrence whose normalized form has at
   least one GREEN alternative in the hand-built synonym list.
3. Visit candidates round-robin over word types (1st occurrence of every type,
   then 2nd occurrence of every type, ...) so edits are spread out instead of
   rewriting one word everywhere; at most `max_per_type` occurrences of one
   word type are replaced.
4. Each accepted substitution turns one red occurrence green, so the score
   rises by exactly 1/N. Capitalization of the original word is preserved.
5. Stopping rule - stop at the FIRST of:
     target_reached  green_fraction >= target
     max_changes     changed words reached ceil(max_change_fraction * N)
     time_limit      time_limit_s seconds elapsed
     no_candidates   no untried candidate is left
     user_quit       (interactive mode) the editor typed q
   The output at the stopping point is the best output (the score only ever
   increases), so it is kept even if it misses the target.

Modes: "auto" accepts every proposal; "interactive" shows each proposal in
context and lets the human editor accept (y), try the next synonym (n),
skip this word type (s) or quit (q). When the list runs out, the editor is
asked for their OWN replacement for remaining red content words; the tool
accepts it only if it is a single green word ("open edits"). Interactive mode
is how a team member keeps meaning and readability under control; the time
limit then matters.
"""

from __future__ import annotations

import math
import time
from collections import defaultdict
from dataclasses import asdict, dataclass

from .detector import as_fraction, detect
from .diffs import changed_pairs, changed_word_count
from .keys import word_color
from .textproc import normalized_words, tokens

# Words the open-edit phase never asks about (grammar words with no safe swap).
STOPWORDS = frozenset("""
a an the and or but nor so if then than that this these those there here
i me my mine we us our ours you your yours he him his she her hers it its they them their theirs
is am are was were be been being have has had do does did will would shall should can could
may might must not no of in on at by for with from to into onto as up out off over under
what which who whom whose when where why how all any some such own same other
""".split())


@dataclass
class WatermarkSettings:
    target: str = "0.70"            # desired green fraction (string = exact)
    max_change_fraction: float = 0.25
    max_per_type: int = 6
    time_limit_s: float = 900.0     # 15 minutes
    mode: str = "auto"              # "auto" or "interactive"
    open_edits: bool = True         # interactive: editor may type own green words
    protect_names: bool = True      # never offer names or parts of hyphenated words

    @classmethod
    def from_dict(cls, d: dict) -> "WatermarkSettings":
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d}
        s = cls(**known)
        s.target = str(s.target)
        if s.mode not in ("auto", "interactive"):
            raise ValueError("mode must be 'auto' or 'interactive'")
        return s

    def describe_stopping_rule(self) -> str:
        return (
            f"stop at the first of: green_fraction >= {self.target}; "
            f"changed words >= ceil({self.max_change_fraction} x total words); "
            f"{self.time_limit_s:g} s elapsed; no candidates left"
            + ("; editor quits" if self.mode == "interactive" else "")
            + ("; interactive editors may type their own single green replacement words "
               "after the list runs out" if self.mode == "interactive" and self.open_edits else "")
            + ("; names and parts of hyphenated words are never offered"
               if self.protect_names else "")
            + ". Keep the output at the stopping point."
        )


def match_case(template: str, word: str) -> str:
    if template.isupper() and len(template) > 1:
        return word.upper()
    if template[:1].isupper():
        return word[:1].upper() + word[1:]
    return word


def _context(toks, canon, i, alt, width=8):
    lo, hi = max(0, i - width), min(len(toks), i + width + 1)
    left = canon[toks[lo].start: toks[i].start]
    right = canon[toks[i].end: toks[hi - 1].end]
    return f"...{left}[{toks[i].surface} -> {match_case(toks[i].surface, alt)}]{right}..."


_SENT_END = ".!?:;"
_OPENERS = " \t\n\"'\u201c\u2018([\u2014\u2013-_"


def protected_positions(canon: str, toks) -> set[int]:
    """Token positions that should never be edited when protect_names is on:

    * names: capitalized words that do not start a sentence (Hunter, Socrates);
    * parts of hyphenated words (to-night, wine-cellar): replacing one half
      alone produces nonsense.
    """
    out = set()
    for i, t in enumerate(toks):
        before = canon[t.start - 1: t.start]
        after = canon[t.end: t.end + 1]
        if before == "-" or after == "-":
            out.add(i)
            continue
        if t.surface[:1].isupper() and t.norm != "i":
            prev = canon[: t.start].rstrip(_OPENERS)
            if prev and prev[-1] not in _SENT_END:
                out.add(i)
    return out


def watermark(text, key, synonyms, settings: WatermarkSettings, threshold,
              ask=input, clock=time.monotonic) -> dict:
    """Watermark one passage. Returns a JSON-serializable record."""
    t0 = clock()
    target = as_fraction(settings.target)
    canon, toks = tokens(text)
    before = detect(canon, key, threshold)
    n = before.total
    needed_green = math.ceil(target * n)
    max_changes = math.ceil(settings.max_change_fraction * n)

    color_cache: dict[str, int] = {}

    def color(w):
        if w not in color_cache:
            color_cache[w] = word_color(w, key)
        return color_cache[w]

    # candidate occurrences grouped by word type, in text order
    protected = protected_positions(canon, toks) if settings.protect_names else set()
    by_type: dict[str, list[tuple[int, list[str]]]] = defaultdict(list)
    for i, t in enumerate(toks):
        if i in protected:
            continue
        if color(t.norm) == 0 and t.norm in synonyms:
            greens = [a for a in synonyms[t.norm] if color(a) == 1]
            if greens:
                by_type[t.norm].append((i, greens))
    order: list[tuple[int, list[str]]] = []
    for rank in range(settings.max_per_type):
        for occs in by_type.values():
            if rank < len(occs):
                order.append(occs[rank])

    green = before.green
    replacements: dict[int, str] = {}
    sources: dict[int, str] = {}  # "list" or "editor"
    skipped_types: set[str] = set()
    shown = rejected = 0
    stop = None
    for i, greens in order:
        if green >= needed_green:
            stop = "target_reached"; break
        if len(replacements) >= max_changes:
            stop = "max_changes"; break
        if clock() - t0 >= settings.time_limit_s:
            stop = "time_limit"; break
        if toks[i].norm in skipped_types:
            continue
        chosen = None
        if settings.mode == "auto":
            chosen = greens[0]
        else:
            for alt in greens:
                shown += 1
                ans = ask(_context(toks, canon, i, alt) + "  [y/n/s/q] ").strip().lower()
                if ans == "y":
                    chosen = alt; break
                rejected += 1
                if ans == "s":
                    skipped_types.add(toks[i].norm); break
                if ans == "q":
                    stop = "user_quit"; break
            if stop == "user_quit":
                break
        if chosen is not None:
            replacements[i] = chosen
            sources[i] = "list"
            green += 1
    # Phase 2 (interactive only): the editor types their own replacement for
    # any remaining red content word; the tool accepts it only if it is one
    # word under the rules and green under the key.
    open_edits = 0
    if stop is None and settings.mode == "interactive" and settings.open_edits:
        if green < needed_green:
            print("\nList synonyms exhausted. Type your own replacement for each red word "
                  "(Enter = keep, s = skip this word everywhere, q = finish).")
        open_by_type: dict[str, list[int]] = defaultdict(list)
        for i, t in enumerate(toks):
            if (i not in replacements and i not in protected
                    and color(t.norm) == 0 and t.norm not in STOPWORDS
                    and t.norm.isalpha() and len(t.norm) > 2):
                open_by_type[t.norm].append(i)
        open_order = [occs[r] for r in range(settings.max_per_type)
                      for occs in open_by_type.values() if r < len(occs)]
        for i in open_order:
            if green >= needed_green:
                stop = "target_reached"; break
            if len(replacements) >= max_changes:
                stop = "max_changes"; break
            if clock() - t0 >= settings.time_limit_s:
                stop = "time_limit"; break
            if toks[i].norm in skipped_types:
                continue
            while True:
                shown += 1
                ans = ask(_context(toks, canon, i, "?") + "  replacement: ").strip()
                if ans == "":
                    rejected += 1; break
                if ans.lower() == "s":
                    rejected += 1; skipped_types.add(toks[i].norm); break
                if ans.lower() == "q":
                    stop = "user_quit"; break
                w = normalized_words(ans)
                if len(w) != 1:
                    print("  must be exactly one word under the tokenization rules"); continue
                if color(w[0]) != 1:
                    print(f"  '{w[0]}' is red; try another word"); continue
                replacements[i] = w[0]
                sources[i] = "editor"
                green += 1
                open_edits += 1
                break
            if stop == "user_quit":
                break

    if stop is None:
        stop = "target_reached" if green >= needed_green else "no_candidates"

    # rebuild text from the end so offsets stay valid
    out = canon
    for i in sorted(replacements, reverse=True):
        t = toks[i]
        out = out[: t.start] + match_case(t.surface, replacements[i]) + out[t.end:]
    after = detect(out, key, threshold)
    assert after.green == green and after.total == n, "score bookkeeping mismatch"
    elapsed = clock() - t0

    return {
        "settings": asdict(settings),
        "stopping_rule": settings.describe_stopping_rule(),
        "stop_reason": stop,
        "reached_target": after.fraction >= target,
        "original_text": canon,
        "output_text": out,
        "before": before.to_dict(),
        "after": after.to_dict(),
        "candidate_occurrences": sum(len(v) for v in by_type.values()),
        "substitutions": [
            {"position": i, "from": toks[i].surface, "to": match_case(toks[i].surface, w),
             "source": sources[i]}
            for i, w in sorted(replacements.items())
        ],
        "changed_words": changed_word_count(canon, out),
        "changed_pairs": changed_pairs(canon, out),
        "effort": {
            "mode": settings.mode,
            "elapsed_s": round(elapsed, 3),
            "proposals_shown": shown if settings.mode == "interactive" else len(replacements),
            "proposals_rejected": rejected,
            "accepted": len(replacements),
            "editor_typed_replacements": open_edits,
        },
    }

