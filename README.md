# Captionarr

**Subtitles that match the English dub.**

Captionarr is a self-hosted subtitle manager for anime and English-original animation. It listens to the selected
English performance, recovers uncertain lines where possible and publishes readable, synchronized subtitles beside
your media. The aim is to let you approve a name once, watch a season and correct an occasional line without
reprocessing the whole show.

**Status · pre-release `v0.1.0-pre.4`.** The normal and web images can be pulled from
`ghcr.io/saxlabdev/captionarr`. There is no `latest` tag and the NVIDIA image is not published yet. See [Install](docs/install.md) and [where the work stands](docs/PLAN.md#now-the-subtitles).

**What it does now:** the container works through your library once you said so on the dashboard, after one sample.

**What it cannot do yet:** names of characters are often wrong unless you turn on name lookup, and songs can get words
that nobody said, so watch the sample before you go on. There is no editor, and it has not passed the quality checks needed for a release.
Subtitles go into a folder of their own or, if you ask for it, beside the videos. This repository also defines the 1.0 scope, development rules and acceptance tests.

## What the first working version must prove

1. A disposable episode with English audio and a translated track produces an ASS subtitle. A player can open it.
2. An interrupted job resumes without repeating completed work. A failed replacement preserves the last compatible subtitle.
3. Fixing three of five identical names changes only those three, even after the cues are rearranged. Undo restores the original bytes.
4. A new video at the same path is checked for a different cut or performance before anything is reused.

## Start here

| If you want to… | Read |
| --- | --- |
| Know the goal, what comes next and the targets | [Plan](docs/PLAN.md) |
| See what was tested, and the results | [Results](docs/benchmarks/README.md) |
| Know what was decided, and why | [Decisions](docs/DECISIONS.md) |
| Work on the pipeline | [Architecture](docs/ARCHITECTURE.md) |
| Take an issue or review a change | [Development](docs/DEVELOPMENT.md) · [Agent instructions](AGENTS.md) |
| Install it | [Install from source, the pre-release or a container](docs/install.md) |

## Origins

Captionarr is an independent successor to [SaxxyToo/DubTitlerr](https://github.com/SaxxyToo/DubTitlerr), which began as a fork of [XenaRathon/DubTitlerr](https://github.com/XenaRathon/DubTitlerr). The earlier [rebuild proposal](https://github.com/SaxxyToo/DubTitlerr/issues/664) explains the motivation. Existing installations stay separate. This project starts with new documentation and a clean install target. Any future port must record its origin, applicable license, attribution and independent tests. Keep real media, dialogue and private deployment data outside this repository.

## License

Captionarr is licensed under the [GNU General Public License v3.0](LICENSE), the license of both projects it comes from. That allows their code to be reused here with its origin and authors recorded.
