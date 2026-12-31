"""Disposable choices and word positions for #411."""

import unittest
from dataclasses import replace

from tools.study_history import History, Identity, Selection


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.a = Identity("show", "dub", 1, 5, 1, "Mira Vale")
        self.b = replace(self.a, number=2, spelling="Mira")
        self.book = History((self.a, self.b), "show", "dub", 3, "take1", ("mirror",) * 5)
        self.pick = Selection("take1", (0, 2, 4), "mirror")
        self.live = {self.a, self.b}

    def change(self, action, **options):
        self.book.change(self.book.head, "viewer", "reviewed scene", action, self.a, **options)

    def test_three_of_five_survive_reflow_and_undo(self):
        before = self.book.render(self.live, 15)
        self.change("approve")
        self.change("correct", selection=self.pick)
        expected = b"Mira Vale mirror Mira Vale mirror Mira Vale"
        for width in (12, 15, 50):
            self.assertEqual(self.book.render(self.live, width).replace(b"\n", b" "), expected)
        self.assertEqual(self.book.render({self.b}, 15), before)
        self.change("exclude")
        self.assertEqual(self.book.render(self.live, 15), before)
        self.book.restore(3, 2, "viewer", "restore approval")
        self.assertEqual(self.book.render(self.live, 50), expected)
        self.book.restore(4, 0, "viewer", "start over")
        self.assertEqual(self.book.render(self.live, 15), before)
        self.assertEqual(self.book.head, 5)
        self.assertEqual(self.book.revisions[2].actor, "viewer")
        self.assertEqual(self.book.revisions[-1].reason, "start over")

    def test_merge_split_retains_original_ids_and_exclusions(self):
        self.change("exclude")
        self.change("merge", other=self.b)
        self.assertEqual(self.book.group(self.a), {self.a, self.b})
        self.change("split", other=self.b)
        self.assertEqual(self.book.group(self.a), {self.a})
        self.assertEqual(self.book.state(self.a), "excluded")
        self.assertEqual(self.book.state(self.b), "proposed")
        self.book.restore(3, 2, "viewer", "restore link")
        self.assertEqual(self.book.group(self.b), {self.a, self.b})

    def test_wrong_scope_unknown_identity_and_self_merge(self):
        for other in (self.a, replace(self.b, dub="alt"), replace(self.b, show="reboot"),
                      replace(self.b, last=4), replace(self.b, number=9)):
            with self.assertRaises(ValueError):
                self.change("merge", other=other)
        self.assertEqual(self.book.head, 0)

    def test_invalid_batches_are_atomic(self):
        with self.assertRaises(ValueError):
            self.change("correct", selection=self.pick)
        self.change("approve")
        for changes in (dict(transcript="old"), dict(heard="other"), dict(indices=(1, 1)),
                        dict(indices=(-1,)), dict(indices=(0, 5)), dict(indices=())):
            with self.assertRaises(ValueError):
                self.change("correct", selection=replace(self.pick, **changes))
        self.assertEqual(self.book.head, 1)
        self.change("correct", selection=self.pick)
        with self.assertRaises(ValueError):
            self.change("correct", selection=replace(self.pick, indices=(1, 2)))
        self.assertEqual(self.book.head, 2)

    def test_stale_edits_and_bad_restore(self):
        self.change("approve")
        with self.assertRaises(ValueError):
            self.book.change(0, "viewer", "stale", "exclude", self.a)
        for head, target in ((0, 0), (1, -1), (1, 2)):
            with self.assertRaises(ValueError):
                self.book.restore(head, target, "viewer", "stale")
        self.assertEqual(self.book.head, 1)

    def test_real_range_conflict_and_duplicate_local_id(self):
        shorter = replace(self.b, last=4)
        self.book = History((self.a, shorter), "show", "dub", 3, "take1", ("mirror",))
        with self.assertRaises(ValueError):
            self.change("merge", other=shorter)
        for other in (replace(self.b, number=1), replace(self.b, show="other"),
                      replace(self.b, dub="other"), replace(self.b, first=4)):
            with self.assertRaises(ValueError):
                History((self.a, other), "show", "dub", 3, "take1", ("mirror",))

    def test_take_back_preserves_later_unrelated_edits(self):
        self.change("approve")
        self.change("correct", selection=self.pick)
        self.book.change(2, "viewer", "second term", "approve", self.b)
        self.book.change(3, "viewer", "other occurrence", "correct", self.b,
                         selection=replace(self.pick, indices=(1,)))
        self.change("take_back", selection=self.pick)
        self.assertEqual(self.book.render(self.live, 60), b"mirror Mira mirror mirror mirror")
        with self.assertRaises(ValueError):
            self.change("take_back", selection=replace(self.pick, indices=(1,)))
        self.assertEqual(self.book.head, 5)

    def test_ass_reflow_and_restore(self):
        from captionarr import render
        from tests.test_render import spoken

        text = ("Find mirror before dawn and tell mirror to wait while mirror and I go "
                "looking for mirror near the old mirror shop.")
        words = spoken(text)
        self.book = History((self.a,), "show", "dub", 3, "take1", text.split())
        selection = Selection("take1", (1, 10, 20), "mirror")
        original = tuple(words)

        def preview(width, expected):
            readings = self.book.readings("take1", words, self.live)
            cues, gone = render.finished(words, readings, render.Layout(width=width))
            self.assertFalse(gone)
            self.assertEqual([i for cue in cues for i in cue.words], list(range(len(words))))
            for cue in cues:
                self.assertEqual(" ".join(cue.lines), " ".join(expected[i] for i in cue.words))
            data = render.ass(cues)
            lines = [line.split(",", 9)[-1] for line in data.decode().splitlines() if line.startswith("Dialogue:")]
            self.assertEqual(" ".join(lines).replace(r"\N", " "), " ".join(expected))
            return data, len(cues)

        widths = (20, 32, 42)
        before = {w: preview(w, text.split()) for w in widths}
        self.change("approve")
        self.change("correct", selection=selection)
        expected = text.split()
        for i in selection.indices:
            expected[i] = "Mira Vale"
        self.assertGreater(len({preview(w, expected)[1] for w in widths}), 1)
        self.assertEqual(self.book.readings("take1", words, set()), [])
        for key, source in (("take2", words), ("take1", words[1:]), ("take1", spoken(text.replace("dawn", "noon")))):
            with self.assertRaises(ValueError):
                self.book.readings(key, source, self.live)
        self.change("take_back", selection=selection)
        self.assertEqual({w: preview(w, text.split()) for w in widths}, before)
        self.assertEqual(tuple(words), original)
