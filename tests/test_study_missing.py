"""The count of missing words by cause. Everything here is made up."""

import contextlib
import io
import json
import pathlib
import tempfile
import unittest

from tools import study_missing as tool

HEAD = "[Script Info]\n\n[V4+ Styles]\nStyle: Default,Arial\n\n[Events]\n"


def ass(*cards):
    clock = lambda s: f"0:{int(s) // 60:02}:{s % 60:05.2f}"
    return HEAD + "".join(f"Dialogue: 0,{clock(a)},{clock(b)},Default,,0,0,0,,{text}\n" for a, b, text in cards)


def spoken(start, text, sure=0.9):
    return [[start + 0.3 * n, start + 0.3 * n + 0.25, word, sure] for n, word in enumerate(text.split())]


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))

    def one(self, captions, subtitles, first=(), second=(), show=1):
        files = {"captions": ass(*captions), "subtitles": ass(*subtitles), "first": json.dumps(list(first)),
                 "second": json.dumps(list(second))}  # fmt: skip
        n = len(list(self.dir.iterdir()))
        for name, text in files.items():
            (self.dir / f"{n}-{name}").write_text(text)
        return {"show": show} | {name: f"{n}-{name}" for name in files}

    def run_it(self, *episodes):
        (self.dir / "plan.json").write_text(json.dumps(episodes))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tool.main([str(self.dir / "plan.json")])
        self.assertNotIn("lantern", (out.getvalue() + err.getvalue()).lower())
        self.assertNotIn(str(self.dir), out.getvalue() + err.getvalue())
        return json.loads(out.getvalue()) if code == 0 else (code, err.getvalue())

    def counted(self, *args, **more):
        return self.run_it(self.one(*args, **more))["total"]


class Causes(Case):
    def test_nothing_is_missing(self):
        total = self.counted([(1, 3, "Light the lantern")], [(1, 3, "Light the lantern")])
        self.assertEqual((total["words"], total["missing"], sum(total["heard"].values())), (3, 0, 0))

    def test_a_word_that_was_heard_and_lost_later(self):
        got = self.counted([(1, 3, "Light the old lantern")], [(1, 3, "Light the lantern")],
                           spoken(1, "Light the old lantern"), spoken(1, "Light the lantern"))  # fmt: skip
        self.assertEqual((got["missing"], got["heard"]), (1, {"first": 1, "second": 0, "neither": 0}))

    def test_a_word_that_only_the_second_hearing_has(self):
        got = self.counted([(1, 3, "Light the old lantern")], [(1, 3, "Light the lantern")],
                           spoken(1, "Light the lantern"), spoken(1, "Light the old lantern"))  # fmt: skip
        self.assertEqual(got["heard"], {"first": 0, "second": 1, "neither": 0})

    def test_the_same_word_far_away_or_already_shown_is_no_proof(self):
        captions = [(1, 3, "Light the old lantern"), (60, 62, "An old boat")]
        shown = [(1, 3, "Light the lantern"), (60, 62, "An old boat")]
        got = self.counted(captions, shown, spoken(1, "Light the lantern") + spoken(60, "An old boat"))
        self.assertEqual(got["heard"]["neither"], 1)
        got = self.counted(captions[:1], shown[:1], spoken(1, "Light the lantern") + spoken(30, "old"))
        self.assertEqual(got["heard"]["neither"], 1)
        got = self.counted([(1, 3, "Very very old")], [(1, 3, "Very old")], spoken(1, "Very old"))
        self.assertEqual(got["heard"]["neither"], 1)

    def test_a_word_heard_once_stands_for_one_missing_word(self):
        got = self.counted([(1, 3, "Very old and very cold")], [(1, 3, "Old and cold")], spoken(1, "Very old and cold"))
        self.assertEqual(got["heard"], {"first": 1, "second": 0, "neither": 1})

    def test_a_whole_caption_and_what_is_shown_at_that_time(self):
        captions = [(1, 3, "Light it"), (10, 12, "Hang the lantern"), (20, 22, "Go home")]
        got = self.counted(captions, [(1, 3, "Light it"), (20, 22, "Go home")])
        self.assertEqual((got["where"], got["empty"]), ({"whole": 3, "part": 0}, 3))
        got = self.counted(captions, [(1, 3, "Light it"), (9.5, 12, "Light it"), (20, 22, "Go home")])
        self.assertEqual((got["missing"], got["empty"]), (1, 0))  # the two others count as wrong words

    def test_small_words_and_two_people_at_once(self):
        got = self.counted([(1, 3, "Oh, light the lantern")], [(1, 3, "Light the lantern")])
        self.assertEqual((got["small"], got["together"]), (1, 0))
        got = self.counted([(1, 3, r"- Light the lantern.\N- Now?")], [(1, 3, "Light the lantern.")])
        self.assertEqual((got["small"], got["together"]), (0, 1))
        got = self.counted([(1, 3, "Light the lantern"), (2, 4, "Stop that")], [(1, 3, "Light the lantern")])
        self.assertEqual(got["together"], 2)
        got = self.counted([(1, 3, "Light the lantern"), (2, 4, "Stop that")], [(2, 4, "Stop that")])
        self.assertEqual(got["together"], 3)

    def test_how_long_the_gaps_are(self):
        got = self.counted([(1, 9, "One two three four five six seven eight nine"), (10, 12, "Ten eleven")],
                           [(1, 9, "One three nine"), (10, 12, "Ten eleven")])  # fmt: skip
        self.assertEqual(got["gaps"], {"1": 1, "2-4": 0, "5+": 5})

    def test_the_captions_may_be_shifted(self):
        captions = [(n * 5, n * 5 + 2, f"Word{n} alpha{n} beta{n}") for n in range(1, 30)]
        shown = [(a + 4, b + 4, text.rsplit(" ", 1)[0] if a == 50 else text) for a, b, text in captions]
        heard = [w for a, b, text in captions for w in spoken(a + 4, text)]
        self.assertEqual(self.counted(captions, shown, heard)["heard"]["first"], 1)

    def test_the_causes_add_up_and_shows_stay_apart(self):
        a = self.one([(1, 3, "Oh, light the lantern")], [(1, 3, "Light the lantern")], spoken(1, "Oh light the lantern"))
        b = self.one([(1, 3, "Hang the lantern"), (5, 6, "Now")], [(5, 6, "Now")], show=2)
        got = self.run_it(a, b, a)
        self.assertEqual([got["shows"][n]["missing"] for n in ("1", "2")], [2, 3])
        total = got["total"]
        self.assertEqual((total["missing"], sum(total["heard"].values()), sum(total["where"].values()),
                          sum(total["gaps"].values())), (5, 5, 5, 5))  # fmt: skip
        self.assertEqual(sum(x["words"] for x in total["kinds"]), 5)

    def test_what_is_refused(self):
        self.assertEqual(self.run_it(), (2, "error: invalid_plan\n"))
        self.assertEqual(self.run_it({"show": 1}), (2, "error: invalid_plan\n"))
        one = self.one([(1, 3, "Light the lantern")], [(1, 3, "Light")])
        self.assertEqual(self.run_it(one | {"first": "gone lantern"}), (2, "error: unreadable_file\n"))
        (self.dir / one["first"]).write_text('[[1, "lantern"]]')
        self.assertEqual(self.run_it(one), (2, "error: invalid_words\n"))


if __name__ == "__main__":
    unittest.main()
