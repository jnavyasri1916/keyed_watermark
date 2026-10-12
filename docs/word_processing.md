# Word processing rules (`wordrules-v1`)

Implemented in `wm/textproc.py` and used unchanged by the detector
(`wm/detector.py`), the watermarker (`wm/watermarker.py`), passage length
counting (`wm/corpus.py`) and changed-word counting (`wm/diffs.py`).

| Step | Rule | Example | Why |
|---|---|---|---|
| 1 | Unicode **NFKC** normalization | `ﬁne` → `fine`, `ＢＯＯＫ` → `BOOK`, NBSP → space | Visually identical spellings should be the same word |
| 2 | Apostrophe unification: U+2018, U+2019, U+02BC, U+2032, U+FF07 → `'` | `don’t` → `don't` | Curly and straight apostrophes are the same word |
| 3 | Delete every **format character** (Unicode category `Cf`): U+200B ZWSP, U+200C ZWNJ, U+200D ZWJ, U+2060 word joiner, U+FEFF BOM, U+00AD soft hyphen, bidi controls | `wa​ter` (with U+200B) → `water` | Invisible characters must not change what the detector sees |
| 4 | **Tokenize** with `[^\W_]+(?:'[^\W_]+)*`: runs of Unicode letters/digits joined by single internal apostrophes | `“Don’t,” she said—well-known!` → `Don't`, `she`, `said`, `well`, `known` | Punctuation, hyphens, dashes and underscores separate words; quotes are not part of a word |
| 5 | **Case-fold** with `str.casefold()` | `Book`, `BOOK` → `book`; `Straße` → `strasse` | Case alone does not make a different word |

Consequences worth noting in the report:

* **Case** never matters, so changing letter case cannot change a score.
* **Punctuation** only matters when it splits or joins words: inserting a
  hyphen (`wellknown` → `well-known`) or an apostrophe changes the word list;
  adding commas or full stops does not.
* **Zero-width characters** in category Cf are deleted before tokenization, so
  `w​ord` is scored as `word`. Invisible characters outside Cf (for example
  U+3164 HANGUL FILLER, category Lo) are NOT removed and would split or alter
  words — a known gap to discuss or test in Milestone 2.
* **Digits** form words (`1847`), so numbers count toward length and score.
* **Empty input**: any text with zero words after these steps raises
  `EmptyInputError`; the CLI prints an error and exits with status 2.
* **Repetition**: every occurrence counts in the score
  (`green / total`); the detector also records the number of distinct
  normalized words and the number of distinct green words.

Any change to these rules must bump `RULES_VERSION`; evaluation refuses to run
if the version differs from the one frozen in `config/frozen_settings.json`.
