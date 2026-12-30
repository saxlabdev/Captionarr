"""Which heard words have no English voice behind them, told by the Japanese sound of the same video.

Both dubs have the same music and effects. Laid over each other they cancel, and what is left of the English sound is
its voice. A recogniser also writes words where only music plays, or a song that is the same in both. Those words go.
There is no model in this, and nothing is heard again: a word is only left out, never changed or added.

A song with English words is the same in both sounds too, so it goes like any other song (#373).
"""

from __future__ import annotations

import tempfile
from collections.abc import Sequence

from . import speech
from .observe import Audio, Observation, Unusable
from .recognition import Word

RATE = speech.RATE
WINDOW, HOP = 1024, 160  # samples: 64 ms, every hundredth of a second
STRETCH = 30  # seconds that get their own shift and filter, because two dubs can be mixed differently
FAR, NEAR = 10, 1  # seconds the two may be apart as a whole, and a stretch from that
MIDDLE = 600  # seconds from the middle that tell how far they are apart as a whole
SPEECH = slice(13, 218)  # of the spectrum: 200 to 3400 Hz
ROUNDS = 6  # of fitting the filter, each led more by the moments when nobody speaks
AROUND = 3  # hundredths before and after a word that count too
LEAST = 0.10  # of the sound of a word is voice, or it goes
MOST = 0.25  # of all words. If more would go, the two are the same speech or do not fit. At most 0.10 in 54 episodes


def other(seen: Observation, position: int) -> Audio | None:
    """The Japanese sound to compare with."""
    fits = (a for a in seen.audio if a.language == "jpn" and a.position != position)
    return next((a for a in fits if not (a.comment or a.descriptive)), None)


def revision(seen: Observation, position: int) -> tuple:
    """What decides the answer beside the words. Without a Japanese sound it is empty, and the subtitle stays as it is."""
    found = other(seen, position)
    return () if found is None else (found.fingerprint, found.start - seen.audio[position].start, LEAST, MOST)


def _shift(np, a, b, most: int) -> int:
    """How many samples ``b`` has to move to lie on ``a``."""
    n = 1 << (len(a) + len(b) - 1).bit_length()
    both = np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n))
    both /= np.abs(both) + 1e-9
    pitch = np.fft.rfftfreq(n, 1 / RATE)
    both[(pitch < 80) | (pitch > 6000)] = 0
    alike = np.fft.irfft(both, n)
    return int(np.argmax(np.concatenate([alike[-most:], alike[: most + 1]]))) - most


def _spectrum(np, sound):
    """Of every hundredth of a second, only where speech is."""
    at = np.arange(WINDOW)[None] + HOP * np.arange(max(0, 1 + (len(sound) - WINDOW) // HOP))[:, None]
    return np.fft.rfft(sound[at] * np.hanning(WINDOW).astype("f4"), axis=1)[:, SPEECH].astype("c8")


def _part(np, sound, first: int, count: int):
    """These samples, with silence where there are none."""
    out = np.zeros(count, "f4")
    begin, end = max(0, first), min(len(sound), first + count)
    if end > begin:
        out[begin - first : end - first] = sound[begin:end]
    return out


def measured(np, dub, japanese):
    """For every hundredth of a second of ``dub``: how much voice there is, and how much sound."""
    middle = max(0, min(len(dub), len(japanese)) - MIDDLE * RATE) // 2
    whole = slice(middle, middle + MIDDLE * RATE)
    apart, near, out = _shift(np, dub[whole], japanese[whole], FAR * RATE), NEAR * RATE, []
    for start in range(0, len(dub) - WINDOW, STRETCH * RATE):
        first = max(0, start - WINDOW // 2)
        ours = dub[first : start + STRETCH * RATE + WINDOW]
        theirs = _part(np, japanese, first - apart - near, len(ours) + 2 * near)
        theirs = np.roll(theirs, _shift(np, np.pad(ours, near), theirs, near))[near : near + len(ours)]
        x, y = _spectrum(np, ours), _spectrum(np, theirs)
        weight = np.ones((len(x), 1), "f4")
        for _ in range(ROUNDS):
            fitted = (weight * x * np.conj(y)).sum(0) / ((weight * np.abs(y) ** 2).sum(0) + 1e-6) * y
            left = x - fitted
            total = np.abs(x).sum(1) + np.abs(fitted).sum(1) + 1e-3
            weight = 1 / ((np.abs(left).sum(1) / total)[:, None] ** 2 + 0.01)
        voice = np.real(left * np.conj(x)).sum(1)
        out.append(np.stack([voice, (np.abs(x) ** 2).sum(1)], 1)[: STRETCH * RATE // HOP])
    return np.concatenate(out) if out else np.zeros((0, 2), "f4")


def unvoiced(levels, words: Sequence[Word], offset: float = 0.0) -> frozenset[int]:
    """The numbers of the words without a voice. ``offset`` is when the sound starts, on the clock of the words."""
    gone = set()
    for n, word in enumerate(words):
        if word.start is not None:
            first, last = (int((t - offset) * RATE / HOP) for t in (word.start, word.end))
            part = levels[max(0, first - AROUND) : max(0, last + AROUND)]
            if len(part) and part[:, 0].sum() < LEAST * (part[:, 1].sum() + 1e-9):
                gone.add(n)
    return frozenset(gone) if len(gone) <= MOST * len(words) else frozenset()


def find(video, seen: Observation, position: int, words: Sequence[Word]) -> frozenset[int] | None:
    """The numbers of the words to leave out, or ``None`` without a Japanese sound that can be read."""
    against = other(seen, position)
    if against is None:
        return None
    import numpy as np  # comes with the speech programs, and the web pages do without

    def sound(one: Audio):
        with tempfile.TemporaryDirectory(prefix="captionarr-") as folder:
            raw = speech._decode(video, seen, one.position, folder, "all")
        return np.frombuffer(raw, "<i2").astype("f4") / 32768

    dub = sound(seen.audio[position])
    try:
        japanese = sound(against)
    except Unusable as error:
        if error.reason == "unreadable":  # another file, or one that takes too long, stops the work as anywhere
            return None
        raise
    # Both have to begin at the same moment, or two that are far apart in the file are never found.
    late = round((against.start - seen.audio[position].start) * RATE)
    japanese = np.pad(japanese, (late, 0)) if late > 0 else japanese[-late:]
    return unvoiced(measured(np, dub, japanese), words, seen.audio[position].start - seen.picture.start)
