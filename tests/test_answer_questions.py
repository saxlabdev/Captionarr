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

    def item(self, path):
        return self.one(path).item

    def reasons(self):
        return [(self.one(p).state, self.one(p).reason) for p in (self.doubtful, self.official)]

    def test_one_episode_is_turned_on_and_the_others_stay_as_they_are(self):
        show, doubtful, official = self.number(self.doubtful), self.item(self.doubtful), self.item(self.official)
        said = self.run_tool("--show", show)
        self.assertTrue(said.startswith("Private: "))
        self.assertIn(f"{SHOW}: 2 episodes\n", said)
        self.assertIn(f"{doubtful:6}  S01E01: may have captions of its English dub already\n", said)
        self.assertIn(f"{official:6}  S01E02: has official captions\n", said)
        self.assertNotIn(OTHER, said)
        said = self.run_tool("--show", show, "--make", doubtful)
        self.assertIn("S01E01: gets subtitles (your answer: make subtitles, also with official captions)\n", said)
        self.assertEqual(self.reasons(), [("ready", "chosen"), ("skipped", "official_captions")])
        self.run_tool("--show", show, "--make", official, "--leave", doubtful)
        self.assertEqual(self.reasons(), [("skipped", "chosen"), ("ready", "chosen")])
        self.run_tool("--show", show, "--undo", official, doubtful)
        self.assertEqual(self.reasons(), [("asks", "captions_doubtful"), ("skipped", "official_captions")])

    def test_the_answer_for_an_episode_wins_over_that_of_its_show(self):
        show, doubtful = self.number(self.doubtful), self.item(self.doubtful)
        self.run_tool("--leave", show)
        self.assertIn("S01E01: left out\n", self.run_tool("--show", show))
        self.run_tool("--show", show, "--make", doubtful)
        self.assertEqual(self.reasons(), [("ready", "chosen"), ("skipped", "chosen")])
        self.run_tool("--make", show)
        self.run_tool("--show", show, "--leave", doubtful)
        self.assertEqual(self.reasons(), [("skipped", "chosen"), ("ready", "chosen")])

    def test_a_wrong_episode_keeps_no_answer(self):
        show, doubtful, other = self.number(self.doubtful), self.item(self.doubtful), self.item(self.other)
        for given, why in (
            (("--make", doubtful, other), f"{other} is not in the list"),
            (("--make", doubtful, "--leave", doubtful), f"{doubtful} has two answers"),
        ):  # fmt: skip
            self.assertIn(why, self.run_tool("--show", show, *given, code=1))
        self.assertIn("99 is not in the list", self.run_tool("--show", 99, code=1))
        foreign = self.episode(3, 5, spoken="jpn")
        self.run_all()
        given = ("--show", show, "--make", doubtful, self.item(foreign))
        self.assertIn("--make cannot settle", self.run_tool(*given, code=1))
        self.assertEqual(self.count("wanted"), 0)

    def test_a_number_that_is_far_too_large(self):
        self.assertTrue(self.run_tool("--show", 10**30, code=1).startswith("Stopped: "))

    def test_an_episode_that_was_left_out_can_be_made_after_all(self):
        show, other = self.number(self.other), self.item(self.other)
        self.assertIn("left out (your answer: leave out)", self.run_tool("--show", show, "--leave", other))
        self.assertIn("gets subtitles (your answer: make subtitles)", self.run_tool("--show", show, "--make", other))
        self.run_tool("--show", show, "--make", other)  # it gets one already, so nothing is refused

    def test_the_answer_for_a_show_does_not_reach_an_episode_with_its_own(self):
        show, doubtful = self.number(self.doubtful), self.item(self.doubtful)
        library.choose(self.store, "belongs", "owner", item=doubtful)
        for more in (("--make", show), ("--leave", show)):
            said = self.run_tool(*more)
            self.assertIn("Open questions: 1", said)
            self.assertIn(f"1 video has an answer of its own; see --show {show}", said)
            self.assertNotIn("helps here", said)
        self.run_tool("--show", show, "--make", doubtful)
        self.assertIn("Open questions: 0", self.run_tool())

    def test_an_episode_that_was_not_read_has_no_number_yet(self):
        self.episode(3, 4)
        self.sweep()
        said = self.run_tool("--show", self.number(self.doubtful))
        self.assertIn("     -  S01E03: was not read yet\n", said)
        self.assertIn("Without a number", said)
        self.assertNotIn("Without a number", self.run_tool("--show", self.number(self.other)))

    def test_the_order_and_names_of_episodes(self):
        for name in ("S01E10", "S00E02", "OVA 1", "S01E11-E12"):
            self.put(f"{SHOW}/{SHOW} - {name}.mkv")
        self.put(f"{SHOW}/{SHOW} - 03.mkv")
        self.sweep()
        said = self.run_tool("--show", self.number(self.doubtful)).splitlines()[3:-2]
        self.assertEqual([line[8:].split(":")[0] for line in said],
                         ["S00 OVA 1", "S00E02", "S01E01", "S01E02", "S01E10", "S01E11-12", "E03"])  # fmt: skip

    def test_a_question_that_stays_open_after_a_yes_is_said(self):
        self.episode(4, 1, texts=("",))  # the picture of the first
        self.run_all()
        show = self.number(self.doubtful)
        said = self.run_tool()
        self.assertIn("--make does not settle this: the same picture is known as another episode", said)
        said = self.run_tool("--make", show)
        self.assertIn("Open questions: 1", said)
        self.assertIn("only --leave helps here", said)

    def test_a_folder_without_a_library_stays_as_it_is(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(tool.main([str(self.top / "nothing")]), 1)
        self.assertIn("there is no library", err.getvalue())
        self.assertFalse((self.top / "nothing").exists())


class Mixed(Asking):
    kind = "mixed"

    def test_official_captions_are_named_before_the_answer(self):
        official = self.episode(1, 1, texts=("",))
        self.run_all()
        show = self.number(official)
        self.assertNotIn("has official captions already", self.run_tool("--show", show))  # not read yet
        library.choose(self.store, "belongs", "owner", show=show)
        self.run_all()
        self.assertEqual(self.one(official).reason, "official_captions")
        for answer in ("open", "off"):
            library.choose(self.store, answer, "owner", show=show)
            self.assertIn("; has official captions already\n", self.run_tool("--show", show) + "\n")
        said = self.run_tool("--show", show, "--make", self.one(official).item)
        self.assertNotIn("has official captions already", said)
        self.assertIn("make subtitles, also with official captions", said)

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

    def test_one_film_or_episode_of_a_show_that_is_left_out(self):
        first, second = self.episode(1, 1), self.episode(2, 2)
        self.put(f"{SHOW}/tvshow.nfo", ANIME)
        self.run_all()
        show = self.number(first)
        self.assertIn(f"{show:6}  {SHOW}\n", self.run_tool("--shows"))
        library.choose(self.store, "off", "owner", show=show)
        said = self.run_tool("--show", show, "--make", self.one(first).item)
        self.assertIn("S01E01: gets subtitles (your answer: make subtitles)\n", said)
        self.assertEqual((self.one(first).state, self.one(second).state), ("ready", "skipped"))

    def test_a_second_question_after_the_first_yes_can_be_settled_too(self):
        path = self.episode(1, 1, texts=("",))
        self.run_all()
        self.run_tool("--make", self.number(path))
        self.run_all(lambda *_: None)
        self.assertEqual(self.one(path).reason, "captions_doubtful")
        self.assertNotIn("helps here", self.run_tool())
        self.run_tool("--make", self.number(path))
        self.assertEqual(self.one(path).state, "ready")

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
