"""Lists what Captionarr has to ask about the shows of a library, and takes your answers. It opens no video.

    python3 -B tools/answer_questions.py /config/state
    python3 -B tools/answer_questions.py /config/state --make 12 14 --leave 3

The numbers are those of the list. An answer is for the whole show, with every episode that comes later:

``--make``   make subtitles. Where it is unclear whether a show has captions of its dub already, this is also for its
             episodes that do have them.
``--leave``  leave the show out.
``--undo``   take the answer back, so that Captionarr asks again.

``make_subtitles.py`` then makes the subtitles. **The list names your library, so it is private.**
"""

from __future__ import annotations

import argparse
import collections
import os
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from captionarr import library  # noqa: E402
from captionarr.store import Store, StoreError  # noqa: E402

WHY = {
    "captions_doubtful": "may have captions of its English dub already",
    "captions_beside": "a subtitle file beside it matches the English dub",
    "is_it_anime": "is it anime?",
    "performance_unknown": "it is unclear which English sound to use",
    "audio_unclear": "no sound says that it is English",
    "chosen_dub_missing": "the sound that was chosen is not in this file",
    "other_episode": "the same picture is known as another episode",
}
GIVEN = {"on": "make subtitles, also with official captions", "belongs": "make subtitles", "off": "leave out"}


def _name(one) -> str:
    return " ".join(one.title.split()) + (f" ({one.year})" if one.year else "")


def _videos(n: int) -> str:
    return f"{n} video{'' if n == 1 else 's'}"


def listed(store: Store) -> str:
    found = library.questions(store)
    out = ["Private: this list names your library."]
    asking = [one for one in found if one.open]
    out += ["", f"Open questions: {len(asking)}"]
    for one in asking:
        why = "; ".join(f"{WHY.get(reason, reason)} ({_videos(n)})" for reason, n in one.open.items())
        out.append(f"{one.show:6}  {_name(one)}: {why}")
        if one.yes == "on" and one.official:
            out.append(f"        --make is also for {_videos(one.official)} of it with official captions")
        if any(reason in library.SOUND for reason in one.open):
            out.append("        choose_sound.py lists the sounds and takes your choice")
        elif one.yes is None:
            out.append("        only --leave helps here, for now")
    if answered := [one for one in found if one.answer]:
        out += ["", "Answered"]
        out += [f"{one.show:6}  {_name(one)}: {GIVEN[one.answer]}" for one in answered]
    names = collections.Counter(f.reason for f in library.files(store) if f.reason in ("which_episode", "which_show"))
    if names:
        out += ["", f"{_videos(names.total())} with an unclear name cannot be answered here. Rename the file."]
    return "\n".join(out)


def answer(store: Store, make, leave, undo) -> None:
    """All or nothing: a number that is wrong is noticed before the first answer is kept."""
    known, given = {one.show: one for one in library.questions(store)}, {}
    for shows, what in ((make, "make"), (leave, "off"), (undo, "open")):
        for show in shows:
            if show not in known:
                raise StoreError(f"{show} is not in the list")
            if show in given:
                raise StoreError(f"{show} has two answers")
            given[show] = known[show].yes if what == "make" else what
            if given[show] is None:
                raise StoreError(f"--make cannot settle the question about {show}")
    for show, what in given.items():
        library.choose(store, what, "operator", show=show)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("state", help="the state folder of read_library.py")
    for name, text in (("make", "make subtitles for these shows"), ("leave", "leave these shows out"),
                       ("undo", "take the answers for these shows back")):  # fmt: skip
        parser.add_argument(f"--{name}", type=int, nargs="+", action="extend", default=[], metavar="N", help=text)
    args = parser.parse_args(argv)
    shown = sys.stdout.encoding or "utf-8"
    try:
        if not os.path.isfile(os.path.join(args.state, "state.db")):
            raise StoreError("there is no library in this state folder; read_library.py makes one")
        with Store(args.state) as store:
            answer(store, args.make, args.leave, args.undo)
            print(listed(store).encode(shown, "backslashreplace").decode(shown))
    except (StoreError, OSError, sqlite3.Error) as error:
        print(f"Stopped: {error.strerror if isinstance(error, OSError) else error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
