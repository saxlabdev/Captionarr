# Does it help to hear the sound in parts that end at pauses?

From Claude Code, 29 December 2026. Form, limits and scripts agreed with Hermes before the run: [#326](https://github.com/saxlabdev/Captionarr/issues/326).

**Outcome: passes.** Word error falls from 8.70% to 7.00%, by 1.70 points (95% interval 0.88 to 2.58). It is the way that new work is heard since [#328](https://github.com/saxlabdev/Captionarr/pull/328), with the owner's yes after the result was known.

This is a development test **without a registered protocol ID.** It measures agreement with captions of unknown origin. **The shows are used:** DubTitlerr was tuned on them, and several tests before used these 54 episodes. This form was never run on them before.

## Versions

| | |
| --- | --- |
| **Before** | The library's usual call over up to five minutes, whose windows of 30 seconds end wherever they fall |
| **New** | Parts of at most 29.9 seconds that end in a pause and hold every second, in batches and without time marks. A part that repeats itself is heard again by the usual call. A place with 3 seconds of voice and no word is heard once more in the first hearing |

Names, the [translation rule](2026-12-28-translation-rule.md), silence, layout and scorer are the same for both. The form was chosen on 37 episodes of two other used shows, where word error fell from 7.44% to 6.36%.

## Result

All 54 episodes, 126,404 words, one run and one verdict. Intervals draw shows and then episodes.

| Condition | Result |
| --- | --- |
| 1. Word error at least 0.5 points lower, interval above 0 | 1.70 (0.88 to 2.58): **met** |
| 2. No show over 0.5 points worse | 10 better, 1 worse by 0.09: **met** |
| 3. At most 0.3 points more missing words | 2.67 to 2.80: **met** |
| 4. Names right at most 1 point lower | 80.4 to 82.8: **met** |
| 5. Sentence ends, F1, at least 2 points higher | 78.8 to 84.0: **met** |
| 6. Commas, capitals and card breaks not lower | 75.7 to 80.6, 96.1 to 97.7, 80.1 to 84.4: **met** |
| 7. Starts and ends at most 0.5 points lower | 69.2 to 71.6, 59.1 to 61.8: **met** |
| 8. At most 0.5 points more fast cards | 7.46 to 6.87: **met** |

Most of the gain is extra words, which fall from 3.48% to 1.77%. Wrong words go from 2.55% to 2.43%.

| Show | Word error | Missing | Extra | Names right |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 22.14 → 19.42 | 8.80 → 9.73 | 6.00 → 2.30 | 80.6 → 82.7 |
| 2 | 12.40 → 9.73 | 2.14 → 2.60 | 5.13 → 2.00 | 80.4 → 79.5 |
| 3 | 7.36 → 5.05 | 2.56 → 2.23 | 2.57 → 0.97 | 86.0 → 85.9 |
| 4 | 4.60 → 3.67 | 1.19 → 1.28 | 2.00 → 0.85 | 90.7 → 97.2 |
| 5 | 9.99 → 8.60 | 3.93 → 4.96 | 3.77 → 1.72 | 77.3 → 69.7 |
| 6 | 7.93 → 4.93 | 1.06 → 1.50 | 5.83 → 1.80 | 84.0 → 72.8 |
| 7 | 5.20 → 4.67 | 1.50 → 1.23 | 1.23 → 1.09 | 72.0 → 78.9 |
| 8 | 5.69 → 4.72 | 2.09 → 1.80 | 1.46 → 0.98 | 75.5 → 78.1 |
| 9 | 11.60 → 9.02 | 3.07 → 3.31 | 6.30 → 3.66 | 78.9 → 82.7 |
| 10 | 3.45 → 3.54 | 1.45 → 1.98 | 0.86 → 0.61 | 69.7 → 70.7 |
| 11 | 8.79 → 7.34 | 2.63 → 2.47 | 4.58 → 3.28 | 71.8 → 86.6 |

**Names fall in shows 5 and 6,** by 7.6 and 11.1 points. Show 5 has no list of names, so nothing corrects them there. The limit covered only the total.

For comparison, the stored results of DubTitlerr on the same episodes: 7.26% word error before its paid repair and 6.07% after it.

## Looked at afterwards

- **The corrections still help.** The first hearing alone has 9.28% before and 7.52% now, and names right are 63.5% and 67.4%. No show is worse with the corrections.
- **What was built gives the words of the script:** all 23,457 words of both hearings on five practice episodes, on a graphics card.
- **The whole command** on copies of two of the 54 episodes: 328 of 328 and 290 of 296 cards as in the test, about 30 seconds for an episode of 24 minutes. The second run had another list of names.

## What this does not show

- **Unused shows.**
- Whether anybody notices. Nobody listened or watched.
- Loud music in real episodes, a speech service on another computer, and how long it takes on a processor.

## Files

Scripts `form326.py` `536b36a09ab5…` and `judge326.py` `c0ef8b5cc825…` are in the issue. List `5f0a49758958…`, sound `ba5ed1954605…`, result `d0eeed8d4935…`. Code for corrections, layout and scoring: `78915061`. Sound, words, subtitles and captions are private.
