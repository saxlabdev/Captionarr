"""Offline shot-edge experiment. Run python3 -B -m tools.study_shots."""

import json
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import replace
from fractions import Fraction

from captionarr import render

RATES = (Fraction(24000, 1001), 24, 25, Fraction(30000, 1001), 30, 50, 60)


def adjust(cues, speech, pts, cuts, *, reveals=()):
    """One speech interval per cue in centiseconds. Frame starts in ms, cuts by frame index."""
    if len(cues) != len(speech):
        raise ValueError("missing speech")
    reveals = set(reveals)
    if any(type(i) is not int or not 0 <= i < len(cues) for i in reveals):
        raise ValueError("unknown reveal")
    cuts = sorted(set(cuts))
    if (not pts or pts[0] != 0 or any(type(t) is not int for t in pts)
            or any(a >= b for a, b in zip(pts, pts[1:]))
            or any(type(k) is not int or not 2 <= k < len(pts) for k in cuts)):
        raise ValueError("invalid shot clock")

    def frame(t):
        return bisect_left(pts, 10*t)

    # A later start may free space for the preceding ending. Work backwards
    # and check both neighbours before accepting any new edge.
    result, counts = list(cues), Counter()
    for i in reversed(range(len(cues))):
        cue = cues[i]
        start, end = speech[i]
        if not 0 <= start < end or not 0 <= cue.start < cue.end or 10*max(end, cue.end) > pts[-1]:
            raise ValueError("invalid interval")
        index = bisect_right(cuts, bisect_right(pts, start*10)-1)
        previous = cuts[index-1] if index else None
        following = cuts[index] if index < len(cuts) else None
        continuing = following is not None and pts[following] < end*10
        protect = i in reveals and cue.start < start
        if continuing and not protect and cue.end >= end:
            counts["continuing"] += 1
            continue
        left, right = cue.start, cue.end
        if i in reveals:
            left = max(left, start)
        elif previous is not None and frame(left) < previous:
            left = pts[previous] // 10
        if not continuing and following is not None and abs(pts[following] - 10*right) < 500:
            right = pts[following-2] // 10

        def readable(stop):
            length = stop - left
            chars = sum(map(len, cue.lines))
            speed = 17 if 100*chars <= 17*(cue.end-cue.start) else 20
            return (84 <= length <= 700 and frame(stop)-frame(left) >= 20 and speed*length >= 100*chars
                    and (previous is None or frame(left) >= previous)
                    and (i == 0 or frame(left)-frame(cues[i-1].end) >= 2)
                    and (i+1 == len(cues) or frame(result[i+1].start)-frame(stop) >= 2))

        safe_end = right >= end and (continuing or following is None or frame(right) <= following-2)
        if safe_end and (left, right) == (cue.start, cue.end):
            counts["unchanged"] += 1
        elif safe_end and (right == cue.end or end <= right <= end+50) and readable(right):
            cue = replace(cue, start=left, end=right)
            counts["changed"] += 1
        else:
            # Even when the cut conflicts with speech, try protecting the reveal independently.
            counts["review"] += 1
            if cue.end < end:
                counts["early_end"] += 1
            if protect and readable(cue.end):
                cue = replace(cue, start=left)
                counts["start_only"] += 1
            elif protect:
                counts["unresolved_reveals"] += 1
        result[i] = cue
    return result, counts


def fixture(rate, outgoing=180, incoming=206, lines=("All clear.", "Go now.")):
    cut = round(2 * rate)
    pts = [int(i*1000 / rate) for i in range(5*cut//2)]
    speech = [(50, outgoing), (incoming, 340)]
    times = render._times(speech, list(map(len, lines)), render.Layout(fps=float(rate)), None)
    cues = [render.Cue(a, b, (lines[i],), (i,)) for i, (a, b) in enumerate(times)]
    return cues, speech, pts, cut


def sweep():
    totals = Counter()
    for rate in RATES:
        cues, speech, pts, cut = fixture(rate)
        output, counts = adjust(cues, speech, pts, [cut])
        totals.update(counts)
        totals.update(rates=1, early_before=cues[-1].start*10 <= pts[cut-1],
                      early_after=output[-1].start*10 <= pts[cut-1])
    grid = Counter()
    for rate in RATES:
        for end in (155, 170, 185, 198):
            for start in (201, 206, 215, 230):
                for lines in (("All clear.", "Go now."), ("The bridge is still closed.", "We need to move quickly.")):
                    cues, speech, pts, cut = fixture(rate, end, start, lines)
                    output, counts = adjust(cues, speech, pts, [cut])
                    grid.update(counts)
                    grid.update(exchanges=1)
                    for key, pair in (("before", cues), ("after", output)):
                        grid[key + "_early"] += pair[1].start * 10 <= pts[cut-1]
                        grid[key + "_spill"] += pair[0].end * 10 > pts[cut]
                        grid[key + "_short"] += sum(c.end-c.start < 84 for c in pair)
                        grid[key + "_bad_gap"] += (bisect_left(pts, pair[1].start*10)
                                                   - bisect_left(pts, pair[0].end*10) < 2)
                        grid[key + "_early_end"] += pair[0].end < end
                        grid[key + "_fast"] += sum(5*sum(map(len, c.lines)) > c.end-c.start for c in pair)
    return dict(totals, grid=grid)


if __name__ == "__main__":
    print(json.dumps(sweep(), indent=2))
