"""Fixed dialogue and speech times, no private media."""
import unittest

from captionarr import render
from tools.study_reading_time import adjust, exchange, measure, sweep
from tools.study_timing import RATES


class ReadingTime(unittest.TestCase):
    def test_exchange_preserves_content_and_improves_both_speech_edges(self):
        spoken = exchange(2.2, 1.4)
        original = render.cues(spoken)
        changed = adjust(original, spoken, 23.976)
        self.assertEqual([(c.start, c.end) for c in original], [(18, 199), (208, 390)])
        self.assertEqual([(c.start, c.end) for c in changed], [(18, 208), (217, 390)])
        self.assertEqual(measure(original, 23.976)["fast"], 1)
        self.assertEqual(measure(changed, 23.976)["fast"], 0)
        self.assertEqual([(c.lines, c.words) for c in changed], [(c.lines, c.words) for c in original])
        self.assertEqual(adjust(changed, spoken, 23.976), changed)

    def test_short_donor_unknown_rate_and_cut_hold(self):
        for fps in (None, "variable"):
            self.assertEqual(adjust([], [], fps), [])
        spoken = exchange(2.2, 1.4)
        original = render.cues(spoken)
        for fps in (None, "variable"):
            self.assertEqual(adjust(original, spoken, fps), original)
        self.assertEqual(adjust(original, spoken, 24, cuts=[212]), original)
        crowded = render.cues(spoken, duration=2.90)
        self.assertEqual(adjust(crowded, spoken, 24), crowded)

    def test_half_second_is_independent_of_frame_rate(self):
        for fps in RATES:
            gap = render.Layout(fps=fps).frames(2)
            for space in (49, 50):
                original = [render.Cue(0, 100, ("Hi.",), (0,)), render.Cue(100+space, 260, ("Yes.",), (1,))]
                changed = adjust(original, [], fps, chain=True)
                self.assertEqual(changed[0].end, 149-gap if space == 49 else 100)
            capped = [render.Cue(0, 700, ("Hi.",), (0,)), render.Cue(740, 850, ("Yes.",), (1,))]
            self.assertEqual(adjust(capped, [], fps, chain=True), capped)

    def test_every_rate(self):
        for row in sweep().values():
            self.assertLess(row["transfer"]["fast"], row["original"]["fast"])
            for metric in ("under_guide", "under_frames", "over_17", "bad_gap", "over_cap"):
                self.assertLessEqual(row["transfer"][metric], row["original"][metric])

    def test_mixed_speech_never_trades_one_readability_failure_for_another(self):
        from tools.study_reading_time import mixed
        for fps in RATES:
            for speech in mixed():
                original = render.cues(speech, render.Layout(fps=fps))
                adjusted = adjust(original, speech, fps)
                self.assertEqual(len(original), len(adjusted))
                for a, b in zip(original, adjusted, strict=True):
                    self.assertEqual((a.lines, a.words), (b.lines, b.words))
                    self.assertTrue(a.start <= b.start < b.end <= original[-1].end)
                    if a.start != b.start:
                        self.assertLessEqual(b.start, 100 * speech[b.words[0]].start + 1e-6)
                    if a.end != b.end:
                        self.assertLessEqual(b.end, 100 * speech[b.words[-1]].end + 1e-6)
                    before, after = measure([a], fps), measure([b], fps)
                    for key in before:
                        self.assertLessEqual(after[key], before[key])
                self.assertEqual(measure(adjusted, fps)["bad_gap"], 0)

    def test_isolated_speech_and_cut(self):
        from tools.study_reading_time import isolated
        cue = render.Cue(78, 230, ("Wait for me.",), (0,))
        for fps in RATES:
            moved = isolated(cue, 100, 200, fps, earliest=0, latest=300)
            self.assertTrue(0 <= 100 - moved.start <= 200 / fps)
            self.assertEqual(moved.end, 250)
            self.assertEqual(isolated(cue, 100, 200, fps, earliest=0, latest=240), cue)
            self.assertEqual(isolated(cue, 100, 200, fps, earliest=0, latest=300, cuts=[245]), cue)

    def test_structure(self):
        from tools.study_structure import wrap
        self.assertEqual(wrap(["Stay here."]), ("Stay here.",))
        self.assertEqual(wrap(["Wait!", "Why?"]), ("-Wait!", "-Why?"))
        self.assertIsNone(wrap(["One", "Two", "Three"]))
        self.assertIsNone(wrap(["Wait!", "A" * 42]))
        self.assertIsNone(wrap(["North Vale"], phrases=["North Vale"], width=6))
        text = "Stay here, and wait until the storm has passed."
        rows = wrap([text], phrases=["has passed."])
        self.assertEqual(" ".join(rows), text)
        self.assertGreaterEqual(len(rows[0].split()), 3)
        self.assertLessEqual(len(rows[0]), len(rows[1]))
        self.assertTrue(rows[1].endswith("has passed."))
