"""Synthetic facts only. No provider, wiki or caption reads."""

import unittest
from dataclasses import replace

from tools import study_local_hints as hints
from tools.study_term_retrieval import Source, Term


class WikiSignals(unittest.TestCase):
    def setUp(self):
        names = Source("catalog", "1", "r1")
        self.source = Source("synthetic", "private", "v1")
        self.terms = [Term(i, "S", "en", 1, 9, text, 1, "approved", names)
                      for i, text in enumerate(("Alden", "Mira", "Vale", "Tavi"), 1)]
        self.args = dict(show="S", dub="en", episode=4, terms=self.terms, hearing=[], corrections=[],
                         live={names}, transcripts={}, lines=[hints.Span(0, 10, "Alden Alden Vale Tavi"),
                                                             hints.Span(10, 20, "Mira")])
        self.limit = dict(budget=2, count=lambda p: len(p.split()))

    def facts(self):
        return dict(fact_sources={self.source},
                    relations=[hints.Relation("S", "en", 2, 3, 4, self.source)],
                    appearances=[hints.Appearance("S", "en", 4, 4, 5, 3, self.source)])

    def run_trial(self, **changes):
        return hints.replay(**(self.args | self.facts() | self.limit | changes), window=(10, 20))

    def test_signals_compete_for_only_the_remaining_slot(self):
        result = self.run_trial()
        self.assertEqual(result["local"], ("Mira", "Alden"))
        self.assertEqual(result["relationship"], ("Mira", "Vale"))
        self.assertEqual(result["appearance"], ("Mira", "Tavi"))
        self.assertEqual(result["history"], result["local"])
        for key in ("relationship", "appearance"):
            self.assertEqual(self.run_trial(budget=1)[key], ("Mira",))
            self.assertEqual(self.run_trial(lines=[])[key], ())

    def test_fact_permission_is_separate_from_page_name_permission(self):
        for allowed in (set(), {replace(self.source, revision="old")}):
            result = self.run_trial(fact_sources=allowed, live=self.args["live"] | {self.source})
            self.assertEqual(result["relationship"], result["local"])
            self.assertEqual(result["appearance"], result["local"])

    def test_no_future_out_of_range_or_cross_scope_facts(self):
        for field, arm in (("relations", "relationship"), ("appearances", "appearance")):
            fact = self.facts()[field][0]
            for change in (dict(known=5), dict(known=0), dict(show="other"), dict(dub="alt")):
                result = self.run_trial(**{field: [replace(fact, **change)]})
                self.assertEqual(result[arm], result["local"])
        for ep in (3, 6):
            result = self.run_trial(episode=ep)
            self.assertEqual(result["appearance"], result["local"])

    def test_no_ambiguous_anchor_target_or_second_hop(self):
        for term in self.terms[1:]:
            result = self.run_trial(terms=[*self.terms, replace(term, identity=5)])
            arm = "appearance" if term.identity == 4 else "relationship"
            self.assertEqual(result[arm], result["local"])
        rel = self.facts()["relations"][0]
        result = self.run_trial(relations=[rel, replace(rel, anchor=3, target=4)], budget=3)
        self.assertEqual(result["relationship"], ("Mira", "Vale", "Alden"))

    def test_labelled_comparisons_both_start_from_local(self):
        plan = dict(self.args, **self.facts(), windows=[(10, 20)])
        frozen = hints.freeze([plan], **self.limit)
        report, = hints.coverage(frozen, [(("S", "en", 4, 10, 20), {"Vale", "Tavi"})])
        for key in ("relationship", "appearance"):
            self.assertEqual(report[key]["gained"], 1)
            self.assertEqual(report[key]["displaced"], 0)
        harm, = hints.coverage(frozen, [(("S", "en", 4, 10, 20), {"Alden"})])
        for key in ("relationship", "appearance"):
            self.assertEqual(harm[key]["displaced"], 1)
        self.assertNotIn("private", str(report))

    def test_no_reordering_inside_direct_matches(self):
        result = self.run_trial(lines=[hints.Span(10, 20, "Alden Alden Mira Vale Tavi")], budget=1)
        self.assertEqual(result["relationship"], result["local"])
        self.assertEqual(result["appearance"], result["local"])
