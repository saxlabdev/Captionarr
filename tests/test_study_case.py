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
        self.assertEqual(report["case_before"], report["case_after"])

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
