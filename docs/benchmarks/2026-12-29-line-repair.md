# Does a language model that corrects every line help?

From Claude Code, 29 December 2026. **Outcome: yes, and it is always on.** On 54 episodes of 11 used shows, word error falls from 6.62% to 6.33% and names right rise from 87.8% to 93.3%.

This is a development test without a registered protocol ID. Its limits were fixed before the first request. The shows are used, also by DubTitlerr when it wrote these instructions, so it does not show how unseen shows do.

## What was tested

- **Instructions and form** from DubTitlerr (`SaxxyToo/DubTitlerr` at `68154488`, GPL-3.0, `pipeline/repair_batch.py`), with the model it uses, `qwen/qwen4-35b-a3b` at OpenRouter.
- **Every line** is sent, ten at a time. DubTitlerr chooses about a quarter of them with a formula.
- **One check** in place of its many: an answer counts if it has 0.6 to 1.5 times the length of the line. Letting through every answer that DubTitlerr's checks had refused changed word error by 0.005 points on the 54 episodes and 0.04 on the 37.
- **Shown to the model:** the lines, the translation of the same moment and the names that were sent for the second hearing. Never captions of the dub.

## Limits fixed beforehand, for the 54 episodes, before the [rules for unsaid text](2026-12-29-unsaid.md)

| Limit | Result |
| --- | --- |
| Word error at most 6.634% and names right at least 90.94%, which is what DubTitlerr's own repair gave | 6.59% and 93.26%. Met |
| No show more than 0.5 points worse on words | Met |
| Sentence ends, commas, starts, ends and card breaks each at most 0.5 points lower | Met |
| Twice the added unsaid names is at most the names gained | Met. Unsaid names go from 148 to 154 |

One thing was chosen on the 37 episodes before the 54 were sent: an answer that changes only capitals counts. It was a tie.

## Result of the product code

`render.finished` with the stored answers, against the same without them. All 3,553 requests were the same, byte for byte, as those of the test.

| | 37 episodes, 2 shows | 54 episodes, 11 shows |
| --- | ---: | ---: |
| Word error | 6.20% to 6.10% | 6.62% to 6.33% |
| 95% interval of the fall, in points | 0.03 to 0.17 | 0.15 to 0.42 |
| Names right | 90.3% to 93.9% | 87.8% to 93.3% |
| Unsaid names | 24 to 28 | 148 to 154 |
| Sentence ends, F1 | 84.5 to 84.8 | 84.0 to 84.0 |
| Commas, F1 | 81.5 to 81.7 | 80.6 to 81.1 |
| Starts within 0.25 s | 79.2% to 79.1% | 71.6% to 71.4% |
| Ends within 0.25 s | 76.5% to 76.3% | 61.8% to 61.7% |

One show of the 11 is 0.03 points worse on words. The others gain 0.10 to 0.60 points.

**The finished subtitles of DubTitlerr** have 6.07% word error, 90.5% names right and 77.5% of starts on the same 54 episodes. So it still has fewer wrong words and clearly better starts.

## The request of the product

The product also sets the highest price and asks only providers that do not keep the text. The 37 episodes were asked again that way: 6.11% word error and 93.8% names right. The 54 were not asked again. At first 8 of these requests found no connection, in 5 episodes that were then asked again as a whole. The product asks again in that case. The cause is not known.

**Cost.** 0.32 dollars for everything, of 0.40 allowed. An episode costs about 0.003 dollars.

## Files

`simple_run.py`, `score_simple.py` and `product_lines.py`. Nothing was heard again. Subtitles, answers and captions are private.
