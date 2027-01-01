"""Fixed dialogue and speech times, no private media."""
import unittest

from captionarr import render
from tools.study_reading_time import adjust, exchange, measure, sweep
from tools.study_timing import RATES


class ReadingTime(unittest.TestCase):
    def test_exchange_preserves_content_and_improves_both_speech_edges(self):
        spoken = exchange(2.2, 1.4)
        original, _ = render._initial_cues(spoken, render.Layout())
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
        original, _ = render._initial_cues(spoken, render.Layout())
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
                original, _ = render._initial_cues(speech, render.Layout(fps=fps))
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

    def test_production_timing_on_mixed_exchanges(self):
        from tools.study_reading_time import mixed

        rescued = chained = 0
        for fps in RATES:
            layout = render.Layout(fps=fps)
            for speech in mixed():
                before, groups = render._initial_cues(speech, layout)
                after = render.cues(speech, layout)
                if before == after:
                    continue
                left, right = measure(before, fps), measure(after, fps)
                for key in left:
                    self.assertLessEqual(right[key], left[key])
                rescued += left["fast"] - right["fast"]
                self.assertEqual(before[-1].end, after[-1].end)
                self.assertEqual(before[0].start, after[0].start)
                for i, (a, b) in enumerate(zip(before, after, strict=True)):
                    self.assertEqual((a.lines, a.words), (b.lines, b.words))
                    if i:
                        old_gap = a.start - before[i-1].end
                        new_gap = b.start - after[i-1].end
                        if old_gap != new_gap:
                            chained += 1
                            self.assertTrue(layout.frames(2) < old_gap < 50)
                            self.assertEqual(new_gap, layout.frames(2))
                            self.assertEqual(a.start, b.start)
                    if a.start != b.start:
                        self.assertLess(a.start, b.start)
                        self.assertLessEqual(b.start / 100, min(w.start for w in groups[i]))
                        self.assertEqual(measure([b], fps)["over_17"], 0)
                    if a.end != b.end:
                        self.assertLess(a.end, b.end)
                        offset = max(w.end for w in groups[i])
                        if before[i+1].start == after[i+1].start:
                            self.assertLessEqual((b.end - 80) / 100, offset)
                        else:
                            self.assertLessEqual(b.end / 100, offset)
                        self.assertEqual(measure([b], fps)["fast"], 0)
        self.assertEqual(rescued, 48)
        self.assertEqual(chained, 102)

    def test_isolated_speech_and_cut(self):
        from tools.study_reading_time import isolated
        cue = render.Cue(78, 230, ("Wait for me.",), (0,))
        for fps in RATES:
            moved = isolated(cue, 100, 200, fps, earliest=0, latest=300)
            self.assertTrue(0 <= 100 - moved.start <= 200 / fps)
            self.assertEqual(moved.end, 250)
            self.assertEqual(isolated(cue, 100, 200, fps, earliest=0, latest=240), cue)
            self.assertEqual(isolated(cue, 100, 200, fps, earliest=0, latest=300, cuts=[245]), cue)
