# Does name correction still help with names from ANN and Wikidata?

From Claude Code, 26 December 2026. Rules agreed with Hermes before the run: [#242](https://github.com/saxlabdev/Captionarr/issues/242). It follows [name corrections](2026-12-25-name-corrections.md), whose names came from public fan wikis. The terms of the wikis' host forbid reading them by a program, so the product needs another source.

**Outcome: passes in both shows.** It supports one thing only: a proposal to the owner to use the encyclopedia of Anime News Network (ANN) and Wikidata as the source of names. **Name correction stays off by default, and nothing is built by this.**

This is a development test **without a registered protocol ID.** It measures agreement with captions of unknown origin. Shows, episodes and rule were known: the rule was written after seeing these episodes. So it can show that a change of source breaks the gain, and not how other shows do.

## Versions

| | |
| --- | --- |
| N | The stored first hearing of #192, without names |
| **P** | N with the corrections of `captionarr/second.py` at `1301f51`, one word for one word, from a second hearing with the new names. **Decides** |
| Y | The same rule with the stored second hearing of #192 and its wiki names. Only reported |

The names are the English and Japanese cast of ANN, then the characters of Wikidata with their other names. `names.hint` chose them for each episode by its translation and the show's other translations. Nobody corrected them, and the lists were fixed before listening (`10c01e83cea1…`).

| | Show 1 | Show 2 |
| --- | ---: | ---: |
| Names in the sources | 77 | 48 |
| Sent in all episodes together (different ones) | 164 (34) | 170 (42) |
| Different names in the judging list, which stays that of #192 | 86 | 190 |
| Of these, not held by the new sources | 41 | 134 |

**The Anime Characters Database** was left out by a count before the plan: it would raise the names of #192 that are sent from 315 to 320 of 363.

## Episodes

All 37 of #192 were requested, heard and scored: 20 of show 1 (17 with 20 or more places where a listed name stands in the captions) and 17 of show 2 (16). No episode was excluded under the plan. No condition was undecidable in either show.

**A deviation.** The plan leaves out an episode whose sound can no longer be read as in #192. The first driver compared the digest of the whole file instead, and left out eight episodes of show 2 whose streams were the same in a file packed differently. The verdict on the other 29 met every limit (names fixed and broken 307 and 0, 34 and 1). **The decision to hear the eight was taken after that was seen.** Hermes agreed on the condition that the 37 decide, whatever the 29 gave.

## Result

P against N, for each show alone. Intervals draw the episodes of a show 10,000 times.

| Condition | Show 1 | Show 2 |
| --- | --- | --- |
| 1. Names fixed and broken (95% interval of the difference above 0) | 307 and 0 (232 to 382): **met** | 80 and 1 (60 to 97): **met** |
| 2. Loss of names, upper end at most +2 points | −43.06 (−50.53 to −36.07): **met** | −12.40 (−15.67 to −9.36): **met** |
| The same without narrow episodes | −43.21 (−50.87 to −35.99): **met** | −11.94 (−15.08 to −8.96): **met** |
| 3. Word error, at most +0.2, upper end at most +0.5 | −0.56 (−0.71 to −0.41): **met** | −0.25 (−0.30 to −0.19): **met** |
| 4. Errors in other words, the same limits | −0.01 (−0.02 to 0.00): **met** | −0.04 (−0.07 to −0.01): **met** |
| 5. 2 × added invented names ≤ fixed − broken | 2 × 1 = 2 against 307: **met** | 2 × 1 = 2 against 79: **met** |
| 6. Fewer starts within 0.25 s, at most 0.5 points | 0.01: **met** | 0.02: **met** |
| 6. Fewer ends within 0.25 s, at most 0.5 points | 0.01: **met** | 0.00: **met** |
| 7. More cards over 20 characters a second, at most 0.5 points | 0.01: **met** | 0.00: **met** |

| | Show 1: N | P | Y | Show 2: N | P | Y |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Names right | 35.9% | 79.0% | 80.1% | 69.7% | 82.1% | 83.0% |
| Invented names | 7 | 8 | 7 | 16 | 17 | 13 |
| Corrections taken / left open | | 313 / 38 | 316 / 36 | | 90 / 21 | 99 / 22 |

**Y has no verdict and is no tie-breaker.** It is no reason to choose one source over the other after the numbers are seen.

The second hearing took 1,160 seconds for the 37 episodes on a graphics card.

## What this does not show

- **Other shows.** Both are well known. A less popular show can have a thin cast list at ANN and none at Wikidata.
- Names of places, groups and things: ANN has none, and Wikidata gave characters only.
- Anything about ANN's terms, attribution, caching or rate limits, or Wikidata's licence. Those belong to the owner and [decision 0012](../decisions/0012-glossary-data-sources.md).

## Files

First driver SHA-256 `f8856200bc26…`, second `b7589e09269e…`, both named on the issue before they heard anything. Before the run, the scoring gave the stored replay of #207 again, equal in every number. The subtitles, lists and captions are private.
