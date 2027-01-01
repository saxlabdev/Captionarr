# Captionarr plan

Reset by the owner on 29 December 2026. This page replaces the former plan, roadmap, quality and product pages. [Decisions](DECISIONS.md) gives the reasons, [results](benchmarks/README.md) the measurements and [Architecture](ARCHITECTURE.md) how it works today.

## Goal

A self-hoster gets subtitles for the English dub that read and feel like professional ones and match what is said. At most they check an unusual name once per show and fix an occasional line.

## Now: the subtitles

Everything else waits until Captionarr is better than DubTitlerr, its predecessor, also on episodes that no test has used.

| 54 used episodes, against the captions | Word error | Names right | Starts within 0.25 s | Ends within 0.25 s |
| --- | ---: | ---: | ---: | ---: |
| Before the reset | 6.87% | 87.8% | 71.6% | 61.8% |
| Now, with stored answers of the repair | 6.33% | **93.3%** | **79.3%** | **62.7%** |
| DubTitlerr, finished | **6.07%** | 90.5% | 77.5% | 60.3% |

"Before the reset" is without the AI repair and "Now" is with it.

On 26 episodes that no test had used, 22 of them from used shows:

| 26 new episodes | Word error | Names right | Starts within 0.25 s | Ends within 0.25 s |
| --- | ---: | ---: | ---: | ---: |
| Now, without the rule for songs | 5.60% | **92.9%** | **84.4%** | **71.4%** |
| Now, with it | **5.03%** | **92.9%** | **84.4%** | **71.4%** |
| DubTitlerr, finished | 5.41% | 92.4% | 82.8% | 69.4% |

**Done:** this check ([#292](https://github.com/saxlabdev/Captionarr/issues/292#issuecomment-8200574268)), the rule for songs ([#363](https://github.com/saxlabdev/Captionarr/pull/363)), and the test of one hearing instead of two, which did not pass ([#357](https://github.com/saxlabdev/Captionarr/issues/357)).

1. **Follow up the [four unused shows](https://github.com/saxlabdev/Captionarr/issues/292#issuecomment-8249779775).** At `ea84497`, the full run improved word error against captions from 7.49% to 6.63% and exact names from 62.31% to 85.66%. The scorer counted 46 extra names against 25, an increase of 21 against a limit of 20. Starts, ends and breaks fell by 0.60, 0.80 and 1.48 points against a limit of 0.5 each. The comparison changed several inputs together, so it cannot isolate which change caused each loss. Under [decisions 0016 and 0017](DECISIONS.md), automatic correction from lookup and the translation's choice between hearings are off pending the owner's decision. Personal spellings still work. The tables above describe earlier runs.
2. **Names:** which source helps most ([#337](https://github.com/saxlabdev/Captionarr/issues/337)). The [paired historical replay](GLOSSARY.md#what-the-43-episode-replay-tells-us) found 422 gains and 21 losses on 1,832 shared mentions. Of 92 remaining case-only errors there, 79 were case-only in both runs. Next, [register a case-only comparison](GLOSSARY.md#proposed-case-trial-for-independent-review) on frozen post-fallback output before testing earlier viewer choices. [#408](https://github.com/saxlabdev/Captionarr/issues/408) tracks the comparisons and decisions.

**One default, no options.** A step is always on or it is not built. A switch comes only after the default is good, and only for what leaves the computer or writes into the library.

## English dub audit

The [audit tracker](https://github.com/saxlabdev/Captionarr/issues/398) links the evidence and proposed checks. The order above still holds. A diagnostic can point to a line to replay. Only listening can tell whether the dub said it.

| Question | Where to check |
| --- | --- |
| Did a word go missing in recognition, repair or display? | [#383](https://github.com/saxlabdev/Captionarr/issues/383) and [#399](https://github.com/saxlabdev/Captionarr/issues/399) separate missed speech from words the filters removed. Check quiet openings and songs by ear. |
| Are the spelling and wording right for this show? | [#337](https://github.com/saxlabdev/Captionarr/issues/337) and [#384](https://github.com/saxlabdev/Captionarr/issues/384) cover terms and aliases. [#389](https://github.com/saxlabdev/Captionarr/issues/389) checks written style. Count names fixed and broken by show. |
| Can the viewer read each line in time? | [#396](https://github.com/saxlabdev/Captionarr/issues/396) locates fast or short dialogue. [#400](https://github.com/saxlabdev/Captionarr/issues/400) covers the separate decision to publish. [#401](https://github.com/saxlabdev/Captionarr/issues/401) checks timing, cuts and line breaks with the same words. |
| Can a viewer follow two speakers and fix the right occurrence? | [#402](https://github.com/saxlabdev/Captionarr/issues/402) collects the later playback and editing tests, including signs and lyrics in [#195](https://github.com/saxlabdev/Captionarr/issues/195). |
| Is there enough evidence to release? | [#403](https://github.com/saxlabdev/Captionarr/issues/403) collects the later listening, privacy, restore and performance checks. Keep results against captions separate from word error by ear. |

## Later, in this order

Nobody starts these without the owner. The numbers are the old task numbers, which the code still uses.

- **Install and library:** a simple install and update ([#128](https://github.com/saxlabdev/Captionarr/issues/128), C41), settings, diagnostics and storage (C46). Login, sharing, discovery, the first sample, the poster pages and the page of one show (C40, C42 to C45, C47) are built; the open checks of the pages and the login belong to C73.
- **On the screen:** signs and lyrics ([#195](https://github.com/saxlabdev/Captionarr/issues/195), C36, C37) and people who talk at once (C34).
- **Editor:** video with waveform (C50), drafts with undo (C51), corrections that survive a new layout (C52), hearing a part again (C53), comparing and restoring (C54), corrections for many episodes (C55), names on a phone (C56).
- **Automation:** order of jobs (C60), costs across retries (C61), Sonarr, Radarr and Scryer read-only (C62), what the player shows (C63), API and messages (C64), shared glossaries (C65, C66).
- **Release:** installs and upgrades (C70), backup and faults (C71), blind and unseen tests (C72), accessibility and privacy (C73), a pilot on copies (C74), rollback (C75) and the owner's approval (C76).

**After 1.0:** a speech model of our own, a community site, subtitles for the hard of hearing, AMD and Intel cards, several users, desktop programs and other kinds of video.

## What always holds

- **The dub decides the words.** Slang, swearing and meant stutters stay. A translation may help to choose between things that were heard, and never fills a gap.
- **The video is never changed.** Subtitles are ASS files beside it or in a folder of their own; SRT is an extra, and an embedded track goes into a new video only. Files of others are never overwritten.
- **Dialogue comes first on the screen.** At most two lines of 42 characters, 20 frames to 7 seconds, two frames between subtitles. More than 20 characters a second is counted as fast.
- **Order of spellings:** personal choice, approved community entry, the dub's own captions where several episodes agree, wiki or metadata, official translation, other translation, guess. A guess needs a person.
- **Episodes that already have captions of the dub are left out,** and the reason is shown.
- **An unknown folder or show is never started by itself.** Mixed folders are asked about once.
- **Edits are saved as drafts and published on purpose.** A new version never replaces an edit without asking.
- **Pages work on a phone and with a keyboard,** with visible focus, AA contrast and reduced motion.

## When a subtitle is held back

| What is found | What happens |
| --- | --- |
| Small doubts | It is published, and the doubtful places are listed |
| Much missing, repeated, invented or shifted | One bounded try to repair it, then it waits for a person |
| Broken file, wrong dub, unfinished work, conflicting edits | It is not published |
| Our own file is gone | The same bytes are put back, if they still fit |
| Somebody else changed the file | Nothing is touched, and both versions are kept |

If it is unclear whether a file arrived, what is there and the notes about it are kept until that is settled. A person may dismiss only warnings that are not critical.

Meanwhile the last good subtitle stays. If the cut of the video changed, it is kept apart and never counted as a delivery for the new one.

## Targets

| Measure | First target | Long term |
| --- | ---: | ---: |
| Word error by ear | ≤ 3% | ≤ 2% |
| Exact names | ≥ 98% | ≥ 99% |
| Sentence ends, F1 | ≥ 95% | ≥ 97% |
| Commas, F1 | ≥ 90% | same or better |
| Capitals on matched words | ≥ 98% | same or better |
| Changes of speaker shown apart | ≥ 95% | ≥ 98% |
| Layout rules kept | 100% | 100% |
| Starts within 0.25 s of the caption | ≥ 80% | not set |
| Ends within 0.25 s of the caption | ≥ 65% | not set |
| Breaks between subtitles, F1 | ≥ 89 | not set |
| Subtitles of one word | 5.5 to 7.5% | not set |
| Subtitles under 1 s | ≤ 4% | not set |

The owner approved the timing and break targets on 23 December 2026. They count on shows that were not used for tuning, by [caption agreement v1](benchmarks/caption-agreement-v1.md). **Never loosen a target because a test missed it.** They apply to the setup with the AI repair, by the owner's decision of 24 December 2026, and since [decision 0020](DECISIONS.md) that is the only one. Older results have no repair: say which setup a number has, and never pool the two. Word error by ear has not been measured yet. Word error against captions is another number, because captions have mistakes too, so always say which one is meant.

## How a change is tested

1. Write down the question, the limits and the episodes first, and get another agent to agree. Score once. **The owner approves the thresholds for a release, and how much worse something may get, before candidate testing.**
2. Take the captions of the dub away before anything is made from an episode. Only layout may learn from captions, and only from shows used for development.
3. Compare with today's version on the same episodes. Report every show, everything left out, and errors as missing, extra and wrong words.
4. A result on used shows decides whether something is worth building. Only unused episodes say how good it is, and only unused shows say that it holds elsewhere.
5. Use data before asking a person. A hands-on check takes a few minutes at most, and only if it changes a decision.

### Metric definitions

Word error is wrong, missing and extra words divided by the words of the reference, without case and punctuation. Punctuation and capitals are compared at matched words. A change of speaker counts where both sides were heard; false dashes are reported apart. Names need the exact spelling or a listed alias, and invented names are counted beside them.

## Before a release

The thresholds that the owner approved, reached on unseen shows, tests on real installs, faults and a restore, a blind comparison during playback, and the owner's approval. A pilot needs the owner's permission. It starts with fewer than 2% held back and no show worse on words or names, accounts for every episode, names those that cannot be scored, and stops if a file or record is damaged. A release gives no permission to touch a real library.
