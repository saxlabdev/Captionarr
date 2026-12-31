"""Synthetic dialogue only."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.fixtures.episodes import generate
from tools.check_readability import report
from tools.score_captions import InvalidInput


def sample(*events):
    return generate.ass([(start, end, "PrivateSpeaker", text) for start, end, text in events]).encode()


class Readability(unittest.TestCase):
    def test_picture_end(self):
        data = sample((9.58, 10, "We should leave before the rain starts."))
        result = report(data, fps=24)
        self.assertEqual(result["findings"], [{
            "cue": 1, "start_ms": 9580, "end_ms": 10000, "cps": 92.9,
            "reasons": ["over_20_per_second", "under_20_frames"],
        }])
        self.assertEqual(result["counts"]["cards"], 1)

    def test_exact_limits_and_unknown_rate(self):
        data = sample((0, 1, "a" * 20), (1.08, 8.08, "b" * 42))
        self.assertEqual(report(data, fps=25)["findings"], [])
        unknown = report(sample((0, 0.5, "Hi")))
        self.assertIsNone(unknown["counts"]["under_20_frames"])
        self.assertEqual(unknown["findings"], [])

    def test_gap_belongs_to_following_cue_in_time_order(self):
        data = sample((2, 4, "Three"), (0, 1, "One"), (1.07, 3, "Two"))
        rows = report(data, fps=25)["findings"]
        self.assertEqual([(r["cue"], r["reasons"]) for r in rows],
                         [(2, ["gaps_under_two_frames"]), (3, ["overlapping"])])

    def test_bad_duration_and_long_lines(self):
        rows = report(sample((0, 0, "No"), (1, 9, "x" * 43 + r"\Ny\Nz")))["findings"]
        self.assertIsNone(rows[0]["cps"])
        self.assertIn("invalid_times", rows[0]["reasons"])
        self.assertCountEqual(rows[1]["reasons"], ["over_42_characters", "over_two_lines", "over_seven_seconds"])

    def test_no_false_clean_report(self):
        for fps in (0, float("nan"), 241):
            with self.assertRaisesRegex(InvalidInput, "invalid_fps"):
                report(sample((0, 2, "Hi")), fps=fps)
        with self.assertRaisesRegex(InvalidInput, "no_dialogue"):
            report(b"[Events]\n")

    def test_command_keeps_input_private(self):
        tool = Path(__file__).resolve().parents[1] / "tools/check_readability.py"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "PrivateTitle.ass"
            cmd = [sys.executable, str(tool), str(path), "--fps", "24"]
            for data, code in [(sample((1, 1.1, "PrivateLine")), 0), (b"PrivateBad", 2)]:
                path.write_bytes(data)
                run = subprocess.run(cmd, capture_output=True)
                self.assertEqual(run.returncode, code, run.stderr)
                self.assertNotIn(b"Private", run.stdout + run.stderr)
                self.assertTrue(json.loads(run.stderr if code else run.stdout))
                self.assertEqual(path.read_bytes(), data)

    def test_mixed_styles_need_an_explicit_choice(self):
        data = sample((0, 0.1, "Sign"), (1, 2, "Hello")).replace(b",Default,", b",Sign,", 1)
        with self.assertRaisesRegex(InvalidInput, "dialogue_styles_not_named"):
            report(data)
        result = report(data, styles=["Default"])
        self.assertEqual(result["excluded"]["events"], 1)
        self.assertEqual(result["counts"]["cards"], 1)
        self.assertEqual(result["findings"], [])
