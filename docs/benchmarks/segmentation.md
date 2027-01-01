# Keeping a reveal out of an earlier subtitle

Synthetic development comparison for [#401](https://github.com/saxlabdev/Captionarr/issues/401)
against `3c36bf6`. Run `python3 -B -m tools.study_segmentation` and
`python3 -B -m unittest tests.test_study_segmentation`.

The [candidate](../../tools/study_segmentation.py) needs timed whole units, speaker
identities, an explicit picture end and a fixed frame rate. Supply reveal indices and
shot times independently. No model identifies those events here. Unknown speakers,
overlapping speech, cuts inside a unit, split tokens and infeasible layouts require
separate review. The experiment changes no production defaults.

## One conversation at 24 fps

With 750 ms between starts, the current renderer shows “Now!” at 0.78 s even though
that word starts at 4.00 s. A required boundary makes the new cue start at 4.00 s.
At 900 ms spacing the candidate instead produces these three cards.

| Start | End | Dialogue |
| ---: | ---: | --- |
| 1.00 | 2.64 | Wait. Listen. |
| 2.80 | 4.44 | I can hear them. Get down. |
| 4.60 | 5.44 | Now! |

The 160 ms gaps here still need editorial review. A passed minimum gap check does
not guarantee even chaining. Extending the first two cards would push their tails
beyond half a second. See the [timing guidance](https://partnerhelp.netflixstudios.com/hc/en-us/articles/360051554394).

## How the comparison works

Dynamic programming compares consecutive groups across the conversation. It forbids
crossing a marked reveal, speaker change, supplied cut or pause of at least 750 ms.
Each cue starts on the first centisecond at or after the first speech onset. The
candidate keeps at most two lines of 42 characters, a seven-second cap and a gap
of at least two frames. It minimizes exposures below 5/6 s first, then total time
missing at 20 characters/s, then cues exceeding 17 characters/s. Existing break scores
and experimental penalties for long or crowded cues resolve ties.

All 35 requested cases completed, 35 eligible, zero exclusions. The same five invented
utterances recur at 300, 450, 600, 750 and 900 ms spacing at 23.976, 24, 25, 29.97, 30,
50 and 60 fps. Each utterance lasts 240 ms. Both arms preserve wording. Only the
candidate gets the explicit reveal marker. Readability uses serialized ASS.

| Measure | Current | Candidate |
| --- | ---: | ---: |
| Exchanges showing the reveal early | 35 | 0 |
| Cues | 49 | 77 |
| Above 20 characters/s | 0 | 14 |
| Above 17 characters/s | 19 | 19 |
| Below 5/6 s | 0 | 0 |
| Below 20 frames | 0 | 0 |
| Below two frames between cues | 0 | 0 |

**Hold for review.** At the two fastest spacings, all 14 exchanges exceeded 20
characters/s before the reveal. The remaining 21 met the adult speed and minimum
duration checks. Even with no gap, 40 characters before the reveal need two seconds
at 20 characters/s. Those two spacings allow only 1.2 and 1.8 seconds from the first
onset. A different split alone cannot fit that one-line reading into those intervals.
Do not silently omit words or show the reveal early. These cases require editorial
judgment. The sweep tests one marked example and gives no estimate of real frequency,
speaker accuracy, or blind playback preference.
