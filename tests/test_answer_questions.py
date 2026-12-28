"""C43: the questions of a library, and the answers of its owner. Everything is made up."""

import contextlib
import io
import unittest

from captionarr import library
from tests import test_library as made
from tests.test_library import ANIME, SHOW, setUpModule, tearDownModule  # noqa: F401 - unittest looks for them here
from tools import answer_questions as tool

OTHER = "Vacant Meridian"


class Asking(made.Case):
    def run_tool(self, *more, code=0):
        said, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(err):
            self.assertEqual(tool.main([str(self.store.folder), *map(str, more)]), code, err.getvalue())
        self.assertNotIn(str(self.top), said.getvalue() + err.getvalue())
        return said.getvalue() if code == 0 else err.getvalue()

    def number(self, path):
        return self.one(path).show


class Captions(Asking):
    def setUp(self):
        super().setUp()
        self.doubtful = self.episode(1, 1, texts=("",))
        self.run_all(lambda *_: None)
        self.official = self.episode(2, 2, texts=("",))
        self.run_all()
        self.other = self.episode(1, 3, show=OTHER)
        self.assertEqual(sorted(self.run_all().values()), [
            ("asks", "captions_doubtful"), ("ready", "no_captions"), ("skipped", "official_captions")])  # fmt: skip

    def test_a_doubtful_show_is_listed_answered_and_asked_again(self):
        show = self.number(self.doubtful)
        said = self.run_tool()
        self.assertTrue(said.startswith("Private: "))
        self.assertIn(f"{show}  {SHOW}: may have captions of its English dub already (1 video)\n", said)
        self.assertIn("--make is also for 1 video of it with official captions", said)
        self.assertNotIn(OTHER, said)
        said = self.run_tool("--make", show)
        self.assertIn("Open questions: 0", said)
        self.assertIn(f"{SHOW}: make subtitles, also with official captions", said)
        for path in (self.doubtful, self.official):
            self.assertEqual((self.one(path).state, self.one(path).reason), ("ready", "chosen"))
        self.assertIn(f"{SHOW}: leave out", self.run_tool("--leave", show))
        self.assertEqual(self.one(self.doubtful).state, "skipped")
        said = self.run_tool("--undo", show)
        self.assertIn("Open questions: 1", said)
        self.assertNotIn("Answered", said)
        self.assertEqual(self.one(self.official).reason, "official_captions")

    def test_a_wrong_number_keeps_no_answer(self):
        show = self.number(self.doubtful)
        for more, why in (((99,), "99 is not in the list"), ((self.number(self.other),), "is not in the list")):
            self.assertIn(why, self.run_tool("--make", show, *more, code=1))
        self.assertIn(f"{show} has two answers", self.run_tool("--make", show, "--leave", show, code=1))
        self.assertEqual(self.count("wanted"), 0)

    def test_a_folder_without_a_library_stays_as_it_is(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(tool.main([str(self.top / "nothing")]), 1)
        self.assertIn("there is no library", err.getvalue())
        self.assertFalse((self.top / "nothing").exists())


class Mixed(Asking):
    kind = "mixed"

    def test_whether_it_is_anime_gives_no_more_than_that(self):
        path = self.episode(1, 1, texts=("",))
        self.put("Someone Without A Number.mkv")
        self.run_all()
        said = self.run_tool()
        self.assertIn(f"{SHOW}: is it anime? (1 video)", said)
        self.assertIn("1 video with an unclear name", said)
        self.run_tool("--make", self.number(path))
        self.assertEqual(library.questions(self.store, self.now)[0].answer, "belongs")
        self.run_all()
        self.assertEqual(self.one(path).reason, "official_captions")  # still respected
        self.assertIn(f"{SHOW}: make subtitles\n", self.run_tool())

    def test_a_yes_is_not_offered_twice(self):
        first = self.episode(1, 1)
        self.run_all()
        self.run_tool("--make", self.number(first))
        self.run_all()
        self.episode(2, 1)
        self.assertEqual(self.run_all()[str(first.relative_to(self.media)).replace("E01", "E02")][0], "asks")
        self.assertIn("only --leave helps here", self.run_tool())

    def test_what_a_yes_cannot_settle(self):
        first = self.episode(1, 1)
        self.put(f"{SHOW}/tvshow.nfo", ANIME)
        self.run_all()
        copy = self.episode(2, 1)
        self.run_all()
        self.assertEqual(self.one(copy).reason, "other_episode")
        self.assertIn("only --leave helps here", self.run_tool())
        show = self.number(first)
        self.assertIn("--make cannot settle", self.run_tool("--make", show, code=1))
        self.assertIn(f"{SHOW}: leave out", self.run_tool("--leave", show))


if __name__ == "__main__":
    unittest.main()
