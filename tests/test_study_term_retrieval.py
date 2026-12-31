"""Synthetic facts only. No provider calls or subtitle files."""

import unittest
from dataclasses import replace

from tools.study_term_retrieval import Correction, Form, Source, Term, candidates


class Vocabulary(unittest.TestCase):
    def setUp(self):
        self.source = Source("catalog", "17", "v2")
        self.live = {self.source}
        self.term = Term(1, "moon", "dub", 1, 12, "Mira", 1, "approved", self.source)
        self.alias = Form(1, "Star", 8, self.source)
        self.fix = Correction(1, "mirror", 8, 8, "take2", 4, 5, "Mira", "verified")
        self.transcripts = {("moon", "dub", 8): ("take2", ("a", "b", "c", "d", "mirror"))}

    def find(self, text, episode=9, terms=None, forms=None, corrections=None):
        return candidates(text, "moon", "dub", episode, [self.term] if terms is None else terms,
                          [self.alias] if forms is None else forms, [self.fix] if corrections is None else corrections,
                          self.live, self.transcripts)

    def test_new_alias_and_correction_do_not_travel_back_in_time(self):
        for ep in (2, 8, 9):
            self.assertEqual(self.find("Mira", ep), {1})
            self.assertEqual(self.find("star", ep), {1} if ep >= 8 else set())
            self.assertEqual(self.find("mirror", ep), {1} if ep > 8 else set())

    def test_reboot_dub_range_and_approval(self):
        for changes in (dict(show="reboot"), dict(dub="other"), dict(first=10), dict(last=8),
                        dict(known=10), dict(state="excluded"), dict(state="proposed")):
            self.assertFalse(self.find("Star", terms=[replace(self.term, **changes)]))
        self.assertFalse(self.find("Mira", 13))

    def test_independent_form_provenance_and_revocation(self):
        alt = Source("other", "17", "v2")
        forms = [replace(self.alias, source=alt)]
        self.assertFalse(self.find("star", forms=forms))
        self.live.add(alt)
        self.assertEqual(self.find("star", forms=forms), {1})
        self.live = {replace(self.source, revision="v3"), alt}
        self.assertFalse(self.find("star", forms=forms))
        self.live.clear()
        self.assertFalse(self.find("mirror"))

    def test_homonyms_and_shared_surnames_stay_separate(self):
        terms = [self.term, replace(self.term, identity=2, preferred="Mira Vale")]
        forms = [Form(i, "Vale", 1, self.source) for i in (1, 2)]
        self.assertEqual(self.find("vale", terms=terms, forms=forms), {1, 2})
        self.assertFalse(self.find("Myra", terms=terms, forms=forms))
        with self.assertRaises(ValueError):
            self.find("Mira", terms=[self.term, self.term])

    def test_only_verified_current_occurrences(self):
        for changes in (dict(origin="generated"), dict(origin="proposed"), dict(transcript="take1"),
                        dict(verified_at=10), dict(verified_at=7), dict(start=3), dict(stop=6), dict(start=-1), dict(stop=4), dict(after="Mina"), dict(episode=0)):
            self.assertFalse(self.find("mirror", corrections=[replace(self.fix, **changes)]))
        self.transcripts.clear()
        self.assertFalse(self.find("mirror"))
