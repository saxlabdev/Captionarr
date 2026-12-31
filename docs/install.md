# Install

Captionarr runs in containers or from source on Linux. The newest pre-release is **v0.1.0-pre.4**. There is no stable release and no automatic update yet ([the plan](PLAN.md#later-in-this-order), C41).

**What you need:** a place for the videos, about 2 GB for the speech models, an [OpenRouter key](#the-key-for-the-repair), and an NVIDIA card in this computer or [in another one](#hear-on-another-computer). A processor alone works too, but slowly: about 4 minutes instead of 46 seconds for an episode of 25 minutes on one computer. That is enough for a few new episodes. Its words can differ from those of a card.

| Way | Start with |
| --- | --- |
| Containers, built from this repository | [Run in a container](#run-in-a-container) |
| The published pre-release | [The published pre-release](#the-published-pre-release) |
| Unraid | [On Unraid](#on-unraid) |
| Without a container | [From source](#from-source) |

Then, for all of them: [the web interface](#the-web-interface), [the key](#the-key-for-the-repair) and [the library](#make-the-library).

## Run in a container

```sh
docker build -t captionarr .
mkdir -p models config media
echo CAPTIONARR_DEVICE=cpu >> .env      # only to hear with the processor
docker compose up -d
docker compose ps
```

- **The first start fetches the speech model,** about 2 GB. The dashboard says so, and the container counts as `unhealthy` until it is there. Without a network, [fetch it before](#a-speech-model).
- **Folders:** `./media` is read only, `./models` gets the speech model, and `./config` holds everything else that Captionarr writes. Name others with `CAPTIONARR_MODELS`, `CAPTIONARR_CONFIG` and `CAPTIONARR_MEDIA`. Inside they are `/models`, `/config` and `/media`.
- **NVIDIA card:** `docker build -t captionarr:gpu --target gpu .`, and use the commented lines in `compose.yaml`.
- **The container waits** until you have [named your folders](#make-the-library) and asked for a sample. `docker compose logs captionarr` says what for, without names.
- **It runs as root for now,** so the files in `config` belong to root.

## The published pre-release

The normal and the web image need no login. There is no `latest` tag and no stable promise. The NVIDIA image is **not published**, because the licence of NVIDIA's libraries still has to be read. Build it as above.

- `ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4`
- `ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4-web`

**The pre-releases are older than this page.** They have no repair of the lines, no posters and no AniList, so they need no OpenRouter key. [Get a model](#a-speech-model) first, then:

```sh
docker pull ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4
docker run -d --name captionarr --init --restart unless-stopped --network none \
  -e CAPTIONARR_MODEL=large-v3-turbo -e CAPTIONARR_DEVICE=cpu \
  -v ./models:/models:ro -v ./config:/config -v ./media:/media:ro \
  ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4 \
  python3 -B tools/run_library.py /config/state /config/subtitles --model /models/large-v3-turbo
```

Leave out `--network none` for the lookup of names or [another computer that hears](#hear-on-another-computer).

**Start the web interface** with the `docker run` under [On Unraid](#on-unraid), step 5, and your own config folder. Both images must have the same version, so do not use the one that Compose builds from the clone.

The images carry build provenance attestations. They prove which workflow built an image; the commit is in its label `org.opencontainers.image.revision`. The images of `v0.1.0-pre.1` were removed.

```sh
gh attestation verify oci://ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4 --repo saxlabdev/Captionarr
```

**For maintainers:** [`release.yml`](../.github/workflows/release.yml) is started by hand on the default branch and refuses every branch but `main`. It tests both images and pushes them only if its `push` input is true. Tag and push are the owner's decision, and what is pushed is public at once. A person then lists the release and attaches the two files of the artifact `sources`. A change to the workflow on `next` counts only once it is on `main`.

## On Unraid

1. **Get the model** into the folder for models. Only `v0.1.0-pre.4` needs this step; a newer image fetches a missing model by itself, if Models is read-write. No Python is needed on the host:

   ```sh
   docker run --rm -v /mnt/user/appdata/captionarr/models:/models \
       ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4 \
       python3 -B tools/provision_model.py large-v3-turbo --into /models
   ```

2. **Add the template** [`unraid/captionarr.xml`](../unraid/captionarr.xml) under **Docker → Add Container** and apply it.

   | Template path | Container path | Mode | What to put there |
   | --- | --- | --- | --- |
   | Models | `/models` | read-write | the model folder and its record |
   | Config | `/config` | read-write | state, keys and everything Captionarr writes |
   | Media | `/media` | read-only | the videos; never changed |

3. **Say what hears.** With an NVIDIA card, build the GPU image as [above](#run-in-a-container), change the Repository to `captionarr:gpu`, and add `--runtime=nvidia` and `-e NVIDIA_VISIBLE_DEVICES=all` to the ExtraParams. With [another computer](#hear-on-another-computer), set `CAPTIONARR_SPEECH` and leave `CAPTIONARR_SPEECH_KEY=/config/speech.key`; no model is needed then. With neither, set `CAPTIONARR_DEVICE=cpu`. For another model, change `CAPTIONARR_MODEL`. **With an image that you built yourself,** use your own `captionarr:web` in step 5, because both must have the same version.
4. **With an image newer than `v0.1.0-pre.4`,** put [your OpenRouter key](#the-key-for-the-repair) into `openrouter.key` in the Config folder.
5. **Start the web interface** after that container, because it needs the library that the container makes. Leave out `CAPTIONARR_SPEECH` without a speech service. Your own `captionarr:web` comes from `docker build -t captionarr:web --target web .`:

   ```sh
   docker run -d --name captionarr-web --restart unless-stopped \
     --network bridge -p 127.0.0.1:8686:8686 \
     -e CAPTIONARR_SPEECH=http://192.168.1.20:8687 \
     -v /mnt/user/appdata/captionarr/config:/config \
     --read-only --tmpfs /tmp \
     --cap-drop ALL --cap-add DAC_OVERRIDE --cap-add CHOWN \
     --security-opt no-new-privileges:true \
     ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4-web python3 -m captionarr.web --in-container --port=8686 --state=/config/state
   ```

   Open it [from another device](#from-another-device) through SSH or a proxy with HTTPS.

The template uses the `bridge` network and publishes no port, so nothing in the network reaches the container.

## From source

Needed are Python 3.12 or later, and `ffmpeg` and `ffprobe` on the path.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements-speech.txt
export CAPTIONARR_DEVICE=cpu      # only to hear with the processor
python3 -B tools/provision_model.py large-v3-turbo --into models   # or let run_library.py do it
python3 -B tools/check_install.py --model models/large-v3-turbo --state state
```

For an NVIDIA card, [`requirements-speech.txt`](../requirements-speech.txt) names the CUDA 12 libraries that are needed too. Name your OpenRouter key file in `CAPTIONARR_REPAIR_KEY`. Then run these with your own paths, the second one in a terminal that stays open:

```sh
python3 -B tools/read_library.py state --only-add --mixed /media
python3 -B tools/run_library.py state subtitles --model models/large-v3-turbo
```

For the web interface: `pip install -r requirements-web.txt`, build the pages as [Development](DEVELOPMENT.md) says, and run `python3 -m captionarr.web --state state`. `run_library.py state --answer sample`, `all` or `stop` does the same as its buttons.

## A speech model

**`run_library.py` fetches the model that it was told to use, if it is missing and in the table below,** and tries again every 10 minutes if that fails. It never replaces a model that is there, and it fetches none with a speech service on another computer. That computer and `demonstrate_episode.py` need it fetched by hand.

`provision_model.py` does the same by hand, for a computer without a network or for another model. It takes a fixed version and checks the size and SHA-256 of every file. If it fails, nothing is left behind: run it again. `--force` replaces a model, and `--check` proves one that is there.

```sh
python3 -B tools/provision_model.py large-v3-turbo --into models
```

Without a clone, use the image, as in step 1 [on Unraid](#on-unraid), with your own folder.

| Name | Size | Source | Licence |
| --- | ---: | --- | --- |
| `large-v3-turbo` | 1.5 GiB | `dropbox-dash/faster-whisper-large-v3-turbo` | MIT |
| `small` | 464 MiB | `Systran/faster-whisper-small` | MIT, as Whisper is |
| `large-v3` | 2.9 GiB | `Systran/faster-whisper-large-v3` | MIT, as Whisper is. Never loaded in a test here |

`large-v3-turbo` is the default model, and all results were measured with it.

**A second, small model always comes along:** `wav2vec2-base-960h`, 360 MiB, finds where each word begins. It needs up to 2.6 GB of memory while it works and about 40 seconds for an episode. It is fetched by itself too, or by its name:

```sh
python3 -B tools/provision_model.py wav2vec2-base-960h --into models
```

It comes from `Xenova/wav2vec2-base-960h`, which names no licence itself. The model it was made from, `facebook/wav2vec2-base-960h`, is under Apache 2.0.

## The key for the repair

A language model at [OpenRouter](https://openrouter.ai) repairs misheard lines. **Without it no subtitle is made.** The pre-releases up to `v0.1.0-pre.4` do not have this step and need no key. An episode of 25 minutes costs about 0.003 dollars. Captionarr stops at 0.05 dollars for an episode, 2 in a day and 10 in 30 days.

1. Make a key at OpenRouter and put some credit on the account.
2. Write the key into `config/openrouter.key`, so that only you can read it.
3. Allow OpenRouter in the [web interface](#the-web-interface). It asks after the first setup, and the page Access can change it later.

The dashboard and the log say it when one of these is missing.

**What leaves the machine: only what you allow on the page Access or in the question after the setup.** OpenRouter gets the lines of the subtitle, the translation of the same moment and the names of the episode, but no title and no file name. There is no telemetry and no update check. `onnxruntime`, which finds the pauses, would report to Microsoft by itself; Captionarr turns that off before it loads it. A missing speech model is fetched from Hugging Face, which sees your address and which model it is.

## The web interface

It is a container of its own, without videos, models or speech:

```sh
docker compose --profile web up -d web
docker compose logs web          # shows the setup code
```

Open <http://127.0.0.1:8686/> on the same computer, type the code and choose a password. A code works once and for an hour; `docker compose restart web` prints a new one until there is a password. Then it asks whether it may use OpenRouter for the repair and look up character names online, and it asks again until you answer. An installation from before this question sees it once after an update. Update the worker and the web interface together, with `docker compose --profile web up -d --build`: an older one cannot read the login of a newer one.

- **It needs a library** in `/config/state`, which the Captionarr container makes at its first start. Until then it tries again, and the log says so.
- **A forgotten password:** `docker compose exec web python3 -m captionarr.access /config/state reset` ends every session and prints a new code.
- **Another port:** `CAPTIONARR_WEB_PORT`.

### From another device

Do not take `127.0.0.1` out of `compose.yaml`: the password would then go through the network readable. Two ways are encrypted:

- `ssh -L 8686:127.0.0.1:8686 SERVER`, and then the same address on the other device.
- A proxy with HTTPS on the same computer that passes requests to `127.0.0.1:8686`. Name its address with `--address=https://captions.example` in `compose.yaml`, with the port if the browser shows one. The proxy has to pass on the `Host` that was asked for, as Caddy does by itself; nginx needs `proxy_set_header Host $http_host;` and `proxy_buffering off;`. A proxy in another container cannot reach `127.0.0.1` of the computer.

### Posters

They come from your own Jellyfin, Sonarr or Radarr. Any one is enough, and Captionarr only reads there.

1. Name the address in `.env`, for example `CAPTIONARR_JELLYFIN=http://192.168.1.20:8096`. The others are `CAPTIONARR_SONARR` and `CAPTIONARR_RADARR`. Plain `http` works for addresses of the home network only.
2. Write its API key into `config/jellyfin.key`, `config/sonarr.key` or `config/radarr.key`, so that only you can read it.
3. Restart the web interface, and allow the service on the page Access.

A show without a certain match, by its public number or by title and year, has no poster.

## Make the library

**With `v0.1.0-pre.2` or older** there is no page for step 1. Name the folder with the command under "Without the page" first.

1. **Name your folders** on the page Library, under "Your folders": the folder that you gave the container as `/media`, or folders directly in it. Captionarr counts the videos and changes nothing.
2. **"Make one sample"** on the dashboard makes one subtitle and stops. The dashboard says before that if something is missing.
3. **Look at the sample.** It lies in `config/subtitles`, under the whole path of its video.
4. **"Go on with all"** makes the others, also for videos that you add later. "Stop" ends it after the episode that it is at. The answer is kept over a restart.

Say what each folder holds. **This cannot be taken back on the page:**

- **"Other films or shows too"** (`--mixed FOLDER`): only what is known to be anime is read. The rest is left out, or asked about.
- **"Only anime"** (`--anime FOLDER`): everything in it counts as anime. Do not use it for a mixed folder.

No library folder may lie inside another, and a folder keeps its kind. A new folder in `/media` is on the list once Captionarr starts again, or while it works.

**Why a video has no subtitle** is on the page Library, with the number of videos for each reason. The page Questions shows what waits for your answer: unclear names, which sound is the English dub, and shows that may not be anime.

**Names of characters** are often misheard. If you allow Wikidata, Anime News Network and AniList on the page Access, Captionarr looks up the names of your shows. AniList gets the title of a show that has no number there. For a large library this can take an hour or two, once. In the development version, the results are suggestions on the show's page. Choose **Use spelling** to accept a suggestion or **Correct** to enter another spelling. Only spellings you choose can prompt a second hearing. This also works with lookup off. A translation helps select those names but no longer chooses between two hearings. A subtitle that is there already stays as it is. Places, groups and terms are only in the fan wiki of a show. That one is a permission of its own on the page Access, for an installation with one user, because the terms of Fandom forbid programs that read it. Captionarr then finds the wiki by itself. If a name was found in a wrong spelling, open its show in the Library: under Names you can correct it or leave it out.

**Subtitles next to the videos,** where a player looks for them: put `--beside` in place of `/config/subtitles` in the `command` of `compose.yaml` (on Unraid in "Post Arguments"), and give the container the videos without `:ro`. `remove_subtitles.py /config/state --remove` takes back every one that nobody changed.

**Without the page,** or for a folder that lies deeper, use this command. On Unraid, run the part from `python3` on in the console of the Captionarr container. Both kinds can be given more than once:

```sh
docker compose exec captionarr python3 -B tools/read_library.py /config/state --only-add --anime /media/tv/anime --mixed /media/films
```

The questions can be answered there too. The lists name your shows, so keep them private, and each command explains itself with `--help`:

| Command | For | Example |
| --- | --- | --- |
| `answer_questions.py /config/state` | Shows. With `--show 12` the episodes of that show, and the numbers are then theirs | `--make 12`, `--leave 12`, `--show 12 --make 41` |
| `name_videos.py /config/state` | Videos with an unclear name | `--is 41 12 S01E05`, `--new 41 "Paper Boats (2019)" film` |
| `choose_sound.py /config/state` | Which sound is the dub | `--use 41 2` |

`--undo` takes an answer back in all three. The numbers of shows, as the 12 in `--is 41 12`, come from `answer_questions.py --shows`.

## Hear on another computer

Captionarr can run where the videos are and hear on another computer of yours that has a graphics card. Only the sound goes there, in pieces, and the names of characters.

**On the computer with the card,** from a clone, with a [model](#a-speech-model) and the NVIDIA Container Toolkit, put its address in your network into `.env` beside `compose.yaml`:

```sh
CAPTIONARR_EAR=192.168.1.20
```

```sh
mkdir -p models config
docker compose --profile ear up -d ear
docker compose logs ear
```

The first start makes the key file `config/speech.key`. The container runs as user 1000; if `config` belongs to another one, name it with `CAPTIONARR_USER=1001:1001`. `docker compose up -d` without a name also starts the container that works on episodes, which is not needed there. Without a container: `python3 -m captionarr.ear models/large-v3-turbo --key speech.key --listen 192.168.1.20`, and the firewall has to let the other computer in at port 8687.

**On the computer with the videos:**

1. Copy the key file to `config/speech.key`, so that only you can read it.
2. Put `CAPTIONARR_SPEECH=http://192.168.1.20:8687` into `.env`. Without a container, `CAPTIONARR_SPEECH_KEY` names the key file. No model is needed here any more.
3. Run `docker compose up -d`, start the [web interface](#the-web-interface), and allow "Your own speech service" on its page Access.

What to know:

- **Readable in your network:** with `http://`, whoever can listen there can read the sound, the words and the names. The key is never sent. For encryption, put a proxy with HTTPS on the computer with the card and use its `https://` address. `http://` works only with private addresses.
- **The firewall:** Docker can open a published port although the firewall says otherwise. So assume that every device in your network can reach port 8687; the key is what keeps them out. **Do not open the port to the internet.** Eight connections that say nothing keep others out for a while.
- **If the service is away, busy or has another model now,** the work waits and goes on by itself. It never hears on the computer with the videos instead.
- **"refused"** means that the two keys differ, and **"clock"** that the clocks are more than five minutes apart. These do not pass by themselves.

## Say whether it works

`check_install.py` says whether every part is there. The container's healthcheck runs it too. The exit status is 1 if a line says `missing`, and the line names what to do. It does not load the model.

```sh
docker compose exec captionarr python3 -B tools/check_install.py --model /models/large-v3-turbo --state /config/state
```

| Line | What to do |
| --- | --- |
| `the model has no tokenizer.json`, `the model's model.bin is empty` | Fetch the model again, or point `--model` at the right folder |
| `the model's model.bin has … bytes where its record says …`, `the record of … cannot be read` | Fetch it again with `--force` |
| `there is no model folder at wav2vec2-base-960h; …` | Fetch the small model by its name |
| `a file cannot be used: record.db: …` | The record or the login is damaged. Move the named file away; without `access.db` the login has to be set up again |
| `the state folder cannot be written` | Give the folder to the user that runs Captionarr |

A made-up episode proves that the parts work together:

```sh
docker compose exec captionarr python3 -m tests.fixtures.episodes.generate /config/episodes
docker compose exec captionarr python3 -B tools/demonstrate_episode.py \
    /config/episodes/no-translation/episode.mkv /config/run --model /models/large-v3-turbo
```

It ends with `done`, or with `coverage` and exit status 1 if the recogniser hears no word. **Both prove the installation:** the episode has tones and no speech, so any word in it is invented. Use a new folder for another video.

## Upgrading and rolling back

A newer Captionarr moves the database forward when it first opens it. An older version refuses that database ("a newer Captionarr wrote this database"), so the image tag alone is not a rollback. Before changing a tag:

1. Stop **all** Captionarr containers (the normal one and the web interface).
2. Copy the whole Config folder (`/config`, including `state/`) somewhere safe.
3. Pull the new tag, or build again, and recreate the containers.

To go back: stop the containers, **move the current Config folder away** (it can hold files of the newer database), then put the copied folder in its place, and recreate the old tag.

## Where things live

| Path | Holds |
| --- | --- |
| `models/<name>/`, `models/<name>.json` | The model as it was published, and the record of its files. Written at the first start or by `provision_model.py` |
| `config/state/` | The database, with what was heard and what was spent |
| `config/state/access.db` | The login and the permissions, as hashes where that is possible. **Not in a backup,** so set it up again after a restore |
| `config/state/record.db` | What was done with the login, with sharing and with the questions. Lines are only added |
| `config/subtitles/` | The finished subtitles, unless they go next to the videos |
| the media folder | Your videos. They are never changed |

## Licence and source

Captionarr is licensed under **GPL-3.0-only**; the licence is in every image at `/app/LICENSE`, and each image carries
the labels `org.opencontainers.image.source`, `.revision`, `.version` and `.licenses`.

The normal and GPU images include Debian trixie's `ffmpeg` package (7.1.6), which is under the GPL; its corresponding
source is the Debian source package `ffmpeg`, at <https://sources.debian.org/src/ffmpeg/> (or
`https://packages.debian.org/source/trixie/ffmpeg`). The speech packages also include PyAV (`av` 19.1.0, pinned in
`requirements-speech.txt`), which carries its own libraries under `site-packages/av.libs`: FFmpeg's, which report the
LGPL version 3 or later, and among others `libx264` and `libx265`, which are under the GPL. They come from the build
[pyav-ffmpeg 9.1-2](https://github.com/PyAV-Org/pyav-ffmpeg/tree/9.1-2), whose sources are:

- FFmpeg 9.1: <https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz>
- x264, commit `0480cb05fa188d37ae87e8f4fd8f1aea3711f7ee`:
  <https://code.videolan.org/videolan/x264/-/archive/0480cb05fa188d37ae87e8f4fd8f1aea3711f7ee/x264-0480cb05fa188d37ae87e8f4fd8f1aea3711f7ee.tar.bz2>
- x265 4.3: <https://github.com/Multicorewareinc/x265/releases/download/4.3/x265_4.3.tar.gz>
- the build scripts, the patches applied to them, and the address and checksum of every other library in that folder:
  [`scripts/pkg.py`](https://github.com/PyAV-Org/pyav-ffmpeg/blob/9.1-2/scripts/pkg.py) and
  [`patches`](https://github.com/PyAV-Org/pyav-ffmpeg/tree/9.1-2/patches)

Releases after `v0.1.0-pre.1` come with a copy of these, so they do not depend on those addresses:
`captionarr-sources-libraries.tar` (the archives above, all others named in `pkg.py`, the build scripts and PyAV
itself; about 130 MB) and `SHA256SUMS`. To make it yourself:

```sh
python3 -B tools/collect_sources.py sources
```

One of the archives, the LAME fork `bwlame` 4.1.0 (LGPL), is kept in [`third_party`](../third_party): its project was
deleted. Its SHA-256 is the one that the build above names.

Not in the copy: Debian's packages in both images, whose sources Debian publishes at <https://sources.debian.org> and
keeps in every version at <https://snapshot.debian.org>; `ctranslate2`'s own build of GCC's `libgomp` (GPL with the
runtime library exception); and the packages of the web page.

PyAV's Python metadata names only BSD-3-Clause, so these bundled libraries are named separately here. The web image has
neither FFmpeg nor the speech packages. The local GPU target additionally installs NVIDIA's cuBLAS and cuDNN wheels,
whose licences remain with NVIDIA; the GPU image is not published in the first pre-release pending a written licence
reading.
