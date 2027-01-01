# Unseen 2026 text data

The text of the [#292](https://github.com/saxlabdev/Captionarr/issues/292) unseen cohort: forty-three episodes of four shows that no earlier scored test had used, one franchise each. Each episode appears under an opaque id `u01`–`u43` with three files:

- `reference/<id>.ass` — the withheld English dialogue subtitle of the episode (the hidden reference of the runs; dialogue style `Default` in every file);
- `subtitle/<id>.ass` — the subtitle Captionarr delivered for the whole arm of #292;
- `transcript/<id>.json` — the whisper word rows behind that delivery, as `[n, text, start, end, confidence, chunk]` lists (times in seconds, confidence as the recogniser reported it).

The owner approved publishing this subtitle text. Identifiers are still redacted: no show or episode names appear in file names, the manifest or these pages, and the ids carry no library meaning. The subtitle text itself is unredacted.

## Layout

| File | What it holds |
| --- | --- |
| `manifest.json` | One row per id: opaque show number, season, episode, `duration_s`, `reference_style`, `translation`, `arm`, `build`, `transcript_words` |
| `reference/`, `subtitle/`, `transcript/` | The per-episode files above, one per id |
| `tables.json` | Counts only: the four-condition occurrence table, per-episode occurrence counts, the #292 limits, the build pins |
| [results.md](results.md) | The same numbers as prose and tables, with their reading |

Every file in the three data directories is gzip-compressed (the plain text is about 9.8 MB); read one with `gunzip -c reference/u01.ass.gz`.

## Where each file comes from

- The **reference** is the English dialogue subtitle the video file carries, isolated before any input was derived and withheld from the system under test for the whole run. It never entered prompts, name selection, speaker evidence or tuning; only the scoring opened it, afterwards. It is published here only now that the runs are over.
- The **subtitle** is the delivered whole-arm export of #292; its digest was verified against the delivery record.
- The **transcript** is the whisper word set that the delivered export record itself names for the episode — not simply the latest pass — 111,924 word rows over the forty-three episodes.
- `translation` is `true` for every episode: the whole-arm copies all carried the English translation track (that is the difference between the whole and audio-only arms of #292).

## Builds

| What | Pin |
| --- | --- |
| Whole and audio-only arms (the #292 run: every `subtitle/` and `transcript/` file here) | `ea84497` |
| Translation and names arms, and the occurrence scoring | `bbb55b5` |
| Recogniser | whisper large-v3-turbo (faster-whisper 1.2.1) |

## Scoring command

Per episode, with the per-show judging list derived from that show's references by the `listed` rule (a capital inside a sentence at least twice, never written small):

```sh
python3 -B tools/study_ass_terms.py subtitle/<id>.ass.gz reference/<id>.ass.gz names.json \
  --state <state snapshot> --style Dialogue --reference-style Default
```

`tables.json` holds the aggregate of those runs; its per-episode rows reproduce the posted table exactly.

## Counts

- Requested, completed, eligible, excluded: forty-three, forty-three, forty-three, zero — every packed episode was heard, delivered and scored once.
- Shows: four (opaque numbers 1–4: fourteen, nine, twelve and eight episodes).
- Files: 129 compressed data files, `manifest.json`, `tables.json`, this page and [results.md](results.md); about 3.3 MB compressed.
- Episode lengths: 1,421–2,747 seconds.
