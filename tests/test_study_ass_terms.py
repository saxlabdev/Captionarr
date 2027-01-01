"""Synthetic dialogue only. The term list is fixed before either file is read."""

import json
import sqlite3
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from captionarr.recognition import Request
from tools.study_ass_terms import compare, paired


def ass(*events):
    rows = ["[Events]"]
    for start, end, text, *style in events:
        rows.append(f"Dialogue: 0,0:00:{start:02}.00,0:00:{end:02}.00,{style[0] if style else 'Dialogue'},,0,0,0,,{text}")
    return ("\n".join(rows) + "\n").encode()


TERMS = {"Mira": ["Lady Mira"], "North Vale": [], "Tavi": []}


class Extraction(unittest.TestCase):
    def test_line_rewrite_can_undo_a_word_fix(self):
        from captionarr.recognition import Word
        from captionarr.repair import Reading
        from tools.study_ass_terms import replay_stages

        words = [Word("Find", 1, 1.4), Word("Mirror.", 1.5, 2)]
        changes = [Reading(1, 1, "Mira."), Reading(0, 1, "Find Mirror.", line=True)]
        first, middle, repaired = replay_stages(words, changes)
        report = compare(repaired, ass((1, 2, "Find Mira.")), TERMS, first=first, word_repaired=middle,
                         repaired=repaired)
        self.assertEqual(report["changes"], {"still_wrong": 1})
        self.assertEqual(report["repair_paths"], {"different/exact/different/different": 1})
        self.assertEqual(report["repair_steps"]["word"]["fixed"], 1)
        self.assertEqual(report["repair_steps"]["line"]["damaged"], 1)
        self.assertEqual(report["repair_steps"]["delivery"]["still_wrong"], 1)
        self.assertNotIn("Mirror", json.dumps(report))

    def test_line_can_rescue_a_damaged_name(self):
        ref = ass((1, 3, "Find Mira."), (7, 9, "Call Tavi."))
        mid = ass((1, 3, "Find Mirror."), (7, 9, "Call Tavi."))
        report = compare(ref, ref, TERMS, first=ref, word_repaired=mid, repaired=ref)
        self.assertEqual(report["repair_steps"]["word"], {"damaged": 1, "preserved": 1})
        self.assertEqual(report["repair_steps"]["line"], {"fixed": 1, "preserved": 1})
        self.assertEqual(report["repair_steps"]["delivery"], {"preserved": 2})
        for counts in report["repair_steps"].values():
            self.assertEqual(sum(counts.values()), report["scorable"])
        self.assertEqual(sum(report["repair_paths"].values()), report["scorable"])

    def test_unknown_middle_is_not_damage_and_unresolved_final_is_excluded(self):
        ref = ass((1, 3, "Find Mira."), (7, 9, "Call Tavi."))
        final = ass((1, 3, "Find Mirror."))
        report = compare(final, ref, TERMS, first=ref, word_repaired=ass((7, 9, "Call Tavi.")), repaired=ref)
        self.assertEqual(report["repair_paths"], {"exact/unknown/exact/different": 1})
        self.assertEqual(report["repair_steps"]["word"], {"unknown": 1})
        self.assertEqual(report["repair_steps"]["line"], {"unknown": 1})
        self.assertEqual(report["repair_steps"]["delivery"], {"damaged": 1})
        self.assertNotIn("repair_paths", compare(final, ref, TERMS))

    def test_first_prompt_paths_are_separate_from_selection(self):
        ref = ass((1, 3, "Find Mira."), (4, 6, "Visit North Vale."), (7, 9, "Call Tavi."))
        early = ass((1, 3, "Find Mirror."), (4, 6, "Visit North Vale."), (7, 9, "Call Tavi."))
        final = ass((1, 3, "Find Mira."), (4, 6, "Visit north vale."), (7, 9, "Call Toby."))
        request = Request("engine", "whisper", "1", "en", "Private, Lady Mira, north vale, Tavian",
                          {}, {"prompt_as": "names"})
        report = compare(final, ref, TERMS, first=early, repaired=ref, first_request=request)
        self.assertEqual(report["first_prompt_paths"], {
            "listed": {"different/exact/exact": 1},
            "case_variant": {"exact/exact/case_only": 1},
            "unlisted": {"exact/exact/different": 1}})
        self.assertEqual(set(report["by_selection"]), {"unknown"})
        self.assertNotIn("Private", json.dumps(report))
        self.assertNotIn("first_prompt_paths", compare(final, ref, TERMS))

    def test_empty_prompt_is_distinct_from_missing_and_hotwords_are_recognized(self):
        ref = ass((1, 3, "Find Mira."))
        for prompt, bucket in [("", "empty"), ("Mira", "listed"), ("Mira Bay", "unlisted")]:
            request = Request("engine", "whisper", "1", "en", prompt, {}, {"prompt_as": "hotwords"})
            report = compare(ref, ref, TERMS, first_request=request)
            self.assertEqual(report["first_prompt_paths"], {bucket: {"unknown/unknown/exact": 1}})

    def test_unknown_prompt_and_unresolved_are_not_negative_evidence(self):
        ref = ass((1, 3, "Find Mira."), (7, 9, "Call Tavi."))
        final = ass((1, 3, "Find Mira."))
        for prompt, settings in [(None, {}), ("Mira", {}), ("Mira, ", {"prompt_as": "names"})]:
            request = Request("engine", "whisper", "1", "en", prompt, {}, settings)
            report = compare(final, ref, TERMS, first_request=request)
            self.assertEqual(report["first_prompt_paths"], {"unknown": {"unknown/unknown/exact": 1}})
            self.assertEqual(report["scorable"], 1)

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

    def test_glossary_and_dialogue_normalize_the_same_way(self):
        ref = ass((1, 2, "Hello O’Brien."), (3, 4, "At Café."))
        out = ass((1, 2, "Hello O'Brien."), (3, 4, "At Cafe\u0301."))
        for names in ({"O’Brien": [], "Ｃａｆé": []}, {"Brian": ["O‘Brien"], "Place": ["Cafe\u0301"]}):
            with self.subTest(names=names):
                self.assertEqual(compare(out, ref, names)["outcomes"], {"exact": 2})

    def test_collision_after_normalization_is_ambiguous(self):
        data = ass((1, 2, "O'Brien"))
        for names in ({"O’Brien": [], "O'Brien": []}, {"Café": [], "Other": ["Cafe\u0301"]}):
            with self.assertRaises(ValueError):
                compare(data, data, names)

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


class StoredStages(unittest.TestCase):
    """Produce a verified subtitle with the real publisher, tones and synthetic recognition."""

    @classmethod
    def setUpClass(cls):
        from captionarr.store import Store
        from tests import test_demonstrate_episode as demo
        from tools import demonstrate_episode

        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        root = Path(folder.name)
        video = root / "Private.mkv"
        demo.episode(video)
        cls.state = root / "state"
        cls.final = video.with_suffix(".eng.ass")
        with Store(cls.state) as store:
            result = demonstrate_episode.run(store, video, demo.Listener(), lambda *a, **kw: None, named=demo.Named())
            if result != "done":
                raise AssertionError(result)
        cls.ref = root / "withheld.ass"
        want = list(demo.DUB)
        want[3] = (*want[3][:2], "Orrin")
        cls.ref.write_text(demo.generate.ass(demo.lines(want)))
        cls.names = root / "Private.json"
        cls.names.write_text(json.dumps({"Orrin": []}))

    def run_study(self, final, state, *extra):
        script = Path(__file__).resolve().parents[1] / "tools/study_ass_terms.py"
        result = subprocess.run([sys.executable, str(script), final, self.ref, self.names, "--state", state, *extra],
                                capture_output=True)
        for value in (b"Private", b"Orrin", b"zyphquorl", str(self.state).encode()):
            self.assertNotIn(value, result.stdout + result.stderr)
        return result

    def test_verified_repair_from_copy_without_modifying_snapshot(self):
        copy = self.state.parent / "renamed.ass"
        copy.write_bytes(self.final.read_bytes())
        files = set(self.state.iterdir())
        before = (self.state / "state.db").read_bytes()
        result = self.run_study(copy, self.state)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["first_prompt_paths"], {"unknown": {"different/exact/exact": 1}})
        self.assertEqual(report["repair_paths"], {"different/exact/exact/exact": 1})
        self.assertEqual(report["changes"], {"fixed": 1})
        self.assertEqual(report["stages"]["first"], {"different": 1})
        self.assertEqual(report["stages"]["repair"], {"exact": 1})
        self.assertEqual(report["stages"]["second"], {"unknown": 1})
        self.assertEqual(report["outcomes"], {"exact": 1})
        self.assertEqual(set(self.state.iterdir()), files)
        self.assertEqual((self.state / "state.db").read_bytes(), before)
        self.assertEqual(copy.read_bytes(), self.final.read_bytes())

    def test_concentration_uses_verified_snapshot_without_writes(self):
        import hashlib

        root = self.state.parent
        digest = hashlib.sha256(self.final.read_bytes()).hexdigest()
        plan, answers = root / "study-plan.json", root / "study-answers.json"
        plan.write_text(json.dumps(dict(names={"Orrin": []}, episodes=[
            dict(file=self.final.name, sha256=digest, styles=["Dialogue"])])))
        answers.write_text(json.dumps(dict(references=[dict(file=self.ref.name, sha256=digest)])))
        script = Path(__file__).resolve().parents[1] / "tools/study_concentration.py"
        before = (self.state / "state.db").read_bytes()
        result = subprocess.run([sys.executable, script, plan, answers, "--state", self.state], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertTrue(report["reconstructed"])
        self.assertEqual((report["scorable"], report["first_unknown"], report["damaged"]["mentions"]), (1, 0, 0))
        self.assertNotIn(b"Orrin", result.stdout)
        self.assertEqual((self.state / "state.db").read_bytes(), before)

    def test_missing_state_and_edited_bytes_fail_closed(self):
        missing = self.state.parent / "PrivateAbsent"
        changed = self.state.parent / "PrivateEdit.ass"
        changed.write_bytes(self.final.read_bytes() + b"\n")
        for final, state in [(self.final, missing), (changed, self.state)]:
            result = self.run_study(final, state)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stderr), {"error": "invalid_or_unreadable_input"})
        self.assertFalse(missing.exists())

    def altered(self, change):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "state.db"
        path.write_bytes((self.state / "state.db").read_bytes())
        db = sqlite3.connect(path)
        try:
            with db:
                change(db)
        finally:
            db.close()
        return path.parent

    def test_refuse_sidecars_instead_of_ignoring_pending_changes(self):
        folder = self.altered(lambda db: None)
        for ending in ("-wal", "-shm", "-journal"):
            marker = folder / ("state.db" + ending)
            marker.touch()
            self.assertEqual(self.run_study(self.final, folder).returncode, 2)
            marker.unlink()

    def test_reject_mismatched_recognition_or_missing_decision(self):
        def replace_field(db):
            key, = db.execute("SELECT desired_revision FROM job WHERE action='subtitle'").fetchone()
            prefix, data = key.split(":", 1)
            values = json.loads(data)
            values[index] = value
            db.execute("UPDATE job SET desired_revision=? WHERE action='subtitle'", (prefix + ":" + json.dumps(values),))

        for index, value in [(2, "different"), (3, "99999"), (4, "99999"), (4, "1,1")]:
            with self.subTest(index=index, value=value):
                result = self.run_study(self.final, self.altered(replace_field))
                self.assertEqual(result.returncode, 2)
                self.assertFalse(result.stdout)

    def test_same_bytes_with_different_histories_are_ambiguous(self):
        def duplicate(db):
            db.executescript("""
                INSERT INTO job(request_key,item,recording,action,desired_revision,fence,state,created,updated)
                SELECT request_key,item,recording,action,desired_revision || ' ',fence+1,state,created,updated
                FROM job WHERE action='subtitle';
                INSERT INTO publication(job,item,recording,destination,attempt,generation,worker,requested)
                SELECT last_insert_rowid(),item,recording,destination,attempt,generation+1,worker,requested
                FROM publication;
                INSERT INTO delivery(publication,destination,state,intended_digest,installed_digest,created,updated)
                SELECT last_insert_rowid(),destination,state,intended_digest,installed_digest,created,updated
                FROM delivery;
            """)
        self.assertEqual(self.run_study(self.final, self.altered(duplicate)).returncode, 2)


class PairedOutputs(unittest.TestCase):
    def test_equal_denominators_can_hide_disjoint_mentions(self):
        ref = ass((1, 2, "Mira"), (3, 4, "Tavi"), (5, 6, "Mira"))
        result = paired(ass((1, 2, "Mira")), ass((3, 4, "Tavi")), ref, TERMS)
        self.assertEqual(result["coverage"], dict(both=0, baseline_only=1, candidate_only=1, neither=1))
        self.assertEqual(result["references"], 3)
        self.assertEqual(result["transitions"], {})
        for arm in ("baseline", "candidate"):
            self.assertIsNone(result[arm]["paired_exact_rate"])
            self.assertEqual(result[arm]["outcomes"], {"exact": 1, "unresolved": 2})

    def test_same_name_repeated_with_opposite_changes_and_a_deletion(self):
        ref = ass((1, 2, "Mira"), (3, 4, "Mira"), (5, 6, "Find Tavi now."))
        base = ass((1, 2, "Lady Mira"), (3, 4, "Mirror"), (5, 6, "Find now."))
        trial = ass((1, 2, "mira"), (3, 4, "Mira"), (5, 6, "Find Tavi now."))
        result = paired(base, trial, ref, TERMS)
        self.assertEqual(result["transitions"], {"exact/case_only": 1, "different/exact": 1, "absent/exact": 1})
        self.assertEqual((result["gained"], result["lost"]), (2, 1))
        self.assertEqual(result["baseline"]["paired_exact_rate"], 1/3)
        self.assertEqual(result["candidate"]["paired_exact_rate"], 2/3)
        for arm, data in (("baseline", base), ("candidate", trial)):
            self.assertEqual(result[arm]["outcomes"], compare(data, ref, TERMS)["outcomes"])

    def test_tie_does_not_count_as_loss_or_fix(self):
        ref = ass((1, 3, "Mira Mira"), (4, 5, "Find Tavi."))
        trial = ass((1, 3, "Mira"), (4, 5, "Find Tavi."), (7, 8, "Mira"))
        result = paired(ref, trial, ref, TERMS)
        self.assertEqual(result["coverage"]["baseline_only"], 2)
        self.assertEqual(result["candidate"]["ambiguous_output"], 2)
        self.assertEqual(result["candidate"]["unresolved_by_reason"]["tie_or_limit"], 2)
        self.assertEqual(result["transitions"], {"exact/exact": 1})
        self.assertEqual(result["lost"], 0)

    def test_cli_separate_styles_and_no_private_output(self):
        tool = Path(__file__).resolve().parents[1] / "tools/study_ass_terms.py"
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / f"Private{i}" for i in range(4)]
            for path, style in zip(paths, ("New", "Answer", "Old")):
                path.write_bytes(ass((1, 2, "PrivateName", style), (3, 4, "PrivateName", "Sign")))
            paths[3].write_text(json.dumps({"PrivateName": []}))
            cmd = [sys.executable, tool, paths[0], paths[1], paths[3], "--style", "New",
                   "--reference-style", "Answer", "--baseline-style", "Old"]
            run = subprocess.run([*cmd, "--baseline", paths[2]], capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertNotIn(b"Private", run.stdout + run.stderr)
            self.assertEqual(json.loads(run.stdout)["transitions"], {"exact/exact": 1})
            bad = subprocess.run(cmd, capture_output=True)
            self.assertEqual(bad.returncode, 2)
            self.assertNotIn(b"Private", bad.stderr)
