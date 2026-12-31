"""Exercise the model budget adapter without installing optional speech libraries."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from captionarr import whisper
from tools import provision_model, study_local_hints as hints
from tools.study_term_retrieval import Source, Term


class Budget(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.folder / "tokenizer.json"
        self.data = b"synthetic"
        self.file.write_bytes(self.data)
        entry = {"files": {"tokenizer.json": (len(self.data), hashlib.sha256(self.data).hexdigest())}}
        self.enterContext(patch.dict(provision_model.MODELS, {"fixture": entry}))
        self.prompts = []

        def encode(prompt, *, add_special_tokens):
            self.assertFalse(add_special_tokens)
            self.prompts.append(prompt)
            return SimpleNamespace(ids=range(len(prompt.encode())))

        tokenizer = SimpleNamespace(encode=encode)
        self.loader = Mock()
        self.loader.from_buffer.return_value = tokenizer
        self.loader.from_file.return_value = tokenizer
        module = SimpleNamespace(Tokenizer=self.loader, __version__="0.23.3")
        self.enterContext(patch.dict("sys.modules", {"tokenizers": module}))
        self.module = module

    def test_whisper_boundary_includes_space_and_separator(self):
        count = hints.model_counter(self.folder, "fixture")
        for delta in (-1, 0, 1):
            order = ("É", "A" * (whisper.ROOM - 5 + delta), "Z")
            request = SimpleNamespace(folder=self.folder, names=order)
            actual = hints._fit(order, whisper.ROOM, count)
            self.assertEqual(actual, order[:whisper.Whisper._fitting(request)])
            self.assertEqual(len(actual), 2 if delta <= 0 else 1)
        self.assertEqual(self.prompts[0], " É")
        self.assertTrue(self.prompts[1].startswith(" É, "))
        self.loader.from_buffer.assert_called_once_with(self.data)

    def test_reject_mismatched_files_and_missing_library(self):
        with self.assertRaisesRegex(ValueError, "^unreadable speech tokenizer$"):
            hints.model_counter(self.folder / "absent", "fixture")
        for data in (b"short", self.data + b"x", b"synthetiX"):
            self.file.write_bytes(data)
            with self.assertRaises(ValueError):
                hints.model_counter(self.folder, "fixture")
        self.file.write_bytes(self.data)
        with self.assertRaises(ValueError):
            hints.model_counter(self.folder, "unknown")
        with patch.dict("sys.modules", {"tokenizers": None}):
            with self.assertRaises(RuntimeError):
                hints.model_counter(self.folder, "fixture")
        self.module.__version__ = "other"
        with self.assertRaises(RuntimeError):
            hints.model_counter(self.folder, "fixture")
        self.loader.from_buffer.assert_not_called()

    def test_all_windows_share_verified_bytes_and_whisper_room(self):
        source = Source("catalog", "1", "v1")
        terms = [Term(i, "S", "en", 1, 5, letter * 100, 1, "approved", source)
                 for i, letter in enumerate("AB", 1)]
        text = " ".join(t.preferred for t in terms)
        plan = dict(show="S", dub="en", episode=1, windows=[(0, 10), (10, 20)], terms=terms,
                    lines=[hints.Span(0, 10, text)], hearing=[], corrections=[], live={source}, transcripts={})
        frozen = hints.freeze_model([plan], self.folder, "fixture")
        self.assertEqual(len(frozen), 2)
        for item in frozen:
            for order in item.orders:
                self.assertEqual(order, (terms[0].preferred,))
        self.loader.from_buffer.assert_called_once_with(self.data)
