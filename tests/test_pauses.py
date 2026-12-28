"""C21: where the sound is cut before it is heard. All made up."""

import array
import unittest

from captionarr import pauses
from captionarr.speech import RATE


def sound(seconds, *quiet):
    """A steady tone of these seconds, without any sound from one time to another."""
    out = array.array("h", [9000, -9000] * (int(seconds * RATE) // 2))
    for a, b in quiet:
        for n in range(int(a * RATE), int(b * RATE)):
            out[n] = 0
    return out.tobytes()


class Windows(unittest.TestCase):
    def check(self, found, seconds):
        self.assertEqual((found[0][0], found[-1][1]), (0.0, seconds))
        self.assertTrue(all(a[1] == b[0] for a, b in zip(found, found[1:], strict=False)))  # nothing is left out
        self.assertTrue(all(0 < b - a <= pauses.MOST for a, b in found), found)

    def test_a_window_is_shorter_than_what_the_model_takes(self):
        self.assertLess(pauses.MOST, 30)  # or it would be cut again, wherever that falls

    def test_what_fits_into_one_window_is_not_cut(self):
        self.assertEqual(pauses.windows(sound(28), [(0, 5), (9, 28)]), [(0.0, 28.0)])

    def test_the_cut_is_in_the_middle_of_the_longest_pause_of_the_later_half(self):
        spoken = [(0, 8), (12, 17), (17.4, 21), (22, 26), (26.5, 40)]
        found = pauses.windows(sound(40), spoken)
        self.assertEqual(found, [(0.0, 21.5), (21.5, 40.0)])  # the longer pause at 10 would give a short window

    def test_without_a_pause_in_the_speech_it_is_cut_where_it_is_quietest(self):
        for spoken in ([], [(0, 60)]):  # loud music can hide all speech from the detector, and it is heard anyway
            with self.subTest(spoken=spoken):
                found = pauses.windows(sound(60, (19, 20), (40, 41)), spoken)
                self.check(found, 60.0)
                self.assertAlmostEqual(found[0][1], 19.5, delta=0.3)
                self.assertAlmostEqual(found[1][1], 40.5, delta=0.3)

    def test_everything_is_heard_also_long_after_the_last_word(self):
        self.check(pauses.windows(sound(300), [(1, 2), (100, 103)]), 300.0)

    def test_the_same_sound_is_cut_in_the_same_way(self):
        given = sound(90, (33, 34)), [(0, 20), (20.5, 80)]
        self.assertEqual(pauses.windows(*given), pauses.windows(*given))

    def test_no_sound_has_no_window(self):
        self.assertEqual(pauses.windows(b"", []), [])


if __name__ == "__main__":
    unittest.main()
