# Dialogue at a shot change

[Issue #401](https://github.com/saxlabdev/Captionarr/issues/401) asks how timing near
picture cuts affects dialogue. Baseline `f959ca5`. Run the [offline comparison](../../tools/study_shots.py)
with `python3 -B -m tools.study_shots` and the [player test](../../tests/test_study_shots.py)
with `python3 -B -m unittest tests.test_study_shots`.

## Timing policy

Hold the dialogue and the division into two cues fixed. Use the renderer's current
timing function for the baseline. The candidate takes supplied frame timestamps in
milliseconds, cut indices and speech intervals in hundredths of a second. No detection
of cuts or speech occurs here.

If dialogue starts in the new shot but the cue appears in the old one, move its start
to the new shot. A marked reveal waits for speech. For speech finishing before a cut,
try ending two frames before the cut if the current ending is within half a second.
Leave speech that continues across a cut alone. Work backwards so that a corrected
start can free time for the preceding line.

Keep an edit only if it respects both neighbouring gaps, the 5/6 second and 20-frame
minima, the seven-second cap and 20 characters/s. Preserve 17 characters/s where already
met. An adjusted ending cannot precede the last spoken word or extend beyond it by
more than half a second. Keep the original cue and flag a conflict when these checks
fail. Use actual frame positions to check the ASS centisecond rounding.

## Evidence and limits

The [Netflix timing guide](https://partnerhelp.netflixstudios.com/hc/en-us/articles/360051554394)
informs the two-frame target. Seven requested player cases completed, seven eligible,
zero excluded. At 24000/1001, 24, 25, 30000/1001, 30, 50 and 60 fps, FFmpeg rendered
the candidate ASS over a black frame sequence. In every case the outgoing subtitle
was visible three frames before the marked cut, followed by two blank frames and
the incoming subtitle on the first two frames of the new shot. A separate unit test
varies individual frame intervals. No picture change was inferred from black frames.

A second synthetic grid uses two sentence pairs, four speech endings, four starts and
the same seven rates. All 224 requested exchanges completed, 224 eligible, zero
excluded. This grid uses the frame clock and ASS times directly. It does not repeat
the FFmpeg pixel check for each case.

| Finding | Current | Candidate |
| --- | ---: | ---: |
| Incoming cue visible before cut | 126 | 0 |
| Outgoing cue visible on first frame of next shot | 42 | 14 |
| Outgoing cue ends before speech finishes | 48 | 38 |
| Cues over 20 characters/s | 0 | 0 |
| Cues shorter than 5/6 second | 0 | 0 |
| Gaps below two frames | 0 | 0 |

Of 448 cues, 294 changed, 98 needed no change and 56 retained original timing for
review. Findings can overlap. Late speech can leave too little room before a cut.
Do not infer that all remaining conflicts should be trimmed. These fixed exchanges
cannot establish real cut accuracy, reading comfort or caption agreement. Keep
production defaults unchanged pending reviewed per-show results and blind playback.

## Reveal and speech conflicts

A marked reveal now waits for speech even when the line continues across a cut,
provided the shorter exposure is still readable. The outgoing edge of continuing
speech stays in place. If the ending cannot meet the cut rule, the candidate can
still delay a protected start independently. Such cues count under `review`, with
`start_only` identifying that subset. `unresolved_reveals` counts cases where
delaying the start is unsafe. Check these before interpreting the output.

Timing an ending exactly two frames before the cut can still leave speech uncovered.
The `early_end` subset of `review` identifies retained endings before the supplied
speech end, including cases where the shot adjustment would otherwise be a no-op.
This is a display timing conflict. The words are still in the subtitle.
