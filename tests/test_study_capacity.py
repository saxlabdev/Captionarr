import unittest

from captionarr import render
from tools.study_capacity import search, sweep, monologues, review


class Capacity(unittest.TestCase):
    def test_voices_and_pause_are_hard_boundaries(self):
        first = render.Shown("Stay.", .4, .7, (0,), 0)
        for voice, onset in ((1, .7), (0, 1.46)):
            second = render.Shown("Go.", onset, onset + .2, (1,), voice)
            self.assertIsNone(search([first, second], 24, 180, relaxed=True))
        same = render.Shown("Go.", .7, .9, (1,), 0)
        self.assertIsNone(search([first, same], 24, 140, fixed={(0, 1), (1, 2)}))
        self.assertEqual(search([first, same], 24, 140)[0].words, (0, 1))

    def test_late_start_can_meet_seven_second_cap(self):
        speech = [render.Shown("Wait.", .4, 7.55, (0,), 0)]
        result = search(speech, 24, 800)
        self.assertEqual((result[0].start, result[0].end), (46, 746))
        self.assertFalse(review(result, 24)["review"])

    def test_relaxing_speech_does_not_change_total_time_or_gap(self):
        speech = [render.Shown("Go.", .4, .5, (0,), 0),
                  render.Shown("Wait.", .5, .6, (1,), 1)]
        self.assertIsNone(search(speech, 24, 208, relaxed=True))
        self.assertIsNotNone(search(speech, 24, 209, relaxed=True))
        self.assertIsNone(search(speech, 24, 209))

    def test_two_speakers(self):
        self.assertEqual(sweep(), dict(requested=2520, completed=2520, eligible=2520,
                                      excluded=0, clear=1220, duration=768, placement=532))

    def test_single_speaker(self):
        self.assertEqual(sweep(monologues), dict(requested=896, completed=896, eligible=896,
                                                excluded=0, clear=167, duration=480,
                                                placement=242, retimed=7))
