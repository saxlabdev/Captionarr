"""Synthetic selection only. No model, reference captions or provider calls."""

import unittest
from dataclasses import replace

from tools.study_local_hints import Span, compare, replay
from tools.study_term_retrieval import Correction, Source, Term


class LocalHints(unittest.TestCase):
    def setUp(self):
        self.source = Source("catalog", "1", "v1")
        self.a = Term(1, "S", "en", 1, 12, "Alden", 1, "approved", self.source)
        self.b = replace(self.a, identity=2, preferred="Mira")
        self.fix = Correction(2, "mirror", 2, 3, "take", 0, 1, "Mira", "verified")
        self.args = dict(show="S", dub="en", episode=4, terms=[self.a, self.b],
                         lines=[Span(0, 10, "Alden Alden"), Span(10, 20, "Mira")],
                         hearing=[], window=(10, 20), corrections=[self.fix],
                         live={self.source}, transcripts={("S", "en", 2): ("take", ("mirror",))},
                         budget=1, count=lambda prompt: len(prompt.split()))

    def run_trial(self, **changes):
        return replay(**(self.args | changes))

    def test_local_gain_and_displaced_hit_are_both_visible(self):
        result = self.run_trial()
        self.assertEqual(result["episode"], ("Alden",))
        self.assertEqual(result["local"], ("Mira",))
        self.assertEqual(result["history"], result["local"])
        gain = compare(result["episode"], result["local"], {"Mira"})
        self.assertEqual(gain, dict(relevant=1, unrelated=0, gained=1, displaced=0))
        harm = compare(result["episode"], result["local"], {"Alden"})
        self.assertEqual(harm, dict(relevant=0, unrelated=1, gained=0, displaced=1))

    def test_only_verified_earlier_evidence_inside_window_can_promote(self):
        self.args.update(hearing=[Span(10, 12, "mirror")], window=(0, 20))
        result = self.run_trial()
        self.assertEqual(result["local"], ("Alden",))
        self.assertEqual(result["history"], ("Mira",))
        for changes in (dict(verified_at=4), dict(episode=5), dict(origin="generated"), dict(transcript="stale")):
            self.assertEqual(self.run_trial(corrections=[replace(self.fix, **changes)])["history"], ("Alden",))
        for outside in (Span(20, 22, "mirror"), Span(19, 22, "mirror")):
            self.assertEqual(self.run_trial(hearing=[outside])["history"], ("Alden",))

    def test_no_translation_or_permission_and_empty_budget(self):
        for changes in (dict(lines=[]), dict(live=set()), dict(budget=0)):
            self.assertTrue(all(not names for names in self.run_trial(hearing=[Span(11, 12, "mirror")],
                                                                     **changes).values()))

    def test_ambiguity_and_ordinary_words_cannot_gain_priority(self):
        self.args.update(hearing=[Span(10, 12, "mirror")], window=(0, 20))
        other = replace(self.fix, identity=1, after="Alden")
        self.assertEqual(self.run_trial(corrections=[self.fix, other])["history"], ("Alden",))
        self.assertEqual(self.run_trial(terms=[self.a, self.b, replace(self.b, identity=3)])["history"], ("Alden",))
        lines = [Span(0, 5, "Alden hope"), Span(10, 15, "Hope")]
        result = self.run_trial(lines=lines, terms=[self.a, replace(self.b, preferred="Hope")], budget=5)
        self.assertTrue(all(names == ("Alden",) for names in result.values()))

    def test_ineligible_names_and_duplicate_ids(self):
        for changes in (dict(show="reboot"), dict(dub="alt"), dict(known=5), dict(first=5),
                        dict(last=3), dict(state="excluded"), dict(source=replace(self.source, revision="v2"))):
            result = self.run_trial(terms=[self.a, replace(self.b, **changes)])
            self.assertEqual(result["local"], ("Alden",))
        with self.assertRaises(ValueError):
            self.run_trial(terms=[self.a, self.a])

    def test_count_complete_prompt_prefix_and_stop_at_first_overflow(self):
        prompts = []
        result = self.run_trial(count=lambda p: prompts.append(p) or len(p), budget=5)
        self.assertEqual(result["episode"], ())
        self.assertEqual(result["local"], ("Mira",))
        self.assertIn(" Mira, Alden", prompts)

    def test_history_cannot_expand_the_episode_list_or_replace_an_exact_hearing(self):
        self.args.update(hearing=[Span(11, 12, "mirror")], budget=4)
        result = self.run_trial(lines=[Span(0, 10, "Alden")])
        self.assertEqual(result["history"], ("Alden",))
        exact = replace(self.b, identity=3, preferred="Mirror")
        result = self.run_trial(terms=[self.a, self.b, exact], window=(0, 20))
        self.assertEqual(result["history"], result["episode"])

    def test_local_tie_keeps_episode_order_and_abstains_on_partial_spans(self):
        self.assertEqual(self.run_trial(window=(11, 20))["local"], ("Alden",))
        result = self.run_trial(window=(0, 20), budget=2)
        self.assertEqual(result["episode"], ("Alden", "Mira"))
        self.assertEqual(result["local"], result["episode"])
        for changes in (dict(window=(10, 10)), dict(budget=-1), dict(count=lambda p: 0),
                        dict(lines=[Span(20, 15, "Mira")])):
            with self.assertRaises(ValueError):
                self.run_trial(**changes)
