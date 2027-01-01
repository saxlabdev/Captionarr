"""Synthetic repetitions, distinct identities and unknown repair evidence."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.test_study_ass_terms import ass, TERMS
from tools.study_concentration import summarize


class Concentration(unittest.TestCase):
    def test_aliases_across_episodes_and_distinct_repair_losses(self):
        ref = ass((1, 2, "Mira"), (3, 4, "Tavi"), (5, 6, "North Vale"))
        final = ass((1, 2, "mira"), (3, 4, "tavi"), (5, 6, "north vale"))
        repair = ass((1, 2, "mira"), (3, 4, "Tavi"))
        alias = ass((1, 2, "Lady Mira"))
        report = summarize(TERMS, [(final, ref, ref, repair), (ass((1, 2, "lady mira")), alias, alias, alias)])
        case = report["case_only"]
        self.assertEqual((case["mentions"], case["distinct"], case["largest"], case["singletons"]), (4, 3, 2, 2))
        self.assertEqual(case["largest_share"], 0.5)
        self.assertEqual(case["recurring_across_episodes"], 1)
        self.assertEqual(report["damaged"]["mentions"], 4)
        self.assertEqual(report["repair_when_damaged"], {"case_only": 1, "exact": 2, "unknown": 1})
        self.assertEqual(report["case_and_damaged"], 4)
        self.assertNotIn("Mira", json.dumps(report))

    def test_absent_and_substitution_are_losses_but_ties_are_not(self):
        ref = ass((1, 2, "Find Mira now"), (3, 4, "Tavi"), (5, 6, "Mira Mira"))
        final = ass((1, 2, "Find now"), (3, 4, "David"), (5, 6, "Mira"))
        r = summarize(TERMS, [(final, ref, ref, None)])
        self.assertEqual((r["references"], r["scorable"], r["unresolved"]), (4, 2, 2))
        self.assertEqual(r["damaged"]["mentions"], 2)
        self.assertEqual(r["final_when_damaged"], {"absent": 1, "different": 1})
        self.assertEqual(r["repair_when_damaged"], {"unknown": 2})
        self.assertIsNone(r["case_only"]["largest_share"])

    def test_same_episode_repeats_and_missing_first_hearing(self):
        ref = ass((1, 2, "Mira Mira"))
        r = summarize(TERMS, [(ass((1, 2, "mira mira")), ref, None, None)])
        self.assertEqual(r["case_only"]["recurring_across_episodes"], 0)
        self.assertEqual(r["first_unknown"], 2)
        self.assertEqual(r["damaged"]["mentions"], 0)
        self.assertIsNone(r["damage_rate"])

    def test_cli_joins_digests_and_never_prints_paths_or_spellings(self):
        tool = Path(__file__).resolve().parents[1] / "tools/study_concentration.py"
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            outputs, answers = [], []
            for i, name in enumerate(("Mira", "Lady Mira")):
                data = ass((1, 2, name.lower()))
                digest = hashlib.sha256(data).hexdigest()
                outputs.append(dict(file=f"Private{i}", sha256=digest))
                answers.append(dict(file=f"Key{i}", sha256=digest))
                (root / outputs[-1]["file"]).write_bytes(data)
                (root / answers[-1]["file"]).write_bytes(ass((1, 2, name)))
            plan, key = root / "PrivatePlan", root / "PrivateAnswers"
            plan.write_text(json.dumps(dict(episodes=outputs, names=TERMS)))
            key.write_text(json.dumps(dict(references=answers[::-1])))
            cmd = [sys.executable, tool, plan, key]
            run = subprocess.run(cmd, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(run.stdout)["case_only"]["distinct"], 1)
            self.assertNotIn(b"Mira", run.stdout)
            self.assertNotIn(b"Private", run.stdout)
            for invalid in (answers[:1], answers * 2, [dict(file="PrivateMissing", sha256="bad")]):
                key.write_text(json.dumps(dict(references=invalid)))
                run = subprocess.run(cmd, capture_output=True)
                self.assertEqual(run.returncode, 2)
                self.assertNotIn(b"Private", run.stderr)

    def test_damage_rate_uses_only_known_exact_first_hearings(self):
        ref = ass((1, 2, "Mira"), (3, 4, "Tavi"), (5, 6, "North Vale"))
        first = ass((1, 2, "Mira"), (3, 4, "Tavi"), (5, 6, "north vale"))
        final = ass((1, 2, "Mirror"), (3, 4, "Tavi"), (5, 6, "north vale"))
        r = summarize(TERMS, [(final, ref, first, None)])
        self.assertEqual((r["first_exact"], r["damaged"]["mentions"], r["damage_rate"]), (2, 1, 0.5))
        self.assertEqual(r["case_and_damaged"], 0)

    def test_prior_error_must_be_the_same_form_in_an_earlier_episode(self):
        def pair(actual, expected):
            return ass((1, 2, actual)), ass((1, 2, expected)), None, None

        episodes = [pair("mira mira", "Mira Mira"), pair("lady mira lady mira", "Lady Mira Lady Mira"),
                    pair("MIRA lady mira", "Mira Lady Mira")]
        report = summarize(TERMS, episodes, chronological=True)
        self.assertEqual(report["case_timing"], dict(first_episode=2, new_form=2, repeated_form=2))
        self.assertEqual(sum(report["case_timing"].values()), report["case_only"]["mentions"])
        self.assertNotIn("case_timing", summarize(TERMS, episodes))

    def test_exact_and_unresolved_mentions_do_not_start_error_history(self):
        exact = ass((1, 2, "Mira"))
        lower = ass((1, 2, "mira"))
        tie = ass((1, 2, "Mira Mira"))
        episodes = [(exact, exact, None, None), (lower, tie, None, None), (lower, exact, None, None)]
        report = summarize(TERMS, episodes, chronological=True)
        self.assertEqual(report["unresolved"], 2)
        self.assertEqual(report["case_timing"], dict(first_episode=1, new_form=0, repeated_form=0))

    def test_plan_order_controls_timing_even_when_answer_order_is_reversed(self):
        from tools.study_concentration import run

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            outputs, answers = [], []
            for n, name in enumerate(("Mira Mira", "Mira"), 1):
                data = ass((1, 2, name.lower()))
                digest = hashlib.sha256(data).hexdigest()
                outputs.append(dict(file=f"in{n}", sha256=digest, episode=n))
                answers.append(dict(file=f"ref{n}", sha256=digest))
                (root / f"in{n}").write_bytes(data)
                (root / f"ref{n}").write_bytes(ass((1, 2, name)))
            plan, key = root / "plan", root / "answers"
            key.write_text(json.dumps(dict(references=answers[::-1])))

            def trial(items):
                plan.write_text(json.dumps(dict(episodes=items, names=TERMS, chronological=True)))
                return run(plan, key)

            self.assertEqual(trial(outputs)["case_timing"]["repeated_form"], 1)
            for invalid in (outputs[::-1], [outputs[0], dict(outputs[1], episode=1)],
                            [dict(outputs[0], episode=True), outputs[1]]):
                with self.assertRaises(ValueError):
                    trial(invalid)
