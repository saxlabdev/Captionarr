"""The timing sweep across frame rates: constants, gaps, caps and rounding. Synthetic words only."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from captionarr.render import Layout, cues
from tools.study_timing import GUIDE, RATES, scenarios, sweep


class Timing(unittest.TestCase):
    def test_rates_widen_the_frame_gap_and_the_twenty_frame_least(self):
        got = {r: (Layout(fps=r).frames(2), Layout(fps=r).frames(20), Layout(fps=r).frames(12)) for r in RATES}
        self.assertEqual(got[24], (9, 84, 50))
        self.assertEqual(got[30], (7, 67, 40))
        self.assertEqual(got[60], (4, 34, 20))
        self.assertLess(got[60][1], GUIDE)  # 20 frames at 60 fps is under 5/6 s
        self.assertGreaterEqual(got[24][1], GUIDE)

    def test_dense_gaps_are_the_two_frame_gap(self):
        for rate in RATES:
            layout = Layout(fps=rate)
            got = cues(scenarios()["dense"], layout)
            gaps = {got[i + 1].start - got[i].end for i in range(len(got) - 1)}
            self.assertEqual(gaps, {layout.frames(2)}, rate)

    def test_long_cue_caps_at_seven_seconds_and_crowded_end_is_clipped(self):
        for rate in RATES:
            layout = Layout(fps=rate)
            self.assertEqual(max(q.end - q.start for q in cues(scenarios()["long"], layout)), 700)
            got = cues(scenarios()["crowded_end"], layout, duration=9.8)
            self.assertEqual(got[-1].end, 980)
            self.assertGreaterEqual(got[-1].end - got[-1].start, 100)

    def test_default_rate_matches_the_nearest_rate_and_rounding_is_centiseconds(self):
        got = sweep()
        self.assertEqual(got["default"]["gap"], got["rates"]["23.976"]["gap"])
        self.assertIn("variable_rate", got)
        for rate in got["rates"].values():
            for name, one in rate.items():
                if isinstance(one, dict) and "cues" in one:
                    self.assertTrue(all(isinstance(v, int) for v in (one["shortest"], one["longest"]) if v is not None))

    def test_cli_prints_the_sweep_without_reading_anything(self):
        tool = Path(__file__).resolve().parents[1] / "tools/study_timing.py"
        r = subprocess.run([sys.executable, "-B", str(tool)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(set(data), {"guide", "variable_rate", "rates", "default"})
        self.assertEqual(set(data["rates"]), {str(x) for x in RATES})


if __name__ == "__main__":
    unittest.main()
