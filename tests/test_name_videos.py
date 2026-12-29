"""C43: a person says which episode a video with an unclear name is. Everything is made up."""

import contextlib
import hashlib
import io
import os
import pathlib
import sqlite3
import tempfile
import unittest
from unittest import mock

from captionarr import backup, library, naming, rewrite
from captionarr import store as st
from captionarr.migrations import MIGRATIONS, NAMES
from captionarr.store import Store
from tests import test_demonstrate_episode as demo
from tests import test_library as made
from tests.test_library import ANIME, SHOW, setUpModule, tearDownModule, video  # noqa: F401 - unittest looks for them
from tools import answer_questions, make_subtitles
from tools import name_videos as tool

OTHER = "Vacant Meridian"
STEP = MIGRATIONS.index(NAMES)


class Case(made.Case):
    def run_tool(self, *more, code=0):
        said, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(err):
            self.assertEqual(tool.main([str(self.store.folder), *map(str, more)]), code, err.getvalue())
        self.assertNotIn(str(self.top), said.getvalue() + err.getvalue())
        return said.getvalue() if code == 0 else err.getvalue()

    def unclear(self, n=0, name="A Door.mkv"):
        return self.put(f"{SHOW}/{name}", video(n))

    def number(self, path):
        name = str(path.relative_to(self.media))
        return next(u.number for u in library.unnamed(self.store) if u.name == name)

    def state(self, path):
        one = self.one(path)
        return one.state, one.reason

    def place(self, path):
        """What the item of this video is called."""
        sql = "SELECT w.title, w.year, i.season, i.episode FROM item i JOIN show w ON w.id = i.show WHERE i.id = ?"
        return tuple(self.store.db.execute(sql, (self.one(path).item,)).fetchone())

    def dump(self):
        return list(self.store.db.iterdump())


class Listing(Case):
    def test_both_kinds_are_listed_and_keep_their_number(self):
        door = self.unclear()
        self.episode(1, 1)
        both = self.put("Lost {tvdb-1} {tvdb-2}/a - S01E01.mkv", video(2))
        self.put(f"{SHOW}/Extras/Talk.mkv")
        self.sweep()
        said = self.run_tool()
        self.assertTrue(said.startswith("Private: this list names your library.\n"))
        self.assertIn("Unclear names: 2\n", said)
        self.assertIn(f"{self.number(door):6}  {SHOW}/A Door.mkv: which episode is it?\n", said)
        self.assertIn(f"{self.number(both):6}  Lost {{tvdb-1}} {{tvdb-2}}/a - S01E01.mkv: which show is it?", said)
        self.assertNotIn("S01E01.mkv\n", said.replace("}/a - S01E01.mkv", ""))
        self.assertNotIn("Talk", said)
        self.assertNotIn("Answered", said)
        self.unclear(3, "A Bell.mkv")
        self.sweep()
        again = self.run_tool()
        self.assertTrue(set(said.splitlines()[3:]) < set(again.splitlines()))

    def test_looking_changes_nothing(self):
        self.unclear()
        self.sweep()
        before = self.dump()
        self.run_tool()
        self.assertEqual(self.dump(), before)

    def test_a_name_cannot_write_to_the_terminal(self):
        self.unclear(name="One\x1b[2J\nTwo\u202e.mkv")
        self.sweep()
        said = self.run_tool()
        self.assertIn("One [2J Two .mkv", said)
        self.assertFalse([c for c in said.replace("\n", "") if not c.isprintable()])

    def test_a_folder_without_a_library_stays_as_it_is(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(tool.main([str(self.top / "nothing")]), 1)
        self.assertIn("there is no library", err.getvalue())
        self.assertFalse((self.top / "nothing").exists())

    def test_the_list_of_questions_says_where_to_answer_this_one(self):
        self.unclear()
        self.sweep()
        with contextlib.redirect_stdout(io.StringIO()) as said:
            answer_questions.main([str(self.store.folder)])
        self.assertIn("1 video with an unclear name: name_videos.py lists it and takes your answer", said.getvalue())


class Naming(Case):
    def setUp(self):
        super().setUp()
        self.door = self.unclear()
        self.known = self.episode(1, 1)
        self.run_all()
        self.show = self.one(self.known).show

    def test_an_episode_of_a_known_show_is_read_like_any_other(self):
        before = {p: (p.stat().st_mtime_ns, p.is_dir() or hashlib.sha256(p.read_bytes()).digest())
                  for p in [self.media, *self.media.rglob("*")]}  # fmt: skip
        number = self.number(self.door)
        said = self.run_tool("--is", number, self.show, "S01E02")
        self.assertIn("Unclear names: 0\n", said)
        self.assertIn("read_library.py", said)
        self.assertIn(f"{number:6}  {SHOW}/A Door.mkv: {SHOW} S01E02, was not read yet\n", said)
        self.assertEqual(self.state(self.door), ("waiting", "not_read"))
        self.assertEqual(set(self.run_all().values()), {("ready", "no_captions")})
        self.assertEqual(self.place(self.door), (SHOW, None, 1, "2"))
        self.assertIn(f"{SHOW} S01E02, gets subtitles\n", self.run_tool())
        after = {p: (p.stat().st_mtime_ns, p.is_dir() or hashlib.sha256(p.read_bytes()).digest())
                 for p in [self.media, *self.media.rglob("*")]}  # fmt: skip
        self.assertEqual(after, before)

    def test_it_stays_through_sweeps_a_restart_and_a_backup(self):
        self.run_tool("--is", self.number(self.door), self.show, "S01E02")
        self.run_all()
        with mock.patch.object(library, "observe", side_effect=AssertionError("read again")):
            self.run_all()
            self.assertTrue(library.arrived(self.store, self.door, self.now))
            self.assertEqual(self.state(self.door), ("ready", "no_captions"))
        backup.snapshot(self.store, self.top / "archive")
        backup.apply(self.top / "archive", self.top / "restored")
        for folder in (self.store.folder, self.top / "restored"):
            with Store(folder) as store:
                library.sweep(store, self.now)
                found = next(f for f in library.files(store, self.now) if f.path == str(self.door))
                self.assertEqual((found.state, found.reason, found.show), ("ready", "no_captions", self.show))

    def test_another_video_at_the_same_place_asks_again(self):
        old = self.number(self.door)
        self.run_tool("--is", old, self.show, "S01E02")
        self.run_all()
        kept = self.door.stat().st_mtime_ns
        self.door.write_bytes(video(2) + b"\0" * 7)  # another size at the same time
        os.utime(self.door, ns=(kept, kept))
        self.assertEqual(self.run_all()[f"{SHOW}/A Door.mkv"], ("asks", "which_episode"))
        self.assertNotIn("Answered", self.run_tool())
        self.assertNotEqual(self.number(self.door), old)
        self.assertIn(f"{old} is not in the list", self.run_tool("--undo", old, code=1))
        self.door.write_bytes(video())
        os.utime(self.door, ns=(kept, kept + 1))  # the same size at another time
        self.sweep()
        self.assertEqual(self.state(self.door), ("asks", "which_episode"))
        os.utime(self.door, ns=(kept, kept))  # and the one that was answered
        self.sweep()
        self.assertEqual(self.one(self.door).show, self.show)

    def test_a_video_that_was_replaced_since_the_list_gets_no_answer(self):
        number = self.number(self.door)
        self.door.write_bytes(video(2))
        self.sweep()
        self.assertIn("is not in the list", self.run_tool("--is", number, self.show, "S01E02", code=1))
        self.assertEqual(self.count("named"), 0)

    def test_the_same_name_elsewhere_gets_no_answer(self):
        self.run_tool("--is", self.number(self.door), self.show, "S01E02")
        there = self.put(f"{OTHER}/A Door.mkv")
        os.utime(there, ns=(self.door.stat().st_mtime_ns,) * 2)
        self.sweep()
        self.assertEqual(self.state(there), ("asks", "which_episode"))

    def test_a_new_show(self):
        bell = self.unclear(2, "A Bell.mkv")
        self.sweep()
        self.run_tool("--new", self.number(self.door), "Paper  Boats (2019)", "S01E01",
                      "--new", self.number(bell), "paper boats (2019)", "s1e2")  # fmt: skip
        later = self.put("Paper Boats (2019)/a - S01E03.mkv", video(3))
        self.assertEqual({w[0] for w in self.run_all().values()}, {"ready"})
        self.assertEqual([self.place(p) for p in (self.door, bell, later)],
                         [("Paper Boats", 2019, 1, e) for e in "123"])  # fmt: skip
        self.assertEqual(self.count("show"), 2)
        self.run_tool("--new", self.number(self.door), "Paper Boats", "S01E01")
        self.assertEqual(self.count("show"), 3)  # without the year it is another show, as for a folder

    def test_a_title_that_two_shows_have(self):
        self.put("Lost {tvdb-1}/a - S01E01.mkv", video(2))
        self.put("Lost {tvdb-2}/a - S01E01.mkv", video(3))
        self.sweep()
        said = self.run_tool("--new", self.number(self.door), "Lost", "S01E02", code=1)
        self.assertIn("two shows have this name; give the number of one", said)
        self.assertEqual(self.count("named"), 0)

    def test_films_specials_and_other_numbering(self):
        for said, season, episode in (
            ("film", None, "Film"), ("S00E02", 0, "2"), ("OVA 1", 0, "OVA 1"), ("S02 oad 3", 2, "OVA 3"),
            ("E012", None, "12"), ("S01E05-E06", 1, "5-6"), ("s01e5-6", 1, "5-6"),
        ):  # fmt: skip
            self.run_tool("--is", self.number(self.door), self.show, said)
            self.run_all()
            self.assertEqual(self.place(self.door)[2:], (season, episode), said)

    def test_what_makes_no_sense_keeps_no_answer(self):
        number, bell = self.number(self.door), self.unclear(2, "A Bell.mkv")
        self.sweep()
        good, before = ("--is", self.number(bell), self.show, "S01E03"), self.dump()
        for given, why in (
            (("--is", 999, self.show, "S01E02"), "999 is not in the list"),
            (("--leave", 999), "999 is not in the list"),
            (("--undo", 999), "999 is not in the list"),
            (("--undo", number), f"{number} has no answer"),
            (("--is", number, 999, "S01E02"), "there is no show 999"),
            (("--is", number, OTHER, "S01E02"), "--is takes the number of a video and of a show"),
            (("--new", OTHER, OTHER, "S01E02"), "--new takes the number of a video"),
            (("--is", number, self.show, "S01E02", "--leave", number), f"{number} has two answers"),
            *(((*("--is", number, self.show), text), f"{number} needs an episode") for text in (
                "", "2", "S01", "S01E02x", "S01E", "S1E99999", "S01E06-E05", "x S01E02", "Film 2", "-")),
            *(((*("--new", number, text), "S01E02"), f"{number} needs a title") for text in (
                "", "  ", "...", "(2019)", "One\x1b[2J", "x" * 201)),
        ):  # fmt: skip
            with self.subTest(given=given):
                self.assertIn(why, self.run_tool(*good, *given, code=1))
                self.assertEqual(self.dump(), before)

    def test_a_show_without_a_video_is_no_known_show(self):
        self.run_tool("--new", self.number(self.door), OTHER, "S01E01")
        show = self.one(self.door).show
        self.run_tool("--undo", self.number(self.door))
        self.assertIn("there is no show", self.run_tool("--is", self.number(self.door), show, "S01E01", code=1))

    def test_an_answer_that_cannot_be_kept_takes_the_others_with_it(self):
        bell = self.unclear(2, "A Bell.mkv")
        self.sweep()
        before = self.dump()
        with self.assertRaises(library.StoreError):
            library.name(self.store, {self.number(self.door): ((OTHER, None), 1, "1"),
                                      self.number(bell): (999, 1, "2")}, "owner")  # fmt: skip
        self.assertEqual(self.dump(), before)

    def test_leaving_one_out_and_taking_it_back(self):
        number = self.number(self.door)
        said = self.run_tool("--leave", number)
        self.assertIn(f"{SHOW}/A Door.mkv: leave out\n", said)
        for _ in range(2):
            self.assertEqual(self.state(self.door), ("skipped", "chosen"))
            self.run_all()
        self.assertIn("Unclear names: 1\n", self.run_tool("--undo", number))
        for _ in range(2):
            self.assertEqual(self.state(self.door), ("asks", "which_episode"))
            self.run_all()
        self.run_tool("--is", number, self.show, "S01E02")
        self.run_all()
        self.assertIn("Unclear names: 1\n", self.run_tool("--undo", number))
        self.assertEqual((self.state(self.door), self.one(self.door).show), (("asks", "which_episode"), None))
        self.assertEqual(self.count("named"), 4)

    def test_an_answer_wins_over_a_name_that_is_understood_later(self):
        self.run_tool("--is", self.number(self.door), self.show, "S01E02")
        with mock.patch.object(naming, "read", return_value=naming.Name(OTHER, None, 1, "7")):
            self.sweep()
            self.assertEqual(self.one(self.door).show, self.show)
            self.run_tool("--undo", self.number(self.door))
            self.sweep()
            self.assertNotEqual(self.one(self.door).show, self.show)
            self.assertEqual(library.unnamed(self.store), ())


class Contradicting(Case):
    def test_a_video_with_two_numbers(self):
        path = self.put("Lost {tvdb-1} {tvdb-2}/a - S01E01.mkv")
        self.run_all()
        self.run_tool("--new", self.number(path), "Lost", "S01E01")
        self.assertEqual(list(self.run_all().values()), [("ready", "no_captions")])
        self.assertEqual(self.count("show_id"), 0)  # none of the two was said to be right
        self.run_tool("--undo", self.number(path))
        self.assertEqual(self.state(path), ("asks", "which_show"))


class Mixed(Case):
    kind = "mixed"

    def test_whether_it_is_anime_is_still_asked(self):
        loose, told = self.put("A Door.mkv"), self.unclear(1)
        self.put(f"{SHOW}/tvshow.nfo", ANIME)
        self.sweep()
        self.run_tool("--new", self.number(loose), OTHER, "film", "--new", self.number(told), SHOW, "S01E01")
        self.run_all()
        self.assertEqual((self.state(loose), self.state(told)), (("asks", "is_it_anime"), ("ready", "no_captions")))


class Pictures(Case):
    """An answer never puts two videos under one episode, or one under two, without asking."""

    def setUp(self):
        super().setUp()
        self.door = self.unclear()
        self.other = self.episode(9, 9)
        self.run_all()
        self.show = self.one(self.other).show

    def name(self, place):
        self.run_tool("--is", self.number(self.door), self.show, place)

    def test_a_picture_that_is_known_as_another_episode(self):
        copy = self.episode(1)
        self.run_all()
        self.name("S01E02")
        self.run_all()
        self.assertEqual((self.state(self.door)[1], self.state(copy)[0]), ("other_episode", "ready"))
        self.name("S01E01")
        self.run_all()
        self.assertEqual(self.one(self.door).item, self.one(copy).item)

    def test_the_question_goes_with_the_wrong_answer(self):
        self.name("S01E02")
        self.run_all()
        copy = self.episode(1)  # the same picture under its right name
        self.run_all()
        self.assertEqual(self.state(copy), ("asks", "other_episode"))
        self.run_tool("--undo", self.number(self.door))
        self.run_all()
        self.assertEqual((self.state(copy), self.place(copy)[3]), (("ready", "no_captions"), "1"))

    def test_an_episode_that_has_a_video_already(self):
        self.name("S01E09")
        self.run_all()
        self.assertEqual((self.state(self.door), self.state(self.other)),
                         (("asks", "two_videos"), ("ready", "no_captions")))  # fmt: skip
        self.assertEqual(self.count("cut"), 1)  # it is not noted as this episode
        self.assertIn("two different videos are said to be this episode", self.run_tool())
        with contextlib.redirect_stdout(io.StringIO()) as said:
            answer_questions.main([str(self.store.folder)])
        self.assertIn("name_videos.py takes another answer", said.getvalue())
        self.assertNotIn("only --leave helps", said.getvalue())
        self.name("S01E02")
        self.run_all()
        self.assertEqual((self.state(self.door), self.place(self.door)[3]), (("ready", "no_captions"), "2"))

    def test_an_episode_that_gets_its_video_later(self):
        self.name("S01E02")
        self.run_all()
        right = self.episode(2, 2)
        self.run_all()
        self.assertEqual((self.state(self.door), self.state(right)), (("ready", "no_captions"), ("asks", "two_videos")))
        self.name("S01E03")
        self.run_all()
        self.assertEqual({w[0] for w in self.why().values()}, {"ready"})
        self.assertEqual([self.place(p)[3] for p in (self.door, right)], ["3", "2"])
        self.assertNotEqual(self.one(self.door).item, self.one(right).item)

    def test_the_other_video_is_read_before_the_corrected_one(self):
        self.name("S01E02")
        self.run_all()
        right = self.episode(2, 2)
        self.run_all()
        self.name("S01E03")
        self.sweep()
        for path in (right, self.door):
            library.look(self.store, path, self.hear, self.now)
        self.assertEqual([self.place(p)[3] for p in (self.door, right)], ["3", "2"])

    def test_the_question_ends_when_the_answered_video_is_left_out_gone_or_another(self):
        def left():
            self.run_tool("--leave", self.number(self.door))

        def another():
            self.door.write_bytes(video(5))

        self.name("S01E02")
        self.run_all()
        right = self.episode(2, 2)
        whole = self.door.read_bytes()
        for end in (left, another, self.door.unlink):
            with self.subTest(end=end):
                self.door.write_bytes(whole)
                self.sweep()
                self.name("S01E02")
                self.run_all()
                right.write_bytes(video(2 if end == left else 3 if end == another else 4))
                self.run_all()
                self.assertEqual(self.state(right), ("asks", "two_videos"))
                end()
                self.run_all()
                self.assertEqual(self.state(right), ("ready", "no_captions"))

    def test_a_wrong_answer_that_was_taken_back_leaves_the_episode_free(self):
        self.name("S01E02")
        self.run_all()
        item = self.one(self.door).item
        self.run_tool("--undo", self.number(self.door))
        right = self.episode(2, 2)
        self.run_all()
        self.assertEqual((self.state(right), self.count("item")), (("ready", "no_captions"), 3))
        self.name("S01E03")
        self.run_all()
        self.assertEqual((self.one(self.door).item, self.place(self.door)[3]), (item, "3"))

    def test_a_video_that_moved_asks_again_and_is_still_the_same_item(self):
        self.name("S01E02")
        self.run_all()
        item = self.one(self.door).item
        self.door = self.door.rename(self.door.with_name("A Gate.mkv"))
        self.run_all()
        self.assertEqual(self.state(self.door), ("asks", "which_episode"))
        self.name("S01E02")
        self.run_all()
        self.assertEqual((self.state(self.door), self.one(self.door).item), (("ready", "no_captions"), item))
        self.name("S01E03")
        right = self.episode(2, 2)
        self.sweep()
        for path in (right, self.door):
            library.look(self.store, path, self.hear, self.now)
        self.assertEqual([self.place(p)[3] for p in (right, self.door)], ["2", "3"])

    def test_an_answer_that_is_given_again_after_the_right_video_came(self):
        self.name("S01E02")
        self.run_all()
        os.utime(self.door, (5, 5))  # so the answer is about another file
        right = self.episode(2, 2)
        self.run_all()
        self.assertEqual((self.state(self.door)[1], self.state(right)[0]), ("which_episode", "ready"))
        self.name("S01E02")
        for _ in range(2):
            self.run_all()
            self.assertEqual((self.state(self.door)[1], self.state(right)[0]), ("two_videos", "ready"))

    def test_a_copy_that_was_named_is_no_second_video(self):
        copy = self.put(f"{SHOW}/A Bell.mkv", video(9))
        self.sweep()
        self.run_tool("--is", self.number(copy), self.show, "S01E09")
        for _ in range(2):
            self.run_all()
            self.assertEqual([self.state(p)[0] for p in (copy, self.other)], ["ready"] * 2)
            self.store.db.execute("UPDATE file SET state = NULL, reason = NULL WHERE path = ?", (os.fsencode(copy),))

    def test_an_episode_that_was_known_before_keeps_its_place(self):
        old = self.episode(2, 2)
        self.run_all()
        item = self.one(old).item
        old.unlink()
        self.run_all()
        self.name("S01E02")
        self.run_all()
        self.assertEqual(self.one(self.door).item, item)
        self.run_tool("--undo", self.number(self.door))
        self.assertEqual(self.store.db.execute("SELECT episode FROM item WHERE id = ?", (item,)).fetchone()[0], "2")

    def test_two_names_that_are_understood_are_still_two_versions(self):
        again = self.put(f"{SHOW}/{SHOW} - S01E09 [again].mkv", video(3))
        self.run_all()
        self.assertEqual([self.state(p)[0] for p in (again, self.other)], ["ready"] * 2)
        self.assertEqual(self.one(again).item, self.one(self.other).item)

    def test_the_one_that_asks_does_not_hold_up_the_other(self):
        self.name("S01E09")
        self.run_all()
        self.other.write_bytes(video(3))  # a better release
        self.run_all()
        self.assertEqual((self.state(self.door)[1], self.state(self.other)[0]), ("two_videos", "ready"))

    def test_an_answer_for_one_of_two_copies_leaves_the_other_its_episode(self):
        copy = self.unclear(name="A Bell.mkv")
        self.sweep()
        self.run_tool("--is", self.number(copy), self.show, "S01E02")
        self.name("S01E02")
        self.run_all()
        self.name("S01E03")
        self.assertEqual(self.place(copy)[3], "2")
        self.run_all()
        self.assertEqual((self.state(self.door)[1], self.state(copy)[0]), ("other_episode", "ready"))

    def test_two_answers_for_one_episode(self):
        bell = self.unclear(2, "A Bell.mkv")
        self.sweep()
        self.run_tool("--is", self.number(self.door), self.show, "S01E02", 
                      "--is", self.number(bell), self.show, "S01E02")  # fmt: skip
        self.run_all()
        self.assertEqual(sorted([self.state(self.door), self.state(bell)]),
                         [("asks", "two_videos"), ("ready", "no_captions")])  # fmt: skip


class Places(unittest.TestCase):
    def test_an_answer_is_understood_like_a_name(self):
        for text in ("S01E05", "S01E05-E06", "S1E05-06", "S00E02", "OVA 1", "OAD2", "SP 03", "Special 1", "E12"):
            name = naming.read(("Show", f"Show - {text}.mkv"))
            self.assertEqual(naming.place(text), (name.season, name.episode), text)


class Database(unittest.TestCase):
    def test_the_step_goes_both_ways(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.closing(sqlite3.connect(":memory:")) as db:
            db.isolation_level, db.row_factory = None, sqlite3.Row
            st.migrate(db, pathlib.Path(folder), STEP)
            old = [tuple(r) for r in db.execute("SELECT name, sql FROM sqlite_master ORDER BY name")]
            db.execute("INSERT INTO root (path, kind, created) VALUES (x'2f61', 'anime', 0)")
            db.execute("INSERT INTO show (title, created) VALUES ('A', 0)")
            sql = "INSERT INTO file (path, root, size, changed, beside, since, unclear) VALUES (?, 1, 5, 6, '', 0, ?)"
            for n, unclear in enumerate(("which_episode", "which_show", "extra", None), 1):
                db.execute(sql, (b"/a/%d" % n, unclear))
            before = [tuple(r) for r in db.execute("SELECT * FROM file ORDER BY path")]
            st.migrate(db, pathlib.Path(folder))
            found = [tuple(r) for r in db.execute("SELECT path, size, changed, unclear FROM unnamed ORDER BY path")]
            self.assertEqual(found, [(b"/a/1", 5, 6, "which_episode"), (b"/a/2", 5, 6, "which_show")])
            db.execute("INSERT INTO named (unnamed, answer, show, season, episode, given_by, created)"
                       " VALUES (1, 'is', 1, 1, '1', 'me', 0), (2, 'off', NULL, NULL, NULL, 'me', 0)")  # fmt: skip
            db.execute("UPDATE file SET unclear = NULL, show = 1, season = 1, episode = '1' WHERE path = x'2f612f31'")
            db.execute("UPDATE file SET unclear = 'off' WHERE path = x'2f612f32'")
            db.execute("UPDATE file SET state = 'asks', reason = 'two_videos' WHERE path = x'2f612f34'")
            for sql in ("UPDATE named SET answer = 'open'", "DELETE FROM named",
                        "INSERT INTO named (unnamed, answer, given_by, created) VALUES (1, 'is', 'owner', 0)"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
            st.migrate(db, pathlib.Path(folder), STEP)
            self.assertEqual([tuple(r) for r in db.execute("SELECT name, sql FROM sqlite_master ORDER BY name")], old)
            self.assertEqual([tuple(r) for r in db.execute("SELECT * FROM file ORDER BY path")], before)


class Whole(unittest.TestCase):
    def test_from_the_question_to_the_subtitle(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        top = pathlib.Path(folder.name).resolve()
        (top / "anime").mkdir()
        demo.episode(top / "anime" / "loose.mkv")
        with (
            mock.patch.object(library, "SETTLED", 0.0), contextlib.redirect_stdout(io.StringIO()),
            mock.patch.object(make_subtitles, "Whisper", lambda _: demo.Listener()),
            mock.patch.object(rewrite, "chosen", lambda _: None), Store(top / "state") as store,
        ):  # fmt: skip
            library.add(store, top / "anime", "anime")
            library.sweep(store)
            self.assertEqual(list(library.look_all(store)), [])
            (one,) = library.unnamed(store)
            self.assertEqual(tool.main([str(top / "state"), "--new", str(one.number), SHOW, "S01E01"]), 0)
            list(library.look_all(store))
            self.assertEqual(library.choose(store, "on", "owner", show=library.files(store)[0].show), None)
            self.assertEqual(make_subtitles.main([str(top / "state"), str(top / "out"), "--model", "made up"]), 0)
        self.assertEqual([p.name for p in (top / "out").rglob("*.ass")], ["loose.eng.ass"])


if __name__ == "__main__":
    unittest.main()
