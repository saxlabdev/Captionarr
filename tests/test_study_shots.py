"""Check synthetic shot transitions with the same ASS player used in renderer tests."""
from fractions import Fraction
from pathlib import Path
import subprocess
import tempfile
import unittest

from captionarr import render
from tools.study_shots import RATES, adjust, fixture, sweep


class ShotEdges(unittest.TestCase):
    def test_actual_player_has_two_blank_frames_before_new_dialogue(self):
        with tempfile.TemporaryDirectory() as folder:
            for rate in RATES:
                with self.subTest(rate=rate):
                    cues, speech, pts, cut = fixture(rate)
                    output, counts = adjust(cues, speech, pts, [cut])
                    self.assertEqual(counts["changed"], 2)
                    self.assertEqual([(c.words, c.lines) for c in cues], [(c.words, c.lines) for c in output])
                    Path(folder, "test.ass").write_bytes(render.ass(output))
                    raw = subprocess.run([
                        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=black:s=320x180:r={rate}:d=5",
                        "-vf", f"ass=test.ass,trim=start_frame={cut-3}:end_frame={cut+2}",
                        "-pix_fmt", "gray", "-f", "rawvideo", "-"
                    ], cwd=folder, capture_output=True, check=True).stdout
                    size = 320 * 180
                    self.assertEqual(len(raw), 5 * size)
                    self.assertEqual([max(raw[i:i+size]) > 60 for i in range(0, len(raw), size)],
                                     [True, False, False, True, True])

    def test_continuing_dialogue_and_fast_conflict(self):
        _, _, pts, cut = fixture(Fraction(24))
        for span, reason in [((100, 230), "continuing"), ((100, 240), "review"), ((155, 185), "review")]:
            cue = render.Cue(140, 235, ("Look!",), (0,))
            result, counts = adjust([cue], [span], pts, [cut])
            self.assertEqual(result, [cue])
            self.assertEqual(counts[reason], 1)

    def test_variable_spacing_uses_actual_frames(self):
        pts = [0, 40, 75, 123, 162, 201, 240, 280, 318, 351, 401, 440]
        cue = render.Cue(0, 39, ("Hi.",), (0,))
        with self.assertRaises(ValueError):
            adjust([cue], [(0, 30)], [0, 40, 40], [2])
        with self.assertRaises(ValueError):
            adjust([cue], [], pts, [8])

    def test_sweep(self):
        self.assertEqual(sweep()["rates"], 7)

    def test_variable_clock_and_protected_reveal(self):
        cues, speech, pts, cut = fixture(24)
        pts[cut-2] = 1903
        pts[cut-1] = 1966
        output, _ = adjust(cues, speech, pts, [cut], reveals={1})
        self.assertEqual(output[0].end, 190)
        self.assertEqual(output[1].start, 206)
        self.assertEqual(adjust(output, speech, pts, [cut], reveals={1})[0], output)

    def test_cannot_fit_two_blank_frames_without_cutting_speech(self):
        cues, speech, pts, cut = fixture(24, outgoing=198, incoming=230)
        output, counts = adjust(cues, speech, pts, [cut])
        self.assertEqual(output[0], cues[0])
        self.assertEqual(counts["review"], 1)

    def test_keep_readable_line_when_retiming_would_make_it_fast(self):
        _, _, pts, cut = fixture(24)
        cue = render.Cue(180, 310, ("We must leave right now.",), (0,))
        out, counts = adjust([cue], [(208, 292)], pts, [cut])
        self.assertEqual(out, [cue])
        self.assertEqual(counts["review"], 1)

    def test_grid_reports_remaining_conflicts(self):
        grid = sweep()["grid"]
        self.assertEqual(grid["exchanges"], 224)
        self.assertEqual(grid["changed"] + grid["review"] + grid["unchanged"], 448)
        self.assertEqual((grid["before_early"], grid["after_early"]), (126, 0))
        self.assertEqual((grid["before_spill"], grid["after_spill"]), (42, 14))
        for key in ("fast", "bad_gap", "short"):
            self.assertEqual(grid["after_" + key], 0)

    def test_continuing_speech_does_not_cancel_reveal(self):
        for rate in RATES:
            _, _, pts, cut = fixture(rate)
            cue = render.Cue(78, 280, ("Wait.",), (0,))
            out, counts = adjust([cue], [(100, 230)], pts, [cut], reveals={0})
            self.assertEqual((out[0].start, out[0].end), (100, 280))
            self.assertEqual(counts["changed"], 1)
            self.assertEqual(counts["unresolved_reveals"], 0)

    def test_reveal_can_wait_even_when_cut_conflicts_with_speech(self):
        _, _, pts, cut = fixture(24)
        cue = render.Cue(78, 224, ("Look!",), (0,))
        out, counts = adjust([cue], [(100, 198)], pts, [cut], reveals={0})
        self.assertEqual((out[0].start, out[0].end), (100, 224))
        self.assertEqual(counts["review"], 1)
        self.assertEqual(counts["unresolved_reveals"], 0)

    def test_unreadable_reveal_needs_explicit_review(self):
        _, _, pts, cut = fixture(24)
        cue = render.Cue(146, 241, ("Look!",), (0,))
        out, counts = adjust([cue], [(168, 231)], pts, [cut], reveals={0})
        self.assertEqual(out, [cue])
        self.assertEqual((counts["unresolved_reveals"], counts["review"]), (1, 1))

    def test_already_aligned_end_can_still_clip_speech(self):
        _, _, pts, cut = fixture(24)
        cue = render.Cue(50, 191, ("Look!",), (0,))
        out, counts = adjust([cue], [(50, 198)], pts, [cut])
        self.assertEqual(out, [cue])
        self.assertEqual(counts["review"], 1)
        self.assertEqual(counts["early_end"], 1)
