"""C43: which sound of a video gets subtitles, when a person has to say so. Everything is made up."""

import contextlib
import io
import os
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

from captionarr import exports, library, observe, store
from captionarr.migrations import MIGRATIONS, SOUNDS
from captionarr.store import Store, StoreError
from tests import test_demonstrate_episode as demo
from tests import test_library as made
from tests.test_library import SHOW, setUpModule, tearDownModule  # noqa: F401 - unittest looks for them here
from tools import answer_questions, make_subtitles
from tools import choose_sound as tool

OTHER = "Vacant Meridian"
TWO = (("eng", "Studio A"), ("eng", "Studio B"))


class Case(made.Case):
    def sounds(self, name, n, *streams):
        """A video of 12 seconds with these audio streams, each with a sound of its own."""
        out, run = self.top / "made.mkv", ["ffmpeg", "-v", "error", "-nostdin", "-y"]
        run += ["-f", "lavfi", "-i", f"color=s=16x16:r=5:d=12:c=0x{n * 9 + 9:06x}"]
        maps = ["-map", "0"]
        for k, (language, title) in enumerate(streams):
            run += ["-f", "lavfi", "-i", f"sine=r=8000:d=12:f={300 + 50 * n + 7 * k}"]
            maps += ["-map", str(k + 1), f"-metadata:s:a:{k}", f"title={title}"]
            maps += [f"-metadata:s:a:{k}", f"language={language}"] if language else []
        subprocess.run([*run, *maps, "-c:v", "ffv1", "-c:a", "pcm_s16le", str(out)], check=True)
        return self.put(name, out.read_bytes())

    def show(self, number, n, *streams, show=SHOW):
        return self.sounds(f"{show}/Season 1/{show} - S01E{number:02}.mkv", n, *streams)

    def run_tool(self, *more, code=0):
        said, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(err):
            self.assertEqual(tool.main([str(self.store.folder), *map(str, more)]), code, err.getvalue())
        self.assertNotIn(str(self.top), said.getvalue() + err.getvalue())
        return said.getvalue() if code == 0 else err.getvalue()

    def groups(self, **more):
        return library.sounds(self.store, now=self.now, **more)[0]

    def chosen(self, path):
        """The titles of the sounds that this video gets subtitles for."""
        row = self.store.db.execute("SELECT source FROM sighting WHERE path = ? AND until IS NULL", (os.fsencode(path),))
        return [observe.observe(path).audio[n].title for n in self.store.chosen(row.fetchone()["source"])]


class Listing(Case):
    def test_videos_with_the_same_sounds_are_one_question(self):
        for number in (1, 2):
            self.show(number, number, *TWO)
        self.show(3, 3, ("", "Stereo"))
        self.show(1, 4, ("eng", "Stereo"), show=OTHER)
        self.assertEqual(sorted(self.run_all().values()), [
            ("asks", "audio_unclear"), ("asks", "performance_unknown"), ("asks", "performance_unknown"),
            ("ready", "no_captions")])  # fmt: skip
        first, second = self.groups()
        said = self.run_tool()
        self.assertTrue(said.startswith("Private: "))
        self.assertIn("Sounds to choose: 2\n", said)
        self.assertIn(f"{first.number}  {SHOW}: 2 videos, for example {SHOW} - S01E01.mkv\n", said)
        self.assertIn('1: eng, 1 channel, "Studio A"\n', said)
        self.assertIn('2: eng, 1 channel, "Studio B"\n', said)
        self.assertIn(f"{second.number}  {SHOW}: 1 video, for example {SHOW} - S01E03.mkv\n", said)
        self.assertIn('1: no language, 1 channel, "Stereo"', said)
        self.assertNotIn(OTHER, said)

    def test_two_shows_with_the_same_sounds_are_two_questions(self):
        self.show(1, 1, *TWO)
        self.show(1, 2, *TWO, show=OTHER)
        self.run_all()
        self.assertEqual([(g.title, len(g.videos)) for g in self.groups()], [(SHOW, 1), (OTHER, 1)])

    def test_another_question_is_not_listed(self):
        self.episode(1, 1, texts=("",))
        self.assertEqual(list(self.run_all(lambda *_: None).values()), [("asks", "captions_doubtful")])
        self.assertEqual(library.sounds(self.store, now=self.now), ((), 0))

    def test_looking_changes_nothing(self):
        self.show(1, 1, *TWO)
        self.run_all()
        before = list(self.store.db.iterdump())
        self.run_tool()
        self.run_tool("--answered")
        self.assertEqual(list(self.store.db.iterdump()), before)

    def test_a_title_cannot_write_to_the_terminal(self):
        self.show(1, 1, ("eng", "One\x1b[2J"), ("eng", "Two"))
        self.run_all()
        self.assertNotIn("\x1b", self.run_tool())

    def test_a_show_that_is_left_out_is_no_question(self):
        path = self.show(1, 1, *TWO)
        self.run_all()
        library.choose(self.store, "off", "owner", show=self.one(path).show)
        self.assertEqual(self.groups(), ())

    def test_no_video_is_opened(self):
        path = self.show(1, 1, *TWO)
        self.run_all()
        path.unlink()  # as for the web process, which has no media
        with mock.patch.object(observe, "_probe", side_effect=AssertionError("it was opened")):
            (group,) = self.groups()
        self.assertEqual([a.title for a in group.streams], ["Studio A", "Studio B"])

    def test_another_file_at_the_same_place_is_not_listed_with_the_old_sounds(self):
        path = self.show(1, 1, *TWO)
        self.run_all()
        self.run_tool("--use", self.groups()[0].number, 2)
        self.sounds(str(path.relative_to(self.media)), 3, *reversed(TWO))
        self.sweep()
        self.assertIsNone(self.store.db.execute("SELECT sounds FROM file").fetchone()[0])
        self.assertEqual(library.sounds(self.store, answered=True, now=self.now), ((), 1))
        self.assertIn("1 video has to be read first", self.run_tool("--answered"))

    def test_titles_are_kept_only_where_there_is_a_choice(self):
        self.show(1, 1, ("eng", "Studio A"))
        self.show(2, 2, *TWO)
        self.run_all()
        kept = [row[0] for row in self.store.db.execute("SELECT sounds FROM file ORDER BY path")]
        self.assertIsNone(kept[0])
        self.assertIn("Studio B", kept[1])

    def test_a_library_of_the_version_before_is_read_again_where_a_sound_is_open_or_chosen(self):
        open_, chosen, other = self.show(1, 1, *TWO), self.show(2, 2, *reversed(TWO)), self.show(3, 3, ("eng", "One"))
        self.run_all()
        self.run_tool("--use", next(g for g in self.groups() if g.videos[0][1] == str(chosen)).number, 1)
        self.run_all()
        step = MIGRATIONS.index(SOUNDS)
        store.migrate(self.store.db, self.store.folder, step)
        self.assertNotIn("sounds", [row["name"] for row in self.store.db.execute("PRAGMA table_info (file)")])
        store.migrate(self.store.db, self.store.folder)
        self.assertEqual([self.one(p).reason for p in (open_, chosen, other)], ["not_read", "not_read", "no_captions"])
        self.run_all()
        self.assertEqual((len(self.groups()), len(self.groups(answered=True))), (1, 1))


class Choosing(Case):
    def test_one_answer_for_all_with_the_same_sounds(self):
        paths = [self.show(number, number, *TWO) for number in (1, 2)]
        turned = self.show(3, 3, *reversed(TWO))
        self.run_all()
        group = next(g for g in self.groups() if len(g.videos) == 2)
        said = self.run_tool("--use", group.number, 2)
        self.assertIn("Sounds to choose: 1\n", said)
        self.assertIn("read_library.py", said)
        self.assertEqual([self.chosen(p) for p in paths], [["Studio B"]] * 2)
        self.assertEqual(self.count("verdict"), 0)  # which of the others are the same dub stays open
        self.assertEqual({self.one(p).reason for p in paths}, {"not_read"})  # its captions are judged by this sound
        self.run_all()
        self.assertEqual({self.one(p).state for p in paths}, {"ready"})
        self.assertEqual(self.one(turned).reason, "performance_unknown")

    def test_an_answer_can_be_changed(self):
        path = self.show(1, 1, *TWO)
        self.run_all()
        number = self.groups()[0].number
        self.assertNotIn(SHOW, self.run_tool("--answered"))
        self.run_tool("--use", number, 2)
        self.assertIn("(chosen)", self.run_tool("--answered"))  # also before it is read again
        self.run_all()
        said = self.run_tool("--answered")
        self.assertIn('2: eng, 1 channel, "Studio B" (chosen)\n', said)
        self.assertIn("is not in the list", self.run_tool("--use", number, 1, code=1))
        self.run_tool("--answered", "--use", number, 1)
        self.assertEqual(self.chosen(path), ["Studio A"])
        self.assertEqual(self.store.db.execute("SELECT answer FROM verdict").fetchall()[0][0], "other")

    def test_a_wrong_number_keeps_no_answer(self):
        self.show(1, 1, *TWO)
        self.run_all()
        number = self.groups()[0].number
        for given, why in (
            ((number, 1, 999, 1), "999 is not in the list"), ((number, 3), "has no sound 3"),
            ((number, 0), "has no sound 0"), ((number, 1, number, 1), "has two answers"),
        ):  # fmt: skip
            pairs = [x for k in range(0, len(given), 2) for x in ("--use", *given[k : k + 2])]
            self.assertIn(why, self.run_tool(*pairs, code=1))
        self.assertEqual(self.count("choice"), 0)

    def test_a_video_that_was_replaced_meanwhile_gets_no_answer(self):
        self.show(1, 1, *TWO)
        path = self.show(2, 2, *TWO)
        self.run_all()
        group = self.groups()[0]
        self.sounds(str(path.relative_to(self.media)), 3, *reversed(TWO))
        self.sweep()
        for _ in range(2):  # noted anew, and then read
            with self.assertRaises(StoreError):
                library.choose_sounds(self.store, [(group, 1)], "owner")
            self.run_all()
        self.assertEqual(self.count("choice"), 0)

    def test_another_file_of_the_same_episode_is_judged_again(self):
        self.show(1, 1, *TWO)
        self.sounds(f"{SHOW}/Season 1/{SHOW} - S01E01 [again].mkv", 2, ("eng", "Studio C"))
        self.run_all()
        self.assertEqual(len({f.item for f in library.files(self.store, self.now)}), 1)
        self.run_tool("--use", self.groups()[0].number, 2)
        self.assertEqual(sorted(self.run_all().values()), [("asks", "chosen_dub_missing"), ("ready", "no_captions")])

    def test_a_choice_that_comes_while_the_video_is_read_counts(self):
        path = self.show(1, 1, *TWO)
        self.run_all()
        number = self.groups()[0].number
        self.run_tool("--use", number, 1)
        real = library.captions.inside

        def meanwhile(*given):
            self.run_tool("--answered", "--use", number, 2)
            return real(*given)

        with mock.patch.object(library.captions, "inside", meanwhile):
            self.assertEqual(list(self.run_all().values()), [("waiting", "not_read")])
        self.assertEqual(list(self.run_all().values()), [("ready", "no_captions")])
        self.assertEqual(self.chosen(path), ["Studio B"])

    def test_a_later_file_without_that_sound_asks_again(self):
        path = self.show(1, 1, *TWO)
        self.run_all()
        old = self.groups()[0].number
        self.run_tool("--use", old, 2)
        self.sounds(str(path.relative_to(self.media)), 1, ("eng", "Studio C"))
        self.assertEqual(list(self.run_all().values()), [("asks", "chosen_dub_missing")])
        new = self.groups()[0].number
        self.assertNotEqual(new, old)
        self.run_tool("--use", new, 1)
        self.assertEqual(list(self.run_all().values()), [("ready", "no_captions")])


class Hint(Case):
    def test_the_list_of_questions_says_where_to_answer_this_one(self):
        self.show(1, 1, *TWO)
        self.show(1, 2, ("", "Stereo"), show=OTHER)
        self.run_all()
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(answer_questions.main([str(self.store.folder)]), 0)
        self.assertEqual(said.getvalue().count("choose_sound.py"), 2)
        self.assertIn("no sound says that it is English", said.getvalue())
        self.assertNotIn("only --leave helps", said.getvalue())


class Whole(unittest.TestCase):
    def test_from_the_question_to_the_subtitle(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        top = pathlib.Path(folder.name).resolve()
        path = top / "anime" / SHOW / f"{SHOW} - S01E01.mkv"
        path.parent.mkdir(parents=True)
        demo.episode(top / "one.mkv")
        run = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(top / "one.mkv"), "-map", "0:v", "-map", "0:a:0"]
        run += ["-map", "0:a:0", "-c:v", "copy", "-c:a:0", "copy", "-c:a:1", "flac", "-filter:a:1", "areverse"]
        subprocess.run([*run, "-metadata:s:a", "language=eng", str(path)], check=True)
        listener = demo.Listener()

        def make():
            with mock.patch.object(make_subtitles, "Whisper", lambda _: listener):
                self.assertEqual(make_subtitles.main([str(top / "state"), str(top / "out"), "--model", "made up"]), 0)
            return sorted(p.name for p in (top / "out").rglob("*.ass"))

        with (
            mock.patch.object(library, "SETTLED", 0.0), contextlib.redirect_stdout(io.StringIO()),
            Store(top / "state") as store,
        ):  # fmt: skip
            library.add(store, top / "anime", "anime")
            library.sweep(store)
            self.assertEqual([f.reason for f in library.look_all(store)], ["performance_unknown"])
            self.assertEqual(make(), [])
            (group,), _ = library.sounds(store)
            self.assertEqual(tool.main([str(top / "state"), "--use", str(group.number), "1"]), 0)
            self.assertEqual([f.state for f in library.look_all(store)], ["ready"])
            self.assertEqual(make(), [f"{SHOW} - S01E01.eng.ass"])
            subtitle = str(next((top / "out").rglob("*.ass")))
            self.assertEqual(exports.published(store, subtitle).track.position, 0)
            # Another choice leaves the subtitle that is there, and takes effect once it is deleted.
            self.assertEqual(tool.main([str(top / "state"), "--answered", "--use", str(group.number), "2"]), 0)
            self.assertEqual([f.state for f in library.look_all(store)], ["ready"])
            make()
            self.assertEqual(exports.published(store, subtitle).track.position, 0)
            os.unlink(subtitle)
            self.assertEqual(make(), [f"{SHOW} - S01E01.eng.ass"])
            self.assertEqual(exports.published(store, subtitle).track.position, 1)


if __name__ == "__main__":
    unittest.main()
