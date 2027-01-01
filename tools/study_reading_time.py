"""Compare fixed-cue timing in memory. Run python3 -B -m tools.study_reading_time."""

import json
import math
from collections import Counter
from dataclasses import replace

from captionarr import render
from tools.score_captions import read_cards, score_layout
from tools.study_timing import RATES


def adjust(cues, spoken, fps, *, cuts=(), chain=False):
    """Use centiseconds for display and cuts. Spoken items carry original word IDs and seconds."""
    result = list(cues)
    if fps in (None, "variable"):
        return result
    if not 1 <= fps <= 240:
        raise ValueError("invalid frame rate")
    layout = render.Layout(fps=fps)
    gap = layout.frames(2)
    clocks = {}
    for item in spoken:
        for word in item.words:
            if word in clocks:
                raise ValueError("duplicate speech anchor")
            clocks[word] = item
    cuts = tuple(cuts)
    for i in range(len(result)-1):
        a, b = result[i:i+2]
        space = b.start - a.end
        if any(a.end <= cut <= b.start for cut in cuts):
            continue
        if chain:
            if gap < space < 50:
                result[i] = replace(a, end=min(b.start-gap, a.start+render.LONGEST))
            continue
        if space != gap or not a.words or not b.words or any(w not in clocks for w in a.words + b.words):
            continue
        # Both edges must move toward speech. Never move either across its speech anchor.
        end = math.floor(100 * max(clocks[w].end for w in a.words) + 1e-8)
        start = math.floor(100 * min(clocks[w].start for w in b.words) + 1e-8)
        needed = max(84, layout.frames(20), 5 * sum(map(len, a.lines)))
        reserve = max(84, layout.frames(20), math.ceil(100 * sum(map(len, b.lines)) / 17))
        shift = min(needed - (a.end-a.start), b.end-b.start-reserve, end-a.end,
                    start-b.start, render.LONGEST-(a.end-a.start))
        if shift > 0 and not any(b.start < cut <= b.start+shift for cut in cuts):
            result[i] = replace(a, end=a.end+shift)
            result[i+1] = replace(b, start=b.start+shift)
    return result


def measure(cues, fps):
    """Read back the serialized ASS before counting violations."""
    cards, _ = read_cards(render.ass(cues))
    counts = score_layout(cards, fps)
    return dict(cards=len(cards), fast=counts["over_20_per_second"], under_frames=counts["under_20_frames"],
                bad_gap=counts["gaps_under_two_frames"], over_cap=counts["over_seven_seconds"],
                under_guide=sum(6*(c.end-c.start) < 5000 for c in cards),
                over_17=sum(1000*sum(map(len, c.lines)) > 17*(c.end-c.start) for c in cards))


def exchange(onset, tail):
    return [render.Shown("We need to reach the bridge by sunset.", .4, onset-.1, (0,)),
            render.Shown("Okay.", onset, onset+tail, (1,))]


def mixed():
    """Separate word clocks, different line lengths, pauses and competing reading demands."""
    for first in ("Wait!", "The next train leaves at noon.", "I left the spare key behind the blue gate.",
                  "If you hurry, we can still catch the last train home."):
        for second in ("Okay.", "What did you say?", "I thought you were going to drive us there."):
            for speed in (14, 18, 20, 22, 26, 32):
                for pause in (0, .1, .35, .7, .9):
                    speech = []
                    start = .4
                    for voice, line in enumerate((first, second)):
                        step = len(line) / speed / len(line.split())
                        for word in line.split():
                            speech.append(render.Shown(word, start, start + step, (len(speech),), voice))
                            start += step
                        start += pause
                    yield speech


def sweep(*, varied=False):
    results = {}
    for fps in RATES:
        totals = {key: Counter() for key in ("original", "chain", "transfer")}
        cases = mixed() if varied else (exchange(n/100, tail) for n in range(190, 241, 5)
                                        for tail in (.3, .7, 1.4))
        for spoken in cases:
            original, _ = render._initial_cues(spoken, render.Layout(fps=fps))
            totals["original"].update(measure(original, fps))
            for key in ("chain", "transfer"):
                changed = adjust(original, spoken, fps, chain=key == "chain")
                totals[key].update(measure(changed, fps))
                totals[key]["changed"] += sum(a != b for a, b in zip(original, changed, strict=True))
        results[str(fps)] = totals
    return results


def isolated(cue, onset, offset, fps, *, earliest, latest, cuts=()):
    """Isolated dialogue only. All times are centiseconds, including the safe display window."""
    if fps in (None, "variable"):
        return cue
    if not 1 <= fps <= 240 or not earliest <= cue.start < cue.end <= latest or onset >= offset:
        raise ValueError("invalid timing")
    if not cue.start <= onset < offset <= cue.end:
        return cue
    start = max(cue.start, onset - math.floor(100 / fps))
    end = max(cue.end, offset + 50)
    if end > latest or end-start > render.LONGEST or any(cue.start <= cut <= end for cut in cuts):
        return cue
    start = min(start, end - (cue.end - cue.start))
    if onset-start > 200 / fps:
        return cue
    return replace(cue, start=start, end=end)


if __name__ == "__main__":
    print(json.dumps(dict(exchange=sweep(), mixed=sweep(varied=True)), indent=2))
