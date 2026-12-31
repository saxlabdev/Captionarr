"""Made-up word spans for the example in docs/GLOSSARY.md."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.study_occurrences import study


def span(n, **fields):
    return dict(ms=[n * 500, n * 500 + 400], words=[n, n + 1], **fields)


def episode(rows, state="delivered"):
    return {"episode": "private-cut", "state": state, "rows": rows}


def answers(rows):
    return {"episode": "private-cut", "rows": rows}


def compare(rows, refs):
    return study([[episode(rows)]], [answers(refs)], "characters")["shows"][0]


class Occurrences(unittest.TestCase):
    def test_plan(self):
        refs = [span(i, forms=[name]) for i, name in enumerate(["Mira", "North Vale", "Mira", "Mira", "Alden", "Ren", "Ren"])]
        refs[6] = refs[5].copy()
        rows = [
            span(0, first="Mira", final="Mira"),
            span(1, first="north vale", final="north vale"),
            span(2, first="Mira", final="", omission="opening"),
            span(3, first="Mirror", final="Mira"),
            span(4, first="Alden", repair="Arden", final="Arden", selection="sent"),
            span(5, final="Ren", mention=True),
            span(7, final="Tavi", mention=True),
        ]
        r = compare(rows[::-1], refs)
        self.assertEqual((r["references"], r["scorable"], r["exact_rate"]), (7, 5, 0.4))
        self.assertEqual(r["outcomes"], dict(exact=2, case_only=1, absent=1, different=1, unresolved=2))
        self.assertEqual((r["unmatched_output"], r["ambiguous_output"]), (1, 1))
        self.assertEqual((r["changes"]["fixed"], r["changes"]["damaged"]), (1, 2))
        self.assertEqual(r["omissions"], {"opening": 1})
        self.assertEqual(r["different_by_selection"], {"sent": 1})

    def test_repeat_with_shared_time_and_distinct_word_spans(self):
        refs = [span(i, forms=["Orrin", "Orin"]) for i in range(2)]
        rows = [span(0, final="Orin"), span(1, final="Orrin!")]
        for item in refs + rows:
            item["ms"] = [0, 500]
        r = compare(rows, refs)
        self.assertEqual((r["outcomes"]["exact"], r["outcomes"]["different"]), (1, 1))
        self.assertEqual(r["changes"], {"unknown": 2})
        self.assertEqual(r["different_by_selection"], {"unknown": 1})

    def test_missing_evidence_is_not_an_omission(self):
        refs = [span(i, forms=["North Vale"]) for i in range(3)]
        r = compare([span(0, final=None), span(1, final="North\nVale", first="")], refs)
        self.assertEqual((r["scorable"], r["outcomes"]["unresolved"]), (1, 2))
        self.assertEqual(r["changes"], {"fixed": 1})

    def test_repair_undone_and_first_divergence(self):
        row = span(0, first="May", second="Mae", repair="Mae", final="May", selection="budget")
        r = compare([row], [span(0, forms=["Mae"])])
        self.assertEqual(r["fixes_undone"], 1)
        self.assertEqual(r["first_divergence"], {"first": 1})
        self.assertEqual(r["last_loss"], {"final": 1})

    def test_states_and_empty_denominator(self):
        shows = [[{"episode": state, "state": state} for state in ("held", "failed", "pending", "skipped")],
                 [episode([])]]
        a, b = study(shows, [], "proxy")["shows"]
        self.assertEqual(sum(a["episodes"].values()), 4)
        self.assertEqual(b["missing_reference"], 1)
        self.assertIsNone(b["exact_rate"])
        self.assertIsNone(compare([], [])["exact_rate"])

    def test_reject_bad_spans_and_duplicate_episodes(self):
        with self.assertRaises(ValueError):
            compare([dict(span(1, final="Hi"), words=[3, 3])], [])
        with self.assertRaises(ValueError):
            study([[episode([])], [episode([])]], [], "proxy")
        with self.assertRaises(ValueError):
            compare([span(1, final="No", selection="private-name")], [])

    def test_cli_never_prints_input_values(self):
        tool = Path(__file__).resolve().parents[1] / "tools/study_occurrences.py"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "private.json"
            ref = Path(folder) / "private-answer.json"
            ref.write_text(json.dumps([answers([span(0, forms=["private-name"])])]))
            for final, code in [("private-name", 0), (42, 2)]:
                data = json.dumps([[episode([span(0, final=final)])]])
                path.write_text(data)
                result = subprocess.run([sys.executable, str(tool), str(path), str(ref), "proxy"], capture_output=True)
                self.assertEqual(result.returncode, code)
                self.assertNotIn(b"private", result.stdout + result.stderr)
                self.assertEqual(path.read_text(), data)

    def test_two_candidates_for_one_reference_are_neither_fixes_nor_extras(self):
        rows = [span(0, final=name, mention=True) for name in ("Mira", "Myra")]
        r = compare(rows, [span(0, forms=["Mira"])])
        self.assertEqual((r["scorable"], r["ambiguous_output"], r["unmatched_output"]), (0, 2, 0))
        self.assertFalse(r["changes"])

    def test_same_word_anchor_alone_cannot_match_a_later_mention(self):
        row = span(0, final="Mira", mention=True)
        row["ms"] = [400, 900]
        r = compare([row], [span(0, forms=["Mira"])])
        self.assertEqual((r["outcomes"], r["unmatched_output"]), ({"unresolved": 1}, 1))

    def test_missing_prompt_and_second_hearing_do_not_change_the_baseline(self):
        rows = [span(0, first="May", second="Mae", final="May"),
                span(1, final="May", selection="excluded"), span(2, final="May", selection="common"),
                span(3, final="May", selection="no_translation")]
        r = compare(rows, [span(i, forms=["Mae"]) for i in range(4)])
        self.assertEqual(r["stages"]["second"], {"exact": 1, "unknown": 3})
        self.assertEqual(r["stages"]["repair"], {"unknown": 4})
        self.assertEqual(r["fixes_undone"], 0)
        self.assertEqual(r["different_by_selection"], {"unknown": 1, "excluded": 1, "common": 1, "no_translation": 1})

    def test_shows_are_separate_and_totals_reconcile(self):
        frozen = [[episode([span(0, final=name)], state)] for name, state in [("Mira", "delivered"), ("", "reused")]]
        frozen[1][0]["episode"] = "other"
        refs = [dict(answers([span(0, forms=["Mira"])]), episode=k) for k in ("other", "private-cut")]
        reports = study(frozen, refs, "proxy")["shows"]
        self.assertEqual([r["exact_rate"] for r in reports], [1, 0])
        for report in reports:
            self.assertEqual(report["references"], sum(report["outcomes"].values()))
            self.assertEqual(report["scorable"], sum(report["changes"].values()))
        with self.assertRaises(ValueError):
            study(frozen, refs * 2, "proxy")
        with self.assertRaises(ValueError):
            study(frozen[:1], refs, "proxy")

    def test_a_word_still_displayed_cannot_be_marked_omitted(self):
        with self.assertRaises(ValueError):
            compare([span(0, final="Mira", omission="song")], [])


class Coverage(unittest.TestCase):
    def test_pair_outcomes_with_the_same_hint(self):
        rows = [span(0, selection="sent", first="Mira", second="Mirror", repair="Mirror", final="Mirror"),
                span(1, selection="budget", first="Mirror", repair="Mirror", final="Mirror"),
                span(2, final="Mirror"), span(3, final=None)]
        refs = [span(i, forms=["Mira"]) for i in range(4)]
        report = compare(rows, refs)
        self.assertEqual(report["different_paths"], {
            "sent": {"exact/different/different": 1},
            "budget": {"different/unknown/different": 1},
            "unknown": {"unknown/unknown/unknown": 1}})
        for selection, paths in report["different_paths"].items():
            self.assertEqual(sum(paths.values()), report["different_by_selection"][selection])
        self.assertEqual(report["scorable"], 3)

    def test_unavailable_work_is_visible_without_changing_scores(self):
        show = [episode([span(0, final="Mira")]), dict(episode="missing", state="reused", rows=[])]
        refs = [answers([span(0, forms=["Mira"])])]
        for state in ("held", "failed", "skipped", "pending", "cancelled"):
            show.append(dict(episode=state, state=state))
            refs.append(dict(episode=state, rows=[span(i, forms=["Mira"]) for i in range(2)]))
        r = study([show], refs, "characters")["shows"][0]
        self.assertEqual(r["excluded_references"], {item["state"]: 2 for item in show[2:]})
        self.assertEqual(r["supplied_references"], 11)
        self.assertEqual((r["references"], r["scorable"], r["missing_reference"], r["exact_rate"]), (1, 1, 1, 1))
