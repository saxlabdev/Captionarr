# Can stock phrases that nobody said be left out?

From Claude Code, 27 December 2026. Another Claude session wrote the rule, the test and its limits in [#263](https://github.com/saxlabdev/Captionarr/pull/263), before any episode was looked at.

**Outcome: the rule passes, with a distance of 2 seconds.** It leaves out 290 phrases in 91 episodes, about three in each, and the official captions have none of them. **It stays off: the owner finds it too broad** for what was reported, a phrase in the first second of an episode.

This is a development test on shows already used for tuning. **It has no registered protocol ID,** so it is a lead and no result under a protocol.

## Episodes and rule

The 54 scored episodes of [names first](2026-12-25-names-first.md), shows 1 to 11, and the 37 of [name corrections](2026-12-25-name-corrections.md), shows 12 and 13. All were heard with `large-v3-turbo` without names. Nothing was heard again. The numbers of the shows were given before the count.

`render.invented` leaves out a whole phrase of a short list, such as "Thank you.", if it has no length or no other word is near for the distance before and after it. The shows with odd numbers choose the shortest distance that leaves out at least 20 phrases, at most 5% of them in the captions. The others have to confirm it.

## Result

| Distance | Odd shows (7, 53 episodes): left out | In the captions | Even shows (6, 38 episodes): left out | In the captions |
| --- | ---: | ---: | ---: | ---: |
| **2 s, chosen** | **208** | **0** | **82** | **0** |
| 5 s | 189 | 0 | 77 | 0 |
| 10 s | 174 | 0 | 72 | 0 |
| 15 s | 153 | 0 | 64 | 0 |

Every show has some, from 4 to 101. Show 13 has 101 in 17 episodes, more than a third of all.

## Looked at after the result

These counts were not planned and change nothing in the verdict.

- **The count can find a phrase that was said.** Of the 55 stock phrases that the rule keeps at 2 s, the captions have 35.
- 268 of the 290 are "Thank you" and 22 are "You". 282 stand alone, and 8 are taken for having no length.
- For 273 of the 290, the captions show nothing at all within two seconds. For 17 they show something else.

Where the 290 are:

| Place | Left out | In the captions |
| --- | ---: | ---: |
| Before the first other words of the episode | 42, in 19 of 91 episodes | 0 |
| of these, in the first second | 9 | 0 |
| Between other words | 179 | 0 |
| After the last other words | 69 | 0 |

A rule for the beginning alone would take the 42. It was thought of after this count, so these episodes cannot confirm it. The owner chose it on 27 December 2026, and it replaced the rule tested here.

## Limits

- **Captions can leave out a line that was said.** A phrase that they do not have is no proof that nobody said it. Nobody listened to the 290 places.
- The rule finds only the phrases of its list. 20 more that it keeps are not in the captions either. Other invented text is not counted here.
- The other phrases of the list, such as "Thanks for watching", were never left out here, so nothing is known about them.
- A quiet scene with a single "Thank you." would lose it. None was found in these 91 episodes.

## How it was run

`tools/study_invented.py` of `31df38e` reads state folders, and this speech is stored as word lists. A private driver (SHA-256 `f74eed2dbee9c40adb4f0fc644b5b044357230548771ef41e50d4b120b922f0d`) gives those words to the same functions `episode`, `meets` and `verdict`. The stored times have no correction for audio that begins after the picture. That is at most 0.14 s in the 264 episodes where it was measured, and the count allows two seconds.
