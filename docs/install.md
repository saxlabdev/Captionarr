# Install from source, the pre-release, or in a container

How to get a working installation on a Linux machine, from source, from pre-release images, or from a local
container, and how to tell that it works. The newest pre-release is **v0.1.0-pre.4**, and its images can be pulled from GHCR.
The NVIDIA image is built locally only. There is no service unit, no stable release and no automatic update yet; [the plan](PLAN.md)
carries those under C41.

Every source command and every number below was run on 24 and 25 December 2026, on a Linux host with Python 3.13.5
and FFmpeg 7.1.6. The container section was built and run on 25 December 2026 in a one-shot container with no
network and the model mounted read-only. The two model entries marked **loaded and heard** were fetched, verified,
loaded through `captionarr/whisper.py` and given audio; the third was fetched and verified but not loaded here.

## What has to be there

| Thing | Why | Checked by |
| --- | --- | --- |
| Python 3.12 or later | the pinned `av` needs it | `python3 --version` |
| `ffmpeg` and `ffprobe` | the episode suite and every audio decode | `tools/check_install.py` |
| `requirements-speech.txt` | speech recognition only; everything else is the standard library | `tools/check_install.py` |
| a model folder | `captionarr/whisper.py` reads a local folder and never downloads | `tools/check_install.py` |

A model is optional for everything except speech: the store, the repair replay, the layout, the exports and the
publication all run without one.

## 1. The programs

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements-speech.txt      # faster-whisper and ctranslate2 (MIT), tokenizers (Apache 2.0), av (BSD)
```

On an NVIDIA card, `requirements-speech.txt` names what CTranslate2 also needs — the CUDA 12 cuBLAS and cuDNN
libraries — and that they have to be findable.

**What hears is your choice.** A graphics card is the default, and if it is not found the work stops and says so.
Without one:

- Let [another computer of yours](#hear-on-another-computer) hear that has a card.
- Or set `CAPTIONARR_DEVICE=cpu` to hear with the processor. It needs nothing extra, but it is much
  slower: about 4 minutes instead of 46 seconds for an episode of 25 minutes on one computer. That is enough for a few
  new episodes, and too slow for a large library. Its words can differ from those of a card.

## 2. A model

`provision_model.py` opens a network connection only when a model is named. It fetches at a **pinned commit**, checks every file against the **size and SHA-256 in the
catalogue**, writes only files the library reads, and puts the record of the fetch beside the folder as
`<name>.json`. Nothing half-built becomes the model: files land in a folder beside the target and move into
place once every one of them has been proven.

```sh
python3 -B tools/provision_model.py --list
python3 -B tools/provision_model.py large-v3-turbo --into models
```

| Name | Size | Files | Source | Licence | Loaded here |
| --- | ---: | ---: | --- | --- | --- |
| `large-v3-turbo` | 1.5 GiB | 5 | `dropbox-dash/faster-whisper-large-v3-turbo` | MIT | **yes, and heard — the default** |
| `small` | 464 MiB | 4 | `Systran/faster-whisper-small` | MIT, as Whisper is | **yes, and heard — offered as a choice** |
| `large-v3` | 2.9 GiB | 5 | `Systran/faster-whisper-large-v3` | MIT, as Whisper is | fetched and verified, not loaded here — offered as a choice |

**A second, small model always comes along:** `wav2vec2-base-960h`, 360 MiB, finds where each word begins. It is fetched
with the first speech model and stands beside it. If you had a speech model before, fetch it by its name:
`python3 -B tools/provision_model.py wav2vec2-base-960h --into models`. The file is from `Xenova/wav2vec2-base-960h`,
which names no licence itself. The model that it was made from, `facebook/wav2vec2-base-960h`, is under Apache 2.0. It
needs up to 2.6 GB of memory while it works, and on one computer about 40 seconds for an episode of 25 minutes.

Two notes on that table, both from mistakes worth keeping:

- **`large-v3` needs five files, not three.** It serves `vocabulary.json` and `preprocessor_config.json` and has
  no `vocabulary.txt`; without the first the library cannot build a tokenizer, and without the second it reads
  80 mel bands where the model wants 128. `small` is the other way round: it has `vocabulary.txt` and needs no
  `preprocessor_config.json`. A test pins both lists so neither can be trimmed back.
- **Turbo is not a Systran repository.** `faster_whisper/utils.py` names
  `mobiuslabsgmbh/faster-whisper-large-v3-turbo` for `large-v3-turbo` and `turbo`, and that address now leads to
  `dropbox-dash/faster-whisper-large-v3-turbo`. `Systran/faster-whisper-large-v3-turbo` answers 401 and is not
  used.

The owner's decisions of 25 December: **`large-v3-turbo` is the default model**, `small` and `large-v3` are
offered as a choice, and nothing is fetched until the user names a model.

```console
$ python3 -B tools/provision_model.py large-v3-turbo --into state/models
3745925472e9eda37ed5cdfc6779b8ed9fe1d95f1508354612eae61120c759d1
$ python3 -B tools/provision_model.py --check large-v3-turbo --into state/models
3745925472e9eda37ed5cdfc6779b8ed9fe1d95f1508354612eae61120c759d1
```

The digest is computed the way `captionarr/whisper.py` computes it — the names and bytes of the files, sorted,
never the location — so both sides say the same thing. That is checked rather than asserted: with the folder in
place, `whisper.Whisper(folder).request().revision` begins `3745925472e9…` for `large-v3-turbo` and `8d64e4da…`
for `small`, exactly the digests the provisioner printed. A test compares the two functions directly.

**Nothing else ever fetches a model.** `whisper.py` loads with `local_files_only`, and a
missing file is an error before anything is loaded rather than a quiet download.

A failed fetch says which file and why — a wrong length, a wrong digest, an HTTP status — and leaves nothing
behind, so the same command run again is the remedy rather than being refused as "already there". With `--force`,
the old model and its record stay until the new ones are in place, and come back if that fails.

## 3. Say whether it works

```console
$ python3 -B tools/check_install.py --model models/large-v3-turbo --state state
ok  ffprobe and ffmpeg are on the path
ok  a model of 1547 MiB, all 5 files there
ok  the model for the start of each word is there
ok  faster-whisper, ctranslate2, tokenizers and onnxruntime are installed
ok  the state folder can be written
```

The exit status is 0 when every line says `ok` and 1 when any says `missing`, which is what a container health
check reads. It loads no model and hashes nothing: it answers "is it there", not "is it any good".

Which files a model needs comes from the record beside its folder, with their sizes, or else from the catalogue
if the folder has a name from there. For any other folder the line says that only three files were looked at.

| Line | What it means | What to do |
| --- | --- | --- |
| `missing: ffmpeg` | a program is not on `PATH` | install FFmpeg, or fix `PATH` |
| `the model has no tokenizer.json` | not a model folder the library accepts | provision it again, or point `--model` at the right folder |
| `the model's model.bin has … bytes where its record says …` | the file was changed or cut short | provision it again with `--force` |
| `the record of … cannot be read` | the file `<name>.json` beside the folder is damaged | provision it again with `--force` |
| `the model's model.bin is empty` | a download that did not finish | provision it again with the same name |
| `there is no model folder at wav2vec2-base-960h; …` | the small model is not beside the speech model | fetch it as the line says |
| `faster_whisper is not installed` | a model was asked for, so speech is expected | `python3 -m pip install -r requirements-speech.txt` |
| `a file cannot be used: record.db: …` | the record or the login is damaged, and nothing sensitive is done without them | move the named file away; without `access.db` the login has to be set up again |
| `the state folder cannot be written` | a run could not keep anything | give the folder to the user that runs Captionarr |

The library line appears only when a model is named. An installation without speech is a valid installation and
should not be told it is broken.

## 4. Prove the whole thing runs

The checks above say the parts are there. This says they work together: one made-up episode, through the whole
pipeline, with the model just fetched. The episode without a translation track goes the whole way and publishes
a subtitle:

```sh
python3 -m tests.fixtures.episodes.generate /tmp/episodes
python3 -B tools/demonstrate_episode.py /tmp/episodes/no-translation/episode.mkv /tmp/run --model models/large-v3-turbo
```

```console
{"at": 0.2, "step": "observe", "source": 1, "audio": 1, "seconds": 20}
{"at": 0.2, "step": "select", "kinds": ["dub"], "outputs": 1, "question": null}
{"at": 0.2, "step": "captions", "verdicts": [], "result": "process", "reason": "no_captions"}
{"at": 1.5, "step": "plan", "output": "subtitle", "work": "decode", "reason": "new", "visible": "nothing"}
{"at": 11.4, "step": "speech", "transcript": 1, "words": 1}
{"at": 11.4, "step": "plan", "output": "subtitle", "work": "correct", "reason": "new", "visible": "nothing"}
{"at": 11.4, "step": "repair", "decisions": 0, "replaced": 0}
{"at": 11.4, "step": "plan", "output": "subtitle", "work": "render", "reason": "new", "visible": "nothing"}
{"at": 11.4, "step": "check", "work": "publish", "reason": "verified", "cues": 1, "review": 0}
{"at": 11.4, "step": "publish", "output": "subtitle", "restored": false}
{"at": 11.4, "step": "plan", "output": "subtitle", "work": "skip", "reason": "current", "visible": "current"}
{"at": 11.7, "step": "playback", "drawn": true, "clean_before": true}
{"at": 11.7, "step": "installed", "output": "subtitle", "current": true, "reason": "current"}
{"at": 11.7, "step": "result", "result": "done"}
```

The exit status is 0 on `done` and 1 otherwise. The run took about twelve seconds here, including loading the
model. It proves the wiring: the state folder is created and migrated, the audio track is seen and selected, the
sound is decoded and heard by a real model, the check accepts the output, the subtitle is published, and playback
draws it.

**Which words come out depends on the machine.** With `large-v3-turbo` this run ended `done`, with one word the
recogniser invented over the tones (one card). On some hosts — and with `small` more often — the recogniser hears
0 words in the tones and the run ends `coverage` with exit status 1. That also proves the installation, and means
**nothing was invented**; it is not a broken install.

**The published subtitle's text is invented.** The made-up episodes encode each word as a tone, so there is no
speech to hear; the recogniser still returns a card of words over the tones (one card, one word in this run).
For this step that is fine — it shows the pipeline runs end to end — but the words mean nothing. It is also a
clean example of the invented text that holds and detection are meant to catch later; nothing in the project
stops it today.

The `stereo` episode has text tracks, and one of them could already be captions of the dub. The check needs at
least 100 heard words to decide that, and these 20 seconds do not have them. So it stops with `captions_doubtful`
and exit status 1:

```console
$ python3 -B tools/demonstrate_episode.py /tmp/episodes/stereo/episode.mkv /tmp/run-stereo --model models/large-v3-turbo
{"at": 0.2, "step": "observe", "source": 1, "audio": 2, "seconds": 20}
{"at": 0.2, "step": "select", "kinds": ["other_language", "dub"], "outputs": 1, "question": null}
{"at": 12.0, "step": "captions", "verdicts": ["doubtful", "doubtful"], "result": "ask", "reason": "captions_doubtful"}
{"at": 12.0, "step": "held", "reason": "captions_doubtful"}
{"at": 12.0, "step": "installed", "output": "subtitle", "current": false, "reason": "nothing"}
{"at": 12.0, "step": "result", "result": "captions_doubtful"}
$ echo $?
1
```

That is the check refusing to guess, not an install failure; the same answer stays visible if a script reads the
exit status.

The folder given to the tool must be new or from an earlier run of the same episode. For another video, use a
new folder.

## The published pre-release

The newest pre-release is **v0.1.0-pre.4**, listed under
[Releases](https://github.com/saxlabdev/Captionarr/releases). It is the normal and web images, which need no login:

- `ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4` — the normal image
- `ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4-web` — the web interface

The images of `v0.1.0-pre.1` were removed. The images carry build provenance attestations, made by the release
workflow. An attestation proves the workflow and the run, not by itself which commit was built; the
built commit is in the image label `org.opencontainers.image.revision`. Verify a digest with
`gh attestation verify oci://ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4 --repo saxlabdev/Captionarr`.

There is no `latest` tag, no stable promise, and the NVIDIA image is **not published** in this pre-release (its
NVIDIA cuBLAS/cuDNN libraries need a licence review; build the `gpu` target locally as below). Pull the normal image
and run it with the three host paths; provision a model into the Models host path first (step 2 above), and set
`CAPTIONARR_DEVICE=cpu` when the machine has no NVIDIA card and no speech service:

```sh
docker pull ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4
docker run -d --name captionarr --init --restart unless-stopped --network none \
  -e CAPTIONARR_MODEL=large-v3-turbo -e CAPTIONARR_DEVICE=cpu \
  -v ./models:/models:ro -v ./config:/config -v ./media:/media:ro \
  ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4 \
  python3 -B tools/run_library.py /config/state /config/subtitles --model /models/large-v3-turbo
```

The web image is started the same way as the [web interface section](#the-web-interface) shows, with its fixed tag:
`ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4-web`.

The release workflow is [`.github/workflows/release.yml`](../.github/workflows/release.yml), on the default branch
`main`. It is started by hand, checks that the named commit is on `next` with green checks, builds and tests both
images without pushing, and pushes the same tested image bytes only when its `push` input is true. The tag and the
push are the owner's decision. The workflow tests the images' labels and licence, runs `check_install.py` and one
made-up episode without a network, makes a library, answers from the web image over HTTP, checks the exact files in
both images, and keeps the file lists. It also collects the [source code](#licence-and-source) of the libraries inside
PyAV and stops if any is missing. What is pushed is public at once. Right after a push, a person
lists the release and attaches the two files of the artifact `sources`. GitHub runs the version of the file on the branch that is chosen at the start, so
the first step refuses every branch but `main`. A change to it on `next` counts after the next promotion of `next` to
`main`.

## Run in a container

The repository carries a `Dockerfile` with three targets — `standard` (the default, and the last stage), `gpu` and
[`web`](#the-web-interface) — and a `compose.yaml`, which can also start the [speech service](#hear-on-another-computer). For development, build from a clone as below; the pre-release images are the same targets. No model is in any image: models live in
the `/models` volume, and `provision_model.py` is the only code that fetches one.

```sh
docker build -t captionarr .
mkdir -p models config media
python3 -B tools/provision_model.py large-v3-turbo --into models
echo CAPTIONARR_DEVICE=cpu >> .env      # only to hear with the processor, see step 1
docker compose up -d
docker compose ps
```

The healthcheck runs `python3 -B tools/check_install.py --state /config/state --model /models/$CAPTIONARR_MODEL`,
with `CAPTIONARR_MODEL=large-v3-turbo` by default; set it to the model you provisioned. The compose file mounts
`./models` read-only, `./config` writable and `./media` read-only (change these with `CAPTIONARR_MODELS`,
`CAPTIONARR_CONFIG` and `CAPTIONARR_MEDIA`). It needs a network for [the repair of the lines](#the-key-for-the-repair).

The container runs `run_library.py`, which waits until you have [named your folders](#make-the-library) and asked for a
sample. `docker compose logs captionarr` shows what it waits for, without names. Subtitles go into
`/config/subtitles`. Other tools run through `docker compose exec`, for example to prove the installation:

```sh
docker compose exec captionarr python3 -B tools/check_install.py --model /models/large-v3-turbo --state /config/state
docker compose exec captionarr python3 -m tests.fixtures.episodes.generate /config/episodes
docker compose exec captionarr python3 -B tools/demonstrate_episode.py \
    /config/episodes/no-translation/episode.mkv /config/run --model /models/large-v3-turbo
```

The last command ends `done` (exit 0) or, if the recogniser hears no word in the tones, `coverage` (exit 1) —
both prove the installation, as step 4 explains. For an NVIDIA machine, the owner has decided on two images, the
normal one and an NVIDIA one: `docker build -t captionarr:gpu --target gpu .` adds `nvidia-cublas-cu12`
and `nvidia-cudnn-cu12` (CUDA 12 and cuDNN 9), and the commented lines in `compose.yaml` show how to select it.
The NVIDIA image is not published in the first pre-release; building it locally is as above.

The container runs as root for now, so the host's `config` folder is written as root; a non-root user is still to
come. The base image digest and the direct requirements are pinned; transitive packages and Debian's `ffmpeg`
are not pinned yet.

### The key for the repair

A language model at [OpenRouter](https://openrouter.ai) repairs misheard lines. **Without it no subtitle is made.** An
episode of 25 minutes costs about 0.003 dollars, and Captionarr stops at 0.05 dollars for an episode, 2 in a day and 10 in
30 days. The pre-releases so far do not have this step.

1. Make a key at OpenRouter and put some credit on the account.
2. Write the key into `config/openrouter.key`, so that only you can read it. From source, name the file in
   `CAPTIONARR_REPAIR_KEY`.
3. Allow OpenRouter on the page Access of the [web interface](#the-web-interface).

The dashboard and the log say it when one of these is missing.

**What leaves the machine: only what you allow on the page Access.** OpenRouter gets the lines of the subtitle, the
translation of the same moment and the names of the episode, but no title and no file name. Besides that,
`provision_model.py` fetches a model. No telemetry or update check exists in the code. `onnxruntime`, which finds the pauses,
would report to Microsoft by itself; Captionarr turns that off before it loads it. The container of the web interface needs a network to be
reached. Nothing in its code connects to anywhere, but Docker does not prevent it. Your [own speech service](#hear-on-another-computer) is used only if you name and allow it.

## On Unraid

The repository carries a Community Applications template at [`unraid/captionarr.xml`](../unraid/captionarr.xml). It
names the fixed pre-release tag `ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4`. Add the template in
**Docker → Add Container** and apply it. The template mounts the
same three container paths as `compose.yaml` and the tools:

| Template path | Container path | Mode | What to put there |
| --- | --- | --- | --- |
| Models | `/models` | read-only | the provisioned model folder (`large-v3-turbo` by default) and its record |
| Config | `/config` | read-write | state, the keys and everything Captionarr writes |
| Media | `/media` | read-only | the videos and their subtitles; never changed |

Provision the model into the **Models host folder** before the first start unless you use your own speech service. The
image carries the provisioner, so no Python is needed on the Unraid host; this one command fetches the model and
the container itself never fetches a model, whatever its network:

```sh
docker run --rm -v /mnt/user/appdata/captionarr/models:/models \
    ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4 \
    python3 -B tools/provision_model.py large-v3-turbo --into /models
```

With your own speech service no model is needed at all; set `CAPTIONARR_SPEECH` and put its key in the Config folder
instead (see below). A computer without an NVIDIA card and with no speech service needs `CAPTIONARR_DEVICE=cpu` so the
processor hears; otherwise the healthcheck fails and names the choices. Put [your OpenRouter key](#the-key-for-the-repair)
into `openrouter.key` in the Config folder. The template sets `CAPTIONARR_MODEL=large-v3-turbo` (change it to `small` or `large-v3` if that is
the folder you provisioned), `CAPTIONARR_DEVICE=` (empty by default), `CAPTIONARR_SPEECH=` and `CAPTIONARR_SPEECH_KEY=/config/speech.key`. It uses the
`bridge` network for the repair and your [own speech service](#hear-on-another-computer); with no published ports nothing
can reach the container from the network.
The healthcheck runs `tools/check_install.py` against `/config/state` and `/models/$CAPTIONARR_MODEL`, and `<PostArgs>`
runs the same `run_library.py` command as compose.

For an NVIDIA card, build the GPU target (`docker build -t captionarr:gpu --target gpu .`), change the template's
Repository to `captionarr:gpu`, and add `--runtime=nvidia` and `-e NVIDIA_VISIBLE_DEVICES=all` to its ExtraParams. The
template runs as root for now, as the image does, so files it writes in the Config folder belong to root.

The web interface is its own image (`ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4-web`, or build it locally with
`docker build -t captionarr:web --target web .`). Without Compose on Unraid, start
it with the same settings as `compose.yaml` — only `127.0.0.1` is published, the root filesystem is read-only, and the
same capabilities are dropped/added. Start the Captionarr container first, because it makes the library, and then the web
interface as follows. [Name your folders](#make-the-library) there. With your own speech service, allow it on the page
Access:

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

Leave out `-e CAPTIONARR_SPEECH=...` when you have no own speech service. Reach `127.0.0.1:8686` over an SSH tunnel or a
proxy with HTTPS, as the [web interface section](#the-web-interface) says.

## Upgrading and rolling back

A newer Captionarr moves the database forward the first time it opens it (`store.migrate`). An older version refuses
a newer database ("a newer Captionarr wrote this database"), so the image tag alone is not a rollback. Before
changing a tag:

1. Stop **all** Captionarr containers (the normal one and the web interface).
2. Copy the whole Config folder (`/config`, including `state/`) somewhere safe.
3. Pull the new tag and recreate the containers with the new tag.

To go back: stop the containers, **move the current Config folder away** (it can hold WAL files from the newer
database), then put the copied folder in its place, and recreate the old tag. The first pre-release has no automatic
update; a rebuild from a clone is the same stop → copy → rebuild → recreate sequence.

## Make the library

**With `v0.1.0-pre.2` or older,** there is no page for step 2, and the web interface does not start before a folder is
named. So run the command under "Without the page" below first, and then begin with step 1.

1. **Start the [web interface](#the-web-interface).** It needs the library, which the Captionarr container makes when it
   starts for the first time.
2. **Name your folders** on the page Library, under "Your folders". You can choose the folder that you gave the container
   as `/media`, or folders directly in it. Captionarr then counts the videos. It reads none and changes nothing in your
   folders.
3. **"Make one sample"** on the dashboard makes one subtitle and stops. Before that, the dashboard says if something is
   missing, such as the speech model or a folder that can be written to.
4. **Look at the sample.** It lies in `config/subtitles`, under the whole path of its video.
5. **"Go on with all"** makes the others, also for videos that you add later. The dashboard says how long that takes at
   most, and "Stop" ends it after the episode that it is at. The answer is kept: after a restart it goes on where it was.

Say what each folder holds. This cannot be taken back on the page:

- **"Other films or shows too"** (`--mixed FOLDER`) is for a mixed folder. Only what is known to be anime is read. The
  rest is left out, or counted as `asks, is_it_anime` if that is not clear.
- **"Only anime"** (`--anime FOLDER`) is for a folder with nothing but anime. Everything in it counts as anime, so do
  not use it for a mixed one.

No library folder may lie inside another, and a folder keeps its kind.

**Why a video has no subtitle:** open "Why a video has a subtitle or none" on the page Library. It counts the videos by
reason, such as official captions or an unclear name, and lists those of each.

**Without the page,** or for a folder that lies deeper, use this command. On Unraid, run the part from `python3` on in the
console of the Captionarr container. Both kinds can be given more than once:

```sh
docker compose exec captionarr python3 -B tools/read_library.py /config/state --only-add --anime /media/tv/anime --mixed /media/films
```

**A new folder in `/media`** is on the list once Captionarr starts again, or while it works.

**Subtitles next to the videos,** where a player looks for them: put `--beside` in place of `/config/subtitles` in the
`command` of `compose.yaml` (on Unraid in "Post Arguments"), and give the container the videos without `:ro`.
`remove_subtitles.py /config/state --remove` takes back every one that nobody changed.

**Without a container,** run these in the clone with your own paths, the second one in a terminal that stays open:

```sh
python3 -B tools/read_library.py state --only-add --mixed /media
python3 -B tools/run_library.py state subtitles --model models/large-v3-turbo
```

`run_library.py state --answer sample`, `all` or `stop` does the same as the buttons. To only see what would get a
subtitle, run `read_library.py` with `--model` and without `--only-add`. It reads the videos, with `--limit 20` at most 20 in
each run, and says what it found.

What is counted as `asks` waits for you. The page Questions of the [web interface](#the-web-interface) shows it and takes
your answers. The commands below do the same. `answer_questions.py` lists it by show and
takes your answers, for example `--make 12` or `--leave 12`. With `--show 12` it lists the episodes of that show, and an
answer is for one episode, as in `--show 12 --make 41`. The lists name your shows, so keep them private:

```sh
docker compose exec captionarr python3 -B tools/answer_questions.py /config/state
```

A video whose name does not say which episode it is, or whose name or numbers fit more than one show, is listed
by `name_videos.py`. You need not rename it. With `--is 41 12 S01E05` video 41 is that episode of show 12, whose number
`answer_questions.py --shows` lists. With `--new 41 "Paper Boats (2019)" film` it is a film or show that is not known yet,
`--leave 41` leaves it out, and `--undo 41` takes the answer back. Captionarr reads the video after that, once it goes on with all. This
shows the list:

```sh
docker compose exec captionarr python3 -B tools/name_videos.py /config/state
```

Where it is unclear which sound of a video is the English dub, the page Questions lists the sounds and takes your choice.
`choose_sound.py` does the same. Play the video that it names, and choose with `--use 41 2`: sound 2 for the videos of
number 41. `--undo 41` takes that choice back. The video is read again after either, once Captionarr goes on with all. This
shows the list:

```sh
docker compose exec captionarr python3 -B tools/choose_sound.py /config/state
```

**Names of characters** are often misheard. If you allow Wikidata, Anime News Network and AniList on the page Access of the
[web interface](#the-web-interface), Captionarr first looks up the names of all shows in the library. AniList gets the
title of a show where there is no number for it. For a large library this can take an hour or two, once. Then it hears each episode once more with those that its translation has, and corrects misheard ones. Where the two hearings have other words
too, the translation decides which one fits better. That takes about half a minute more for an
episode on a graphics card and much longer on a processor. Without the permission nothing is asked. A subtitle that is
there already stays as it is.

**Your own names:** the page Library leads to the names of each show. There you can paste a list, for example one that
you copied from a wiki, and correct or leave out what the lookup found. These names also work without the permission,
and they too are used only where the video has an English translation with the name in it.

The lookup needs a network: `CAPTIONARR_NETWORK=bridge` in `.env`.

## Hear on another computer

Captionarr can run where the videos are and hear on another computer of yours that has a graphics card. Only the
sound goes there, in pieces, and the names of characters if you use them. Without the setting nothing connects.

**On the computer with the card**, from a clone, with a [model](#2-a-model) and the NVIDIA Container Toolkit. Put the
address of that computer in your network into `.env` beside `compose.yaml`:

```sh
CAPTIONARR_EAR=192.168.1.20
```

```sh
mkdir -p models config
docker compose --profile ear up -d ear
docker compose logs ear
```

The first start makes the key file `config/speech.key`. Without `CAPTIONARR_EAR` only that computer itself can reach the
service. The container runs as user 1000; if `config` belongs to another one, name it with `CAPTIONARR_USER=1001:1001`. It gets no
media. `docker compose up -d` without a name also starts the container that works on episodes, which is not needed there.

**The firewall:** Docker can open a published port although the firewall of that computer says otherwise. So assume that every
device in your network can reach port 8687; the key is what keeps them out.

Without a container, with the [programs](#1-the-programs), the firewall has to let the other computer in at port 8687:

```sh
python3 -m captionarr.ear models/large-v3-turbo --key speech.key --listen 192.168.1.20
```

**On the computer with the videos:** copy the key file to `config/speech.key`, so that only you can read it, and put
this into `.env` beside `compose.yaml`:

```sh
CAPTIONARR_SPEECH=http://192.168.1.20:8687
```

Then, in this order:

1. `docker compose up -d`, and [name your folders](#make-the-library).
2. Start the [web interface](#the-web-interface) with `docker compose --profile web up -d web`, and allow "Your own
   speech service" on its page Access.
3. Ask for a sample on the dashboard.

`--model` is not needed any more, and no model on this computer; the healthcheck looks for the key instead. Without a
container, set `CAPTIONARR_SPEECH` and `CAPTIONARR_SPEECH_KEY`, the path of the key file.

- **Readable in your network:** with `http://`, whoever can listen there can read the sound, the words and the names.
  The key is never sent. For encryption, put a proxy with HTTPS on the computer with the card and use its `https://`
  address. `http://` works only with private addresses.
- **If the service cannot be reached, is busy or has another model now,** the work waits, and what was heard is kept.
  It goes on from there by itself. It never hears on the computer with the videos instead.
- **"refused"** means that the two keys differ, and **"clock"** that the clocks are more than five minutes apart.
  These do not pass by themselves.
- **Do not open the port to the internet.** Without the key nobody can use the service, but eight connections that
  say nothing keep others out for a while.

## The web interface

It shows a library. You [name your folders](#make-the-library) on the page Library and answer on the page Questions. Its
dashboard starts and stops the work of the other container. It is a container of its
own, without media, models or speech, and it starts only when it is asked for:

```sh
docker compose --profile web up -d web
docker compose logs web          # shows the setup code
```

Open <http://127.0.0.1:8686/> on the same computer, type the code and choose a password. A code works once and for an
hour; `docker compose restart web` prints a new one until there is a password. Then it asks once whether it may look up
character names online.

- **Which library.** It shows `/config/state`. A run of `demonstrate_episode.py` keeps its library in a folder of its
  own; for the example above, start with `CAPTIONARR_STATE=/config/run/state`. If the folder has no library, or one of
  another version, the log says so and the container tries again.
- **Its login** is `access.db` in the same folder. It is not in a backup, so set it up again after a restore.
- **What was done** with the login and with sharing is in `record.db`, and on the page Access. A backup takes it along.
- **Sharing** with other services is off, unless you say yes to that question. The page Access changes it later: names
  need Wikidata or AniList, and Anime News Network adds more to Wikidata.
  Captionarr then [corrects misheard names and some other words](#make-the-library) too.
- **A forgotten password:** `docker compose exec web python3 -m captionarr.access /config/state reset` ends every
  session and prints a new code.
- **Another port:** `CAPTIONARR_WEB_PORT`.

**Posters** come from your own Jellyfin, Sonarr or Radarr. Any one of them is enough; Jellyfin's pictures come first.

1. Name the address, for example `CAPTIONARR_JELLYFIN=http://192.168.1.20:8096`, in `.env` beside `compose.yaml`. The
   others are `CAPTIONARR_SONARR` and `CAPTIONARR_RADARR`. Plain `http` works for addresses of the home network only.
2. Write its API key into `config/jellyfin.key`, `config/sonarr.key` or `config/radarr.key`, so that only you can read it.
3. Restart the web interface, and allow the service on the page Access. The page Library says if something is missing.

Captionarr only reads there. A show without a certain match, by its public number or by title and year, has no poster. If the folder of a
show names no year, it needs the number.

**From another device.** Do not take `127.0.0.1` out of `compose.yaml`: the password would then go through the network
readable. Two ways are encrypted:

- `ssh -L 8686:127.0.0.1:8686 SERVER`, and then the same address on the other device.
- A proxy with HTTPS on the same computer that passes requests to `127.0.0.1:8686`. Name its address with
  `--address=https://captions.example` in `compose.yaml`, with the port if the browser shows one. The proxy has to pass on the `Host` that was asked for, as
  Caddy does by itself; nginx needs `proxy_set_header Host $http_host;` and `proxy_buffering off;`. A proxy in another
  container cannot reach `127.0.0.1` of the computer.

Without a container: `pip install -r requirements-web.txt`, build the pages as [Development](DEVELOPMENT.md) says, and
run `python3 -m captionarr.web --state FOLDER`.

## Where things live

| Path | Holds | Written to? |
| --- | --- | --- |
| `models/<name>/` | what the publisher served, unchanged | only by `provision_model.py`, once, in full |
| `models/<name>.json` | the record: repo, commit, digest, each file's size and hash | only by the provisioner |
| `state/` | the database, the cache and the spending ledger | yes, throughout a run |
| `state/access.db` | the login of the web interface, as hashes, and what may be shared | only by the web interface |
| `state/record.db` | what was done with the login and with sharing | only by the web interface, and lines are only added |
| the media folder | the episodes being read | never; media is opened for reading |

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

## Not here yet

The NVIDIA image is not published in the first pre-release; stable releases, a `latest` tag and automatic updates are
still C41's work. The owner decided on 25 December that `large-v3-turbo` is the default model (`small` and
`large-v3` offered as a choice) and that there are two images, the normal one and an NVIDIA one. The normal image
above was built and run on a host with Docker 29.10.2; the GPU target was built and run on an NVIDIA card in
independent review.
