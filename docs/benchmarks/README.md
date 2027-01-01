# Results

[Reading time between consecutive cues](reading-time.md) compares two offline timing changes on synthetic dialogue.
[Keeping phrases together](phrase-wrap.md) compares line breaks on invented dialogue.
[Where reading time runs out](capacity.md) tests alternative word groups.
[Cue boundaries, line wraps and width](wrap-score.md) separates two break scores and measures rendered width.
[Orphans, balance and auxiliary splits](wrap-quality.md) counts the shapes of two-row wraps on synthetic dialogue.

What was tested here, and what came out. Each link opens the full record as it was on 29 December 2026. How a test is made is in [the plan](../PLAN.md#how-a-change-is-tested). What DubTitlerr tested before is in [its own page](predecessor-results.md): read that first, so that nothing is tested twice.

Numbers compare with hidden captions of the dub unless a row says otherwise. No test was registered under [protocol v2](2026-12-23-v2.md) with approved limits, and no word error by ear exists.

## Tests on unused shows

[Four-show comparison and occurrence counts](unseen-2026/README.md) records the #292 and #403 results.

| Record | Question | Episodes | Outcome |
| --- | --- | --- | --- |
| [Starts from the sound](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-25-sound-starts.md) | Does skipping the quiet beginning of a word help on shows that had no part in it? | 8 drawn from 2 unused shows, 8 scored | Passes. Starts 46.39% to 78.27%, ends 66.73% to 74.24%, fast cards 4.76% to 6.02%. The default since 25 December 2026 by the owner's decision; the blind playback was stopped without a verdict |

## Tests on used shows

These decide whether an idea is worth building and prove nothing about new shows.

| Record | Question | Episodes | Outcome |
| --- | --- | --- | --- |
| [Start times](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-24-start-times.md) | Can the sound, or a fixed shift, correct early starts? | 56 from 11 tuned shows | Neither passes. Starts 46.40%, 69.00% and 71.13%, but too many more fast cards |
| [Whole shift](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-24-whole-shift.md) | Does it help to show every subtitle later, with its end? | 60 requested from 11 tuned shows, 56 scored, 3 not packaged, 1 held | Does not pass. Starts 46.40% to 65.56%, ends 53.27% to 51.26% |
| [Word aligner](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-24-word-aligner.md) | Does a second model that matches the words to the sound help? | 60 requested from 11 tuned shows, 56 scored, 3 not packaged, 1 held | Does not pass. Starts 46.40% to 78.26%, ends 53.27% to 61.19%, but one show loses 20.40 points of ends |
| [Second listen](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-25-second-listen.md) | Does hearing long gaps once more recover missed lines? | 60 requested from 11 tuned shows, 56 heard, 3 not packaged, 1 held; verdict on 54 with a translation | Does not pass. Word error 9.28% to 9.43% for all gaps and 9.27% for those with detected speech, and only 43% and 57% of the added words fit the captions |
| [Mark for review](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-25-review-mark.md) | Can detected speech and a translated line point a person to missed speech? | 32 drawn from 8 used shows, 32 scored | Does not pass. 23 of 41 marks right (56%), but the interval from 24% to 89% goes below the limit of 35%, and one show had only wrong marks |
| [Longer stay](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-25-longer-stay.md) | Should a subtitle stay 0.5 s after its last word instead of 0.3 s? | 93 episodes with stored words from 13 used shows, 93 scored | Does not pass. Ends 65.67% to 60.68%, 8 of 13 shows lose more than 2 points, and fast cards rise from 6.95% to 7.35%. The stay remains 0.3 s |
| [Scene ends](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-26-scene-ends.md) | Should a subtitle end at a scene change when its last word is over? | 93 episodes from 13 used shows, 9 left out for an offset; 52 looked at, 32 tested | Does not pass. Captions of the first six shows end at a cut 6.5 times as often as by chance, but on six others the rule helps four and harms two (ends 59.90% to 60.66%), and fast cards rise from 6.01% to 6.74% |
| [Scene starts](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-27-scene-starts.md) | Should a subtitle start at a scene change that is near? | The 52 and 32 episodes of scene ends, 32 tested | Does not pass. In five of the first six shows captions aim at cuts, in the six test shows together not more often than by chance where the rule looks. Moved starts at the caption's 20.76% to 14.17%, starts within 0.25 s 69.68% to 70.39% with one show losing 5.55 points |
| [Audio treatments](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-26-audio-treatments.md) | Does the all-channel downmix or one loudness gain give better subtitles? | 51 drawn from 13 used shows, 44 kept, 7 doubtful; 26 for the downmix (7 shows), 44 for loudness (12 shows) | Both rejected. Downmix word error 8.34% to 11.11% (+2.765, 1.186 to 4.691) and starts 79.82% to 65.14%; loudness 8.74% to 9.28% (+0.538, −0.146 to 1.221), failing the guard |
| [Speaker changes](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-26-speaker-changes.md) | Can the translation in the video tell where somebody else speaks? | 93 episodes from 13 used shows, 1 without a translation; 21 tell it often | No verdict, not scored: at most 46 subtitles would get two dashes, and 100 are needed. Today's layout already parts 96.7% of the told changes |
| [Invented phrases](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-27-invented-phrases.md) | Can stock phrases such as "Thank you." that nobody said be left out? | 91 episodes with stored words from 13 used shows, 91 counted | Passes with 2 seconds. 290 phrases left out, none of them in the captions; 35 of the 55 kept ones are. Too broad for the owner, who chose a rule for the beginning of an episode alone |
| [Names first](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-25-names-first.md) | Does the recogniser do better when it is given names before it listens? | 60 requested from 11 tuned shows, 3 not packaged, 1 held, 2 without a translation; verdict on 54 | Does not pass. Names right 63.5% to 87.6% with a list for the show and 89.3% with one for the episode, but invented names rise from 125 to 884 and 1,190 |
| [Name corrections](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-25-name-corrections.md) | Does it help to take only the corrections at names from a second hearing? | 38 requested from 2 used shows, 1 without a single track of dub captions; verdict on 37 | Passes in both shows. Names right 35.9% to 85.7% and 69.7% to 85.9%, invented names from 7 to 9 and 16 to 21. May be built, off by default |
| [Name sources](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-26-name-sources.md) | Does name correction still help with names from ANN and Wikidata? | The 37 episodes of name corrections, from 2 used shows, 37 scored; 8 of them heard after an interim result | Passes in both shows. Names right 35.9% to 79.0% and 69.7% to 82.1%, invented names 7 to 8 and 16 to 17, word error −0.56 and −0.25 points. Supports only a proposal to the owner; off by default |
| [Names on eleven shows](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-28-names-eleven-shows.md) | Does name correction help on eleven other shows, with the names the product finds by itself? | The 54 episodes of #187 from 11 used shows, 54 scored | Passes. Names right 63.5% to 77.5%, 364 fixed and 2 broken, invented names 125 to 136, 10 of 11 shows gain. Name correction stays off by default |
| [Translation rule](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-28-translation-rule.md) | Can the translated lines decide where two hearings differ, without a model? | The 54 episodes of #187 from 11 used shows, 54 scored | Passes. Word errors 11,250 to 10,955 (−0.23 points), 241 places right and 53 wrong, invented names 136 to 148, 10 of 11 shows gain. On with name correction by the owner's decision |
| [Hearing in parts](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-hear-in-parts.md) | Does it help to hear parts that end at pauses, instead of windows that end anywhere? | The 54 episodes of #187 from 11 used shows, 54 scored | Passes. Word error 8.70% to 7.00%, extra words 3.48% to 1.77%, sentence ends 78.8 to 84.0, names right 80.4% to 82.8%, but lower in two shows. New work is heard this way since 29 December 2026 |
| [Near names](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-near-names.md) | Can a nearly right name be corrected without another hearing? | The 54 episodes of #187 from 11 used shows, 54 scored | Passes. Names right 82.8% to 84.6%, 50 places better and 2 worse, word error 7.00% to 6.96%, no show worse. No independent agreement before the run. On with name correction |
| [Same sound](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-same-sound.md) | Can a name be corrected that was heard as a word with the same sound? | The 54 episodes of #187 from 11 used shows, 54 scored | Passes. Names right 84.6% to 85.0%, 10 places better and none worse, in 4 of 11 shows. No independent agreement before the run. On with name correction |
| [Songs heard as speech](https://github.com/saxlabdev/Captionarr/issues/292#issuecomment-8200574268) | May a passage go where the translation is silent for 20 seconds and the recogniser was unsure? | 26 new episodes, 22 of them from used shows. Found on the 54 of #187 | Yes. Word error 5.60% to 5.03%, extra words 1.60 to 1.05, missing words 2.31 to 2.38, no show worse. All four limits held. DubTitlerr has 5.41% there. Nobody has listened to what goes |
| [Text nobody said](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-unsaid.md) | Do DubTitlerr's rules for text that nobody said help here? | The 54 episodes of #187 from 11 used shows, 54 scored | Yes. Word error 6.84% to 6.62%, most of it in one show, and no show worse. No limits were fixed beforehand. Always on |
| [Line repair](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-line-repair.md) | Does a language model that corrects every line help? | The 37 episodes of 2 used shows and the 54 of 11, all scored | Yes, and all limits were met. Word error 6.62% to 6.33% and names right 87.8% to 93.3% on the 54. Always on, by [decision 0020](../DECISIONS.md) |
| [Starts from the word aligner](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-word-aligner.md) | Does the word aligner help if only the starts come from it? | The 54 episodes of #187 from 11 used shows, 54 scored | Misses one of six limits: ends of three shows fall by 2.1 to 2.7 points. Starts 71.6% to 79.4%. The owner accepted the miss. Always on |
| [One hearing](https://github.com/saxlabdev/Captionarr/issues/357#issuecomment-8205085703) | Is one hearing enough, now that every line is repaired? | The 54 episodes of #187 from 11 used shows, 54 scored | None of three versions passes. One hearing with names: names right 93.3% to 93.8%, but invented names 154 to 254. One without: names 91.8%. DubTitlerr's hearing: word error 6.33% to 6.15%, but invented names 338 and starts 79.3% to 77.6%. Both hearings stay |
| [Translated lines per part](https://github.com/saxlabdev/Captionarr/issues/364#issuecomment-8208952228) | Does giving each part of the hearing the translated lines of that moment help? | The 54 episodes of #187 from 11 used shows, 54 scored | Fails four of the seven limits. Word error 5.86% to 5.94%, names right 92.87% to 93.14%, sentence ends 83.99 to 82.94, two shows worse on words. Both hearings stay; the branch is dropped |
| [A translation beside the video](https://github.com/saxlabdev/Captionarr/issues/369#issuecomment-8211081256) | May an English subtitle file beside the video be its translation? | The 54 episodes of #187 from 11 used shows, and the 71 videos counted on #367 | All six limits hold: names right 70.64% to 92.87%, word error 7.27% to 5.86%. Seven of 59 used files belonged to another episode; #370 adds a check for that |
| [Words without a voice](https://github.com/saxlabdev/Captionarr/issues/373#issuecomment-8224808397) | May a word go that has no English voice behind it, told by the Japanese sound? | The 54 episodes of #187 from 11 used shows, 54 scored, with the repair | Misses one of six limits: one show is 0.76 points worse on words, where 0.5 was allowed, very likely by songs with English words. Word error 5.86% to 5.55%, extra words 1.00% to 0.56%, missing words 2.89% to 3.05%, names 92.87% to 92.91%. **The owner accepted the miss on 30 December 2026.** Built |
| [Sentences the translation has in one line](https://github.com/saxlabdev/Captionarr/issues/394) | Do subtitles come closer to Netflix's captions of a dub if the translation says which sentences share one, and a text stays on one line up to 42 letters? | The 54 episodes of #187 and the 26 of #292, from 12 shows, 80 scored, with the repair and without the voice rule. The numbers of the rule were chosen on the same episodes | On the 16 with Netflix captions two or more sentences share 5.4% → 15.3% of the subtitles (captions 18.6%), the time on screen is 1.84 → 2.10 s (2.15 s), and breaks are 85.38 → 86.22. On the other 64 breaks fall 85.69 → 83.90, ends 62.43 → 61.73. Built, because the owner wants Netflix's structure |

## First measurement, without a verdict

| Record | What | Episodes | Word error |
| --- | --- | --- | --- |
| [First complete build](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-24-first-build.md) | Captionarr `a1c085b` beside stored DubTitlerr results | 60 requested from 11 tuned shows, 56 scored, 3 not packaged, 1 held | 9.44% and 6.10% |

## Reading done

What others found or shipped: [papers and tools](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-24-external-reading.md), [second pass](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-24-second-pass.md), [outside research](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/outside-research.md), [checked sources](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/primary-source-review.md), and DubTitlerr upstream [0.5.0](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-25-upstream-0-5-0.md) and [0.5.1 to 0.5.4](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-upstream-0-5-1-to-0-5-4.md).

## Prepare an episode without its hidden captions

```sh
ffprobe -v error -show_entries stream=index,codec_type:stream_tags=language,title -of csv=p=0 EPISODE
python3 tools/package_inputs.py EPISODE --audio 2 --translation 3 --reference 4 --input NEW_DIR --withheld OTHER_NEW_DIR
```

The first command lists the streams, the second makes the copy. Give the system under test the `--input` folder only. Leave `--translation` away for the audio-only condition. The scorer opens the other folder after the run, with `reference_for` in [the tool](../../tools/package_inputs.py), which refuses a reference of another episode.

Only the streams you name go in. The translation is written anew from its times, words, line breaks and positions. Notes, comments, effects and header are lost, and style names become `style-1`, `style-2` and so on, so the tested system cannot use a style called "Signs". Add `--speakers` to keep speaker names. The manifest says whether they were kept, so compare only runs made the same way.

**Do not trust a title:** dub captions are sometimes titled just "English". The tool compares the wording and refuses a translation that repeats the reference, wholly or slightly changed. It can still miss a few copied lines among many others, or lines of one or two words with a word added. The withheld `record.json` says how close each translation came. Captions inside the picture stream are refused too, but captions burned into the image are not noticed. Keep both folders private, as they hold real subtitle text.

## Score a finished subtitle

```sh
python3 tools/score_captions.py score FINISHED.ass --input DIR --withheld DIR --names NAMES.json --fps 23.976 > one.json
python3 tools/score_captions.py pool one.json two.json
python3 tools/score_captions.py names BASELINE.ass CANDIDATE.ass --input DIR --withheld DIR --names NAMES.json > names-one.json
python3 tools/score_captions.py pool-names --cohort COHORT.json --max-show-loss 1 names-one.json names-two.json
```

[The scorer](../../tools/score_captions.py) implements the [scorer contract](2026-12-23-v2.md#scorer-contract) and [caption agreement v1](caption-agreement-v1.md). It opens the hidden reference only if it belongs to that input and is unchanged. Reports hold counts, times and digests, and no subtitle text. `pool` adds counts, so call it once for each show and once for all. It gives no intervals and no verdict.

- **Styles.** If a file uses several styles, name the dialogue ones with `--style` for the subtitle and `--reference-style` for the reference. The scorer refuses to guess which style holds signs.
- **Left out.** The subtitle's own marks decide what is a song, a sound description or a speaker label, and none of those are scored. So `left_out` counts these words by reason, for both files. **If the candidate leaves out more words than the baseline, look at them before trusting a lower word error.**
- **Names.** `{"Orrin": ["Orin"]}` lists each name with its other accepted spellings. Without the list, names are unknown. `outside_list` counts other capitalized words in the middle of a sentence.
- **Names of two arms.** `names` counts what a candidate fixed, broke and invented against a baseline, by the rules of [name lens v1](name-lens-v1.md). It handles one episode and writes counts only. `pool-names` joins the episodes of a study, with intervals, a decision for each show against the registered limit, and `passes`. Its cohort file lists **every** episode of the study as `{"input_sha256": {"franchise": "f1", "show": "s1", "source": "e1"}}`; all dubs of one video share a source. All episodes of a show need the same list of names. Two reports on the same reference are refused. The report numbers the shows in the order of their IDs and prints none of the IDs.
- **Speech.** `--speech` takes `[[start_ms, end_ms, "text"]]`, written down by ear. Without it, timing against speech is unknown. Only the edges of an interval have a known time, so a card that begins inside one is not measured.
- **Punctuation and capitals** are compared at words that match, not at wrong ones.
- **Timing** always comes with `starts_left_out` and `ends_left_out` for both files. Read them together, because a short subtitle can be well timed and still miss most cards.
- **Speaker changes** come from the reference's dashes, or from speaker names on neighbouring cards. Where it has neither, a dash of the candidate is not judged.
- **Not measured here:** playback preference, interventions, runtime and spend.

## Other tools

- [`study_names.py`](../../tools/study_names.py), [`study_terms.py`](../../tools/study_terms.py) and [`study_signs.py`](../../tools/study_signs.py) hold the rules of single tests. [How to use them](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/README.md#the-test-of-names-before-listening).
- [`study_missing.py`](../../tools/study_missing.py) counts why words of the captions are missing from finished subtitles: heard and lost later, beside other wording, two people at once and more.
- [Run accounting v1](run-v1.md) compares what was asked for with what was made, on a [made-up run](examples/run-v1.json).
- [Two DubTitlerr versions on made-up episodes](predecessor-replay.md) show a known fault and its safe result.

[Reading time with fixed groups](comfort.md) compares two timing passes.

## Registered examples

Made-up, to test the tools only.

- [Synthetic example v2](examples/synthetic-v2.json) · `synthetic-002` · SHA-256 `6cbae758233db417e284ddc98eaf276c355265ddd3575cd7f10f2cbfec6a355a`
- [Synthetic example v1](examples/synthetic-v1.json) · `synthetic-001` · SHA-256 `061178da4041975736df2f5531c20412ad63b39aa82b0d4c3e0d300b5c1e74ec`

[Caption agreement v1](caption-agreement-v1.md) and [name lens v1](name-lens-v1.md) say how timing, breaks and names are counted.

[Watch and measure a synthetic cut](playback.md) across seven frame rates.
