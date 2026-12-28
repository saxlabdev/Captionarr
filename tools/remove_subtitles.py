#!/usr/bin/env python3
"""Takes back the subtitles that ``make_subtitles.py --beside`` put next to the videos of a library.

    python3 -B tools/remove_subtitles.py /config/state
    python3 -B tools/remove_subtitles.py /config/state --remove

Without ``--remove`` it only counts. A subtitle is deleted only if it is byte for byte the one that Captionarr put
there. One that somebody edited or replaced stays, and so does every other file. What was heard is kept, so the next
``make_subtitles.py --beside`` puts them there again without hearing the videos a second time.

A subtitle that was renamed together with its video is not found, and stays. The printed lines hold no names.
"""

from __future__ import annotations

import argparse
import collections
import os
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from captionarr import publish  # noqa: E402
from captionarr.store import Store, StoreError  # noqa: E402

SAID = {
    "ours": "can be taken back with --remove",
    "removed": "were taken back",
    "changed": "stay, because they were edited or replaced",
    "gone": "are no longer where they were put",
    "unknown": "stay, because they cannot be read or deleted now",
    "unfinished": "stay, because a run is still writing them, or was stopped",
}


def placed(store: Store) -> list[str]:
    """Where a subtitle was put into a library folder."""
    tops = [os.path.join(os.fsdecode(path), "") for (path,) in store.db.execute("SELECT path FROM root")]
    rows = store.db.execute("SELECT DISTINCT destination FROM delivery WHERE state = 'verified' ORDER BY destination")
    return [d for (d,) in rows if d.lower().endswith(publish.SUBTITLE_SUFFIXES) and d.startswith(tuple(tops))]


def go_through(store: Store, remove: bool) -> collections.Counter:
    """How many of them ended how. One that cannot be deleted does not stop the others."""
    found = collections.Counter()
    for destination in placed(store):
        try:
            found[(publish.take_back if remove else publish.standing)(store, destination)] += 1
        except OSError:
            found["unknown"] += 1
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("state", type=pathlib.Path, help="the state folder of read_library.py")
    parser.add_argument("--remove", action="store_true", help="delete those that are unchanged")
    args = parser.parse_args(argv)
    try:
        if not (args.state / "state.db").is_file():
            raise StoreError("there is no library in this state folder; read_library.py makes one")
        with Store(args.state) as store:
            found = go_through(store, args.remove)
    except (StoreError, sqlite3.Error, OSError) as error:
        print(f"Stopped: {error.strerror if isinstance(error, OSError) else error}", file=sys.stderr)
        return 1
    print(f"Subtitles put next to videos: {sum(found.values())}")
    for state, words in SAID.items():
        if found[state]:
            print(f"{found[state]:6}  {words}")
    return 1 if args.remove and found["unknown"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
