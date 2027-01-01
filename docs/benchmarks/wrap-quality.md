# Orphans, balance, auxiliary splits and single-line fits in line wraps

Synthetic experiment for [#401](https://github.com/saxlabdev/Captionarr/issues/401).
Run `python3 -B -m tools.study_wrap_quality` and
`python3 -B -m unittest tests.test_study_wrap_quality`.

The [tool](../../tools/study_wrap_quality.py) counts four properties of every two-row
cue on the [mixed dialogue](reading-time.md) corpus with one voice at the seven
rates (2,520 requested exchanges, 2,520 completed, 2,520 eligible, 0 excluded): a
first row of fewer than three words, a one-word row (orphan), a break straight
after an auxiliary, and imbalanced rows. It also counts where one-row cues fit.

The rendered baseline (`render.cues`) and the [wrap candidate](../../tools/study_structure.py)
both produce 3,234 one-row cues and 1,470 two-row cues. Each of the 3,234 one-row
cues fits in 42 characters, and none of the 1,470 two-row cues could fit on one
line.

| Count over the 1,470 two-row cues | Rendered baseline | Wrap candidate |
| --- | ---: | ---: |
| First row under three words | 840 | 0 |
| Any one-word row (orphan) | 0 | 0 |
| Break after an auxiliary | 0 | 0 |
| Row lengths more than 2:1 | 1,470 | 630 |
| Total character difference | 36,540 | 21,420 |
| Mean character difference | 24.9 | 14.6 |
| Strong grammar penalty (`_line_score` ≤ −200) | 0 | 0 |

The candidate's preference for a first row of at least three words removes the 840
short first rows. Neither rule creates an orphan row, a break after an auxiliary or
a strong grammar penalty on this corpus; the counts are kept so a change would
show. Balance improves: the mean row-length difference falls from 24.9 to 14.6
characters, and the pairs more than 2:1 from 1,470 to 630. One pair shows the
change: the baseline wraps `I thought` / `you were going to drive us there.`; the
candidate wraps `I thought you were going` / `to drive us there.`

## Limits

Synthetic invented dialogue only; no episode, reference caption, viewer test or
production rule was measured, and no production default changed. The counts say
what the two wrappers do on this corpus; they do not say which reading a viewer
prefers.
