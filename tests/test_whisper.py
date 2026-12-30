"""C21: the faster-whisper adapter, with a stand-in for the library. Nothing is loaded, heard or downloaded."""

import contextlib
import dataclasses
import os
import pathlib
import struct
import sys
import tempfile
import types
import unittest
from unittest import mock

from captionarr import align, recognition, speech, whisper
from captionarr.store import Store
from captionarr.whisper import Changed, Missing, Whisper
from tests import test_speech

SAMPLES = bytes(range(256)) * 250  # two seconds


class Numbers(list):
    """As much of numpy as the adapter needs."""

    def astype(self, kind):
        return Numbers(map({"float32": float}[kind], self))

    def __truediv__(self, by):
        return Numbers(x / by for x in self)


def frombuffer(data, kind):
    return Numbers(x for (x,) in struct.iter_unpack(kind.replace("i2", "h"), data))


def word(text, start, end, probability=0.5):
    return types.SimpleNamespace(word=text, start=start, end=end, probability=probability)


def segment(words, start=0.0, end=0.5, **signals):
    sure = {"seek": 0, "no_speech_prob": 0.01, "compression_ratio": 1.2, "avg_logprob": -0.2, "temperature": 0.0}
    return types.SimpleNamespace(words=words, start=start, end=end, **{**sure, **signals})


def info(**options):
    limits = {"log_prob_threshold": -1.0, "compression_ratio_threshold": 2.4, "no_speech_threshold": 0.6}
    return types.SimpleNamespace(transcription_options=types.SimpleNamespace(**{**limits, **options}))


class Quiet(unittest.TestCase):
    def test_no_library_is_loaded_before_the_telemetry_of_onnxruntime_is_off(self):
        """It reports to Microsoft from its import on, and calling its own function after that is too late (#330)."""
        for before in ({}, {"ORT_DISABLE_TELEMETRY": "0"}):
            seen = []
            with (self.subTest(before=before), mock.patch.dict("os.environ", before),
                  mock.patch("importlib.import_module", lambda name: seen.append(os.environ.get("ORT_DISABLE_TELEMETRY")))):  # fmt: skip
                if not before:
                    os.environ.pop("ORT_DISABLE_TELEMETRY", None)
                whisper._library("onnxruntime")
            self.assertEqual(seen, ["1"])


class Adapter(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name) / "private place"
        self.fill(self.folder)
        self.runtime = types.SimpleNamespace(
            __version__="4", get_cuda_device_count=lambda: 1, set_random_seed=lambda n: self.calls.append(("seed", n))
        )
        self.calls, self.words, self.real = [], [word(" Hello", 0.1, 0.5)], None
        library = types.SimpleNamespace(__version__="1", WhisperModel=self.load, BatchedInferencePipeline=lambda m: m)
        numpy = types.SimpleNamespace(frombuffer=frombuffer)
        count = types.SimpleNamespace(Tokenizer=types.SimpleNamespace(from_file=self.tokenizer))
        self.spoken, detector = [], types.SimpleNamespace(VadOptions=dict, get_speech_timestamps=self.detect)
        fakes = {"ctranslate2": self.runtime, "faster_whisper": library, "numpy": numpy, "tokenizers": count,
                 "faster_whisper.vad": detector, "onnxruntime": types.SimpleNamespace(InferenceSession=self.letters)}  # fmt: skip
        patch = mock.patch.dict("sys.modules", fakes)
        patch.start()
        self.addCleanup(patch.stop)

    def detect(self, sound, options):
        self.assertEqual(options, whisper.PAUSES)
        return [{"start": a, "end": b} for a, b in self.spoken]

    def tokenizer(self, file):  # one token for each letter
        self.assertEqual(file, str(self.folder / "tokenizer.json"))
        return types.SimpleNamespace(encode=lambda text, add_special_tokens: types.SimpleNamespace(ids=list(text)))

    def fill(self, folder):
        folder.mkdir()
        for name in whisper.NEEDED:
            (folder / name).write_text(name)
        beside = folder.parent / whisper.LETTERS
        beside.mkdir(exist_ok=True)
        (beside / "model.onnx").write_text("letters")
        placed = mock.patch.object(align.Aligner, "placed", lambda _, sound, words: self.place(words))
        placed.start()
        self.addCleanup(placed.stop)

    def place(self, words):
        return words

    def letters(self, file, providers):
        self.assertEqual((file, providers), (str(self.folder.parent / whisper.LETTERS / "model.onnx"), ["CPUExecutionProvider"]))
        self.sessions = getattr(self, "sessions", 0) + 1

    def test_a_word_starts_where_the_second_model_finds_it(self):
        self.place = lambda words: [dataclasses.replace(w, start=0.25) for w in words]
        for lines in ((), [(0, 1, "Zyph")]):
            ears = Whisper(self.folder, lines=lines)
            said = [list(ears.hear(SAMPLES)) for _ in range(2)][1]
            self.assertEqual([w.start for w in said if isinstance(w, recognition.Word)], [0.25])
            self.assertIn("starts", ears.request().settings)
            self.assertEqual(sum(isinstance(one, speech.Passage) for one in said), 2)
        self.assertEqual(self.sessions, 2)  # loaded once by each

    def test_the_second_model_has_to_be_there_and_to_stay_the_same(self):
        model = self.folder.parent / whisper.LETTERS / "model.onnx"
        ears = Whisper(self.folder)
        first = ears.request()
        model.write_text("others")
        with self.assertRaises(Changed):
            list(ears.hear(SAMPLES))
        self.assertNotEqual(Whisper(self.folder).request(), first)  # other words, so another question
        model.unlink()
        with self.assertRaisesRegex(Missing, "start of each word"):
            Whisper(self.folder).request()
        model.parent.rmdir()
        with self.assertRaisesRegex(Missing, "provision_model.py wav2vec2-base-960h") as no:
            Whisper(self.folder).request()
        self.assertNotIn("private place", str(no.exception))

    def load(self, folder, **how):
        self.calls.append(("load", folder, how))
        real = types.SimpleNamespace(compute_type=self.real or how["compute_type"])
        return types.SimpleNamespace(model=real, transcribe=self.transcribe)

    def transcribe(self, sound, **how):
        self.calls.append(("hear", sound, how))
        silent = segment(None, no_speech_prob=0.9)
        return iter([silent, segment(self.words)]), info()

    def test_the_samples_and_every_setting_reach_the_model(self):
        ears = Whisper(self.folder, prompt="Names: Zyph")
        heard = [[w for w in ears.hear(SAMPLES) if isinstance(w, recognition.Word)] for _ in range(2)]
        self.assertEqual((heard[0][0].text, heard[0][0].start, heard[0][0].confidence), (" Hello", 0.1, 0.5))
        # a model that was used before would decode a hard passage in another way
        self.assertEqual([c[0] for c in self.calls], ["seed", "load", "hear"] * 2)
        self.assertEqual(self.calls[0], ("seed", whisper.SEED))
        _, sent, how = self.calls[-1]
        self.assertEqual(len(sent), len(SAMPLES) // 2)
        self.assertEqual(sent[:2], [0x0100 / 32768, 0x0302 / 32768])
        self.assertEqual(min(sent), int.from_bytes(b"\x80\x81", "little", signed=True) / 32768)
        asked = ears.request()
        self.assertEqual((how.pop("language"), how.pop("initial_prompt")), (asked.language, asked.prompt))
        self.assertTrue(how.pop("word_timestamps"))
        self.assertEqual(how.pop("clip_timestamps"), [{"start": 0.0, "end": 2.0}])  # all of it
        self.assertEqual(asked.settings.pop("cut"), {"most": whisper.MOST, **whisper.PAUSES})
        self.assertEqual(asked.settings.pop("stuck"), {"compression": whisper.STUCK, **whisper.AGAIN})
        lost = {"seconds": whisper.LOST, "probability": whisper.SURE, "edge": whisper.EDGE}
        self.assertEqual(asked.settings.pop("lost"), lost)
        starts = asked.settings.pop("starts")
        self.assertEqual((len(starts.pop("model")), starts), (64, {"most": align.MOST, "around": align.AROUND}))
        loaded = {"device": "cuda", "compute": "float16", "seed": whisper.SEED}
        self.assertEqual({**how, **loaded}, asked.settings)  # what is sent is what is kept, and nothing else
        _, folder, how = next(c for c in self.calls if c[0] == "load")
        self.assertTrue(how["local_files_only"])
        self.assertEqual(folder, str(self.folder))
        self.assertEqual((how["device"], how["compute_type"]), (asked.settings["device"], asked.settings["compute"]))

    def test_what_the_model_says_about_a_passage_follows_its_words(self):
        self.transcribe = lambda sound, **how: (
            iter([segment(None, no_speech_prob=1.0000001), segment(self.words, 0.1, 30.0, temperature=0.4)]),
            info(),
        )
        _, silent, hello, spoken = Whisper(self.folder).hear(SAMPLES)
        self.assertEqual(silent, speech.Passage(0.0, 0.5, 1.0, 1.2, -0.2, 0.0))
        self.assertEqual(hello.text, " Hello")
        self.assertEqual(spoken, speech.Passage(0.1, 2.0, 0.01, 1.2, -0.2, 0.4))

    def test_no_limit_is_recorded_because_this_way_of_hearing_uses_none(self):
        self.transcribe = lambda sound, **how: (iter([]), info())  # it names them all the same
        (said,) = Whisper(self.folder).hear(SAMPLES)
        self.assertEqual(said, speech.Limits(dict.fromkeys(whisper.LIMITS), "faster-whisper 1 uses none in batches"))

    def test_the_limits_stay_with_the_library(self):
        named = {*whisper.SETTINGS, *Whisper(self.folder).request().settings} & {*whisper.LIMITS}
        self.assertEqual(
            named, set(), "a limit that we set is part of the request, and all stored speech would be heard again"
        )

    def test_empty_means_none(self):
        list(Whisper(self.folder, language="").hear(SAMPLES))
        self.assertEqual((self.calls[-1][2]["language"], self.calls[-1][2]["initial_prompt"]), (None, None))

    def answer(self, seconds, *answers, spoken=(), **how):
        """What is said when the library gives these answers, one for each call. Keeps what each call was given."""
        self.spoken = [(round(a * speech.RATE), round(b * speech.RATE)) for a, b in spoken]
        self.asked, left = [], list(answers)

        def transcribe(sound, **given):
            parts = given.get("clip_timestamps")
            clips = [(round(c["start"], 2), round(c["end"], 2)) for c in parts] if parts else len(sound) / speech.RATE
            self.asked.append((clips, given))
            return iter(left.pop(0) if left else []), info()

        self.transcribe = transcribe
        said = list(Whisper(self.folder, **how).hear(bytes(2 * round(seconds * speech.RATE))))
        words = [(w.text, round(w.start, 3), round(w.end, 3)) for w in said if isinstance(w, recognition.Word)]
        return words, [(round(p.start, 3), round(p.end, 3)) for p in said if isinstance(p, speech.Passage)]

    def test_long_sound_is_cut_at_the_last_pause_in_reach_and_nothing_is_left_out(self):
        for spoken, cuts in (
            ([(1, 9), (10, 20), (21, 28), (32, 39)], [20.5]),  # the pause around 30 is out of reach
            ([(1, 9), (10, 29.7), (30, 39)], [29.85]),
            ([(1, 39)], [29.9]),
            ([], [29.9]),  # no voice is found, and it is heard all the same
            ([(0, 0.4), (0.6, 39)], [29.9]),  # a part of less than a second helps nobody
        ):
            with self.subTest(spoken=spoken):
                self.answer(40, [segment([word(" a", 1, 39)])], spoken=spoken)
                edges = [0.0, *cuts, 40.0]
                self.assertEqual(self.asked[0][0], list(zip(edges, edges[1:])))

    def test_a_time_stays_inside_the_part_that_was_heard(self):
        """The library fills a part up to whole seconds, so the last word of one can be timed inside the next."""
        first = segment([word(" a", 1.0, 1.4), word(" late", 20.8, 21.0)], 1.0, 21.0)
        after = segment([word(" early", 20.3, 20.6), word(" b", 20.7, 20.9)], 20.3, 20.9, seek=2050)
        words, passages = self.answer(40, [first, after], spoken=[(1, 20), (21, 22)])
        self.assertEqual(self.asked[0][0], [(0.0, 20.5), (20.5, 40.0)])
        self.assertEqual(words, [(" a", 1.0, 1.4), (" late", 20.5, 20.5), (" early", 20.5, 20.6), (" b", 20.7, 20.9)])
        self.assertEqual(passages, [(1.0, 20.5), (20.5, 20.9)])

    def test_every_answer_belongs_to_the_part_that_it_names(self):
        said = [segment([word(f" {n}", 0.0, 90.0)], 0.0, 90.0, seek=seek) for n, seek in enumerate((0, 2049, 4550))]
        words, _ = self.answer(70, said, spoken=[(1, 20), (21, 45), (46, 69)])  # the part is told in whole hundredths
        self.assertEqual(words, [(" 0", 0.0, 20.5), (" 1", 20.5, 45.5), (" 2", 45.5, 70.0)])

    def test_a_part_that_repeats_itself_is_heard_again_by_the_usual_call(self):
        good = segment([word(" good", 1.0, 1.4)], 1.0, 1.4, compression_ratio=whisper.STUCK)
        stuck = segment([word(" la", 21.0, 21.4)], 21.0, 21.4, seek=2050, compression_ratio=whisper.STUCK + 0.1)
        better = segment([word(" better", 2.0, 2.4), word(" words", 2.4, 99.0)], 2.0, 99.0, temperature=0.2)
        words, passages = self.answer(40, [good, stuck], [better], spoken=[(1, 20), (21, 22)], prompt="Names: Zyph")
        self.assertEqual(words, [(" good", 1.0, 1.4), (" better", 22.5, 22.9), (" words", 22.9, 40.0)])
        self.assertEqual(passages, [(1.0, 1.4), (22.5, 40.0)])
        length, how = self.asked[1]
        self.assertEqual(length, 19.5)
        self.assertEqual([type(clips) for clips, _ in self.asked].count(float), 1)  # the good part is not
        self.assertEqual(how, {"language": "en", "word_timestamps": True, **whisper.AGAIN})

    def lose(self, *found, spoken=((1, 9),), first=((" one", 1.0, 1.4), (" two", 8.0, 8.4)), probability=0.7, **how):
        """A first hearing with a hole, and what is found when it is heard again."""
        again = segment([word(*w, probability) for w in found], 3.0, 3.4)
        return self.answer(10, [segment([word(*w) for w in first], 1.0, 8.4)], [again], spoken=spoken, **how)

    def test_a_voice_without_a_word_is_heard_once_more(self):
        words, passages = self.lose((" lost", 3.0, 3.4), (" words", 3.5, 4.0))
        self.assertEqual([clips for clips, _ in self.asked], [[(0.0, 10.0)], [(1.2, 8.2)]])  # and a little around it
        self.assertEqual(words, [(" one", 1.0, 1.4), (" lost", 3.0, 3.4), (" words", 3.5, 4.0), (" two", 8.0, 8.4)])
        self.assertEqual(passages, [(1.0, 1.4), (3.0, 3.4), (8.0, 8.4)])  # the one around it is divided

    def test_what_is_found_there_counts_only_if_it_is_sure(self):
        self.assertEqual(len(self.lose((" lost", 3.0, 3.4), probability=whisper.SURE - 0.01)[0]), 2)
        self.assertEqual(len(self.lose((" lost", 3.0, 3.4), probability=whisper.SURE)[0]), 3)
        self.assertEqual(self.lose(), ([(" one", 1.0, 1.4), (" two", 8.0, 8.4)], [(1.0, 8.4)]))  # nothing is there again

    def test_what_is_found_there_stays_in_its_place_and_in_order(self):
        for found in ((" late", 8.3, 8.9), (" early", 0.6, 1.1), (" long", 7.4, 10.0)):
            with self.subTest(found=found):
                words, _ = self.lose(found)
                (own,) = [w for w in words if w[0] == found[0]]
                self.assertTrue(1.2 <= own[1] <= own[2] <= 8.2, own)
                self.assertEqual(words, sorted(words, key=lambda w: w[1]))
                self.assertEqual(len(words), 3)

    def test_a_passage_that_begins_before_the_gap_keeps_its_word_after_it(self):
        first, again = segment([word(" late", 5.0, 5.4)], 0.0, 5.4), segment([word(" gap", 1.5, 1.9, 0.7)], 1.0, 1.9)
        words, _ = self.answer(10, [first], [again], spoken=[(1.0, 4.6)])
        self.assertEqual(words, [(" gap", 1.5, 1.9), (" late", 5.0, 5.4)])

    def test_less_than_three_seconds_of_voice_is_left_alone(self):
        for spoken, times in (
            ([(1, 4.39)], 1), ([(1, 4.41)], 2),  # 2.99 and 3.01 seconds after the first word
            ([(1.4, 2.9), (5, 6.51)], 2),  # in all
            ([(6, 9)], 1), ([(9.5, 9.9)], 1), ([], 1),
        ):  # fmt: skip
            with self.subTest(spoken=spoken):
                self.lose((" lost", 3.0, 3.4), spoken=spoken)
                self.assertEqual(len(self.asked), times)

    def test_a_voice_before_the_first_and_after_the_last_word_counts_too(self):
        for spoken, first, part in (
            ((0, 4), [(" two", 4.0, 4.4)], (0.0, 4.2)),
            ((5, 10), [(" two", 4.0, 4.4)], (4.8, 10.0)),
            ((2, 8), [], (1.8, 8.2)),
        ):
            with self.subTest(spoken=spoken):
                self.lose((" lost", 5.0, 5.4), spoken=[spoken], first=first)
                self.assertEqual(self.asked[1][0], [part])

    def told(self, *lines, seconds=2.0, begin=0.0, spoken=()):
        """The parts, and what each was given."""
        self.spoken, asked = [(round(a * speech.RATE), round(b * speech.RATE)) for a, b in spoken], []

        def transcribe(sound, **how):
            self.times += 1
            asked.extend((round(c["start"], 2), round(c["end"], 2), how["initial_prompt"]) for c in how["clip_timestamps"])
            return iter([]), info()

        self.transcribe, self.times = transcribe, 0
        with mock.patch.object(whisper, "_lost", return_value=[]):
            list(Whisper(self.folder, lines=lines).hear(bytes(2 * round(seconds * speech.RATE)), begin))
        return asked

    def test_each_part_gets_the_lines_of_its_moment(self):
        lines = [(1, 3, "Hello,\n Orrin."), (3.5, 6, "Where is Kessa?"), (29, 32, "Here."), (70, 71, "Bye.")]
        found = self.told(*lines, seconds=80, spoken=[(1, 28.5), (31, 57), (59, 79)])
        first = "Hello, Orrin. Where is Kessa? Here."
        self.assertEqual(found, [(0.0, 29.75, first), (29.75, 58.0, "Here."), (58.0, 80.0, "Bye.")])
        # The parts with the same lines, or with none, go to the library together.
        self.assertEqual(self.told(lines[0], seconds=80, spoken=[(1, 28.5), (31, 57), (59, 79)])[1:],
                         [(29.75, 58.0, None), (58.0, 80.0, None)])
        self.assertEqual(self.times, 2)

    def test_the_lines_count_from_the_start_of_the_picture(self):
        lines = [(1, 2, "Early."), (301, 302, "Late.")]
        self.assertEqual(self.told(*lines), [(0.0, 2.0, "Early.")])
        self.assertEqual(self.told(*lines, begin=300), [(0.0, 2.0, "Late.")])
        self.assertEqual(self.told(*lines, begin=100), [(0.0, 2.0, None)])  # nobody speaks in the translation

    def test_a_line_that_only_touches_a_part_is_not_its_own(self):
        for first, last, given in ((1.71, 5, None), (1.69, 5, "Near."), (-5, 0.29, None), (-5, 0.31, "Near.")):
            with self.subTest(first=first):
                self.assertEqual(self.told((first, last, "Near.")), [(0.0, 2.0, given)])

    def test_lines_without_room_are_left_out_whole_from_the_first_on(self):
        first, last = (0, 1, "a" * 100), (1, 2, "b" * 98)  # with the two spaces 200
        self.assertEqual(self.told(first, last)[0][2], f"{first[2]} {last[2]}")
        self.assertEqual(self.told(first, (1, 2, "b" * 99))[0][2], "b" * 99)  # the last are the nearest to what follows
        self.assertEqual(self.told((0, 1, "c" * 200))[0][2], None)

    def test_the_request_says_that_lines_were_given_and_not_which(self):
        lines = [(0.0, 1.0, "Hello, Kessa.")]
        asked = Whisper(self.folder, lines=lines).request()
        self.assertNotIn("Kessa", repr(dataclasses.asdict(asked)))
        self.assertEqual((asked.prompt, asked.settings["told"]["room"]), ("", whisper.ROOM))
        for other in ([], [(0.0, 1.0, "Hello, Orrin.")], [(0.0, 1.5, "Hello, Kessa.")]):
            self.assertNotEqual(Whisper(self.folder, lines=other).request(), asked)
        self.assertEqual(Whisper(self.folder, lines=[[0, 1, " Hello,  Kessa. "], (3, 4, " ")]).request(), asked)
        self.assertEqual(Whisper(self.folder, lines=[]).request(), Whisper(self.folder).request())
        with self.assertRaises(ValueError):
            Whisper(self.folder, lines=lines, prompt="Names: Kessa")
        for wrong in ("Kessa", [("a", 1, "Kessa")], [(0, 1, None)], [(0, 1)], [(2, 1, "Kessa")], [(0, float("nan"), "Kessa")], ["123"], [(0, float("inf"), "Kessa")], [(0, 10**400, "Kessa")]):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, "line"):
                Whisper(self.folder, lines=wrong)

    def test_parts_that_were_heard_together_do_not_make_what_lies_between_them_look_lost(self):
        self.spoken, calls = [(round(a * speech.RATE), round(b * speech.RATE)) for a, b in ((1, 28.5), (31, 57), (59, 79))], []

        def transcribe(sound, **how):
            calls.append(how["initial_prompt"])
            return iter([
                segment([word(f" w{t}", t, t + 1.0, 0.9) for t in range(round(c["start"]) + 1, round(c["end"]) - 1)],
                        c["start"], c["end"], seek=round(c["start"] * 100)) for c in how["clip_timestamps"]
            ]), info()  # fmt: skip

        self.transcribe = transcribe
        said = [w.text for w in Whisper(self.folder, lines=[(35, 50, "Hello.")]).hear(bytes(2 * 80 * speech.RATE), 0.0)
                if isinstance(w, recognition.Word)]  # fmt: skip
        self.assertEqual(calls, [None, "Hello."])  # the first and the last part, and then the one between them
        self.assertEqual(len(said), len(set(said)))
        self.assertEqual(said, sorted(said, key=lambda w: int(w[2:])))

    def test_words_at_the_border_of_two_parts_keep_the_order_of_the_parts(self):
        self.spoken = [(round(a * speech.RATE), round(b * speech.RATE)) for a, b in ((1, 28.5), (31, 57), (59, 79))]
        words = {0: [word(" one", 1, 2)], 30: [word(" two", 31, 32), word(" last", 58.3, 58.6)], 58: [word(" first", 57.9, 58.4)]}

        def transcribe(sound, **how):
            return iter([segment(words[round(c["start"])], c["start"], c["end"], seek=round(c["start"] * 100))
                         for c in how["clip_timestamps"]]), info()  # fmt: skip

        self.transcribe = transcribe
        with mock.patch.object(whisper, "_lost", return_value=[]):
            for lines in ([], [(35, 50, "Hello.")]):  # then the first and the last part are heard together
                said = Whisper(self.folder, lines=lines).hear(bytes(2 * 80 * speech.RATE))
                self.assertEqual([w.text for w in said if isinstance(w, recognition.Word)], [" one", " two", " last", " first"])

    def test_a_text_is_given_once_for_a_part(self):
        """Some signs without a mark are written anew for every frame, and some dialogue once more for its outline."""
        signs = [(1 + n / 100, 1 + n / 100 + 0.01, "SHOP") for n in range(100)]
        self.assertEqual(self.told((0.2, 1, "Kessa, run!"), *signs), [(0.0, 2.0, "Kessa, run! SHOP")])

    def test_a_short_line_on_a_border_belongs_to_a_part(self):
        found = self.told((29.55, 29.95, "No!"), seconds=58, spoken=[(1, 28.5), (31, 57)])
        self.assertEqual([text for *_, text in found], ["No!", "No!"])  # half of it is in each

    def test_a_place_that_was_lost_is_heard_again_without_the_lines(self):
        given = []
        self.spoken = [(0, 5 * speech.RATE)]

        def transcribe(sound, **how):
            given.append(how["initial_prompt"])
            return iter([]), info()

        self.transcribe = transcribe
        list(Whisper(self.folder, lines=[(1, 2, "Hello.")]).hear(bytes(2 * 6 * speech.RATE), 0.0))
        self.assertEqual(given, ["Hello.", None])

    def test_the_same_files_anywhere_are_the_same_model(self):
        first = Whisper(self.folder).request()
        self.assertEqual(self.calls, [])  # asking does not load it
        other = self.folder.parent / "elsewhere"
        self.fill(other)
        (other / ".cache").write_text("x")
        self.assertEqual(Whisper(other).request(), first)
        self.assertNotIn("private place", repr(first))
        files = whisper._files
        with mock.patch("captionarr.whisper._files", lambda *f: dict(reversed(files(*f).items()))):
            self.assertEqual(Whisper(other).request(), first)  # in whatever order the disk lists them
        for change in (
            lambda: (other / "model.bin").write_text("new"),
            lambda: (other / "extra.json").write_text(""),
            lambda: (other / "extra.json").rename(other / "extra.txt"),
        ):
            before = Whisper(other).request().revision
            change()
            self.assertNotEqual(Whisper(other).request().revision, before)

    def test_the_device_is_part_of_the_question(self):
        self.assertEqual(Whisper(self.folder).request().settings["compute"], "float16")
        for chosen in ({}, {whisper.DEVICE: " CPU "}):
            with mock.patch.dict("os.environ", chosen):
                settings = Whisper(self.folder, device=None if chosen else "cpu").request().settings
            self.assertEqual((settings["device"], settings["compute"]), ("cpu", "int8_float32"))
        self.assertEqual(Whisper(self.folder, device="cuda", compute="int8").request().settings["compute"], "int8")
        with self.assertRaises(ValueError):
            Whisper(self.folder, device="toaster")

    def test_without_a_card_it_never_takes_the_processor_by_itself(self):
        self.runtime.get_cuda_device_count = lambda: 0
        for device, chosen in ((None, ""), (None, "cuda"), ("cuda", "cpu")):
            with (self.subTest(device=device, chosen=chosen), mock.patch.dict("os.environ", {whisper.DEVICE: chosen}),
                  self.assertRaisesRegex(whisper.NoCard, "CAPTIONARR_SPEECH.*CAPTIONARR_DEVICE=cpu")):  # fmt: skip
                Whisper(self.folder, device=device)
        with mock.patch.dict("os.environ", {whisper.DEVICE: "toaster"}), self.assertRaisesRegex(Missing, "cuda or cpu"):
            Whisper(self.folder)

    def test_a_missing_file_is_named_before_anything_is_loaded(self):
        for name in ("config.json", "model.bin", "tokenizer.json"):
            with self.subTest(name):
                (self.folder / name).rename(self.folder / "away")
                with self.assertRaisesRegex(Missing, name) as caught:
                    list(Whisper(self.folder).hear(SAMPLES))
                self.assertNotIn("private place", str(caught.exception))
                (self.folder / "away").rename(self.folder / name)
        with self.assertRaises(Missing) as caught:
            Whisper(self.folder / "nowhere").request()
        self.assertNotIn("private place", str(caught.exception))
        self.assertNotIn("load", [c[0] for c in self.calls])

    def test_a_model_that_changes_between_two_pieces_stops_the_run(self):
        ears = Whisper(self.folder)
        list(ears.hear(SAMPLES))
        for change in (lambda p: p.write_text("another model"), pathlib.Path.unlink):
            for name in whisper.NEEDED:
                with self.subTest(name):
                    change(self.folder / name)
                    self.calls.clear()
                    with self.assertRaises((Changed, Missing)) as caught:
                        list(ears.hear(SAMPLES))
                    self.assertNotIn("private place", str(caught.exception))
                    self.assertEqual(self.calls, [])  # not even loaded
                    (self.folder / name).write_text(name)
        self.assertEqual(len(list(ears.hear(SAMPLES))), 4)  # the same bytes are the same model
        with mock.patch("captionarr.whisper._digest", side_effect=AssertionError("read again")):
            list(ears.hear(SAMPLES))

    def test_a_model_that_changes_while_it_is_read_or_loaded_is_refused(self):
        def replace(*_, **__):
            # Each mutation must change the size even within one filesystem timestamp tick.
            with (self.folder / "model.bin").open("ab") as model:
                model.write(b"!")
            return mock.DEFAULT

        ears = Whisper(self.folder)
        ears.request()
        with mock.patch.object(self, "transcribe", side_effect=AssertionError("heard")):
            library = sys.modules["faster_whisper"]
            with mock.patch.object(library, "WhisperModel", side_effect=replace), self.assertRaises(Changed):
                list(ears.hear(SAMPLES))
        real = whisper.hashlib.file_digest
        with mock.patch("hashlib.file_digest", side_effect=lambda *a: (replace(), real(*a))[1]):
            with self.assertRaises(Changed):
                Whisper(self.folder).request()

    def test_words_of_two_models_never_share_a_run(self):
        root = self.folder.parent
        test_speech.sound(root / "a.wav")
        video, seen = test_speech.Speech.make.__func__(types.SimpleNamespace(root=root), "a.mkv", "a.wav")
        spans, model = [(1, 2), (4, 5)], self.folder / "model.bin"

        def transcribe(sound, **how):  # hears the name of the model, and is replaced after the first piece
            heard.append(model.read_text())
            if len(heard) == 1:
                model.write_text("another model")
            return iter([segment([word(heard[-1], 0.1, 0.5)])]), info()

        heard, self.transcribe = [], transcribe
        with contextlib.closing(Store(root / "state")) as store:
            source, ears = store.record(video, seen).source, Whisper(self.folder)

            def kept():
                return [r[0] for r in store.db.execute("SELECT count(*) FROM piece UNION ALL SELECT count(*) FROM run")]

            def go(ears):
                return speech.transcribe(store, source, 0, video, seen, ears, spans=spans)

            with self.assertRaises(Changed):
                go(ears)
            self.assertEqual((heard, kept()), (["model.bin"], [1, 1]))
            model.write_text("model.bin")
            words = recognition.words_of(store, go(ears))
            self.assertEqual([w.text for w in words], ["model.bin"] * 2)
            self.assertEqual((len(heard), kept()), (2, [2, 1]))  # the first piece was not heard again

    def test_a_library_that_is_not_installed_is_named(self):
        for name in ("ctranslate2", "faster_whisper", "onnxruntime"):
            with mock.patch.dict("sys.modules", {name: None}), self.assertRaisesRegex(Missing, name):
                Whisper(self.folder).request()

    def test_another_way_to_calculate_is_not_accepted_in_silence(self):
        self.real = "float32"
        with self.assertRaisesRegex(Missing, "float32 here, not with float16"):
            list(Whisper(self.folder).hear(SAMPLES))

    def test_times_stay_inside_the_sound(self):
        self.words = [word(" a", -0.1, 0.2), word(" b", 1.9, 1.8), word(" ", 1, 1), word(" c", 2.5, 2.9, 1.0000001)]
        said = [w for w in Whisper(self.folder).hear(SAMPLES) if isinstance(w, recognition.Word)]
        heard = [(w.start, w.end, w.confidence) for w in said]
        self.assertEqual(heard, [(0.0, 0.2, 0.5), (1.9, 1.9, 0.5), (2.0, 2.0, 1.0)])


if __name__ == "__main__":
    unittest.main()
