"""Finds the videos of a library, reads each once and says which would get a subtitle. It makes none.

    python3 -B tools/read_library.py /config/state --model /models/large-v3-turbo --anime /media/anime --limit 20

It opens every video that belongs here and reads it to its end, one at a time. Where a video has English text, twelve
pieces of 30 seconds are heard to compare it with. Nothing in the folders changes, and nothing is sent
anywhere but to your own speech service, if CAPTIONARR_SPEECH names one. What
was found is kept in the state folder, so the next run goes on where this one stopped, and needs no folders.

``--only-add`` adds the folders and counts their videos, and reads none. run_library.py does that then, once it is told
to. This needs no model.

``--each 1`` reads one video of every show, to see what a library holds. It says nothing certain about the others.

A video is read only once, until its file changes. ``--again unreadable`` reads those with this result once more, for
example after an update of Captionarr. It is only needed for the first of several runs.

What it prints holds no names, so it can be shown to others. ``--names`` writes every video with its state into a new
file for the owner alone.
"""

from __future__ import annotations

import argparse
import collections
import contextlib
import itertools
import os
import pathlib
import sqlite3
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from captionarr import library, recognition, remote, rewrite, speech  # noqa: E402
from captionarr.private import AccessError, Refused  # noqa: E402
from captionarr.store import Store, StoreError  # noqa: E402
from captionarr.whisper import Changed, Missing, Whisper  # noqa: E402
from tools.preview_library import _place, _write  # noqa: E402


class NoFolder(StoreError):
    """Nothing was named yet."""


def _add(store: Store, folders) -> None:
    """Adds those that are new. One that is there already has to be of the same kind."""
    known = dict(_folders(store.db))
    for folder, kind in folders:
        place = os.path.realpath(folder)
        if known.get(place, kind) != kind:
            raise StoreError("one of these folders was added before as the other kind")
        if place not in known:
            library.add(store, place, kind)


def _folders(db) -> list[tuple[str, str]]:
    return [(os.fsdecode(path), kind) for path, kind in db.execute("SELECT path, kind FROM root")]


def _outside(state: str, folders, out: str | None = None) -> None:
    """Asked before the state folder is opened, because opening makes one that is not there. If it is new, only the
    folders that are named now can be known. ``out`` is asked about in place of the state folder."""
    place = os.path.realpath(state)
    path = pathlib.Path(place, "state.db")
    if path.exists():
        # Without "immutable", SQLite would leave two files beside it. With changes in one of them it has to read that.
        how = "mode=ro" if os.path.exists(f"{path}-wal") else "mode=ro&immutable=1"
        with contextlib.closing(sqlite3.connect(f"{path.as_uri()}?{how}", uri=True)) as db:
            with contextlib.suppress(sqlite3.OperationalError):  # an older version, which knows no folders
                folders = folders + _folders(db)
    if not folders:
        raise NoFolder("there is no library folder yet; name one with --anime or --mixed")
    for folder, _ in folders:
        top = os.path.realpath(folder)
        if os.path.commonpath([top, out or place]) == top:
            raise StoreError(f"the {'output' if out else 'state'} folder must not lie in a library folder")


def read(store: Store, recognizer, limit: int | None, each: int | None, say, wait=time.sleep) -> None:
    """Two rounds: a file that is seen for the first time has to stay the same for a minute before it is read."""

    def hear(source, position, path, seen, spans):
        found = speech.transcribe(store, source, position, path, seen, recognizer, spans=spans)
        return recognition.words_of(store, found)

    done, tried, told = 0, set(), []
    for last in (False, True):
        swept = library.sweep(store)
        say(f"{swept.videos} videos, {len(swept.away)} library folders away, {swept.closed} folders cannot be read")
        started = time.monotonic()
        left = None if limit is None else limit - done
        for one in itertools.islice(library.look_all(store, hear, tried=tried, each=each, tell=told.append), left):
            done += 1
            say(f"{done}: {one.state}, {one.reason}, {time.monotonic() - started:.1f} seconds{_matches(told)}")
            told.clear()
            started = time.monotonic()
        if last or done == limit or not any(f.reason == "still_copying" for f in library.files(store)):
            return
        say("waiting a minute, to see whether the new files stay the same")
        wait(library.SETTLED + 1)


def _matches(told) -> str:
    """How much of each English text is what was heard. Rounded down, so that a limit is not shown as reached."""
    shares = [f"{int(v.share * 100 + 1e-9)}%" for d in told for v in d.verdicts if v.share is not None]
    return f", English text matches {' '.join(shares)}" if shares else ""


def summary(store: Store) -> str:
    found = collections.Counter((f.state, f.reason) for f in library.files(store))
    return "\n".join(f"{n:7}  {state}, {reason}" for (state, reason), n in found.most_common())


def names(store: Store) -> str:
    lines = sorted(f"{f.state}, {f.reason}: {f.path}" for f in library.files(store))
    return "\n".join(["Private: this file names your library.", "", *lines]) + "\n"


def slow(recognizer) -> None:
    if getattr(recognizer, "device", None) == "cpu":
        print("The processor hears, as chosen. A graphics card is much faster.", file=sys.stderr)


STOPS = (Refused, rewrite.Stopped, StoreError, Changed, Missing, remote.Away, AccessError, OSError, sqlite3.Error)


def why(error) -> str:
    """Why a run cannot go on, without a path."""
    if isinstance(error, Refused):
        return "the speech service has to be allowed first, on the page Access of this library"
    return str(error.strerror if isinstance(error, OSError) else error)


def stopped(error) -> int:
    print(f"Stopped: {why(error)}", file=sys.stderr)
    return 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("state", help="the folder where Captionarr keeps what it knows, outside every library folder")
    parser.add_argument("--model", help="folder of a faster-whisper model. Not used with CAPTIONARR_SPEECH")
    parser.add_argument("--anime", action="append", default=[], metavar="FOLDER", help="holds only anime")
    parser.add_argument("--mixed", action="append", default=[], metavar="FOLDER", help="holds other films or shows too")
    parser.add_argument("--only-add", action="store_true", help="add these folders and read no video")
    parser.add_argument("--limit", type=int, metavar="N", help="stop after N videos")
    parser.add_argument("--each", type=int, metavar="N", help="at most N videos of each show, with earlier runs")
    parser.add_argument("--again", action="append", default=[], metavar="REASON", help="read these results again")
    parser.add_argument("--names", metavar="FILE", help="write what was found into this new, private file")
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit is at least 1")
    if args.each is not None and args.each < 1:
        parser.error("--each is at least 1")
    try:
        if remote.address() is None and not (args.model or args.only_add):
            parser.error("--model is needed without CAPTIONARR_SPEECH")
    except ValueError as error:
        parser.error(str(error))
    given = [(f, "anime") for f in args.anime] + [(f, "mixed") for f in args.mixed]
    shown = sys.stdout.encoding or "utf-8"

    def say(text):
        print(text.encode(shown, "backslashreplace").decode(shown), flush=True)

    try:
        _outside(args.state, given)
        if args.only_add:
            with Store(args.state) as store:
                _add(store, given)
                swept = library.sweep(store)
            say(f"{swept.videos} videos, {len(swept.away)} library folders away, {swept.closed} folders cannot be read")
            return 0
        recognizer = remote.chosen(args.state, lambda: Whisper(args.model))()
        slow(recognizer)
        try:
            recognizer.request()  # a model that is not there is said now, and not after the first hour
        except Refused:  # the page where a speech service is allowed needs a library
            with Store(args.state) as store:
                _add(store, given)
            raise
        with Store(args.state) as store:
            _add(store, given)
            for reason in args.again:
                say(f"{library.read_again(store, reason)} videos with {reason} are read again")
            place, code = args.names and _place(args.names, _folders(store.db)), 0
            try:
                read(store, recognizer, args.limit, args.each, say)
            except KeyboardInterrupt:
                say("stopped; the next run goes on from here")
                code = 130
            say("\n" + summary(store))
            if place:
                _write(place, names(store))
            return code
    except STOPS as error:
        return stopped(error)


if __name__ == "__main__":
    raise SystemExit(main())
