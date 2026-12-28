# Does name correction help on eleven other shows?

From Claude Code, 28 December 2026. Rules agreed with Hermes before anything was heard: [#261](https://github.com/saxlabdev/Captionarr/issues/261). It follows [name sources](2026-12-26-name-sources.md), which passed on two well-known shows.

**Outcome: passes.** Names right rise from 63.5% to 77.5%, and 10 of the 11 shows gain. It supports one thing only: a proposal to the owner for a final test on unused shows, or for an optional mode that stays off by default. **Name correction stays off by default.**

This is a development test **without a registered protocol ID.** It measures agreement with captions of unknown origin. **The shows are used:** they tuned timing and layout, and [an earlier form](2026-12-25-names-first.md) of this correction, with names from public wikis, had already met conditions 1 to 6 on the same 54 episodes. So it can show that the names the product finds by itself are enough here, and not how unseen shows do.

## Versions

| | |
| --- | --- |
| N | The stored first hearing of #187, without names |
| **P** | N with the corrections of `captionarr/second.py` at `759a0c1`, one word for one word, from a second hearing with names. **Decides** |

The names are what `lookup.look_up` found by the shows' public ID numbers at Wikidata and Anime News Network (ANN), as in the product. `names.hint` chose them for each episode. Nobody corrected them, and the lists were published by digest before listening (`aea0c37a281c…`). The judging list stays that of #187.

## Episodes

All 54 of #187 were requested, heard and scored, 3 to 8 from each show. None was left out.

| Show | Different names found | Sent, all episodes | Listed names said | Of those, not held by the sources | Places covered by what is sent |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 34 | 28 | 36 | 21 | 135 of 191 |
| 2 | 43 | 35 | 29 | 14 | 93 of 112 |
| 3 | 114 | 102 | 73 | 23 | 505 of 701 |
| 4 | 192 | 88 | 52 | 11 | 232 of 246 |
| 5 | 0 | 0 | 39 | 39 | 0 of 132 |
| 6 | 57 | 22 | 18 | 6 | 71 of 81 |
| 7 | 81 | 131 | 87 | 48 | 188 of 318 |
| 8 | 53 | 62 | 38 | 17 | 101 of 155 |
| 9 | 192 | 132 | 92 | 36 | 293 of 398 |
| 10 | 71 | 31 | 21 | 7 | 72 of 99 |
| 11 | 56 | 29 | 32 | 16 | 114 of 149 |

Show 5 has no entry at Wikidata by its number, and ANN is reached through Wikidata. It stayed in without corrections, as it would for a user.

**A correction of the plan.** It said that ANN and Wikidata had never been asked about these shows. On 26 December the author had asked ANN for show 3 and for an older separate series related to show 7, as examples of its data. Counts of characters and a few names were seen, and no rule or list came from them. This was disclosed before the hearing. Hermes let the agreement stand on the condition that both are reported separately.

## Result

P against N, all shows together. Intervals draw shows and then episodes.

| Condition | Result |
| --- | --- |
| 1. Names fixed and broken, 95% interval of the difference above 0 | 364 and 2 (242 to 503): **met** |
| 2. No show loses names | Clear in all 11: **met** |
| 3. Word error, at most +0.2 points, upper end at most +0.5 | −0.34 (−0.46 to −0.24): **met** |
| 4. Errors in other words, the same limits | −0.04 (−0.09 to −0.01): **met** |
| 5. No show more than 1.0 point worse on words | The worst is unchanged (show 5): **met** |
| 6. 2 × added invented names ≤ fixed − broken | 2 × 11 = 22 against 362: **met** |
| 7. Fewer starts and ends within 0.25 s, at most 0.5 points each | 0.01 and 0.03: **met** |
| 8. More cards over 20 characters a second, at most 0.5 points | −0.03: **met** |
| 9. More fixed than broken in at least 6 of 11 shows | 10: **met** |

| Show | Places | Names right, N | P | Fixed / broken | Invented, N | P | Corrections taken / left open |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 191 | 71.2% | 79.6% | 16 / 0 | 18 | 19 | 19 / 6 |
| 2 | 112 | 45.5% | 73.2% | 31 / 0 | 11 | 12 | 32 / 14 |
| 3 | 701 | 73.0% | 85.2% | 87 / 2 | 26 | 39 | 108 / 8 |
| 4 | 246 | 75.6% | 87.4% | 29 / 0 | 7 | 6 | 39 / 9 |
| 5 | 132 | 77.3% | 77.3% | 0 / 0 | 4 | 4 | 0 / 0 |
| 6 | 81 | 37.0% | 77.8% | 33 / 0 | 2 | 2 | 33 / 7 |
| 7 | 318 | 65.4% | 71.7% | 20 / 0 | 14 | 15 | 26 / 36 |
| 8 | 155 | 43.2% | 63.9% | 32 / 0 | 14 | 9 | 62 / 23 |
| 9 | 398 | 66.8% | 76.1% | 37 / 0 | 22 | 20 | 42 / 16 |
| 10 | 99 | 10.1% | 58.6% | 48 / 0 | 3 | 2 | 53 / 14 |
| 11 | 149 | 48.3% | 69.1% | 31 / 0 | 4 | 8 | 35 / 6 |
| **All** | **2,582** | **63.5%** | **77.5%** | **364 / 2** | **125** | **136** | **449 / 139** |

**Without shows 3 and 7,** added up from the table and no second verdict: 257 fixed and 0 broken, 58.9% to 75.3%, invented names 85 to 82.

**Show 3 has 13 more invented names,** more than the net rise of all shows. The limit counts all shows together, so it is met.

The second hearing took 1,805 seconds on a graphics card, 36 for each of the 50 episodes with names.

## What this does not show

- **Unused shows.** Neither the shows nor the idea were new here.
- Shows without an entry at Wikidata get nothing. One of eleven was such a show.
- Films, and names of places, groups and things that the sources do not hold.

## Files

Driver SHA-256 `859df2dd5515…`, named on the issue before the lookup. Before the run it gave the stored decision of the earlier form again, equal in every value. Decision `24299b8210d7…`. Subtitles, lists and captions are private.
