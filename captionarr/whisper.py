"""Hears speech with faster-whisper on this computer. An optional install: ``requirements-speech.txt``.

The model is a local folder. Nothing is ever downloaded: a file that is missing is an error before anything is loaded.
"""

from __future__ import annotations

import dataclasses
import functools
import hashlib
import importlib
import itertools
import json
import os
import pathlib
from collections.abc import Iterable, Iterator, Mapping

from . import align
from .recognition import Request, Word
from .speech import RATE, Limits, Passage, told

NEEDED = ("config.json", "model.bin", "tokenizer.json")  # without the last one the library would go online for it
# Every second is heard, in parts that end in a pause: windows that ended anywhere cost full stops and added words. The
# detector that comes with the library only says where the pauses are. Without time marks the model adds fewer words.
SETTINGS = {"batch_size": 4, "beam_size": 7, "without_timestamps": True}
MOST = 29.9  # seconds of a part; the model takes 30
PAUSES = {"threshold": 0.5, "min_silence_duration_ms": 160, "speech_pad_ms": 0}
# A part that repeats itself, by how well its text can be compressed, is heard again by the usual call, which can try
# more than once.
STUCK = 2.4
AGAIN = {"beam_size": 7, "best_of": 7, "condition_on_previous_text": False}
# The model can leave out what it was given. Where there is a voice for LOST seconds without any word, that place is
# heard once more with EDGE seconds around it, and counts if its words have at least SURE as their mean probability.
LOST, SURE, EDGE = 3.0, 0.6, 0.2
# The library names these, but uses none of them in batches.
LIMITS = ("log_prob_threshold", "compression_ratio_threshold", "no_speech_threshold")
COMPUTE = {"cuda": "float16", "cpu": "int8_float32"}  # by their full names; "int8" would mean another one on each
ROOM = 200  # tokens of translated lines. The library cuts what is longer than 223 without a word
TOUCH = 0.3  # seconds of a line that have to be in a part, or half of a shorter one, or the part is not given it
# The model that finds where each word begins. It stands beside the speech model.
LETTERS, LETTERS_NEEDED = "wav2vec2-base-960h", ("model.onnx",)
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
    # onnxruntime, which finds the pauses, reports to Microsoft from its import on. Its own function would be too late.
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"
    try:
        return importlib.import_module(name)
    except ImportError as error:
        raise Missing(f"{name} is not installed; see requirements-speech.txt") from error


class Changed(Exception):
    """The files of the model are not those that the request names. Words of two models must never share a run."""


def _files(folder: pathlib.Path, needed=NEEDED) -> dict[str, tuple]:
    """The files of a model, each with what changes when somebody replaces it or writes to it."""
    try:
        found = {p.name: p.stat() for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")}
    except OSError as error:
        if needed is LETTERS_NEEDED:
            raise Missing(f"the model for the start of each word is missing; fetch it with provision_model.py {LETTERS}") from error
        raise Missing("the folder of the speech model cannot be read") from error
    if missing := [name for name in needed if name not in found]:
        raise Missing(f"{'the model for the start of each word' if needed is LETTERS_NEEDED else 'the speech model'} has no {missing[0]}")
    return {name: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns) for name, s in found.items()}


def _digest(folder: pathlib.Path, needed=NEEDED) -> tuple[str, dict[str, tuple]]:
    """Which model this is: the names and bytes of its files, never where they are. With the files as they were read."""
    files, whole = _files(folder, needed), hashlib.sha256()
    try:
        for name in sorted(files):
            with open(folder / name, "rb") as f:
                whole.update(f"{name}\0{hashlib.file_digest(f, 'sha256').hexdigest()}\n".encode())
    except OSError as error:
        raise Missing("a file of the speech models cannot be read") from error
    if _files(folder, needed) != files:
        raise Changed("the speech model changed while it was read")
    return whole.hexdigest(), files


class Whisper:
    """A :class:`speech.Recognizer`. The model is loaded when a piece is heard, and not to look up old words.

    ``prompt`` is given before every part. ``lines`` are a translation of what is heard: the first and last second, from
    the start of the picture, and the text. Each part is given those of its own moment, so that the model knows which
    names and words to expect. The request holds a digest of them and never the text."""

    def __init__(
        self,
        folder,
        *,
        device: str | None = None,
        compute: str | None = None,
        language="en",
        prompt="",
        lines: Iterable[tuple[float, float, str]] = (),
    ):
        self.folder, self.language, self.prompt = pathlib.Path(folder), language, prompt
        self.lines = told(lines)
        if self.lines and prompt:
            raise ValueError("give a prompt or lines, not both")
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
        how |= {"cut": {"most": MOST, **PAUSES}, "stuck": {"compression": STUCK, **AGAIN}}
        revision, self._read = _digest(self.folder)
        if self.lines:
            which = hashlib.sha256(json.dumps(self.lines, ensure_ascii=False).encode()).hexdigest()
            how["told"] = {"lines": which, "room": ROOM, "touch": TOUCH}
        how["lost"] = {"seconds": LOST, "probability": SURE, "edge": EDGE}
        letters, self._letters = _digest(self.folder.absolute().parent / LETTERS, LETTERS_NEEDED)
        how["starts"] = {"model": letters, "most": align.MOST, "around": align.AROUND}
        return Request(versions, "whisper", revision, self.language, self.prompt, {}, how)

    def _given(self, begin: float, end: float) -> str:
        """The lines of this moment, each text once. If there is no room, the first ones are left out as a whole."""
        texts = list(dict.fromkeys(
            text for first, last, text in self.lines
            if min(last, end) - max(first, begin) >= min(TOUCH, (last - first) / 2)
        ))  # fmt: skip
        while texts and len(self._count.encode(f" {' '.join(texts)}", add_special_tokens=False).ids) > ROOM:
            del texts[0]
        return " ".join(texts)

    @functools.cached_property
    def _count(self):
        return _library("tokenizers").Tokenizer.from_file(str(self.folder / "tokenizer.json"))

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

    def hear(self, samples: bytes, begin: float = 0.0) -> Iterator[Word | Passage | Limits]:
        # As numbers and not as a file, which the library would decode once more with yet another library.
        sound = _library("numpy").frombuffer(samples, "<i2").astype("float32") / 32768
        length = len(samples) / 2 / RATE
        version, model = _library("faster_whisper").__version__, self._model()
        yield Limits(dict.fromkeys(LIMITS), f"faster-whisper {version} uses none in batches")
        spoken = _voices(sound)
        together: dict[str, list[tuple[float, float]]] = {}  # the library takes one text for all parts of a call
        for a, b in _cut(length, spoken):
            together.setdefault(self._given(begin + a, begin + b) or self.prompt, []).append((a, b))
        heard = {}
        for text, parts in together.items():
            heard.update(zip(parts, self._heard(model, sound, parts, text)))
        found = [one for part in sorted(heard) for one in heard[part]]  # in the order of the sound again
        for first, last in _lost(spoken, [w for words, _ in found for w in words], length):
            parts = _cut(last - first, _voices(sound[int(first * RATE) : int(last * RATE)]))
            again = self._heard(model, sound, [(first + a, first + b) for a, b in parts], "")
            more = [one for part in again for one in part if one[0]]
            sure = [w.confidence for words, _ in more for w in words]
            if sure and sum(sure) / len(sure) >= SURE:
                found += more
        said = list(_in_order(found))
        placed = iter(self._aligner.placed(sound, [one for one in said if isinstance(one, Word)]))
        yield from (next(placed) if isinstance(one, Word) else one for one in said)

    @functools.cached_property
    def _aligner(self) -> align.Aligner:
        folder, asked = self.folder.absolute().parent / LETTERS, self.request().settings["starts"]["model"]
        if _files(folder, LETTERS_NEEDED) != self._letters:
            revision, self._letters = _digest(folder, LETTERS_NEEDED)
            if revision != asked:
                raise Changed("the model for the start of each word is not the one that was asked")
        session = _library("onnxruntime").InferenceSession(str(folder / LETTERS_NEEDED[0]), providers=["CPUExecutionProvider"])
        if _files(folder, LETTERS_NEEDED) != self._letters:
            raise Changed("the model for the start of each word changed while it was loaded")
        return align.Aligner(session, _library("numpy"))

    def _heard(self, model, sound, parts: list[tuple[float, float]], prompt: str) -> list[list[tuple[list[Word], Passage]]]:
        """For each part of the sound what is said there, heard for itself."""
        how = {"language": self.language or None, "word_timestamps": True}
        segments, _ = _library("faster_whisper").BatchedInferencePipeline(model).transcribe(
            sound, clip_timestamps=[{"start": a, "end": b} for a, b in parts], initial_prompt=prompt or None,
            **how, **SETTINGS,
        )  # fmt: skip
        of: list[list] = [[] for _ in parts]
        for segment in segments:  # each says only where its part began, in hundredths of a second
            of[min(range(len(parts)), key=lambda n: abs(parts[n][0] - segment.seek / 100))].append(segment)
        out = []
        for (begin, end), own in zip(parts, of):
            at = 0.0
            if any(segment.compression_ratio > STUCK for segment in own):
                own, _ = model.transcribe(sound[int(begin * RATE) : int(end * RATE)], **how, **AGAIN)
                at = begin
            out.append([_said(segment, at, begin, end) for segment in own])
        return out


def _voices(sound) -> list[tuple[float, float]]:
    ears = _library("faster_whisper.vad")
    return [(v["start"] / RATE, v["end"] / RATE) for v in ears.get_speech_timestamps(sound, ears.VadOptions(**PAUSES))]


def _cut(length: float, spoken: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Parts that hold every second. Each ends in the middle of the last pause in reach, or after ``MOST`` seconds."""
    pauses, out, at = [(a[1] + b[0]) / 2 for a, b in zip(spoken, spoken[1:])], [], 0.0
    while length - at > MOST:
        near = [p for p in pauses if at + 1 < p <= at + MOST]
        out.append((at, near[-1] if near else at + MOST))
        at = out[-1][1]
    return [*out, (at, length)]


def _said(segment, at: float, begin: float, end: float) -> tuple[list[Word], Passage]:
    """A segment of the library whose times count from ``at``, kept inside its part from ``begin`` to ``end``."""

    def times(one) -> tuple[float, float]:
        # The library fills a part up to whole seconds, so a time can lie outside of it.
        first, last = (min(max(at + float(t), begin), end) for t in (one.start, one.end))
        return first, max(first, last)

    words = [
        Word(w.word, *times(w), min(1.0, max(0.0, float(w.probability)))) for w in segment.words or () if w.word.strip()
    ]
    silence = min(1.0, max(0.0, float(segment.no_speech_prob)))
    signals = float(segment.compression_ratio), float(segment.avg_logprob), segment.temperature
    return words, Passage(*times(segment), silence, *signals)


def _lost(spoken: list[tuple[float, float]], words: list[Word], length: float) -> list[tuple[float, float]]:
    """Where a voice is heard for ``LOST`` seconds or more between two words, or before the first or after the last."""
    out = []
    for after, before in zip([0.0, *(w.end for w in words)], [*(w.start for w in words), length]):
        voices = [(max(a, after), min(b, before)) for a, b in spoken if min(b, before) > max(a, after)]
        if sum(b - a for a, b in voices) >= LOST:
            out.append((max(0.0, voices[0][0] - EDGE), min(length, voices[-1][1] + EDGE)))
    return out


def _in_order(found: list[tuple[list[Word], Passage]]) -> Iterator[Word | Passage]:
    """The words by their start, each run of them with its passage. A passage that goes on around others is divided."""
    said = [(w.start, w, n) for n, (words, _) in enumerate(found) for w in words]
    said += [(passage.start, None, n) for n, (words, passage) in enumerate(found) if not words]
    for n, run in itertools.groupby(sorted(said, key=lambda one: one[0]), key=lambda one: one[2]):
        words, (every, passage) = [w for _, w, _ in run if w], found[n]
        if len(words) < len(every):
            passage = dataclasses.replace(passage, start=words[0].start, end=max(w.end for w in words))
        yield from words
        yield passage
