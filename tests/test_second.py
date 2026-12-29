"""C31: a second hearing with names corrects the first at a name, and nowhere else. All made up."""

import random
import unittest

from captionarr import render
from captionarr.recognition import Word
from captionarr.repair import Answer, Candidate, Line, Question, Reading, Unavailable, readings, settle
from captionarr.second import OTHER, REASON, Names, Spelled, Translated, doubts, near
from tests.test_names import said
from tests.test_recognition import Fresh

SENT = ("Orrin", "Sable of Harbor", "José", "O'Shea")


def found(first, second, sent=SENT):
    return [(d.first, d.last, d.candidates[0].text) for d in doubts(said(first), said(second), sent)]


class Doubts(unittest.TestCase):
    def test_a_name_in_place_of_other_words_is_a_doubt(self):
        self.assertEqual(found("Go orange now", "Go Orrin now"), [(1, 1, "Orrin")])
        self.assertEqual(found("Go or in now", "Go Orrin now"), [(1, 2, "Orrin")])
        self.assertEqual(found("Go oranges ship", "Go Orrin's ship"), [(1, 1, "Orrin's")])
        self.assertEqual(found("Go orange now", "Go Orrin never now"), [(1, 1, "Orrin never")])

    def test_nothing_is_added_or_removed_and_long_stretches_stay(self):
        for first, second in (
            ("Go now", "Go Orrin now"), ("Go orange now", "Go now"), ("Go - now", "Go Orrin now"),
            ("Go one two three four five now", "Go Orrin now"), ("Go orange now", "Go Orrin so far now"),
        ):  # fmt: skip
            with self.subTest(second=second, first=first):
                self.assertEqual(found(first, second), [])

    def test_only_a_sent_name_counts_and_a_small_part_of_one_does_not(self):
        self.assertEqual(found("Go orange now", "Go Brakka now"), [])
        self.assertEqual(found("Go orange now", "Go of now"), [])
        self.assertEqual(found("Go able now", "Go Sable now"), [(1, 1, "Sable")])
        self.assertEqual(found("Go orange now", "Go Orrin now", ()), [])

    def test_case_marks_accents_and_a_possessive_are_no_difference(self):
        for first, second in (("Go orrin now", "Go Orrin! now"), ("Go Jose now", "Go José now"),
                              ("Go O’Shea now", "Go O'Shea now"), ("Go Orrin now", "Go Orrin's now"),
                              ("Go José now", "Go José now")):  # fmt: skip
            with self.subTest(second=second):
                self.assertEqual(found(first, second), [])

    def test_accents_and_inner_apostrophes_are_found_and_kept(self):
        self.assertEqual(found("Go hosay now", "Go José, now"), [(1, 1, "José")])
        self.assertEqual(found("Go oh shay now", "Go O'Shea now"), [(1, 2, "O'Shea")])

    def test_a_stammer_stays_and_a_wrong_name_behind_one_is_found(self):
        self.assertEqual(found("Go O-Orrin! now", "Go Orrin now"), [])
        self.assertEqual(found("Go Orrin-like now", "Go Orrin like now"), [])
        self.assertEqual(found("Go O-Oren! now", "Go O-Orrin! now"), [(1, 1, "O-Orrin")])

    def test_a_word_in_pieces_is_one_word(self):
        first = [Word(" Go", 0, 0.4), Word(" oran", 0.5, 0.7), Word("-ge", 0.7, 0.9), Word(" now", 1, 1.4)]
        self.assertEqual([(d.first, d.last) for d in doubts(first, said("Go Orrin now"), SENT)], [(1, 2)])

    def test_doubts_never_overlap_and_the_same_input_gives_the_same(self):
        rng, pool = random.Random(206), "Orrin orange or in go now - José's Sable. of, never".split()
        for _ in range(500):
            a, b = (said(" ".join(rng.choices(pool, k=rng.randrange(20)))) for _ in range(2))
            got = doubts(a, b, SENT)
            self.assertEqual(got, doubts(a, b, SENT))
            self.assertTrue(all(x.last < y.first for x, y in zip(got, got[1:], strict=False)))
            self.assertTrue(all(0 <= d.first <= d.last < len(a) and d.candidates[0].text for d in got))

    def test_nothing_private_is_printed(self):
        self.assertNotIn("Orrin", repr(doubts(said("Go orange now"), said("Go Orrin now"), SENT)))


class Chosen(Fresh):
    def read(self, first, second):
        transcript = self.heard(words=said(first))
        self.decisions = settle(self.store, transcript, doubts(said(first), said(second), SENT), Names())
        got = readings(self.store, transcript, self.decisions)
        return " ".join(s.text.strip() for s in render.shown(said(first), readings=got))

    def results(self):
        return [self.store._one("SELECT result FROM decision WHERE id = ?", n)["result"] for n in self.decisions]

    def test_the_marks_of_the_first_hearing_stay(self):
        self.assertEqual(self.read("Is it Orange?", "Is it Orrin."), "Is it Orrin?")
        self.assertEqual(self.read("It is Orange.", "It is Orrin,"), "It is Orrin.")
        self.assertEqual(self.read('Say "orange", now.', "Say Orrin! now."), 'Say "Orrin", now.')
        self.assertEqual(self.read("It is hosay's.", "It is José's"), "It is José's.")

    def test_only_one_word_for_one_word_is_taken_and_the_rest_is_left_open(self):
        self.assertEqual(self.read("Go orange now", "Go Orrin now"), "Go Orrin now")
        self.assertEqual(self.results(), ["replaced"])
        for first, second in (
            ("I said no Orange", "I said yes Orrin"), ("I saw no Orange", "I saw Orrin"),
            ("I never liked Orange", "I always loved Orrin"), ("Go or in now", "Go Orrin now"),
            ("Go orange now", "Go Orrin never now"), ("Go so. Orange now", "Go Orrin now"),
        ):  # fmt: skip
            with self.subTest(first):
                self.assertEqual(self.read(first, second), first)
                self.assertEqual(self.results(), ["unavailable"])  # which the last check lists for review

    def test_pieces_of_a_word_are_one_word(self):
        words = [Word(" oran", 0.5, 0.7), Word("-ge", 0.7, 0.9)]
        transcript = self.heard(words=words)
        decisions = settle(self.store, transcript, doubts(words, said("Orrin"), SENT), Names())
        self.assertEqual([(r.first, r.last, r.text) for r in readings(self.store, transcript, decisions)],
                         [(0, 1, "Orrin")])  # fmt: skip

    def test_it_never_answers_another_question(self):
        glossary, hearing = Candidate("Orrin", "glossary"), Candidate("Orrin", "hearing")
        for options in ((glossary,), (hearing, glossary), ()):
            with self.subTest(options=len(options)), self.assertRaises(Unavailable):
                Names().choose(Question("", "orange", "", "", options, ()))
        self.assertIsInstance(Names().choose(Question("", "orange", "", "", (hearing,), ())), Answer)


class ByTranslation(Fresh):
    def read(self, first, second, *lines, sent=SENT):
        transcript = self.heard(words=said(first))
        found = doubts(said(first), said(second), sent, others=True)
        self.decisions = settle(self.store, transcript, found, Translated(sent), translation=[Line(0, 99, x) for x in lines])
        got = readings(self.store, transcript, self.decisions)
        self.results = [self.store._one("SELECT result FROM decision WHERE id = ?", n)["result"] for n in self.decisions]
        return " ".join(s.text.strip() for s in render.shown(said(first), readings=got))

    def test_places_without_a_name_are_doubts_only_when_asked_for(self):
        first, second = said("Go orange now, bold night"), said("Go Orrin now, old knight")
        self.assertEqual([d.reason for d in doubts(first, second, SENT)], [REASON])
        self.assertEqual([d.reason for d in doubts(first, second, SENT, others=True)], [REASON, OTHER])
        for a, b in (("Go now", "Go on now"), ("Go on now", "Go now"), ("Go - now", "Go on now"), ("Go on now", "Go - now")):
            with self.subTest(a, b=b):
                self.assertEqual(doubts(said(a), said(b), SENT, others=True), ())

    def test_the_hearing_that_shares_more_with_the_lines_wins(self):
        line = "An old knight came."
        self.assertEqual(self.read("The bold night came.", "The old knight came.", line), "The old knight came.")
        self.assertEqual(self.read("The old knight came.", "The bold night came.", line), "The old knight came.")
        self.assertEqual(self.results, ["kept"])
        # Each word counts once, however often it is said
        self.assertEqual(self.read("silver castle", "dragon", "Dragon, dragon! A silver castle!"), "silver castle")
        # A simple ending is no difference, and common words say nothing
        self.assertEqual(self.read("sheep", "ships", "The ship!"), "ships")
        self.assertEqual(self.read("sheep", "what", "What is that?"), "sheep")

    def test_where_the_lines_say_nothing_only_clearly_other_words_are_taken(self):
        for lines in ((), ("Nothing shared",)):
            with self.subTest(lines=lines):
                self.assertEqual(self.read("we go home", "green elephants", *lines), "green elephants")
                self.assertEqual(self.read("maybe later on", "may be later on", *lines), "maybe later on")
                self.assertEqual(self.read("sheep", "elephants", *lines), "sheep")

    def test_a_sent_name_that_the_lines_do_not_have_is_no_evidence(self):
        self.assertEqual(self.read("thank you all", "Orrin Orrin", "Something else"), "thank you all")
        self.assertEqual(self.results, ["unavailable"])  # stays open for a person
        self.assertEqual(self.read("or in here", "Orrin here", "Orrin!"), "Orrin here")
        # Without any line there is nothing to compare it with
        self.assertEqual(self.read("thank you all", "Orrin Orrin"), "Orrin Orrin")

    def test_an_accent_is_no_difference(self):
        for name in ("José José", "Jose Jose"):
            with self.subTest(name):
                self.assertEqual(self.read("thank you all", name, "Something else"), "thank you all")
                for line in ("José!", "Jose!"):
                    self.assertEqual(self.read("ho say here", f"{name} here", line), f"{name} here")

    def test_a_name_that_is_also_a_common_word_is_seen_by_its_capital(self):
        sent = ("Will", "Orrin")
        self.assertEqual(self.read("thank you all", "Will Marrow", "Something else", sent=sent), "thank you all")
        self.assertEqual(self.read("thank you all", "Will Marrow", "Will Marrow!", sent=sent), "Will Marrow")
        self.assertEqual(self.read("thank you all", "it will rain", "Something else", sent=sent), "it will rain")

    def test_one_word_for_one_at_a_name_is_taken_whatever_the_lines_say(self):
        self.assertEqual(self.read("Go orange now", "Go Orrin now", "An orange!"), "Go Orrin now")

    def test_the_names_are_part_of_what_decides(self):
        self.assertEqual(Translated(SENT).name, Translated(reversed(SENT)).name)
        self.assertNotEqual(Translated(SENT).name, Translated(SENT[:1]).name)
        self.assertNotIn("Orrin", Translated(SENT).name)
        with self.assertRaises(Unavailable):
            Translated(SENT).choose(Question("", "orange", "", OTHER, (Candidate("apple", "glossary"),), ()))


class NearSpellings(Fresh):
    def read(self, first, *lines, sent=SENT, taken=()):
        transcript = self.heard(words=said(first))
        found = near(said(first), sent, taken)
        self.decisions = settle(self.store, transcript, found, Spelled(), translation=[Line(0, 99, x) for x in lines])
        got = readings(self.store, transcript, self.decisions)
        self.results = [self.store._one("SELECT result FROM decision WHERE id = ?", n)["result"] for n in self.decisions]
        return " ".join(s.text.strip() for s in render.shown(said(first), readings=got))

    def test_a_nearly_right_name_that_the_line_has_is_written_as_sent(self):
        self.assertEqual(self.read("Go Orin, now", "Orrin, go!"), "Go Orrin, now")
        self.assertEqual(self.read("It is Orin's ship", "Orrin's ship"), "It is Orrin's ship")
        self.assertEqual(self.read("Go Sabel now", "Sable, go!"), "Go Sable now")  # a part of a longer name
        self.assertEqual(self.read("Go Josa now", "Jose, go!"), "Go José now")  # spelled as sent, not as in the line

    def test_without_the_name_in_the_line_it_stays_and_is_no_work_for_a_person(self):
        for lines in ((), ("Go now!",), ("Orin and Orrin!",)):  # the last one has what was heard too
            with self.subTest(lines=lines):
                self.assertEqual(self.read("Go Orin now", *lines), "Go Orin now")
                self.assertEqual(self.results, ["kept"])

    def test_only_one_word_with_a_capital_that_is_like_one_sent_name(self):
        line = "Orrin Orine Bob Sable!"
        for first, sent in (("go orin now", SENT), ("Go Orrin now", SENT), ("Go Orange now", SENT), ("Go Orin-san now", SENT),
                            ("Go Orin now", ("Orrin", "Orine")), ("Go Bab now", ("Bob",)), ("Go Orin now", ())):  # fmt: skip
            with self.subTest(first, sent=sent):
                self.assertEqual(self.read(first, line, sent=sent), first)
                self.assertEqual(self.results, [])

    def test_a_word_that_sounds_the_same_is_near_however_it_is_spelled(self):
        for heard, name in (("Madame", "Motum"), ("Biscay", "Piisuke"), ("Fillips", "Philibbs")):
            with self.subTest(heard):
                self.assertEqual(self.read(f"Go {heard}, now", f"{name}, go!", sent=(name,)), f"Go {name}, now")
                self.assertEqual(self.read(f"Go {heard}, now", "Go now!", sent=(name,)), f"Go {heard}, now")
        self.assertEqual(self.read("Go Dana now", "Tino, go!", sent=("Tino",)), "Go Dana now")  # two sounds are too few
        self.assertEqual(self.read("Go Biscay now", "Piisuke Paska!", sent=("Piisuke", "Paska")), "Go Biscay now")

    def test_a_word_that_is_spelled_like_one_name_and_sounds_like_another(self):
        found = near(said("Go Marten now"), ("Marzen", "Merdun"))
        self.assertEqual([c.text for c in found[0].candidates], ["Marzen", "Merdun"])
        for name in ("Marzen", "Merdun"):
            self.assertEqual(self.read("Go Marten now", f"{name}!", sent=("Marzen", "Merdun")), f"Go {name} now")

    def test_a_place_that_was_corrected_already_is_left_alone(self):
        self.assertEqual(self.read("Go Orin now Orin", "Orrin!", taken=[Reading(1, 1, "Vess")]), "Go Orin now Orrin")

    def test_it_never_answers_another_question(self):
        for options in ((), (Candidate("Orrin", "hearing"),), (Candidate("Orrin", "glossary"), Candidate("Vess", "hearing"))):
            with self.subTest(options=len(options)), self.assertRaises(Unavailable):
                Spelled().choose(Question("", "Orin", "", "", options, ("Orrin!",)))


if __name__ == "__main__":
    unittest.main()
