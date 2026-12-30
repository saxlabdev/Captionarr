"""What the repair is asked about a line. All dialogue is made up."""

import unittest

from captionarr import alike
from captionarr.rewrite import GROUP, Line, question


def line(text, meant=""):
    return Line(0, 0, text, meant)


class Pairs(unittest.TestCase):
    def test_a_word_that_sounds_like_one_of_the_translation(self):
        for text, meant, want in (
            ("We crossed the brige.", "They went over the bridge.", [("brige", "bridge")]),
            ("Conan is here.", "Kounen has come.", [("Conan", "Kounen")]),
            ("He walked home.", "He walks home.", []),  # another form of the word
            ("The bridge fell.", "The bridge collapsed.", []),  # nothing sounds alike
            ("Brige bridg brigde bridje", "bridge ridge fridge badge", []),  # so many are another wording
            ("The bridge, the brige.", "The bridge.", []),  # the line has the word
            ("Orrin\u2019s brige.", "Orrin's bridge!", [("brige", "bridge")]),
            ("This is then.", "These are than.", []),  # small words say nothing
            ("The bridge fell.", "The bridge had a brige.", []),  # the translation has it as well
            ("It is the same.", "Some town down there.", []),  # "some" is a small word
            ("Take the path.", "Take the bath.", []),  # one letter of a short word is not alike
            ("A cell.", "They sell.", [("cell", "sell")]),
            ("The factory.", "The faculty.", [("factory", "faculty")]),  # they begin alike, which counts more
            ("It was thrown.", "The train.", []),
            ("A tower for Orrun.", "The power of Orrin.", [("Orrun", "Orrin"), ("tower", "power")]),
            ("Bo ran.", "Bow ran.", []),  # too short to tell
            ("We crossed.", "", []),
            ("", "Bridge", []),
        ):
            with self.subTest(text):
                self.assertEqual(alike.pairs(text, meant), want)


class Absent(unittest.TestCase):
    def test_a_name_that_only_the_translation_has(self):
        for text, meant, want in (("He went away.", "Orrin's gone, Vale. Tokyo!", ("Orrin", "Vale")), ("ORRIN\u2019S here.", "Orrin came.", ())):
            self.assertEqual(alike.marks([line(text, meant)], ["Orrin Vale"])[0].absent, want)

    def test_not_if_the_line_before_or_after_has_it(self):
        lines = [line(t, "Orrin went.") for t in ("He went.", "Orrin did.", "So.", "Then.")]
        self.assertEqual([a.absent for a in alike.marks(lines, ["Orrin"])], [(), (), (), ("Orrin",)])

    def test_an_ordinary_word_in_a_name_is_none(self):
        lines = [line("Come.", "Lantern Guard, come!"), line("Hold it.", "Hold the lantern.")]
        self.assertEqual(alike.marks(lines, ["Lantern Guard"])[0].absent, ("Guard",))
        lines = [line("Come.", "The Guard of Vale"), line("On guard!", "")]
        self.assertEqual(alike.marks(lines, ["The Guard of Vale"])[0].absent, ("Vale",))

    def test_a_title_is_no_name(self):
        lines = [line("Stop!", "Captain, King, Commander, Orrin!")]
        self.assertEqual(alike.marks(lines, ["Captain Orrin", "King Aldor", "Commander Vale"])[0].absent, ("Orrin",))

    def test_at_most_three(self):
        names = ["Orrin", "Vale", "Tamsin", "Mira"]
        self.assertEqual(alike.marks([line("Go.", " ".join(names))], names)[0].absent, ("Orrin", "Vale", "Tamsin"))

    def test_without_names_or_a_translation_nothing_is_asked(self):
        self.assertEqual(alike.marks([line("He went."), line("Go.", "Orrin.")], []), [alike.Marks()] * 2)


class Asked(unittest.TestCase):
    def test_the_question_explains_only_what_it_asks(self):
        group = [line("We crossed the brige.", "Orrin went over the bridge."), line("Run!")]
        plain = question(group, ["Orrin"])
        self.assertEqual(plain, question(group, ["Orrin"], [alike.Marks()] * 2))
        self.assertNotIn("N line", plain)
        self.assertNotIn("? line", plain)
        both = question(group, ["Orrin"], alike.marks(group, ["Orrin"]))
        self.assertIn("1R| Orrin went over the bridge.\n1N| Orrin\n1?| \"brige\" / \"bridge\"\n2 | Run!\n", both)
        self.assertIn("Never add it.", both)
        self.assertIn("Most of these are fine as they are.", both)

    def test_marks_of_the_next_request_look_across_its_edge(self):
        lines = [line("So.", "")] * (GROUP - 1) + [line("He went.", "Orrin went."), line("Orrin did.", "")]
        self.assertFalse(any(m.absent for m in alike.marks(lines, ["Orrin"])))


if __name__ == "__main__":
    unittest.main()
