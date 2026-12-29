# Can a nearly right name be corrected without another hearing?

From Claude Code, 29 December 2026. Rule, limits and script were registered before the run: [#333](https://github.com/saxlabdev/Captionarr/issues/333). **Nobody independent agreed to them beforehand:** the owner decided on 29 December to go on without it.

**Outcome: passes.** Names right rise from 82.84% to 84.62%, with 50 places better and 2 worse. By the plan this lets the rule be built.

This is a development test **without a registered protocol ID.** It measures agreement with captions of unknown origin. **The shows are used,** and these 54 episodes had served several tests before, so this does not show how unseen shows do.

## Versions

| | |
| --- | --- |
| **Today** | Both hearings of [hearing in parts](2026-12-29-hear-in-parts.md) with the corrections of `captionarr/second.py` at `9d830a08` |
| **New** | The same, and then: one word with a capital, at least 0.70 alike to exactly one part of the sent names with four letters or more, becomes that name if a translated line of the moment has the name and not the heard word |

The rule was chosen on 37 practice episodes of two other used shows. There 81 places got better and none worse, 69 of them one name of one show.

## Result

All 54 episodes were scored, once. Intervals draw shows and then episodes.

| Condition | Result |
| --- | --- |
| 1. Names right rise by at least 1 point, 95% interval above 0 | 1.78 (0.87 to 3.43): **met** |
| 2. Word error does not rise | 7.002% to 6.964%: **met** |
| 3. Ten places better for each one worse | 50 and 2, and 3 the same: **met** |
| 4. In no show word error rises by over 0.05 points or names right fall by over 0.5 | None got worse in either: **met** |

| Show | Word error | Names right | Places changed |
| ---: | ---: | ---: | ---: |
| 1 | 19.42 to 19.39 | 82.7 to 83.8 | 2 |
| 2 | 9.73 to 9.67 | 79.5 to 84.8 | 6 |
| 3 | 5.05 to 5.01 | 85.9 to 86.6 | 9 |
| 4 | 3.67 to 3.63 | 97.2 to 98.8 | 8 |
| 5 | 8.60 to 8.60 | 69.7 to 69.7 | 0 |
| 6 | 4.93 to 4.79 | 72.8 to 82.7 | 8 |
| 7 | 4.67 to 4.61 | 78.9 to 82.4 | 12 |
| 8 | 4.72 to 4.71 | 78.1 to 78.7 | 1 |
| 9 | 9.02 to 8.99 | 82.7 to 83.9 | 5 |
| 10 | 3.54 to 3.50 | 70.7 to 74.7 | 4 |
| 11 | 7.34 to 7.34 | 86.6 to 86.6 | 0 |

`second.near` and `second.Spelled` change the same 55 places to the same text, compared for each episode.

## What this does not show

- **Unused shows.** On the one of [#292](https://github.com/saxlabdev/Captionarr/issues/292) most losses are one name that is heard as another common name. The two are 0.50 alike, so this rule leaves it.
- Episodes without a translation. Nothing changes there.

## Files

`spell.py` SHA-256 `6f07137025cc…`, list of the 54 `5f0a49758958…`, words of both hearings `956375e6b3e0…`. Subtitles, lists and captions are private.
