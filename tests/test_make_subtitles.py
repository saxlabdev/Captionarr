"""C44, a first part: the command that makes the subtitles of a few videos of a library. Everything is made up."""

import contextlib
import io
import json
import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

from captionarr import captions, library, lookup, online, remote, sharing
from captionarr.access import Access
from captionarr.store import Store
from tests import test_demonstrate_episode as made
from tools import make_subtitles as tool

ONE, TWO = "The Lanterns of Sable Harbor", "Vacant Meridian"


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.made = pathlib.Path(folder.name)
        for name, picture in (("a", "navy"), ("b", "maroon"), ("c", "olive")):
            made.episode(cls.made / f"{name}.mkv", picture=picture)
        made.episode(cls.made / "captioned.mkv", text=made.DUB, picture="teal")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = pathlib.Path(folder.name).resolve()
        self.anime, self.state, self.out = self.top / "anime", self.top / "state", self.top / "out"
        files = ((ONE, 1, "a"), (ONE, 2, "b"), (TWO, 1, "c"), (TWO, 2, "captioned"))
        self.videos = [self.put(*one) for one in files]
        self.listener, self.named, self.sent = made.Listener(), made.Named(), []
        with mock.patch.object(library, "SETTLED", 0.0), Store(self.state) as store:
            library.add(store, self.anime, "anime")
            library.sweep(store)
            words = [made.Word(" " + w, a, b, 0.9) for a, b, w in made.DUB]
            found = [(f.state, f.reason) for f in library.look_all(store, lambda *_: words)]
        self.assertEqual(found, [("ready", "no_captions")] * 3 + [("skipped", "official_captions")])

    def put(self, show, number, name):
        path = self.anime / show / "Season 1" / f"{show} - S01E{number:02}.mkv"
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.made / f"{name}.mkv", path)
        return path

    def run_tool(self, *more, out=None):
        said, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(tool, "Whisper", self.whisper), mock.patch.object(library, "SETTLED", 0.0),
            contextlib.redirect_stdout(said), contextlib.redirect_stderr(err),
        ):  # fmt: skip
            code = tool.main([str(self.state), str(out or self.out), "--model", "made up", *map(str, more)])
        for private in (made.SECRET, "Lanterns", "Vacant", str(self.top)):
            self.assertNotIn(private, said.getvalue() + err.getvalue())
        return code, said.getvalue().splitlines(), err.getvalue()

    def whisper(self, folder, names=None):
        if names is None:
            return self.listener
        self.sent.append(names)
        return self.named

    def subtitles(self):
        """The videos that have one now."""
        found = sorted(p for p in self.out.rglob("*") if p.is_file())
        return [pathlib.Path("/", str(p.relative_to(self.out)).removesuffix(".eng.ass") + ".mkv") for p in found]


class Making(Case):
    def test_one_of_each_show_and_then_the_rest(self):
        before = [(p, p.stat().st_mtime_ns) for p in sorted(self.anime.rglob("*"))]
        code, said, _ = self.run_tool("--each", 1)
        self.assertEqual((code, said[0]), (0, "3 videos are ready, 0 have their subtitle, 2 are made now"))
        self.assertRegex(said[1], r"^1: done, \d+ seconds for 60 seconds of video, 128 words, 32 subtitles, \d+ places")
        self.assertEqual(self.subtitles(), [self.videos[0], self.videos[2]])
        text = next(self.out.rglob("*Lanterns*.ass")).read_text("utf-8")
        self.assertEqual(text.count(made.SECRET), len(made.DUB))
        self.assertEqual(self.run_tool("--each", 1)[1], ["3 videos are ready, 2 have their subtitle, 0 are made now"])
        self.assertEqual(self.run_tool()[1][0], "3 videos are ready, 2 have their subtitle, 1 are made now")
        self.assertEqual((self.subtitles(), self.listener.heard), (self.videos[:3], 3))
        self.assertEqual([(p, p.stat().st_mtime_ns) for p in sorted(self.anime.rglob("*"))], before)

    def test_one_that_is_gone_comes_back_without_hearing_it_again(self):
        self.run_tool("--limit", 1)
        lost = next(self.out.rglob("*.ass"))
        data = lost.read_bytes()
        lost.unlink()
        self.assertEqual(self.run_tool("--limit", 1)[0], 0)
        self.assertEqual((lost.read_bytes(), self.listener.heard), (data, 1))

    def test_one_that_fails_does_not_stop_the_others(self):
        real, calls = self.listener.hear, []

        def hear(samples):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError(f"private: {made.SECRET}")
            return real(samples)

        self.listener.hear = hear
        code, said, _ = self.run_tool()
        self.assertEqual((code, len(said)), (0, 4))
        self.assertRegex(said[1], "^1: RuntimeError, ")
        self.assertEqual(self.subtitles(), self.videos[1:3])

    def test_a_service_that_is_away_ends_the_run(self):
        self.listener.hear = mock.Mock(side_effect=remote.Away("away"))
        code, said, _ = self.run_tool()
        self.assertEqual((code, len(said), said[-1]), (1, 3, "Stopped: the speech service does not answer"))
        self.assertEqual(self.subtitles(), [])

    def test_after_an_interruption_it_goes_on_later(self):
        self.listener.hear = mock.Mock(side_effect=KeyboardInterrupt)
        self.assertEqual(self.run_tool()[0], 130)
        del self.listener.hear
        code, said, _ = self.run_tool()
        self.assertEqual((code, said[-1]), (1, "Stopped: " + tool.FOR_ALL["another_worker"]))
        with mock.patch("captionarr.jobs.time.time", return_value=os.stat(self.state).st_mtime + 1000):
            self.assertEqual(self.run_tool("--limit", 1)[0], 0)
        self.assertEqual(self.subtitles(), self.videos[:1])

    def test_another_cut_in_its_place_gets_a_new_one(self):
        self.run_tool("--limit", 1)
        old = next(self.out.rglob("*.ass")).read_bytes()
        made.episode(self.videos[0], made.OTHER, picture="purple")
        self.assertEqual(self.run_tool("--limit", 1)[1][0], "2 videos are ready, 0 have their subtitle, 1 are made now")
        with mock.patch.object(library, "SETTLED", 0.0), Store(self.state) as store:
            library.sweep(store)
            list(library.look_all(store, lambda *_: None))
        self.listener = made.Listener(made.OTHER)
        self.assertEqual(self.run_tool("--limit", 1)[1][0], "3 videos are ready, 1 have their subtitle, 1 are made now")
        self.assertEqual(self.subtitles(), self.videos[:2])
        self.assertNotEqual((self.out / str(self.videos[0])[1:]).with_suffix(".eng.ass").read_bytes(), old)

    def test_it_says_that_the_processor_hears(self):
        self.assertEqual(self.run_tool("--limit", 1)[2], "")
        self.listener.device = "cpu"
        self.assertIn("The processor hears, as chosen", self.run_tool("--limit", 1)[2])

    def test_signs_in_another_folder_without_hearing_again(self):
        text = made.styled(("Signs", 0, 4, f"Bakery {made.SECRET}"), ("OP", 20, 24, "A river"))
        made.episode(self.videos[0], text=text, picture="purple")
        with mock.patch.object(library, "SETTLED", 0.0), Store(self.state) as store:
            words = [made.Word(" " + w, a, b, 0.9) for a, b, w in made.DUB]
            library.sweep(store)
            list(library.look_all(store, lambda *_: words))
        self.assertNotIn("signs", self.run_tool("--limit", 1)[1][1])
        plain = next(self.out.rglob("*.ass")).read_text("utf-8")
        heard, other = self.listener.heard, self.top / "with signs"
        code, said, _ = self.run_tool("--limit", 1, "--signs", out=other)
        self.assertEqual((code, self.listener.heard), (0, heard))
        self.assertTrue(said[1].endswith(", 2 signs and lyrics"), said[1])
        both = next(other.rglob("*.ass")).read_text("utf-8")
        self.assertIn("Bakery", both)
        self.assertEqual([x for x in both.splitlines() if x.startswith("Dialogue: 0,")],
                         [x for x in plain.splitlines() if x.startswith("Dialogue:")])  # fmt: skip
        self.assertEqual(next(self.out.rglob("*.ass")).read_text("utf-8"), plain)

    def test_a_show_that_was_doubtful_is_made_after_an_answer(self):
        with mock.patch.object(library, "SETTLED", 0.0), Store(self.state) as store:
            library.read_again(store, "official_captions")
            (found,) = library.look_all(store, lambda *_: None)
            self.assertEqual((found.state, found.reason), ("asks", "captions_doubtful"))
            self.assertEqual(self.run_tool("--each", 9)[1][0].split(",")[0], "3 videos are ready")
            library.choose(store, "on", "owner", show=found.show)
        with mock.patch.object(tool, "run", return_value="done") as run:  # the others are still checked for captions
            self.run_tool(out=self.top / "elsewhere")
        chosen = [str(call.args[1]) for call in run.call_args_list if call.kwargs["anyway"]]
        self.assertEqual((run.call_count, chosen), (4, [str(self.videos[3])]))
        code, said, _ = self.run_tool()
        self.assertEqual((code, said[0]), (0, "4 videos are ready, 3 have their subtitle, 1 are made now"))
        self.assertRegex(said[1], "^1: done, ")
        self.assertEqual(self.subtitles(), sorted(self.videos))

    def test_a_video_that_is_gone_is_left_out(self):
        self.videos[0].unlink()
        self.assertEqual(self.run_tool("--limit", 1)[1][0], "2 videos are ready, 0 have their subtitle, 1 are made now")
        self.assertEqual(self.subtitles(), self.videos[1:2])

    def test_what_is_refused(self):
        for place in (self.anime, self.anime / ONE / "subtitles"):
            code, _, err = self.run_tool(out=place)
            self.assertEqual((code, err), (1, "Stopped: the output folder must not lie in a library folder\n"))
        self.assertFalse((self.anime / ONE / "subtitles").exists())
        self.state = self.top / "nothing"
        self.assertIn("no library in this state folder", self.run_tool()[2])
        self.assertFalse(self.state.exists())
        for wrong in ("--limit", "--each"):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                tool.main(["a", "b", "--model", "c", wrong, "0"])


class WithNames(Case):
    """``--names``. Both services are stand-ins that answer by the public number of a show."""

    def setUp(self):
        super().setUp()
        self.asked, self.broken = [], None
        self.answers = {"7": ["Orrin", "Vess", "Hope"]}

    def translated(self, *lines, videos=(0,)):
        """Gives these videos a translation with these lines, reads them again, and gives the first show a number."""
        for n in videos:
            rows = [("Default", 2 * k, 2 * k + 1, line) for k, line in enumerate(lines)]
            made.episode(self.videos[n], text=made.styled(*rows), picture=("purple", "orange")[n])
        with mock.patch.object(library, "SETTLED", 0.0), Store(self.state) as store:
            library.sweep(store)
            list(library.look_all(store, lambda *_: [made.Word(" " + w, a, b, 0.9) for a, b, w in made.DUB]))
            show = {f.path: f.show for f in library.files(store)}[str(self.videos[0])]
            store.db.execute("INSERT INTO show_id (show, provider, value) VALUES (?, 'tvdb', '7')", (show,))

    def allow(self, *shares):
        entrance = Access(self.state)
        token = entrance.set_up(entrance.invite(), "a made-up passphrase 12")
        for share in shares or sharing.KNOWN:
            sharing.Sharing(entrance).choose(token, share.id, True)

    def get(self, permissions, share, path, query, accept):
        with permissions.sending(share):
            self.asked.append(share.recipient)
            if self.broken:
                raise self.broken
            if share == sharing.ANN:
                return b"<ann/>"
            if "P1985" in query["query"]:
                rows = [{"w": {"value": "http://www.wikidata.org/entity/Q7"}}]
            else:
                rows = [{"l": {"value": name}} for name in self.answers["7"]]
            return json.dumps({"results": {"bindings": rows}}).encode()

    def run_tool(self, *more, out=None):
        real = lookup.look_up
        with mock.patch.object(lookup, "look_up", lambda s, p, **o: real(s, p, self.get, sleep=lambda _: None, **o)):
            return super().run_tool(*more, out=out)

    def text(self, folder=None):
        return next((folder or self.out).rglob("*Lanterns*E01*.ass")).read_text("utf-8")

    def test_a_name_is_corrected_and_the_first_hearing_is_not_repeated(self):
        self.translated("Orrin and Vess")
        self.allow()
        self.assertEqual(self.run_tool("--limit", 1)[0], 0)
        plain, heard, other = self.text(), self.listener.heard, self.top / "with names"
        self.assertEqual((self.asked, self.sent), ([], []))  # nothing without the option
        code, said, _ = self.run_tool("--limit", 1, "--names", out=other)
        self.assertEqual((code, said[1]), (0, "Names: 1 of 1 shows have some"))
        self.assertRegex(said[2], r"^1: done, .*, 2 names sent, 1 corrected$")
        self.assertEqual((self.sent, self.named.heard, self.listener.heard), ([["Orrin", "Vess"]], 1, heard))
        self.assertEqual((plain.count("Orrin"), self.text(other).count("Orrin")), (0, 1))
        self.assertEqual(self.text(), plain)
        asked = len(self.asked)
        self.run_tool("--names", out=self.top / "third")
        self.assertEqual(len(self.asked), asked)  # the answer is kept, and the other show has no number

    def test_only_the_shows_of_this_run_are_asked_for(self):
        self.translated("Orrin")
        self.allow()
        with Store(self.state) as store:
            other = next(f.show for f in library.files(store) if f.path == str(self.videos[2]))
            store.db.execute("INSERT INTO show_id (show, provider, value) VALUES (?, 'tvdb', '8')", (other,))
        self.run_tool("--limit", 1, "--names")
        with mock.patch.object(library, "SETTLED", 0.0), Store(self.state) as store:
            self.assertEqual({s.show: s.answer for s in lookup.states(store)}[other], "open")

    def test_a_word_that_another_episode_writes_small_is_not_sent(self):
        self.translated("Orrin and Hope")
        self.allow()
        self.run_tool("--limit", 1, "--names")
        self.assertEqual(sorted(self.sent[0]), ["Hope", "Orrin"])
        made.episode(self.videos[1], text=made.styled(("Default", 0, 1, "I hope so, Vess")), picture="orange")
        with mock.patch.object(library, "SETTLED", 0.0), Store(self.state) as store:
            library.sweep(store)
            list(library.look_all(store, lambda *_: [made.Word(" " + w, a, b, 0.9) for a, b, w in made.DUB]))
        self.run_tool("--limit", 1, "--names", out=self.top / "again")
        self.assertEqual(self.sent[1], ["Orrin"])

    def test_captions_of_the_dub_never_choose_a_name(self):
        """The second video of the other show has them, and it is no neighbour."""
        with Store(self.state) as store:
            show = {f.path: f.show for f in library.files(store)}[str(self.videos[2])]
            store.db.execute("INSERT INTO show_id (show, provider, value) VALUES (?, 'tvdb', '7')", (show,))
        self.allow()
        with mock.patch.object(tool, "_lines", side_effect=AssertionError) as read:
            code, said, _ = self.run_tool("--names")
        self.assertEqual((code, read.call_count, self.sent), (0, 0, []))
        self.assertEqual(said[1], "Names: 1 of 2 shows have some, 1 have no public number")
        self.assertEqual(self.subtitles(), self.videos[:3])
        with mock.patch.object(library, "SETTLED", 0.0), Store(self.state) as store:
            library.choose(store, "on", "owner", show=show)  # now it gets a subtitle too, and still is no neighbour
        with mock.patch.object(tool, "_lines", return_value=[]) as read:
            code, said, _ = self.run_tool("--names", out=self.top / "chosen")
        self.assertEqual((code, said[0].split(",")[0]), (0, "4 videos are ready"))
        self.assertEqual([call.args for call in read.call_args_list], [(str(self.videos[2]),)])

    def test_without_a_permission_nothing_is_sent_or_heard(self):
        self.translated("Orrin")
        for allowed in ((), (sharing.ANN,)):
            if allowed:
                self.allow(*allowed)
            code, _, err = self.run_tool("--limit", 1, "--names")
            self.assertEqual(code, 1)
            self.assertIn("Stopped: looking up names has to be allowed first", err)
            self.assertEqual((self.asked, self.listener.heard, self.subtitles()), ([], 0, []))
            self.assertEqual((self.state / "access.db").exists(), bool(allowed))

    def test_a_service_that_does_not_answer_stops_no_work_and_is_said(self):
        self.translated("Orrin")
        self.allow()
        self.broken = online.Unanswered("made up")
        code, said, _ = self.run_tool("--limit", 1, "--names")
        self.assertEqual((code, said[1]), (0, "Names: 0 of 1 shows have some, 1 could not be asked for"))
        self.assertIn("did not answer", said[2])
        self.assertRegex(said[3], "^1: done, ")
        self.assertNotIn("names sent", said[3])

    def test_a_second_hearing_that_fails_leaves_no_subtitle(self):
        self.translated("Orrin")
        self.allow()
        self.named = made.Named(broken=True)
        self.assertRegex(self.run_tool("--limit", 1, "--names")[1][2], "^1: RuntimeError")
        self.assertEqual(self.subtitles(), [])
        self.named = made.Named()
        self.assertRegex(self.run_tool("--limit", 1, "--names")[1][2], "^1: done")

    def test_a_neighbour_that_cannot_be_read_stops_nothing(self):
        (self.top / "broken.mkv").write_bytes(b"no video")
        self.assertEqual(tool._lines(str(self.top / "broken.mkv")), [])

    def test_only_english_text_of_nobody_that_generates_subtitles_is_a_translation(self):
        streams = [
            {"codec_name": codec, "tags": {"language": language, "title": title}}
            for codec, language, title in (
                ("ass", "eng", "Full"), ("ass", "jpn", ""), ("ass", "eng", "Captionarr"), ("subrip", "en", ""),
                ("hdmv_pgs_subtitle", "eng", ""),
            )
        ] + [{"codec_name": "ass"}]  # fmt: skip
        with (
            mock.patch.object(captions, "_streams", return_value=streams),
            mock.patch.object(captions, "_texts", side_effect=lambda _, wanted: {n: str(n) for n in wanted}),
        ):
            self.assertEqual(captions.english("made up.mkv"), ("0", "3"))


if __name__ == "__main__":
    unittest.main()
