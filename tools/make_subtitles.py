"""Makes the subtitles of a few videos that ``read_library.py`` found ready, into a folder of their own.

    python3 -B tools/make_subtitles.py /config/state /config/subtitles --model /models/large-v3-turbo --each 1 --limit 5

It takes videos that have an English dub and no captions of it, and those of the shows that you chose with
``answer_questions.py``. It does the same with each as ``demonstrate_episode.py``. The library folders are only
read. A subtitle has the name of its video, in the same folders below the output folder, so it can be opened with the
video in a player.

A video that has its subtitle there already is not done again. ``--each 1`` makes one for every show, and what is there
already counts. What was heard is kept in the state folder, so a run that was stopped goes on. The episode it was at is
held for up to 15 minutes, in case the other run is still alive.

``--signs`` adds what a translated track in the video has. To compare, give it another output folder: a subtitle that is
there already stays as it is, and in a new folder nothing is heard again.

What it prints holds no names, so it can be shown to others. The output folder has them.
"""

from __future__ import annotations

import argparse
import collections
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from captionarr import exports, library, remote  # noqa: E402
from captionarr.store import Store, StoreError  # noqa: E402
from captionarr.whisper import Whisper  # noqa: E402
from tools.demonstrate_episode import run  # noqa: E402
from tools.read_library import STOPS, _outside, slow, stopped  # noqa: E402

# Results that the next video would have too. Going on would only open every video for nothing.
FOR_ALL = {
    "away": "the speech service does not answer",
    "busy": "the speech service is busy",
    "changed": "the speech service has another version or model now",
    "permission": "the speech service has to be allowed first, on the page Access of this library",
    "another_worker": "another run is at work, or was stopped less than 15 minutes ago",
}

SHOWN = (
    ("observe", "seconds", " for {} seconds of video"),
    ("speech", "words", ", {} words"),
    ("check", "cues", ", {} subtitles"),
    ("check", "review", ", {} places to review"),
    ("top", "shown", ", {} signs and lyrics"),
)


def _place(out: str, path: str) -> str:
    """The folder for the subtitle of this video. It has the whole path, so two libraries never share a file."""
    return os.path.join(out, os.path.dirname(os.path.abspath(path)).lstrip(os.sep))


def _made(store: Store, out: str) -> set[str]:
    """The subtitles that were delivered below this folder and are still there, without what follows the name."""
    rows = store.db.execute("SELECT DISTINCT destination FROM delivery WHERE state = 'verified'")
    return {d for (d,) in rows if d.startswith(out + os.sep) and os.path.isfile(d)}


def make(store: Store, recognizer, out: str, limit: int | None, each: int | None, say, top=False) -> bool:
    """Whether it came to its end. A video that cannot be done does not stop the others."""
    library.sweep(store)
    ready = [f for f in library.files(store) if f.state == "ready"]
    there = _made(store, out)

    def has(one):
        stem = os.path.join(_place(out, one.path), os.path.splitext(os.path.basename(one.path))[0])
        now = store.db.execute(
            "SELECT source FROM sighting WHERE path = ? AND until IS NULL", (os.fsencode(one.path),)
        ).fetchone()
        old = [exports.published(store, d) for d in there if d.startswith(stem + ".")]
        return any(o and now and o.track.source == now["source"] for o in old)  # and not of a file it took the place of

    done = {f.path for f in ready if has(f)}
    of_show = collections.Counter(f.show for f in ready if f.path in done)
    todo = []
    for one in ready:
        if one.path in done or (each is not None and of_show[one.show] >= each):
            continue
        of_show[one.show] += 1
        todo.append(one)
    todo = todo[:limit]
    say(f"{len(ready)} videos are ready, {len(done)} have their subtitle, {len(todo)} are made now")
    for n, one in enumerate(todo, 1):
        started, found = time.monotonic(), {}
        place = _place(out, one.path)
        os.makedirs(place, exist_ok=True)
        result = run(store, one.path, recognizer, lambda step, **more: found.setdefault(step, more), into=place,
                     signs_too=top, anyway=one.reason == "chosen")  # fmt: skip
        line = f"{n}: {result}, {time.monotonic() - started:.0f} seconds"
        for step, key, words in SHOWN:
            if key in found.get(step, {}):
                line += words.format(found[step][key])
        say(line)
        if result in FOR_ALL:
            say(f"Stopped: {FOR_ALL[result]}")
            return False
    return True


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("state", help="the state folder of read_library.py")
    parser.add_argument("out", help="the folder for the subtitles, outside every library folder")
    parser.add_argument("--model", help="folder of a faster-whisper model. Not used with CAPTIONARR_SPEECH")
    parser.add_argument("--limit", type=int, metavar="N", help="at most N videos in this run")
    parser.add_argument("--each", type=int, metavar="N", help="at most N videos of each show, with earlier runs")
    parser.add_argument("--signs", action="store_true", help="also show translated signs and lyrics at the top")
    args = parser.parse_args(argv)
    for name in ("limit", "each"):
        if getattr(args, name) is not None and getattr(args, name) < 1:
            parser.error(f"--{name} is at least 1")
    try:
        if remote.address() is None and not args.model:
            parser.error("--model is needed without CAPTIONARR_SPEECH")
    except ValueError as error:
        parser.error(str(error))
    try:
        if not os.path.isfile(os.path.join(args.state, "state.db")):
            raise StoreError("there is no library in this state folder; read_library.py makes one")
        _outside(args.state, [])
        out = os.path.realpath(args.out)
        _outside(args.state, [], out)
        recognizer = remote.chosen(args.state, lambda: Whisper(args.model))()
        slow(recognizer)
        recognizer.request()  # a model that is not there is said now
        with Store(args.state) as store:
            whole = make(store, recognizer, out, args.limit, args.each, lambda t: print(t, flush=True), args.signs)
            return 0 if whole else 1
    except KeyboardInterrupt:
        print("stopped; the next run goes on from here", flush=True)
        return 130
    except STOPS as error:
        return stopped(error)


if __name__ == "__main__":
    raise SystemExit(main())
