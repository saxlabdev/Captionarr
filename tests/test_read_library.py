"""C43: the command that reads the videos of a library. Videos, names and the model are made up."""

import contextlib
import io
import os
import pathlib
import shutil
import stat
import tempfile
import unittest
from unittest import mock

from captionarr import library, remote, sharing
from captionarr.access import Access
from captionarr.recognition import Request
from tests import test_library as made
from tools import read_library as tool


def setUpModule():
    made.setUpModule()


def tearDownModule():
    made.tearDownModule()


class Ears:
    """Hears the words of the made-up captions, and counts how often it is asked."""

    asked = 0

    def __init__(self, folder):
        pass

    def request(self):
        return Request("ears 1", "made-up", "1", "en", "", {}, {})

    def hear(self, samples):
        Ears.asked += 1
        return made.SAID


class Reading(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = pathlib.Path(folder.name).resolve()
        self.anime, self.films, self.state = self.top / "anime", self.top / "films", self.top / "state"
        self.films.mkdir()
        for number, texts in ((1, ()), (2, ("English",)), (3, ())):
            self.put(f"{made.SHOW}/Season 1/{made.SHOW} - S01E{number:02}.mkv", made.video(number, texts=texts))
        Ears.asked, self.waits = 0, []

    def put(self, name, data):
        path = self.anime / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def run_tool(self, *more, folders=True, settled=0.0):
        given = ["--anime", self.anime, "--mixed", self.films] if folders else []
        out, err = io.StringIO(), io.StringIO()

        def wait(seconds):  # the files of this test are old enough at once
            self.waits.append(seconds)
            library.SETTLED = 0.0

        real = tool.read
        with (
            mock.patch.object(library, "SETTLED", settled), mock.patch.object(tool, "Whisper", Ears),
            mock.patch.object(tool, "read", lambda *a: real(*a, wait=wait)),
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err),
        ):  # fmt: skip
            code = tool.main([str(self.state), "--model", "made up", *map(str, [*given, *more])])
        return code, out.getvalue(), err.getvalue()

    def summary(self, out):
        return [" ".join(line.split()) for line in out.split("\n\n")[-1].splitlines()]

    def test_it_reads_each_video_once(self):
        code, out, _ = self.run_tool()
        self.assertEqual((code, self.summary(out)), (0, ["2 ready, no_captions", "1 skipped, official_captions"]))
        self.assertEqual((Ears.asked, self.waits), (1, []))
        with mock.patch.object(library, "observe", side_effect=AssertionError("read again")):
            again = self.run_tool(folders=False)  # it knows the folders by now
            self.assertEqual((again[0], self.summary(again[1])), (0, self.summary(out)))
            self.assertEqual(self.run_tool()[0], 0)

    def test_the_own_speech_service_in_place_of_a_model(self):
        before = Ears.asked
        with mock.patch.dict(os.environ, {remote.SETTING: "http://127.0.0.1:1"}):
            code, _, err = self.run_tool()
            self.assertEqual(code, 1)
            self.assertIn(remote.KEY, err)
            key = self.state.with_name("speech.key")
            key.write_text("k" * 40)
            with mock.patch.dict(os.environ, {remote.KEY: str(key)}):
                code, _, err = self.run_tool()
        self.assertEqual((code, Ears.asked), (1, before))
        self.assertIn("page Access", err)

    def test_new_files_are_waited_for_once(self):
        code, out, _ = self.run_tool(settled=60.0)
        self.assertEqual((code, self.waits, len(self.summary(out))), (0, [61.0], 2))

    def test_a_limit(self):
        self.assertIn("1 waiting, not_read", self.summary(self.run_tool("--limit", 2)[1]))
        self.assertEqual(self.summary(self.run_tool("--limit", 2)[1]), self.summary(self.run_tool()[1]))

    def test_one_of_each_show(self):
        self.put("Vacant Meridian/Vacant Meridian - S01E01.mkv", made.video(4))
        code, out, _ = self.run_tool("--each", 1)
        self.assertEqual((code, self.summary(out)), (0, ["2 ready, no_captions", "2 waiting, not_read"]))
        self.assertNotIn("1: ", self.run_tool("--each", 1)[1])
        with self.assertRaises(SystemExit):
            self.run_tool("--each", 0)

    def test_it_prints_how_much_matches(self):
        lines = [line for line in self.run_tool()[1].splitlines() if "seconds" in line]
        self.assertEqual([line.partition("seconds")[2] for line in lines], ["", ", English text matches 100%", ""])
        close = mock.Mock(verdicts=[mock.Mock(share=share) for share in (0.7999, None, 0.29, 0.0)])
        self.assertEqual(tool._matches([close]), ", English text matches 79% 29% 0%")

    def test_a_new_library_is_there_before_a_speech_service_is_allowed(self):
        key = self.top / "key"
        key.write_text("k" * 43 + "\n")
        about = {remote.SETTING: "http://127.0.0.1:1", remote.KEY: str(key)}
        with mock.patch.dict(os.environ, about):
            code, _, err = self.run_tool()
            self.assertEqual(code, 1)
            self.assertIn("allowed first", err)
            self.assertTrue((self.state / "state.db").is_file())  # without it the page Access does not start
            entrance = Access(self.state)
            token = entrance.set_up(entrance.invite(), "a made-up passphrase 12")
            permissions = sharing.Sharing(entrance, remote.known())
            permissions.choose(token, permissions.choices()[-1].id, True)
            code, _, err = self.run_tool(folders=False)  # they were kept
        self.assertEqual(code, 1)
        self.assertIn("cannot hear now: away", err)

    def test_folders_can_only_be_added(self):
        before = Ears.asked
        said = io.StringIO()
        with contextlib.redirect_stdout(said):  # without a model
            self.assertEqual(tool.main([str(self.state), "--anime", str(self.anime), "--only-add"]), 0)
        self.assertRegex(said.getvalue(), r"^\d+ videos, 0 library folders away, 0 folders cannot be read\n$")
        self.assertEqual(Ears.asked, before)
        with library.Store(self.state) as store:
            self.assertEqual({f.reason for f in library.files(store)} - {"still_copying", "not_read"}, set())
            self.assertTrue(library.files(store))

    def test_a_result_can_be_read_again(self):
        with mock.patch.object(library, "observe", side_effect=library.Unusable("unreadable", "made up")):
            self.run_tool("--limit", 1)
        self.assertIn("1 held, unreadable", self.summary(self.run_tool()[1]))
        out = self.run_tool("--again", "unreadable", "--each", 3)[1]
        self.assertIn("1 videos with unreadable are read again", out)
        self.assertEqual(self.summary(out), ["2 ready, no_captions", "1 skipped, official_captions"])

    def test_it_can_be_stopped(self):
        real = library.look

        def stop(store, path, *more, **given):
            if "E02" in path:
                raise KeyboardInterrupt
            return real(store, path, *more, **given)

        with mock.patch.object(library, "look", stop):
            code, out, _ = self.run_tool()
        self.assertEqual((code, self.summary(out)), (130, ["2 waiting, not_read", "1 ready, no_captions"]))
        self.assertEqual(len(self.summary(self.run_tool()[1])), 2)

    def test_names_are_only_in_the_private_file(self):
        names = self.top / "names.txt"
        printed = " ".join(map(str, self.run_tool("--names", names)))
        for word in ("Lanterns", "S01E", str(self.top)):
            self.assertNotIn(word, printed)
        self.assertIn(f"skipped, official_captions: {self.anime / made.SHOW}", names.read_text())
        self.assertEqual(stat.S_IMODE(names.stat().st_mode), 0o600)

    def test_nothing_in_the_folders_changes(self):
        def look():
            return [(p, os.stat(p).st_mtime_ns, os.stat(p).st_size) for p in sorted(self.anime.rglob("*"))]

        before = look()
        self.run_tool()
        self.assertEqual(look(), before)

    def test_what_is_refused(self):
        self.assertIn("no library folder yet", self.run_tool(folders=False)[2])
        self.run_tool("--limit", 1)
        for more, words in (
            (("--anime", self.films), "as the other kind"), (("--anime", self.top / "nowhere"), "no such folder"),
            (("--names", self.anime / "names.txt"), "must not lie in a library folder"),
        ):  # fmt: skip
            code, _, err = self.run_tool(*more, folders=False)
            self.assertEqual(code, 1)
            self.assertIn(words, err)
            self.assertNotIn(str(self.top), err)
        self.state = self.anime / "state"
        code, _, err = self.run_tool()
        self.assertEqual((code, self.state.exists()), (1, False))
        self.assertIn("state folder", err)
        with self.assertRaises(SystemExit):
            self.run_tool("--limit", 0)

    def test_a_state_folder_is_only_made_where_it_belongs(self):
        self.run_tool("--limit", 1)
        first, self.state = self.state, self.anime / "state"
        self.assertIn("no library folder yet", self.run_tool(folders=False)[2])
        self.assertFalse(self.state.exists())  # nothing is made only to find that out
        first.rename(self.state)  # it knows its folders, also those that are not named now
        before = sorted((p.name, p.stat().st_size) for p in self.state.iterdir())
        for more in ((), ("--mixed", self.top)):
            code, _, err = self.run_tool(*more, folders=False)
            self.assertEqual((code, "state folder" in err), (1, True))
        self.assertEqual(sorted((p.name, p.stat().st_size) for p in self.state.iterdir()), before)
        with library.Store(self.top / "other") as other:  # as after a run that was killed: all is in the second file
            library.add(other, self.films, "mixed")
            shutil.copytree(self.top / "other", self.films / "state")
        self.state = self.films / "state"
        self.assertIn("state folder", self.run_tool(folders=False)[2])

    def test_a_slow_one_is_tried_once_in_a_run(self):
        slow = mock.Mock(side_effect=library.Unusable("too_slow", "made up"))
        with mock.patch.object(library, "observe", slow):
            self.run_tool("--limit", 3)
            self.assertEqual(slow.call_count, 3)
            self.put(f"{made.SHOW}/Season 1/{made.SHOW} - S01E04.mkv", made.video(4))
            with mock.patch("captionarr.library._why", self.new_waits(library._why)):
                self.run_tool()
        self.assertEqual((slow.call_count, self.waits), (3 + 4, [1.0]))

    def new_waits(self, real):
        """The fourth episode is still copied until the command has waited."""

        def why(row, *more):
            if b"E04" in row["path"] and not self.waits:
                return "waiting", "still_copying"
            return real(row, *more)

        return why

    def test_a_model_that_is_not_there(self):
        missing = mock.Mock(side_effect=tool.Missing("there is no model"))
        with mock.patch.object(Ears, "request", missing):
            self.assertEqual(self.run_tool(), (1, "", "Stopped: there is no model\n"))
        self.assertFalse(self.state.exists())


if __name__ == "__main__":
    unittest.main()
