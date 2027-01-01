"""Synthetic English wraps and speaker turns."""
import unittest

from tools.study_structure import wrap


class Structure(unittest.TestCase):
    def test_structure(self):
        self.assertEqual(wrap(["Stay here."]), ("Stay here.",))
        self.assertEqual(wrap(["Wait!", "Why?"]), ("-Wait!", "-Why?"))
        self.assertIsNone(wrap(["One", "Two", "Three"]))
        self.assertIsNone(wrap(["Wait!", "A" * 42]))
        self.assertIsNone(wrap(["North Vale"], phrases=["North Vale"], width=6))
        text = "Stay here, and wait until the storm has passed."
        rows = wrap([text], phrases=["has passed."])
        self.assertEqual(" ".join(rows), text)
        self.assertGreaterEqual(len(rows[0].split()), 3)
        self.assertLessEqual(len(rows[0]), len(rows[1]))
        self.assertTrue(rows[1].endswith("has passed."))

    def test_phrase_moves_intact_to_second_line(self):
        text = "Please call North Vale soon."
        rows = wrap([text], phrases=["North Vale"], width=16)
        self.assertEqual(rows, ("Please call", "North Vale soon."))
