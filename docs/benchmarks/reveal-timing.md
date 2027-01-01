# Can two frames recover reading time?

Follow-up to the [marked reveal experiment](segmentation.md) at `1fc14fe` for
[#401](https://github.com/saxlabdev/Captionarr/issues/401). The earlier results stand.
Run `python3 -B -m tools.study_segmentation` for both timing grids and
`python3 -B -m unittest tests.test_study_segmentation` for the invariant checks.

The [timing search](../../tools/study_segmentation.py) takes one conversation from
`segment` with the same speech, rate, picture limit, cuts and reveal markers.
It leaves every word, wrap and cue boundary in place. Only display times can move.
For each cue, search the centiseconds within two frames of its speech onset. A marked
reveal cannot start early. Never cross a supplied cut. Reserve the two-frame gap,
5/6 second and 20-frame minima, seven-second maximum and time at 20 characters/s.
Keep cues already within 17 characters/s under that limit. Minimize the number of
moved edges, then total movement. If the entire conversation cannot fit, retain the
original segmentation and show the unresolved conflicts in the readability report.

At 24 fps and 490 ms spacing the first cue needs two seconds. Moving its start from
1.00 to 0.92 s and its end from 2.87 to 2.92 s gives it that time. The reveal moves
from 2.96 to 3.01 s. Its duration stays 840 ms and the gap stays 90 ms.

| Synthetic grid | Requested | Completed | Eligible | Excluded | Conflicts before | After | Early reveals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original five spacings | 35 | 35 | 35 | 0 | 14 | 14 | 0 |
| 450–550 ms in 10 ms steps | 77 | 77 | 77 | 0 | 49 | 28 | 0 |

The second grid deliberately samples close calls. It uses the same five utterances and
seven rates and overlaps the first grid at 450 ms. Do not pool the two. Checks use
serialized ASS. On the second grid 33 cue starts moved across 21 rescued exchanges.
No previously passing exchange failed. None of the original 14 fast exchanges had
enough spare time. This is a feasibility test, not an estimate for episodes.

Hold the remaining conflicts for editorial review. A two-frame allowance does not
establish good sync by ear, and a minimum gap does not ensure even chaining. Check
these against real shots, dialogue and reveal timing before changing any default.
