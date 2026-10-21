"""Unit tests (stdlib unittest): python -m unittest discover -s tests -v"""

import unittest
from fractions import Fraction

from wm.detector import as_fraction, detect
from wm.diffs import changed_word_count
from wm.keys import word_color
from wm.synonyms import load_synonyms
from wm.textproc import EmptyInputError, canonicalize, normalized_words
from wm.watermarker import WatermarkSettings, match_case, watermark

KEY = bytes(range(32))  # fixed TEST key only; the experiment key comes from keygen


def words_of_color(color, n, key=KEY):
    out, i = [], 0
    while len(out) < n:
        w = f"w{i}"
        if word_color(w, key) == color:
            out.append(w)
        i += 1
    return out


class TestWordRules(unittest.TestCase):
    def test_case_folding(self):
        self.assertEqual(normalized_words("Book BOOK book"), ["book"] * 3)

    def test_punctuation_and_apostrophes(self):
        self.assertEqual(normalized_words("“Don’t,” she said—well-known!"),
                         ["don't", "she", "said", "well", "known"])

    def test_leading_trailing_quotes_dropped(self):
        self.assertEqual(normalized_words("'tis 'quoted'"), ["tis", "quoted"])

    def test_zero_width_removed(self):
        self.assertEqual(normalized_words("wa​ter‍ s­oft"), ["water", "soft"])
        self.assertEqual(canonicalize("a﻿b"), "ab")

    def test_nfkc(self):
        self.assertEqual(normalized_words("ﬁne ＢＯＯＫ"), ["fine", "book"])

    def test_underscore_is_separator(self):
        self.assertEqual(normalized_words("_italic_ text"), ["italic", "text"])

    def test_digits_are_words(self):
        self.assertEqual(normalized_words("In 1847, 3 men"), ["in", "1847", "3", "men"])


class TestDetector(unittest.TestCase):
    def test_color_matches_spec(self):
        import hmac
        for w in ("the", "book", "don't"):
            self.assertEqual(word_color(w, KEY), hmac.digest(KEY, w.encode(), "sha256")[-1] & 1)

    def test_case_variants_same_color(self):
        a = detect("Book", KEY, "0.5")
        b = detect("BOOK", KEY, "0.5")
        self.assertEqual(a.fraction, b.fraction)

    def test_score_counts_repeats(self):
        g, r = words_of_color(1, 2), words_of_color(0, 1)
        d = detect(" ".join([g[0]] * 3 + [r[0]]), KEY, "0.6")
        self.assertEqual((d.green, d.total, d.distinct), (3, 4, 2))
        self.assertEqual(d.fraction, Fraction(3, 4))
        self.assertTrue(d.flagged)

    def test_equal_to_threshold_is_unflagged(self):
        g, r = words_of_color(1, 3), words_of_color(0, 2)
        d = detect(" ".join(g + r), KEY, "0.60")  # exactly 3/5
        self.assertEqual(d.fraction, Fraction(3, 5))
        self.assertFalse(d.flagged)
        self.assertFalse(detect(" ".join(g + r), KEY, 0.6).flagged)  # float too

    def test_just_above_threshold_flagged(self):
        g, r = words_of_color(1, 65), words_of_color(0, 35)
        d = detect(" ".join(g + r), KEY, "0.60")
        self.assertAlmostEqual(d.score, 0.65)
        self.assertTrue(d.flagged)

    def test_empty_input_rejected(self):
        for t in ("", "   ", "... !!! —", "​​"):
            with self.assertRaises(EmptyInputError):
                detect(t, KEY, "0.6")

    def test_repetition_is_zero_or_one(self):
        for w in ("the", "and", "of", "zebra"):
            d = detect(" ".join([w] * 1000), KEY, "0.6")
            self.assertIn(d.fraction, (0, 1))
            self.assertEqual(d.distinct, 1)
            self.assertEqual(d.flagged, word_color(w, KEY) == 1)

    def test_threshold_validation(self):
        with self.assertRaises(ValueError):
            as_fraction("1.5")
        self.assertEqual(as_fraction("0.60"), Fraction(3, 5))


class TestWatermarker(unittest.TestCase):
    def setUp(self):
        self.syn = load_synonyms()

    def test_match_case(self):
        self.assertEqual(match_case("Said", "replied"), "Replied")
        self.assertEqual(match_case("SAID", "replied"), "REPLIED")
        self.assertEqual(match_case("said", "replied"), "replied")

    def test_score_never_decreases_and_word_count_kept(self):
        text = ("The old man said that the big house was very quiet. He looked at the "
                "small boy and began to walk slowly toward the dark road. She answered quickly.")
        rec = watermark(text, KEY, self.syn, WatermarkSettings(target="0.99"), "0.6")
        self.assertGreaterEqual(rec["after"]["green_fraction"], rec["before"]["green_fraction"])
        self.assertEqual(rec["after"]["total"], rec["before"]["total"])
        self.assertEqual(rec["changed_words"], len(rec["substitutions"]))
        self.assertIn(rec["stop_reason"], ("no_candidates", "max_changes", "target_reached"))

    def test_stops_at_target(self):
        text = " ".join(["said quickly"] * 20)
        rec = watermark(text, KEY, self.syn, WatermarkSettings(target="0.0"), "0.0")
        self.assertEqual(rec["stop_reason"], "target_reached")
        self.assertEqual(rec["substitutions"], [])

    def test_interactive_quit(self):
        text = "The old man said that the big house was very quiet and small."
        rec = watermark(text, KEY, self.syn, WatermarkSettings(target="0.99", mode="interactive"),
                        "0.6", ask=lambda prompt: "q")
        self.assertIn(rec["stop_reason"], ("user_quit", "no_candidates"))
        self.assertEqual(rec["substitutions"], [])

    def test_interactive_open_edit_accepts_only_green(self):
        red, green = words_of_color(0, 1)[0], words_of_color(1, 1)[0]
        reds = [w for w in ("flibber", "quandle", "morrowind", "tessaract", "plinth")
                if word_color(w, KEY) == 0]
        text = " ".join(reds * 2)
        answers = iter([red, green] * 50)  # first a red word (rejected), then a green one
        rec = watermark(text, KEY, {}, WatermarkSettings(target="1.0", mode="interactive",
                                                          max_change_fraction=1.0),
                        "0.5", ask=lambda prompt: next(answers))
        self.assertTrue(rec["substitutions"])
        self.assertTrue(all(s["source"] == "editor" for s in rec["substitutions"]))
        self.assertTrue(all(s["to"] == green for s in rec["substitutions"]))
        self.assertEqual(rec["after"]["green"], len(rec["substitutions"]))

    def test_protected_positions(self):
        from wm.textproc import tokens
        from wm.watermarker import protected_positions
        canon, toks = tokens('He met Miss Hunter to-night. "Yes," said Holmes. The wine-cellar. Old wall.')
        prot = {toks[i].surface for i in protected_positions(canon, toks)}
        self.assertEqual(prot, {"Miss", "Hunter", "to", "night", "Holmes", "wine", "cellar"})

    def test_changed_word_count(self):
        self.assertEqual(changed_word_count("The big dog ran.", "the BIG dog ran!"), 0)
        self.assertEqual(changed_word_count("The big dog ran.", "The large dog ran."), 1)
        self.assertEqual(changed_word_count("a b c", "a x y c"), 2)


if __name__ == "__main__":
    unittest.main()
