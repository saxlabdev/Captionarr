#!/usr/bin/env python3
"""Says how much space the copies take up that an interrupted delivery left behind and nobody could prove to be ours.

    python3 -B tools/show_leftovers.py /config/state

Captionarr keeps such a file, because it may hold somebody's work. This only looks: it deletes nothing and changes
nothing. ``--places`` also names the files, so that a person can look at one and delete it. That output is private.
"""

from __future__ import annotations

import argparse
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from captionarr import publish, views  # noqa: E402


def summary(found) -> str:
    if not found:
        return "No unproven copy is kept."
    kept = [one.size for one in found if one.state == "kept"]
    gone, unknown = (sum(one.state == state for one in found) for state in ("gone", "unknown"))
    copies = "1 unproven copy is kept and takes" if len(kept) == 1 else f"{len(kept)} unproven copies are kept and take"
    lines = [f"{copies} up {sum(kept):,} bytes."]
    if gone:
        lines.append(f"{gone} {'has' if gone == 1 else 'have'} no file at the recorded place.")
    if unknown:
        lines.append(f"{unknown} cannot be looked at, so the space may be more.")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("state", type=pathlib.Path, help="the folder where Captionarr keeps what it knows")
    parser.add_argument("--places", action="store_true", help="also name the files; do not share that output")
    args = parser.parse_args(argv)
    if not (args.state / "state.db").is_file():
        print("There is no Captionarr in this folder.", file=sys.stderr)
        return 1
    try:
        found = views.ask(args.state, publish.leftovers)
    except sqlite3.Error as error:
        print(f"The library cannot be read: {error}", file=sys.stderr)
        return 1
    print(summary(found))
    if args.places:
        for one in found:
            print(f"{one.state}: {one.path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
