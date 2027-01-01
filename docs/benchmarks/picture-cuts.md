# Can picture changes supply timing markers?

[Issue #401](https://github.com/saxlabdev/Captionarr/issues/401). Run
`python3 -B -m tools.study_picture_cuts` and
`python3 -B -m unittest tests.test_study_picture_cuts`.
The [detector](../../tools/study_picture_cuts.py) consumes a stream of small RGB
thumbnails and increasing millisecond timestamps. Supply picture frames before
subtitle rendering. Do not infer time from a nominal frame rate on variable-rate
material. The result names the first frame of the incoming shot and its timestamp.
No cut is applied to an installed file.

A candidate edge needs a mean absolute change of at least 36 per 8-bit channel.
Changes inside either surrounding group must be less than a third of the jump.
The outermost frames must also differ by at least 36. These are exploratory
settings. Windows without enough neighbours cannot confirm a cut.

## Test design

Eight invented sequences of 20 frames at each of seven rates. The rates are
24000/1001, 24, 25, 30000/1001, 30, 50 and 60 fps. Each rate reuses the same
32 by 18 pictures. Only the timestamps differ. For each window size, 56 sequences
requested, 56 completed, 56 eligible and zero excluded. A hit requires the exact
frame index. The same 49 labelled boundaries appear in both comparisons.

| Result across all rates | Two frames per side | Three frames per side |
| --- | ---: | ---: |
| Hard cuts found out of 7 | 7 | 7 |
| Cuts around four-frame shots found out of 21 | 21 | 21 |
| Cuts around two-frame shots found out of 14 | 14 | 0 |
| Low-contrast cuts found out of 7 | 0 | 0 |
| False cuts from two-frame flashes | 14 | 0 |
| False cuts from single flashes, motion or fades | 0 | 0 |

The simple adjacent-frame threshold fired 70 times, including 28 flash edges.
A longer confirmation window trades away short shots. Both settings miss the
subtle transition. The [tests](../../tests/test_study_picture_cuts.py) also
exercise an irregular clock and an FFV1 encode/decode round trip on a separate
24 fps fixture. Its single cut was found at frame 12, 500 ms.

**Keep as a timing suggestion.** A missed boundary may allow a premature line.
A false one can shorten a readable line. Test flashes, fades, edits during speech
and low-contrast scenes independently on authorized material before considering
an automatic rule. The counts above do not measure episode accuracy.
