"""C44, a first part: the command that makes the subtitles of a few videos of a library. Everything is made up."""

import contextlib
import functools
import io
import json
import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

from captionarr import access, captions, glossary, library, lookup, online, remote, rewrite, sharing, shownames
from captionarr.store import Store
from tests import test_demonstrate_episode as made
from tests import test_lookup as answers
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
        self.listener = made.Listener()
        self.writer = None  # what repairs the lines
        chosen = mock.patch.object(rewrite, "chosen", lambda _: self.writer)
        chosen.start()
        self.addCleanup(chosen.stop)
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
            mock.patch.object(tool, "Whisper", self.recogniser), mock.patch.object(library, "SETTLED", 0.0),
            contextlib.redirect_stdout(said), contextlib.redirect_stderr(err),
        ):  # fmt: skip
            code = tool.main([str(self.state), str(out or self.out), "--model", "made up", *map(str, more)])
        for private in (made.SECRET, "Lanterns", "Vacant", str(self.top)):
            self.assertNotIn(private, said.getvalue() + err.getvalue())
        return code, said.getvalue().splitlines(), err.getvalue()

    def recogniser(self, _, names=()):
        self.assertEqual(names, ())
        return self.listener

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

    def test_every_line_is_repaired_once(self):
        asked = []

        def get(_, share, path, query, accept, **how):
            text = query["messages"][0]["content"]
            asked.append(text)
            rows = [line.split(" | ", 1) for line in text.split("LINES (", 1)[1].splitlines() if " | " in line]
            rows = [{"i": int(n), "line": line.replace(made.SECRET, "Orrin")} for n, line in rows if n.isdigit()]
            said = {"choices": [{"message": {"content": json.dumps(rows)}}], "usage": {"cost": 0.0001}}
            return json.dumps(said).encode()

        self.writer = rewrite.Writer(mock.Mock(), "made-up-key")
        with mock.patch.object(online, "get", get), mock.patch.object(rewrite, "SHORT", 0.1):
            code, said, _ = self.run_tool("--limit", 1)
            self.assertEqual((code, said[1]), (0, "The repair of the lines costs about 0.00 dollars at OpenRouter"))
            self.assertRegex(said[2], r"^1: done, .*, \d+ lines repaired for 0\.000\d dollars")
            text = next(self.out.rglob("*.ass")).read_text("utf-8")
            self.assertEqual((text.count("Orrin"), text.count(made.SECRET)), (len(made.DUB), 0))
            before = len(asked)
            self.assertEqual(self.run_tool("--each", 1)[0], 0)  # the other show, and nothing of the first
            self.assertTrue(asked[before:] and not set(asked[:before]) - set(asked))
            next(self.out.rglob("*Lanterns*.ass")).unlink()
            before = len(asked)
            self.assertEqual(self.run_tool("--each", 1)[0], 0)
            self.assertEqual(len(asked), before)

    def test_without_the_repair_nothing_is_made(self):
        for reason in rewrite.Stopped.WHY:
            self.writer = mock.Mock(decide=mock.Mock(side_effect=rewrite.Stopped(reason)))
            code, said, _ = self.run_tool()
            self.assertEqual((code, len(said), said[-1]), (1, 4, "Stopped: " + rewrite.Stopped.WHY[reason]))
            self.assertEqual(self.subtitles(), [])
        with mock.patch.object(rewrite, "chosen", side_effect=rewrite.Stopped("repair_key")):
            code, said, error = self.run_tool()
        self.assertEqual((code, said, error), (1, [], "Stopped: the key for OpenRouter is missing or not valid\n"))
        self.assertEqual(self.listener.heard, 1)  # what was heard is kept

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


class Correcting(Case):
    """C31: the names of a show, from the lookup to the subtitle. No test leaves the computer."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for name, picture, line in (
            ("translated", "green", "Orrin-san, wait!"), ("translated too", "gray", "Orrin-san, wait!"),
            ("ordinary", "purple", "We orrin all day."),
        ):  # fmt: skip
            text = made.styled(("Default", 5, 6, line))
            made.episode(cls.made / f"{name}.mkv", text=text, picture=picture)

    def setUp(self):
        super().setUp()
        self.token, self.asked, self.given, self.away, self.named = None, [], [], False, made.Named()
        self.show = "Sable Harbor [tvdbid-100]"
        self.put(self.show, 1, "translated")
        self.look()

    def look(self):
        with mock.patch.object(library, "SETTLED", 0.0), Store(self.state) as store:
            words = [made.Word(" " + w, a, b, 0.9) for a, b, w in made.DUB]
            library.sweep(store)
            list(library.look_all(store, lambda *_: words))

    def allow(self, yes=True, shares=(sharing.WIKIDATA, sharing.ANN)):
        with mock.patch.object(access, "COST", (2**4, 8, 1)):
            door = access.Access(self.state)
            self.token = self.token or door.set_up(door.invite(), "a made-up password")
            for share in shares:
                sharing.Sharing(door).choose(self.token, share.id, yes)

    def recogniser(self, _, names=()):
        if not names:
            return self.listener
        self.given.append(list(names))
        return self.named

    def answer(self, permissions, share, path, query, accept, post=False):
        with permissions.sending(share):
            self.asked.append(share.recipient)
            if self.away:
                raise online.Unanswered("made up")
            if share == sharing.ANN:
                return answers.ann(answers.cast("11", ("EN", "Orrin Vale"), ("EN", "Quillon")))
            return answers.items(("Q7", "11")) if "P1985" in query["query"] else answers.table({"l": "Vess"})

    def run_tool(self, *more, out=None):
        ask = functools.partial(lookup.look_up, get=self.answer, sleep=lambda _: None)
        with mock.patch.object(lookup, "look_up", ask), mock.patch.object(lookup, "PACE", 0.0):
            return super().run_tool(*more, out=out)

    def texts(self):
        return [p.read_text("utf-8") for p in sorted(self.out.rglob("*.ass")) if self.show in str(p)]

    def test_lookup_names_are_for_review_only(self):
        self.allow()
        code, said, _ = self.run_tool()
        self.assertEqual((code, len(said)), (0, 6))
        self.assertEqual((self.given, self.named.heard), ([], 0))
        self.assertEqual(said[1], "1 of 3 shows have names to review, 2 have no public number")
        self.assertFalse(any("names given" in line for line in said))
        (text,) = self.texts()
        self.assertEqual((text.count("Orrin"), text.count(made.SECRET)), (0, len(made.DUB)))
        self.assertNotIn("Orrin", "".join(said))
        with Store(self.state) as store:
            show = next(f.show for f in library.files(store) if self.show in f.path)
            self.assertIn("Orrin Vale", [n.text for n in lookup.names(store, show)])

    def test_lookup_names_are_not_passed_to_line_repair(self):
        self.allow()
        self.writer = mock.Mock()
        self.writer.decide.return_value = []
        self.assertEqual(self.run_tool()[0], 0)
        self.assertTrue(self.writer.decide.called)
        for call in self.writer.decide.call_args_list:
            self.assertEqual(call.args[3], [])
        self.assertEqual(self.given, [])

    def personal(self):
        store, show = self.found("Orrin")
        shownames.say(store, show, "Orrin", "is", "Orrin", 0)

    def test_a_name_that_another_episode_has_as_a_word_is_not_sent(self):
        self.personal()
        self.allow()
        self.put(self.show, 2, "ordinary")
        self.look()
        with mock.patch.object(tool, "_lines", wraps=tool._lines) as read:
            self.assertEqual(self.run_tool()[0], 0)
        self.assertEqual((self.given, [t.count("Orrin") for t in self.texts()]), ([], [0, 0]))
        self.assertEqual(read.call_count, 2)  # each file once, and those of shows without names never

    def test_a_file_beside_another_episode_tells_its_words_too(self):
        self.personal()
        self.allow()
        made.episode(self.made / "without.mkv", picture="pink")
        self.put(self.show, 2, "without")
        other = next(p for p in self.anime.rglob("*.mkv") if self.show in str(p) and "02" in p.stem)
        other.with_suffix(".eng.ass").write_text(made.styled(("Default", 5, 6, "We orrin all day.")), "utf-8")
        self.look()
        self.assertEqual(self.run_tool()[0], 0)
        self.assertEqual((self.given, [t.count("Orrin") for t in self.texts()]), ([], [0, 0]))
        with Store(self.state) as store:
            self.assertIn("We orrin all day.", tool._lines(store, str(other)))
            shutil.copyfile(self.made / "translated.mkv", other)  # now somebody speaks inside
            self.assertNotIn("We orrin all day.", tool._lines(store, str(other)))

    def test_another_episode_that_cannot_be_read_changes_nothing(self):
        self.personal()
        self.allow()
        self.put(self.show, 2, "ordinary")
        self.look()
        with mock.patch.object(captions, "english", side_effect=captions.Unusable("unreadable", "made up")):
            self.assertEqual(self.run_tool("--limit", 4)[0], 0)
        self.assertEqual(self.given[0], ["Orrin"])

    def test_without_a_permission_nothing_is_asked_or_heard_again(self):
        for name, there in (("no administrator", False), ("nothing allowed", True)):
            with self.subTest(name):
                self.out = self.top / name
                if there:
                    self.allow(yes=False)
                code, said, _ = self.run_tool()
                self.assertEqual((code, len(said), self.asked, self.given), (0, 5, [], []))
                self.assertEqual((self.state / "access.db").exists(), there)
                self.assertEqual([t.count("Orrin") for t in self.texts()], [0])

    def test_only_the_second_service_allowed_finds_nothing_and_says_why(self):
        self.allow(shares=(sharing.ANN,))
        code, said, _ = self.run_tool()
        self.assertEqual((code, self.asked, self.given), (0, [], []))
        self.assertIn("Neither Wikidata nor AniList is allowed", said[2])

    def test_a_permission_that_is_taken_back_stops_lookup_even_with_cached_names(self):
        self.allow()
        self.run_tool()
        self.allow(yes=False)
        self.put(self.show, 2, "translated too")
        self.look()
        asked = len(self.asked)
        self.assertEqual(self.run_tool()[1][0], "5 videos are ready, 4 have their subtitle, 1 are made now")
        self.assertEqual((len(self.asked), len(self.given)), (asked, 0))
        self.assertEqual([t.count("Orrin") for t in self.texts()], [0, 0])

    def test_only_the_shows_of_this_run_are_asked_for(self):
        self.allow()
        self.put("Another Harbor [tvdbid-200]", 1, "translated too")
        self.look()
        self.run_tool("--limit", 1)
        with Store(self.state) as store:
            rows = store.db.execute("SELECT DISTINCT show FROM asked").fetchall()
            made_now = [f.show for f in library.files(store) if "Another" in f.path]
        self.assertEqual([r["show"] for r in rows], made_now)

    def test_every_reason_of_the_lookup_has_words(self):
        for answer, words in tool.NAMELESS.items():
            said, states = [], [lookup.State(1, answer), lookup.State(2, "found"), lookup.State(3, "unknown")]
            with (
                mock.patch.object(lookup, "look_up", return_value=[]),
                mock.patch.object(lookup, "due", return_value={}),
                mock.patch.object(lookup, "states", return_value=states),
                mock.patch.object(tool, "_terms", side_effect=lambda _, show, __: ("Orrin",) if show == 2 else ()),
            ):
                tool._look_up(None, mock.MagicMock(), {1, 2}, said.append)
            self.assertEqual(said, [f"1 of 2 shows have names to review, 1 {words}"])

    def test_a_service_that_does_not_answer_stops_no_subtitle(self):
        self.allow()
        self.away = True
        code, said, _ = self.run_tool()
        self.assertEqual((code, said[1]), (0, f"0 of 3 shows have names to review, 1 {tool.NAMELESS['open']}, 2 have no public number"))
        self.assertIn("does not answer now", said[2])
        self.assertEqual((self.given, [t.count("Orrin") for t in self.texts()]), ([], [0]))

    def test_a_second_hearing_that_fails_leaves_no_subtitle_and_is_repeated(self):
        self.personal()
        self.allow()
        self.named = made.Named(broken=True)
        self.assertEqual((self.run_tool()[0], self.texts()), (0, []))
        self.named, heard = made.Named(), self.listener.heard
        self.assertEqual(self.run_tool()[0], 0)
        self.assertEqual((self.listener.heard, [t.count("Orrin") for t in self.texts()]), (heard, [1]))

    def test_a_personal_spelling_stands_above_the_lookup(self):
        with Store(self.state) as store:
            show = next(f.show for f in library.files(store) if self.show in f.path)
            here = glossary.Scope(series=str(show))
            glossary.choose(store, glossary.Choice("Orryn", here, name="Orrin Vale"))
            store.db.execute("INSERT INTO show_name (show, service, entry, text, created) VALUES (?, 'ann', '11', ?, 1)",
                             (show, "Orrin Vale"))  # fmt: skip
            found = {t.text: t.source for t in tool._terms(store, show, True)}
            self.assertEqual((found, tool._terms(store, None, True)), ({"Orryn": "personal"}, ()))
            store.db.execute("INSERT INTO show_name (show, service, entry, text, created) VALUES (?, 'ann', '11', 'Vess', 1)", (show,))
            self.assertEqual({t.text for t in tool._terms(store, show, True)}, {"Orryn", "Vess"})
            self.assertEqual([t.text for t in tool._terms(store, show, False)], ["Orryn"])  # what was looked up is not used

    def found(self, *names):
        """What a lookup found before. Gives the store and the show."""
        store = self.enterContext(Store(self.state))
        show = next(f.show for f in library.files(store) if self.show in f.path)
        sql = "INSERT INTO show_name (show, service, entry, text, created) VALUES (?, 'ann', '11', ?, 1)"
        store.db.executemany(sql, [(show, name) for name in names])
        return store, show

    def test_a_name_that_a_person_corrected_is_used_without_the_permission(self):
        store, show = self.found("Orrin", "Quillon")
        shownames.say(store, show, "Orrin", "is", "Orryn", 0)  # and the translation has the found one
        code, said, _ = self.run_tool()
        self.assertEqual((code, self.asked, self.given), (0, [], [["Orryn"]]))
        self.assertNotIn("Orr", "".join(said))

    def test_a_name_that_is_left_out_is_not_given(self):
        self.allow()
        store, show = self.found("Orrin Vale")
        shownames.say(store, show, "Orrin Vale", "out", None, 0)
        self.assertEqual((self.run_tool()[0], self.given), (0, []))
        self.assertIn("Orrin Vale", [n.text for n in lookup.names(store, show)])  # it was found again
        self.assertEqual([t.count("Orrin") for t in self.texts()], [0])


if __name__ == "__main__":
    unittest.main()
