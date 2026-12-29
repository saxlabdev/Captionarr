# Architecture and implementation contracts

One self-contained application manages a local library. There are two images: `captionarr`, and `captionarr:gpu` with what an NVIDIA card needs. A remote speech server is optional. Speech and glossary data work without contacting a service, but [the repair of the lines](#the-repair-of-the-lines) needs one. Keep the coordinator and SQLite state on local persistent storage. A media share can hold videos and published outputs.

## Candidate stack

Evaluate Python, FastAPI, Pydantic, SQLite, Alembic, Svelte 5, TypeScript, FFmpeg, MKVToolNix, modular speech providers and server-sent events or WebSockets. Favor the simplest option meeting the tests. Record significant framework decisions, dependency costs and alternatives. No mandatory external database, broker or paid provider. Build a new visual system. Port individual components only with evidence.

## Ownership and sequence

```mermaid
flowchart TD
  A["Scan or webhook"] --> B{"Eligible and identified?"}
  B -->|Unclear| C["Explain or ask"]
  B -->|Yes| D{"Compare source and revisions"}
  D -->|Current| E["Verify installed export"]
  D -->|New audio| F["Transcribe and recover"]
  D -->|Reuse words| G["Apply edits and render"]
  F --> G
  E -->|Missing and restorable| H["Stage verified bytes"]
  E -->|External edit| C
  G --> I{"Validation passed?"}
  I -->|No| C
  I -->|Yes| H
  H --> J["Publish and verify"]
  J --> K["Refresh player and report"]
```

| Record | Stable meaning and invalidation |
| --- | --- |
| Library item | Work, episode and external IDs. A path is a locator. A rename may keep identity. |
| Source | Cut, performance, selected stream, offset, duration and fingerprints. A track index alone is insufficient. Incompatible audio invalidates recognition. |
| Transcript | Immutable word IDs scoped to one transcript, speech times, confidence, chunk boundaries, effective prompt, selected model, preprocessing and source identity. Keep raw evidence private. |
| Glossary snapshot | Revisions, source priority, selected entries and local overrides. A display-only spelling correction can replay text. A changed recognition hint requires a separate decoding decision. |
| Edit | Transcript ID, anchored word range, neighbor evidence, intent, scope, author, revision and predecessor. Block ambiguous transfers and retain a reviewable candidate. |
| Render | Input revisions, renderer version, cue-to-word map, display times, layout decisions, format and bytes or verified artifact reference. A layout change reuses speech. |
| Publication | Destination ownership, prior and intended digest, verified installed digest, generation, recovery marker and player visibility. Missing or altered files invalidate delivery status. |
| Job and cost | Requested action, stage, attempt, checkpoint, input revision, cancel state, reservation, settlement and evidence. A held budget cannot invalidate completed work. |

### What identifies an episode

[`captionarr/store.py`](../captionarr/store.py) keeps four things apart, because each changes on its own. The [decision and its alternatives](DECISIONS.md) are recorded.

| Record | What it is | What changes it |
| --- | --- | --- |
| `item` | The work and episode a person means, with external IDs | Nothing about a file |
| `cut` | One picture, by a fingerprint of its packets and when they play | Another cut, or the picture encoded again |
| `recording` | One audio stream, by a fingerprint of its packets | Another mix, another dub, or the sound encoded again |
| `source` | One cut with its audio streams, their order, languages, offsets and packet times | Any of these |

A path is only a dated sighting of a source. A renamed video keeps its item, and another video at a known path becomes a new source of the same item. A picture that is already known always decides over the path, and a caller that names another item for it gets a conflict. A file that is still being copied or cannot be read to its end is refused and recorded nowhere.

A **performance** is the group of recordings that verdicts call the same spoken dub. Comparing two recordings gives `same`, `other` or `unknown`. Without a verdict the answer is `unknown`, except that recordings whose files name different languages are `other`. Language tags are brought to one form first, and a tag nobody can read counts as none. `unknown` means ask, never reuse. A verdict that contradicts an earlier one is refused, and every verdict can be taken back.

Later records refer to a **recording**, never to a performance number, and ask for the performance when they compare. The planner's source is the cut and the performance of the chosen stream.

### Which videos of a library

[`captionarr/library.py`](../captionarr/library.py) finds the videos of the operator's folders and says for each why it is in or out. [`captionarr/naming.py`](../captionarr/naming.py) reads which episode or film a file is from its folders, its name and the `.nfo` file of the show. Neither changes anything in a media folder, and neither starts work. No page calls them yet. There are two commands, a preview of the names and one that reads the videos, both below.

- **Two steps:** `sweep` lists the folders, and `arrived` does the same for one file that somebody told about. `look` then reads one video to its end, with the steps below, and is repeated only if the file, its name or a subtitle beside it changed. `files` works out the state from what is noted, so an answer counts at once.
- **Mixed folders:** only the genre or tag in a `.nfo` file says that a show is anime. Another genre leaves it out. Animation, or no information, is one question for the show, and none of its videos is opened before the answer.
- **Waiting:** a file has to look the same for 60 seconds by our own clock. A copy that stopped halfway is then refused by `observe` and waits for the next change.
- **Time:** reading a video is stopped after two minutes and a second for every MiB, and it is then held as `too_slow`. The steps after the look have the same limit and the same word: decoding the sound, comparing two mixes, and building and checking an [embedded video](#optional-srt-and-an-embedded-video-c25). A network drive that stops answering altogether can still hold up the program, because the system does not let it go.
- **Gone:** a library folder that is missing, empty or unreadable changes nothing. The same goes for a folder within it that cannot be read. A drive that comes back with only a part of its files cannot be told from one where the others were deleted. Their items stay, and are found again by the picture.
- **Two English tracks** are compared by their [sound](#which-sound-gets-subtitles) first. Only what stays unclear is a question.
- **Renamed:** if a known picture has a new name and its old file is gone, the item takes the new name. If the old file is still there, its drive is away, or the new name already belongs to another item, it is a question.

| State | Reasons |
| --- | --- |
| `ready` | `no_captions`, `chosen` |
| `waiting` | `still_copying`, `not_read`, `incomplete_video` |
| `skipped` | `extra`, `not_anime`, `chosen`, `official_captions`, `no_audio`, `no_english_audio` |
| `asks` | `which_episode`, `which_show`, `is_it_anime`, `other_episode`, `two_videos`, and the questions about the sound and the captions |
| `held` | `unreadable`, `no_picture`, `too_slow`, and `failed`, which only `look_all` gives and nobody keeps |

An answer is `belongs`, `on` (also with official captions), `off` or `open`, which takes it back. The newest one counts. One for an episode wins over that of its show.

The names were tested only with made-up folders. [`tools/preview_library.py`](../tools/preview_library.py) shows what would be made of real ones before a video is opened:

```sh
python3 -B tools/preview_library.py --anime /media/anime --mixed /media/films --names preview.txt
```

It reads names, sizes and dates, and `.nfo` files only with `--nfo`. The printed counts hold no names, and a name that was not understood appears as a shape such as `a/a a 0.a`. The file from `--names` lists the shows and episodes as understood. It is private, and only its owner can read it.

[`tools/read_library.py`](../tools/read_library.py) then reads the videos and keeps what it finds in the state folder. It makes no subtitle:

```sh
python3 -B tools/read_library.py /config/state --model /models/large-v3-turbo --anime /media/anime --limit 20
```

- **One at a time, with `library.look_all`.** It can be stopped at any time and goes on with the next run. New files are waited for once, for a minute.
- **The model is needed** to compare English text with the dub. Without English text nothing is heard.
- **`--each 1` reads one video of every show,** to see what a library holds without hours of reading. Earlier runs count, and also a video that could not be read. One that was too slow is tried again only while its show has no other. It decides nothing about the other episodes.
- **`--again unreadable` reads the videos with that result once more,** for example after an update. Otherwise a video is read again only when it changes. Words that were heard are used again.
- **After each video** stands how much of every English text is what was heard. Captions of the dub reach 80 %.
- **`too_slow` is tried once more in every run,** after all others, because a busy drive may have been the reason. Everything else that is held waits until the file changes.
- **`failed`** is a video that could not be noted. Nothing is kept of it, so the next run tries again, and the others go on.
- **The state folder** must not lie in a library folder. That is checked against the folders that are named and those it knows. A new state folder inside a library folder that is not named cannot be noticed.
- The printed lines hold no names. `--names` writes them into a private file.

[`tools/answer_questions.py`](../tools/answer_questions.py) lists the questions of `library.questions`, one for each show, and takes the answers. It opens no video. **The list names the library, so it is private.**

```sh
python3 -B tools/answer_questions.py /config/state
python3 -B tools/answer_questions.py /config/state --make 12 14 --leave 3
```

- **`--make` gives the answer that says no more than it has to:** `on` if the captions are what is unclear, and `belongs` if the question is whether it is anime. `on` holds for the whole show, so also for its episodes with official captions. The list says so where it knows of some.
- **`--leave` is `off` and `--undo` is `open`.** All answers of a call are kept, or none.
- **Not answered here:** which sound to use, and which episode a video with an unclear name is, for which it points to the next two tools, and the same picture under two names.
- **`--show 12`** lists every episode of show 12 with what is known of it. The numbers for the answers are then those of its episodes, and an answer is for that episode alone. So one episode can get a subtitle although it, or the rest of the show, has official captions. One that was never read has no number yet. `--shows` gives the numbers of all shows.

[`tools/name_videos.py`](../tools/name_videos.py) lists the videos that ask `which_episode` or `which_show`, and takes what a person says they are. It is a command of its own because its numbers are those of videos, not of shows. **This list is private too.**

```sh
python3 -B tools/name_videos.py /config/state
python3 -B tools/name_videos.py /config/state --is 41 12 S01E05
python3 -B tools/name_videos.py /config/state --new 41 "Paper Boats (2019)" film --leave 42
```

- **An answer is for exactly one file:** its path, size and time of change, by which a sweep knows a file. Another video at that path, or this one at another, gets a new number and asks again. So does a file whose date alone changed.
- **`--is`** names a known show by its number, **`--new`** gives a title. A title with the same year that is known is that show, as with folders. `--leave` leaves the video out, `--undo` takes an answer back, and the newest counts. All answers of a call are kept, or none.
- **The answer stands in for the name and for nothing else.** The video is read like any other, and in a mixed folder the show is still asked about.
- **The picture is still checked.** One that is known as another episode asks `other_episode`. If two different videos are said to be one episode, and one of them only by an answer, the later one asks `two_videos` and is not noted. Two files whose names both say it are two versions, as before.
- **A wrong answer can be corrected after the video was read.** The episode is free again, unless another file had it before.
- **Limit:** the right answer after a wrong one can ask `other_episode` if an earlier file had one of the two episodes, or the file moved or got another date in between. Then only `--leave` helps.

[`tools/choose_sound.py`](../tools/choose_sound.py) lists the videos that ask `performance_unknown`, `audio_unclear` or `chosen_dub_missing` with their audio streams, and keeps the choice. **This list is private too.**

```sh
python3 -B tools/choose_sound.py /config/state
python3 -B tools/choose_sound.py /config/state --use 41 2
```

- **One answer is for the videos of a show whose files say the same** about every stream: language, channels, title and marks, in the same order. A video that comes later asks again. What the file says is kept with the video when it is read, only where a sound is asked for or chosen, so no video is opened for the list. One that was not read since it changed is counted.
- **The choice wins over every class,** also for a stream with the tag of another language. All answers of a call are kept, or none.
- **The video is read once more after it,** because its captions are judged by its sound. A reading that was under way does not count.
- **`--answered`** lists the choices and, with `--use`, changes one. A subtitle that is there stays until it is deleted or the file of the video changes. `remove_subtitles.py` deletes all that are beside their videos, not a single one.
- **`--undo 41`** takes a choice back, with a row in `choice_undone`. The videos are read once more and ask again, and an older choice never returns. The verdicts that only the choice made are taken back too, or two sounds would count as known dubs and nothing would ask. After a step back to an older version these episodes have no choice.
- **A sound that the episode was chosen or worked on for before** gets the verdict `other` against the new one if nothing was known. The planner would otherwise ask for ever whether the old words hold. It costs hearing the new sound, also if both are mixes of one dub.
- **Limit:** a choice belongs to the episode. Two files of one episode with different sounds cannot both have one, so the other asks `chosen_dub_missing`.

[`tools/make_subtitles.py`](../tools/make_subtitles.py) makes the subtitles of a few videos that are `ready`, with `no_captions` or because of an answer, by the same steps as the [episode demo](#one-episode-from-import-to-playback-c26):

```sh
python3 -B tools/make_subtitles.py /config/state /config/subtitles --model /models/large-v3-turbo --each 1 --limit 5
```

- **Into a folder of its own,** under the whole path of the video. The library folders are only read. Below a library folder it is refused.
- **`--beside`,** in place of that folder, puts each subtitle next to its video, as `<video>.eng.ass`. This is the only way in which this command writes into a library folder, so it is never the default. A folder that cannot be written to stops the run before anything is heard, and one that closes later stops it at that video. If another file has that name, the video is left out and counted; the file stays, also after an answer for the show.
- **`--signs`** also shows the [signs and lyrics](#signs-and-lyrics) of a translated track. A subtitle that is there already stays as it is, so give it another folder. Nothing is heard again for that.
- **Names** are corrected where the [lookup](#names-of-a-show-from-wikidata-ann-and-anilist) is allowed, by [decision 0016](DECISIONS.md). The translation then also decides [at other words that differ](#where-the-translation-decides). It asks for the shows of the run only. The translations of up to three other episodes of a show, each read once in a run, tell which names are [ordinary words too](#which-names-are-in-an-episode). If a service does not answer, the names of its last answer count, and the subtitle is made in any case. A failed second hearing stops that one video.
- **What is there already** is not made again, and counts for `--each`. A subtitle that was deleted comes back from the state folder. One that was renamed together with its video counts as there.
- **One that cannot be done** is named with its reason and does not stop the others. If the speech service is away, or another run is at work, the run ends.
- **After an interruption** the episode it was at is held for up to 15 minutes, as for every worker that disappears. What was heard stays.
- It starts nothing by itself and has no order of its own. The next command goes on by itself, and an order stays with C60.

[`tools/run_library.py`](../tools/run_library.py) stays running and does both, one video at a time, as far as a person said so (C44):

```sh
python3 -B tools/run_library.py /config/state /config/subtitles --model /models/large-v3-turbo
python3 -B tools/run_library.py /config/state --answer sample
```

- **The answers** are in `library_order`, a history like the answers for a show, and the newest counts ([`captionarr/orders.py`](../captionarr/orders.py)). Without one no video is swept, read or heard, and no subtitle written. A migration adds the empty table, so an update starts nothing. A restored backup has the answer of its time, so give `--answer stop` before starting it on one if it should rest.
- **`sample`** makes one subtitle, of a show with `--show`, and ends. The end is noted in `library_order_end` with the episode, so a restart makes no second one. After three failures it is given up. While videos are away or still being copied it waits.
- **`all`** goes on, also with videos that come later. **`stop`** is obeyed before the next video, not within one.
- **A video gets its subtitle as soon as it was read,** before the next one is read.
- **What fails** is left until the file changes, there is a new answer, or the program starts again. If the speech model itself breaks down, as with a full graphics card, the same video is tried again after a minute with the model loaded anew, three times in all.
- **Said before anything is heard:** a model that is not there, a speech service that is not allowed or away, and a folder that cannot be written to. It says each once and looks again every minute.
- **Only one runs for each library.** It holds a lock on the file `worker` in the state folder ([`captionarr/presence.py`](../captionarr/presence.py)), which the system releases when the program ends, also after a crash. The file holds one fixed word, such as `working` or `closed`, for the dashboard.
- **Ended in the middle of an episode,** also by `docker stop` or a crash, it goes on with it at the next start. It claims work under a name of its own, and the lock proves that no other one of it runs, so those claims need not run out first. The work of another program, such as `make_subtitles.py`, is waited for.
- **The container runs it** as its command. It makes an empty library when there is none, so that the web interface can start, and waits for a library folder. `read_library.py --only-add` names one too.
- **`--offer FOLDER`** or `CAPTIONARR_OFFER`, which is `/media` in the images, lets a page add this folder or one directly in it ([`captionarr/folders.py`](../captionarr/folders.py)). The worker notes them in the table `offered`: at the start, every minute while no folder is named, and while it works. Links, hidden folders and any that hold the state or the subtitles are left out.
- **A new library folder** has its videos counted once, without an answer. None is opened for that apart from `.nfo` files. If the whole library is empty, it looks again every minute. One that was deleted before a video was found in it is dropped again, unless the folder around it is away too. So one that is a drive itself has to be named again, if the drive goes away that early. The worker looks for this only while a folder is new, or while it works. This is needed because the page cannot see whether a folder is still there.
- **Before anyone asks for a sample** it looks for the model, or asks the speech service if that is allowed, and whether the folder for the subtitles can be written to. The dashboard shows what is missing. With `--beside` the folders are looked at only when their turn comes.
- **How long one video takes** is measured in the same file, on average, for looking at a video and for making its subtitle. The dashboard says how long the rest takes at most, as if every video not looked at yet got a subtitle. After a new graphics card or model it is wrong at first.

[`tools/remove_subtitles.py`](../tools/remove_subtitles.py) takes back what `--beside` put into the library folders. Without `--remove` it only counts:

```sh
python3 -B tools/remove_subtitles.py /config/state
python3 -B tools/remove_subtitles.py /config/state --remove
```

- **`publish.take_back`** deletes a subtitle only if its bytes are those of our last verified delivery there. The database is locked from that look to the deletion, so no other worker of Captionarr delivers in between. Another program could still write in that moment.
- **What stays:** a file that was edited or replaced, a symbolic link, one that cannot be read, one whose delivery has not come to its end, and every video. Each is counted with its reason.
- **A subtitle that was renamed together with its video** is not found and stays. It is counted as no longer where it was put.
- The delivery and what was heard are kept, so `make_subtitles.py --beside` puts the same bytes back without hearing the video again.

### Which sound gets subtitles

[`captionarr/selection.py`](../captionarr/selection.py) answers this for a recorded source. `observe(video)` reads the titles and marks of the audio streams together with their sound, and `select(store, source, seen)` returns the outputs or one question. If what was seen is not that source, because the file was replaced, it is refused. Otherwise the title of a commentary could land on the dub.

| Stream | Class |
| --- | --- |
| Marked as commentary, or titled so | `commentary` |
| Marked for the visually impaired, or titled as audio description | `descriptive` |
| English by its tag | `dub` |
| Another language by its tag | `other_language` |
| No readable language, a title that contradicts the tag, or a title that says there is no speech | `unclear` |

- The default mark and the order of the streams never decide. They are only shown.
- One performance is one output with every mix of it in the file. Distinct dubs get an output each: `.eng` for the one known first, `.dub-<number>.eng` for the others.
- Questions, each without outputs: `performance_unknown` with the pairs that need a verdict, `audio_unclear`, `chosen_dub_missing`, `no_english_audio` and `no_audio`. An unclear stream beside a dub is shown and does not stop the dub.
- A choice made with `Store.choose` wins over every class. If a later file does not carry that dub, or it is not known, that is a question and never another dub.
- Titles are read with every observation and identify nothing. They are stored only for a video whose sound is asked for or chosen, so that a person can choose without the file.

**Two mixes of one dub.** [`captionarr/sound.py`](../captionarr/sound.py) answers `performance_unknown` where the sound is clear. `settle(store, source, video, seen)` compares the levels in the band of voices over six minutes, in windows of ten seconds, at the shift of up to two seconds that fits best. Music is the same in every language, so the tenth of the windows that agree least decides.

| Pairs from real files | Compared | From 0.80 |
| --- | ---: | ---: |
| Two English streams | 74 | 53 |
| Another language and the English dub | 75, highest 0.71 | 0 |

- From 0.80 the two are kept as `same`, given by `sound`, with the value as evidence. Everything else stays a question. A low value never means `other`. No real example of two different English dubs was available to test.
- A pair that anybody ever answered is not compared, also if the answer was taken back. An answer that arrives while the sound is compared wins too: this is checked again in the transaction that writes the result.
- The file has to be the one that was observed (`Observation.state`), before and after listening.

### Episodes that already have captions

[`captionarr/captions.py`](../captionarr/captions.py) applies [decision 0006](DECISIONS.md). The caller recognizes speech of the selected dub in `windows(length)`. `inside(video)` and `beside(store, video)` read the text tracks, and `judge(heard, tracks, windows, choice)` answers `process`, `skip` or `ask` with a verdict for each track.

- **Tracks:** the subtitle streams and files that are English or do not say. Picture-based ones cannot be compared. Files that Captionarr published, by their bytes, and tracks with the mark of a generator never count.
- **Score of a window:** the smaller of two shares, heard words found in the track and words of the track that were heard. Only runs of at least 4 words count, within 3 seconds.
- **Score of a track:** the middle one of 12 windows of 30 seconds, so songs may spoil a few. From 0.80 it matches. Up to 0.74 is clearly different, but only if few of the heard words are in the track. If they are there and much of the shown text was not heard, the recognizer missed speech. That is a question, and so are values between the limits, fewer than 100 heard words in all, and speech in fewer than half of the windows.
- **Captions for another cut** have the right words at other times. They are a question, because they do not fit this video.
- **Origin of the limits:** 65 development episodes with 217 text tracks. [The measurement](https://github.com/saxlabdev/Captionarr/issues/69) is on the issue. Shows with other dubs still have to confirm them. On 44 other episodes, all originally English, [the first version](https://github.com/saxlabdev/Captionarr/pull/85) of the rule missed or doubted 8 of 44 official captions, and matched none of the captions of another episode. [The present one](https://github.com/saxlabdev/Captionarr/pull/87) still recognizes 36 and asks about the other 8.

Nothing is stored here. `library.choose` keeps the user's choice.

### What was asked and what was heard

[`captionarr/recognition.py`](../captionarr/recognition.py) writes a **run** before the recogniser is called and its **transcript** afterwards, whole or not at all. A run without a transcript never finished and is not offered for reuse. The database refuses to change, delete or extend these rows.

| Record | What it holds |
| --- | --- |
| `run` | The audio stream of one source, its offset, and the inputs as sent: engine, model and its revision, language, prompt, preprocessing and settings |
| `transcript` | One production of words. Running again makes another, even with identical words |
| `chunk` | Where the audio was cut, or not known |
| `word` | The text as heard, when it was spoken, confidence and chunk. Its number in the transcript is its ID |

- **Recognition identity:** a digest of the sound and every input. One unknown input means no identity, and such a run matches nothing. An empty prompt is known, a missing one is not.
- **Reuse** needs the same identity, the same recording and the same packet times. `Store.fits()` decides this for the words and for the [planner](PLANNER.md#on-the-store) alike. A new file name, a new language tag or a picture that was encoded again keeps the words. A gap or another offset does not.
- **Times** are stored as the recogniser gave them, from the start of the audio stream, and read from the start of the picture. Whoever decodes the audio must keep its gaps, or every time after a gap is wrong.
- **Private:** the prompt and the words stay in the database. Errors and printed objects never hold them.

### A speech pass that goes on where it stopped

[`captionarr/speech.py`](../captionarr/speech.py) decodes one stream, cuts it into pieces and gives them to a recogniser one by one. The recogniser is a small interface: samples in, words with times out.

| Step | Rule |
| --- | --- |
| Sound | 16 kHz, one channel, in a temporary folder. A gap becomes silence, and so do the samples that an encoder put in front and a decoder skips. The first sample is where the stream starts. Until December 2026 a stream that starts after the picture got up to two thirds of that delay too much silence in front. Its words are asked for again: from 15 ms on, `start` is part of the request. In surround only the centre is heard. A file that is not the observed one, or a sound that is not as long as its stream, is refused |
| Pieces | At most five minutes, cut at the quietest half second of the last minute. The same sound is always cut in the same way. Given windows must not overlap. One that is partly outside the sound is cut to it, and one without any sound is refused |
| Checkpoint | A `piece` row holds the words of one piece, its bounds and a digest of its samples. No words is an answer too. It is written before the next piece starts and never changes. Its `signals` column says how sure the recogniser was of each passage: the chance that nobody speaks, how repetitive the text is, the average token probability, and whether it had to try again. **Nothing acts on them yet.** They are not part of the identity, so older transcripts stay usable, with their signals unknown. `speech.passages_of` reads them. No signal does not mean a good one: faster-whisper leaves out a passage without text and says nothing about it. The `limits` column holds the limits at which the recogniser tried again or left a passage out, and who chose them. They are not part of the identity either, and `speech.limits_of` reads them. Older pieces have none. The `silence` column is not used any more. **Migration:** step 9 adds `signals`, step 10 `limits` and step 12 `silence`; going back drops them |
| Going on | The newest unfinished run with the same recognition identity continues at its first missing piece, if `Store.fits()` agrees and every kept piece has the bounds and samples of today. Otherwise a new run starts. An unknown input is never continued |
| Stopping | `go_on` is called before decoding, before each piece and before the end. If `jobs.renew()` raises there, nothing more is heard and no transcript is written. A piece that was being heard at that moment is still kept, because it is evidence and not a delivery |
| Finish | All pieces become one transcript in one transaction, with times from the start of the stream |

[`captionarr/whisper.py`](../captionarr/whisper.py) is the first recogniser: faster-whisper on this computer, as an optional install with [`requirements-speech.txt`](../requirements-speech.txt).

- **The model is a local folder** and nothing is ever downloaded. A missing file is named before anything is loaded. The revision is a digest of the names and bytes of its files, so the same model in another folder is the same model. Before and after every load the files are checked against the request. If they changed, the run stops before the piece is kept, and goes on when the same bytes are back.
- **The processor or graphics card, the way of calculating and the seed** are part of the request, because each can change the words. If the library would calculate in another way than asked, the run stops. **The processor only hears if it is chosen,** with `CAPTIONARR_DEVICE=cpu`: it is much slower, so a missing card is an error and never a silent change.
- **Every piece is heard for itself,** by a freshly loaded model with the same seed. A hard passage is decoded by chance, and that chance goes on inside a loaded model. With one model for all pieces, a run that went on differed by a few words from one that never stopped.
- **Where a word begins comes from a second model.** The recogniser often starts a word in the pause before it. [`captionarr/align.py`](../captionarr/align.py) matches the letters of the heard words to the sound with a small model, on the processor, and `Whisper` replaces each start before the words are kept. The ends stay as heard. A word without a letter keeps its heard start, and no word starts before the one before it. The model stands beside the speech model as `wav2vec2-base-960h`, and its digest is part of the request. A second hearing with names only corrects the first, so its starts stay as heard. [The test](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-word-aligner.md) missed one limit, which the owner accepted.
- **The model hears parts of at most 29.9 seconds that end in a pause.** Every second is heard: the detector that comes with the library only says where the pauses are. The parts are heard in batches (`BatchedInferencePipeline`), each for itself and without time marks. This lowered word error from 8.70% to 7.00% in [a test on eleven used shows](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-hear-in-parts.md). The library can time a word up to a second outside its part, so times are kept inside it.
- **A part that repeats itself, or a voice without words, is heard once more.** A part whose text compresses by more than 2.4 goes to the usual call, which can try more than once. Where the detector hears a voice for 3 seconds or more between two words, that place is heard again, and its words count if their mean probability is at least 0.6. A second hearing with names only corrects the first, so it looks for nothing lost. All these values are part of the request.
- **Names can be given to the recogniser,** for a second hearing only. `Whisper(names=...)` sends them before every part. There is room for 200 tokens, and the library would cut a longer list without a word. So names from the first one without room on are left out here, and the request holds what was sent. Sending them for the hearing that becomes the subtitle [did not pass](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-25-names-first.md): it corrects many names and invents others. Taking only the corrections at names from such a second hearing [passed on two shows](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-25-name-corrections.md). `captionarr/second.py` does that, [described below](#a-second-hearing-with-names).
- **Three limits of the library are not used in batches:** `log_prob_threshold`, `compression_ratio_threshold` and `no_speech_threshold`. So every piece records that none was used, although a part that is heard again by the usual call has the library's own, and older speech keeps those that were used then.

### How a doubtful place is settled

[`captionarr/repair.py`](../captionarr/repair.py) takes ranges of heard words with one or more things they could be instead, and lets a chooser pick one of them or keep what was heard. A chooser never writes text of its own. Afterwards [the lines are repaired](#the-repair-of-the-lines), and there a model does write.

| Part | Rule |
| --- | --- |
| Candidate | Comes from the glossary or from another hearing. A translation says what was meant and not what this dub says, so nothing can come from it |
| What the chooser sees | The heard words, the rest of their sentence up to 12 words on each side, the candidates of this place, the reason for the doubt, and at most two translated lines of the same moment |
| Answer | The place of one candidate, or keep. Anything else counts as keep and is stored as refused |
| No chooser, or one that is away | Everything stays as heard and the subtitle is still made. A chooser that was away is asked again next time |
| No candidate | No question. A stammer, a repeated word or informal spelling is never touched |
| Marks | Quotes, commas and full stops around the words stay |
| `decision` | One row for each question: everything that was shown, who chose, the result, the text and the explanation. It never changes. A chooser is not asked again once it chose or kept. If two workers ask at the same moment, the first stored choice or keep counts for both. A refused answer, or none, is asked again |

`repair.readings()` names the ranges that are to be read differently. The heard words and their times stay as they are, and every range still points to them. A word that was never heard cannot be repaired here. That needs a second listen.

### The repair of the lines

[`captionarr/rewrite.py`](../captionarr/rewrite.py) sends every line to a language model, after all other corrections, and takes what comes back. The instructions are from DubTitlerr, and the result was [measured](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-line-repair.md). It is [on for everybody](DECISIONS.md).

| Part | Rule |
| --- | --- |
| Question | Ten subtitle lines, the translation of the same moment beside each, and the names of the episode |
| Answer | Counts only as a whole: valid JSON with one line for each line. A line is taken if it is different, printable and 0.6 to 1.5 times as long. Otherwise it stays as heard |
| `decision` | One row for each changed line, with its first and last word, as for a doubtful place. The question holds `line` |
| Words and times | A word that stays keeps its time. A new one takes the time of the word in its place. Every heard word still belongs to a piece of text, and the lines are laid out again |
| `paid_request` | One row for each request, written before it is sent. See [what counts as paid](PROVIDERS.md#the-repair-at-openrouter) |
| Something is missing | `rewrite.Stopped` with a fixed word: no key, no permission, no credit, the limit, or no answer. No subtitle is made, what was heard is kept, and the dashboard shows the reason |

### A second hearing with names

[`captionarr/second.py`](../captionarr/second.py) compares the words with those of a second hearing that was given the names of the episode. `make_subtitles.py` does this where the lookup of names is allowed, by [decision 0016](DECISIONS.md). The rule comes from [a test on two shows](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-25-name-corrections.md), and with the names of the lookup it [passed on eleven others](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-28-names-eleven-shows.md).

| Part | Rule |
| --- | --- |
| Doubt | The second hearing has a sent name in place of one to four heard words, and is at most one word longer. Nothing is added where nothing was heard, and nothing is deleted |
| Already right | A name that the first hearing has too is no doubt, also behind a stammer: `O-Orrin` stays |
| Taken without a person | `second.Names` is a chooser without a model. It takes one word for one word, and pieces of a word count as one |
| Left open | Everything else stays as heard and is listed for review, because a name says nothing about the words beside it: `no Orange` must not become `yes Orrin` |
| Stored | Both hearings, each under its own request. The first one's words and times never change |

This is stricter than what was tested, where every such place was taken. On the 37 episodes of that test, counted afterwards by the captions, it takes 408 corrections that lower the word errors, 7 that change nothing and none that raise them. It leaves 58 open: 45, 11 and 2. The kept ones together still meet every limit of that test. It was written knowing those episodes, so this is a description and no new test.

A failed second hearing stops the output, so that a subtitle without the corrections is never published as if they had been tried. A subtitle that is there already is left alone.

#### Where the translation decides

Where the names came from a translation inside the video, `second.Translated` takes the place of `second.Names`, by [decision 0017](DECISIONS.md). It passed [a test on eleven used shows](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-28-translation-rule.md). One word for one word at a name is taken as before. All other places where the second hearing has up to four heard words differently are doubts too:

| Step | Rule |
| --- | --- |
| Lines | At most two of the same moment, from the one translated track with the most dialogue, the first of equals |
| Telling words | Every word outside a fixed list of common ones, without accents and a simple ending, each counted once |
| Choice | The hearing that alone shares more telling words with the lines. If neither does, the second one, if two or more words were heard and the two are less than 0.90 alike |
| Refused | A second hearing with a sent name that the lines do not have. It was told that name, so it is no evidence. Without any line at that moment this is not checked |
| Not taken | A place at a name stays open for review. Any other counts as answered |

The translation still gives no words. It only chooses between two hearings of this dub.

#### A name that both hearings nearly have

Where both hearings have the same wrong spelling, they do not differ and there is no doubt between them. `second.near` finds such words after the corrections above: one word with a capital that is at least 0.70 alike to exactly one part of the sent names, or sounds the same as exactly one. `second.Spelled` takes the name if a translated line of the moment has it and does not have the heard word. The spelling is the sent one. Everything else stays as heard and is not listed for review. Both passed a test on eleven used shows: [spelling](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-near-names.md) and [sound](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-same-sound.md).

### Which spelling of a name holds

[`captionarr/glossary.py`](../captionarr/glossary.py) answers this for one episode, from spellings and personal choices that are given to it. It keeps the personal choices and changes no dialogue. The rules are those of the [plan](PLAN.md#what-always-holds) and of decisions [0011](DECISIONS.md) and [0012](DECISIONS.md).

| Part | Rule |
| --- | --- |
| Order | The class of the source decides, and within a class the narrower scope: a season before its show, a show before its franchise. A scope that names something the episode does not is left out, and nothing unknown is guessed |
| Personal choice | Wins at every scope, and the narrower choice wins over the wider one. It follows its entry through changed spellings and replaced entries, and stays when the entry is gone, which is flagged. `inherited` is what holds without it, so a reset only removes the choice. `inherited_flags` says what is open there |
| Keeping choices | `choose()` adds a row to `spelling_choice` and `reset()` adds one that takes a choice back. The newest row of a name or term in a scope counts, and an older choice never returns. Rows never change, so a spelling that was taken back stays in the private database and its backups. A choice that was changed since it was shown is not reset. A screen has to say that a reset does not erase the old text, show every scope it affects, and read the choices again after a restore |
| Dub captions | Count from two episodes that agree. The product says "several", and two is this module's reading. With one they are a suggestion |
| Scored episodes | Their captions are left out completely, also as a suggestion. The caller has to name them as `withheld` |
| Equal sources that differ | Flagged as a conflict. Equal means the same class and equally narrow, also if one names the show and the other its community. Dub captions of more episodes go first. Otherwise the order of the alphabet decides, only so that the answer is the same every time |
| Dub and wiki differ | Both are given and flagged. A personal choice or an approved community entry has settled it |
| Suggestion | Shown as unverified and never proposed for dialogue. Neither is a spelling that rests on a translation only |
| Mishearing | Kept with the name, together with every weaker or replaced spelling. The next part looks for them |

**On the page of a show** a person corrects or leaves out a name that the lookup found. [`captionarr/shownames.py`](../captionarr/shownames.py) keeps each as a personal choice for the show, so taking it back shows what was found. `left_out` marks a choice that the name is not used at all; an older version would use it as it was found. An answer names the choice that the page showed and is refused if there is a newer one. The record says for which show, never which name. A corrected name is used without a permission too, because it sends nothing anywhere. `terms` adds the name that each choice is about even if no source has it any more, because the translation of an episode often does. Spellings that differ only in capitals, apostrophes or the form of an accent are one row and share its choice. A name that is left out can still be sent as a part of a longer one that is not.

**Not here yet:** a screen for a season or a franchise, and reading a release file. The caller has to say which spellings are about the same name. In a release file the [shared `name`](DECISIONS.md) of its entries says so, and `successors` takes the way from an entry to it.

### Which names are in an episode

[`captionarr/names.py`](../captionarr/names.py) looks for the spellings that hold for an episode in the words that were heard. It reads only what it is given, so the same words and spellings always give the same answer, without a network. It changes nothing.

| Part | Rule |
| --- | --- |
| Found | Every name that is in the words, with its source, its flags and its places. The others are left out |
| Doubt | A known mishearing becomes a doubt for the chooser above, with every name it could be. Without a chooser the words stay as heard. A name that is only a suggestion is never offered |
| Right | What is spelled right for any name is left alone. That comes first, so no doubt holds a part of it, also not a longer known mishearing |
| Longest match | A part of a longer name is not taken for another one. Words do not join across a comma or the end of a sentence, and a mark that stands alone is not part of a name |
| Endings | A possessive is matched and kept: `Orin's` becomes `Orrin's`. So is a plural of a word with a capital, but not where the name ends in a hissing sound. The words as they are go first: `Kessas` is not also the plural of `Kessa` where both are names |
| Capitals | A small letter does not match a form with a capital: an orange is a fruit, also if `Orange` is a mishearing. A difference in capitals alone is never a doubt |
| Unknown | Words with a capital inside a sentence that no spelling knows and that are never written small, the most frequent first. They stay as heard and wait for a person |

**The names for a second hearing** come from `names.hint`. It takes the spellings that hold for the episode and the lines of its translation, and gives the names to send, the most frequent first, each with the entries and sources it comes from. Given the translations of the show's other episodes too, it uses the rules by which the [test on two shows](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-25-name-corrections.md) chose its names. On the 37 episodes of that test it then sends 381 names in place of 363, and without them 398. Most of the 19 that remain stand only in capitals there, which that test did not count. One name is missed. What the difference does to the words is not measured.

| Part | Rule |
| --- | --- |
| Who may be sent | Only what `select` may propose too. A name that rests on a translation or a suggestion alone is never sent |
| What the translation says | Which names are in the episode, and never how one is spelled. If it has the spelling of another source for the same name, the one that holds for the dub is sent. Without a translation no name is sent, and there is no second hearing |
| Parts | A part of a longer name that stands alone, such as a first name, is sent alone, from three letters on. The whole name goes first |
| Accepted forms | A form that a source accepts is sent as it stands in the translation: `Quill` and not `Quillon` |
| Other episodes | `others` brings no name into this episode. A single word that any of them writes small is not sent. A longer name is, also if one of its words is an ordinary one: `Mira Vale` stays when another episode has `vale`. The order is that of the whole show. They have to be translations. Captions of the dub never go in, because they are what a result is measured by |
| Signs | A name that is only on a sign counts too |
| Capitals | Every word needs its capital. A single word that a translation also writes small, such as `Hope`, is not sent. It is given in `common` |
| Hyphens | Count as spaces here, so `Orrin-san` has `Orrin` |

**Limits:** a name on two subtitle lines is not found as one, and neither is a name that the translation writes in a way no source knows. A word that no given translation writes small is taken for the name. For `select`, a name that is wrong in a new way is not a doubt, because only known mishearings are. If it has a capital, it is listed as unknown. A name that only ever starts a sentence is not listed, and a form of address such as `Orin-san` is not taken apart.

Store structured records in SQLite and large immutable assets in an application-managed store. Commit durable asset bytes before making a record reachable. Repair orphaned files conservatively. Persist human intent independently of cache cleanup.

### Names of a show from Wikidata, ANN and AniList

[`captionarr/lookup.py`](../captionarr/lookup.py) follows decisions [0015](DECISIONS.md) and [0018](DECISIONS.md). `look_up(store, permissions)` asks for what is due and gives (show, service, answer) after each. `run_library.py` calls it for the whole library before anything is heard, one show at a time so that a stop is obeyed. `due` says which shows still have to be asked for and how long the services rest. Videos of such shows wait up to `PATIENCE`, and others go first. A show whose lookup failed is asked for again after ten minutes or an hour, and the others go on after a minute. Those that were never refused and never failed go first, and then the one that waits the longest. `make_subtitles.py` calls it once for the shows of its run, where a failure ends the lookup at that service. Both use the names for a [second hearing](#a-second-hearing-with-names).

- **Which shows:** those with a video that gets a subtitle or was not read yet. Wikidata gets their public numbers and gives the entry, its characters and the numbers at ANN, which are with the show or only with its seasons. Numbers of TheTVDB and TMDB are looked for as a show or as a film, because the two are counted apart. A show that has both episodes and a film is only looked for by numbers that do not make this difference, such as those of IMDb, and has `no_number` without one.
- **AniList** gets a number of its own or of MyAnimeList from the library, or else its numbers from Wikidata, or else the title and year. If the title finds nothing, it is asked again with an apostrophe put back, at most three times. Only a work with an equal title, of the same kind and of that year or one beside it, counts. The year itself goes first. Two of them are `two_answers`. The title is sent only when Wikidata has no number or is not allowed. Another way to ask, such as a number that is new, replaces the last answer. A part that is missing in an answer is passed over. Descriptions among the other names and names in other letters are left out.
- **Seasons:** ANN and AniList have an entry for each. The lookup follows their own links between sequels, up to 12 entries, and no other relation.
- **When again:** new episodes and an answer at least a week old, or other numbers after no match, and at ANN and AniList also after a match. An answer of Wikidata from before the numbers of AniList is asked for once more. A renamed or replaced file is nothing new.
- **Without names:** `states` says why: `no_number`, `unknown`, `two_answers`, `none` or `open`.
- **Pace:** `service_rest` holds until when a service is left alone, for all processes: 1.1 seconds after an answer, 2.2 at AniList, and after a refusal (429, 503 or `Retry-After`) as long as the service says, or an hour. Any other failure rests the service for a minute only. The show itself rests under `<service> <show>`: as long as the service after a refusal, and else for ten minutes if there was no answer or an error of the server, or else for an hour. The names of the last answer stay.
- **What is there:** `names` gives each name with its service, entry, time and page. ANN has to be named with that link wherever its names are shown. `spellings` gives them to the glossary, and `forget` deletes everything of one service.

## Planning and scheduling

See the [episode planning contract](PLANNER.md) for revision identities, recovery precedence and executable examples.

Derive a read-only plan from the requested action, revision evidence and observed destination. Return the reason, work needed, expected cost, viewer-visible result and score eligibility independently. Treat unknown origin as unknown. Fresh scoring needs a successful run on the requested sources even when the bytes happen to match.

Deduplicate requests by item, performance, action and desired revision. Record a monotonic publication generation. A worker finishing late may retain useful evidence but cannot replace a newer result. Limit concurrency by stage, explicit maxima, VRAM, storage, provider capacity and playback. Prefer manual and newly arriving work, consider missing tracks and viewing, then age work to avoid starvation. Support reordering. Default to active processing after activation, honor quiet windows and reduce contention during streaming, especially transcoding. Use conservative limits if telemetry is missing.

Checkpoint transcription chunks and repair batches. Pause at a safe boundary. Cancellation must fence old workers and protect an in-flight delivery. Resume only compatible checkpoints. Use estimates and reservations per episode, day and month across providers. Hold unpriced paid work when a cap cannot be honored. Reconcile unknown charges before retry. Continue independent jobs. A fallback must satisfy consent, approved provider order, budget and quality requirements.

### Quiet windows and playback signals (C60 and C63)

For each competing stage, evaluate the following rules in order before admitting work and at safe checkpoints.
Keep the queue and checkpoints intact. Never interrupt a publication or release a reservation by guessing that work stopped.

1. Respect pauses, consent, budget, capacity and resource limits first. Priority cannot bypass them.
2. During an explicit processing quiet window, defer even a new episode. Use the configured local time zone,
   including the start and excluding the end. A window crossing midnight continues into the next day.
   Notification quiet hours are independent.
3. With no player integration, use only the quiet window and normal configured limits. Do not infer activity
   from a process name or poll for players. With integration enabled, use fresh aggregate playback and
   transcoding counts. Any transcode takes precedence over direct play. Treat stale, unavailable or
   inconsistent readings as unknown and display that state.
4. Apply the table to stages that compete for playback resources. Other work remains eligible under steps 1 and 2.
   A single slot means one competing stage across the instance, including work already running.

| Playback signal | Ordinary queue | Newly arrived high-priority episode |
|---|---|---|
| Not configured or fresh idle | Normal limits | Normal limits |
| Unknown | At most one slot | At most one slot |
| Direct play only | Defer | Use one free slot and record `new_episode_during_playback` |
| Transcoding | Defer | Defer |

Show the decision and reason on the job. Log a priority exception once per admission with the internal job ID,
stage, time and aggregate playback state. Omit player identities, titles and paths. Reevaluate when a window,
signal or available capacity changes. Age deferred work when normal admission resumes.

## Speech and text

Choose a measured model for the hardware with an advanced override. A remote speech or text service is admitted only under the [provider contract](PROVIDERS.md): word times or a registered aligner, a declared price, recorded consent, a reserved and reconciled cost, and no silent fallback. Record the actual prompt dispatched. Start with one primary pass. Combine detected speech, confidence, gaps, abrupt endings, disagreement and translation cues. Retry only supported spans with bounded additional work. Compare channel selection, normalization and isolation to untreated audio before admission. Models can evaluate candidates, flag conflicts, repair supported wording and request another listen. Never grant a language model authority to invent dialogue.

Render after repair. Persist speech time separately from screen time. Generate distinct output identities per performance, language and format. Preserve earlier bytes for comparison. The publisher owns writes. Neither the editor nor a worker can publish through a separate path.

`captionarr/render.py` (C23) is that step. It takes the heard words, with the readings that the repair step chose, and keeps the numbers and times of the transcript words that each piece of text stands for. It groups the text into cues in one pass, times them in one pass and returns the ASS bytes. It writes nothing. `render.revision(layout, duration=duration)` names the renderer, its break weights and the layout, and is the `render` stage of an export revision. Dialogue, signs and validation use the same last whole hundredth of the picture. The revision includes that limit only when the old calculation gave a different result. Those files render again from stored words. Other files keep their previous revision and can still be restored. A recognizer can split a word, such as "five" and "-star". It stores the second piece without a leading space, and `recognition.joined` finds it. Such pieces are shown as one word, up to the width of a line and seven seconds. Another width gives other cues from the same words and speech times. The cue-to-word map comes back with every cue; storing it follows when the editor needs it.

**A stock phrase before the first line is left out,** such as a "Thank you." that the recogniser writes over the music of an opening. `render.invented` takes a whole phrase of a short list if at least 2 seconds pass between it and the first other word of the video. Later ones stay, also those that nobody said, except the credits of the next paragraph: a rule for the whole episode was [counted](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-27-invented-phrases.md) and was too broad for the owner. The recogniser's own chance that nobody speaks is no help: it was 0 at every such phrase that was looked at. The words stay in the store, `validation` leaves out the same words before it compares, and `render.Layout(opening=0)` turns this rule off.

**Text that no dub says is left out wherever it stands.** `render.finished` shows a phrase that comes ten times in a row only once, and leaves out subtitles with Japanese script or with credits of a video site. The rules are from DubTitlerr and were [measured here](https://github.com/saxlabdev/Captionarr/blob/d681cb411da6f0338e20f14ded38bdb5298cddb9/docs/benchmarks/2026-12-29-unsaid.md). There is no switch. The words stay in the store, and `validation` uses the same function. A whole subtitle goes, so a short real line that shares it is lost too. If nothing is left, nothing is published.

**A passage goes where the translation is silent and the recogniser was unsure.** These are mostly songs that were heard as speech. `render.silences` finds where the translation has no line for 20 seconds or more, and a translation with fewer than 50 lines counts as none. In such a stretch, subtitles less than 15 seconds apart are one passage. It is left out if the mean confidence of its words is under 0.7. The translation never adds or changes a word by this. Both conditions are needed, because translations leave out real speech too. The stretches are part of the name of the layout, so only the files of episodes that have some are made again, without hearing or repairing anything anew. The lines are still sent to the repair, as in [the test](benchmarks/README.md).

### Signs and lyrics

`captionarr/signs.py` (C36) shows the signs and lyrics of a translated track as plain text at the top, by [decision 0009](DECISIONS.md). **It is off by default** until real episodes were measured (#195). The [episode demo](../tools/demonstrate_episode.py) turns it on with `--signs`.

- **Which track.** `captions.translated` gives the English text tracks inside the video that the comparison with the speech called different. One without a language is not used, and neither are pictures or files beside the video. `choose` takes the track with the most signs and lyrics, and never mixes two. If a track cannot be read again, the step stops and the installed file stays.
- **Which lines.** `read` takes a track as FFmpeg writes it. A style named for songs, such as "OP", a music note or marked syllables mean a lyric. After that a style named for signs or an exact place means a sign, but a place says nothing if at least half of the texts have one. A line that is only at the top can be dialogue, so it is counted as doubtful and not shown. Romaji and Japanese lines, drawings and the single letters of typeset text are left out and counted. Copies of a sign, for its shadow or each frame, become one if each copy is marked as a sign itself. A copy without a mark counts as dialogue.
- **Where.** `place` has four rows of 42 characters at the top, and dialogue keeps two lines at the bottom, so they cannot meet. Signs go first, then lyrics. A line takes the highest rows that are free for its whole time. If there are none it loses time at one end, but keeps at least a second. Otherwise it is left out. A line that begins or ends outside the picture is cut there. Every such change is returned with its reason, and one line can have several.
- **Lyrics that were heard.** If at least half the words of a lyric are in the dialogue at that moment, in order, only the dialogue is shown.
- **What is stored.** `keep` adds what was read to `sign_set`, with the number of lines that were not taken, by reason. A row never changes and belongs to one source. The lines are part of the `render` stage of the revision, so new signs render the file again without listening, and a video without signs keeps its file.
- **The check.** `validation.check` gets the number of the row as `top`, places the lines again and compares the whole file. The playback check draws dialogue and signs apart, so that neither hides that the other is missing.
- **The file.** `ass` adds two styles and the new events on a second layer, in order of time. The dialogue lines stay byte for byte the same, and without signs so does the whole file.
- **Without a translation** there is nothing at the top. **SRT** has no place for a second text, so it holds dialogue only, and the check refuses an SRT with signs.

**Limits.** The words that decide on a style are a guess from common names and are not measured on real tracks. A sign without any of these marks is taken for dialogue of the translation. The demo prints how many lines were, as `as_dialogue`. An episode that already has captions of its dub is skipped as before, so it gets no signs either.

### Before offering ASS to the publisher (C24)

Call `validation.check` with the selected track, finished transcript and repair IDs, layout, voices, picture duration, candidate bytes and a fresh planner decision for that revision. Only a render plan can advance. An interrupted write goes through reconciliation and a missing restorable export through restore. A hold leaves the destination and recovery evidence intact. Show the planner’s visibility separately so an incompatible or unknown file is never offered as a verified fallback.

The check compares stored performance and timing, reproduces the ASS and checks ordered word coverage and display spans. Equal bytes already show that every cue is where the renderer puts it, which may be a little after a short word. Sound that starts before the picture or ends after it is normal, up to 7.6 seconds in 30 files, so single words out there are no reason to stop. More than one in 50 wholly outside the picture is. That share is a choice and not calibrated. Independently, every timed word must fit the recording that produced the transcript. Use its picture offset and final packet mark, allowing the same end tolerance as decoded speech (`speech.GAP`). A violation follows bounded sync recovery even for one word. Terms that no chooser settled and words longer than the renderer’s longest cue give optional review locations. A repeated phrase alone proves nothing about the speech. Supply the completed speech assessment as a tuple of significant findings (`coverage`, `repetition`, `hallucination`, `sync`) or an empty tuple when clear. These are evidence from the caller. Byte agreement cannot detect missing speech in the transcript.

The coordinator carries the recovery count for the whole job across restarts and changed findings. Allow one targeted repair, then hold persistent failures for manual repair. Reassess from scratch after repair. A publish decision permits submitting those exact bytes to the sole writer, which must still check ownership, generation and installed bytes. No change to storage or recovery transactions.

### Optional SRT and an embedded video (C25)

`formats.srt(cues)` turns the same validated cue sequence into plain-text SRT: UTF-8 without BOM, LF only, numbered blocks, `HH:MM:SS,mmm` from the cue centiseconds (times ten), cue text written exactly as recognized (two voices stay two lines), no ASS override markup. Known limit: SRT has no standard escape; a spoken line that literally looks like markup (e.g. `<i>`) may be treated as a tag by some players. Escaping entities would damage ordinary text such as `R&B` because many players and FFmpeg do not decode them, so the text is left as it is. `validation.check(..., format="ass"|"srt")` recomputes the chosen format byte-for-byte from the validated cues, words, readings and layout; wrong bytes, wrong format or control characters hold `invalid_output`, an unknown format holds `invalid_format`. **Presentation losses:** SRT carries text and display times only — no font, position, colours or override tags; line breaks follow the same layout and players style it themselves. A separate SRT is published through the ordinary sidecar path (`.srt`).

`embed.build(source, ass_data)` runs FFmpeg once with `-c copy -fflags +bitexact` (the same input gives the same bytes) into a temporary Matroska file outside the destination folder: video and audio streams are copied without re-encoding, data streams are dropped (`-map -0:d`, so an MP4's chapter data stream does not break Matroska muxing and chapters are kept as chapter metadata), and one ASS subtitle stream is added (language and Captionarr title, not default). All existing subtitle streams are kept as well, so a player may need the added track selected; an existing subtitle codec Matroska cannot copy (for example `mov_text` in an MP4) is held with a clear reason before muxing. It reopens the result and refuses unless the video/audio codec lists match the source, the subtitle count is exactly one more, the added stream is ASS with the requested language/title and default 0, the decoded dialogue lines equal the validated ASS events, and the picture decodes. Every step has the time limit of a [look](#which-videos-of-a-library) and raises `too_slow`. Decoding the picture depends on the length and the processor, so it gets ten times the length of the video on top. The temporary folder is `workspace=` or `CAPTIONARR_EMBED_WORKSPACE`, falling back to the system temporary folder; free space is checked there and at the destination before building. The source video is opened read-only and must be the source of `track`, the one `validation.check` accepted the subtitle for, before the build and again after it (the same sound in another source can start at another time); that track must carry the job's recording; the source and its path are stored on the delivery (`source_ref`, `source_path`) and checked again at that path right before the swap and during recovery, so another copy of the video neither excuses nor blocks it, and a replaced source, a new sighting at the path, or a change while staging preserves the prior delivery and refuses the publish. `embed.embed(...)` refuses a non-`.mkv` destination and a destination equal to the source (path or same file), then hands the temporary file to `publish.publish(source=...)` — the same claim, reservation, ownership, staging (`O_EXCL` marker in the destination folder, streamed digest copy, swap, verification, recovery) as subtitles. `.mkv` is accepted only with `source=`, `.ass`/`.srt` only with `data=`. An unrelated file already at the destination is refused untouched; a failed build, stage, swap or source-recheck preserves the prior verified delivery and its bytes; temporary files are removed either way. The `delivery` row records the digests of all 1 MiB blocks of the file. A half-written staged copy is removed only when every byte of it is proven ours: a retry compares it with the video built again, and recovery, which has only the digests, needs whole blocks. Anything else at that path is preserved and marked `unresolved`. A killed process often stops inside a block; the next publication of the same bytes to that destination then proves and removes the leftover. If the subtitle has changed by then, it stays. The deterministic build makes a same-attempt retry after an interruption match the pending digest. The embedded video is a separate output, never a replacement for the source video, and its bytes are not kept in `export_copy` — rebuild from the source and validated subtitle if it is lost; `restore_from` is refused for it. **No video is read while the database is locked**, because every other worker waits 10 seconds at most and reading one can take longer. The publisher reads files over 1 MiB before the transaction and compares only device, inode, size and modification time inside it. A video that changed in between decides nothing: the attempt fails like an unreadable file, and a retry or recovery reads it again. **Migration:** step 8 adds `source_ref`, `source_path` and `source_blocks` to `delivery` (rolled back by dropping the columns).

### One episode from import to playback (C26)

[`tools/demonstrate_episode.py`](../tools/demonstrate_episode.py) joins the parts above on a copy of one video: observe, select the dub, look for existing captions, plan, listen, repair, render, check, publish, and draw the installed subtitle with libass. It does what `planner.explain` says and asks again until the answer is `skip`. Every step prints one line with numbers of the database and fixed words, never a title, path or text. It is a demonstration, and the coordinator of M4 is not bound to it. [Its test](../tests/test_demonstrate_episode.py) goes the same way with tones and a stand-in for the speech model.

Two connections were missing and are now part of the package. `exports.published` gives the planner the last verified delivery at a path. `speech.known` tells whether the words are already there, without decoding.

| Case | What happens |
| --- | --- |
| Again | The stored speech answers, no sound is decoded and no file is written |
| Another layout | The stored words are rendered again |
| Lost subtitle | The saved bytes are restored |
| A new cut, and the work fails | The old files stay in place, are reported as `incompatible` and `revision_changed`, and never count as the new build |
| Captions of the dub inside the video | It stops before the full speech pass |

The [episode demo](../tools/demonstrate_episode.py) uses the average frame rate that [observation](../captionarr/observe.py) reads from the picture stream. If the rate is missing or invalid, the layout falls back to 24000/1001 fps. An explicit layout passed to `run` takes precedence. The same layout determines the render revision, cue timing and validation. Changing it can trigger a new render while reusing the stored words.

The option `--names` hears the episode once more with a list of names and passes the [doubts of that hearing](#a-second-hearing-with-names) to repair. With `--glossary` the names come from a glossary file and the personal choices instead, [chosen by the translation](#which-names-are-in-an-episode). `--others` takes the translations of the show's other episodes as subtitle files. Each known mishearing that the [name selector](../captionarr/names.py) finds in the words is left open and listed for review. It changes no word, because it says that a word can be wrong and not that it is wrong here. Where the second hearing doubts the same word, only that doubt counts. One step still needs connecting. The demo passes `findings=()` to `validation.check` without assessing the speech (C32). A verified subtitle can therefore still omit speech that the recogniser missed.

### Hearing on another computer (C47)

[`captionarr/ear.py`](../captionarr/ear.py) is a small service that hears with the graphics card of another computer of the same operator. [`captionarr/remote.py`](../captionarr/remote.py) is its client and a `speech.Recognizer`, so pieces are kept, continued and reused as if they were heard here. The setting is `CAPTIONARR_SPEECH`, the address, with `CAPTIONARR_SPEECH_KEY`, the file with the key. `remote.chosen` gives the tools their recogniser, and [Install](install.md#hear-on-another-computer) has the steps.

- **Two questions.** `/ask` gives the `Request` that the recogniser there would use: versions, digest of the model, device and settings. `/hear` gives the words of one piece. The client asks the first again before each piece, so another version or model is noticed before the sound leaves, and the service checks it once more.
- **The key** ([`captionarr/signing.py`](../captionarr/signing.py)) is known to both and never sent. Questions and answers are signed. A question counts once and for five minutes, and a body that nobody signed for is not read.
- **What can be read on the way** at an `http://` address: the sound, the words and the names. Plain HTTP goes only to private addresses and to this computer. With `https://`, a proxy on the other computer has to add the encryption.
- **`Away`** means that the work can go on later: "away", "busy", "changed", "clock" or "refused". The first three can pass by themselves (`Away.passes`), so a job may wait on them. The other two need a person. What was heard stays, and the next call starts at the first missing piece. It never hears here instead. `Broken` is for a person to look at.
- **The service keeps nothing** and writes no log of questions. It hears one piece at a time, and a second one is told "busy".
- The permission is `remote.share(address)`, one for each address, given on the page Access of the same library, and `Sharing.sending` is around each connection.

## The web interface (C40)

[Decision 0013](DECISIONS.md) chose FastAPI and Svelte. There are five pages to look at, dashboard, library with a page for each show, questions, review and appearance, and one to sign out. All that a page can change in the library are the [answers to its questions](#answers-on-a-page-c45), and [whether the work on it goes on](#the-work-on-the-dashboard-c44). [`captionarr/views.py`](../captionarr/views.py) says what may be known about the store, needs no package and cannot write. [`captionarr/web.py`](../captionarr/web.py) serves that. Its [login](#administrator-access-c42) is not reviewed yet, so it serves only the library that [`captionarr/demo.py`](../captionarr/demo.py) makes up, on this computer only:

```sh
pip install -r requirements-web.txt
(cd web && npm ci && npm run build)
python3 -m captionarr.web
```

Node.js 22.12 or newer is needed for the second line only. Without it the addresses work and `/` says what is missing.

| Address | What it answers |
| --- | --- |
| `/api/v1/jobs` | Pieces of work, newest first. `before` continues a long list |
| `/api/v1/library` | Every episode: `working`, `attention`, `waiting` or `idle`, whether a subtitle was verified, and how many places are open. `after` continues |
| `/api/v1/artwork` | Which shows have a poster or a backdrop, and how each service for them stands. `/{show}/{kind}` is the picture |
| `/api/v1/review` | Failed work that was not asked for again, and the places that [the check](#before-offering-ass-to-the-publisher-c24) marks |
| `/api/v1/questions` | What is asked about shows and videos, and what was answered. `/{show}` lists its episodes. `POST` to `/show`, `/episode` or `/video` keeps an answer or takes it back |
| `/api/v1/events` | Every change of a job once, as server-sent events |
| `/api/v1/themes` | The themes, their creators and licences |
| `/api/v1/work` | What a person said about the library as a whole, how far it is, and whether `run_library.py` runs. `POST` keeps a new answer |
| `/api/v1/videos` | How many videos stand alike, by [state and reason](#which-videos-of-a-library). `/{state}/{reason}` lists them |
| `/api/v1/folders` | The library folders, and those that can become one. `POST` adds one by its number |
| `/api/v1/access` | `setup`, `sign_in` or `in`, and the key for changes. `POST` to `/setup` or `/session` lets a person in, `DELETE` of `/session` or `/sessions` signs out |
| `/api/v1/openapi.json` | The description of all of these |

- **From a list to the changes.** Every list names its `last_event`. A page asks for `events?after=` that number and misses nothing in between. After a lost connection the browser sends the last number it saw. A change carries the job as it is now, so a page that replaces the job by its number never shows one twice.
- **`reset`** is sent when that number is newer than the store, as after a restored backup, or more than 1,000 behind. The page then reads the lists again.
- **What never goes out:** a path, apart from that of a video without a show, such as one with an unclear name or an extra, below its library folder, and those of the library folders and the ones on offer, a worker's name, the words of an episode apart from a place to review, or the text of an error. A reason that is not one plain word becomes `other`.
- **Titles and words come from files.** They go out unchanged as JSON, and the pages show them as text.
- **The pages** are in [`web/`](../web/src/App.svelte). This is how they looked on 26 December 2026, with made-up data: [dashboard](images/web/dashboard.png), [library](images/web/library.png), [review](images/web/review.png), [appearance](images/web/appearance.png) and [phone](images/web/phone.png). They keep every job by its number, take changes from the events, and say when the connection is lost. They load nothing from another site, and the headers forbid it.
- **Themes.** [`captionarr/themes.py`](../captionarr/themes.py) reads the `colors.toml` of [Omarchy](https://omarchy.org) and takes colours only. A theme that comes along can also name one of three shapes in that module, which set corners and letters. Text, states and edges are moved towards white or black where their contrast is below AA, so no theme can make a page unreadable. [`captionarr/palettes`](../captionarr/palettes/index.toml) holds the ones that come along, with the colours, the name and the licence of each creator. The choice, one for dark and one for light, stays in the browser. Adding a file of one's own through a page has to wait for the login.

### Posters (C45)

[`captionarr/artwork.py`](../captionarr/artwork.py) reads the lists of the operator's own Jellyfin, Sonarr and Radarr and fetches the pictures of the shows that are in the library ([decision 0022](DECISIONS.md)). Each needs an address, a key file and a permission on the page Access. It asks once an hour, when a page wants to know, and fetches only pictures that changed. They are in memory, at most 96 MB (the page says so when that is not enough), and gone after a restart.

### Naming the library folders (C45)

The web process sees no videos ([decision 0014](DECISIONS.md)). So the worker notes what may be chosen, and the page sends the number of one of those. A path from a page is never taken. A number belongs to one path for good, so an old page cannot name another folder by mistake; one that is no longer on the list, or that overlaps with a library folder by then, is refused with `changed`. The list can be older than the disk, so a folder that was deleted since is taken at first and dropped by the worker at its next turn. The line in `record.db` holds the number and the kind, no path. The page asks once more, because there is no way to take a library folder back.

### Why a video has a subtitle or none (C45)

The page Library shows the states and reasons of `library.files` in plain words, with the number of videos of each, and lists the videos of one when it is opened. [`captionarr/reasons.py`](../captionarr/reasons.py) only reads. `done` stands for a `ready` video whose subtitle was made, counted as on the dashboard, and does not say that the file is still there. A subtitle that failed is still `ready` here and is explained under Review. Nothing is asked for while the panel is closed.

### The work on the dashboard (C44)

"Make one sample", "Go on with all" and "Stop" keep an answer in `library_order`, as `run_library.py --answer` does ([`captionarr/work.py`](../captionarr/work.py)). The web process itself hears nothing and writes no subtitle.

- **"Go on with all" asks once more** and says how many videos that are, as [decision 0010](DECISIONS.md) wants for work in bulk. There is no limit on how often one can answer: only the newest answer counts, and one program works through one video at a time.
- **An old page can stop but not start.** An answer names the order that the page showed. If there is a newer one, only `stop` is kept, and the rest is refused with `changed`.
- **It says what is true now:** the program does not run, it waits for something, or it works. The dashboard asks every five seconds, because this is no change in the library.
- As with the other answers, a line goes into `record.db` first.

### Answers on a page (C45)

The page Questions does what [`answer_questions.py`](../tools/answer_questions.py) and [`name_videos.py`](../tools/name_videos.py) do, and [`choose_sound.py`](../tools/choose_sound.py), through the same functions of `library.py`. [`captionarr/answers.py`](../captionarr/answers.py) says what it may know and change.

- **An answer names what the person saw.** "Make subtitles" goes out as `belongs` or `on`, whichever the page offered. It also says which answer was there. If the question or that answer has changed since, it is refused with `changed`, and the page reads the list again. So a yes to "is it anime?" is never one for episodes with official captions.
- **Before it is kept,** a line goes into `record.db` with the number and the answer, and no title. Without that line nothing is changed.
- `Store.existing` opens the library. It refuses one of another version and never makes, upgrades or copies one.
- **An answer starts no work.** One for a show or an episode counts at once. A video with an unclear name has to be read first, which `read_library.py` does.
- **A sound is chosen there** as with `choose_sound.py`. The web process has no media, so the page shows what was kept when the video was read, and names a file to play. The record holds the number of the videos and of the sound, or `open` if the choice was taken back, and no title.
- 200 of each kind are listed, those with an open question first. Reading the library tells no open page about new questions; the page asks when it opens.

## Administrator access (C42)

[Decision 0014](DECISIONS.md) says who may open Captionarr. [`captionarr/access.py`](../captionarr/access.py) holds the setup code, the password and the sessions in `access.db`, beside `state.db` and outside every backup. The interface asks for it. What is done with it goes into `record.db` first ([`captionarr/record.py`](../captionarr/record.py)).

- `invite` and `set_up` make the one administrator. `sign_in` gives the secret of a session, and `check` says whether one is still good.
- **After `set_up`** the page asks one question, by [decision 0015](DECISIONS.md): may character names be looked up online? A yes allows every service with the purpose `character names`, and no other. It needs no password, because that was typed just now. The question is not kept: a page that is loaded again does not ask, and then the page Access has the same choice.
- `prove` takes the password once more before a sensitive change, and `may_change` looks at the key that has to come along with any change.
- **Every address needs a session** except those in `OPEN` in [`captionarr/web.py`](../captionarr/web.py): the empty page with its files, and the three ways in. A new address is closed from the start. The page itself holds nothing about the library; it asks for that after signing in.
- **Which library.** Without an option `captionarr.web` makes one up. `--state` opens a real one, and only if it has the same version. It reads it on a connection that cannot write, except for the one that keeps an answer. It never makes or upgrades one.
- **From where.** `127.0.0.1`, or also the `https://` name in `--address`, which a proxy has to pass on as `Host`. Headers such as `X-Forwarded-For` are never believed. With `https` the cookie is called `__Host-captionarr` and is `Secure`.
- A change needs the session, the `Origin` of the page and the key. What was typed never comes back in an answer, also not when it could not be read.
- Opening a page, coming back to it and any change are a use of the session. Reading the lists again is none. An open page is told when its session ends, and it then forgets what it showed.
- **Sending something out** has to go through `Sharing.sending(share)` before each connection, a repeated one included. Without a permission it raises `Refused("permission")` and nothing is connected. A service is added to `KNOWN` in [`captionarr/sharing.py`](../captionarr/sharing.py), which has Wikidata and ANN. Only [`captionarr/online.py`](../captionarr/online.py) connects, over https, to the address of the permission and nowhere else. The client of the [operator's own speech service](#hearing-on-another-computer-c47) connects in the same way. A test looks for connections in every other module. In `online.py`, the address of the permission and the refusal of redirects are the limit. `/api/v1/sharing` shows and changes the permissions, and `/api/v1/record` shows the record.
- A refusal is `Refused` with one of a few fixed words and, if it helps, the seconds to wait. It never holds what was typed.

## Commit, interruption and restore

1. Check the active generation, destination ownership, observed prior digest, free space, validation and explicit approval when editing. Hold on conflicts. A missing verified export may be restored only when compatible and ownership is known.
2. Stage and verify bytes on the destination filesystem. Record a recoverable intent with previous and desired digests. Protect linked media. Embed only into a new, explicitly selected file.
3. Recheck the generation under the publication lock. Replace atomically, verify installed bytes and persist the outcome. Refresh players separately. Keep pending evidence until reconciliation succeeds.
4. On restart compare observed bytes with both digests. Finalize confirmed new bytes, resume safely from the prior state, or preserve unexpected content and ask. Never infer success from file existence. Never erase pending recovery during reset. Remove a half-written staged copy only when it is the beginning of the saved text; keep and report anything else at that name.

`publish.leftovers` lists the recorded copies that were kept because nobody could prove them, with their size now. A settled delivery keeps the name of its staged file until nothing is there, also a verified one: what was delivered and what was left behind are two files. Versions before this one could forget such a file, so the list can miss an old one. A newer verified delivery does not remove them, and an embedded video can leave nearly its own size behind. This only looks, and never calls that space safe to reclaim. A file whose folder is away is unknown, not gone. To see it for one state folder:

```sh
python3 -B tools/show_leftovers.py /config/state
```

It prints numbers only. With `--places` it also names the files, for a person who wants to look at one and delete it; keep that output private. The next video that `make_subtitles.py` or `demonstrate_episode.py` works on with that state folder starts with a recovery, which removes what it can prove. A kept file is never used again, so it may be deleted by hand once a person knows that nobody needs it. The record stays and then says that no file is there.

## Installation and retention

Model management covers fit, download, verification, pins, local import and removal. Docker Compose and Unraid get tested paths, with guides for TrueNAS, Synology and generic Docker. The host replaces containers. Announce updates, outline compatibility and obsolete stages, snapshot before migration, verify and explain rollback. Regeneration is selective, with opt-in automation for validated low-risk changes.

Keep original words, personal edits, important revisions, current and rollback exports and unresolved evidence. Expire temporary audio, disposable caches and superseded intermediates using configurable quotas. Expose projected recovery and reclaimed space. Verify scheduled backups of a consistent database and the referenced assets, settings, glossaries and edits. Preview restores in isolation. External backup destinations require explicit configuration.

## Renamed sidecars

A library manager often renames a video and its subtitle together. The publisher treats a file at a new place as its own only if its bytes equal the last verified delivery somewhere else for the same item, and that file is gone from there. The recording may differ, because a better release often brings a new name and new audio at once. It must also be newer than our last delivery of the same recording at this place, so an older text never comes back as the current one. It may then be replaced like any other owned sidecar. An edited file, a copy whose original is still in place, the text of another item, and an old place that cannot be read all stay refused.

`exports.inspect` follows the same rename, and asks one thing more: the video must be gone from its old place too. A file with our text under another name, while the video stayed, is somebody's copy. A renamed subtitle is then `skip`, or `restore` if it was lost after the rename, under the rules of the next section.

## Missing sidecars (C15)

After recording the current video, use `exports.revision(store, video, position, stages)` as the render job's
`desired_revision`. The key includes the earliest sighting ID for the current path and source, audio stream position and all four planner stages.
It contains no path or subtitle bytes. The same source returning to the same path after an outage keeps its
key. A copy elsewhere cannot authorize a write for an absent or replaced source at this path.
A job must always name the video that is there now. The delivered subtitle may have been made for an earlier
one: it still counts when all four stages are equal and `Store.fits` calls the two audio streams the same, for
example after a smaller encode or a changed language tag. This is the rule of `planner.explain`, so both give the
same answer, and the publisher checks it again before it records a restore.
On `revision_changed`, refresh the observation and ask `planner.explain` which work can be reused.
A hold alone never requests a new decode.
A reset must change the transcript ID and supersede the render lane. Clearing disposable
caches leaves the key unchanged.

For an ensure request call `exports.inspect(store, destination, key)` before enqueuing work. This read-only
check returns a planner decision, never a transcript or a score pair. Skip an intact current file. Hold on
outside edits, unknown ownership, uncertain publication, incompatible evidence or missing private bytes.
Resolve interrupted publications through `publish.recover` first.
A newer verified delivery settles older conflicts. After an interrupted restore leaves an unresolved marker,
retry with a new reservation only when the destination is still absent and the interrupted intent had no
prior file and matches the verified digest, revision and action. Keep the marker and history for inspection.
Never use inspection to adopt an outside file.

Only for a restore decision, claim a new job for the current recording, with the original action and that key, and reserve the absolute destination
through `jobs.request_publication`. Call `exports.restore` with that job, worker, attempt and destination.
It checks again, requires the exact last verified digest and delegates all file writes to the publisher.
Finish the job separately. A missing or replaced source blocks installation even on restart. The caller is responsible
for refreshing observations and selecting the intended stream before inspection.

Schema 5 saves private subtitle bytes in `export_copy`, keyed by digest, with each versioned publication intent.
Only verified deliveries authorize reuse. A failed candidate cannot evict a different digest. Copies count toward
private database and backup size, including candidates that never verified. This step does not prune them.
Upgrading does not import files or infer missing copies. Downgrading drops the copy table after the store's
pre-migration backup and preserves delivery history. Restore the backup to recover the saved bytes.

## Backup and restore (C16)

`backup.snapshot(store, destination)` writes a new or empty directory outside the store containing a consistent
`state.db` copy (SQLite's backup API, then `journal_mode=DELETE`), `record.db` if there is one, every regular file under `assets/`, and
`manifest.json` with the schema version, table list, byte sizes and sha256 digests. The database is copied first and
the assets are listed afterwards, so an asset added while the copy runs is included rather than dropped; a symbolic
link in `assets/` is refused. If root makes a copy or restores one, it goes to the owner of the folder around it. Files, directories, the manifest (written under a temporary name and renamed) and the
archive directory are flushed to disk.

`backup.validate(archive)` reads only the archive and writes nothing: manifest format and fields, database and asset
digests and sizes, `PRAGMA integrity_check`, schema/table agreement and compatibility, unique normalised asset paths,
unlisted files and symbolic links. It reports `problems` and `missing` separately.

`backup.apply(archive, target)` validates once and copies only what that validated manifest lists, failing closed if
anything disappears or changes, into a temporary directory that is renamed onto a clean target outside the archive
and outside any active store. A restored copy is left inactive (`RESTORE_PENDING`) and `publish`/`recover` refuse to
touch anything until `backup.activate(target)` is called. **Stop the old installation before calling `activate`**:
from that moment the restored copy may finish or clean up pending deliveries at the real library paths. Personal
spellings are in the database copy. There is no record type for personal edits of captions in the schema yet. Pending delivery markers
stay at their library paths; their state, path and digests are in the restored `delivery` rows.
