# 0015 · Names of a show from ANN and Wikidata

Accepted by the owner · 26 December 2026 · Adds to [decision 0012](0012-glossary-data-sources.md), whose other rules stay · Point 4 is superseded by [decision 0016](0016-name-correction-on.md) · [Decision 0018](0018-names-before-hearing.md) adds AniList and a search by title there · [Decision 0021](0021-fandom-name-source.md) allows a Fandom wiki for an installation with one user

**Decision.**

1. **Two more sources for an online lookup:** the encyclopedia of Anime News Network (ANN) and Wikidata. Both belong to the class "established wiki or metadata source" of [`PRODUCT.md`](../../PRODUCT.md#glossary-behavior).
2. **Asked once, at setup:** "Look up character names online?" The question names both recipients and what each one gets. Until somebody says yes, nothing is sent. The answer can be changed at any time, and everything else works without it.
3. **The names stay on this installation.** They are in no image, repository, glossary release or submission.
4. **The correction of names stays off by default.** A lookup only supplies names. Switching the correction on needs a test on other shows and its own decision.

**Context.** Name correction [passed](../benchmarks/2026-12-25-name-corrections.md) with page titles of public fan wikis. The [terms](https://www.fandom.com/terms-of-use) of their host forbid any "robot, spider, site search and/or retrieval application, or other device to scrape, extract, retrieve or index any portion of the content", so the product cannot use them. With names from ANN and Wikidata the same correction also met every limit in the same two shows ([record](../benchmarks/2026-12-26-name-sources.md)).

## Options

Terms as read on 26 December 2026. Read them again before the lookup is released.

| Source | What its terms or pages say | Choice |
| --- | --- | --- |
| [ANN](https://www.animenewsnetwork.com/encyclopedia/api.php) | An official interface, free and without a key. One request a second. Caching is recommended. ANN has to be named as the source, with a link to the entry. No licence for the data is named, and the footer reserves all rights | **Yes.** It has the English cast with the character of each voice |
| [Wikidata](https://www.wikidata.org/wiki/Wikidata:Data_access) | CC0. Asks for a user agent that says who calls, and for few, small requests | **Yes.** Characters for some shows, and the numbers of a show at other services |
| Fan wikis at Fandom | See above | No |
| [TMDB](https://www.themoviedb.org/api-terms-of-use) | No use in connection with an application based on machine learning or AI | No |
| Anime Characters Database | Programs are allowed, data under ODbL, complete files to download | Not now. In a count on two shows it raised the names that are found from 315 to 320 of 363. It is the choice if somebody wants names without telling a service which show |
| AniList, AniDB | Optional under 0012, not tested. AniList's documentation forbids hoarding and use as data storage | Unchanged |

## Rules for the lookup

- **What is sent:** the public number of a show at a service such as TheTVDB or TMDB, which the library already reads. Wikidata translates it into the number at ANN.
  A number of TMDB is only a key in the question to Wikidata, and nothing is fetched from TMDB. **No title, file name, path, episode or subtitle.** The services also see the internet address, and the question says so.
- **No guess by title.** A show without a number, or with two answers, gets no names and is listed for the person.
- **When the library changes:** the one yes at setup also covers what is added later. Only what changed is asked for:

  | Change | Lookup |
  | --- | --- |
  | A new show or film | Once, for this one |
  | New episodes of a known show | Again for this show, if its last answer is at least a week old |
  | Files renamed, moved or replaced, and still the same show | None |
  | A show removed | None |

- **Pace:** one request at a time, at most one a second to each service. A refusal or a limit is waited out and never evaded.
- **Permission:** [`sharing.py`](../../captionarr/sharing.py) keeps one for each recipient. The one question at setup gives both. Taking one back stops the next request, and the names that are there stay until somebody deletes them.
- **Credit:** wherever names from ANN are shown, ANN is named with a link to the entry of the show.
- **Failure:** a lookup that fails changes no subtitle and stops no work. The names of the last answer stay.
- **Kept with each name:** the service, its entry and the time, so that a person sees where a spelling comes from.

## Risks and limits

- **ANN names no licence for its data.** This decision rests on its offer of the interface to programs. If ANN objects or changes its terms, the lookup there is removed.
- **Thin coverage of less popular shows.** Of the 6,666 entries at Wikidata with a number of ANN, 3,526 also have one of TheTVDB and 3,739 one of TMDB for
  series. Of 2,087 films with a number of ANN, 1,485 have one of TMDB and 1,682 one of IMDb (26 December 2026).
  The others get no names this way.
- ANN has characters only, and no places, groups or things. A name can be spelled differently from the dub. A personal spelling and an approved community entry stand above both.
- The test covers two well-known shows. It says nothing about others, or about films.

**Going back.** Turn the permission off, and nothing is asked any more. Names from a lookup carry their service, so they can be deleted by it.
