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


def fit(cues, speech, fps, limit, *, reveals=(), cuts=(), comfort=False):
    """Try fixed groups from segment(). Keep the whole original if any conflict remains."""
    from dataclasses import replace

    if not isinstance(fps, (float, int)) or not 1 <= fps <= 240:
        raise ValueError("need a fixed frame rate")
    cuts = sorted(cuts)
    anchors = {w: i for i, unit in enumerate(speech) for w in unit.words}
    reveals = set(reveals)
    if not reveals <= set(range(len(speech))) or not cues:
        raise ValueError("invalid timing plan")
    gap = render.Layout(fps=fps).frames(2)
    tolerance = 200 / fps
    if comfort:
        # Start with the ordinary hard-limit solution. Extra reading time
        # must never advance a start or increase an existing speed deficit.
        cues = fit(cues, speech, fps, limit, reveals=reveals, cuts=cuts)
    slots, bounds = [], []
    for cue in cues:
        first, last = anchors[cue.words[0]], anchors[cue.words[-1]]
        if any(first < r <= last for r in reveals):
            raise ValueError("reveal inside cue")
        onset = speech[first].start * 100
        offset = math.ceil(speech[last].end * 100 - 1e-8)
        shot = bisect_right(cuts, cue.start)
        low = max(cuts[shot-1] if shot else 0, math.ceil(onset - tolerance - 1e-8))
        if first in reveals:
            low = max(low, math.ceil(onset - 1e-8))
        high = math.floor(onset + tolerance + 1e-8)
        ceiling = cuts[shot] - gap if shot < len(cuts) else limit
        chars = sum(map(len, cue.lines))
        need = max(84, render.Layout(fps=fps).frames(20), 5 * chars)
        if 100 * chars <= 17 * (cue.end - cue.start):
            need = max(need, math.ceil(100 * chars / 17))
        target = math.ceil(100 * chars / 17) if comfort else 0
        if comfort:
            low = max(low, cue.start)
            need = max(need, min(target, cue.end - cue.start))
        slots.append(range(low, min(ceiling, high) + 1))
        bounds.append((need, offset, min(limit, ceiling), target))

    # A start determines the preceding cue's latest end. Retain the cheapest
    # complete suffix per start. Break speed-count ties by edge count then travel.
    costs = {limit + gap: (0, 0, 0)}
    choices = [{} for _ in cues]
    for i in reversed(range(len(cues))):
        cue = cues[i]
        need, offset, ceiling, target = bounds[i]
        current = {}
        for start in slots[i]:
            earliest = max(start + need, offset - gap)
            latest = min(ceiling, start + 700, max(offset + 50, start + 84))
            for following, (quick, moves, distance) in costs.items():
                stop = min(latest, following - gap)
                if stop < earliest:
                    continue
                if start + target <= stop:
                    earliest_end = max(earliest, start + target)
                else:
                    earliest_end = earliest
                end = max(earliest_end, min(stop, cue.end))
                cost = (quick + (end - start < target),
                        moves + (start != cue.start) + (end != cue.end),
                        distance + abs(start - cue.start) + abs(end - cue.end))
                if start not in current or cost < current[start]:
                    current[start] = cost
                    choices[i][start] = (end, following)
        if not current:
            return list(cues)
        costs = current
    start = min(costs, key=costs.get)
    result = []
    for i, cue in enumerate(cues):
        end, following = choices[i][start]
        result.append(replace(cue, start=start, end=end))
        start = following
    return result


def boundary_sweep():
    """Original five spacings and a separate one-centisecond sweep around the speed limit."""
    results = {}
    for label, steps in (("original_grid", (30, 45, 60, 75, 90)), ("near_limit", range(45, 56))):
        totals = Counter()
        for fps in RATES:
            for step in steps:
                speech = dialogue(step / 100)
                limit = 230 + 4 * step
                before = segment(speech, fps, limit, reveals={4})
                after = fit(before, speech, fps, limit, reveals={4})
                left, right = review(before, fps), review(after, fps)
                totals.update(exchanges=1, before=left["review"], after=right["review"],
                              early=after[-1].start < limit - 130,
                              moved_starts=sum(a.start != b.start for a, b in zip(before, after, strict=True)),
                              regressions=not left["review"] and right["review"])
        results[label] = totals
    return results


if __name__ == "__main__":
    print(json.dumps(dict(benchmark(), timing=boundary_sweep()), indent=2))
