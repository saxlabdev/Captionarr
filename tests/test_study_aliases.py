"""Synthetic aliases across the vocabulary and retrieval experiments."""

import unittest
from dataclasses import replace

from tools import study_term_retrieval as retrieval
from tools.study_vocabulary import PERSON, SOURCE, Refused, Vocabulary


class AliasEligibility(unittest.TestCase):
    def setUp(self):
        self.v = Vocabulary()
        self.primary = retrieval.Source("catalog", "1", "r1")
        self.other = retrieval.Source("wiki", "1", "r1")
        self.live = {self.primary, self.other}
        self.a = self.v.add("S", "en", "person", "Mira", source=self.primary, state="approved")

    def find(self, spelling, episode=8):
        return self.v.candidates("S", "en", episode, spelling, live=self.live)

    def test_agreement_with_frozen_retrieval(self):
        self.v.add_form(self.a, "Star", basis=PERSON, person=True, source=self.other, known=8)
        term = retrieval.Term(self.a, "S", "en", 1, 12, "Mira", 1, "approved", self.primary)
        alias = retrieval.Form(self.a, "Star", 8, self.other)
        for live in ({self.primary, self.other}, {self.primary}, {self.other}, set(),
                     {self.primary, replace(self.other, revision="r2")}):
            self.live = live
            for episode in (1, 7, 8, 9):
                for text in ("Star", "Mira"):
                    expected = retrieval.candidates(text, "S", "en", episode, [term], [alias], [], live, {})
                    self.assertEqual(set(self.find(text, episode)), expected)
        self.assertEqual(self.v.candidates("S", "en", 8, "Mira"), ())

    def test_merge_split_and_undo_recheck_current_permission(self):
        b = self.v.add("S", "en", "person", "Vale", source=self.other, state="approved")
        self.v.add_form(b, "Star", basis=SOURCE, source=self.other, known=8)
        self.v.merge(self.a, b, person=True)
        self.assertEqual(self.find("Star", 7), ())
        self.assertEqual(self.find("Star"), (self.a,))
        self.live.remove(self.other)
        self.assertEqual(self.find("Vale"), ())
        self.assertEqual(self.find("Star"), ())
        self.assertEqual(self.find("Mira"), (self.a,))
        self.v.split(self.a, "Vale", person=True)
        self.assertEqual(self.find("Star"), ())
        self.v.take_back(self.v.changes()[-1].revision)
        self.assertEqual(self.find("Star"), ())
        self.live.add(self.other)
        self.assertEqual(self.find("Star", 7), ())
        self.assertEqual(self.find("Star"), (self.a,))

    def test_detached_alias_keeps_its_own_date_and_source(self):
        self.v.add_form(self.a, "Star", basis=PERSON, person=True, source=self.other, known=8)
        child = self.v.split(self.a, "Star", person=True)
        self.assertEqual(self.find("Star", 7), ())
        self.assertEqual(self.find("Star"), (child,))
        self.live.remove(self.other)
        self.assertEqual(self.find("Star"), ())
        self.v.take_back(self.v.changes()[-1].revision)
        self.assertEqual(self.find("Star"), ())

    def test_invalid_or_missing_dates_and_wrong_record(self):
        before = self.v.changes()
        for args in ({}, {"known": 0}, {"known": True}, {"known": 1.5}):
            with self.assertRaises(Refused):
                self.v.add_form(self.a, "Star", basis=PERSON, person=True, **args)
        with self.assertRaises(Refused):
            self.v.add_form(self.a, "Star", basis=SOURCE, source=self.other, known=1)
        self.assertEqual(before, self.v.changes())

    def test_independent_sources_for_the_same_alias_cannot_be_split_by_text(self):
        self.v.add_form(self.a, "Star", basis=SOURCE, source=self.primary, known=9)
        self.v.add_form(self.a, "Star", basis=PERSON, person=True, source=self.other, known=7)
        self.assertEqual(self.find("Star"), (self.a,))
        self.live.remove(self.other)
        self.assertEqual(self.find("Star"), ())
        self.assertEqual(self.find("Star", 9), (self.a,))
        before = self.v.changes()
        with self.assertRaises(Refused):
            self.v.split(self.a, "Star", person=True)
        self.assertEqual(self.v.changes(), before)

    def test_local_alias_needs_no_provider_but_still_observes_its_date(self):
        b = self.v.add("S", "en", "person", "Vale")
        self.v.add_form(b, "Veil", basis=PERSON, person=True, known=8)
        self.live.clear()
        self.assertEqual(self.find("Veil", 7), ())
        self.assertEqual(self.find("Veil"), (b,))
