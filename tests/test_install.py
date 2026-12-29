"""Black-box tests for the readiness check. Every file here is imaginary."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "tools/check_install.py"


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.dir = Path(self.work.name)
        self.model = self.dir / "model"
        self.model.mkdir()
        for name, size in (("config.json", 12), ("model.bin", 64), ("tokenizer.json", 8)):
            (self.model / name).write_bytes(b"x" * size)
        self.letters = self.dir / "wav2vec2-base-960h"
        self.letters.mkdir()
        (self.letters / "model.onnx").write_bytes(b"x")
        (self.dir / "wav2vec2-base-960h.json").write_text(json.dumps({"digest": "0", "files": {"model.onnx": {"size": 1}}}))
        self.state = self.dir / "state"

    def run_check(self, *args):
        return subprocess.run(
            [sys.executable, str(CHECK), *args], text=True, capture_output=True, check=False
        )

    def run_with_library(self, *args, cards=1, device=""):
        """Run the check as if the speech library were installed, whatever this machine has."""
        driver = (
            "import sys; sys.path.insert(0, {tools!r}); import check_install; "
            "check_install.find_spec = lambda name: object(); import types; "
            "sys.modules['ctranslate2'] = types.SimpleNamespace(get_cuda_device_count=lambda: {cards}); "
            "raise SystemExit(check_install.main({args!r}))"
        ).format(tools=str(ROOT / "tools"), args=[str(one) for one in args], cards=cards)
        about = {**os.environ, "CAPTIONARR_DEVICE": device}
        return subprocess.run([sys.executable, "-c", driver], text=True, capture_output=True, check=False, env=about)

    def test_what_hears_has_to_be_there_or_chosen(self):
        for cards, device, fine, line in (
            (1, "", True, "a graphics card is there"), (0, "", False, "CAPTIONARR_DEVICE=cpu"),
            (0, "cpu", True, "the processor hears, as chosen"), (1, "toaster", False, "has to be cuda or cpu"),
        ):  # fmt: skip
            with self.subTest(cards=cards, device=device):
                said = self.run_with_library("--model", str(self.model), cards=cards, device=device)
                self.assertEqual(said.returncode == 0, fine, said.stdout)
                self.assertIn(line, said.stdout)

    def test_an_installation_that_is_there_is_said_to_be_there(self):
        said = self.run_with_library("--model", str(self.model), "--state", str(self.state))
        self.assertEqual(said.returncode, 0, said.stdout + said.stderr)
        self.assertEqual([line.split("  ")[0] for line in said.stdout.splitlines()], ["ok"] * 6)
        (self.letters / "model.onnx").unlink()
        said = self.run_with_library("--model", str(self.model))
        self.assertEqual(said.returncode, 1)
        self.assertIn("fetch it with provision_model.py wav2vec2-base-960h", said.stdout)

    def test_the_two_programs_are_reported_when_one_cannot_be_found(self):
        answer = subprocess.run(
            [sys.executable, "-c", "import sys; sys.path.insert(0, %r); import check_install; "
             "check_install.PROGRAMS = ('ffmpeg', 'a-program-nobody-has'); "
             "raise SystemExit(check_install.main(['--model', %r]))" % (str(ROOT / "tools"), str(self.model))],
            text=True, capture_output=True,
        )
        self.assertEqual(answer.returncode, 1)
        self.assertIn("a-program-nobody-has", answer.stdout)

    def test_a_model_without_a_file_says_which_one(self):
        (self.model / "tokenizer.json").unlink()
        said = self.run_with_library("--model", str(self.model), "--state", str(self.state))
        self.assertEqual(said.returncode, 1)
        self.assertIn("tokenizer.json", said.stdout)

    def test_a_model_is_held_to_its_own_record(self):
        files = {one.name: {"size": one.stat().st_size} for one in self.model.iterdir()}
        record = self.dir / "model.json"
        record.write_text(json.dumps({"digest": "0", "files": {**files, "vocabulary.json": {"size": 5}}}))
        said = self.run_with_library("--model", str(self.model))
        self.assertEqual(said.returncode, 1)
        self.assertIn("no vocabulary.json", said.stdout)
        (self.model / "vocabulary.json").write_bytes(b"xxxx")
        said = self.run_with_library("--model", str(self.model))
        self.assertEqual(said.returncode, 1)
        self.assertIn("4 bytes where its record says 5", said.stdout)
        (self.model / "vocabulary.json").write_bytes(b"xxxxx")
        said = self.run_with_library("--model", str(self.model))
        self.assertEqual(said.returncode, 0, said.stdout + said.stderr)
        self.assertIn("all 4 files there", said.stdout)
        record.write_text("[]")
        said = self.run_with_library("--model", str(self.model))
        self.assertEqual((said.returncode, said.stderr), (1, ""))
        self.assertIn("record of model cannot be read", said.stdout)

    def test_a_model_without_a_record_is_held_to_the_catalogue(self):
        self.model.rename(self.dir / "large-v3")
        said = self.run_with_library("--model", str(self.dir / "large-v3"))
        self.assertEqual(said.returncode, 1)
        self.assertIn("no preprocessor_config.json", said.stdout)

    def test_a_model_nobody_knows_is_not_called_complete(self):
        said = self.run_with_library("--model", str(self.model))
        self.assertEqual(said.returncode, 0, said.stdout + said.stderr)
        self.assertIn("only three files were looked at", said.stdout)

    def test_an_empty_model_file_is_not_a_model(self):
        (self.model / "model.bin").write_bytes(b"")
        said = self.run_with_library("--model", str(self.model), "--state", str(self.state))
        self.assertEqual(said.returncode, 1)
        self.assertIn("empty", said.stdout)

    def test_a_state_folder_that_cannot_be_made_is_reported(self):
        blocker = self.dir / "blocker"
        blocker.write_text("a file where a folder should be", encoding="utf-8")
        said = self.run_with_library("--model", str(self.model), "--state", str(blocker / "state"))
        self.assertEqual(said.returncode, 1)
        self.assertIn("cannot be written", said.stdout)

    def test_nothing_asked_for_asks_nothing_of_a_model(self):
        said = self.run_check()
        self.assertEqual(said.returncode, 0, said.stdout + said.stderr)
        self.assertEqual(len(said.stdout.strip().splitlines()), 6)
        self.assertIn("no model asked for", said.stdout)

    def test_nothing_is_written_into_the_state_folder_afterwards(self):
        self.run_check("--model", str(self.model), "--state", str(self.state))
        self.assertEqual(list(self.state.iterdir()), [])

    def test_the_speech_library_is_required_when_a_model_is_asked_for(self):
        driver = (
            "import sys; sys.path.insert(0, {tools!r}); import check_install; "
            "check_install.find_spec = lambda name: None; "
            "raise SystemExit(check_install.main(['--model', {model!r}]))"
        ).format(tools=str(ROOT / "tools"), model=str(self.model))
        answer = subprocess.run([sys.executable, "-c", driver], text=True, capture_output=True, check=False)
        self.assertEqual(answer.returncode, 1)
        self.assertIn("faster_whisper, ctranslate2, tokenizers, onnxruntime is not installed", answer.stdout)
        self.assertIn("requirements-speech.txt", answer.stdout)

    def test_with_a_speech_service_the_key_is_needed_and_no_model(self):
        key = self.dir / "key"
        ask = [sys.executable, str(CHECK), "--model", str(self.dir / "nowhere")]
        about = {**os.environ, "CAPTIONARR_SPEECH": "http://127.0.0.1:1", "CAPTIONARR_SPEECH_KEY": str(key)}
        for held in (None, "\n"):
            if held is not None:
                key.write_text(held)
            said = subprocess.run(ask, text=True, capture_output=True, check=False, env=about)
            self.assertEqual((said.returncode, said.stderr), (1, ""))
            self.assertIn("missing  CAPTIONARR_SPEECH_KEY", said.stdout)
            self.assertNotIn(str(key), said.stdout)
        key.write_text("a made-up key\n")
        said = subprocess.run(ask, text=True, capture_output=True, check=False, env=about)
        self.assertEqual(said.returncode, 0, said.stdout + said.stderr)
        self.assertNotIn("made-up", said.stdout)
        said = subprocess.run(ask, text=True, capture_output=True, check=False, env={**about, "CAPTIONARR_SPEECH": " "})
        self.assertEqual(said.returncode, 1)
        self.assertIn("no model folder", said.stdout)

    def test_without_a_model_no_library_is_expected(self):
        said = self.run_check()
        self.assertIn("no model asked for", said.stdout)
        self.assertEqual(said.returncode, 0)


if __name__ == "__main__":
    unittest.main()
