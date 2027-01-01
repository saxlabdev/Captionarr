"""Can any grouping fit the synthetic dialogue? python3 -B -m tools.study_capacity"""

import json
import math
import random
from collections import Counter

from captionarr import breaks, render
from tools.study_reading_time import mixed
from tools.study_segmentation import RATES, fit, review, segment


def search(speech, fps, limit, *, relaxed=False, fixed=None):
    """Ordered synthetic words, one shot, no protected reveals. Call segment first.

    Retain the earliest finish per prefix. A later finish cannot unlock
    another suffix because the gap is a minimum and silence is allowed.
    """
    layout = render.Layout(fps=fps)
    gap = layout.frames(2)
    minimum = max(84, layout.frames(20))
    tolerance = 200 / fps
    ends = {0: -gap}
    previous = {}
    for i, first in enumerate(speech):
        if i not in ends:
            continue
        onset = first.start * 100
        earliest = max(ends[i] + gap, math.ceil(onset - tolerance - 1e-8) if i == 0 or not relaxed else 0)
        if not relaxed and earliest > math.floor(onset + tolerance + 1e-8):
            continue
        for j in range(i + 1, len(speech) + 1):
            last = speech[j - 1]
            if last.voice != first.voice or (j > i + 1 and last.start - speech[j - 2].end >= .75):
                break
            if fixed is not None and (i, j) not in fixed:
                continue
            group = speech[i:j]
            lines = breaks.lines([w.text for w in group], 42)
            if not lines:
                break
            start = earliest
            offset = math.ceil(last.end * 100 - 1e-8)
            if not relaxed:
                start = max(start, offset - gap - 700)
                if start > math.floor(onset + tolerance + 1e-8):
                    continue
            end = start + max(minimum, 5 * sum(map(len, lines)))
            if not relaxed:
                end = max(end, offset - gap)
                if end > max(offset + 50, start + 84):
                    continue
            if end <= min(limit, start + 700) and end < ends.get(j, limit + 1):
                ends[j] = end
                previous[j] = i, render.Cue(start, end, lines, tuple(k for w in group for k in w.words))
    j = len(speech)
    if j not in ends:
        return None
    path = []
    while j:
        j, cue = previous[j]
        path.append(cue)
    return path[::-1]


def classify(speech, fps, limit):
    groups = segment(speech, fps, limit)
    if not review(fit(groups, speech, fps, limit), fps)["review"]:
        return "clear"
    if search(speech, fps, limit, relaxed=True) is None:
        return "duration"
    path = search(speech, fps, limit)
    if path is None:
        return "placement"
    fixed = set()
    i = 0
    for cue in groups:
        j = i + len(cue.words)  # One source ID per synthetic word.
        fixed.add((i, j))
        i = j
    same = search(speech, fps, limit, fixed=fixed)
    witness = same or path
    if (review(witness, fps)["review"]
            or [k for c in witness for k in c.words] != [k for w in speech for k in w.words]
            or " ".join(line for c in witness for line in c.lines) != " ".join(w.text for w in speech)):
        raise ValueError("invalid witness")
    return "retimed" if same else "regrouped"


def sweep(cases=mixed):
    counts = Counter(requested=0, completed=0, eligible=0, excluded=0)
    for fps in RATES:
        for speech in cases():
            counts["requested"] += 1
            limit = math.ceil(speech[-1].end * 100) + 50
            counts[classify(speech, fps, limit)] += 1
            counts.update(completed=1, eligible=1)
    return counts


def monologues():
    phrases = ("We should head back before the storm arrives.",
               "The last train leaves in twenty minutes.",
               "If we miss it, we will have to walk home.")
    rng = random.Random(401)
    for _ in range(128):
        speech = []
        start = .4
        for word in " ".join(phrases).split():
            end = start + rng.choice((.10, .15, .20, .25, .30, .35))
            speech.append(render.Shown(word, start, end, (len(speech),), 0))
            start = end
        yield speech


if __name__ == "__main__":
    print(json.dumps(dict(exchanges=sweep(), monologues=sweep(monologues)), indent=2))
