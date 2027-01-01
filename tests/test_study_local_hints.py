"""Synthetic selection only. No model, reference captions or provider calls."""

import unittest
from dataclasses import replace

from tools.study_local_hints import Span, compare, coverage, freeze, replay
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


class Coverage(unittest.TestCase):
    def setUp(self):
        self.source = Source("private-provider", "1", "v1")
        self.a = Term(1, "Private Show", "en", 1, 12, "Alden", 1, "approved", self.source)
        self.b = replace(self.a, identity=2, preferred="Mira")
        self.plan = dict(show=self.a.show, dub="en", episode=4, terms=[self.a, self.b],
                         lines=[Span(0, 10, "Alden Alden"), Span(10, 20, "Mira")],
                         hearing=[], windows=[(10, 20)], corrections=[], live={self.source}, transcripts={})
        self.key = (self.a.show, "en", 4, 10, 20)

    def freeze(self, *plans):
        return freeze(plans, budget=1, count=lambda prompt: len(prompt.split()))

    def test_opposing_results_stay_separate_and_private(self):
        other = dict(self.plan, dub="alt", terms=[replace(t, dub="alt") for t in (self.a, self.b)])
        third = dict(self.plan, show="Other", terms=[replace(t, show="Other") for t in (self.a, self.b)])
        frozen = self.freeze(self.plan, other, third)
        self.plan["lines"].clear()
        labels = [(("Other", "en", 4, 10, 20), set()),
                  (("Private Show", "alt", 4, 10, 20), {"Alden"}), (self.key, {"Mira"})]
        reports = coverage(frozen, labels)
        self.assertEqual([r["local"]["coverage"] for r in reports], [1, 0, None])
        self.assertEqual([r["local"]["gained"] for r in reports], [1, 0, 0])
        self.assertEqual([r["local"]["displaced"] for r in reports], [0, 1, 0])
        self.assertEqual(reports[2]["local"]["unrelated"], 1)
        for word in ("Private", "Other", "alt", "Mira", "Alden"):
            self.assertNotIn(word, str(reports))
            self.assertNotIn(word, repr(frozen))

    def test_missing_labels_are_not_negatives_and_rates_use_totals(self):
        plan = dict(self.plan, windows=[(0, 10), (10, 20), (20, 30)])
        answers = [(self.key, {"Mira", "Alden"}), (("Private Show", "en", 4, 0, 10), {"Alden"})]
        report, = coverage(self.freeze(plan), answers)
        self.assertEqual((report["windows"], report["unlabelled"], report["relevant"]), (3, 1, 3))
        self.assertEqual(report["local"]["coverage"], 2/3)
        self.assertEqual(report["local"]["unrelated"], 0)
        self.assertEqual(report["history"]["gained"], 0)

    def test_missing_translation_and_missing_answers_remain_visible(self):
        frozen = self.freeze(dict(self.plan, lines=[]))
        report, = coverage(frozen, [(self.key, {"Mira"})])
        self.assertEqual(report["no_translation"], 1)
        for arm in ("episode", "local", "history"):
            self.assertEqual(report[arm]["empty"], 1)
            self.assertEqual(report[arm]["coverage"], 0)
        unknown, = coverage(frozen, [])
        self.assertIsNone(unknown["episode"]["coverage"])
        self.assertEqual(unknown["unlabelled"], 1)

    def test_duplicate_or_unmatched_inputs_are_refused(self):
        with self.assertRaises(ValueError):
            self.freeze(self.plan, self.plan)
        for windows in ([], [(0, 5), (0, 5)], [(0, 5), (4, 8)]):
            with self.assertRaises(ValueError):
                self.freeze(dict(self.plan, windows=windows))
        frozen = self.freeze(self.plan)
        for labels in ([(self.key, set())] * 2, [(self.key, "Mira")], [(self.key, {""})],
                       [(("Private Show", "en", 5, 10, 20), set())]):
            with self.assertRaises(ValueError):
                coverage(frozen, labels)

    def test_history_is_compared_to_local_even_when_it_reverses_a_gain(self):
        fix = Correction(1, "olden", 2, 3, "take", 0, 1, "Alden", "verified")
        plan = dict(self.plan, corrections=[fix], hearing=[Span(11, 12, "olden")],
                    transcripts={(self.a.show, "en", 2): ("take", ("olden",))})
        report, = coverage(self.freeze(plan), [(self.key, {"Mira"})])
        self.assertEqual(report["local"]["gained"], 1)
        self.assertEqual(report["history"]["displaced"], 1)
        self.assertEqual(report["history"]["coverage"], 0)
        self.assertEqual(report["history"]["unrelated"], 1)

    def test_generators_do_not_run_dry_across_windows_or_episodes(self):
        plan = dict(self.plan, terms=iter(self.plan["terms"]), lines=iter(self.plan["lines"]),
                    live=iter(self.plan["live"]), windows=[(10, 20), (0, 10)])
        frozen = self.freeze(plan, dict(self.plan, episode=5))
        report, = coverage(frozen, [(self.key, {"Mira"}), (("Private Show", "en", 5, 10, 20), {"Mira"})])
        self.assertEqual(report["windows"], 3)
        self.assertEqual(report["unlabelled"], 1)
        self.assertEqual(report["local"]["gained"], 2)
        with self.assertRaises(ValueError):
            coverage(frozen + frozen, [])


class PhraseHints(unittest.TestCase):
    def setUp(self):
        source = Source("catalog", "1", "v1")
        self.a = Term(1, "S", "en", 1, 12, "Alden", 1, "approved", source)
        self.b = replace(self.a, identity=2, preferred="Miravale")
        self.fix = Correction(2, "mirror veil", 2, 3, "take", 0, 2, "Miravale", "verified")
        self.plan = dict(show="S", dub="en", episode=4, terms=[self.a, self.b],
                         lines=[Span(0, 10, "Alden Alden Miravale")],
                         hearing=[Span(1, 9, "Find Mirror veil, please.")], windows=[(0, 10)],
                         corrections=[self.fix], live={source},
                         transcripts={("S", "en", 2): ("take", ("mirror", "veil"))})

    def trial(self, **changes):
        return freeze([self.plan | changes], budget=1, count=lambda prompt: len(prompt.split()))

    def test_embedded_phrase_can_help_or_displace_a_correct_hint(self):
        frozen = self.trial()
        for relevant, gained, displaced in (("Miravale", 1, 0), ("Alden", 0, 1)):
            report, = coverage(frozen, [(("S", "en", 4, 0, 10), {relevant})])
            self.assertEqual(report["history"]["gained"], 0)
            self.assertEqual(report["phrase"]["gained"], gained)
            self.assertEqual(report["phrase"]["displaced"], displaced)
            self.assertEqual(report["phrase"]["unrelated"], displaced)

    def test_phrase_requires_local_support_and_uncontested_earlier_evidence(self):
        for text in ("Find mirror veillet.", "Find mirror. Veil.", "Find anti-mirror veil.", "Find mirror veil's."):
            self.check_abstains(dict(hearing=[Span(1, 9, text)]))
        for changes in (
            dict(hearing=[Span(1, 3, "mirror"), Span(3, 8, "veil")]),
            dict(hearing=[Span(1, 11, "mirror veil")]),
            dict(lines=[Span(1, 4, "Alden Alden"), Span(11, 14, "Miravale")]),
            dict(corrections=[replace(self.fix, verified_at=4)]),
            dict(corrections=[replace(self.fix, transcript="old")]),
            dict(corrections=[self.fix, replace(self.fix, identity=1, after="Alden")]),
            dict(terms=[self.a, self.b, replace(self.a, identity=3, preferred="Veil")]),
        ):
            self.check_abstains(changes)

    def check_abstains(self, changes):
        report, = coverage(self.trial(**changes), [(("S", "en", 4, 0, 10), {"Alden"})])
        self.assertEqual(report["phrase"]["coverage"], 1, changes)

    def test_overlapping_verified_phrases_do_not_choose_an_identity(self):
        other = replace(self.fix, heard="find mirror", identity=1, after="Alden", transcript="two", episode=3)
        transcripts = self.plan["transcripts"] | {("S", "en", 3): ("two", ("find", "mirror"))}
        self.check_abstains(dict(corrections=[self.fix, other], transcripts=transcripts))
