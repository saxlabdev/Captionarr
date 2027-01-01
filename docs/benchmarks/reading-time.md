# Reading time between consecutive cues

Synthetic experiment for [#401](https://github.com/saxlabdev/Captionarr/issues/401).
Baseline `6d40056`. Run `python3 -B -m tools.study_reading_time` and
`python3 -B -m unittest tests.test_study_reading_time`. The [candidate](../../tools/study_reading_time.py)
takes rendered cues and timed speech in memory. Production rendering stays unchanged.

## What changes

In the first example the first line has 38 characters and ends at 1.99 s. Speech continues
until 2.10 s. The next cue starts at 2.08 s for speech beginning at 2.20 s.
Moving both display edges nine hundredths later preserves the 90 ms gap and gives
the first cue 1.90 s instead of 1.81 s. Speed falls from 21.0 to 20.0 characters/s.

- **Transfer** only moves a shared boundary with the minimum two-frame gap. Stop at
  the first line's speech end, the next speech onset, the seven-second cap or sufficient
  reading time, whichever comes first. Leave the next cue at least 20 frames, 5/6 s
  and enough time at 17 characters/s. Missing anchors prevent a transfer.
- **Chain** separately extends an ending across a gap shorter than half a second,
  leaving two frames and respecting the seven-second cap. This acts on already rendered
  cues, so it cannot undo any extension the renderer already made.
- Both leave timing alone for unknown or variable frame rates and respect supplied cut
  points across the boundary. Neither detects cuts. Text, word indices and breaks stay fixed.

## Results

All 231 requested two-line exchanges and 2,520 requested mixed cases completed and were
eligible. Zero exclusions. Each case was rendered at one of seven rates. These are repeated
variations on invented dialogue. No episodes, reference captions, models or listening tests.
The counts come from serialized ASS read back by the existing scoring reader.

| Fixture | Cues | Above 20 CPS originally | After transfer | After chaining |
| --- | ---: | ---: | ---: | ---: |
| One exchange with varied durations | 462 | 162 | 126 | 162 |
| Mixed dialogue | 4,704 | 554 | 506 | 554 |

Mixed dialogue crosses four opening sentences, three responses, six speech speeds and five
pauses with seven rates. It uses separate word clocks. Transfer changed 434 cues. The 48
fewer fast cues represent an 8.7% relative reduction, or a drop from 11.78% to 10.76% of
all cues. The counts above 17 CPS (1,500), below 5/6 s (104) and below 20 frames (19)
stayed unchanged. Chaining changed 102 cues at 50 and 60 fps and reduced the count above
17 CPS to 1,470. No arm exceeded seven seconds or broke the two-frame gap.

| Frames/s | Mixed above 20 CPS before | After transfer |
| --- | ---: | ---: |
| 23.976 | 83 | 77 |
| 24 | 83 | 77 |
| 25 | 83 | 75 |
| 29.97 | 80 | 72 |
| 30 | 80 | 72 |
| 50 | 73 | 67 |
| 60 | 72 | 66 |

The existing scorer allows 5 ms for frame rounding. The separate 5/6 s count uses the
exact fraction. Rates and sentences repeat, so these counts cannot predict viewer benefit.
Speech anchors can themselves be wrong. Before a default change, follow the
[comparison rules](../PLAN.md#how-a-change-is-tested) and measure starts, ends, cuts,
interruptions and fast runs by show, including blind playback.

## Netflix English reference

Use the [general requirements](https://partnerhelp.netflixstudios.com/hc/en-us/articles/215758617),
[US English guide](https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977)
and [timing guidelines](https://partnerhelp.netflixstudios.com/hc/en-us/articles/360051554394)
as editorial references. The following examples are separate from the totals above.

- **Isolated dialogue.** Aim for speech onset within two frames and around half a second
  after speech ends when space permits. For speech at 1.00–2.00 s at 24 fps, the
  isolated candidate moves 0.78–2.30 s to 0.96–2.50 s. It preserves reading time,
  requires a safe window and abstains around supplied cuts. A clock in hundredths
  cannot guarantee exact picture-frame alignment.
- **Structure.** The [wrap candidate](../../tools/study_structure.py) keeps short lines
  together, uses a 42-character working width, and returns a request for resegmentation
  when two lines cannot hold the words. It keeps explicitly supplied name and phrase
  groups together, uses the existing grammar score and avoids short top lines where
  possible. For example, the first line “Stay here,” becomes “Stay here, and wait”
  above “until the storm has passed.” Two supplied speakers get one line each with
  a leading hyphen and no space. The caller must supply actual speaker turns.
- **Playback review.** The transfer experiment targets reading speed. It does not enforce
  two-frame onset proximity on every cue. The chaining comparison can extend tails
  past half a second. Check those cases for resegmentation. Shot transitions, pauses
  before a reveal, interruptions, glyph widths and actual speaker identity need
  separate checks. These tests do not certify Netflix delivery.
