"""Invented picture samples, independent of subtitle text and reference timings."""

import unittest

from tools.study_picture_cuts import detect, sweep


class PictureCuts(unittest.TestCase):
    def test_irregular_clock_and_equal_brightness_color_cut(self):
        red, green = bytes((255, 0, 0)), bytes((0, 255, 0))
        frames = (red, red, red, green, green, green)
        result = detect(zip([0, 40, 81, 115, 153, 197], frames))
        self.assertEqual(result.cuts, ((3, 115),))
        self.assertEqual(result.adjacent, 1)

    def test_flash_has_two_raw_edges_but_no_persistent_cut(self):
        result = detect((i*40, bytes([v]*3)) for i, v in enumerate((0, 0, 0, 255, 0, 0, 0)))
        self.assertEqual((result.adjacent, result.cuts), (2, ()))

    def test_refuse_missing_context_and_bad_frames(self):
        for frames in ([], [(0, b"abc")]*4,
                       [(0, b"abc"), (40, b"abc"), (80, b"ab"), (120, b"abc")],
                       [(0, b""), (40, b""), (80, b""), (120, b"")]):
            with self.assertRaises(ValueError):
                detect(frames)

    def test_controlled_grid(self):
        result = sweep()
        self.assertEqual(result["flash"]["false"], 0)
        self.assertEqual(result["hard"]["hits"], 7)
        self.assertEqual(result["motion"]["false"], 0)
        self.assertGreater(result["flash"]["raw"], 0)
        self.assertGreater(result["brief"]["missed"], 0)

    def test_short_context_swaps_misses_for_flash_errors(self):
        short = sweep(2)
        self.assertEqual(short["brief"]["hits"], 14)
        self.assertEqual(short["flash"]["false"], 0)
        self.assertEqual(short["double_flash"]["false"], 14)
        self.assertEqual(sweep(3)["double_flash"]["false"], 0)

    def test_decoded_synthetic_video(self):
        import subprocess
        from tools.study_picture_cuts import picture

        frames = [picture(i >= 12, i) for i in range(24)]
        command = ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                   "-s", "32x18", "-r", "24", "-i", "-", "-c:v", "ffv1", "-f", "matroska", "-"]
        video = subprocess.run(command, input=b"".join(frames), capture_output=True, check=True).stdout
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                             input=video, capture_output=True, check=True).stdout
        size = len(frames[0])
        self.assertEqual(len(raw), len(frames)*size)
        result = detect((i*1000//24, raw[i*size:(i+1)*size]) for i in range(len(frames)))
        self.assertEqual(result.cuts, ((12, 500),))
        spatial = detect(((i*1000//24, raw[i*size:(i+1)*size]) for i in range(len(frames))),
                         context=2, spatial=True)
        self.assertEqual(spatial.cuts, result.cuts)

    def test_picture_change_comparison(self):
        from tools.study_picture_cuts import comparison
        result = comparison()
        old, new = result["adjacent_context"], result["spatial"]
        self.assertEqual(old["double_flash"]["false"], 14)
        self.assertEqual(new["double_flash"]["false"], 0)
        self.assertEqual(new["brief"]["hits"], 14)
        self.assertEqual(new["hard"]["hits"], 7)
        self.assertEqual(new["rapid"]["hits"], 21)
        self.assertEqual(old["subtle_scene"]["missed"], 7)
        self.assertEqual(new["subtle_scene"]["hits"], 7)
        self.assertEqual(new["exposure"]["false"], 0)
        self.assertEqual(new["low_contrast"]["missed"], 7)
        self.assertEqual(new["flat_scene"]["hits"], 7)

    def test_repeated_bright_picture_can_be_a_real_insert(self):
        from tools.study_picture_cuts import comparison
        self.assertEqual(comparison()["spatial"]["white_insert"]["missed"], 14)

    def test_flash_timestamps_are_kept_for_review(self):
        from tools.study_picture_cuts import examples
        frames = next(frames for kind, frames, _ in examples() if kind == "double_flash")
        result = detect(((i*41, f) for i, f in enumerate(frames)), context=2, spatial=True)
        self.assertEqual(result.cuts, ())
        self.assertEqual(result.ambiguous, ((10, 410), (12, 492)))
