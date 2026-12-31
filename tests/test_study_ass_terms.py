"""Synthetic dialogue only. The term list is fixed before either file is read."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.study_ass_terms import compare


def ass(*events):
    rows = ["[Events]"]
    for start, end, text, *style in events:
        rows.append(f"Dialogue: 0,0:00:{start:02}.00,0:00:{end:02}.00,{style[0] if style else 'Dialogue'},,0,0,0,,{text}")
    return ("\n".join(rows) + "\n").encode()


TERMS = {"Mira": ["Lady Mira"], "North Vale": [], "Tavi": []}


class Extraction(unittest.TestCase):
    def test_case_alias_repair_and_extra(self):
        ref = ass((1, 3, "Meet Mira."), (4, 6, "Visit North Vale."), (7, 9, "We wait."))
        out = ass((1, 3, "Meet Lady Mira."), (4, 6, r"Visit north\Nvale."), (7, 9, "We wait, Tavi."))
        first = ass((1, 3, "Meet Mirror."), (4, 6, "Visit North Vale."))
        r = compare(out, ref, TERMS, first=first)
        self.assertEqual(r["outcomes"], {"exact": 1, "case_only": 1})
        self.assertEqual(r["changes"], {"fixed": 1, "damaged": 1})
        self.assertEqual(r["unmatched_output"], 1)

    def test_changes_and_omission(self):
        ref = ass((1, 3, "Come Mira now."), (4, 6, "Try North Vale."))
        out = ass((1, 3, "Come now."), (4, 6, "Try North-Vale."))
        r = compare(out, ref, TERMS)
        self.assertEqual(r["outcomes"], {"absent": 1, "different": 1})
        self.assertEqual(r["changes"], {"unknown": 2})

    def test_repeats_tie_and_unpaired_time(self):
        r = compare(ass((1, 3, "Mira"), (8, 9, "Mira")),
                    ass((1, 3, "Mira Mira"), (4, 5, "Mira")), TERMS)
        self.assertEqual(r["outcomes"], {"unresolved": 3})
        self.assertIsNone(r["exact_rate"])
        self.assertEqual(r["ambiguous_output"], 2)

    def test_split_and_joined_cues(self):
        split = ass((1, 3, "Wait Mira"), (3, 5, "then Tavi"))
        joined = ass((1, 5, "Wait Mira then Tavi"))
        for a, b in [(split, joined), (joined, split)]:
            self.assertEqual(compare(a, b, TERMS)["outcomes"], {"exact": 2})

    def test_overlapping_speakers(self):
        ref = ass((1, 4, "Mira"), (2, 3, "Tavi"))
        self.assertEqual(compare(ref, ref, TERMS)["outcomes"], {"unresolved": 2})

    def test_non_dialogue_and_empty_denominator(self):
        data = ass((1, 2, "Hello"), (2, 3, "Mira", "Sign"))
        with self.assertRaises(ValueError):
            compare(data, data, TERMS)
        r = compare(data, data, TERMS, styles=["Dialogue"], reference_styles=["Dialogue"])
        self.assertEqual(r["references"], 0)
        self.assertEqual(r["excluded"]["final"]["events"], 1)
        self.assertIsNone(r["exact_rate"])

    def test_conflicting_alias_and_bad_times(self):
        data = ass((1, 2, "Mira"))
        with self.assertRaises(ValueError):
            compare(data, data, {"Mira": [], "MIRA": []})
        with self.assertRaises(ValueError):
            compare(ass((3, 2, "Mira")), data, TERMS)

    def test_cli_keeps_words_and_file_names_private(self):
        script = Path(__file__).resolve().parents[1] / "tools/study_ass_terms.py"
        with tempfile.TemporaryDirectory() as folder:
            files = [Path(folder) / f"Private{i}" for i in range(3)]
            data = ass((1, 2, "PrivateName"))
            for path in files[:2]:
                path.write_bytes(data)
            for names, code in [('{"PrivateName":[]}', 0), ("PrivateBad", 2)]:
                files[2].write_text(names)
                run = subprocess.run([sys.executable, str(script), *files], capture_output=True)
                self.assertEqual(run.returncode, code)
                self.assertNotIn(b"Private", run.stdout + run.stderr)
                self.assertTrue(json.loads(run.stderr if code else run.stdout))
                self.assertEqual(files[0].read_bytes(), data)

    def test_ambiguous_first_hearing_cannot_invent_a_fix(self):
        ref = ass((1, 2, "Mira Mira"))
        report = compare(ref, ref, TERMS, first=ass((1, 2, "Mira")))
        self.assertEqual(report["outcomes"], {"exact": 2})
        self.assertEqual(report["changes"], {"unknown": 2})

    def test_no_alias_crosses_a_speaker_change(self):
        data = ass((1, 2, r"-North\N-Vale"))
        self.assertEqual(compare(data, data, TERMS)["references"], 0)

    def test_one_substituted_name_is_not_an_extra(self):
        report = compare(ass((1, 3, "Hi Tavi!")), ass((1, 3, "Hi Mira!")), TERMS)
        self.assertEqual(report["outcomes"], {"different": 1})
        self.assertEqual(report["unmatched_output"], 0)

    def test_longest_name_wins_and_ambiguous_aliases_fail(self):
        data = ass((1, 2, "North Vale"))
        self.assertEqual(compare(data, data, {"North": [], "North Vale": []})["references"], 1)
        with self.assertRaises(ValueError):
            compare(data, data, {"North": ["North Vale"], "Vale": ["north vale"]})

    def test_large_window_stays_unresolved(self):
        data = ass((1, 2, "Mira " * 501))
        report = compare(data, data, TERMS)
        self.assertEqual(report["unresolved_by_reason"], {"tie_or_limit": 501})
        self.assertEqual(report["ambiguous_output"], 501)
