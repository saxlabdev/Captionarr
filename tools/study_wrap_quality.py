"""Orphans, balance, auxiliary splits and single-line fits in synthetic line wraps.

Run python3 -B -m tools.study_wrap_quality.
"""

import json
from collections import Counter
from dataclasses import replace

from captionarr import breaks, render
from tools.study_reading_time import mixed
from tools.study_structure import wrap
from tools.study_timing import RATES

PUNCTUATION = ".,!?;:—–\"'…"


def facts(rows):
    """Counted facts about one two-row wrap."""
    left, right = rows
    lw, rw = left.split(), right.split()
    last = lw[-1].rstrip(PUNCTUATION).lower()
    return {
        "under_three": int(len(lw) < 3),
        "orphan": int(len(lw) == 1 or len(rw) == 1),
        "auxiliary": int(last in breaks._AUXILIARIES),
        "ratio_two": int(max(len(left), len(right)) > 2 * min(len(left), len(right))),
        "difference": abs(len(left) - len(right)),
        "penalty": int(breaks._line_score(lw, rw) <= -200),
    }


def sweep():
    done = Counter(requested=0, completed=0, eligible=0, excluded=0)
    arms = {"baseline": Counter(), "candidate": Counter()}
    single_row = two_row = fitting = 0
    for fps in RATES:
        for dialogue in mixed():
            speech = [replace(item, voice=0) for item in dialogue]
            cues = render.cues(speech, render.Layout(fps=fps))
            done["requested"] += 1
            if not cues:
                done["excluded"] += 1
                continue
            done.update(completed=1, eligible=1)
            for cue in cues:
                text = " ".join(" ".join(cue.lines).split())
                if len(cue.lines) == 1:
                    single_row += 1
                    if len(cue.lines[0]) > 42:
                        raise ValueError("single row over the width")
                    continue
                two_row += 1
                if len(text) <= 42:
                    fitting += 1
                arms["baseline"].update(facts(cue.lines))
                rows = wrap([text])
                if rows is None or len(rows) != 2:
                    raise ValueError("candidate did not fit")
                arms["candidate"].update(facts(rows))
    out = {"counts": dict(done), "single_row": single_row, "two_row": two_row,
           "two_row_fitting_one": fitting}
    out["arms"] = {name: dict(counts) for name, counts in arms.items()}
    return out


if __name__ == "__main__":
    print(json.dumps(sweep(), indent=2, sort_keys=True))
