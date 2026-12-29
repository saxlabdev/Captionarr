# 0018 · The names of the library come first, and AniList is a source

Accepted by the owner · 29 December 2026 · Changes two rules of [decision 0015](0015-name-lookup.md), whose other rules stay

**Decision.**

1. **The list comes first.** With "all", the names of every show and film that gets subtitles are looked up before anything is heard, also those of videos that were not read yet. A new show gets its names before its first video is heard. A sample asks only for its own show, and does not wait for a service that rests.
   If a service refuses or does not answer, the videos of shows that still need it wait, and those of other shows go first. After a little more than an hour they are made without its names.
2. **The list comes from the web alone.** No subtitle, translation or transcript brings a name into it. The translation may still choose which of its names are in an episode.
3. **AniList is a third source,** as [decision 0012](0012-glossary-data-sources.md) allows it. It has a permission of its own, which is off until somebody gives it.
4. **AniList may be asked by title and year** where neither the library nor Wikidata has a number for it. The permission says so. Wikidata and ANN still get numbers only.

**Context.** The owner wants the correct names to be there before the work on a subtitle starts. Until now they were looked up at the first subtitle, and only for shows that Wikidata knows by a number.

## Terms of AniList

Read on 29 December 2026: [terms of use](https://docs.anilist.co/guide/terms-of-use), [rate limiting](https://docs.anilist.co/guide/rate-limiting).

- Free for non-commercial use.
- No use as a backup or data storage service, and no hoarding or mass collection. So only the shows of this library are asked for, and the names stay on this installation.
- 90 requests a minute, 30 at the time of reading. Captionarr makes about 27 and waits as long as a refusal says.

## What counts as the same show

A title has to be equal to one of the titles that AniList has, apart from signs, spaces, capitals and a year at the end. A film has to be a film. If the library has a year, the work has to be of that year, or else of the one before or after. If nothing is found, a title such as "Orrins Lamps" is asked for again with its apostrophe, at most three times. A work of that very year goes before one of a year beside it. More than one match after that is no answer, also if one is a series and one an OVA, and the show gets no names from there. While an allowed Wikidata still has to be asked for a number, no title is sent. A number that is found later replaces what the title found, unless AniList does not know that number. Sequels and prequels are followed by AniList's own links, up to 12 entries.

## Risks and limits

- **AniList learns titles of the library.** Somebody who does not want that leaves this permission off and keeps the other two.
- AniList has characters only, and no places, groups or things.
- **A large library waits for its first subtitle.** A show takes about 9 to 25 seconds at AniList, so 300 shows can take one to two hours. That is reckoned from its limit and not measured. It happens once.
- A service that fails for one show is asked for the others after a minute, and for that show after ten minutes or an hour. So single shows that always fail hold up no other. A service that is gone gets at most one request a minute.
- A title that matches by chance brings the names of another show. Without a year in the library this is more likely.
- **Which names of the list an episode uses is not changed here.** [Its translation](0016-name-correction-on.md) still tells who occurs, and an episode without a translation is not corrected.
- **The effect on subtitles was measured once, and formally fails** ([#177](https://github.com/saxlabdev/Captionarr/issues/177)). In 54 episodes of 11 shows that earlier tests had used too, names right went from 82.80% to 85.13% and word error from 7.01% to 6.93%. Listed names in a wrong place went from 83 to 93. Four of five limits held. The fifth, no show may lose over 1 point of names right, was missed by one name in a show with 99. The lists were made before the last changes to the match of titles, and nobody but the author of the test agreed to its limits beforehand. It ran without the near spelling of #341. **The owner keeps AniList all the same,** and knew this result.
- What the lists cover, in the same episodes: the places where a listed character is said went from 76% to 85%, and the sent names that nobody says from 42 to 72.

**Going back.** Take the permission of AniList back and nothing is asked there any more. Its names can be deleted by their service.
