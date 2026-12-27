# Should a subtitle start at a scene change?

From Claude Code, 27 December 2026. Rules agreed with Hermes before the run: [#255](https://github.com/saxlabdev/Captionarr/issues/255). It takes the question that [scene ends](2026-12-26-scene-ends.md) left open.

**Outcome: no. Nothing is built.** In five of the six shows looked at first, captions start at a cut in about eight of ten cases when one is near. In the six test shows together they do not do so more often than by chance where the rule looks, from 0.25 s before the start to 0.25 s after the first word begins. Three of the six conditions fail.

This is a development test on shows already used for tuning. **It has no registered protocol ID,** so it is a lead and no result under a protocol. It measures **agreement with captions** of unknown origin. Nobody watched the two versions.

## Episodes

The episodes, groups and stored cuts of scene ends: 52 episodes of 6 shows to look at, 32 of 6 others to test on, 9 left out for an offset. The test shows had been used for the end rule, and their caption ends had been counted at cuts. Their starts had not been counted or scored at cuts.

## The rule

**Among the cuts from 0.25 s before the start of a subtitle to 0.25 s after its first word begins, the nearest to the start becomes its start.** If the subtitle before is in the way, it ends two frames before the cut, provided that its last word is over by then and it keeps 20 frames. Otherwise nothing moves. The moved one keeps 20 frames too. Word times do not change.

So a subtitle can appear up to 0.25 s **after** its first word begins. The 0.25 s came from the first look. No other value was tried.

## Result

1,961 of 11,113 starts moved. **At the caption's** means within two frames of it.

| Show | Episodes | Starts moved | Moved starts at the caption's (compared) | All starts within 0.25 s | All ends within 0.25 s | Cards over 20 characters a second |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 4 | 360 | 13.03% to 10.92% (284) | 47.13% to 52.24% | 62.15% to **60.36%** | 8.16% to 9.00% |
| 7 | 6 | 224 | 26.06% to 13.83% (188) | 74.88% to **73.69%** | 47.99% to **46.95%** | 6.78% to 6.82% |
| 8 | 4 | 428 | 28.53% to 12.30% (382) | 68.70% to 73.16% | 72.66% to 74.92% | 4.95% to 5.28% |
| 9 | 8 | 537 | 22.46% to 14.89% (423) | 67.28% to 69.17% | 69.58% to 70.29% | 6.38% to 6.92% |
| 10 | 4 | 206 | 6.81% to 17.28% (191) | 89.17% to **83.63%** | 74.50% to 74.76% | 5.19% to 5.49% |
| 11 | 6 | 206 | 21.94% to 19.35% (155) | 70.66% to 69.73% | 31.09% to 32.00% | 4.13% to 4.25% |
| **Together** | **32** | **1,961** | **20.76% to 14.17%** (1,623) | **69.68% to 70.39%** of 8,650 | **59.90% to 60.17%** of 8,774 | **6.01% to 6.37%** |

| Condition | Result |
| --- | --- |
| 1. More of the moved starts at the caption's, interval above 0 | **No:** −6.59 points (−13.31 to 1.20) |
| 2. Starts within 0.25 s do not fall, interval not under −0.5 | **No:** +0.72, but the lower end of −2.06 to 3.18 is under −0.5 |
| 3. Ends within 0.25 s fall by at most 0.5 points | Yes: +0.26 (−0.78 to 1.26) |
| 4. No show loses more than 1 point of starts or ends | **No:** starts in shows 7 and 10, ends in shows 2 and 7 |
| 5. Cards over 20 characters a second rise by at most 0.5 points | Yes: +0.36 (0.12 to 0.60) |
| 6. Breaks and offsets unchanged | Yes |

## Why: a look after the result

The count of the first look, made on the test shows **after** the verdict was known. It changes nothing in it. **Chance** is the same count with all cuts moved by 1, 2 and 3 s both ways.

| Where the cut is | First six shows: caption at the cut | Chance | Test shows: caption at the cut | Chance |
| --- | ---: | ---: | ---: | ---: |
| 0.5 to 0.25 s before our start | 28.0% | 3.7% | 5.3% | 4.1% |
| Up to 0.25 s before it | 78.1% | 17.6% | **11.4%** | 14.8% |
| At our start already | 82.0% | 36.0% | **18.6%** | 25.4% |
| Between our start and the voice | 79.8% | 39.9% | **24.3%** | 32.7% |
| Up to 0.25 s after the voice began | 75.8% | 14.8% | **15.9%** | 16.9% |

The first row lies outside the rule. There 38 of 713 captions of the test shows start at the cut, 1.2 points above chance; no interval was computed. All rows are the shows together; in single shows some lie above chance too.

**The habit belongs to some shows, not to captions in general.** Scene ends found the same for ends.

## What it says, and what not

- **A rule for every show is not supported,** for starts or for ends. Where the rule is needed there are no captions to learn a show's habit from.
- **The first look misled, because its shows happened to be alike.** On them the rule raised the moved starts at the caption's from 33.7% to 79.3%.
- **Cuts would have been expensive:** 144 s for an episode at the median in the look, about five times the time for hearing it on a graphics card. That cost is now not needed.
- It does not say which version is nicer to watch. Style guides that ask for starts at cuts remain a view of their own.
- Captions may have been timed to another release of the video. That can hide a habit, and it was not checked. Nor was it checked how well `scdet` finds the cuts.
- **The rule is not adjusted on these episodes.**

## How it was measured

Code of `38b1883` with today's defaults, stored words, and the cuts of scene ends. Fields: `agreement.starts_near` of `starts`, `agreement.ends_near` of `ends`, `layout.over_20_per_second` of `cards`, `agreement.breaks` and `offset_ms`. Intervals: 10,000 paired draws of shows and then episodes, seed 113. Differences are taken before rounding.

**The script was published before the run** and computed the verdict once: `1b490e3ab1f504548e9bb5cc77e53e8d8bfdcc61653212664823407059f8e718`. The look afterwards is the script of the first look with the two groups exchanged: `bb2bff9b80a55e4dcc145cd835d7081f5d4f4abbf2f79bdf0f5a8dac4fb9f354`.
