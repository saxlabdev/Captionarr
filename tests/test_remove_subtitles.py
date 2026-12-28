"""Subtitles next to their videos, and the way back. Everything is made up."""

import contextlib
import io
import os
import unittest
from unittest import mock

from captionarr import library, publish
from captionarr.store import Store, StoreError
from tests import test_demonstrate_episode as made
from tests import test_make_subtitles as making
from tools import make_subtitles
from tools import remove_subtitles as tool


class Beside(making.Making):
    """The library of the tests of make_subtitles, whose own tests do not run again here."""

    def beside(self, *more):
        said, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(make_subtitles, "Whisper", lambda _: self.listener),
            mock.patch.object(library, "SETTLED", 0.0),
            contextlib.redirect_stdout(said), contextlib.redirect_stderr(err),
        ):  # fmt: skip
            code = make_subtitles.main([str(self.state), "--beside", "--model", "made up", *map(str, more)])
        self.quiet(said.getvalue() + err.getvalue())
        return code, said.getvalue().splitlines(), err.getvalue()

    def back(self, *more):
        said, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(err):
            code = tool.main([str(self.state), *more])
        self.quiet(said.getvalue() + err.getvalue())
        return code, said.getvalue().splitlines(), err.getvalue()

    def quiet(self, text):
        for private in (made.SECRET, "Lanterns", "Vacant", str(self.top)):
            self.assertNotIn(private, text)

    def files(self):
        return {p: p.read_bytes() for p in self.anime.rglob("*") if p.is_file()}

    def place(self, n):
        return self.videos[n].with_suffix(".eng.ass")

    def test_put_there_once_and_taken_back(self):
        before = self.files()
        code, said, _ = self.beside("--each", 1)
        self.assertEqual((code, said[0]), (0, "3 videos are ready, 0 have their subtitle, 2 are made now"))
        both = {self.place(0), self.place(2)}
        self.assertEqual(self.files().keys() - before.keys(), both)
        self.assertEqual(self.beside("--each", 1)[1], ["3 videos are ready, 2 have their subtitle, 0 are made now"])
        with mock.patch.object(library, "SETTLED", 0.0), Store(self.state) as store:
            library.sweep(store)  # our own subtitle is no news about a video
            self.assertEqual(list(library.look_all(store, lambda *_: self.fail("read again"))), [])
        lines = ["Subtitles put next to videos: 2", "     2  can be taken back with --remove"]
        self.assertEqual(self.back(), (0, lines, ""))
        self.assertTrue(both <= self.files().keys())
        self.assertEqual(self.back("--remove"), (0, [lines[0], "     2  were taken back"], ""))
        self.assertEqual(self.files(), before)
        self.assertEqual(self.back("--remove")[1][1:], ["     2  are no longer where they were put"])

    def test_one_from_the_separate_folder_is_not_heard_again(self):
        self.run_tool("--limit", 1)
        apart = next(self.out.rglob("*.ass"))
        heard, text = self.listener.heard, apart.read_bytes()
        self.assertEqual(self.beside("--limit", 1)[1][0], "3 videos are ready, 0 have their subtitle, 1 are made now")
        self.assertEqual((self.listener.heard, self.place(0).read_bytes()), (heard, text))
        self.assertEqual(self.back("--remove")[1], ["Subtitles put next to videos: 1", "     1  were taken back"])
        self.assertEqual((self.place(0).exists(), apart.read_bytes()), (False, text))
        self.beside("--limit", 1)  # and it comes back the same way
        self.assertEqual((self.listener.heard, self.place(0).read_bytes()), (heard, text))

    def test_an_edited_one_stays(self):
        self.beside("--limit", 2)
        self.place(0).write_text("edited by a person", "utf-8")
        self.assertEqual(self.beside("--limit", 1)[1][0], "3 videos are ready, 2 have their subtitle, 1 are made now")
        lines = ["     2  were taken back", "     1  stay, because they were edited or replaced"]
        self.assertEqual(self.back("--remove")[1][1:], lines)
        self.assertEqual(self.place(0).read_text("utf-8"), "edited by a person")

    def test_the_file_of_somebody_else_is_never_touched(self):
        other = made.styled(("Default", 0, 4, "Somebody else wrote this"))
        self.place(0).write_text(other, "utf-8")
        with mock.patch.object(library, "SETTLED", 0.0), Store(self.state) as store:
            library.sweep(store)
            list(library.look_all(store, lambda *_: [made.Word(" " + w, a, b, 0.9) for a, b, w in made.DUB]))
        code, said, _ = self.beside("--limit", 1)  # it does not use up the limit either
        self.assertEqual((code, said[0]), (0, "3 videos are ready, 0 have their subtitle, 1 are made now"))
        self.assertEqual(said[1], "1 are left out, because another file has the name of the subtitle")
        self.assertRegex(said[2], "^1: done, ")
        self.assertTrue(self.place(1).exists())
        self.back("--remove")
        self.assertEqual((self.place(0).read_text("utf-8"), self.place(1).exists()), (other, False))

    def test_one_that_was_renamed_with_its_video_is_not_somebody_elses(self):
        self.beside("--limit", 1)
        for old in (self.videos[0], self.place(0)):
            old.rename(old.with_name(old.name.replace("S01E01", "S01E07")))
        with Store(self.state) as store:
            self.assertFalse(make_subtitles._taken(store, str(self.place(0)).replace("E01.eng.ass", "E07")))
            self.place(2).mkdir()  # what cannot be read is not ours
            self.assertTrue(make_subtitles._taken(store, str(self.place(2)).removesuffix(".eng.ass")))

    def renamed(self, *files, to="S01E07"):
        for old in files:
            old.rename(old.with_name(old.name.replace("S01E01", to)))
        with mock.patch.object(library, "SETTLED", 0.0), Store(self.state) as store:
            library.sweep(store)
            list(library.look_all(store, lambda *_: [made.Word(" " + w, a, b, 0.9) for a, b, w in made.DUB]))

    def test_one_that_was_renamed_with_its_video_does_not_hold_up_the_others(self):
        self.beside("--limit", 1)
        self.renamed(self.videos[0], self.place(0))
        before = self.files()
        code, said, _ = self.beside("--limit", 1)
        self.assertEqual((code, said[0]), (0, "3 videos are ready, 1 have their subtitle, 1 are made now"))
        self.assertRegex(said[1], "^1: done, ")
        self.assertEqual({p: d for p, d in self.files().items() if p in before}, before)
        self.assertEqual(self.beside("--each", 1)[1][0], "3 videos are ready, 2 have their subtitle, 1 are made now")

    def test_the_text_of_another_video_does_not_count_after_a_rename(self):
        self.beside("--limit", 1)
        self.renamed(self.videos[0], to="S01E07")  # its subtitle is now next to another video
        self.videos[1].rename(self.videos[0])
        self.renamed()
        self.assertIn(", 0 have their subtitle, ", self.beside("--limit", 1)[1][0])

    def closing(self, at):
        """The library can no longer be written to from hearing number ``at`` on, as after a fault of the drive."""
        real, access, write, closed = self.listener.hear, os.access, publish._write_temp, []

        def hear(samples):
            if self.listener.heard + 1 == at:
                closed.append(1)
            return real(samples)

        def refuse(path, data):
            if closed:
                raise OSError(30, "Read-only file system", path)
            return write(path, data)

        self.listener.hear = hear
        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.object(publish, "_write_temp", refuse))
        stack.enter_context(mock.patch.object(os, "access", lambda p, mode: not closed and access(p, mode)))
        return stack

    def test_a_library_that_becomes_read_only_ends_the_run(self):
        stop = "Stopped: the folder of a subtitle cannot be written to any more; what was heard is kept"
        for at, limit, heard in ((2, 3, 2), (3, 1, 3)):  # with videos left, and at the last one
            with self.closing(at):
                code, said, _ = self.beside("--limit", limit)
            self.assertEqual((code, said[-1], self.listener.heard), (1, stop, heard))
            self.assertRegex(said[-2], r"^\d: OSError, ")
            del self.listener.hear
            if at == 2:
                self.assertEqual(self.beside("--limit", 1)[0], 0)  # the second, without hearing it again
                self.assertEqual(self.listener.heard, 2)
        self.assertEqual(self.beside()[0], 0)
        self.assertEqual((self.listener.heard, all(self.place(n).exists() for n in range(3))), (3, True))

    def test_a_folder_that_closed_before_its_turn_is_not_heard(self):
        access, asked = os.access, []

        def closes(path, mode):
            asked.append("Vacant" in str(path))
            return not (asked[-1] and sum(asked) > 1) and access(path, mode)

        with mock.patch.object(os, "access", closes):
            code, said, _ = self.beside()
        self.assertEqual((code, len(said), self.listener.heard), (1, 4, 2))
        self.assertIn("what was heard is kept", said[-1])

    def test_a_folder_that_is_gone_does_not_stop_the_others(self):
        real = self.listener.hear

        def hear(samples):
            if not self.listener.heard:
                (self.anime / making.TWO).rename(self.top / "elsewhere")
            return real(samples)

        self.listener.hear = hear
        code, said, _ = self.beside()
        self.assertEqual((code, len(said), self.listener.heard), (0, 4, 2))

    def test_a_folder_that_cannot_be_written_to_stops_it_before_it_hears(self):
        with mock.patch.object(os, "access", lambda path, mode: ".mkv" in path or "Vacant" not in path):
            code, said, err = self.beside()
        stop = "Stopped: a folder of these videos cannot be written to; nothing was heard or changed\n"
        self.assertEqual((code, len(said), err, self.listener.heard), (1, 1, stop, 0))
        self.assertFalse(self.place(0).exists())

    def test_what_cannot_be_judged_stays(self):
        self.beside("--limit", 3)
        with Store(self.state) as store:
            self.assertRaises(publish.Refused, publish.take_back, store, str(self.videos[0]))
            self.assertRaises(StoreError, publish.take_back, store, str(self.place(3)))
            newest = "id = (SELECT max(id) FROM delivery WHERE destination = ?)"
            store.db.execute(f"UPDATE delivery SET state = 'staged' WHERE {newest}", (str(self.place(1)),))
            self.assertEqual(publish.take_back(store, str(self.place(1))), "unfinished")
        real = self.top / "real.ass"
        self.place(2).rename(real)
        self.place(2).symlink_to(real)
        with mock.patch.object(publish, "_remove", side_effect=PermissionError(13, "private")):
            code, said, _ = self.back("--remove")
        self.assertEqual((code, said[1:]), (1, ["     2  stay, because they cannot be read or deleted now"]))
        self.assertTrue(all(self.place(n).exists() for n in range(3)))
        moved = self.anime.rename(self.top / "away")  # a drive that is not connected proves nothing
        self.assertEqual(self.back("--remove")[1][1:], ["     2  stay, because they cannot be read or deleted now"])
        moved.rename(self.anime)
        self.assertEqual(self.back("--remove")[1][1:], ["     1  were taken back", said[1].replace("2", "1", 1)])
        self.assertTrue(real.exists() and self.place(2).is_symlink())

    def test_wrong_use(self):
        for wrong in (["s", "--model", "m"], ["s", "out", "--beside", "--model", "m"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                make_subtitles.main(wrong)
        self.state = self.top / "nothing"
        self.assertIn("no library in this state folder", self.back()[2])
        self.assertFalse(self.state.exists())


def load_tests(loader, _tests, _pattern):
    own = [name for name in vars(Beside) if name.startswith("test_")]
    return unittest.TestSuite(Beside(name) for name in sorted(own))


if __name__ == "__main__":
    unittest.main()
