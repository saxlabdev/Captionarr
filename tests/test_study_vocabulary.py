"""Synthetic cases of the series vocabulary prototype (docs/VOCABULARY.md). No storage, no private text."""

import subprocess
import sys
import unittest
from pathlib import Path

from tools.study_vocabulary import PERSON, SOURCE, Refused, Source, Vocabulary, cases


class Prototype(unittest.TestCase):
    def setUp(self):
        self.sources = {i: Source("catalog", str(i), "v1") for i in range(1, 8)}
        self.live = set(self.sources.values())

    def test_homonyms_do_not_join(self):
        v = Vocabulary()
        a = v.add("S", "en", "person", "Mira", source=self.sources[1])
        b = v.add("S", "en", "person", "Mira", source=self.sources[2])
        self.assertEqual((a, b), (1, 2))
        self.assertEqual(len(v.candidates("S", "en", 1, "Mira", live=self.live)), 2)
        with self.assertRaises(Refused):
            v.add_form(a, "Mira", basis="spelling", known=1)
        self.assertEqual(v.refused, 1)

    def test_a_form_joins_only_from_the_same_source_or_a_person(self):
        v = Vocabulary()
        t = v.add("S", "en", "person", "Orrin Vess", source=self.sources[3])
        for basis in ("sound", "spelling", "edit_distance", "translation", "generated_subtitle"):
            with self.assertRaises(Refused):
                v.add_form(t, "Vess", basis=basis, known=1)
        v.add_form(t, "Orin Vess", basis=SOURCE, source=self.sources[3], known=1)
        v.add_form(t, "Vess", basis=PERSON, person=True, known=1)
        self.assertEqual(tuple(a.spelling for a in v.terms()[0].aliases), ("Orin Vess", "Vess"))
        with self.assertRaises(Refused):
            v.add_form(t, "Vess", basis=SOURCE, known=1)  # no source record given
        self.assertEqual(v.refused, 6)

    def test_scope_show_dub_and_episode(self):
        v = Vocabulary()
        t = v.add("S", "en", "title", "Nightguard", first=7, last=9)
        self.assertEqual(v.candidates("S", "en", 8, "Nightguard", live=self.live), (t,))
        self.assertEqual(v.candidates("S", "en", 6, "Nightguard", live=self.live), ())
        self.assertEqual(v.candidates("S", "en", 10, "Nightguard", live=self.live), ())
        self.assertEqual(v.candidates("OtherShow", "en", 8, "Nightguard", live=self.live), ())
        self.assertEqual(v.candidates("S", "de", 8, "Nightguard", live=self.live), ())

    def test_merge_and_split_round_trip_with_revisions(self):
        v = Vocabulary()
        x = v.add("S", "en", "group", "Nightguard", source=self.sources[6])
        y = v.add("S", "en", "group", "Night Guard", source=self.sources[7])
        v.merge(x, y, person=True)
        self.assertEqual(len(v.terms()), 1)
        self.assertEqual(v.terms()[0].linked.preferred, "Night Guard")
        new = v.split(x, "Night Guard", person=True)
        self.assertEqual(len(v.terms()), 2)
        self.assertEqual(v.candidates("S", "en", 1, "Night Guard", live=self.live), (new,))
        self.assertTrue(all(c.before or c.what == "add" for c in v.changes()))
        self.assertEqual([c.what for c in v.changes()], ["add", "add", "merge", "split"])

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
        self.assertEqual(v.candidates("S", "en", 1, "North Vale", live=self.live), (t,))
        v.exclude(t)
        self.assertEqual(v.candidates("S", "en", 1, "North Vale", live=self.live), ())
        rev = v.changes()[-1].revision
        v.take_back(rev)
        self.assertEqual(v.candidates("S", "en", 1, "North Vale", live=self.live), (t,))
        self.assertEqual(v.changes()[-1].what, "take_back")

    def test_take_back_an_add_removes_the_term(self):
        v = Vocabulary()
        t = v.add("S", "en", "person", "Mira")
        v.take_back(v.changes()[-1].revision)
        self.assertEqual(v.terms(), ())
        self.assertEqual(v.candidates("S", "en", 1, "Mira", live=self.live), ())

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
        self.assertEqual((c["after_merge"], c["after_split"], c["revisions"]), (1, 2, 4))
        self.assertEqual((c["excluded_candidates"], c["take_back_candidates"]), (0, 1))

    def test_incompatible_or_unconfirmed_merges_are_atomic(self):
        for options in (dict(first=8), dict(last=8), dict(state="excluded"), dict(state="proposed"),
                        dict(dub="de"), dict(category="group"), dict(show="other"), {}):
            v = Vocabulary()
            a = v.add("S", "en", "person", "A", state="approved")
            settings = dict(show="S", dub="en", category="person", state="approved")
            settings.update(options)
            b = v.add(preferred="B", **settings)
            before = v.terms(), v.changes()
            with self.subTest(options=options), self.assertRaises(Refused):
                if options:
                    v.merge(a, b, person=True)
                else:
                    v.merge(a, b)
            self.assertEqual((v.terms(), v.changes()), before)
            self.assertNotIn(a, v.candidates("S", "en", 1, "B", live=self.live))

    def test_merge_and_split_preserve_both_sources_and_unrelated_edits(self):
        v = Vocabulary()
        a = v.add("S", "en", "person", "A", source=self.sources[1])
        b = v.add("S", "en", "person", "B", source=self.sources[2])
        v.add_form(b, "Bee", basis=SOURCE, source=self.sources[2], known=1)
        pair = v.terms()
        v.merge(a, b, person=True)
        merge = v.changes()[-1].revision
        merged = v.terms()
        self.assertEqual(v.candidates("S", "en", 1, "Bee", live=self.live), (a,))
        self.assertEqual(v.split(a, "B", person=True), b)
        self.assertEqual(v.terms(), pair)
        v.take_back(v.changes()[-1].revision)
        self.assertEqual(v.terms(), merged)
        v.add("S", "en", "person", "C")
        unrelated = v.terms()[-1]
        v.take_back(merge)
        self.assertEqual(v.terms(), (*pair, unrelated))
        self.assertEqual(v.candidates("S", "en", 1, "Bee", live=self.live), (b,))

    def test_merge_undo_refuses_a_later_exclusion(self):
        v = Vocabulary()
        a = v.add("S", "en", "person", "A")
        b = v.add("S", "en", "person", "B")
        pair = v.terms()
        v.merge(a, b, person=True)
        merge = v.changes()[-1].revision
        with self.assertRaises(Refused):
            v.merge(a, b, person=True)
        v.exclude(a)
        current = v.terms(), v.changes()
        with self.assertRaises(Refused):
            v.take_back(merge)
        with self.assertRaises(Refused):
            v.split(a, "B", person=True)
        self.assertEqual((v.terms(), v.changes()), current)
        self.assertEqual(v.candidates("S", "en", 1, "B", live=self.live), ())
        v.take_back(v.changes()[-1].revision)
        v.take_back(merge)
        self.assertEqual(v.terms(), pair)

    def test_stale_undo_cannot_erase_either_side_of_a_split(self):
        for child in (True, False):
            v = Vocabulary()
            a = v.add("S", "en", "person", "A")
            v.add_form(a, "B", basis=PERSON, person=True, known=1)
            with self.assertRaises(Refused):
                v.split(a, "B")
            before = v.terms()
            b = v.split(a, "B", person=True)
            split = v.changes()[-1].revision
            v.exclude(b if child else a)
            current = v.terms(), v.changes()
            for revision in (split, 999):
                with self.assertRaises(Refused):
                    v.take_back(revision)
                self.assertEqual((v.terms(), v.changes()), current)
            v.take_back(v.changes()[-1].revision)
            v.take_back(split)
            self.assertEqual(v.terms(), before)

    def test_cli_prints_counts_only(self):
        tool = Path(__file__).resolve().parents[1] / "tools/study_vocabulary.py"
        r = subprocess.run([sys.executable, str(tool)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("Mira", r.stdout + r.stderr)
        self.assertIn("homonym_candidates", r.stdout)


if __name__ == "__main__":
    unittest.main()
