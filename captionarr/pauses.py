"""Where a piece of sound is cut into the windows that a speech model hears one by one.

A window that begins or ends inside a sentence costs words and full stops. So it ends in a pause of the speech. Every
second belongs to a window: a detector only says where nobody seems to speak, and with loud music it misses speech.
"""

from __future__ import annotations

from array import array
from collections.abc import Iterable
from operator import mul

from .speech import RATE

MOST = 28.0  # seconds of a window; the model takes 30
QUIET = 0.5  # seconds that have to be quiet together, where the speech has no pause
STEP = RATE // 10  # samples


def _quietest(samples: bytes, begin: float, end: float) -> float:
    """The middle of the quietest ``QUIET`` seconds between these times."""
    look = array("h", samples[2 * int(begin * RATE) : 2 * int(end * RATE)])
    loud = [sum(map(mul, part, part)) for part in (look[n : n + STEP] for n in range(0, len(look), STEP))]
    many = int(QUIET * RATE) // STEP
    at = min(range(len(loud) - many + 1), key=lambda n: sum(loud[n : n + many]))
    return int(begin * RATE) / RATE + (at + many / 2) * STEP / RATE


def windows(samples: bytes, spoken: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    """The windows, in seconds. ``spoken`` says from when to when somebody speaks, as far as a detector can tell."""
    spoken, whole, out, at = list(spoken), len(samples) / 2 / RATE, [], 0.0
    pauses = [(a[1], b[0]) for a, b in zip(spoken, spoken[1:], strict=False)]
    while whole - at > MOST:
        begin, end = at + MOST / 2, at + MOST
        near = [p for p in pauses if begin <= sum(p) / 2 <= end]
        cut = sum(max(near, key=lambda p: p[1] - p[0])) / 2 if near else _quietest(samples, begin, end)
        out.append((at, cut))
        at = cut
    return [*out, (at, whole)] if whole > at else out
