"""Separate boundary and line-wrap scores, and rendered widths of invented lines."""

import unittest
from dataclasses import replace

from captionarr import breaks, render
from tools.study_reading_time import mixed
from tools.study_wrap_score import LINES, compare, glyphs, places, rewrap, shift


class WrapScore(unittest.TestCase):
    def test_boundary_and_wrap_are_counted_separately(self):
        ref = [render.Cue(0, 100, ("a b", "c d"), (0, 1, 2, 3)),
               render.Cue(100, 200, ("e f",), (4, 5))]
        rewrapped = [render.Cue(0, 100, ("a", "b c d"), (0, 1, 2, 3)),
                     render.Cue(100, 200, ("e f",), (4, 5))]
        out = compare(ref, rewrapped)
        self.assertEqual((out["boundary"]["both"], out["boundary"]["extra"], out["boundary"]["missing"]), (1, 0, 0))
        self.assertEqual(out["boundary"]["f1"], 100.0)
        self.assertGreater(out["wrap"]["extra"], 0)
        self.assertGreater(out["wrap"]["missing"], 0)

        moved = [render.Cue(0, 100, ("a b c",), (0, 1, 2)),
                 render.Cue(100, 200, ("d e f",), (3, 4, 5))]
        out = compare(ref, moved)
        self.assertEqual(out["boundary"]["both"], 0)
        self.assertEqual((out["boundary"]["extra"], out["boundary"]["missing"]), (1, 1))
        self.assertEqual(out["boundary"]["f1"], 0.0)

    def test_places_and_order_are_checked(self):
        cue = render.Cue(0, 100, ("a b",), (0,))
        with self.assertRaises(ValueError):
            places([cue])
        other = [render.Cue(0, 100, ("b a",), (1, 0))]
        with self.assertRaises(ValueError):
            compare([render.Cue(0, 100, ("a b",), (0, 1))], other)

    def test_rewrap_moves_wraps_and_keeps_boundaries(self):
        changed = 0
        boundaries = 0
        for dialogue in mixed():
            speech = [replace(item, voice=0) for item in dialogue]
            base = render.cues(speech)
            candidate = rewrap(base)
            out = compare(base, candidate)
            self.assertEqual(out["boundary"]["extra"], 0)
            self.assertEqual(out["boundary"]["missing"], 0)
            self.assertEqual([c.words for c in candidate], [c.words for c in base])
            boundaries += out["boundary"]["both"]
            changed += sum(a.lines != b.lines for a, b in zip(base, candidate, strict=True))
        self.assertGreater(boundaries, 0)
        self.assertGreater(changed, 0)

    def test_shift_moves_one_boundary(self):
        base = [render.Cue(0, 100, ("one two", "three four"), (0, 1, 2, 3)),
                render.Cue(100, 200, ("five six",), (4, 5))]
        self.assertEqual(compare(base, base)["boundary"]["f1"], 100.0)
        moved = shift(base)
        self.assertIsNotNone(moved)
        out = compare(base, moved)
        self.assertEqual(out["boundary"]["both"], 0)
        self.assertEqual((out["boundary"]["extra"], out["boundary"]["missing"]), (1, 1))
        self.assertEqual([w for c in moved for w in c.words], [0, 1, 2, 3, 4, 5])

    def test_rendered_width_follows_glyphs_not_character_count(self):
        out = glyphs()
        self.assertGreater(out["wide"]["px"], out["mixed"]["px"])
        self.assertGreater(out["mixed"]["px"], out["narrow"]["px"])
        self.assertGreater(out["wide"]["px"], 1.5 * out["narrow"]["px"])
        for line in LINES.values():
            self.assertLessEqual(len(line), 42)
            self.assertEqual(breaks.lines(line.split(), 42), (line,))


if __name__ == "__main__":
    unittest.main()
