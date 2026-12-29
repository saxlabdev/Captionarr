# Can a name be corrected that was heard as a word with the same sound?

From Claude Code, 29 December 2026. Rule, limits and script were registered before the run: [#343](https://github.com/saxlabdev/Captionarr/issues/343). **Nobody independent agreed to them beforehand:** the owner decided on 29 December to go on without waiting.

**Outcome: passes.** On top of [near names](2026-12-29-near-names.md), names right rise from 84.62% to 85.01%, with 10 places better and none worse. By the plan this lets the rule be built.

This is a development test **without a registered protocol ID.** It measures agreement with captions of unknown origin. **The shows are used,** and these 54 episodes had served several tests before, so this does not show how unseen shows do.

## The rule

A word also counts as near a sent name if both sound the same. Vowels, h, y and j are left out, a vowel at the start counts as one sign, double letters are one, and d/t/th, b/p, g/k/c/q/ch, v/f/w/ph and z/s/sh are the same. At least three signs have to be left. As before, a translated line of the moment has to have the name and not the heard word.

It was chosen on 37 episodes of two used shows and four of the show of [#292](https://github.com/saxlabdev/Captionarr/issues/292). There 61 places got better and none worse, but **51 of them are one name of one show.** Four other forms were tried there. Less strict likeness made up to 26 places worse.

## Result

All 54 episodes were scored, once.

| Condition | Result |
| --- | --- |
| 1. At least 5 places better, in at least 2 shows | 10, in 4 shows: **met** |
| 2. At least ten better for each one worse | 10 and 0, and 1 the same: **met** |
| 3. Word error does not rise, names right do not fall | 6.964% to 6.956%, 84.62% to 85.01%: **met** |
| 4. In no show word error rises by over 0.05 points or names right fall by over 0.5 | None got worse in either: **met** |

| Show | Word error | Names right | Places changed |
| ---: | ---: | ---: | ---: |
| 2 | 9.67 to 9.65 | 84.8 to 86.6 | 2 |
| 6 | 4.79 to 4.69 | 82.7 to 90.1 | 6 |
| 7 | 4.61 to 4.60 | 82.4 to 82.7 | 2 |
| 11 | 7.34 to 7.33 | 86.6 to 87.2 | 1 |

Nothing changed in the other seven shows. `second.near` and `second.Spelled` change the same places to the same text as the tested scripts, compared for each episode.

## What this does not show

- **Unused shows.** The gain is small, and it is large only where a main character is misheard this way.
- Episodes without a translation. Nothing changes there.

## Files

`sound54.py` SHA-256 `9c8de332dece…`, `sound342.py` `de8c42b69305…`, list and words of the 54 as in near names. Subtitles, lists and captions are private.
