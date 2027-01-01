"""Synthetic case-only trials. No model, database or network."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.fixtures.episodes.generate import ass
from tools.study_case import replay, evaluate, run


def subtitle(*lines):
    return ass([(2*i, 2*i+1, "PrivateSpeaker", line) for i, line in enumerate(lines)]).encode()


def choices(*names, exclude=(), ambiguous=()):
    return dict(approved=list(names), excluded=list(exclude), ambiguous=list(ambiguous))


class Capitalization(unittest.TestCase):
    def test_only_case_in_dialogue(self):
        data = subtitle("Find mira, then north vale.", "Try emberfall with nightguard.").replace(b"\n", b"\r\n")
        data = b"\xef\xbb\xbf" + data + b"Dialogue: 1,0:00:04.00,0:00:05.00,Sign,,0,0,0,,Visit mira.\r\n"
        new, counts = replay(data, choices("Mira", "North Vale", "Emberfall", "Nightguard"), ["Default"])
        expected = data.replace(b"Find mira", b"Find Mira").replace(b"north vale", b"North Vale")
        self.assertEqual(new, expected.replace(b"emberfall", b"Emberfall").replace(b"nightguard", b"Nightguard"))
        self.assertEqual(counts["changed"], 4)
        self.assertEqual(replay(new, choices("Mira", "North Vale"), ["Default"])[0], new)

    def test_skip_ambiguous_words_and_protected_phrases(self):
        data = subtitle("A rose of hope for king and light.", "Try may, mira and north vale.")
        terms = choices("Rose", "Hope", "King", "Light", "May", "Mira", "North", "North Vale",
                        exclude=("Mira", "North Vale"), ambiguous=("May",))
        self.assertEqual(replay(data, terms)[0], data)

    def test_blocked_component_dominates_longer_approval(self):
        data = subtitle("Try north vale.")
        self.assertEqual(replay(data, choices("North Vale", exclude=("Vale",)))[0], data)

    def test_ambiguous_forms_and_acronyms(self):
        data = subtitle("Find mira and nasa. Try mia.")
        self.assertEqual(replay(data, choices("Mira", "MIRA", "NASA", "Mia", "Mia"))[0], data)

    def test_acronym_inside_compound_protects_all_components(self):
        data = subtitle("Find nasa-xray and esa/vale, then vale and mira-lane.")
        new, counts = replay(data, choices("NASA-Xray", "ESA/Vale", "Vale", "Mira-Lane"))
        self.assertEqual(new, data.replace(b"mira-lane", b"Mira-Lane"))
        self.assertEqual(counts["protected"], 3)
        self.assertEqual(counts["changed"], 1)

    def test_protect_sentence_starts_speakers_and_markup(self):
        data = subtitle("mira came. mira left!", r"-Ask her.\N-mira left.", r"See {\i1}mira{\i0}.",
                        "MIRA: call mira.", "Captain mira: Hello.", "Use mira_id.", "See [mira] again.", "♪ call mira ♪", r"Try north\Nvale.")
        self.assertEqual(replay(data, choices("Mira", "North Vale"))[0], data)

    def test_unicode_possessives_and_word_boundaries(self):
        data = subtitle("Find mira's and mira’s keys, élise.", "Try ßeta and mirage or anti-mira.")
        new, counts = replay(data, choices("Mira", "Élise", "SSeta"))
        self.assertEqual(new, subtitle("Find Mira's and Mira’s keys, Élise.", "Try ßeta and mirage or anti-mira."))
        self.assertEqual(counts["changed"], 3)

    def test_report_damage_as_well_as_gains(self):
        data = subtitle("Find mira.", "Use atlas.", "Meet kira.")
        trial, _ = replay(data, choices("Mira", "Atlas", "Kira"))
        reference = subtitle("Find Mira.", "Use atlas.", "Meet Nina.")
        report = evaluate(data, trial, reference, {"Mira": [], "atlas": [], "Nina": []})
        self.assertEqual((report["terms_fixed"], report["terms_damaged"]), (1, 1))
        self.assertEqual((report["words_fixed"], report["words_damaged"], report["changed_unaligned"]), (1, 1, 1))
        self.assertEqual(report["word_errors"], 1)
        self.assertEqual(report["episodes_with_uncertain_edits"], 1)
        self.assertEqual(report["case_before"], report["case_after"])

    def test_term_damage_is_visible_even_when_reference_word_improves(self):
        data = subtitle("Use atlas.")
        trial = subtitle("Use Atlas.")
        report = evaluate(data, trial, trial, {"atlas": []})
        self.assertEqual((report["words_fixed"], report["words_damaged"]), (1, 0))
        self.assertEqual((report["terms_damaged"], report["episodes_with_damage"]), (1, 1))
        self.assertEqual(report["episodes_harmed"], 0)

    def test_reject_even_one_noncase_edit(self):
        data = subtitle("Meet mira.")
        for new in [subtitle("Meet Mara."), subtitle("Meet Mira!"), data.replace(b"00.00", b"00.01"),
                    data.replace(b"PrivateSpeaker", b"privateSpeaker")]:
            with self.assertRaises(ValueError):
                evaluate(data, new, data, {"Mira": []})

    def test_never_edit_a_fragment_of_a_protected_name_across_lines_or_cards(self):
        data = subtitle(r"Find north\Nvale.", "Find north", "vale again.")
        self.assertEqual(replay(data, choices("North", exclude=("North Vale",)))[0], data)

    def test_do_not_change_a_sign_or_unrecognized_style_by_default(self):
        data = subtitle("Visit mira.").replace(b"Default", b"Sign")
        with self.assertRaises(ValueError):
            replay(data, choices("Mira"))

    def test_abstain_on_length_changing_case_and_decomposed_forms(self):
        data = subtitle("Ask ßeta and e\u0301lise.")
        self.assertEqual(replay(data, choices("SSeta", "Élise"))[0], data)

    def test_paired_counts_ignore_unresolved_and_empty_term_sets(self):
        data = subtitle("Find mira.")
        r = evaluate(data, data, subtitle("Find mira mira."), {"Mira": []})
        self.assertEqual((r["terms_scored"], r["terms_unresolved"]), (0, 2))
        self.assertEqual(evaluate(data, data, data, {"Else": []})["terms_scored"], 0)

    def test_cli_private_two_episodes_and_wrong_scope(self):
        script = Path(__file__).resolve().parents[1] / "tools/study_case.py"
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            plan, key = base / "PrivatePlan", base / "PrivateKey"
            inputs, refs = [], []
            for i in range(2):
                raw = subtitle(f"Tell privatehero to go {i}.")
                digest = hashlib.sha256(raw).hexdigest()
                inputs.append(dict(file=f"Private{i}", sha256=digest))
                refs.append(dict(file=f"Answer{i}", sha256=digest))
                (base / inputs[-1]["file"]).write_bytes(raw)
                (base / refs[-1]["file"]).write_bytes(raw.replace(b"privatehero", b"PrivateHero"))
            plan.write_text(json.dumps(dict(choices("PrivateHero"), episodes=inputs)))
            key.write_text(json.dumps(dict(names={"PrivateHero": []}, references=refs[::-1])))
            before = {p: p.read_bytes() for p in base.iterdir()}
            result = subprocess.run([sys.executable, script, plan, key], capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(b"private", result.stdout.lower())
            self.assertEqual(json.loads(result.stdout)["counts"]["terms_fixed"], 2)
            self.assertEqual(before, {p: p.read_bytes() for p in base.iterdir()})
            (base / "Private0").write_bytes(b"PrivateEdit")
            with self.assertRaises(ValueError):
                run(plan, key)
            result = subprocess.run([sys.executable, script, plan, key], capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn(b"Private", result.stderr)


class LaterEpisodes(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.plan, self.key = self.base / "plan", self.base / "withheld"
        self.inputs, refs = [], []
        for n in range(1, 5):
            data = subtitle(f"Tell mira about atlas and tavi {n}.")
            digest = hashlib.sha256(data).hexdigest()
            self.inputs.append(dict(file=f"in{n}", sha256=digest, episode=n))
            refs.append(dict(file=f"ref{n}", sha256=digest))
            (self.base / f"in{n}").write_bytes(data)
            (self.base / f"ref{n}").write_bytes(data.replace(b"mira", b"Mira").replace(b"tavi", b"Tavi"))
        self.key.write_text(json.dumps(dict(names={"Mira": [], "atlas": [], "Tavi": []}, references=refs[::-1])))

    def study(self, **options):
        plan = dict(choices("Tavi"), episodes=self.inputs, chronological=True)
        self.plan.write_text(json.dumps(plan | options))
        return run(self.plan, self.key)

    def test_only_later_episodes_benefit_and_ordinary_words_can_be_damaged(self):
        self.inputs[0]["approve_after"] = ["Mira", "Atlas"]
        self.inputs[2]["withdraw_after"] = ["Atlas"]
        report = self.study()
        self.assertEqual(report["counts"]["words_fixed"], 7)
        self.assertEqual(report["counts"]["words_damaged"], 2)
        delta = report["after_review"]
        self.assertEqual((delta["words_fixed"], delta["words_damaged"]), (3, 2))
        self.assertEqual((delta["terms_fixed"], delta["terms_damaged"]), (3, 2))
        self.assertEqual(delta["episodes_both"], 2)
        self.assertEqual((delta["episodes_helped"], delta["episodes_harmed"]), (3, 2))
        self.assertEqual(report["wer_before"], report["wer_after"])
        self.assertNotIn("Mira", json.dumps(report))

    def test_approval_in_final_episode_never_applies_backwards(self):
        self.inputs[-1]["approve_after"] = ["Mira"]
        report = self.study()
        self.assertEqual(report["counts"]["words_fixed"], 4)
        self.assertEqual(report["after_review"]["words_fixed"], 0)

    def test_revoke_and_approve_again_without_overriding_protection(self):
        self.inputs[0]["approve_after"] = ["Mira", "Atlas"]
        self.inputs[1]["withdraw_after"] = ["Mira"]
        self.inputs[2]["approve_after"] = ["Mira"]
        delta = self.study(excluded=["Atlas"])["after_review"]
        self.assertEqual((delta["words_fixed"], delta["words_damaged"]), (2, 0))

    def test_explicit_mode_order_and_valid_review_required(self):
        self.inputs[0]["approve_after"] = ["Mira"]
        with self.assertRaises(ValueError):
            self.study(chronological=False)
        for order in ([2, 1, 3, 4], [1, 2, 2, 4], [True, 2, 3, 4]):
            with self.assertRaises(ValueError):
                self.study(episodes=[dict(i, episode=n) for i, n in zip(self.inputs, order)])
        for decision in (dict(approve_after=["Mira", "Mira"]), dict(withdraw_after=["Unknown"]),
                         dict(approve_after=["MIRA", "Mira"]), dict(approve_after=["Tavi Vale"])):
            with self.assertRaises(ValueError):
                self.study(episodes=[self.inputs[0] | decision, *self.inputs[1:]])

    def test_later_gain_cannot_hide_a_bad_starting_choice(self):
        self.inputs[0]["approve_after"] = ["Mira"]
        report = self.study(approved=["Atlas"])
        start = report["starting_choices"]
        self.assertEqual((start["words_damaged"], start["terms_damaged"]), (4, 4))
        self.assertEqual(start["episodes_harmed"], 4)
        self.assertEqual(report["after_review"]["words_damaged"], 0)
        self.assertEqual(report["after_review"]["terms_fixed"], 3)
        self.assertEqual(report["counts"]["episodes_both"], 3)
        self.assertEqual(report["counts"]["episodes_with_damage"], 4)

    def test_partial_term_edit_is_visible_before_later_approval(self):
        self.inputs[0]["approve_after"] = ["Vale"]
        raw = subtitle("Visit north vale.")
        digest = hashlib.sha256(raw).hexdigest()
        self.inputs[1]["sha256"] = digest
        (self.base / "in2").write_bytes(raw)
        (self.base / "ref2").write_bytes(subtitle("Visit North Vale."))
        key = json.loads(self.key.read_text())
        key["names"]["North Vale"] = []
        for item in key["references"]:
            if item["file"] == "ref2":
                item["sha256"] = digest
        self.key.write_text(json.dumps(key))
        report = self.study(approved=["North"])
        start, later = report["starting_choices"], report["after_review"]
        self.assertEqual(start["terms_changed_wrong"], 1)
        self.assertEqual(start["words_fixed"], 1)
        self.assertEqual(start["episodes_with_uncertain_edits"], 1)
        self.assertEqual(later["terms_fixed"], 1)
        self.assertEqual(later["terms_changed_wrong"], 0)
        self.assertEqual(report["counts"]["terms_changed_wrong"], 0)
        self.assertEqual(start["exact_after"], later["exact_before"])
        self.assertEqual(report["counts"]["exact_after"], later["exact_after"])

    def test_static_run_has_no_review_comparisons(self):
        result = self.study(chronological=False)
        self.assertNotIn("starting_choices", result)
        self.assertNotIn("after_review", result)
        self.assertEqual(result["counts"]["episodes_helped"], 4)


class FourShows(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.args = [sys.executable, Path(__file__).resolve().parents[1] / "tools/study_case.py", "--four-shows"]
        for show in range(1, 5):
            episodes, refs = [], []
            for episode in (1, 2):
                raw = subtitle(f"Find mira {show} {episode}.")
                digest = hashlib.sha256(raw).hexdigest()
                path = base / f"Private{show}-{episode}"
                path.write_bytes(raw)
                answer = path.with_suffix(".ref")
                answer.write_bytes(raw.replace(b"mira", b"Mira"))
                episodes.append(dict(file=path.name, episode=episode, sha256=digest))
                refs.append(dict(file=answer.name, sha256=digest))
            if show == 4:
                episodes[0]["approve_after"] = ["Mira"]
            plan, key = base / f"plan{show}", base / f"key{show}"
            plan.write_text(json.dumps(dict(choices(), chronological=True, episodes=episodes)))
            key.write_text(json.dumps(dict(names={"Mira": []}, references=refs)))
            self.args.extend([plan, key])

    def test_gain_in_fourth_show_only(self):
        result = subprocess.run(self.args, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(b"Mira", result.stdout)
        self.assertNotIn(b"Private", result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual([s["after_review"]["terms_fixed"] for s in report["shows"]], [0, 0, 0, 1])
        self.assertEqual(report["all_shows"]["after_review"]["shows_with_net_exact_gain"], 1)
        self.assertEqual(report["without_show_4"]["after_review"]["terms_fixed"], 0)
        self.assertEqual(report["without_show_4"]["counts"]["episodes"], 6)
        self.assertEqual(report["all_shows"]["starting_choices"]["episodes"], 8)

    def test_duplicate_rejected_before_any_key_is_opened(self):
        from tools.study_case import four_shows
        self.args[-2:] = self.args[3:5]
        self.args[4].unlink()
        with self.assertRaises(ValueError):
            four_shows(self.args[3:])

    def test_static_show_rejected_without_partial_report(self):
        plan = self.args[3]
        plan.write_text(json.dumps(json.loads(plan.read_text()) | {"chronological": False}))
        result = subprocess.run(self.args, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(result.stderr), {"error": "invalid_or_unreadable_trial"})

    def test_offsetting_damage_is_not_a_net_gain(self):
        from tools.study_case import pooled
        row = dict(exact_before=2, exact_after=2, terms_fixed=1, terms_damaged=1)
        totals = pooled([dict(counts=row, starting_choices=row, after_review=row)])
        self.assertEqual(totals["after_review"]["shows_with_net_exact_gain"], 0)
        self.assertEqual(totals["after_review"]["terms_damaged"], 1)
