"""Offline dialogue segmentation. Run python3 -B -m tools.study_segmentation."""

import json
import math
from bisect import bisect_right
from collections import Counter

from captionarr import breaks, render
from tools.score_captions import read_cards, score_layout
from tools.study_timing import RATES


def segment(speech, fps, limit, *, reveals=(), cuts=()):
    """Timed whole units in seconds. Cuts and picture limit in centiseconds. Reveals use unit indices."""
    if not isinstance(fps, (float, int)) or not 1 <= fps <= 240 or not speech or type(limit) is not int:
        raise ValueError("need a fixed rate and picture bounds")
    cuts = sorted(cuts)
    boundaries = set(reveals)
    n = len(speech)
    if (any(type(k) is not int or not 0 <= k < n for k in boundaries)
            or any(type(c) is not int or not 0 < c < limit for c in cuts)):
        raise ValueError("invalid boundaries")
    gap = render.Layout(fps=fps).frames(2)
    starts = [math.ceil(s.start * 100 - 1e-8) for s in speech]
    ends = [math.ceil(s.end * 100 - 1e-8) for s in speech]
    shots = [bisect_right(cuts, t) for t in starts]
    seen = set()
    for i, s in enumerate(speech):
        if (s.joins or not s.words or s.voice is None or not s.text.strip() or not s.text.isprintable()
                or s.start < 0 or s.end <= s.start or ends[i] > limit
                or len(set(s.words)) != len(s.words) or seen.intersection(s.words)
                or (i and s.start < speech[i-1].end)
                or (shots[i] < len(cuts) and ends[i] > cuts[shots[i]])):
            raise ValueError("need ordered, complete speech within shots")
        seen.update(s.words)
        if i and (s.voice != speech[i-1].voice or shots[i] != shots[i-1]
                  or s.start - speech[i-1].end >= .75):
            boundaries.add(i)

    words = [s.text for s in speech]
    scores = breaks.scores(words, [(s.start, s.end) for s in speech], ())
    # Minimize short exposures, then reading-time deficit, then prefer natural breaks.
    best = [(0, 0, 0, 0.)] + [None] * n
    previous = {}
    for j in range(1, n+1):
        stop = starts[j] - gap if j < n else limit
        if shots[j-1] < len(cuts):
            stop = min(stop, cuts[shots[j-1]] - gap)
        width = -1
        for i in range(j-1, -1, -1):
            width += len(words[i]) + 1
            if width > 85 or (i+1 < j and i+1 in boundaries):
                break
            if best[i] is None:
                continue
            lines = breaks.lines(words[i:j], 42)
            if not lines:
                continue
            start = starts[i]
            end = min(stop, start + 700, max(start + 84, ends[j-1] + 50))
            duration = end - start
            if duration < render.VISIBLE or end < ends[j-1] - gap:
                continue
            short, deficit, quick, penalty = best[i]
            chars = sum(map(len, lines))
            sentences = sum(breaks.ends_sentence(w) for w in words[i:j])
            cost = (short + (duration < 84), deficit + max(0, 5 * chars - duration),
                    quick + (100 * chars > 17 * duration),
                    penalty + 1 - scores[i] + (duration / 300)**2 + 5 * max(0, sentences - 2))
            if best[j] is None or cost < best[j]:
                best[j] = cost
                previous[j] = (i, render.Cue(start, end, lines, tuple(w for s in speech[i:j] for w in s.words)))
    if best[n] is None:
        raise ValueError("no feasible segmentation")
    result = []
    while n:
        n, cue = previous[n]
        result.append(cue)
    return result[::-1]


def dialogue(step):
    phrases = ("Wait.", "Listen.", "I can hear them.", "Get down.", "Now!")
    return [render.Shown(text, 1+i*step, 1+i*step+.24, (i,), 0) for i, text in enumerate(phrases)]


def review(cues, fps):
    """Flag readability conflicts on serialized output, without printing dialogue."""
    cards, _ = read_cards(render.ass(cues))
    if len(cards) != len(cues):
        raise ValueError("unscored dialogue")
    stats = score_layout(cards, fps)
    short = sum(6*(c.end-c.start) < 5000 for c in cards)
    fast = stats["over_20_per_second"]
    gaps = stats["gaps_under_two_frames"]
    return dict(cards=len(cards), fast=fast, short=short, bad_gap=gaps,
                under_frames=stats["under_20_frames"],
                over_17=sum(1000*sum(map(len, c.lines)) > 17*(c.end-c.start) for c in cards),
                review=int(bool(short or fast or gaps or stats["under_20_frames"])))


def benchmark():
    totals = {"original": Counter(), "candidate": Counter()}
    for fps in RATES:
        for step in (.3, .45, .6, .75, .9):
            speech = dialogue(step)
            limit = round(100 * speech[-1].start) + 130
            original = render.cues(speech, render.Layout(fps=fps), duration=limit/100)
            candidate = segment(speech, fps, limit, reveals={4})
            for key, cues in (("original", original), ("candidate", candidate)):
                reveal = next(c for c in cues if 4 in c.words)
                totals[key].update(exchanges=1, early=reveal.start < limit-130,
                                   grouped_reveal=len(reveal.words) > 1, **review(cues, fps))
    return totals


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
