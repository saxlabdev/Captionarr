# Unseen 2026 results

The measured outcomes of the [#292](https://github.com/saxlabdev/Captionarr/issues/292) unseen cohort, as posted, beside the [text data](README.md) they were scored on. Nothing here is new work: this page collects the record so the dataset and the numbers stay together. The raw counts behind every table are in `tables.json`, keyed by the same `u01`–`u43` ids.

## What each condition is

| Condition | What the system got |
| --- | --- |
| audio-only | the first hearing alone: no names, no translated lines, no repair |
| translation | audio plus the translated lines of the file, no names, no repair |
| names | translation plus the show's name lookup, no repair |
| whole | two hearings, names, translation, repair — the delivered subtitles of this dataset |

The audio-only and whole arms are the #292 run at `ea84497`; the translation and names arms are the [#403](https://github.com/saxlabdev/Captionarr/issues/403) box 1 comparison at `bbb55b5`, scored once each against the same withheld references.

## Occurrence table

Name-mention outcomes over the forty-three episodes, scored once per condition. Reading a row left to right: of the scorable mentions, how many came out exact, different only in letter case, different, or absent; `unresolved` counts the mentions no side could settle; `fixed` and `damaged` count changes against the condition before.

| condition | scorable | exact | case only | different | absent | unresolved | fixed | damaged | still wrong | unknown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| audio-only | 1,877 | 1,244 | 134 | 472 | 27 | 426 | 39 | 11 | 576 | 13 |
| translation | 1,874 | 1,217 | 170 | 461 | 26 | 429 | 0 | 1 | 653 | 8 |
| names | 1,913 | 1,573 | 176 | 139 | 25 | 390 | 325 | 6 | 321 | 66 |
| whole | 1,929 | 1,704 | 96 | 103 | 26 | 374 | 449 | 22 | 180 | 93 |

Unmatched output: 11 · 12 · 17 · 19. Ambiguous output: 274 · 277 · 329 · 322. Changed wrong (a different wrong word): 40 · 0 · 5 · 16.

Reading the steps: translation alone leaves exact where it was (1,244 → 1,217) and moves more mentions to case-only; names raise exact by 356 (1,217 → 1,573) with 325 fixed and 6 damaged; the repair lifts exact by another 131 (1,573 → 1,704) with 449 fixed and 22 damaged.

## The #292 limits

Whole against audio-only, agreed before the run:

| # | limit | outcome |
| --- | --- | --- |
| 1 | names right at least 3 points higher over all, and not lower in any show | **holds** (62.31 → 85.66; all four shows higher) |
| 2 | word errors no higher over all, and in no show more than 0.5 points higher | **holds** (all shows lower) |
| 3 | missing words at most 0.3 points more | **holds** (3.39 → 3.39) |
| 4 | at most 20 more names that nobody said | **missed** (46 against 25, 21 more) |
| 5 | starts, ends, sentence ends, commas and breaks each at most 0.5 points lower | **missed** (starts −0.60, ends −0.80, breaks −1.48; sentence −0.09, commas −0.13) |

Headline, audio-only → whole: word error 7.49 → 6.63 · missing 3.39 → 3.39 · extra 1.64 → 1.42 · wrong 2.47 → 1.82 · names right 62.31 → 85.66 · starts 75.01 → 74.41 · ends 65.10 → 64.30 · sentence ends 85.00 → 84.91 · commas 79.83 → 79.70 · breaks 84.75 → 83.27 · fast subtitles 5.90 → 5.21. Cost: $0.1991 of the $0.35 stop.

By show (opaque numbers, the same as `manifest.json`), word error and names right, audio-only → whole: show 1 7.87 → 6.74 and 67.8 → 89.3 · show 2 11.07 → 10.56 and 68.0 → 86.1 · show 3 4.21 → 3.57 and 68.0 → 86.4 · show 4 8.14 → 7.11 and 55.6 → 83.6. Limit 4's extra names sit almost entirely in shows 2 and 4; limit 5's breaks loss is mostly show 4; no show accounts for all of either.

The owner's decision after the result: **the fallback stands.** Lookup names stay on the show page for review only, only personal spellings take part in the name prompts and the line repair, and the translation no longer chooses between hearings (decisions 0016 and 0017; landed by #406).

## What these numbers cannot show

All values are scored against captions, never by ear. The remote condition has no contrast on this cohort: OpenRouter is the only provider in every arm. Three of the four shows were seen by the predecessor, whose rules Captionarr partly took over.
