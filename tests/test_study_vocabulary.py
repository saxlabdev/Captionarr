"""Synthetic cases of the series vocabulary prototype (docs/VOCABULARY.md). No storage, no private text."""

import subprocess
import sys
import unittest
from pathlib import Path

from tools.study_vocabulary import PERSON, SOURCE, Refused, Vocabulary, cases


class Prototype(unittest.TestCase):
    def test_homonyms_do_not_join(self):
        v = Vocabulary()
        a = v.add("S", "en", "person", "Mira", source="Q1")
        b = v.add("S", "en", "person", "Mira", source="Q2")
        self.assertEqual((a, b), (1, 2))
        self.assertEqual(len(v.candidates("S", "en", 1, "Mira")), 2)
        with self.assertRaises(Refused):
            v.add_form(a, "Mira", basis="spelling")
        self.assertEqual(v.refused, 1)

    def test_a_form_joins_only_from_the_same_source_or_a_person(self):
        v = Vocabulary()
        t = v.add("S", "en", "person", "Orrin Vess", source="Q3")
        for basis in ("sound", "spelling", "edit_distance", "translation", "generated_subtitle"):
            with self.assertRaises(Refused):
                v.add_form(t, "Vess", basis=basis)
        v.add_form(t, "Orin Vess", basis=SOURCE, source="Q3")
        v.add_form(t, "Vess", basis=PERSON, person=True)
        self.assertEqual(v.terms()[0].aliases, ("Orin Vess", "Vess"))
        with self.assertRaises(Refused):
            v.add_form(t, "Vess", basis=SOURCE)  # no source record given
        self.assertEqual(v.refused, 6)

    def test_scope_show_dub_and_episode(self):
        v = Vocabulary()
        t = v.add("S", "en", "title", "Nightguard", first=7, last=9)
        self.assertEqual(v.candidates("S", "en", 8, "Nightguard"), (t,))
        self.assertEqual(v.candidates("S", "en", 6, "Nightguard"), ())
        self.assertEqual(v.candidates("S", "en", 10, "Nightguard"), ())
        self.assertEqual(v.candidates("OtherShow", "en", 8, "Nightguard"), ())
        self.assertEqual(v.candidates("S", "de", 8, "Nightguard"), ())

    def test_merge_and_split_round_trip_with_revisions(self):
        v = Vocabulary()
        x = v.add("S", "en", "group", "Nightguard", source="Q6")
        y = v.add("S", "en", "group", "Night Guard", source="Q7")
        v.merge(x, y, person=True)
        self.assertEqual(len(v.terms()), 1)
        self.assertEqual(v.terms()[0].aliases, ("Night Guard",))
        new = v.split(x, "Night Guard", person=True)
        self.assertEqual(len(v.terms()), 2)
        self.assertEqual(v.candidates("S", "en", 1, "Night Guard"), (new,))
        self.assertTrue(all(c.before is not None or c.what == "add" for c in v.changes()))
        self.assertEqual([c.what for c in v.changes()], ["add", "add", "merge", "add", "split"])

    def test_merge_refuses_other_show_or_no_person(self):
        v = Vocabulary()
        a = v.add("S", "en", "group", "Nightguard")
        b = v.add("T", "en", "group", "Nightguard")
        with self.assertRaises(Refused):
            v.merge(a, b)
        with self.assertRaises(Refused):
            v.merge(a, a, person=False)

    def test_exclude_and_take_back(self):
        v = Vocabulary()
        t = v.add("S", "en", "place", "North Vale")
        self.assertEqual(v.candidates("S", "en", 1, "North Vale"), (t,))
        v.exclude(t)
        self.assertEqual(v.candidates("S", "en", 1, "North Vale"), ())
        rev = v.changes()[-1].revision
        v.take_back(rev)
        self.assertEqual(v.candidates("S", "en", 1, "North Vale"), (t,))
        self.assertEqual(v.changes()[-1].what, "take_back")

    def test_take_back_an_add_removes_the_term(self):
        v = Vocabulary()
        t = v.add("S", "en", "person", "Mira")
        v.take_back(v.changes()[-1].revision)
        self.assertEqual(v.terms(), ())
        self.assertEqual(v.candidates("S", "en", 1, "Mira"), ())

    def test_evidence_is_about_one_occurrence_and_changes_nothing(self):
        v = Vocabulary()
        t = v.add("S", "en", "person", "Mira")
        e = v.evidence(t, 3, (10, 11), "Mirror")
        self.assertEqual(e, dict(term=t, episode=3, words=(10, 11), text="Mirror", review=True))
        self.assertEqual(len(v.changes()), 1)

    def test_counts_of_the_synthetic_cases(self):
        c = cases()
        self.assertEqual(c["homonym_candidates"], 2)
        self.assertEqual(c["homonym_refused"], 1)
        self.assertEqual(c["surname_refused"], 3)
        self.assertEqual((c["reboot_candidates"], c["alt_dub_candidates"], c["dub_scope_ok"]), (0, 0, 1))
        self.assertEqual((c["spoiler_before"], c["spoiler_after"]), (0, 1))
        self.assertEqual((c["after_merge"], c["after_split"], c["revisions"]), (1, 2, 5))
        self.assertEqual((c["excluded_candidates"], c["take_back_candidates"]), (0, 1))

    def test_cli_prints_counts_only(self):
        tool = Path(__file__).resolve().parents[1] / "tools/study_vocabulary.py"
        r = subprocess.run([sys.executable, str(tool)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("Mira", r.stdout + r.stderr)
        self.assertIn("homonym_candidates", r.stdout)


if __name__ == "__main__":
    unittest.main()
