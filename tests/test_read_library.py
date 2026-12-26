"""C43: the command that reads the videos of a library. Videos, names and the model are made up."""

import contextlib
import io
import os
import pathlib
import stat
import tempfile
import unittest
from unittest import mock

from captionarr import library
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

    def test_new_files_are_waited_for_once(self):
        code, out, _ = self.run_tool(settled=60.0)
        self.assertEqual((code, self.waits, len(self.summary(out))), (0, [61.0], 2))

    def test_a_limit(self):
        self.assertIn("1 waiting, not_read", self.summary(self.run_tool("--limit", 2)[1]))
        self.assertEqual(self.summary(self.run_tool("--limit", 2)[1]), self.summary(self.run_tool()[1]))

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

    def test_a_model_that_is_not_there(self):
        missing = mock.Mock(side_effect=tool.Missing("there is no model"))
        with mock.patch.object(Ears, "request", missing):
            self.assertEqual(self.run_tool(), (1, "", "Stopped: there is no model\n"))
        self.assertFalse(self.state.exists())


if __name__ == "__main__":
    unittest.main()
