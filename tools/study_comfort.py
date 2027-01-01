"""Compare spare reading time on synthetic exchanges. python3 -B -m tools.study_comfort"""

import json
import math
from collections import Counter

from tools.study_reading_time import mixed
from tools.study_segmentation import RATES, segment, fit, review


def sweep():
    totals = Counter(excluded=0)
    for fps in RATES:
        for speech in mixed():
            totals["requested"] += 1
            limit = math.ceil(speech[-1].end * 100) + 50
            groups = segment(speech, fps, limit)
            before = fit(groups, speech, fps, limit)
            after = fit(groups, speech, fps, limit, comfort=True)
            left, right = review(before, fps), review(after, fps)
            totals.update(completed=1, eligible=1, cards=left["cards"], before=left["over_17"],
                          after=right["over_17"], changed=before != after,
                          review_before=left["review"], review_after=right["review"],
                          regressions=int(right["review"] > left["review"]
                                          or right["over_17"] > left["over_17"]))
            for a, b in zip(before, after, strict=True):
                if (a.words, a.lines) != (b.words, b.lines) or b.start < a.start:
                    raise ValueError("changed dialogue or earlier onset")
                totals["delayed"] += b.start > a.start
                totals["max_delay_cs"] = max(totals["max_delay_cs"], b.start - a.start)
    return totals


if __name__ == "__main__":
    print(json.dumps(sweep(), indent=2))
