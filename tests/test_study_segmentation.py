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

    def test_bounded_timing_rescues_a_close_call(self):
        from tools.study_segmentation import fit, review
        speech = dialogue(.51)
        original = segment(speech, 24, 440, reveals={4})
        self.assertEqual(review(original, 24)["fast"], 1)
        tuned = fit(original, speech, 24, 440, reveals={4})
        self.assertEqual(review(tuned, 24)["review"], 0)
        self.assertGreaterEqual(tuned[-1].start, 304)
        self.assertTrue(all(abs(a.start-b.start) <= 8 for a, b in zip(original, tuned)))
        self.assertEqual([(c.words, c.lines) for c in original], [(c.words, c.lines) for c in tuned])

    def test_unresolvable_run_keeps_original_and_review(self):
        from tools.study_segmentation import fit, review
        for step in (.30, .45):
            speech = dialogue(step)
            original = segment(speech, 24, 400, reveals={4})
            self.assertEqual(fit(original, speech, 24, 400, reveals={4}), original)
            self.assertEqual(review(original, 24)["review"], 1)

    def test_cut_and_reveal_bound_the_search(self):
        from tools.study_segmentation import fit
        speech = dialogue(.49)
        original = segment(speech, 24, 440, reveals={4})
        self.assertNotEqual(fit(original, speech, 24, 440, reveals={4}), original)
        for options in (dict(cuts=[100], reveals={4}), dict(reveals={0, 4}), dict(cuts=[296], reveals={4})):
            self.assertEqual(fit(original, speech, 24, 440, **options), original)
        with self.assertRaises(ValueError):
            fit(original, speech, 24, 440, reveals={2})

    def test_near_limit_grid_with_serialized_checks(self):
        from tools.study_segmentation import fit, review
        from tools.study_timing import RATES
        rescued = 0
        for fps in RATES:
            for step in range(45, 56):
                speech = dialogue(step/100)
                limit = 230 + 4*step
                original = segment(speech, fps, limit, reveals={4})
                adjusted = fit(original, speech, fps, limit, reveals={4})
                before, after = review(original, fps), review(adjusted, fps)
                self.assertEqual(len(original), len(adjusted))
                self.assertLessEqual(after["over_17"], before["over_17"])
                self.assertGreaterEqual(adjusted[-1].start, limit-130)
                self.assertLessEqual(adjusted[-1].end, limit)
                for a, b in zip(original, adjusted, strict=True):
                    self.assertEqual((a.lines, a.words), (b.lines, b.words))
                    self.assertLessEqual(abs(b.start - speech[b.words[0]].start*100), 200/fps + 1e-8)
                if adjusted != original:
                    self.assertEqual((before["review"], after["review"]), (1, 0))
                    rescued += 1
        self.assertEqual(rescued, 21)
