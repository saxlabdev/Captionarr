"""Hears speech with faster-whisper on this computer. An optional install: ``requirements-speech.txt``.

The model is a local folder. Nothing is ever downloaded: a file that is missing is an error before anything is loaded.
"""

from __future__ import annotations

import dataclasses
import functools
import hashlib
import importlib
import os
import pathlib
from collections.abc import Iterable, Iterator, Mapping

from .recognition import Request, Word
from .speech import RATE, Limits, Passage

NEEDED = ("config.json", "model.bin", "tokenizer.json")  # without the last one the library would go online for it
# The library finds the voices, cuts at pauses and hears the parts in batches. Windows that ended anywhere cost full stops
# and added words.
SETTINGS = {"beam_size": 7, "best_of": 7, "vad_filter": True, "batch_size": 8}
VOICE = {"min_silence_duration_ms": 160}  # for the detector that comes with the library, which has the same default
# The model can leave out what it was given. Where the detector hears a voice for LOST seconds without any word, that
# place is heard once more, and counts if its words have at least SURE as their mean probability.
LOST, SURE = 3.0, 0.6
# This way of hearing tries nothing again and leaves nothing out by them, although the library names them.
LIMITS = ("log_prob_threshold", "compression_ratio_threshold", "no_speech_threshold")
COMPUTE = {"cuda": "float16", "cpu": "int8_float32"}  # by their full names; "int8" would mean another one on each
ROOM = 223  # tokens of names. The library cuts what is longer without a word
DEVICE = "CAPTIONARR_DEVICE"  # "cuda" for the graphics card, as without it, or "cpu" for the processor
SEED = 0  # hard passages are decoded by chance


class Missing(Exception):
    """Something has to be installed first. The message says what, and holds no path."""


class NoCard(Missing):
    """Never a reason to take the processor instead: that is much slower, and nobody would be told."""

    reason = "no_graphics_card"

    def __init__(self):
        super().__init__("no NVIDIA graphics card can be used here. Let another computer hear (CAPTIONARR_SPEECH), "
                         f"or choose the processor, which is much slower ({DEVICE}=cpu)")  # fmt: skip


def chosen(environ: Mapping[str, str] = os.environ) -> str:
    """What was chosen to hear with on this computer."""
    device = environ.get(DEVICE, "").strip().lower() or "cuda"
    if device not in COMPUTE:
        raise Missing(f"{DEVICE} has to be cuda or cpu")
    return device


def _library(name: str):
    try:
        return importlib.import_module(name)
    except ImportError as error:
        raise Missing(f"{name} is not installed; see requirements-speech.txt") from error


class Changed(Exception):
    """The files of the model are not those that the request names. Words of two models must never share a run."""


def _files(folder: pathlib.Path) -> dict[str, tuple]:
    """The files of a model, each with what changes when somebody replaces it or writes to it."""
    try:
        found = {p.name: p.stat() for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")}
    except OSError as error:
        raise Missing("the folder of the speech model cannot be read") from error
    if missing := [name for name in NEEDED if name not in found]:
        raise Missing(f"the speech model has no {missing[0]}")
    return {name: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns) for name, s in found.items()}


def _digest(folder: pathlib.Path) -> tuple[str, dict[str, tuple]]:
    """Which model this is: the names and bytes of its files, never where they are. With the files as they were read."""
    files, whole = _files(folder), hashlib.sha256()
    try:
        for name in sorted(files):
            with open(folder / name, "rb") as f:
                whole.update(f"{name}\0{hashlib.file_digest(f, 'sha256').hexdigest()}\n".encode())
    except OSError as error:
        raise Missing("the folder of the speech model cannot be read") from error
    if _files(folder) != files:
        raise Changed("the speech model changed while it was read")
    return whole.hexdigest(), files


class Whisper:
    """A :class:`speech.Recognizer`. The model is loaded when a piece is heard, and not to look up old words.

    ``prompt`` and ``names`` are given to every window, the most
    important first: those from the first one without room on are left out, and the request holds what was sent."""

    def __init__(
        self,
        folder,
        *,
        device: str | None = None,
        compute: str | None = None,
        language="en",
        prompt="",
        names: Iterable[str] = (),
    ):
        self.folder, self.language, self.prompt = pathlib.Path(folder), language, prompt
        if isinstance(names, str):
            raise ValueError("names are a list, not one text")
        names = tuple(names)
        if not all(isinstance(n, str) for n in names):
            raise ValueError("every name is a text")
        self.names = tuple(dict.fromkeys(name for n in names if (name := " ".join(n.split()))))
        if self.names and prompt:
            raise ValueError("give a prompt or names, not both")
        self._runtime = _library("ctranslate2")
        self.device = device or chosen()
        if self.device not in COMPUTE:
            raise ValueError("the device is cuda or cpu")
        if self.device == "cuda" and not self._runtime.get_cuda_device_count():
            raise NoCard
        self.compute = compute or COMPUTE[self.device]

    @functools.cached_property
    def _request(self) -> Request:
        versions = f"faster-whisper {_library('faster_whisper').__version__}, ctranslate2 {self._runtime.__version__}"
        how = {**SETTINGS, "device": self.device, "compute": self.compute, "seed": SEED}
        _library("onnxruntime")  # comes with faster-whisper, and its detector fails late without it
        how |= {"voice": VOICE, "lost": {"seconds": LOST, "probability": SURE}}
        revision, self._read = _digest(self.folder)
        prompt = self.prompt
        self._sent = self._fitting()  # after the digest, so that a tokenizer replaced since then is noticed
        if self._sent:
            prompt = ", ".join(self.names[: self._sent])
            how["prompt_as"] = "hotwords"  # only then, so that a run without names stays the same run
        return Request(versions, "whisper", revision, self.language, prompt, {}, how)

    def _fitting(self) -> int:
        """How many names have room, whole and from the first one on, counted as the library does."""
        if not self.names:
            return 0
        count = _library("tokenizers").Tokenizer.from_file(str(self.folder / "tokenizer.json"))
        for many in range(1, len(self.names) + 1):
            if len(count.encode(f" {', '.join(self.names[:many])}", add_special_tokens=False).ids) > ROOM:
                return many - 1
        return len(self.names)

    @property
    def left_out(self) -> tuple[str, ...]:
        """The names without room, which are not sent. Whoever shows a list of names can say so."""
        if not self.names:
            return ()
        self.request()  # counts them, for the files whose digest it holds
        return self.names[self._sent :]

    def request(self) -> Request:
        return self._request

    def _model(self):
        """A model that was never used. The chance goes on inside a loaded one and cannot be set back, so with the same
        one the words of a piece would depend on the pieces before it. Loading takes about a second."""
        asked, files = self.request(), _files(self.folder)  # all are there, so the library need not go online
        if files != self._read:  # touched, copied back or replaced: only the bytes can tell
            revision, files = _digest(self.folder)
            if revision != asked.revision:
                raise Changed("the speech model is not the one that was asked")
            self._read = files
        self._runtime.set_random_seed(SEED)
        model = _library("faster_whisper").WhisperModel(
            os.path.abspath(self.folder), device=self.device, compute_type=self.compute, local_files_only=True
        )
        if _files(self.folder) != files:
            raise Changed("the speech model changed while it was loaded")
        if model.model.compute_type != self.compute:  # it changes to another one with no more than a warning
            raise Missing(f"the model runs with {model.model.compute_type} here, not with {self.compute}")
        return model

    def hear(self, samples: bytes) -> Iterator[Word | Passage | Limits]:
        # As numbers and not as a file, which the library would decode once more with yet another library.
        sound = _library("numpy").frombuffer(samples, "<i2").astype("float32") / 32768
        length, asked = len(samples) / 2 / RATE, self.request()
        way = asked.settings.get("prompt_as", "initial_prompt")
        library = _library("faster_whisper")
        model = library.BatchedInferencePipeline(self._model())

        def heard(begin: float, end: float) -> list[tuple[list[Word], Passage]]:
            segments, _ = model.transcribe(
                sound[round(begin * RATE) : round(end * RATE)], language=self.language or None,
                **{way: asked.prompt or None}, word_timestamps=True, vad_parameters=dict(VOICE), **SETTINGS,
            )  # fmt: skip
            return _in_order([_said(segment, begin, end) for segment in segments])

        yield Limits(dict.fromkeys(LIMITS), f"faster-whisper {library.__version__} uses none in batches")
        found = heard(0.0, length)
        ears = _library("faster_whisper.vad")
        voices = ears.get_speech_timestamps(sound, ears.VadOptions(**VOICE))
        spoken = [(v["start"] / RATE, v["end"] / RATE) for v in voices]
        for begin, end in _lost(spoken, [w for words, _ in found for w in words], length):
            again = [one for one in heard(begin, end) if one[0]]
            sure = [w.confidence for words, _ in again for w in words]
            if sure and sum(sure) / len(sure) >= SURE:
                found = _between(found, again, begin)
        for words, passage in found:
            yield from words
            yield passage


def _said(segment, begin: float, end: float) -> tuple[list[Word], Passage]:
    """A segment of the library, which was given the sound from ``begin`` to ``end``."""

    def times(one) -> tuple[float, float]:
        # It fills a part up to whole seconds, so a time can lie outside the sound.
        start = min(max(begin, begin + float(one.start)), end)
        return start, min(max(start, begin + float(one.end)), end)

    words = [
        Word(w.word, *times(w), min(1.0, max(0.0, float(w.probability)))) for w in segment.words or () if w.word.strip()
    ]
    silence = min(1.0, max(0.0, float(segment.no_speech_prob)))
    signals = float(segment.compression_ratio), float(segment.avg_logprob), segment.temperature
    return words, Passage(*times(segment), silence, *signals)


def _in_order(found: list[tuple[list[Word], Passage]]) -> list[tuple[list[Word], Passage]]:
    """No word starts after the one that follows it. For the same reason the last of a part can lie in the next part."""
    out, following = [], float("inf")
    for words, passage in reversed(found):
        kept = []
        for w in reversed(words):
            if w.start > following:
                w = dataclasses.replace(w, start=following, end=following)
            following = w.start
            kept.insert(0, w)
        if kept != words:
            passage = dataclasses.replace(passage, start=min(passage.start, kept[0].start), end=kept[-1].end)
        out.insert(0, (kept, passage))
    return out


def _lost(spoken: list[tuple[float, float]], words: list[Word], length: float) -> list[tuple[float, float]]:
    """Where a voice is heard for ``LOST`` seconds or more between two words, or before the first or after the last."""
    out, at = [], 0.0
    for start, end in [*((w.start, w.end) for w in words), (length, length)]:
        voices = [(max(a, at), min(b, start)) for a, b in spoken if min(b, start) > max(a, at)]
        if sum(b - a for a, b in voices) >= LOST:
            out.append((voices[0][0], voices[-1][1]))
        at = max(at, end)
    return out


def _between(found: list, again: list, begin: float) -> list:
    """The passages in the order of time. One that goes on around the place is divided there."""
    before, after = [], []
    for words, passage in found:
        early, late = [w for w in words if w.start < begin], [w for w in words if w.start >= begin]
        if early and late:
            before.append((early, dataclasses.replace(passage, end=early[-1].end)))
            after.append((late, dataclasses.replace(passage, start=late[0].start)))
        else:
            (before if passage.start < begin else after).append((words, passage))
    return [*before, *again, *after]
