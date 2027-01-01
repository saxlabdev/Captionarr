import unittest

from captionarr import render
from tools.study_phrase_wrap import rewrap, sweep


class PhraseWrap(unittest.TestCase):
    def test_occurrence_is_local(self):
        name = ("Ana", "de", "Silva")
        cue = render.Cue(40, 400, ("Ana de Silva called Ana de", "Silva again this morning."), tuple(range(10)))
        self.assertEqual(rewrap(cue, [(0, name)]), (cue, False))
        changed, held = rewrap(cue, [(4, name)])
        self.assertFalse(held)
        self.assertNotEqual(changed, cue)
        self.assertEqual(sum(row.count("Ana de Silva") for row in changed.lines), 2)
        for start in (-1, 1, 10, True):
            with self.assertRaises(ValueError):
                rewrap(cue, [(start, name)])

    def test_contraction_and_punctuation(self):
        cue = render.Cue(50, 450, ("My brother says they’re", "waiting outside the station."), tuple(range(8)))
        result, held = rewrap(cue)
        self.assertFalse(held)
        self.assertEqual(result.lines, ("My brother says", "they’re waiting outside the station."))
        self.assertEqual(rewrap(result), (result, False))
        stop = render.Cue(50, 450, ("They told me that they can't.", "We must ask someone else."), ())
        self.assertEqual(rewrap(stop), (stop, False))

    def test_preserve_object_or_hold(self):
        cue = render.Cue(50, 450, ("They turned back according", "to multiple independent observers."), ())
        self.assertEqual(rewrap(cue), (cue, True))
        shorter = render.Cue(50, 450, ("They turned back according", "to several reliable witnesses."), ())
        self.assertEqual(rewrap(shorter)[0].lines, ("They turned back", "according to several reliable witnesses."))

    def test_serialized_cases(self):
        counts = sweep()
        for category, expected in (("name", (36, 9, 0)), ("verb", (18, 9, 0)), ("preposition", (15, 6, 3))):
            stats = counts[category]
            self.assertEqual((stats["completed"], stats["before"], stats["after"]), expected)
            self.assertEqual(stats["changed"], stats["before"] - stats["after"])
            self.assertEqual(stats["regressions"], 0)
