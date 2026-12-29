"""The count of the proper terms that are said, on made-up names."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.fixtures.episodes import generate
from tools import package_inputs, study_terms as tool
from tools.score_captions import InvalidInput
from tools.study_names import words_of

TOOL = Path(__file__).resolve().parents[1] / "tools/study_terms.py"
TITLES = {
    "character": ["Mira Vale", "Orrin (Captain)", "Hope Reed"],
    "place": ["Sable Harbor", "Mira"],
    "group": ["The Lamplighters"],
}
LINES = [
    "Is Mira Vale in Sable Harbor?",
    "No, but Mira went to Sable Harbor with Orrin.",
    "We hope the Lamplighters know Quillon.",
]


def said(lines=LINES, titles=TITLES):
    return tool.said(words_of(lines), tool.kinds_of(titles, {"hope"})[0])


class Said(unittest.TestCase):
    def test_each_kind_is_counted_as_it_is_said(self):
        counts = tool.count({"e": said()}, {})
        rows = {k: (v["terms"], v["places"]) for k, v in counts["kinds"].items()}
        self.assertEqual(rows["character"], (3, 3))  # Mira Vale, Mira and Orrin
        self.assertEqual(rows["place"], (1, 2))
        self.assertEqual(rows["group"], (1, 1))
        self.assertEqual(rows["unsorted"], (1, 1))  # Quillon

    def test_a_term_of_two_kinds_goes_to_the_first_and_is_said(self):
        spellings, twice = tool.kinds_of(TITLES, set())
        self.assertEqual((spellings["Mira"], twice), ("character", 1))

    def test_a_kind_that_nobody_knows_is_refused(self):
        for bad in ({"thing": []}, {"character": "Mira"}, {"character": [1]}, []):
            with self.subTest(bad), self.assertRaises(InvalidInput):
                tool.kinds_of(bad, set())

    def test_two_unsorted_words_side_by_side_are_one_term(self):
        found = said(["I saw Quillon Marsh and Dorr today."])
        self.assertEqual([t for _, t in found.places], ["Quillon Marsh", "Dorr"])

    def test_the_start_of_a_sentence_and_i_are_no_terms(self):
        self.assertEqual(said(["Tomorrow I'm going. Then I rest."]).places, [])

    def test_the_first_word_after_a_dash_is_no_term(self):
        words = words_of(["- We go,\\N- Tomorrow with Quillon"])
        self.assertEqual([t for _, t in tool.said(words, {}).places], ["Quillon"])


class Sent(unittest.TestCase):
    def count(self, **arms):
        return tool.count({"e": said()}, {name: {"e": sent} for name, sent in arms.items()})["arms"]

    def test_a_name_covers_what_is_said_of_it(self):
        got = self.count(a=["Mira Vale", "Orrin Tal"])["a"]
        self.assertEqual(got["covered"]["character"], {"terms": 3, "places": 3})
        self.assertEqual((got["covered"]["place"], got["sent"], got["unsaid"]), ({"terms": 0, "places": 0}, 2, 0))

    def test_parts_of_two_names_do_not_cover_a_third(self):
        self.assertEqual(self.count(a=["Sable Court", "Old Harbor"])["a"]["covered"]["place"]["places"], 0)

    def test_a_name_that_nobody_says_is_counted(self):
        # "the" is said, and "hope" is said as a word, but neither is the name.
        got = self.count(a=["The Kessa", "Hope Reed", "Mira"])["a"]
        self.assertEqual((got["sent"], got["unsaid"]), (3, 2))

    def test_what_a_source_adds_to_the_first_one(self):
        got = self.count(now=["Mira"], more=["Sable Harbor", "Kessa"])
        self.assertNotIn("new", got["now"])
        self.assertEqual(got["more"]["new"], {"terms": 1, "places": 2, "unsaid": 1})
        self.assertEqual(got["more"]["lost"], {"terms": 1, "places": 1})

    def test_places_count_in_each_episode_and_terms_once_in_a_show(self):
        got = tool.count({"e": said(), "f": said()}, {"a": {"e": ["Orrin"], "f": ["Orrin"]}})
        self.assertEqual((got["kinds"]["character"]["terms"], got["kinds"]["character"]["places"]), (3, 6))
        self.assertEqual(got["arms"]["a"]["covered"]["character"], {"terms": 1, "places": 2})
        self.assertEqual(got["arms"]["a"]["sent"], 2)

    def test_an_arm_needs_a_list_for_every_episode(self):
        with self.assertRaises(InvalidInput):
            tool.count({"e": said(), "f": said()}, {"a": {"e": []}})


class Command(unittest.TestCase):
    def test_it_prints_counts_and_keeps_the_words_in_the_private_file(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "titles.json").write_text(json.dumps(TITLES))
            (folder / "sent.json").write_text(json.dumps(["Mira", "Kessa"]))
            episode = {"input": "in", "withheld": "out", "sent": {"now": "sent.json"}}
            (folder / "plan.json").write_text(json.dumps([{"titles": "titles.json", "episodes": [episode]}] * 2))
            said, out = io.StringIO(), folder / "unsorted.json"
            with mock.patch.object(tool, "reference", return_value=words_of(LINES)), contextlib.redirect_stdout(said):
                self.assertEqual(tool.main([str(folder / "plan.json"), "--unsorted", str(out)]), 0)
            report = json.loads(said.getvalue())
            self.assertEqual([len(report["shows"]), report["all"]["kinds"]["place"]["places"]], [2, 4])
            self.assertEqual(report["all"]["arms"]["now"]["unsaid"], 2)
            for private in ("Mira", "Quillon", "Sable", "Kessa", str(folder)):
                self.assertNotIn(private, said.getvalue())
            self.assertEqual(json.loads(out.read_text()), [{"Quillon": 1}] * 2)

    def test_it_reads_the_captions_of_a_packaged_episode(self):
        with tempfile.TemporaryDirectory() as folder:
            folder, matrix = Path(folder), generate.load()
            matrix["cases"] = [c for c in matrix["cases"] if c["id"] == "delivered"]
            video = generate.build(folder / "made", matrix)["delivered"]["video"]
            streams = generate.streams(video)
            audio = next(n for n, s in enumerate(streams) if (s["kind"], s["language"]) == ("audio", "eng"))
            given, hidden = (next(n for n, s in enumerate(streams) if s["title"] == t) for t in ("Full Subtitles", "English Dub"))
            package_inputs.package(video, [audio], given, hidden, folder / "in", folder / "out")
            (folder / "titles.json").write_text(json.dumps({"character": ["Orrin"]}))
            plan = [{"titles": "titles.json", "episodes": [{"input": "in", "withheld": "out"}]}]
            (folder / "plan.json").write_text(json.dumps(plan))
            done = subprocess.run([sys.executable, "-B", str(TOOL), str(folder / "plan.json")], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertGreater(json.loads(done.stdout)["all"]["kinds"]["character"]["places"], 0)
            with mock.patch.object(tool.scorer, "read_cards", return_value=([], {})) as read:
                tool.study([{**plan[0], "episodes": [{**plan[0]["episodes"][0], "styles": ["Own"]}]}], folder, ["All"])
            self.assertEqual(read.call_args.args[1], ["Own"])
            (folder / "titles.json").write_text("{")
            done = subprocess.run([sys.executable, "-B", str(TOOL), str(folder / "plan.json")], capture_output=True, text=True)
            self.assertEqual((done.returncode, json.loads(done.stderr)), (2, {"error": "invalid_json"}))


if __name__ == "__main__":
    unittest.main()
