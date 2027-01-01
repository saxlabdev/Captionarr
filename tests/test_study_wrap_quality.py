"""Orphans, balance, auxiliary splits and single-line fits of synthetic wraps."""

import unittest

from tools.study_wrap_quality import facts, sweep


class WrapQuality(unittest.TestCase):
    def test_facts_count_one_wrap(self):
        out = facts(("we should", "have gone home."))
        self.assertEqual(out["auxiliary"], 1)
        self.assertEqual(out["under_three"], 1)
        self.assertEqual(out["orphan"], 0)
        out = facts(("Wait", "for me now."))
        self.assertEqual(out["orphan"], 1)
        self.assertEqual(out["auxiliary"], 0)
        out = facts(("one two three", "four five six"))
        self.assertEqual(out, {"under_three": 0, "orphan": 0, "auxiliary": 0,
                               "ratio_two": 0, "difference": 0, "penalty": 0})
        self.assertEqual(facts(("the", "house is on fire"))["penalty"], 1)

    def test_sweep_counts(self):
        self.assertEqual(sweep(), {
            "counts": {"requested": 2520, "completed": 2520, "eligible": 2520, "excluded": 0},
            "single_row": 3234, "two_row": 1470, "two_row_fitting_one": 0,
            "arms": {
                "baseline": {"under_three": 840, "orphan": 0, "auxiliary": 0,
                             "ratio_two": 1470, "difference": 36540, "penalty": 0},
                "candidate": {"under_three": 0, "orphan": 0, "auxiliary": 0,
                              "ratio_two": 630, "difference": 21420, "penalty": 0},
            },
        })


if __name__ == "__main__":
    unittest.main()
