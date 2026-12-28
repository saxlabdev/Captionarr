"""Lists the videos whose names do not say which episode they are, and takes your answers. It opens no video.

    python3 -B tools/name_videos.py /config/state
    python3 -B tools/name_videos.py /config/state --is 41 12 S01E05
    python3 -B tools/name_videos.py /config/state --new 41 "Paper Boats (2019)" film --leave 42

The first number is always that of the video in the list. An answer is for this one file. If another takes its
place, or it changes or moves, Captionarr asks again.

``--is``     it is this episode of a show that is known. ``answer_questions.py --shows`` lists the numbers of the shows.
``--new``    the same for a show or film that is not known yet, with its title and, if you like, the year.
``--leave``  leave it out.
``--undo``   take the answer back, so that Captionarr asks again.

An episode is ``S01E05``, ``S01E05-E06`` for two in one file, ``S00E02`` or ``"OVA 1"`` for a special, ``E12`` without
seasons, or ``film``.

Run ``read_library.py`` after it. **The list names your library, so it is private.**
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from captionarr import library, naming  # noqa: E402
from captionarr.store import Store, StoreError  # noqa: E402
from tools.answer_questions import WHY, _name, _now, _place  # noqa: E402
from tools.choose_sound import _plain  # noqa: E402


def listed(store: Store) -> str:
    found = library.unnamed(store)
    asking = [one for one in found if not one.answer]
    out = ["Private: this list names your library.", "", f"Unclear names: {len(asking)}"]
    out += [f"{one.number:6}  {_plain(one.name)}: {WHY[one.now[1]]}" for one in asking]
    if answered := [one for one in found if one.answer]:
        out += ["", "Answered"]
    for one in answered:
        what = "leave out" if one.answer == "off" else f"{_plain(_name(one))} {_place(one)}, {_now(*one.now)}"
        out.append(f"{one.number:6}  {_plain(one.name)}: {what}")
    return "\n".join(out)


def _number(text: str, otherwise: str) -> int:
    if not (text.isascii() and text.isdigit()):
        raise StoreError(otherwise)
    return int(text)


def answer(store: Store, known, new, leave, undo) -> None:
    """All or nothing: what makes no sense is noticed before the first answer is kept."""
    given = []
    for video, show, episode in known:
        why = "--is takes the number of a video and of a show, and then the episode"
        given.append((_number(video, why), _number(show, why), episode))
    for video, title, episode in new:
        number = _number(video, "--new takes the number of a video, a title and the episode")
        if (named := naming.title(title)) is None:
            raise StoreError(f"{number} needs a title that can be printed, with a letter or digit in it")
        given.append((number, named, episode))
    answers = {}
    for number, *what in [*given, *((n, "off") for n in leave), *((n, "open") for n in undo)]:
        if number in answers:
            raise StoreError(f"{number} has two answers")
        answers[number] = what[0]
        if len(what) == 2:
            if (place := naming.place(what[1])) is None:
                raise StoreError(f'{number} needs an episode like S01E05, E12, "OVA 1" or film')
            answers[number] = (what[0], *place)
    library.name(store, answers, "operator")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("state", help="the state folder of read_library.py")
    parser.add_argument("--is", dest="known", nargs=3, action="append", default=[],
                        metavar=("NUMBER", "SHOW", "EPISODE"), help="it is this episode of the show with this number")
    parser.add_argument("--new", nargs=3, action="append", default=[], metavar=("NUMBER", "TITLE", "EPISODE"),
                        help="it is this episode of a show or film with this title")
    for name, text in (("leave", "leave these videos out"), ("undo", "take the answers for these videos back")):
        parser.add_argument(f"--{name}", type=int, nargs="+", action="extend", default=[], metavar="N", help=text)
    args = parser.parse_args(argv)
    shown = sys.stdout.encoding or "utf-8"
    try:
        if not os.path.isfile(os.path.join(args.state, "state.db")):
            raise StoreError("there is no library in this state folder; read_library.py makes one")
        with Store(args.state) as store:
            if args.known or args.new or args.leave or args.undo:
                answer(store, args.known, args.new, args.leave, args.undo)
                print("Kept. Run read_library.py now, and make_subtitles.py after it.\n")
            print(listed(store).encode(shown, "backslashreplace").decode(shown))
    except (StoreError, OSError, sqlite3.Error) as error:
        print(f"Stopped: {error.strerror if isinstance(error, OSError) else error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
