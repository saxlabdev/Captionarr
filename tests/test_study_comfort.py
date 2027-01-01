import unittest

from captionarr import render
from tools.study_segmentation import segment, fit, review


class Comfort(unittest.TestCase):
    def test_spare_time_and_protections(self):
        speech = [render.Shown("The bridge is still closed.", .5, 1.95, (0,), 0),
                  render.Shown("Okay.", 2.1, 3, (1,), 1)]
        original = segment(speech, 24, 400)
        self.assertEqual(review(original, 24)["over_17"], 1)
        self.assertEqual(fit(original, speech, 24, 400), original)
        result = fit(original, speech, 24, 400, comfort=True)
        self.assertEqual(review(result, 24)["over_17"], 0)
        self.assertEqual(result[0].start, original[0].start)
        self.assertEqual(result[1].start, 218)
        self.assertEqual(result[1].end, original[1].end)
        blocked = segment(speech, 24, 400, cuts=[200])
        self.assertEqual(fit(blocked, speech, 24, 400, cuts=[200], comfort=True), blocked)

    def test_no_partial_transfer_or_starving_next_card(self):
        for start, end, limit in ((2.09, 3, 400), (2.1, 2.45, 295)):
            speech = [render.Shown("The bridge is still closed.", .5, 1.95, (0,), 0),
                      render.Shown("Okay.", start, end, (1,), 1)]
            original = segment(speech, 24, limit)
            self.assertEqual(fit(original, speech, 24, limit, comfort=True), original)

    def test_mixed_sweep(self):
        from tools.study_comfort import sweep
        result = sweep()
        self.assertEqual(result["completed"], 2520)
        self.assertEqual(result["regressions"], 0)
        self.assertEqual(result["before"] - result["after"], 4)
        self.assertEqual(result["delayed"], 4)
        self.assertEqual(result["max_delay_cs"], 1)
