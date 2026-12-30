# Architecture

How Captionarr works today, and the rules that a change has to keep. Each module in [`captionarr/`](../captionarr) begins with what it does and what it never does, so this page holds only what goes across modules.

It replaces a longer page and the page about the planner. **Where this short text leaves something out, [the full text](https://github.com/saxlabdev/Captionarr/blob/463bde9f37f957221b6a221a87e8db8daa52f0ba/docs/ARCHITECTURE.md) and [that of the planner](https://github.com/saxlabdev/Captionarr/blob/463bde9f37f957221b6a221a87e8db8daa52f0ba/docs/PLANNER.md) of 29 December 2026 hold,** until the code or a [decision](DECISIONS.md) says otherwise.

## The parts

One Python program with SQLite manages a local library, by [decision 0003](DECISIONS.md). A second process serves the web pages. Speech can run on another computer of the same operator. The state folder has to be on a local disk; videos and subtitles may be on a network share.

```mermaid
flowchart TD
  A["Find the video"] --> B{"Which dub, and has it captions?"}
  B -->|Unclear| C["Ask a person"]
  B -->|No captions| D{"What is the least work?"}
  D -->|New sound| E["Hear, with a second model for the starts"]
  D -->|Words are there| G["Lay out"]
  E --> F["Correct names, then repair the lines"]
  F --> G
  G --> H{"Check"}
  H -->|Not in order| C
  H -->|In order| I["Publish and read back"]
  D -->|Only the file is missing| I
```

| Step | Modules |
| --- | --- |
| Find and name videos | `library`, `naming`, `folders`, `observe` |
| Choose the dub, and look for captions of it | `selection`, `sound`, `captions` |
| Decide what to do | `planner`, `exports`, `jobs` |
| Hear | `speech`, `whisper`, `align`, `remote`, `ear`, `recognition` |
| Names | `lookup`, `glossary`, `names`, `shownames`, `second` |
| Leave out words without a voice | `voice` |
| Settle doubts and repair lines | `repair`, `rewrite` |
| Lay out and check | `render`, `breaks`, `signs`, `formats`, `validation` |
| Publish | `publish`, `embed` |
| Keep | `store`, `migrations`, `backup`, `record` |
| Pages and permissions | `web`, `views`, `answers`, `work`, `reasons`, `artwork`, `access`, `sharing`, `online` |

[`tools/demonstrate_episode.py`](../tools/demonstrate_episode.py) joins the steps for one episode. [`make_subtitles.py`](../tools/make_subtitles.py) does that for a few videos and [`run_library.py`](../tools/run_library.py) for a whole library. Every step prints numbers and fixed words, never a title, path or text.

## What is kept

| Record | What it is | What makes a new one |
| --- | --- | --- |
| `item` | The episode or film a person means | Nothing about a file |
| `cut` | One picture, by a fingerprint of its packets and their times | Another cut, or the picture encoded again |
| `recording` | One audio stream, by a fingerprint of its packets | Another mix or dub, or the sound encoded again |
| `source` | One cut with its audio streams, their order, languages, offsets and times | Any of these |
| `run`, `piece`, `transcript`, `word` | What the recogniser was given, and what it heard | Hearing again, even with the same result |
| `decision` | One question about a doubtful place or a line, and its answer | Another question |
| `delivery`, `export_copy` | What was put where, and its bytes | Every publication |

- **A path is only where a source was last seen.** A renamed video keeps its item. A known picture always decides over the path. A file that is still being copied is recorded nowhere.
- **Two recordings are `same`, `other` or `unknown`.** Unknown means ask, never reuse. A verdict can be taken back.
- **What was heard never changes.** The database refuses to change or delete it. A correction points to a range of words, and every range keeps its heard words and times.
- **An unknown input means no identity,** and such a run matches nothing. The identity of a hearing covers the sound, the models, their files, the names that were sent and all settings.
- **Texts stay private.** Errors and printed objects never hold words, names or prompts.

## Finding videos

- **Reading a library changes nothing in it,** and starts no work without an answer of a person: one sample, all, or stop.
- **Mixed folders:** only a genre or tag in a `.nfo` file says that a show is anime. Another genre leaves it out. Animation, or no information, is one question for the show.
- **A folder that is missing, empty or unreadable changes nothing.** Its items stay.
- **Answers:** the newest counts, and one for an episode wins over that of its show. An answer about a name is for exactly one file, and one about the sound for the videos of a show whose files say the same about every stream.
- **States:** `ready`, `waiting`, `skipped`, `asks` and `held`, each with a reason. `library.files` works them out, and `reasons` explains them on the page.

**Which sound.** Commentary, audio description and other languages are left out by their marks, titles and tags. The default mark and the order never decide. Two English streams are compared by their sound: from 0.80 alike they are the same dub, and anything lower stays a question.

**Captions that are there** ([decision 0006](DECISIONS.md)) are judged by their words. `captions` compares 12 windows of 30 seconds with what was heard. From 0.80 alike they are captions of this dub, up to 0.74 they are not, and everything between is a question.

## Planning one episode

`planner.plan` is a table over plain values, and `planner.explain` fills it in from the store. Both only read. They name the first piece of work, its reason, what a viewer has now and what kind of cost it has. After each step the caller asks again. [The tests](../tests/test_planner_contract.py) hold every row.

Which rule wins, from the top:

1. **An interrupted publication** is settled before anything new.
2. **A video still being copied waits.** One without an English dub or without sound is held. If the dub, the history or the destination cannot be verified, or there is a newer generation, that is settled first. A destination that is not ours or was changed by others is held, also if the video changed.
3. **New sound, another dub or an explicit fresh request** needs hearing. Finished work that was not delivered yet is used, except by a fresh request.
4. **A new model or setting never starts a hearing by itself.** The stored words stay, with the note `recognition_update_available`.
5. **A lost cache is no reset.** A verified file stays current.
6. **A missing file of ours is put back** from the saved bytes if cut, dub, words, corrections and layout still fit.
7. **Otherwise the first stage that changed** is done again: words, then correction, then layout. If the stored words that it needs are gone, the episode is heard again.

After each step the caller names the new transcript or correction in `desired`. Without that the plan would keep the old file. A plan gives no permission to spend, and is no evidence for a score.

A picture that was encoded again is the same source. So is another mix of the same dub, if its start is within 0.1 seconds and its end within 1 second.

## Hearing

- **Pieces of at most five minutes,** cut at a quiet moment and stored one by one, so an interrupted hearing goes on at the first missing piece. Gaps in the sound become silence. In surround only the centre is heard.
- **Every piece is heard for itself** by a freshly loaded model with the same seed, in parts of at most 29.9 seconds that end in a pause. So it does not matter whether a run was interrupted.
- **A part that repeats itself is heard once more.** So is a place where a voice was found for 3 seconds without words.
- **Starts come from a second model,** which matches letters to the sound. Ends stay as heard: [taking them from it](benchmarks/README.md) was worse.
- **Models are local folders.** `run_library` fetches a missing one of the catalogue before it hears, checked by size and SHA-256, and never replaces one that is there. Nothing is downloaded while hearing, and changed model files stop the run.
- **Nothing changes in silence.** A missing graphics card is an error, and the processor hears only if it is chosen.
- **On another computer** the same steps run through `ear` and `remote`. Questions and answers are signed, and the key is never sent. If the service is away, the work waits and never moves to this computer.

An episode is heard twice where a name lookup is allowed and its translation has some of the names. **Both hearings are needed:** a [test of one hearing](https://github.com/saxlabdev/Captionarr/issues/357) either lost names or wrote them where nobody said them.

## Corrections

They run in this order, and each one works on the result of the one before. The heard words themselves stay stored unchanged. Before step 3, words that only music or a song stands behind are left out, if the video has a Japanese sound (see [Layout](#layout)):

1. **Names** come from Wikidata, ANN, AniList and, if it is allowed, the show's fan wiki at Fandom (`lookup`, `fandom`). They are there before anything is heard. `glossary` decides which spelling holds, in the order of the [plan](PLAN.md#what-always-holds). `names.hint` picks those that the episode's translation has.
2. **The second hearing** is given these names. `second` takes a name from it in place of one heard word. Other places where the two differ, up to four heard words, are decided by the translated lines of the moment ([decision 0017](DECISIONS.md)): the hearing that shares more telling words with them wins. If neither does, the second one wins if two or more words were heard and the two are clearly different. There, a given name that the lines do not have is refused, but without any line at that moment this is not checked. A place with a name that is not taken stays as heard and is listed for review. A name that both hearings nearly have is corrected if the translated line has it.
3. **The repair** ([decision 0020](DECISIONS.md)) sends every line to a language model, ten at a time, with the translation beside each. A line is taken if it is 0.6 to 1.5 times as long. A broken answer changes nothing.

What always holds:

- **A translation gives no words to the steps 1 and 2.** It only chooses between things that were heard, and tells which names are in the episode.
- **A person's choice about a name comes first.** On the page of a show one corrects a name that was found, or leaves it out (`shownames`); it is a choice of `glossary` for that show, and a correction holds without any permission because it sends nothing. Spellings that differ only in capitals, in the apostrophe or in the form of an accent are one name and share a choice. A name that is left out can still be sent as a part of a longer one that is not.
- **The translation is a text track inside the video.** An English file beside it is used only if none of those is the translation of this episode. That is a text that says about as much as the dub (0.6 of its words) in other words, whatever its times are, and has the words that both share at the same moments. So captions of the dub for another cut, files with only signs, files of another episode and files that are some seconds off are left out, and so is what a subtitle program wrote or what is named for signs, songs or a dub. Signs and lyrics are taken from inside only. For other episodes of the show, which tell only what an ordinary word is, a file counts by its name and language.
- **Dub captions of an episode under test** never reach any of these steps.
- **The model sees the translation only to confirm** a name or a garbled word, and is told never to copy it.
- **A failed second hearing or repair stops the output.** Nothing is published as if it had been tried. Only lines whose answer was lost twice stay as heard. What was heard is kept, and a subtitle that is there stays.
- **Each paid request is written down before it is sent.** The [provider contract](PROVIDERS.md) has the limits. A speech service needs word times or a registered aligner.

## Layout

`render.finished` turns the words into subtitles, and `validation` calls the same function to check them. It never changes stored words. In this order it leaves out:

- a word without an English voice (`voice`). The Japanese sound has the same music and effects, so what the two share is taken away. A word goes if less than 10% of its sound is left. It does nothing without a Japanese sound, or if more than a quarter of all words would go. Songs with English words go too, by the owner's decision ([#373](https://github.com/saxlabdev/Captionarr/issues/373)),
- a stock phrase such as "Thank you." before the first line,
- repeats of a phrase that comes ten times in a row or more,
- subtitles with Japanese script or with credits of a video site,
- a passage where the translation is silent for 20 seconds or more and the mean confidence is under 0.7. These are mostly songs. A translation with fewer than 50 lines counts as none.

**Where one subtitle ends** is chosen from the words, their times and the marks (`breaks`). At the end of a sentence the translation has a say as well: two sentences that it has in one line go together where they fit, and others stay apart ([#394](https://github.com/saxlabdev/Captionarr/issues/394)). A line with two dashes has two speakers and puts nothing together. None of its words are used. Without a translation, or with fewer than 50 lines, only the words count. A text that fits on one line of 42 characters stays on one.

The [results](benchmarks/README.md) say what each rule changed. `render.revision` names the layout and everything that changes it, so a new layout is made from stored words. Limits for lines and times are in the [plan](PLAN.md#what-always-holds).

**Signs and lyrics** are off until they were measured ([#195](https://github.com/saxlabdev/Captionarr/issues/195)). `signs` shows them as plain text at the top, from one translated track. Dialogue never moves for them ([decision 0009](DECISIONS.md)).

**SRT** has text and times only. A spoken line that looks like markup, such as `<i>`, may be taken for it by a player. **An embedded track** goes into a new video, never into the source: `embed` copies picture and sound without encoding them, opens the result again and compares it.

## Check and publication

`validation.check` makes the file again from the stored words and compares every byte. It holds a file with wrong bytes, with nothing left in it, or with words outside the sound. It cannot notice speech that the recogniser missed: **nothing assesses that yet** (C32).

`publish` is the only writer beside the videos:

1. It checks the generation of the job, who owns the destination and what is there. A file that is not ours, or that somebody changed, is refused.
2. It writes and checks the bytes beside the destination, after noting the old and the new digest.
3. It checks again, replaces the file with one rename, reads it back and notes the result.
4. After an interruption it compares the disk with both digests. What it cannot prove, it keeps and reports. It never takes a file for a success because it exists.

- **A late worker cannot replace a newer result,** because each job has a generation.
- **A subtitle renamed together with its video** still counts as ours, if its bytes are those of our last delivery for the same item, the old place is empty, and we delivered nothing newer at the new one.
- **No video is read while the database is locked.**
- **`remove_subtitles.py`** deletes only files whose bytes are still ours, and `show_leftovers.py` lists copies that nobody could prove.

## The pages

- **The web process has no media, hears nothing and writes no subtitle.** It keeps answers, and the worker acts on them.
- **An answer names what the person saw.** If that changed meanwhile, it is refused with `changed`. An old page can stop the work, but not start it.
- **Lists and changes:** the lists of jobs, episodes and places to review name their `last_event`, and `/api/v1/events?after=` goes on from there. The pages ask for the others again. `/api/v1/openapi.json` describes all addresses.
- **What never goes out:** paths, apart from the library folders and videos without a show, the words of an episode apart from places to review, keys, and the text of an error.
- **Nothing is loaded from another site.** [Posters](DECISIONS.md) pass through the web process and stay in memory.

**Access** ([decisions 0010 and 0014](DECISIONS.md)): there is one administrator. A new address needs a session unless it is in `OPEN` in `web.py`. A change also needs the page's `Origin` and key, and sensitive ones the password. It is written to `record.db` first.

**Going out:** `sharing` holds one permission for each recipient and purpose, and it is looked up before every connection. A test looks for connections in every module that should have none. A new service also needs [its rules](PROVIDERS.md).

## Backup and going back

- **`backup.snapshot`** copies the database, `record.db` and the assets, with a digest of each. Login, sessions, permissions and keys are not in it.
- **A restored copy is inactive** until `backup.activate`. **Stop the old installation first,** because from then on the copy may finish deliveries in the real library. It also has the last answer to "one sample, all, or stop": give `run_library.py --answer stop` before starting it if it should rest.
- **The database is copied before every upgrade.** An older version refuses a newer database, so going back needs that copy.

## Not built

The contracts for the order of jobs, quiet hours and playback (C60 and C63), assessing the speech (C32), the editor and storage limits are in the full text above. Nobody starts these [without the owner](PLAN.md#later-in-this-order).
