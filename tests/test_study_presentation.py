"""The independent serialized-file check: parse, bounds, overlap, fast runs, thresholds, skipped events."""

import json
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

from tools.study_presentation import CHILD, FAST, LONGEST_MS, SHORT_MS, ass_cues, measure, srt_cues

HEAD = "[Script Info]\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"


def ass(*rows):
    return HEAD + "".join(row + "\n" for row in rows)


def dlg(start, end, text="Hello there."):
    return f"Dialogue: 0,{start},{end},Dialogue,,0,0,0,,{text}"


class Check(unittest.TestCase):
    def test_ass_counts(self):
        text = ass(dlg("0:00:01.00", "0:00:03.00"), dlg("0:00:03.09", "0:00:05.00", r"Line one\NLine two"))
        cues, skipped = ass_cues(text)
        m = measure(cues, skipped)
        self.assertEqual(m["cues"], 2)
        self.assertEqual(m["skipped"], 0)
        self.assertEqual(m["max_lines"], 2)
        self.assertEqual(m["max_width"], 12)
        self.assertEqual(m["gap_min"], 90)
        self.assertEqual(m["overlaps"], 0)

    def test_gaps_overlaps_bounds(self):
        cues = [(0, 1000, ["a"]), (900, 2000, ["b"]), (2500, 3000, ["c"])]
        m = measure(cues, [], duration=2.8)
        self.assertEqual(m["overlaps"], 1)
        self.assertEqual(m["gap_zero"], 0)
        self.assertEqual(m["past_duration"], 1)  # the third ends at 3000 > 2800
        self.assertEqual(measure([(-5, 100, ["x"])], [])["before_zero"], 1)

    def test_fast_and_thresholds(self):
        m = measure([(0, 420, ["x" * 39])], [])
        self.assertEqual(m["fast"], 1)
        self.assertEqual(m["fast_child"], 1)
        self.assertGreater(m["max_cps"], FAST)
        m = measure([(0, SHORT_MS - 1, ["a"]), (0, SHORT_MS, ["b"]), (0, LONGEST_MS + 1, ["c"])], [])
        self.assertEqual(m["under_short"], 1)   # 832 is under, 833 is not
        self.assertEqual(m["over_longest"], 1)

    def test_fps_makes_the_least_and_is_else_unmeasured(self):
        m = measure([(0, 800, ["a"]), (0, 900, ["b"])], [], fps=24)
        self.assertEqual(m["least_ms"], 834)
        self.assertEqual(m["frame_thresholds"], "applied")
        self.assertEqual(m["under_least"], 1)
        m = measure([(0, 800, ["a"])], [])
        self.assertIsNone(m["least_ms"])
        self.assertEqual(m["frame_thresholds"], "not applied")
        self.assertIsNone(m["under_least"])

    def test_empty_output_and_skipped_events(self):
        cues, skipped = ass_cues(HEAD)
        m = measure(cues, skipped)
        self.assertTrue(m["empty"])
        self.assertEqual(m["cues"], 0)
        cues, skipped = ass_cues(ass(dlg("0:00:01.00", "0:00:02.00"), "Dialogue: 0,0:00:xx,0:00:03.00,Dialogue,,0,0,0,,oops"))
        self.assertEqual(len(cues), 1)
        self.assertEqual(skipped, {"time": 1})

    def test_srt_parse(self):
        text = "1\n00:00:01,000 --> 00:00:02,500\nHello there.\n\n2\n00:00:02,600 --> 00:00:03,000\nBye.\n"
        cues, skipped = srt_cues(text)
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0][:2], (1000, 2500))
        self.assertEqual(skipped, Counter())
        m = measure(cues, skipped, fps=30)
        self.assertEqual(m["gap_min"], 100)

    def test_cli_prints_counts(self):
        import tempfile
        tool = Path(__file__).resolve().parents[1] / "tools/study_presentation.py"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "check.ass"
            p.write_text(ass(dlg("0:00:01.00", "0:00:03.00")), encoding="utf-8")
            r = subprocess.run([sys.executable, "-B", str(tool), str(p), "--duration", "10", "--fps", "24"],
                               capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data["format"], "ass")
        self.assertEqual(data["cues"], 1)
        self.assertEqual(data["least_ms"], 834)


    def _cli(self, text, *args):
        import tempfile
        tool = Path(__file__).resolve().parents[1] / "tools/study_presentation.py"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "check.ass"
            p.write_text(text, encoding="utf-8")
            return subprocess.run([sys.executable, "-B", str(tool), str(p), *args],
                                  capture_output=True, text=True)

    def test_cli_never_prints_dialogue_text(self):
        r = self._cli("[Events]\nDialogue: SECRET_DIALOGUE_TEXT\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("SECRET", r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["skipped_reasons"], {"fields": 1})

    def test_empty_ass_is_not_read_as_srt(self):
        r = self._cli(HEAD)
        data = json.loads(r.stdout)
        self.assertEqual(data["format"], "ass")
        self.assertTrue(data["empty"])
        self.assertEqual((data["skipped"], data["skipped_reasons"]), (0, {}))

    def test_ass_with_an_arrow_is_still_ass(self):
        text = ass(dlg("0:00:01.00", "0:00:02.00", "A --> B"))
        data = json.loads(self._cli(text).stdout)
        self.assertEqual(data["format"], "ass")
        self.assertEqual(data["cues"], 1)

    def test_bad_fps_is_an_error(self):
        r = self._cli(ass(dlg("0:00:01.00", "0:00:02.00")), "--fps", "0")
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
