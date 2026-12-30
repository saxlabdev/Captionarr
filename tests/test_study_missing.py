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

    def one(self, captions, subtitles, first=(), second=(), show=1, **more):
        files = {"captions": ass(*captions), "subtitles": ass(*subtitles), "first": json.dumps(list(first)),
                 "second": json.dumps(list(second))}  # fmt: skip
        n = len(list(self.dir.iterdir()))
        for name, text in files.items():
            (self.dir / f"{n}-{name}").write_text(text)
        return {"show": show, **more} | {name: f"{n}-{name}" for name in files}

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

    def test_the_first_hearing_counts_before_the_second(self):
        both = spoken(1, "Light the old lantern")
        got = self.counted([(1, 3, "Light the old lantern")], [(1, 3, "Light the lantern")], both, both)
        self.assertEqual(got["heard"], {"first": 1, "second": 0, "neither": 0})
        once = spoken(1, "Very old")  # the same one, heard twice
        got = self.counted([(1, 3, "Very very old")], [(1, 3, "Old")], once, once)
        self.assertEqual(got["heard"], {"first": 1, "second": 0, "neither": 1})

    def test_how_near_a_heard_word_has_to_be(self):
        for middle, found in ((8.9, 0), (9.1, 1), (12.9, 1), (13.1, 0)):
            heard = [[middle - 0.1, middle + 0.1, "old", 0.9]]
            got = self.counted([(10, 12, "The old lantern")], [(10, 12, "The lantern")], heard)
            self.assertEqual(got["heard"]["first"], found, middle)

    def test_the_same_word_shown_soon_after_does_not_hide_a_lost_one(self):
        captions = [(1, 2, "The lamp"), (2.9, 6, "We are here for the boat")]
        got = self.counted(captions, [(1, 2, "Lamp"), captions[1]], spoken(1, "The lamp") + spoken(2.9, captions[1][2]))
        self.assertEqual(got["heard"]["first"], 1)

    def test_one_heard_word_counts_for_one_of_two_captions(self):
        got = self.counted([(1, 2, "No"), (2, 3, "No"), (3, 4, "Boat")], [(3, 4, "Boat")], spoken(1.5, "No"))
        self.assertEqual(got["heard"], {"first": 1, "second": 0, "neither": 1})

    def test_a_gap_beside_another_word_may_be_other_wording(self):
        got = self.counted([(1, 3, "I am going to leave")], [(1, 3, "I'm gonna leave")], spoken(1, "I'm gonna leave"))
        self.assertEqual((got["missing"], got["beside"]), (2, 2))
        got = self.counted([(1, 3, "Light a very old lantern")], [(1, 3, "Light old lamps")])
        self.assertEqual((got["missing"], got["beside"]), (2, 0))
        got = self.counted([(1, 3, "Go to those very old boats")], [(1, 3, "Go two old boats")])
        self.assertEqual((got["missing"], got["beside"]), (2, 2))
        got = self.counted([(1, 3, "Light the old lantern now")], [(1, 3, "Light the lantern then")])
        self.assertEqual((got["missing"], got["beside"]), (1, 0))

    def test_a_caption_with_only_other_words_is_not_gone(self):
        got = self.counted([(1, 3, "Come here now"), (5, 6, "Boat")], [(1, 3, "Leave"), (5, 6, "Boat")])
        self.assertEqual((got["missing"], got["where"]), (2, {"whole": 0, "part": 2}))

    def test_a_short_overlap_is_none(self):
        got = self.counted([(1, 3, "Light it"), (2.9, 5, "Hang the lantern")], [(1, 3, "Light it")])
        self.assertEqual((got["empty"], got["together"]), (3, 0))
        got = self.counted([(1, 3, "Light it"), (10, 12, "Hang lanterns"), (20, 21, "Go")], [(1, 9, "Light it"), (20, 21, "Go")])
        self.assertEqual(got["empty"], 2)

    def test_words_without_a_time_are_left_out_and_counted(self):
        heard = [*spoken(1, "Light the"), [None, None, "old", None], *spoken(2, "lantern")]
        got = self.counted([(1, 3, "Light the old lantern")], [(1, 3, "Light the lantern")], heard)
        self.assertEqual((got["heard"]["neither"], got["untimed"]), (1, 1))

    def test_the_dialogue_styles_can_be_named(self):
        one = self.one([(1, 3, "Light the lantern")], [(1, 3, "Light the lantern")], captions_styles=["Default"],
                       subtitles_styles=["Default"])  # fmt: skip
        for name in ("captions", "subtitles"):
            with open(self.dir / one[name], "a") as out:
                out.write("Dialogue: 0,0:00:01.00,0:00:03.00,Sign,,0,0,0,,Lantern shop\n")
        self.assertEqual((self.run_it(one)["total"]["words"], self.run_it(one)["total"]["missing"]), (3, 0))
        for name in ("captions_styles", "subtitles_styles"):
            self.assertEqual(self.run_it({k: v for k, v in one.items() if k != name})[0], 2)
            self.assertEqual(self.run_it(one | {name: 5}), (2, "error: invalid_plan\n"))
        self.assertEqual(self.run_it(one | {"caption_styles": []}), (2, "error: invalid_plan\n"))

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
        """By 4 seconds, and one of ours is far off. One caption loses a word and another one is gone."""
        captions = [(n * 5, n * 5 + 2, f"Word{n} alpha{n} beta{n}.") for n in range(1, 30)]
        shown = [(a + 4, b + 4, text) for a, b, text in captions]
        shown[8] = (*shown[8][:2], "Word9 alpha9.")
        shown[28] = (shown[28][0] + 30, shown[28][1] + 30, shown[28][2])
        got = self.counted(captions, shown[:14] + shown[15:], [w for a, _, text in captions for w in spoken(a + 4, text)])
        self.assertEqual((got["missing"], got["heard"]["first"], got["empty"], got["shifts"]), (4, 4, 3, [[4000, 28]]))

    def test_the_causes_add_up_and_shows_stay_apart(self):
        a = self.one([(1, 3, "Oh, light the lantern")], [(1, 3, "Light the lantern")], spoken(1, "Oh light the lantern"))
        b = self.one([(1, 3, "Hang the lantern"), (5, 6, "Now")], [(5, 6, "Now")], show=2)
        got = self.run_it(a, b, a)
        self.assertEqual([got["shows"][n]["missing"] for n in ("1", "2")], [2, 3])
        total = got["total"]
        self.assertEqual((total["missing"], sum(total["heard"].values()), sum(total["where"].values()),
                          sum(total["gaps"].values())), (5, 5, 5, 5))  # fmt: skip
        self.assertEqual(sum(x["words"] for x in total["kinds"]), 5)

    def test_missing_words_are_counted_against_translation_dialogue_in_video_time(self):
        captions = [(0, 1, "Wait."), (5, 6, "Hang the lantern."), (10, 11, "Take the boat."), (15, 16, "Go.")]
        shown = [(2, 3, "Wait."), (17, 18, "Go.")]
        one = self.one(captions, shown)
        translation = self.dir / "translation.ass"
        translation.write_text(ass((7, 8, "A translated line."), (12, 13, "♫ A song ♫")))
        translated = one | {"translation": translation.name, "translation_styles": ["Default"]}
        unknown = self.one(captions, shown, show=2)
        report = self.run_it(translated, unknown)
        self.assertEqual(report["shows"]["1"]["shifts"], [[2000, 2]])
        self.assertEqual(report["total"]["missing"], 12)
        self.assertEqual(report["shows"]["1"]["translation"],
                         {"episodes": 1, "with_dialogue": 3, "without_dialogue": 3, "unmeasured": 0})
        self.assertEqual(report["shows"]["2"]["translation"],
                         {"episodes": 0, "with_dialogue": 0, "without_dialogue": 0, "unmeasured": 6})
        self.assertEqual(report["total"]["translation"],
                         {"episodes": 1, "with_dialogue": 3, "without_dialogue": 3, "unmeasured": 6})
        self.assertNotIn("translation", self.run_it(one)["total"])
        self.assertEqual(self.run_it(one | {"translation_styles": ["Default"]}), (2, "error: invalid_plan\n"))

    def test_what_is_refused(self):
        self.assertEqual(self.run_it(), (2, "error: invalid_plan\n"))
        self.assertEqual(self.run_it({"show": 1}), (2, "error: invalid_plan\n"))
        one = self.one([(1, 3, "Light the lantern")], [(1, 3, "Light")])
        self.assertEqual(self.run_it(one | {"first": "gone lantern"}), (2, "error: unreadable_file\n"))
        (self.dir / one["first"]).write_text('[[1, "lantern"]]')
        self.assertEqual(self.run_it(one), (2, "error: invalid_words\n"))
        (self.dir / one["first"]).write_text('[[1, Infinity, "lantern", 0.9]]')
        self.assertEqual(self.run_it(one), (2, "error: invalid_words\n"))


if __name__ == "__main__":
    unittest.main()
