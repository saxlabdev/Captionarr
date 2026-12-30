"""Whether the sound tells two words apart, on made-up sentences and made-up sound."""

import contextlib
import io
import json
import math
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from captionarr import align
from tools import study_sound as tool
from tools.score_captions import InvalidInput

HEAD = "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"


def ass(*lines):
    return HEAD + "".join(f"Dialogue: 0,0:00:{2 * n:02}.00,0:00:{2 * n + 2:02}.00,D,,0,0,0,,{t}\n" for n, t in enumerate(lines))


class Total(unittest.TestCase):
    def setUp(self):
        try:
            import numpy
        except ImportError:
            self.skipTest("numpy is not installed")
        self.np = numpy

    def test_it_is_the_sum_of_all_ways_to_say_the_letters(self):
        rows = self.np.log(self.np.array([[0.5, 0.0001, 0.3, 0.2], [0.4, 0.0001, 0.4, 0.2], [0.6, 0.0001, 0.1, 0.3]]))
        for letters in ([2], [2, 3], [2, 2]):
            want = 0.0
            for way in ((a, b, c) for a in range(4) for b in range(4) for c in range(4)):
                said = [x for n, x in enumerate(way) if x and (n == 0 or way[n - 1] != x)]
                want += math.exp(sum(rows[n][x] for n, x in enumerate(way))) if said == letters else 0
            self.assertAlmostEqual(math.exp(tool.total(self.np, rows, letters)), want)

    def test_more_letters_than_moments_do_not_fit(self):
        self.assertEqual(tool.total(self.np, self.np.zeros((2, 4)), [2, 2]), -self.np.inf)


class Letters(unittest.TestCase):
    def test_words_are_apart_and_marks_are_left_out(self):
        at = align.LABELS.index
        self.assertEqual(tool.letters("Oh - no!"), [at("O"), at("H"), 1, at("N"), at("O")])


class Places(unittest.TestCase):
    def places(self, line, meant, captions, names=()):
        cards = tool.scorer.read_cards(ass(line).encode())[0]
        truth = tool.scorer.read_words(tool.scorer.read_cards(ass(captions).encode())[0])
        return [(p.source, p.text, p.other, p.truth) for p in tool.places(cards, [(0.0, 2.0, meant)] if meant else [], names, truth)]

    def test_what_was_said_is_known_from_the_captions(self):
        for said, truth in (("We crossed the bridge.", "other"), ("We crossed the brige.", "heard"), ("We crossed the river.", "neither"), ("We crossed.", "neither")):
            with self.subTest(said):
                self.assertEqual(self.places("We crossed the brige.", "They went over the bridge.", said),
                                 [("translation", "We crossed the brige.", "We crossed the bridge.", truth)])  # fmt: skip

    def test_a_name_that_only_the_list_has(self):
        self.assertEqual(self.places("Orrun's here.", "", "Orrin's here.", ["Orrin Vale"]), [("names", "Orrun's here.", "Orrin's here.", "other")])
        self.assertEqual(self.places("Orrin is here.", "", "Orrin is here.", ["Orrin Vale"]), [])
        both = self.places("Orrun is here.", "Orrin has come.", "Orrin is here.", ["Orrin Vale"])
        self.assertEqual([p[0] for p in both], ["translation"])  # it counts once

    def test_a_sent_name_is_right_also_if_another_sounds_like_it(self):
        self.assertEqual(self.places("Orrin is here.", "", "Orrin is here.", ["Orrin", "Orrun"]), [])

    def test_only_the_translation_of_that_moment_counts(self):
        cards = tool.scorer.read_cards(ass("Go!", "The brige fell.", "Go!").encode())[0]
        for start, many in ((0.0, 0), (1.9, 1), (3.9, 1), (4.0, 0)):
            self.assertEqual(len(tool.places(cards, [(start, start + 0.2, "The bridge.")], [], [])), many, start)

    def test_a_word_that_is_there_twice_is_judged_at_each_place(self):
        found = self.places("Orrun and Orrun.", "", "Orrin and Orrun.", ["Orrin"])
        self.assertEqual([(p[2], p[3]) for p in found], [("Orrin and Orrun.", "other"), ("Orrun and Orrin.", "heard")])

    def test_only_that_word_is_replaced(self):
        ((_, _, other, _),) = self.places("A briger, a brige!", "One bridge.", "A briger, a bridge!")[-1:]
        self.assertIn(other, ("A bridge, a brige!", "A briger, a bridge!"))


class Counted(unittest.TestCase):
    def test_fixed_and_broken_at_each_limit(self):
        found = [("names", "other", 5.0), ("names", "heard", 2.5), ("names", "heard", -3.0), ("translation", "neither", 9.0), ("names", "other", -1.0)]
        got = tool.count(found)
        self.assertEqual(got["names"]["places"], {"other": 2, "heard": 2, "neither": 0})
        self.assertEqual(got["names"]["taken"]["always"], {"fixed": 2, "broken": 2, "neither": 0})
        self.assertEqual(got["names"]["taken"]["0"], {"fixed": 1, "broken": 1, "neither": 0})
        self.assertEqual(got["names"]["taken"]["3"], {"fixed": 1, "broken": 0, "neither": 0})
        self.assertEqual(got["all"]["taken"]["8"], {"fixed": 0, "broken": 0, "neither": 1})


class Run(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name, data in {"now.ass": ass("We crossed the brige.", "Run!"), "dub.ass": ass("We crossed the bridge.", "Run!")}.items():
            (self.dir / name).write_text(data)
        (self.dir / "lines.json").write_text(json.dumps([[0.1, 1.9, "They went over the bridge."]]))
        (self.dir / "names.json").write_text("[]")
        with wave.open(str(self.dir / "a.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000), w.writeframes(bytes(2 * 16000 * 4))
        self.one = {"show": 3, "subtitles": "now.ass", "captions": "dub.ass", "translation": "lines.json", "names": "names.json", "sound": "a.wav"}

    def run_it(self, plan):
        (self.dir / "plan.json").write_text(json.dumps(plan))
        asked, out = [], io.StringIO()

        def score(sound, start, end, texts):
            asked.append((start, end, texts))
            return [0.0, 6.0]

        with mock.patch.object(tool, "ears", lambda folder: score), contextlib.redirect_stdout(out):
            code = tool.main([str(self.dir / "plan.json"), "model"])
        return code, out.getvalue(), asked

    def test_only_counts_are_printed(self):
        code, out, asked = self.run_it([self.one])
        self.assertEqual((code, asked), (0, [(0.0, 2.0, ("We crossed the brige.", "We crossed the bridge."))]))
        said = json.loads(out)
        self.assertEqual(said["shows"]["3"], said["total"])
        self.assertEqual(said["total"]["all"]["taken"]["3"], {"fixed": 1, "broken": 0, "neither": 0})
        self.assertNotIn("brige", out)

    def test_a_bad_plan_says_a_code_and_no_path(self):
        for bad in ({}, [], [self.one | {"sound": "none.wav"}], [self.one | {"show": "x"}], [self.one | {"names": "lines.json"}], [{"show": 1}]):
            with self.subTest(bad), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(self.run_it(bad)[0], 2)
                self.assertNotIn(str(self.dir), err.getvalue())
        with self.assertRaises(InvalidInput):
            tool.load(self.dir / "nothing.json")


if __name__ == "__main__":
    unittest.main()
