# Decisions

What was decided, in short. Each number links to the full record with its options, risks and way back, as it was on 29 December 2026. The code names decisions by these numbers. **Where the short text leaves something out, the full record holds,** as with 0010 for the public API (C64).

**A new decision** is a dated entry here: what, why, the evidence, the alternatives, the risks and tradeoffs, who approved it and how to go back. Say which one it replaces. The strategy, protected choices and spending are the owner's.

| Number | Decision | What holds |
| --- | --- | --- |
| [0001](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0001-transition.md) | **A project of its own** | Clean install, no old state or settings. A part of DubTitlerr is taken over only with its origin, licence and a measured gain. DubTitlerr stays available until the owner decides after the first stable release. |
| [0002](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0002-revisions.md) | **Speech, edits, layout and files are kept apart** | A path does not say which dub was heard. Videos stay unchanged. Edits hang on words, not on text or line numbers, and an edit that finds no place goes to a person. |
| [0003](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0003-processing.md) | **One container** | One Python program with SQLite. Speech on another computer is possible. No other server is needed. |
| [0004](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0004-evidence.md) | **The sound is the authority** | A translation alone never proves a wording (on trial: 0023). Good output is published by itself, serious faults wait. Each kind of sharing has its own permission. |
| [0005](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0005-independent-review.md) | **Reviews by another kind of agent** | For publication, stored data and scoring. A person counts too. The reviewer posts the review and names the exact commit. |
| [0006](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0006-existing-captions.md) | **Episodes with captions of the dub are left out** | Judged by the words and never by the title. Matching captions inside the video are believed. A matching file beside it is asked about once, and so is every doubtful track. Titles that subtitle programs write do not count. A person can turn Captionarr on for a show or an episode. |
| [0007](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0007-identity-store.md) | **How a video is recognised** | By fingerprints of its packed streams, with the times of every 100th packet. Looking new costs a question or another hearing; it never reuses wrong words. SQLite with plain numbered steps, and a checked copy before each. |
| [0008](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0008-publication-atomicity.md) | **How a subtitle file is replaced** | Written beside its destination and put in place with one rename, never copied over it. A foreign or changed file is refused. After a crash the disk decides, and what is unclear stays untouched. |
| [0009](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0009-presentation-priority.md) | **Dialogue never moves for signs or lyrics** | These move first, are then shortened, and are left out only as a last resort, which is counted. They change as a whole and never blink. |
| [0010](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0010-web-ui-threat-model.md) | **What the pages have to withstand** | A login on every address except the first setup, which needs a code. `Host` and `Origin` are checked, forwarded addresses never believed. Text is shown as text. Costly or destructive actions ask, have limits and are recorded first. No secret appears in a log, error or backup. |
| [0011](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0011-community-glossary-files.md) | **The file for shared glossaries** | JSON Lines with a manifest and SHA-256, `captionarr-glossary/1`. Entries keep their id, personal choices stay local and win, a broken file changes nothing. Licence of the shared glossary: CC BY-SA 4.0 (owner). **Not built; the full record is the contract for C65.** |
| [0012](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0012-glossary-data-sources.md) | **Where spellings may come from** | Shipped data: Wikidata and JMnedict only. AniDB and AniList are asked by each installation for itself, after a permission. No other catalogue is shipped or scraped. An episode under test never supplies its own spellings. |
| [0013](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0013-web-interface.md) | **FastAPI, Svelte 5 and TypeScript** | Node.js only to build. Changes arrive as server-sent events. FastAPI's telemetry is off in code. |
| [0014](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0014-administrator-access.md) | **One administrator with a password** | Opened from this computer or over HTTPS, not directly from the home network. Signed out after 7 days without use, 30 at most. Sensitive changes ask for the password again. Permissions and sessions are not in a backup. |
| [0015](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0015-name-lookup.md) | **Names from Wikidata and ANN** | Asked once, off until then. They get numbers and never a title, at most one request a second. The names stay on the installation, and ANN is credited. |
| [0016](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0016-name-correction-on.md) | **The lookup also corrects names** | No second switch. **The test on unused shows stays necessary before 1.0.** If it fails there, it goes off for everybody until the owner decides again. A name a person corrected or left out on the page of its show works without this permission (owner, 29 December 2026). |
| [0017](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0017-translation-decides.md) | **The translation chooses between two hearings** | Where both differ, the one closer to the translated line is taken (0023 would replace this). **The test on unused shows stays necessary before 1.0,** and if the rule fails there, it goes off for everybody until the owner decides again. |
| [0018](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0018-names-before-hearing.md) | **Names are looked up before hearing, and AniList is a source** | The list comes from the web alone. AniList has its own permission, and gets a title and year only where no number is known. More than one match is no answer. Its one test formally failed: four of five limits held, and one show missed the fifth by one name ([#177](https://github.com/saxlabdev/Captionarr/issues/177)). The owner keeps AniList, knowing this. |
| [0019](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0019-review-subagents.md) | **A review subagent counts, with an exception** | Started only to review, without the author's conversation. **It does not count for publication, stored data or scoring.** |
| [0020](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0020-repair-for-everybody.md) | **A language model repairs every line** | Always on. Without the OpenRouter key and its permission nothing is made, and the reason is shown. Limits: $0.05 an episode, $2 a day, $10 in 30 days. Only providers that say they keep nothing. Two exceptions to the [provider contract](PROVIDERS.md#the-repair-at-openrouter): no probe beforehand, and the ledger is made with the library. Another model needs its own test and the owner's yes. |
| [0021](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/decisions/0021-fandom-name-source.md) | **Fandom, for an installation with one user** | The host's terms forbid programs, and the owner takes that on for their own installation. Page names only, a permission of its own, never shipped or offered to others. Not measured yet. |

0001 to 0006, 0012 to 0021 and the licence in 0011 were accepted by the owner. 0007 to 0011 are engineering proposals that were merged after review.

## 29 December 2026 · Reset

By the owner. Subtitles come before everything else, and the plan, the records and the open issues were cut down.

- **Always on or not built.** No switches until the default is good.
- **Starts come from a word aligner.** The test missed one of six limits, because subtitle ends fell by 2.1 to 2.7 points in three shows. The owner accepted that for the gain in starts, 71.6% to 79.4%.
- **Text that nobody said is left out** by DubTitlerr's rules.

## 29 December 2026 · 0022 · Posters from the operator's own services

Asked for by the owner, as an exception to the reset above. The rules are an engineering proposal.

**Decision.** Posters and backdrops come from the operator's own Jellyfin, Sonarr and Radarr, in this order. The web process fetches them; a browser never talks to these services and never gets a key.

**Rules.**

- **Permission.** Each service is a share of its own on the page Access, off until allowed. It is looked up before every connection, which is a line in the record, and before every picture. Taking it back hides the pictures at once and forgets them.
- **Only reading.** Captionarr sends its key and asks for lists and pictures. It says nothing about the library.
- **Keys** are files named by a setting, as for speech and the repair. They go into a header and into no address or message. Plain `http` is refused outside the home network, link-local addresses always, and a redirect is not followed.
- **No guessing.** A picture needs the same public number, or the same title and year as the only one. A show without a year needs the number. TMDB and TVDB number films and series apart, so there the kind has to be the same too.
- **Pictures** are JPEG, PNG or WebP by their first bytes, with a largest size and a longest time. One that does not come is left out. Many of them at once can delay the others by some minutes. An SVG is refused, because it can hold a script.
- **Memory only.** Nothing is stored, so there is no migration, no backup and nothing to clean up.

**Not chosen.** TMDB directly: another service, another key, and it would learn what is in the library. Image files beside the videos: the web process has no media, by decision 0014. Links from the browser to the services: the key would be in the page.

**Going back.** Remove `captionarr/artwork.py` and its two addresses. The pages show a tile where a poster is missing.

## 29 December 2026 · 0016 · A corrected name works without the lookup permission

By the owner, while the names on the page of a show waited on it (#332).

**Decision.** A name that a person corrected or left out on the page of a show is used so, or left out, without the lookup permission. The permission still decides whether names come from Wikidata, ANN or AniList, and taking it back still ends the use of looked-up names for subtitles made from then on.

**Why.** Such a name sends nothing: it is typed into the installation and never looked up. 0016 decided what the lookup permission turns on; a person's own spelling is not a lookup.

**Risks and limits.** A spelling typed from memory can be wrong. The page marks a personal choice, and taking it back shows what the lookup found. An installation without personal choices behaves as before.

**Going back.** Take the answer back on the page of the show; the lookup permission alone governs looked-up names.

## 30 December 2026 · 0023 · The recogniser reads the translation of the moment first

Approved by the owner as a trial. It holds only if it wins on the 54 test episodes; until then nothing of it is in `next`.

**Decision.** Before each part is heard, the recogniser gets the lines that the subtitles for the Japanese audio have at that moment. A word in them that is nearly a known name gets its spelling first. The episode is heard once.

**Why.** Names and terms are in nearly every translated subtitle, and at the right moment. A list of names for the whole episode made the recogniser write names that nobody said.

**Rules.**

- **The sound still decides the words.** The recogniser writes what it hears, and no word is copied from the translation by a rule. This narrows 0004 and replaces the choice between two hearings of 0017.
- **Never captions of the dub.** Only a track whose words differ from the speech counts as a translation. Marked signs and lyrics are left out.
- **Without a translation** a video is heard without anything.
- **Speech on another computer** gets the lines too, and the permission on the page Access says so.

**Evidence.** [#364](https://github.com/saxlabdev/Captionarr/issues/364): three made-up episodes with computer voices under real music, 69 places with a name or term. Right were 15 without anything, 44 with the list of the episode and 57 with the lines. Word error was 10.2%, 11.6% and 4.6%. The names in these lines were spelled right. With 10 of 16 names misspelled there and then corrected by the rule (7 of the 10), it was 46 names and 5.6%. The translation was made up too, and real ones differ more from the dub.

**Risks.** The recogniser can write a word of the translation in place of the one that was said, most of all where music covers it. So words that only the translation has are counted in the test. A wrong spelling that is not corrected is copied, and so is a wrong correction. Hearing takes longer, because parts with different lines are not heard together.

**Not chosen.** The names of the episode as a list: on the 54 episodes it wrote 254 names that the captions do not have, against 154 with two hearings ([#357](https://github.com/saxlabdev/Captionarr/issues/357)). Only the names of the moment: worse in the trial. A second hearing with names: two hearings to choose from, and a rule for each case.

**Later.** Subtitles in other languages, Japanese ones and pictures, for videos without English text.

**Going back.** Leave out `lines` where the recogniser is made. What was heard without them is still in the store.
