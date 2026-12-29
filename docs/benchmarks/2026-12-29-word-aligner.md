# Does a word aligner help if only the starts come from it?

From Claude Code · 29 December 2026 · Plan agreed with Gemini before the run: [#347](https://github.com/saxlabdev/Captionarr/issues/347) · Follows [the first test](2026-12-24-word-aligner.md)

**Outcome: one of six limits was missed, and the owner accepted that as an exception.** Starts within 0.25 seconds rise from 71.6% to 79.4% on 54 episodes of 11 used shows. It is built and always on.

This is a development test without a registered protocol ID. The shows are used, and an earlier form was tried on nearly the same episodes, so it does not show how unseen shows do. Nobody listened or watched.

## What was tested

A small model (wav2vec2-base-960h) matches the letters of the heard words to the sound. Only the start of each word comes from it. The first test also took the ends, and failed because of them.

| Limit fixed beforehand | Result |
| --- | --- |
| Starts at least 3 points better | 71.58% to 79.35%. Met |
| No show's starts more than 1 point worse | Every show gains, by 2.2 to 17.8 points. Met |
| Ends at most 0.5 points worse, and in no show more than 2 | 61.83% to 62.71%, but show 8 loses 2.65, show 9 loses 2.10 and show 11 loses 2.30. **Missed** |
| Card breaks at most 0.5 points worse | 84.37 to 84.83. Met |
| Fast subtitles at most 0.5 points more | 6.86% to 6.88%. Met |
| Word error at most 0.05 points more | 6.87% both. Met |

**Why ends fall in three shows:** the ends of the words are practically the same. Where two subtitles are close, the first stays until the next begins, so a later start moves the end before it.

**The exception.** On 29 December 2026 the owner saw these numbers and chose the gain. The three shows gain 7.1, 12.7 and 2.5 points of starts.

## The version that is built

- **Without PyTorch.** The same model as an ONNX file, on the processor, and the search for the best way written again. `product_align.py` compares its starts with those of the test.
- **In the recogniser.** The start is corrected when the words are heard, and not when they are shown. The two gave the same results within 0.1 points, on the 37 practice episodes and on the 54.
- **It replaces the [skipping of quiet beginnings](2026-12-25-sound-starts.md),** which had the same purpose.

| 54 episodes, with the [rules for unsaid text](2026-12-29-unsaid.md) and without the repair | Before | Built |
| --- | ---: | ---: |
| Starts within 0.25 s | 71.58% | 79.35% |
| Ends within 0.25 s | 61.83% | 62.72% |
| Card breaks, F1 | 84.51 | 84.99 |
| Word error | 6.62% | 6.61% |
| Names right | 87.80% | 87.80% |

The starts of the ONNX version differ by at most 5 ms from those of the test at 99.97% of 125,206 words. The right column was made with them and the product code.

Four practice episodes were heard again by the product itself, with a graphics card for the words. The words were the same, and 98.5% to 99.8% of the starts were within 25 ms of the test.

**DubTitlerr finished** has 77.5% of starts and 60.3% of ends on the same 54 episodes.

**Cost.** 0.38 GB to download once, about 40 seconds on the processor of one computer for an episode of 25 minutes, and up to 2.6 GB of memory.

## Files

`al54.py`, `ends_why.py`, `inside.py`, `product_align.py` and `product_hear.py`. Subtitles, words and captions are private.
