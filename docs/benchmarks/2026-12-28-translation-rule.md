# Can the translation decide between two hearings?

From Claude Code, 28 December 2026. Rules and script agreed with Hermes before the run: [#317](https://github.com/saxlabdev/Captionarr/issues/317).

**Outcome: passes.** Word errors fall from 11,250 to 10,955, or by 0.233 points, and by more than with the simpler rule C. By the plan this lets the rule be built. That it is on by default is [the owner's decision](../decisions/0017-translation-decides.md), made with the result known.

This is a development test **without a registered protocol ID.** It measures agreement with captions of unknown origin. **The shows are used,** and these 54 episodes had served several tests before, so this does not show how unseen shows do.

## Versions

| | |
| --- | --- |
| **Today** | The first hearing with the name corrections of `captionarr/second.py`, one word for one word |
| **C** | Also takes the second hearing where it differs, if two or more words were heard and the two are less than 0.90 alike |
| **R** | Counts the different telling words that only one of the two hearings shares with the translated lines, and takes the one with more. If equal, C decides. A sent name that the lines do not have is refused. **Decides** |

R was set up on 37 episodes of two other used shows, where errors fell from 7,144 to 6,937. The refusal of names was added after a look at those.

## Result

All 54 episodes were scored, once. Intervals draw shows and then episodes.

| Condition | Result |
| --- | --- |
| 1. At least 0.1 points fewer word errors, 95% interval above 0 | 0.233 (0.117 to 0.364): **met** |
| 2. Three right choices for each wrong one | 241 and 53: **met** |
| 3. No show more than 0.2 points worse | 10 better, 1 unchanged: **met** |
| 4. Two more names fixed than broken for each one more invented | 73 and 0 against 12: **met** |
| 5. Negations and numbers, more right than wrong | 10 and 5: **met** |
| 6. Starts, ends and fast cards, at most 0.5 points worse | 11 of 15,102, 11 of 15,418, 6 fewer: **met** |
| 7. Better than C, interval above 0 | 0.056 to 0.212, and 0.060 to 0.215 with stored words counted: **met** |

| Show | Words | Errors today | C | R | Names fixed / broken | Invented, today | R |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 8,004 | 1,782 | 1,785 | 1,771 | 2 / 0 | 19 | 21 |
| 2 | 9,309 | 1,190 | 1,153 | 1,151 | 8 / 0 | 12 | 14 |
| 3 | 21,734 | 1,611 | 1,603 | 1,600 | 7 / 0 | 39 | 39 |
| 4 | 8,893 | 431 | 427 | 410 | 7 / 0 | 6 | 7 |
| 5 | 8,042 | 801 | 801 | 801 | 0 / 0 | 4 | 4 |
| 6 | 6,050 | 498 | 481 | 480 | 5 / 0 | 2 | 2 |
| 7 | 16,762 | 928 | 894 | 861 | 1 / 0 | 15 | 15 |
| 8 | 10,163 | 646 | 618 | 578 | 18 / 0 | 9 | 10 |
| 9 | 18,898 | 2,226 | 2,228 | 2,196 | 11 / 0 | 20 | 22 |
| 10 | 9,227 | 317 | 309 | 293 | 11 / 0 | 2 | 1 |
| 11 | 9,322 | 820 | 818 | 814 | 3 / 0 | 8 | 13 |
| **All** | **126,404** | **11,250** | **11,117** | **10,955** | **73 / 0** | **136** | **148** |

The best choice at every place would leave 10,565 errors.

**Two limits were softer than in the test of a model on the same episodes** ([#293](https://github.com/saxlabdev/Captionarr/issues/293)): 0.1 points instead of 0.2, and condition 4. Both were written down before the run. That test allowed no additional invented name, which R would not have met. The model reached 10,977 errors with 5 more invented names and would have met condition 4 as it stands here. No interval between the two was computed.

## What was built differs a little

`second.Translated` finds its places in the pass that finds the names, which ignores a possessive ending. It also sees a sent name that is an ordinary word, if it has a capital, and one whose accent is left away. The tested script did not. Name corrections included, and without opening any captions, the two were compared on the same words:

| | Tested script | Built | The same |
| --- | ---: | ---: | ---: |
| The 37 episodes for setting up | 622 | 621 | 620 |
| The 54 | 772 | 771 | 766 |
| 14 of these 91, with the translated track chosen and read as the product does | 241 | 238 | 233 |

All differences in the first two rows are places that the other way of finding them divides or skips differently. The two additions for names changed nothing there. The third row was counted before accents were left away. There the product can choose another translated track and leaves out some lines, such as signs in pieces. Which of the two caused the differences was not looked at.

The built one was not scored, so its own errors are not measured.

## What this does not show

- **Unused shows.**
- Whether anybody notices. Nobody listened or watched.
- Episodes without a second hearing or a translation, where nothing changes.

## Files

Script `c52b152d47f9…` is in the issue. Scorer `tools/study_choice.py` at `c321b962`, `07c7e0a41a23…`. List `5f0a49758958…`, translations `5a54b763d6aa…`, result `6687c6d53314…`. Subtitles, words and captions are private.
