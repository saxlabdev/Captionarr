# Captionarr

**Subtitles that match the English dub.**

Captionarr is a self-hosted subtitle manager for anime and English-original animation. It listens to the selected
English performance, recovers uncertain lines where possible and publishes readable, synchronized subtitles beside
your media. The aim is to let you approve a name once, watch a season and correct an occasional line without
reprocessing the whole show.

**Status · first pre-release `v0.1.0-pre.1`.** The normal and web images can be pulled from
`ghcr.io/saxlabdev/captionarr` once the image package is public, which waits for a corrected `v0.1.0-pre.2`; until then
build locally. There is no `latest` tag and the NVIDIA image is not published yet. See [Install](docs/install.md) and [where the work stands](docs/ROADMAP.md#where-it-stands).

**What it does now:** the container works through your library once you said so on the dashboard, after one sample.

**What it cannot do yet:** you name your library folders with a command. Subtitles go into a folder of their own or, if you ask for it, beside
the videos; there is no editor; and it has not passed the quality checks needed
for a release. This repository also defines the 1.0 scope, development rules and acceptance tests.

## What the first working version must prove

1. A disposable episode with English audio and a translated track produces an ASS subtitle. A player can open it.
2. An interrupted job resumes without repeating completed work. A failed replacement preserves the last compatible subtitle.
3. Fixing three of five identical names changes only those three, even after the cues are rearranged. Undo restores the original bytes.
4. A new video at the same path is checked for a different cut or performance before anything is reused.

## Start here

| If you want to… | Read |
| --- | --- |
| See the user experience | [Product](PRODUCT.md) |
| Find a milestone and its exit criteria | [Roadmap](docs/ROADMAP.md) |
| Understand the scope and first decisions | [Plan](docs/PLAN.md) · [Decision index](docs/decisions/README.md) |
| Work on the pipeline | [Architecture](docs/ARCHITECTURE.md) · [Quality](docs/QUALITY.md) |
| Take an issue or review a change | [Development](docs/DEVELOPMENT.md) · [Agent instructions](AGENTS.md) |
| Install it | [Install from source, the pre-release or a container](docs/install.md) |

## Origins

Captionarr is an independent successor to [SaxxyToo/DubTitlerr](https://github.com/SaxxyToo/DubTitlerr), which began as a fork of [XenaRathon/DubTitlerr](https://github.com/XenaRathon/DubTitlerr). The earlier [rebuild proposal](https://github.com/SaxxyToo/DubTitlerr/issues/664) explains the motivation. Existing installations stay separate. This project starts with new documentation and a clean install target. Any future port must record its origin, applicable license, attribution and independent tests. Keep real media, dialogue and private deployment data outside this repository.

## License

Captionarr is licensed under the [GNU General Public License v3.0](LICENSE), the license of both projects it comes from. That allows their code to be reused here with its origin and authors recorded.
