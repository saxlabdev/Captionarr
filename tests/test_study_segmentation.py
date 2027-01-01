import unittest

from captionarr import render
from tools.study_segmentation import segment, dialogue, benchmark


class Conversation(unittest.TestCase):
    def test_reveal(self):
        speech = dialogue(.75)
        original = render.cues(speech)
        self.assertEqual(original[0].start, 78)
        self.assertIn(4, original[0].words)
        result = segment(speech, 24, 530, reveals={4})
        self.assertEqual(result[-1].words, (4,))
        self.assertEqual(result[-1].start, 400)
        self.assertTrue(all(c.end-c.start >= 84 for c in result))
        self.assertEqual([w for c in result for w in c.words], list(range(5)))

    def test_turn_pause_and_shot(self):
        speech = [render.Shown("Wait.", 1, 1.4, (0,), 0), render.Shown("Here.", 2, 2.2, (1,), 1),
                  render.Shown("Go!", 3.2, 3.5, (2,), 1), render.Shown("Stop.", 3.9, 4.3, (3,), 1)]
        out = segment(speech, 24, 550, cuts=[380])
        self.assertEqual([c.words for c in out], [(0,), (1,), (2,), (3,)])
        self.assertLessEqual(out[2].end, 371)
        self.assertGreaterEqual(out[3].start, 380)

    def test_unrepresentable_cases_decline(self):
        speech = dialogue(.75)
        for options in (dict(cuts=[110]), dict(reveals={99})):
            with self.assertRaises(ValueError):
                segment(speech, 24, 530, **options)
        for fps in (None, "variable", 0):
            with self.assertRaises(ValueError):
                segment(speech, fps, 530)
        with self.assertRaises(ValueError):
            segment(speech, 24, 399)

    def test_sweep(self):
        report = benchmark()
        self.assertGreater(report["original"]["early"], 0)
        self.assertEqual(report["candidate"]["early"], 0)
        self.assertEqual(report["candidate"]["bad_gap"], 0)
        self.assertEqual(report["candidate"]["review"], 14)
        self.assertEqual(report["candidate"]["grouped_reveal"], 0)
        self.assertEqual(report["candidate"]["short"], 0)

    def test_all_rates_preserve_dialogue_and_report_conflicts(self):
        from tools.study_segmentation import review
        from tools.study_timing import RATES
        for fps in RATES:
            for step in (.3, .45, .6, .75, .9):
                speech = dialogue(step)
                out = segment(speech, fps, 600, reveals={4})
                self.assertEqual([w for cue in out for w in cue.words], list(range(5)))
                self.assertEqual(" ".join(line for cue in out for line in cue.lines),
                                 " ".join(s.text for s in speech))
                self.assertEqual(review(out, fps)["review"], int(step < .6))
                self.assertTrue(all(0 <= c.start < c.end <= 600 and c.end-c.start <= 700 for c in out))

    def test_missing_speakers_and_overlaps_are_not_guessed(self):
        from dataclasses import replace
        for change in (dict(voice=None), dict(start=1.1), dict(words=(0,)), dict(joins=True)):
            speech = dialogue(.75)
            speech[1] = replace(speech[1], **change)
            with self.assertRaises(ValueError):
                segment(speech, 24, 530)
