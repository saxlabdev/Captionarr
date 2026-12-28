"""C45: what the page Questions may know and change. Everything is made up."""

import contextlib
import json
import os
import sqlite3
from dataclasses import asdict

from captionarr import answers, library
from captionarr.migrations import MIGRATIONS
from captionarr.private import Refused
from captionarr.store import Store, StoreError
from tests import test_choose_sound
from tests import test_library as made
from tests.test_library import SHOW, setUpModule, tearDownModule, video  # noqa: F401 - unittest looks for them

FILM = "Paper Boats (2019)"


class Existing(made.Case):
    def test_only_a_library_of_this_version_is_opened_and_never_changed(self):
        self.store.close()
        for number in (len(MIGRATIONS) - 1, len(MIGRATIONS) + 1):
            with contextlib.closing(sqlite3.connect(self.top / "state/state.db")) as db:
                db.execute(f"PRAGMA user_version = {number}")
            before = sorted(os.listdir(self.top / "state"))
            for write in (False, True):
                with self.assertRaises(StoreError):
                    Store.existing(self.top / "state", write=write)
                with self.assertRaises(Refused) as no, answers.opened(self.top / "state", write=write):
                    self.fail("it was opened")
                self.assertEqual(no.exception.reason, "version")
            self.assertEqual(sorted(os.listdir(self.top / "state")), before)
            with contextlib.closing(sqlite3.connect(self.top / "state/state.db")) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], number)

    def test_a_folder_without_a_library_gets_none(self):
        for write in (False, True):
            with self.assertRaises(sqlite3.Error):
                Store.existing(self.media, write=write)
        self.assertEqual(os.listdir(self.media), [])

    def test_without_write_it_cannot_write(self):
        with contextlib.closing(Store.existing(self.top / "state")) as store, self.assertRaises(sqlite3.Error):
            store.db.execute("DELETE FROM root")


class Asked(made.Case):
    kind = "mixed"

    def setUp(self):
        super().setUp()
        self.put(f"{FILM}/{FILM}.mkv", b"a")
        self.put(f"{SHOW}/{SHOW} - S01E01.mkv", b"b")
        self.put(f"{SHOW}/{SHOW} - S01E02.mkv", b"c")
        self.door = self.put(f"{SHOW}/A <b>Door</b>.mkv", b"d")
        library.sweep(self.store, now=0)

    def ask(self):
        with answers.opened(self.top / "state") as store:
            return answers.questions(store)

    def show(self, title):
        return next(one for one in self.ask().shows if one.title == title)

    def refused(self, reason, what, *given):
        before = list(self.store.db.iterdump())
        with self.assertRaises(Refused) as no:
            what(self.store, *given)
        self.assertEqual(no.exception.reason, reason)
        self.assertEqual(list(self.store.db.iterdump()), before)

    def noted(self, path, state, reason, item=None):
        sql = "UPDATE file SET state = ?, reason = ?, item = ? WHERE path = ?"
        place = os.fsencode(self.media / SHOW / f"{SHOW} - {path}")
        self.assertEqual(self.store.db.execute(sql, (state, reason, item, place)).rowcount, 1)

    def test_what_is_open_and_which_shows_there_are(self):
        found = self.ask()
        self.assertEqual([(s.title, s.year, s.open, s.yes, s.answer) for s in found.shows],
                         [("Paper Boats", 2019, {"is_it_anime": 1}, "belongs", None),
                          (SHOW, None, {"is_it_anime": 2}, "belongs", None)])  # fmt: skip
        self.assertEqual([(v.name, v.reason, v.answer) for v in found.videos],
                         [(f"{SHOW}/A <b>Door</b>.mkv", "which_episode", None)])  # fmt: skip
        self.assertEqual([(k.title, k.year) for k in found.known], [("Paper Boats", 2019), (SHOW, None)])
        self.assertEqual((found.open, found.more), (3, False))

    def test_no_path_outside_the_library_folder_and_nothing_that_is_no_text_goes_out(self):
        os.rename(self.door, os.fsencode(self.media / SHOW) + b"/bad\xff\x1b name.mkv")
        library.sweep(self.store, now=0)
        said = json.dumps(asdict(self.ask()), ensure_ascii=False).encode()
        self.assertNotIn(str(self.top).encode(), said)
        self.assertIn("bad\ufffd\ufffd name.mkv".encode(), said)

    def test_an_answer_for_a_show_and_back(self):
        one = self.show("Paper Boats")
        answers.for_show(self.store, one.show, "belongs")
        found = self.show("Paper Boats")
        self.assertEqual((found.open, found.answer, self.ask().open), ({}, "belongs", 2))
        answers.for_show(self.store, one.show, "open", "belongs")
        self.assertEqual(self.show("Paper Boats").open, {"is_it_anime": 1})
        answers.for_show(self.store, one.show, "off")
        self.assertEqual(self.show("Paper Boats").answer, "off")

    def test_yes_to_another_question_than_the_one_that_was_seen_is_refused(self):
        one = self.show(SHOW)
        self.noted("S01E01.mkv", "asks", "captions_doubtful")
        self.refused("changed", answers.for_show, one.show, "belongs")
        self.refused("changed", answers.for_show, self.show("Paper Boats").show, "on")

    def test_what_is_not_asked_is_refused(self):
        one = self.show(SHOW)
        self.refused("changed", answers.for_show, 2**70, "off")
        self.refused("changed", answers.for_show, one.show, "open")
        self.refused("changed", answers.for_episode, one.show, 2**70, "off")
        self.refused("changed", answers.for_episode, 2**70, 1, "off")
        self.refused("changed", answers.for_video, 2**70, "off")

    def test_an_answer_for_one_episode_alone(self):
        one = self.show(SHOW)
        item = self.store.add_item(SHOW, 1, "1")
        self.noted("S01E01.mkv", "ready", "no_captions", item)
        with answers.opened(self.top / "state") as store:
            found = answers.episodes(store, one.show)
        self.assertEqual([(e.item, e.season, e.episode, e.yes, e.answer) for e in found.episodes],
                         [(item, 1, "1", "belongs", None), (None, 1, "2", "belongs", None)])  # fmt: skip
        self.assertEqual((found.show, found.episodes[0].reasons), (one.show, ("is_it_anime",)))
        self.refused("changed", answers.for_episode, one.show, item, "on")
        self.refused("changed", answers.for_episode, self.show("Paper Boats").show, item, "off")
        self.refused("changed", answers.for_episode, one.show, item, "open")
        answers.for_episode(self.store, one.show, item, "belongs")
        self.assertEqual(self.show(SHOW).open, {"is_it_anime": 1})
        answers.for_episode(self.store, one.show, item, "open", "belongs")
        self.assertEqual(self.show(SHOW).open, {"is_it_anime": 2})

    def test_a_video_is_an_episode_of_a_known_or_a_new_show(self):
        number = self.ask().videos[0].number
        answers.for_video(self.store, number, "is", show=self.show(SHOW).show, episode="s1e7")
        found = self.ask().videos[0]
        self.assertEqual((found.answer, found.title, found.season, found.episode), ("is", SHOW, 1, "7"))
        answers.for_video(self.store, number, "is", "is", title="The Tin Comet (2021)", episode="film")
        found = self.ask().videos[0]
        self.assertEqual((found.title, found.year, found.season, found.episode), ("The Tin Comet", 2021, None, "Film"))
        answers.for_video(self.store, number, "open", "is")
        self.assertEqual(self.ask().videos[0].reason, "which_episode")
        answers.for_video(self.store, number, "off")
        self.assertEqual(self.ask().videos[0].answer, "off")

    def test_what_makes_no_sense_is_said_and_not_kept(self):
        number, show = self.ask().videos[0].number, self.show(SHOW).show
        for text in ("", "x", "S01", "S" + "9" * 30 + "E01"):
            with self.assertRaises(Refused) as no:
                answers.for_video(self.store, number, "is", show=show, episode=text)
            self.assertEqual(no.exception.reason, "episode")
        for text in ("", " ", "\x1b[1m", "a" * 201):
            with self.assertRaises(Refused) as no:
                answers.for_video(self.store, number, "is", title=text, episode="film")
            self.assertEqual(no.exception.reason, "title")
        with self.assertRaises(Refused) as no:
            answers.for_video(self.store, number, "is", episode="film")
        self.assertEqual(no.exception.reason, "title")
        self.refused("changed", lambda store: answers.for_video(store, number, "is", show=2**70, episode="film"))
        self.refused("changed", answers.for_video, number, "open")

    def test_an_answer_of_somebody_else_is_not_replaced_unseen(self):
        show, number = self.show(SHOW).show, self.ask().videos[0].number
        item = self.store.add_item(SHOW, 1, "1")
        self.noted("S01E01.mkv", "ready", "no_captions", item)
        answers.for_show(self.store, show, "belongs")
        answers.for_episode(self.store, show, item, "off")
        answers.for_video(self.store, number, "is", show=show, episode="S01E09")
        self.refused("changed", answers.for_show, show, "off")
        self.refused("changed", answers.for_episode, show, item, "off")
        self.refused("changed", answers.for_video, number, "off")
        answers.for_show(self.store, show, "off", "belongs")
        answers.for_episode(self.store, show, item, "open", "off")
        answers.for_video(self.store, number, "off", "is")
        self.assertEqual((self.show(SHOW).answer, self.ask().videos[0].answer), ("off", "off"))

    def test_a_title_that_two_shows_have_is_said(self):
        for _ in range(2):
            self.store.db.execute("INSERT INTO show (title, year, created) VALUES ('Twin', NULL, 0)")
        number = self.ask().videos[0].number
        self.refused("same_title", lambda s: answers.for_video(s, number, "is", title="twin", episode="film"))

    def test_a_long_list_says_that_there_is_more_and_what_is_open_comes_first(self):
        first = self.show("Paper Boats").show
        answers.for_show(self.store, first, "off")
        for n in range(answers.MOST + 1):
            self.put(f"Film {n} (2001)/Film {n} (2001).mkv", b"x")
            self.put(f"{SHOW}/odd {n}.mkv", b"x")
        library.sweep(self.store, now=0)
        found = self.ask()
        self.assertTrue(found.more)
        self.assertEqual(found.open, 2 * answers.MOST + 4)
        self.assertEqual((len(found.shows), len(found.videos)), (answers.MOST + 1, answers.MOST))
        self.assertEqual(found.shows[-1].show, first)  # an answer can still be taken back

    def test_the_newest_answer_comes_first(self):
        for title in ("Paper Boats", SHOW):
            answers.for_show(self.store, self.show(title).show, "off")
        self.assertEqual([one.title for one in self.ask().shows], [SHOW, "Paper Boats"])


class Sound(test_choose_sound.Case):
    """Which sound a video gets subtitles for, answered on the page."""

    def ask(self):
        with answers.opened(self.top / "state") as store:
            return answers.questions(store).sounds

    def test_a_sound_is_chosen_and_changed(self):
        paths = [self.show(n, n, *test_choose_sound.TWO) for n in (1, 2)]
        self.run_all()
        (one,) = self.ask()
        self.assertEqual((one.title, one.videos, one.example, one.chosen), (SHOW, 2, f"{SHOW} - S01E01.mkv", ()))
        self.assertEqual([(s.position, s.language, s.channels, s.title, s.kind) for s in one.streams],
                         [(0, "eng", 1, "Studio A", None), (1, "eng", 1, "Studio B", None)])  # fmt: skip
        self.assertNotIn(str(self.top), json.dumps(asdict(one)))
        answers.for_sound(self.store, one.number, 1, ())
        self.assertEqual([self.chosen(p) for p in paths], [["Studio B"]] * 2)
        (now,) = self.ask()
        self.assertEqual((now.number, now.chosen), (one.number, (1,)))
        self.run_all()
        answers.for_sound(self.store, one.number, 0, (1,))
        self.assertEqual(self.chosen(paths[0]), ["Studio A"])
        self.assertEqual({r[0] for r in self.store.db.execute("SELECT given_by FROM choice")}, {answers.WHO})

    def test_what_does_not_fit_any_more_is_refused(self):
        self.show(1, 1, *test_choose_sound.TWO)
        self.run_all()
        number = self.ask()[0].number
        for given in ((999, 0, ()), (number, 2, ()), (number, -1, ()), (number, 0, (1,))):
            with self.assertRaises(Refused) as no:
                answers.for_sound(self.store, *given)
            self.assertEqual(no.exception.reason, "changed")
        answers.for_sound(self.store, number, 1, ())
        with self.assertRaises(Refused):  # from a window that still shows the question
            answers.for_sound(self.store, number, 0, ())
        self.assertEqual(self.count("choice"), 1)

    def test_a_choice_is_taken_back(self):
        path = self.show(1, 1, *test_choose_sound.TWO)
        self.run_all()
        number = self.ask()[0].number
        for seen in ((), (1,)):  # there is none to take back
            with self.assertRaises(Refused):
                answers.for_sound(self.store, number, None, seen)
        answers.for_sound(self.store, number, 1, ())
        for seen in ((), (0,)):  # from a window that shows no choice, or another one
            with self.assertRaises(Refused):
                answers.for_sound(self.store, number, None, seen)
        answers.for_sound(self.store, number, None, (1,))
        self.assertEqual((self.chosen(path), self.ask()), ([], ()))
        self.run_all()
        self.assertEqual([(one.number, one.chosen) for one in self.ask()], [(number, ())])

    def test_a_title_that_is_no_text_can_be_sent(self):
        self.show(1, 1, ("eng", "One\x1b[2J"), ("eng", "Two"))
        self.run_all()
        self.assertEqual(self.ask()[0].streams[0].title, "One\ufffd[2J")
