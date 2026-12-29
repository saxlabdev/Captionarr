"""Finds where each heard word begins, with a small model that hears letters.

The words are cut into stretches of up to 20 seconds. For each one the model says how likely every letter is at every
moment, and the best way to say all the letters of the stretch in order gives the times. Only the start of a word is
taken: ends from here were clearly worse in one show (docs/benchmarks/2026-12-29-word-aligner.md).

The method is the forced alignment that WhisperX uses, written again. The model is wav2vec2-base-960h (Apache 2.0) and
runs on the processor.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from .recognition import Word, joined

RATE = 16000
LABELS = "-|ETAONIHSRDLUMWCFGYPBVK'XJQZ"  # nothing, the space, and the letters in the order of the model
SKIPPED = 3  # outputs of the model after the first that stand for no letter
OTHER = len(LABELS)  # a digit or a letter that the model does not know: whatever letter is likeliest
MOST, AROUND = 20.0, 0.5  # seconds of a stretch, and of sound on each side of it
LEAST = 0.02  # seconds that a word lasts at least


def spelled(text: str) -> list[int]:
    out = [LABELS.index(c) if c in LABELS[2:] else OTHER for c in text.upper().replace("’", "'") if c == "'" or c.isalnum()]
    return out if any(c.isalnum() for c in text) else []


def stretches(words: Sequence[Word]) -> list[tuple[int, int]]:
    """The first word of each stretch and the one after its last, cut at the longest pause of the second half."""
    out, i = [], 0
    while i < len(words):
        j, end = i + 1, words[i].end
        while j < len(words) and max(end, words[j].end) - words[i].start <= MOST:
            end, j = max(end, words[j].end), j + 1
        late = [k for k in range(i + 1, j + 1) if words[k - 1].end - words[i].start >= MOST / 2]
        if j < len(words) and late:
            j = max(late, key=lambda k: (words[k].start - words[k - 1].end, -k))
        out.append((i, j))
        i = j
    return out


def path(numpy, chances, letters: Sequence[int]) -> list[int] | None:
    """The moment at which each letter begins on the likeliest way through all of them, or ``None`` without room.

    ``chances`` has a row for each moment. Between two letters there can be nothing, and between two equal ones there
    has to be."""
    states = numpy.zeros(2 * len(letters) + 1, dtype=numpy.int64)
    states[1::2] = letters
    of = chances[:, states]
    leap = numpy.zeros(len(states), dtype=bool)  # from one letter to the next without nothing in between
    leap[3::2] = states[3::2] != states[1:-2:2]
    best = numpy.full(len(states), -numpy.inf, dtype=numpy.float64)
    best[:2] = of[0, :2]
    came = numpy.zeros((len(chances), len(states)), dtype=numpy.int8)
    ways = numpy.full((3, len(states)), -numpy.inf)
    for n in range(1, len(chances)):
        ways[0], ways[1, 1:], ways[2, 2:] = best, best[:-1], numpy.where(leap[2:], best[:-2], -numpy.inf)
        came[n] = ways.argmax(0)
        best = ways.max(0) + of[n]
    at = len(states) - 1 if best[-1] >= best[-2] else len(states) - 2
    if best[at] == -numpy.inf:
        return None
    out = [0] * len(letters)
    for n in range(len(chances) - 1, -1, -1):
        if at % 2:
            out[at // 2] = n
        at -= int(came[n, at])
    return out


class Aligner:
    """``session`` is an ONNX session of the model, and ``numpy`` the library."""

    def __init__(self, session, numpy):
        self._session, self._numpy = session, numpy

    def _chances(self, sound):
        np = self._numpy
        raw = self._session.run(None, {self._session.get_inputs()[0].name: sound[None]})[0][0].astype(np.float64)
        raw = np.delete(raw, range(1, 1 + SKIPPED), axis=1)
        raw -= raw.max(1, keepdims=True)
        raw -= np.log(np.exp(raw).sum(1, keepdims=True))
        return np.concatenate([raw, raw[:, 2:].max(1, keepdims=True)], axis=1)

    def starts(self, sound, words: Sequence[Word]) -> list[float | None]:
        """Where each word begins, in seconds of the sound. ``None`` for one without a letter, or that did not fit."""
        out: list[float | None] = [None] * len(words)
        cut, attached = stretches(words), joined(words)
        for q, (i, j) in enumerate(cut):
            begin, end = words[i].start - AROUND, max(w.end for w in words[i:j]) + AROUND
            if q:
                begin = max(begin, (words[i - 1].end + words[i].start) / 2)
            if q + 1 < len(cut):
                end = min(end, (words[j - 1].end + words[j].start) / 2)
            a, b = max(0, round(begin * RATE)), min(len(sound), round(end * RATE))
            letters, first = [], {}
            for n in range(i, j):
                if one := spelled(words[n].text):
                    if letters and not attached[n]:
                        letters.append(1)
                    first[n] = len(letters)
                    letters += one
            if not letters or b - a < RATE // 20:
                continue
            chances = self._chances(sound[a:b])
            if found := path(self._numpy, chances, letters):
                step = (b - a) / len(chances) / RATE
                for n, k in first.items():
                    out[n] = a / RATE + found[k] * step
        return out

    def placed(self, sound, words: Sequence[Word]) -> list[Word]:
        """The words with these starts, never before the start of the word before. An end moves only if the
        word would be shorter than ``LEAST``."""
        out, before = [], 0.0
        for word, start in zip(words, self.starts(sound, words), strict=True):
            before = max(word.start if start is None else start, before)
            out.append(replace(word, start=before, end=max(word.end, before + LEAST)))
        return out
