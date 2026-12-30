"""M2's exit test: one made-up episode from import to playback, again, and after another cut took its place.

    python3 -m unittest -v tests.test_demonstrate_episode

Tones stand for words, and a stand-in for the speech model names them. Everything else is the real thing."""

import array
import contextlib
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import tempfile
import unittest
from unittest import mock

from captionarr import captions, exports, glossary, jobs, publish, recognition, render, speech
from captionarr.recognition import Request, Word
from captionarr.store import Store
from tests.fixtures.episodes import generate
from tools import demonstrate_episode as tool

SECRET = "zyphquorl"
SECONDS, RATE = 60, 16000


def script(word, count=128, late=1.0):
    """Sentences of eight words, each as long as a tone."""
    out, at = [], late
    for n in range(count):
        out.append((round(at, 2), round(at + 0.2, 2), f"{word}{n}" + ("." if n % 8 == 7 else "")))
        at += 0.35 + (0.55 if n % 8 == 7 else 0)
    return out


DUB, OTHER = script(SECRET), script("another", late=1.6)
# Worded in another way, but some words are the same at the same moment, as names are
MEANT = [mine if n % 4 == 1 else other for n, (mine, other) in enumerate(zip(DUB, script("meaning"), strict=True))]


def lines(words):
    return [[part[0][0], part[-1][1], "", " ".join(w[2] for w in part)] for part in
            (words[n : n + 8] for n in range(0, len(words), 8))]  # fmt: skip


def styled(*rows, dialogue=True):
    """A translated track with styles: dialogue all through it, and rows of a style, two times and a text."""
    rows = [("Default", a, b, text) for a, b, _, text in lines(MEANT) if dialogue] + list(rows)
    return render.HEADER + "".join(
        f"Dialogue: 0,{render._clock(round(a * 100))},{render._clock(round(b * 100))},{style},,0,0,0,,{text}\n"
        for style, a, b, text in rows
    )


def episode(path, words=DUB, text=None, picture="navy", fps=24, language="eng", japanese=None):
    with tempfile.TemporaryDirectory() as folder:
        work = pathlib.Path(folder)
        generate._write_audio(work / "dub.wav", words, 2, RATE, SECONDS)
        args = ["-f", "lavfi", "-i", f"color=c={picture}:s=320x180:r={fps}:d={SECONDS}", "-i", work / "dub.wav"]
        maps = ["-map", "0:v", "-map", "1:a", "-metadata:s:a:0", "language=eng"]
        if japanese:
            generate._write_audio(work / "japanese.wav", japanese, 2, RATE, SECONDS)
            args += ["-i", work / "japanese.wav"]
            maps += ["-map", "2:a", "-metadata:s:a:1", "language=jpn"]
        elif text:
            (work / "text.ass").write_text(text if isinstance(text, str) else generate.ass(lines(text)), "utf-8")
            args += ["-i", work / "text.ass"]
            maps += ["-map", "2:s", "-metadata:s:s:0", f"language={language}", "-metadata:s:s:0", f"title={SECRET}"]
        made = work / "made.mkv"
        generate._run("ffmpeg", "-v", "error", "-nostdin", *args, *maps, "-c:v", "ffv1", "-c:a", "flac", made)
        shutil.copyfile(made, path)


class Killed(BaseException):
    """Stops the program at once, as far as it can tell."""


class Listener:
    """Names the tones in order. ``broken`` stops it, like a model that runs out of memory."""

    def __init__(self, words=DUB, broken=False):
        self.words, self.broken, self.heard = words, broken, 0

    def request(self):
        return Request("tones 1", "made-up", "1", "en", f"Names: {SECRET}", {}, {"beam": 5})

    def hear(self, samples):
        if self.broken:
            raise RuntimeError(f"private: {SECRET}")
        self.heard += 1
        values, step, found, start = array.array("h", samples), speech.RATE // 100, [], None
        for n, on in enumerate([*(max(map(abs, values[k : k + step])) > 1000 for k in range(0, len(values), step)), 0]):
            if on and start is None:
                start = n
            elif not on and start is not None:
                found.append((start / 100, n / 100))
                start = None
        assert len(found) == len(self.words), len(found)
        return [Word(" " + w[2], a, b, 0.9) for (a, b), w in zip(found, self.words, strict=True)]


class Named(Listener):
    """The same tones, heard with a name. One word is another one. At other places there is a word more, two others, or one less."""

    def __init__(self, broken=False):
        words = [list(w) for w in DUB]
        words[3][2], words[12][2] = "Orrin", "Orrin never"
        words[20][2], words[21][2] = "indeed", "Orrin"
        words[29][2], words[30][2] = "", "Orrin"
        super().__init__(words, broken)

    def request(self):
        return Request("tones 1", "made-up", "1", "en", "Orrin, Vess", {}, {"beam": 5, "prompt_as": "hotwords"})

    def hear(self, samples):
        out = []
        for word in super().hear(samples):
            parts, long = word.text.split(), word.end - word.start
            for n, part in enumerate(parts):
                times = (word.start + long * k / len(parts) for k in (n, n + 1))
                out.append(Word(" " + part, *times, word.confidence))
        return out


class Demonstration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.made = pathlib.Path(folder.name)
        episode(cls.made / "plain.mkv")
        episode(cls.made / "translated.mkv", text=MEANT)
        plain = cls.made / "plain.mkv"
        generate._run("ffmpeg", "-v", "error", "-nostdin", "-itsoffset", "1", "-i", plain, "-i", plain, "-map", "0:v",
                      "-map", "1:a", "-c", "copy", cls.made / "late-picture.mkv")  # fmt: skip
        episode(cls.made / "japanese.mkv", japanese=DUB[:8])  # a tone has its pitch by its place
        episode(cls.made / "captioned.mkv", text=DUB)
        cls.first = lines(DUB)[0]
        song = " ".join(w[2] for w in DUB[8:16])  # is sung in the dub too, so the dialogue has it
        rows = [
            ("Signs", 0, 4, f"Bakery {SECRET}"), ("Signs", cls.first[0], 3, r"{\pos(9,9)}Open"),
            ("ED", 2, 5, "A river"),
            ("OP", *lines(DUB)[1][:2], song), ("Default", 20, 22, r"{\an8}Perhaps"),
            ("Default", 5, 6, "Nobody marked me"),
        ]  # fmt: skip
        episode(cls.made / "signs.mkv", text=styled(*rows))
        episode(cls.made / "more-signs.mkv", text=styled(*rows, ("Signs", 30, 33, "Station")))
        episode(cls.made / "unknown.mkv", text=styled(*rows), language="und")
        episode(cls.made / "cut.mkv", OTHER, picture="maroon")
        signs = [("Signs", n, n + 0.9, f"Orrin Street {n}") for n in range(1, 55)]
        episode(cls.made / "only-signs.mkv", text=styled(*signs, dialogue=False))
        half = [("Default", a, b, text) for a, b, _, text in lines(script("meaning"))[:8]]
        episode(cls.made / "half.mkv", text=styled(*half, dialogue=False))
        parts = [script("meaning")[n : n + 4] for n in range(0, 128, 4)]
        parts = [(w[0][0], w[-1][1], " ".join(x[2] for x in w)) for w in parts]
        episode(cls.made / "elsewhere.mkv", text=styled(*(("Default", *part) for part in parts), dialogue=False))
        episode(cls.made / "names.mkv", text=styled(("Default", 5, 6, "Orrin-san, wait!"), ("Signs", 1, 2, "Vess Inn")))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.folder = self.root / "demo"
        self.listener, self.steps = Listener(), []

    def go(self, name="plain", listener=None, videos=False, **changes):
        """One run of the tool on a copy, with what it printed kept for the test on private text."""
        self.steps, sample = [], pathlib.Path(tool._copy(self.made / f"{name}.mkv", self.folder))
        self.video, self.subtitle = sample, sample.with_suffix(".eng.ass")
        self.embedded = self.folder / "with-subtitles" / "episode.eng.mkv"

        def trace(step, **found):
            self.steps.append((step, json.loads(json.dumps(found))))

        with Store(self.folder / "state") as store:
            result = tool.run(store, sample, listener or self.listener, trace,
                              videos=self.embedded.parent if videos else None, **changes)  # fmt: skip
        self.assertNotIn(SECRET, repr(self.steps))
        self.assertNotIn(str(self.root), repr(self.steps))
        return result

    def of(self, step):
        return [found for name, found in self.steps if name == step]

    def installed(self):
        return [(found["current"], found["reason"]) for found in self.of("installed")]

    def work(self, output="subtitle"):
        return [p["work"] for p in self.of("plan") if p["output"] == output]

    def test_an_episode_without_a_translation_from_import_to_playback(self):
        before = (self.made / "plain.mkv").read_bytes()
        self.assertEqual(self.go(videos=True), "done")
        self.assertEqual(self.work(), ["decode", "correct", "render", "skip"])
        self.assertEqual(self.work("video"), ["correct", "render", "skip"])  # the speech is there already
        self.assertEqual(self.of("playback"), [{"drawn": True, "clean_before": True}])
        self.assertEqual(self.installed(), [(True, "current")] * 2)
        self.assertEqual(self.listener.heard, 1)
        text = self.subtitle.read_text("utf-8")
        self.assertEqual(text.count(SECRET), len(DUB))
        inside = generate._run("ffmpeg", "-v", "error", "-i", self.embedded, "-map", "0:s:0", "-f", "ass", "-")
        self.assertEqual(inside.decode().count(SECRET), len(DUB))
        self.assertEqual((self.made / "plain.mkv").read_bytes(), before)
        self.assertEqual(self.video.read_bytes(), before)

    def test_words_that_the_japanese_sound_has_too_go(self):
        self.assertEqual(self.go("japanese"), "done")
        self.assertEqual(self.of("voice"), [{"compared": True, "words": 8}])
        text = self.subtitle.read_text("utf-8")
        self.assertEqual([n for n in range(128) if not re.search(rf"{SECRET}{n}\b", text)], list(range(8)))
        self.assertEqual(self.go("japanese"), "done")
        self.assertEqual((self.work(), self.of("voice")), (["skip"], []))  # and nothing is compared again
        self.assertEqual(self.go("plain"), "done")
        self.assertEqual(self.of("voice"), [{"compared": False, "words": 0}])

    def test_unsure_words_go_where_the_translation_is_silent(self):
        writer = mock.Mock()
        writer.decide.return_value = []
        self.assertEqual(self.go("half", writer=writer), "done")  # a translation with eight lines says nothing
        self.assertEqual(self.subtitle.read_text("utf-8").count(SECRET), len(DUB))
        rules = {"ENOUGH": 1, "UNSURE": 0.95}
        with mock.patch.multiple(tool.render, **rules):
            self.assertEqual(self.go("half", writer=writer), "done")
            self.assertEqual(self.work(), ["render", "skip"])  # neither heard nor repaired again
            gone = len(DUB) // 2 - 4  # the first subtitle after the last line begins less than a second after it
            self.assertEqual(self.of("check")[0]["left_out"], gone)
            self.assertEqual(self.subtitle.read_text("utf-8").count(SECRET), len(DUB) - gone)
            self.assertEqual(self.go("half", writer=writer), "done")
            self.assertEqual(self.work(), ["skip"])
        self.assertEqual((self.listener.heard, writer.decide.call_count), (2, 1))  # once to compare the translation

    def test_a_translation_changes_nothing_and_captions_of_the_dub_are_respected(self):
        self.assertEqual(self.go("translated"), "done")
        self.assertEqual(self.of("captions"), [{"verdicts": ["different"], "result": "process", "reason": "no_captions"}])
        with_translation = self.subtitle.read_bytes()
        self.folder = self.root / "plain"
        self.assertEqual(self.go(), "done")
        self.assertEqual(self.subtitle.read_bytes(), with_translation)
        self.folder = self.root / "captioned"
        self.assertEqual(self.go("captioned"), "official_captions")
        self.assertFalse(self.subtitle.exists())

    def top(self, text=None):
        text = self.subtitle.read_text("utf-8") if text is None else text
        return [x.split(",,")[-1] for x in text.splitlines() if x.startswith("Dialogue: 1,")]

    def test_signs_are_off_unless_somebody_asks(self):
        self.assertEqual(self.go("signs"), "done")
        off = self.subtitle.read_bytes()
        self.assertEqual((self.top(), self.of("signs"), self.of("top")), ([], [], []))
        self.folder = self.root / "plain"
        self.assertEqual(self.go(), "done")
        self.assertEqual(self.subtitle.read_bytes(), off)

    def test_signs_from_import_to_playback_and_away_again(self):
        self.assertEqual(self.go("signs", videos=True), "done")
        off = self.subtitle.read_bytes()
        quiet = {"listener": Listener(broken=True), "videos": True}
        with mock.patch.object(speech, "_decode", side_effect=AssertionError):
            self.assertEqual(self.go("signs", signs_too=True, **quiet), "done")
            self.assertEqual((self.work(), self.work("video")), (["render", "skip"], ["render", "skip"]))
            (trace,) = self.of("signs")
            self.assertRegex(trace.pop("read"), r"^\+top-\d+-[0-9a-f]{16}$")  # a digest, no text
            self.assertEqual(trace, {
                "tracks": 1, "chosen": 0, "signs": 2, "lyrics": 2, "not_taken": {"doubtful": 1},
                "as_dialogue": len(lines(DUB)) + 1})  # fmt: skip
            found = {"shown": 3, "left_out_in_the_dialogue": 1, "moved_another_line": 2}
            self.assertEqual(self.of("top"), [found, found])
            self.assertEqual(self.of("playback"), [{"drawn": True, "signs_drawn": True, "clean_before": None}])
            self.assertEqual(self.of("dialogue"), [{
                "lines": off.count(b"Dialogue: 0"), "same": True,
                "file": hashlib.sha256(self.subtitle.read_bytes()).hexdigest()}])  # fmt: skip
            self.assertEqual(self.top(), [f"Bakery {SECRET}", "Open", "A river"])
            on = self.subtitle.read_bytes()
            self.assertEqual([x for x in on.splitlines() if x.startswith(b"Dialogue: 0")],
                             [x for x in off.splitlines() if x.startswith(b"Dialogue: 0")])  # fmt: skip
            inside = generate._run("ffmpeg", "-v", "error", "-i", self.embedded, "-map", "0:s:1", "-f", "ass", "-")
            self.assertEqual(self.top(inside.decode()), self.top())
            # The same again does nothing, a lost file comes back, and without the option the signs go.
            self.assertEqual(self.go("signs", signs_too=True, **quiet), "done")
            self.assertEqual((self.work(), self.work("video"), self.of("top")), (["skip"], ["skip"], []))
            self.subtitle.unlink()
            self.assertEqual(self.go("signs", signs_too=True, **quiet), "done")
            self.assertEqual((self.work(), self.subtitle.read_bytes()), (["restore", "skip"], on))
            self.assertEqual(self.go("signs", **quiet), "done")
        self.assertEqual((self.work(), self.subtitle.read_bytes()), (["render", "skip"], off))

    def test_other_signs_in_the_same_episode_are_rendered_without_listening(self):
        self.assertEqual(self.go("signs", signs_too=True), "done")
        self.assertEqual(self.go("more-signs", Listener(broken=True), signs_too=True), "done")
        self.assertEqual((self.work(), "Station" in self.top()), (["render", "skip"], True))

    def test_without_marks_or_a_known_language_nothing_changes(self):
        for name, seen in (("translated", (1, 0)), ("unknown", (0, None)), ("plain", (0, None))):
            with self.subTest(name):
                self.folder = self.root / name
                self.assertEqual(self.go(name), "done")
                before = self.subtitle.read_bytes()
                self.assertEqual(self.go(name, Listener(broken=True), signs_too=True), "done")
                self.assertEqual((self.work(), self.subtitle.read_bytes()), (["skip"], before))
                (found,) = self.of("signs")
                self.assertEqual((found["tracks"], found["chosen"], found["signs"]), (*seen, 0))

    def test_only_a_translation_inside_the_video_is_used(self):
        for place, result, count in (("inside", "different", 1), ("inside", "same", 0), ("beside", "different", 0)):
            seen = captions.Verdict(captions.Track(place, 0, ((0.0, "word"),)), result, "words")
            self.assertEqual(len(captions.translated(self.made / "signs.mkv", [seen])), count)

    def test_a_track_that_cannot_be_read_again_never_takes_the_signs_away(self):
        self.go("signs", signs_too=True)
        before, texts = self.subtitle.read_bytes(), captions._texts(str(self.video), [0])
        with mock.patch.object(captions, "_texts", side_effect=[texts, {}]):
            self.assertEqual(self.go("signs", signs_too=True), "unreadable")
        self.assertEqual(self.subtitle.read_bytes(), before)

    def test_signs_that_a_player_does_not_draw_are_a_failure(self):
        real = tool._frame

        def blind(video, at, text=None):
            return real(video, at, text and re.sub("Dialogue: 1.*\n", "", text))

        with mock.patch.object(tool, "_frame", side_effect=blind):
            self.assertEqual(self.go("signs", signs_too=True), "not_shown")
        self.assertEqual([(p["drawn"], p["signs_drawn"]) for p in self.of("playback")], [(True, False)])

    def test_names_are_off_unless_somebody_asks(self):
        self.assertEqual(self.go(), "done")
        self.assertEqual(self.of("repair"), [{"decisions": 0, "replaced": 0}])
        self.assertNotIn("Orrin", self.subtitle.read_text("utf-8"))
        before, named = self.subtitle.read_bytes(), Named()
        self.assertEqual(self.go(named=named), "done")  # what is there already is left alone
        self.assertEqual((self.work(), named.heard), (["skip"], 0))
        self.assertEqual(self.subtitle.read_bytes(), before)

    def test_a_second_hearing_corrects_a_name_and_leaves_other_words_open(self):
        named = Named()
        self.assertEqual(self.go(named=named, videos=True), "done")
        self.assertEqual((self.listener.heard, named.heard), (1, 1))  # for both outputs
        self.assertEqual(self.of("repair"), [{"decisions": 4, "replaced": 1}] * 2)
        text = self.subtitle.read_text("utf-8")
        self.assertEqual((text.count("Orrin"), text.count("indeed"), text.count(SECRET)), (1, 0, len(DUB) - 1))
        self.assertEqual([(c["reason"], c["review"]) for c in self.of("check")], [("minor_doubt", 5)] * 2)
        self.assertEqual(self.installed(), [(True, "current")] * 2)
        self.assertEqual(self.go(named=Named(broken=True), videos=True), "done")
        self.assertEqual((self.work(), self.work("video")), (["skip"], ["skip"]))

    def test_a_second_hearing_that_fails_publishes_nothing_and_can_be_repeated(self):
        self.assertEqual(self.go(named=Named(broken=True)), "RuntimeError")
        self.assertFalse(self.subtitle.exists())
        self.assertEqual(self.go(named=Named()), "done")
        self.assertEqual(self.listener.heard, 1)

    def test_a_translation_chooses_the_names_of_the_second_hearing(self):
        given = [("Orrin", "wiki_metadata"), ("Vess", "approved_community"), ("Quillon", "wiki_metadata")]
        named, asked = Named(), []

        def hearing(chosen):
            asked.append(chosen)
            return named

        def terms(*given):
            here = glossary.Scope(series="s")
            return glossary.resolve([glossary.Spelling(t, t, source, here) for t, source in given], [], here)

        self.assertEqual(self.go("names", terms=terms(*given), hearing=hearing), "done")
        self.assertEqual((asked, named.heard), ([["Orrin", "Vess"]], 1))
        self.assertEqual(self.of("names"), [{"translations": 1, "terms": 3, "chosen": 2, "own": 0, "common": 0, "other_lines": 0,
                                             "sources": {"wiki_metadata": 1, "approved_community": 1}}])  # fmt: skip
        self.assertEqual(self.of("repair"), [{"decisions": 4, "replaced": 2}])
        text = self.subtitle.read_text("utf-8")
        # The line at that moment has the name, so a word more is taken there. Elsewhere the lines do not have it.
        self.assertEqual([text.count(w) for w in ("Orrin", "Orrin never", "indeed")], [2, 1, 0])
        # Signs name the character, but without any dialogue they decide nothing beside the name
        self.folder = self.root / "signs only"
        self.assertEqual(self.go("only-signs", terms=terms(*given), hearing=hearing), "done")
        self.assertEqual(self.of("repair"), [{"decisions": 4, "replaced": 1}])
        # Nothing that may be sent, or no translation: no second hearing, and the usual subtitle
        weak = terms(("Orrin", "translation_evidence"), ("Vess", "suggestion"))
        for name, found in (("names", weak), ("names", terms(("Quillon", "wiki_metadata"))), ("plain", terms(*given))):
            with self.subTest(name, terms=len(found)):
                self.folder = self.root / f"{name}{len(found)}"
                self.assertEqual(self.go(name, terms=found, hearing=mock.Mock(side_effect=AssertionError)), "done")
                self.assertEqual([n["chosen"] for n in self.of("names")], [0])
                self.assertEqual(self.of("repair"), [{"decisions": 0, "replaced": 0}])
                self.assertNotIn("Orrin", self.subtitle.read_text("utf-8"))

    def test_a_translation_beside_the_video_does_what_one_inside_does(self):
        here = glossary.Scope(series="s")
        terms = glossary.resolve([glossary.Spelling("Orrin", "Orrin", "wiki_metadata", here)], [], here)
        self.assertEqual(self.go("names", terms=terms, hearing=lambda chosen: Named()), "done")
        inside, text = self.steps, self.subtitle.read_bytes()
        file = styled(("Default", 5, 6, "Orrin-san, wait!"), ("Signs", 1, 2, "Vess Inn"))
        # only-signs has a track inside, but nobody speaks in it. That of half.mkv is a part, and the longer
        # one of elsewhere.mkv has nothing in common with the dub
        for name, video, given in (("eng.ass", "plain", 1), ("eng.ass", "only-signs", 1), ("eng.ass", "half", 1),
                                   ("eng.ass", "elsewhere", 1), ("eng.ass", "unknown", 1), ("eng.dubtitles.ass", "plain", 0),
                                   ("ger.ass", "plain", 0), ("eng.ass", "translated", 0)):  # fmt: skip
            with self.subTest(name, video=video):
                self.folder, asked = self.root / f"{name} {video}", []
                sample = pathlib.Path(tool._copy(self.made / f"{video}.mkv", self.folder))
                sample.with_suffix(f".text.{name}").write_text(file, "utf-8")

                def hearing(chosen, asked=asked):
                    asked.append(chosen)
                    return Named()

                self.assertEqual(self.go(video, terms=terms, hearing=hearing), "done")
                self.assertEqual(asked, [["Orrin"]] * given)
                if given:
                    self.assertEqual(self.subtitle.read_bytes(), text)
                    self.assertEqual(self.of("repair"), [f for step, f in inside if step == "repair"])

    def test_a_file_without_dialogue_does_not_replace_a_track(self):
        placed = styled().replace(",,0,0,0,,", ",,0,0,0,,{\\pos(10,10)}")
        sample = pathlib.Path(tool._copy(self.made / "elsewhere.mkv", self.folder))
        sample.with_suffix(".text.eng.ass").write_text(placed, "utf-8")
        with mock.patch.object(tool.repair, "settle", wraps=tool.repair.settle) as settle:
            here = glossary.Scope(series="s")
            terms = glossary.resolve([glossary.Spelling("Orrin", "Orrin", "wiki_metadata", here)], [], here)
            self.go("elsewhere", terms=terms, hearing=lambda chosen: self.listener)
        self.assertEqual([n["translations"] for n in self.of("names")], [2])
        self.assertEqual(len(settle.call_args_list[0].kwargs["translation"]), 32)

    def test_the_times_of_a_file_beside_count_from_the_picture(self):
        file = styled(("Default", 5, 6, "Orrin-san, wait!"))
        sample = pathlib.Path(tool._copy(self.made / "late-picture.mkv", self.folder))
        sample.with_suffix(".text.eng.ass").write_text(file, "utf-8")
        with mock.patch.object(tool.repair, "settle", wraps=tool.repair.settle) as settle:
            here = glossary.Scope(series="s")
            terms = glossary.resolve([glossary.Spelling("Orrin", "Orrin", "wiki_metadata", here)], [], here)
            self.go("late-picture", terms=terms, hearing=lambda chosen: self.listener)
        lines = settle.call_args_list[0].kwargs["translation"]
        self.assertEqual([round(x.start, 2) for x in lines if "Orrin" in x.text], [5.0])

    def test_a_file_with_only_signs_is_no_translation(self):
        here = glossary.Scope(series="s")
        terms = glossary.resolve([glossary.Spelling("Orrin", "Orrin", "wiki_metadata", here)], [], here)
        sample = pathlib.Path(tool._copy(self.made / "plain.mkv", self.folder))
        sample.with_suffix(".text.eng.ass").write_text(styled(("Default", 5, 6, "Orrin Street"), dialogue=False), "utf-8")
        self.assertEqual(self.go(terms=terms, hearing=mock.Mock(side_effect=AssertionError)), "done")
        self.assertEqual([n["translations"] for n in self.of("names")], [0])

    def test_a_nearly_right_name_in_both_hearings_is_written_as_the_line_has_it(self):
        here = glossary.Scope(series="s")
        terms = glossary.resolve([glossary.Spelling("Orrin", "Orrin", "wiki_metadata", here)], [], here)
        words, named = [list(w) for w in DUB], Named()
        for heard in (words, named.words):  # one at the moment of the line that has the name, and one far from it
            heard[11][2] = heard[90][2] = "Orin"
        self.assertEqual(self.go("names", Listener(words), terms=terms, hearing=lambda chosen: named), "done")
        text = self.subtitle.read_text("utf-8")
        self.assertEqual((text.count("Orin"), text.count("Orrin")), (1, 3))
        self.assertEqual(self.of("repair"), [{"decisions": 6, "replaced": 3}])

    def test_a_known_mishearing_is_listed_for_review_and_changes_nothing(self):
        def terms(source="approved_community"):
            here = glossary.Scope(series="s")
            return glossary.resolve([
                glossary.Spelling("1", "Orrin", source, here, misheard=(DUB[3][2], DUB[4][2])),
                glossary.Spelling("2", "Vess", source, here, misheard=(f"{DUB[50][2]} {DUB[51][2]}",)),
                glossary.Spelling("3", "Tull", source, here, accepted=(DUB[60][2],)),
            ], [], here)  # fmt: skip

        def rows():
            with Store(self.folder / "state") as store:
                return [tuple(row) for row in store.db.execute("SELECT first, last, result FROM decision ORDER BY id")]

        nobody = mock.Mock(side_effect=AssertionError)
        self.assertEqual(self.go(), "done")  # without a translation, so there is no second hearing
        usual, self.folder = self.subtitle.read_bytes(), self.root / "listed"
        self.assertEqual(self.go(terms=terms(), hearing=nobody, videos=True), "done")
        self.assertEqual(self.subtitle.read_bytes(), usual)
        self.assertEqual(self.of("glossary"), [{"heard": 1, "doubts": 3, "listed": 3, "unknown": 0}] * 2)
        self.assertEqual(self.of("repair"), [{"decisions": 3, "replaced": 0}] * 2)
        self.assertEqual([(c["reason"], c["review"]) for c in self.of("check")], [("minor_doubt", 4)] * 2)
        self.assertEqual(rows(), [(3, 3, "no_chooser"), (4, 4, "no_chooser"), (50, 51, "no_chooser")])  # for both
        self.assertEqual(self.go(terms=terms(), hearing=nobody, videos=True), "done")
        self.assertEqual((self.work(), len(rows())), (["skip"], 3))
        # Where a second hearing doubts the same word, its answer holds
        self.folder = self.root / "both"
        self.assertEqual(self.go("names", terms=terms(), hearing=lambda chosen: Named()), "done")
        self.assertEqual(self.of("glossary"), [{"heard": 1, "doubts": 3, "listed": 2, "unknown": 0}])
        self.assertEqual(self.of("repair"), [{"decisions": 6, "replaced": 2}])
        self.assertEqual(rows()[0], (3, 3, "replaced"))
        # A name that only a suggestion or a translation has is no reason to doubt a word
        for source in ("suggestion", "translation_evidence"):
            with self.subTest(source):
                self.folder = self.root / source
                self.assertEqual(self.go(terms=terms(source), hearing=nobody), "done")
                self.assertEqual(self.of("repair"), [{"decisions": 0, "replaced": 0}])

    def test_the_translations_of_other_episodes_are_read_from_files(self):
        one, two, bad = (self.root / name for name in ("one.ass", "two.SRT", "empty.ass"))
        one.write_text(styled(("Signs", 1, 2, "Vess Inn")), "utf-8")
        two.write_text("1\n00:00:01,000 --> 00:00:02,000\nThe orrin, please.\n", "utf-8")
        bad.write_text(render.HEADER, "utf-8")
        others = tool._others([str(one), str(two)])
        self.assertTrue({"Vess Inn", "The orrin, please."} <= set(others))
        here, asked = glossary.Scope(series="s"), []
        terms = glossary.resolve([glossary.Spelling(t, t, "wiki_metadata", here) for t in ("Orrin", "Vess")], [], here)
        self.assertEqual(self.go("names", terms=terms, others=others,
                                 hearing=lambda chosen: asked.append(chosen) or Named()), "done")  # fmt: skip
        self.assertEqual(asked, [["Vess"]])
        self.assertEqual([(n["common"], n["other_lines"]) for n in self.of("names")], [(1, len(others))])
        for path in (bad, self.root / "missing.ass", self.made / "names.mkv"):
            with self.subTest(path.name), self.assertRaises(tool.Held):
                tool._others([str(one), str(path)])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            with mock.patch("sys.argv", ["x", "v", "f", "--model", "m", "--others", str(one)]):
                tool.main()

    def test_a_name_of_the_translation_alone_needs_no_source(self):
        file = styled(("Default", 5, 6, "Wait, Orrin-san!"), ("Signs", 1, 2, "Made by Vess"))
        # The show has to have it twice. Credits are no dialogue, and what a person left out stays out
        for n, (others, left_out, own) in enumerate(((["Ask Orrin and Vess."], (), 1), ([], (), 0), (["Ask Orrin."], ["Orrin"], 0))):
            with self.subTest(others=len(others), left_out=len(left_out)):
                self.folder, asked = self.root / f"own{n}", []
                sample = pathlib.Path(tool._copy(self.made / "plain.mkv", self.folder))
                sample.with_suffix(".text.eng.ass").write_text(file, "utf-8")
                hearing = lambda chosen: asked.append(chosen) or Named()  # noqa: E731
                self.assertEqual(self.go(hearing=hearing, others=others, left_out=left_out), "done")
                self.assertEqual(asked, [["Orrin"]] * own)
                self.assertEqual([(f["terms"], f["chosen"], f["own"]) for f in self.of("names")], [(0, own, own)])

    def test_two_translations_of_one_video_do_not_make_one_mention_two(self):
        episode(self.root / "own.mkv", text=styled(("Default", 5, 6, "Wait, Orrin-san!")))
        real = tool.captions.translated
        double = lambda *args: {n + more: t for n, t in real(*args).items() for more in (0, 100)}  # noqa: E731
        with mock.patch.object(self, "made", self.root), mock.patch.object(tool.captions, "translated", double):
            self.assertEqual(self.go("own", hearing=mock.Mock(side_effect=AssertionError)), "done")
        self.assertEqual([(f["translations"], f["own"]) for f in self.of("names")], [(2, 0)])

    def test_a_glossary_file_is_read_with_the_personal_choices(self):
        path, here = self.root / "glossary.json", glossary.Scope(series="s", season=1)
        path.write_text(json.dumps({"episode": {"series": "s", "season": 1}, "spellings": [
            {"name": "1", "text": "Orin", "source": "wiki_metadata", "scope": {"series": "s"}, "misheard": ["Orange"]},
            {"name": "2", "text": "Vess", "source": "official_dub_captions", "scope": {"series": "s"},
             "episodes": ["a", "b"]},
            {"name": "3", "text": "Tull", "source": "wiki_metadata", "scope": {"series": "other"}}]}))  # fmt: skip
        with Store(self.root / "state") as store:
            glossary.choose(store, glossary.Choice("Orrin", here, name="1"))
            found = tool._terms(store, path)
        self.assertEqual([(t.text, t.source) for t in found],
                         [("Orrin", "personal"), ("Vess", "official_dub_captions")])  # fmt: skip
        self.assertEqual(found[0].misheard, ("Orange", "Orin"))

    def test_a_repeat_hears_nothing_and_writes_nothing(self):
        for name in ("plain", "translated"):
            with self.subTest(name):
                self.folder, first = self.root / name, Listener()
                self.assertEqual(self.go(name, first, videos=True), "done")
                files = [self.subtitle, self.embedded]
                before = [(f.stat().st_ino, f.stat().st_mtime_ns) for f in files]
                again = Listener(broken=True)
                with mock.patch.object(speech, "_decode", side_effect=AssertionError):
                    self.assertEqual(self.go(name, again, videos=True), "done")
                self.assertEqual((self.work(), self.work("video")), (["skip"], ["skip"]))
                self.assertEqual([(f.stat().st_ino, f.stat().st_mtime_ns) for f in files], before)

    def test_picture_rate_sets_the_gap_unless_layout_is_explicit(self):
        episode(self.made / "fast.mkv", fps=30)
        with mock.patch.object(render, "cues", wraps=render.cues) as cues:
            self.assertEqual(self.go("fast"), "done")
            self.assertEqual(cues.call_args.args[1].frames(2), 7)
            override = render.Layout(fps=25)
            self.assertEqual(self.go("fast", listener=Listener(broken=True), layout=override), "done")
            self.assertEqual(cues.call_args.args[1], override)

    def test_a_new_layout_uses_the_old_words(self):
        self.go()
        before = self.subtitle.read_bytes()
        with mock.patch.object(speech, "_decode", side_effect=AssertionError):
            self.assertEqual(self.go(listener=Listener(broken=True), layout=render.Layout(width=16)), "done")
        self.assertEqual(self.work(), ["render", "skip"])
        self.assertTrue(self.subtitle.read_bytes() != before)

    def test_a_lost_subtitle_is_restored_and_a_changed_one_is_left_alone(self):
        self.go()
        before = self.subtitle.read_bytes()
        self.subtitle.unlink()
        self.assertEqual(self.go(listener=Listener(broken=True)), "done")
        self.assertEqual((self.work(), self.subtitle.read_bytes()), (["restore", "skip"], before))
        self.subtitle.write_bytes(before + b"; mine\n")
        self.assertNotEqual(self.go(), "done")
        self.assertEqual(self.subtitle.read_bytes(), before + b"; mine\n")

    def test_after_a_new_cut_a_failure_keeps_the_old_file_and_never_counts_it(self):
        self.go(videos=True)
        old = self.subtitle.read_bytes(), self.embedded.read_bytes()
        self.assertEqual(self.go("cut", Listener(OTHER, broken=True), videos=True), "RuntimeError")
        self.assertEqual(self.of("plan"), [
            {"output": "subtitle", "work": "decode", "reason": "source_changed", "visible": "incompatible"}])  # fmt: skip
        self.assertEqual(self.installed(), [(False, "revision_changed")] * 2)
        self.assertEqual((self.of("publish"), self.of("playback")), ([], []))
        self.assertEqual((self.subtitle.read_bytes(), self.embedded.read_bytes()), old)
        # The same again with a model that works. The failed job does not stand in the way.
        self.assertEqual(self.go("cut", Listener(OTHER), videos=True), "done")
        self.assertEqual(self.installed(), [(True, "current")] * 2)
        self.assertNotIn(SECRET.encode(), self.subtitle.read_bytes())
        self.assertNotIn(SECRET.encode(), self.embedded.read_bytes())

    def test_a_write_that_fails_keeps_the_file_that_was_there(self):
        self.go()
        before = self.subtitle.read_bytes()
        with mock.patch.object(publish, "_replace", side_effect=OSError(f"private: {SECRET}")):
            self.assertNotEqual(self.go("cut", Listener(OTHER)), "done")
        self.assertEqual(self.subtitle.read_bytes(), before)
        self.assertFalse(self.of("installed")[0]["current"])
        self.assertEqual(self.go("cut", Listener(OTHER)), "done")

    def test_a_write_that_nobody_could_settle_stops_the_next_one(self):
        self.go()
        before, tried = self.subtitle.read_bytes(), {"layout": render.Layout(width=16)}
        with mock.patch.object(publish, "_replace", side_effect=Killed), self.assertRaises(Killed):
            self.go(**tried)
        self.subtitle.write_bytes(b"; somebody was here meanwhile\n")
        self.assertEqual(self.go(**tried), "captions_doubtful")  # a text that is not ours is a question first
        self.subtitle.write_bytes(before)  # our own bytes again, and still nobody knows what happened
        self.assertEqual(self.go(**tried), "interrupted")
        self.assertEqual((self.work(), self.subtitle.read_bytes()), (["recover"], before))

    def test_a_subtitle_that_a_player_does_not_draw_is_a_failure(self):
        with mock.patch.object(tool, "_frame", return_value="the same picture"):
            self.assertEqual(self.go(), "not_shown")

    def test_a_worker_that_was_killed_does_not_block_the_next_run(self):
        with mock.patch.object(Listener, "hear", side_effect=Killed), self.assertRaises(Killed):
            self.go()
        self.assertEqual(self.go(), "another_worker")  # its claim is still good
        with mock.patch.object(jobs.time, "time", return_value=jobs.time.time() + tool.LEASE + 1):
            self.assertEqual(self.go(), "done")

    def test_what_cannot_be_right_stops_before_the_publisher(self):
        self.assertEqual(self.go(listener=mock.Mock(request=Listener().request, hear=lambda _: [])), "coverage")
        self.assertFalse(self.subtitle.exists())
        self.assertEqual(self.installed(), [(False, "nothing")])

    def test_the_folder_and_the_video_are_never_mixed_up(self):
        self.folder.mkdir()
        (self.folder / "mine.txt").write_text("mine")
        with self.assertRaisesRegex(tool.Held, "folder_not_empty"):
            tool._copy(self.made / "plain.mkv", self.folder)
        with self.assertRaisesRegex(tool.Held, "video_inside_folder"):
            tool._copy(self.made / "plain.mkv", self.made)

    def test_the_command_prints_no_text_and_no_path(self):
        out = io.StringIO()
        args = ["demonstrate", str(self.made / "plain.mkv"), str(self.folder), "--model", str(self.root)]
        with (mock.patch("captionarr.whisper.Whisper", side_effect=RuntimeError(SECRET)),
              mock.patch("sys.argv", args), contextlib.redirect_stdout(out)):  # fmt: skip
            self.assertEqual(tool.main(), 1)
        self.assertEqual(json.loads(out.getvalue())["result"], "RuntimeError")
        self.assertNotIn(SECRET, out.getvalue())


class Connections(unittest.TestCase):
    def test_nothing_delivered_and_nothing_heard_are_no_answer(self):
        with tempfile.TemporaryDirectory() as folder, Store(folder) as store:
            self.assertIsNone(exports.published(store, os.path.join(folder, "a.eng.ass")))


if __name__ == "__main__":
    unittest.main()
