"""Synthetic pictures only."""
import unittest

from tools.study_playback import replay, pixels


class Playback(unittest.TestCase):
    def test_matched_dialogue_and_picture_clock(self):
        from tools.study_shots import RATES
        for rate in RATES:
            with self.subTest(rate=rate):
                sample = replay(rate)
                self.assertEqual(sample["detected"], [sample["cut"]])
                before, after = sample["current"], sample["candidate"]
                self.assertEqual([(c.lines, c.words) for c in before], [(c.lines, c.words) for c in after])
                self.assertLess(before[1].start, sample["speech"][1][0])
                self.assertGreaterEqual(after[1].start, sample["speech"][1][0])
                self.assertEqual(sample["conflicts"], 0)

    def test_actual_pixels_around_cut(self):
        from tools.study_shots import RATES
        for rate in RATES:
            with self.subTest(rate=rate):
                sample = replay(rate)
                self.assertEqual(pixels(sample, "current")[-4:], [True]*4)
                self.assertEqual(pixels(sample, "candidate"), [True, False, False, False, True])
