"""The count behind ``render.invented``, on made-up words and captions."""

import collections
import contextlib
import io
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from captionarr import recognition
from captionarr.recognition import Chunk
from captionarr.store import Store
from tests.fixtures.episodes import generate
from tests.test_recognition import video
from tests.test_render import spoken
from tools import study_invented as tool

SECRET = "zyphquorl"
LONELY = "Thank you."
WORDS = [*spoken(f"The {SECRET} is closed.", 1), *spoken(LONELY, 20), *spoken("Run now.", 40), *spoken(LONELY, 60)]


def captions(*more):
    rows = [(1, 3, "", f"The {SECRET} is closed."), (40, 42, "", "Run now."), *more]
    return generate.ass(sorted(rows)).encode()


class Counting(unittest.TestCase):
    def test_what_the_captions_have_was_said(self):
        def found(reference, distance):
            count = tool.episode(WORDS, reference)[distance]
            return count["left_out"], count["said"]

        self.assertEqual(found(captions(), 10.0), (2, 0))
        self.assertEqual(found(captions((21, 23, "", "Oh, thank you!")), 10.0), (2, 1))
        self.assertEqual(found(captions((25, 27, "", "Thank you.")), 10.0), (2, 0))  # another moment
        self.assertEqual(found(captions((20, 22, "", "You thank them.")), 10.0), (2, 0))  # another order
        twice = [*WORDS[:4], *spoken("Thank you. Thank you.", 20), *WORDS[6:8]]
        self.assertEqual(tool.episode(twice, captions())[10.0]["left_out"], 2)

    def test_one_half_chooses_and_the_other_has_to_confirm(self):
        good, few, bad = (collections.Counter(left_out=n, said=k) for n, k in ((20, 1), (19, 0), (20, 2)))
        two, five, ten, more = tool.DISTANCES
        first = {two: bad, five: good, ten: good, more: few}
        self.assertEqual(tool.verdict({1: first, 0: {**first, two: good}}), (five, True))
        for other in (bad, few):
            self.assertEqual(tool.verdict({1: first, 0: {**first, five: other}}), (five, False))
        self.assertEqual(tool.verdict({1: dict.fromkeys(first, few), 0: first}), (None, False))

    def test_the_command_reads_a_library_and_prints_counts_only(self):
        with tempfile.TemporaryDirectory() as folder:
            top = pathlib.Path(folder)
            with Store(top / "state") as store:
                source = store.record("/synthetic/ep-1.mkv", video(), store.add_item("ep-1")).source
                asked = recognition.Request("made-up 1.0", "m", "r", "en", "", {}, {})
                run = recognition.begin(store, source, 1, asked)
                number = recognition.finish(store, run, WORDS, [Chunk(0, 70)])
            before = (top / "state/state.db").read_bytes()
            (top / "a.ass").write_bytes(captions())
            one = {"show": 1, "state": str(top / "state"), "transcript": number, "reference": str(top / "a.ass")}
            rows = [one, {**one, "show": 2}, {**one, "state": str(top / "none")}, {**one, "transcript": 99}]
            (top / "m.json").write_text(json.dumps(rows))
            out = io.StringIO()
            with contextlib.redirect_stdout(out), mock.patch.object(tool, "LEAST", 2):
                self.assertEqual(tool.main([str(top / "m.json")]), 0)
            self.assertEqual((top / "state/state.db").read_bytes(), before)
        said = out.getvalue()
        self.assertIn("choose: 1 shows, 1 episodes\n     2 s: 2 phrases left out, 0 of them in the captions", said)
        self.assertIn("2 s was chosen and is confirmed", said)
        self.assertIn("not used: 1, OperationalError", said)
        self.assertIn("not used: 1, StoreError", said)
        self.assertNotIn(SECRET, said)
        self.assertNotIn(folder, said)


if __name__ == "__main__":
    unittest.main()
