"""Picture-only cut experiment on synthetic RGB thumbnails. No subtitle or media inputs."""

import json
from collections import Counter, deque
from dataclasses import dataclass
from fractions import Fraction
from itertools import chain

RATES = (Fraction(24000, 1001), 24, 25, Fraction(30000, 1001), 30, 50, 60)
EDGE = 36  # mean absolute change per 8-bit channel, exploratory


@dataclass(frozen=True)
class Result:
    adjacent: int
    cuts: tuple[tuple[int, int], ...]  # zero-based incoming frame and its timestamp in ms
    ambiguous: tuple[tuple[int, int], ...] = ()


def difference(a, b):
    return sum(abs(x-y) for x, y in zip(a, b, strict=True)) / len(a)


def spatial_difference(a, b):
    """Remove a global brightness step, preserving changes in shape and color."""
    shift = (sum(b) - sum(a)) / len(a)
    return sum(abs(y - x - shift) >= 10 for x, y in zip(a, b, strict=True)) / len(a)


def detect(samples, *, context=3, spatial=False):
    """Stream (milliseconds, fixed-size RGB bytes) in presentation order, without assuming fps."""
    if type(context) is not int or context not in (2, 3):
        raise ValueError("invalid context")
    if spatial and context != 2:
        raise ValueError("spatial comparison requires two frames per side")
    metric, threshold = (spatial_difference, 0.25) if spatial else (difference, EDGE)
    pending = None
    recent = deque(maxlen=2*context)
    hits, ambiguous = [], []
    adjacent = 0
    for index, (time, frame) in enumerate(samples):
        if (type(time) is not int or time < 0 or not isinstance(frame, bytes) or not frame or len(frame) % 3
                or recent and (time <= recent[-1][0] or len(frame) != len(recent[-1][1]))):
            raise ValueError("invalid picture sample")
        delta = metric(recent[-1][1], frame) if recent else 0
        adjacent += delta >= threshold
        recent.append((time, frame, delta))
        if len(recent) < recent.maxlen:
            continue
        # Require stable frames on each side. A flash can change two adjacent
        # frames sharply but then returns to the outgoing picture.
        onset, _, jump = recent[context]
        if jump < threshold or 3 * max(recent[k][2] for k in range(1, len(recent)) if k != context) >= jump:
            continue
        if metric(recent[0][1], recent[-1][1]) < threshold:
            continue
        edge = index-context+1
        if spatial:
            # Remove a pair only when two nearly white frames return to the
            # earlier scene. A persistent bright shot keeps its leading edge.
            if (pending is not None and edge == pending[0] + 2
                    and difference(pending[1], recent[context][1]) < EDGE):
                ambiguous.extend((hits.pop(), (edge, onset)))
                pending = None
                continue
            pending = (edge, recent[context-1][1]) if all(min(f[1]) >= 240 for f in list(recent)[context:]) else None
        hits.append((edge, onset))
    if len(recent) < recent.maxlen:
        raise ValueError("insufficient picture context")
    return Result(adjacent, tuple(hits), tuple(ambiguous))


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


def controls():
    first = [picture(0, i) for i in range(20)]
    white = bytes([255]) * len(first[0])
    # Two different labels for identical pictures expose a limit of visual evidence.
    yield "white_insert", first[:10] + [white, white] + first[12:], {10, 12}
    yield "flat_scene", first[:10] + [white]*10, {10}
    plain = bytes([96])*len(white)
    yield "exposure", [plain]*10 + [bytes([144])*len(white)]*10, set()
    vertical = bytes(86 if x < 16 else 106 for y in range(18) for x in range(32) for _ in range(3))
    horizontal = bytes(86 if y < 9 else 106 for y in range(18) for x in range(32) for _ in range(3))
    yield "subtle_scene", [vertical]*10 + [horizontal]*10, {10}


def sweep(context=3, *, spatial=False, extra=False):
    totals = {}
    for kind, frames, expected in chain(examples(), controls() if extra else ()):
        counts = totals[kind] = Counter()
        for rate in RATES:
            pts = [int(i*1000/rate) for i in range(len(frames))]
            result = detect(zip(pts, frames, strict=True), context=context, spatial=spatial)
            found = {i for i, _ in result.cuts}
            if extra:
                counts.update(ambiguous=len(result.ambiguous))
            counts.update(cases=1, raw=result.adjacent, hits=len(expected & found),
                          missed=len(expected-found), false=len(found-expected))
    return totals


def comparison():
    return {"adjacent_context": sweep(2, extra=True), "spatial": sweep(2, spatial=True, extra=True)}


if __name__ == "__main__":
    print(json.dumps({n: sweep(n) for n in (2, 3)}, indent=2))
