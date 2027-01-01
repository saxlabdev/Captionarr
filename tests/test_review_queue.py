import unittest

from tests.test_readability import sample
from tools.review_queue import page, queue
from tools.score_captions import InvalidInput


class ReviewQueue(unittest.TestCase):
    def test_nested_and_out_of_order(self):
        data = sample((3, 4, "Third"), (0, 6, "Long"), (1, 2, "Second"), (6.02, 7, "Last"))
        report = queue(data, "ass", 24)
        self.assertEqual([(x["cue"], x["gap"]) for x in report["items"]],
                         [(2, -5000), (3, -3000), (4, 20)])
        self.assertEqual(report["items"][-1]["reasons"], ["Gap under two frames"])

    def test_unrounded_speed_and_privacy(self):
        data = sample((0, 1.04, "x" * 21), (2, 2.5, "Private"), (3, 3, "Stop"))
        result = queue(data, "ass")
        self.assertEqual([x["cue"] for x in result["items"]], [3, 1, 2])
        self.assertEqual(result["items"][1]["missing"], 10)
        self.assertEqual(result["items"][2]["reasons"], ["Under 5/6 second"])
        output = page(data, "ass")
        self.assertNotIn("Private", output)
        self.assertNotIn("x" * 21, output)
        self.assertNotIn("/*REPORT*/", output)

    def test_srt(self):
        data = b"1\r\n00:00:01,000 --> 00:00:02,000\r\n<i>12345678901234567890</i>\r\n"
        self.assertEqual(queue(data, "srt", 25)["items"], [])
        for bad in (data + data, data + b"\r\nBAD", data.replace(b"01,000", b"61,000"), b"\xff"):
            with self.assertRaises(InvalidInput):
                queue(bad, "srt")
        for rate in (float("nan"), 0, 241):
            with self.assertRaises(InvalidInput):
                queue(data, "srt", rate)
        with self.assertRaises(InvalidInput):
            queue(data, "srt", styles=["Dialogue"])

    def test_cli_does_not_overwrite_or_leak_paths(self):
        import subprocess
        import sys
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, "private-title.ass")
            source.write_bytes(sample((0, 1, "Secret")))
            output = Path(folder, "index.html")
            command = [sys.executable, "-B", "-m", "tools.review_queue", str(source), str(output)]
            subprocess.run(command, check=True)
            html = output.read_text(encoding="utf-8")
            self.assertNotIn("private-title", html)
            self.assertNotIn("Secret", html)
            output.write_bytes(b"unchanged")
            result = subprocess.run(command, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn(b"private-title", result.stderr)
            self.assertEqual(output.read_bytes(), b"unchanged")

    def test_index_tracks_source_order_without_text(self):
        from tools.review_queue import preview_index
        data = (b"[Events]\nDialogue: 0,0:00:03.00,0:00:04.00,D,,0,0,0,,Later\n"
                b"Dialogue: 0,0:00:00.00,0:00:01.00,Sign,,0,0,0,,Hidden\n"
                b"Dialogue: 0,0:00:01.00,0:00:02.00,D,,0,0,0,,Earlier")
        index = preview_index(data, "ass", ["D"])
        self.assertEqual(index["positions"], [(1000, 2000, 2), (3000, 4000, 0)])
        self.assertNotIn("Earlier", page(data, "ass", styles=["D"]))
        self.assertNotIn("Hidden", page(data, "ass", styles=["D"]))

    def test_preview_bound_to_exact_bytes(self):
        from tools.review_queue import preview_index
        data = (b"2\r\n00:00:01,500 --> 00:00:02,000\r\nTest\r\n \r\n"
                b"1\r\n00:00:00,500 --> 00:00:01,500\r\nOther")
        index = preview_index(data, "srt", None)
        self.assertEqual(index["positions"], [(500, 1500, 1), (1500, 2000, 0)])
        self.assertNotEqual(index["digest"], preview_index(data.replace(b"Test", b"Next"), "srt", None)["digest"])
