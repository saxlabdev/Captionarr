"""Picture-only cut experiment on synthetic RGB thumbnails. No subtitle or media inputs."""

import json
from collections import Counter, deque
from dataclasses import dataclass
from fractions import Fraction

RATES = (Fraction(24000, 1001), 24, 25, Fraction(30000, 1001), 30, 50, 60)
EDGE = 36  # mean absolute change per 8-bit channel, exploratory


@dataclass(frozen=True)
class Result:
    adjacent: int
    cuts: tuple[tuple[int, int], ...]  # zero-based incoming frame and its timestamp in ms


def difference(a, b):
    return sum(abs(x-y) for x, y in zip(a, b, strict=True)) / len(a)


def detect(samples, *, context=3):
    """Stream (milliseconds, fixed-size RGB bytes) in presentation order, without assuming fps."""
    if type(context) is not int or context not in (2, 3):
        raise ValueError("invalid context")
    recent = deque(maxlen=2*context)
    hits = []
    adjacent = 0
    for index, (time, frame) in enumerate(samples):
        if (type(time) is not int or time < 0 or not isinstance(frame, bytes) or not frame or len(frame) % 3
                or recent and (time <= recent[-1][0] or len(frame) != len(recent[-1][1]))):
            raise ValueError("invalid picture sample")
        delta = difference(recent[-1][1], frame) if recent else 0
        adjacent += delta >= EDGE
        recent.append((time, frame, delta))
        if len(recent) < recent.maxlen:
            continue
        # Require stable frames on each side. A flash can change two adjacent
        # frames sharply but then returns to the outgoing picture.
        onset, _, jump = recent[context]
        if jump < EDGE or 3 * max(recent[k][2] for k in range(1, len(recent)) if k != context) >= jump:
            continue
        if difference(recent[0][1], recent[-1][1]) >= EDGE:
            hits.append((index-context+1, onset))
    if len(recent) < recent.maxlen:
        raise ValueError("insufficient picture context")
    return Result(adjacent, tuple(hits))


def picture(scene, tick):
    """A moving foreground block on one of two contrasting backgrounds."""
    sky, floor = ((24, 54, 110), (18, 24, 42)) if scene == 0 else ((230, 176, 80), (140, 95, 48))
    panel = bytearray()
    for y in range(18):
        for x in range(32):
            actor = 6 <= y <= 14 and abs(x - (8 + tick % 16)) < 3
            panel.extend((225, 225, 220) if actor else sky if y < 11 else floor)
    return bytes(panel)


def examples():
    first = [picture(0, i) for i in range(20)]
    second = [picture(1, i) for i in range(20)]
    white = bytes([255]) * len(first[0])
    yield "hard", first[:10] + second[10:], {10}
    yield "motion", first, set()
    yield "flash", first[:10] + [white] + first[11:], set()
    yield "double_flash", first[:10] + [white, white] + first[12:], set()
    yield "brief", first[:10] + second[10:12] + first[12:], {10, 12}
    yield "fade", [bytes([10*i])*len(white) for i in range(20)], set()
    yield "rapid", first[:6] + second[6:10] + first[10:14] + second[14:], {6, 10, 14}
    yield "low_contrast", first[:10] + [bytes(v+12 for v in f) for f in first[10:]], {10}


def sweep(context=3):
    totals = {}
    for kind, frames, expected in examples():
        counts = totals[kind] = Counter()
        for rate in RATES:
            pts = [int(i*1000/rate) for i in range(len(frames))]
            result = detect(zip(pts, frames, strict=True), context=context)
            found = {i for i, _ in result.cuts}
            counts.update(cases=1, raw=result.adjacent, hits=len(expected & found),
                          missed=len(expected-found), false=len(found-expected))
    return totals


if __name__ == "__main__":
    print(json.dumps({n: sweep(n) for n in (2, 3)}, indent=2))
