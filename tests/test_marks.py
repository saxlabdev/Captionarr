"""Full stops where the first hearing wrote none: only marks and capitals of a second one count. All made up."""

import unittest

from captionarr import marks, render, repair
from captionarr.recognition import Word
from tests.test_recognition import Fresh

PLAIN = [f"w{n}" for n in range(60)]  # one long stretch
GOOD = [w.capitalize() if n % 6 == 0 else w + "." if n % 6 == 5 else w for n, w in enumerate(PLAIN)]

READ = ["w0", *GOOD[1:-1], "w59"]  # what stands before and after the part is not compared, so its two edges stay


def said(words, chunk=0, start=0.0):
    return [Word(" " + w, start + n * 0.5, start + n * 0.5 + 0.4, 0.5, chunk) for n, w in enumerate(words)]


def text(first, second, taken=()):
    """The first hearing as it is read with the marks of the second one."""
    words = said(first)
    out = [w.text.strip() for w in words]
    for d in marks.doubts(words, said(second), marks.parts(words), taken):
        out[d.first : d.last + 1] = [d.candidates[0].text]
    return out


class Parts(unittest.TestCase):
    def test_only_more_than_forty_words_without_an_end_are_heard_again(self):
        self.assertEqual(marks.parts(said([*PLAIN[:39], "end."])), ())
        self.assertEqual(marks.parts(said(PLAIN[:40])), ())
        self.assertEqual([(p.first, p.last) for p in marks.parts(said(PLAIN[:41]))], [(0, 40)])
        for end in ("so.", "so!", "so?”", "so…"):
            with self.subTest(end):
                self.assertEqual(marks.parts(said([*PLAIN[:30], end, *PLAIN[:30]])), ())

    def test_a_title_ends_no_sentence_and_the_word_with_the_end_belongs_to_the_part(self):
        found = marks.parts(said(["Go.", *PLAIN[:30], "Mr.", *PLAIN[:30], "now.", "Yes."]))
        self.assertEqual([(p.first, p.last) for p in found], [(1, 62)])

    def test_the_time_reaches_a_little_over_the_words_and_never_into_the_next(self):
        words = [*said(["Go."]), *said(PLAIN, start=10.0), *said(["Yes."], start=40.0)]
        (one,) = marks.parts([*words[:-2], Word(" now.", 39.5, 39.9, 0.5, 0), words[-1]])
        self.assertAlmostEqual(one.start, 9.5)
        self.assertAlmostEqual(one.end, 39.95)

    def test_a_very_long_one_is_cut_at_the_widest_pause(self):
        words = said([f"w{n}" for n in range(1200)])  # ten minutes
        words = words[:400] + [Word(w.text, w.start + 3, w.end + 3, 0.5, 0) for w in words[400:]]
        found = marks.parts(words)
        self.assertEqual((found[0].first, found[0].last, found[1].first, found[-1].last), (0, 399, 400, 1199))
        self.assertTrue(all(0 < p.end - p.start <= marks.MOST + 1 for p in found))
        self.assertTrue(all(a.end <= b.start and a.last + 1 == b.first for a, b in zip(found, found[1:], strict=False)))

    def test_words_without_a_time_are_left_alone(self):
        self.assertEqual(marks.parts([Word(" " + w, None, None, 0.5, 0) for w in PLAIN]), ())
        self.assertEqual(marks.parts([]), ())


class Doubts(unittest.TestCase):
    def test_marks_and_capitals_come_from_the_second_hearing(self):
        self.assertEqual(text(PLAIN, GOOD), READ)
        commas = [w + "," if n % 3 == 0 else w for n, w in enumerate(PLAIN)]
        self.assertEqual(text(commas, GOOD), READ)

    def test_a_word_is_never_changed_added_or_removed(self):
        for at, other in ((8, ["other"]), (8, []), (8, ["w8", "more"]), (5, ["other."]), (6, ["Other"])):
            with self.subTest(at=at, other=other):
                got = text(PLAIN, [*GOOD[:at], *other, *GOOD[at + 1 :]])
                self.assertEqual([w.strip(".").lower() for w in got], PLAIN)

    def test_a_mark_needs_the_same_words_on_both_sides(self):
        got = text(PLAIN, [*GOOD[:6], "Other", *GOOD[7:]])  # the word after the full stop is another one
        self.assertEqual(got[5:7], ["w5", "w6"])
        self.assertEqual(got[11:13], ["w11.", "W12"])
        got = text(PLAIN, [*GOOD[:6], "Well", *GOOD[6:]])  # a word more stands between them
        self.assertEqual(got[5:7], ["w5", "w6"])

    def test_the_words_around_a_correction_stay_as_they_are(self):
        got = text(PLAIN, GOOD, taken=[repair.Reading(5, 5, "Orrin")])
        self.assertEqual(got[4:7], ["w4", "w5", "w6"])
        self.assertEqual(got[11:13], ["w11.", "W12"])

    def test_a_second_hearing_without_ends_changes_nothing(self):
        self.assertEqual(text(PLAIN, [w + "," for w in PLAIN]), PLAIN)
        half = [*GOOD[:12], *(w + "," for w in PLAIN[12:])]  # good at first, and then it has none for 48 words
        got = text(PLAIN, half)
        self.assertEqual((got[5:7], got[14:]), (["w5.", "W6"], PLAIN[14:]))

    def test_every_part_is_compared_with_its_own_piece(self):
        words = [*said([*PLAIN, "stop."]), *said([*PLAIN, "stop."], start=100.0)]
        again = [*said([*GOOD, "stop."], chunk=0), *said([*PLAIN, "stop."], chunk=1, start=100.0)]
        found = marks.doubts(words, again, marks.parts(words))
        self.assertTrue(found)
        self.assertLess(max(d.last for d in found), 61)

    def test_a_word_in_pieces_is_one_word_and_other_marks_stay_with_it(self):
        first, second = [*PLAIN[:20], "five", *PLAIN[20:]], [*GOOD[:20], "Five", *GOOD[20:]]
        a, b = said(first), said(second)
        a.insert(21, Word("-star", a[20].end, a[20].end + 0.05, 0.5, 0))
        b.insert(21, Word("-star?”", b[20].end, b[20].end + 0.05, 0.5, 0))
        found = {(d.first, d.last): d.candidates[0].text for d in marks.doubts(a, b, marks.parts(a))}
        self.assertEqual(found[20, 21], "Five-star?”")


class Settled(Fresh):
    def test_the_decisions_give_the_marks_and_the_words_keep_their_times(self):
        words = said([w + "," if n % 4 == 0 else w for n, w in enumerate(PLAIN)])
        transcript = self.heard(words=words)
        asked = marks.doubts(words, said(GOOD), marks.parts(words))
        decisions = repair.settle(self.store, transcript, asked, marks.Marks())
        shown = render.shown(words, readings=repair.readings(self.store, transcript, decisions))
        self.assertEqual([s.text for s in shown], READ)
        self.assertEqual([(s.start, s.end) for s in shown], [(w.start, w.end) for w in words])
        self.assertEqual(repair.settle(self.store, transcript, asked, marks.Marks()), decisions)

    def test_it_answers_no_other_question(self):
        asked = repair.Question("", "orange", "", "", (repair.Candidate("Orrin", "hearing"),), ())
        with self.assertRaises(repair.Unavailable):
            marks.Marks().choose(asked)


if __name__ == "__main__":
    unittest.main()
