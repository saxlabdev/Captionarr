"""Invented lines only. No model or caption files."""

import unittest

from tools.study_line_guard import freeze, score


class LineGuard(unittest.TestCase):
    def setUp(self):
        self.original = "Tell Mira we need the blue boat."
        self.answer = "Tell Mirror we need the blue coat."
        self.expected = "Tell Mira we need the blue coat."
        self.rule = [("Mira", "Mirror")]

    def test_preserves_an_independent_fix_and_keeps_text_private(self):
        frozen = freeze([(self.original, self.answer)], self.rule)
        report = score(frozen, [self.expected])
        self.assertEqual([report[k]["errors"] for k in ("rewrite", "veto", "selective")], [1, 1, 0])
        self.assertEqual(report["selective"]["improved"], 1)
        self.assertEqual(report["selective"]["exact_lines"], 1)
        self.assertNotIn("Mira", str(report) + repr(frozen))

    def test_valid_rewrite_is_a_real_regression(self):
        frozen = freeze([(self.original, self.answer)], self.rule)
        report = score(frozen, [self.answer])
        self.assertEqual(report["selective"]["worsened"], 1)
        self.assertEqual(report["veto"]["errors"], 2)
        self.assertEqual(report["rewrite"]["errors"], 0)

    def test_unsafe_contexts_leave_rewrite_unchanged(self):
        for before, after in [
            ("Tell Mira now.", "Ask Mirror now."),
            ("Tell Mira now.", "Tell Mirror by now."),
            ("Tell Mira now.", "Tell Mirror, now."),
            ("Tell Mira now.", "Tell Mirabel now."),
            ("Tell Mira now.", "Tell Mira-Lane now."),
            ("Tell Mira and Mira.", "Tell Mirror and Mira."),
            ("Tell Mira and Mirror.", "Tell Mirror and Mirror."),
            ("Tell Mira's friend.", "Tell Mirror's friend."),
            ("Tell_Mira now.", "Tell_Mirror now."),
            ("Tell mira now.", "Tell Mirror now."),
        ]:
            report = score(freeze([(before, after)], self.rule), [after])
            self.assertEqual(report["selective"]["changed"], 0, before)
            self.assertEqual(report["selective"]["exact_lines"], 1)

    def test_reject_ambiguous_rules_or_incomplete_answers(self):
        for extra in [("Mira", "Mia"), ("Tavi", "Mirror"), ("Mirror", "Vale"), ("North Vale", "Vale")]:
            with self.assertRaises(ValueError):
                freeze([(self.original, self.answer)], self.rule + [extra])
        with self.assertRaises(ValueError):
            score(freeze([(self.original, self.answer)], self.rule), [])

    def test_equal_gains_and_losses_cancel_in_total_but_remain_visible(self):
        frozen = freeze([(self.original, self.answer)] * 2, self.rule)
        report = score(frozen, [self.expected, self.answer])
        self.assertEqual(report["rewrite"]["errors"], report["selective"]["errors"])
        self.assertEqual(report["selective"]["improved"], 1)
        self.assertEqual(report["selective"]["worsened"], 1)
        self.assertEqual(report["veto"]["errors"], 3)
        self.assertEqual(report["selective"]["reference_words"], 14)
