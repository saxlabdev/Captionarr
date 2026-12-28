"""Lists the videos of a library for which it is unclear which sound to use, and takes your choice.

    python3 -B tools/choose_sound.py /config/state
    python3 -B tools/choose_sound.py /config/state --use 41 2
    python3 -B tools/choose_sound.py /config/state --answered
    python3 -B tools/choose_sound.py /config/state --undo 41

``--use 41 2`` takes sound 2 for all videos of number 41. Those are the videos of one show whose files say the same about
their sounds, and one that comes later asks again. Play the video that is named, to hear which one is the English dub.

``--answered`` lists the choices that were made. With ``--use`` it changes one. A subtitle that was made for the other
sound stays until you delete it or the file of the video changes. ``--undo`` takes a choice back, and the videos ask
again once they were read.

It opens no video. Run ``read_library.py`` after it, because whether a video has
captions already depends on its sound. **The list names your library, so it is private.**
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from captionarr import library  # noqa: E402
from captionarr.selection import classify  # noqa: E402
from captionarr.store import Store, StoreError  # noqa: E402
from tools.answer_questions import WHY, _name, _videos  # noqa: E402

KIND = {"commentary": "a commentary", "descriptive": "describes the picture"}


def _plain(text: str) -> str:
    """A title comes from the file, so it may hold anything."""
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def _sound(position: int, audio, chosen) -> str:
    many = "" if audio.channels == 1 else "s"
    line = f"{position + 1}: {audio.language or 'no language'}, {audio.channels} channel{many}"
    if title := _plain(audio.title):
        line += f', "{title}"'
    if kind := KIND.get(classify(audio)[0]):
        line += f", {kind}"
    return line + (" (chosen)" if position in chosen else "")


def listed(store: Store, answered: bool) -> str:
    groups, unread = library.sounds(store, answered)
    out = ["Private: this list names your library.", ""]
    out.append(f"{'Sounds chosen' if answered else 'Sounds to choose'}: {len(groups)}")
    for one in groups:
        example = _plain(os.path.basename(one.videos[0][1]))
        out += ["", f"{one.number:6}  {_plain(_name(one))}: {_videos(len(one.videos))}, for example {example}"]
        if not answered:
            out.append("        " + "; ".join(WHY[reason] for reason in one.reasons))
        out += ["        " + _sound(n, audio, one.chosen) for n, audio in enumerate(one.streams)]
    if unread:
        out += ["", f"{_videos(unread)} {'has' if unread == 1 else 'have'} to be read first. Run read_library.py and list them again."]
    return "\n".join(out)


def use(store: Store, given, answered: bool) -> None:
    """All or nothing: a number that is wrong is noticed before the first choice is kept."""
    known, answers = {one.number: one for one in library.sounds(store, answered)[0]}, {}
    for number, sound in given:
        if number not in known:
            raise StoreError(f"{number} is not in the list")
        if number in answers:
            raise StoreError(f"{number} has two answers")
        if not 1 <= sound <= len(known[number].streams):
            raise StoreError(f"{number} has no sound {sound}")
        answers[number] = known[number], sound - 1
    library.choose_sounds(store, list(answers.values()), "operator")


def undo(store: Store, numbers) -> None:
    known = {one.number: one for one in library.sounds(store, answered=True)[0]}
    if wrong := [number for number in numbers if number not in known]:
        raise StoreError(f"{wrong[0]} is not in the list of --answered")
    library.undo_sounds(store, [known[number] for number in dict.fromkeys(numbers)], "operator")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("state", help="the state folder of read_library.py")
    what = parser.add_mutually_exclusive_group()
    what.add_argument("--use", type=int, nargs=2, action="append", default=[], metavar=("NUMBER", "SOUND"),
                      help="take this sound for the videos of this number")  # fmt: skip
    what.add_argument("--undo", type=int, nargs="+", action="extend", default=[], metavar="NUMBER",
                      help="take the choice for these numbers back")  # fmt: skip
    parser.add_argument("--answered", action="store_true", help="the choices that were made, to see or change them")
    args = parser.parse_args(argv)
    shown = sys.stdout.encoding or "utf-8"
    try:
        if not os.path.isfile(os.path.join(args.state, "state.db")):
            raise StoreError("there is no library in this state folder; read_library.py makes one")
        with Store(args.state) as store:
            if args.use:
                use(store, args.use, args.answered)
            if args.undo:
                undo(store, args.undo)
            if args.use or args.undo:
                print(f"{'Taken back' if args.undo else 'Kept'}. Run read_library.py now, and make_subtitles.py after it.\n")
            print(listed(store, args.answered).encode(shown, "backslashreplace").decode(shown))
    except (StoreError, OSError, sqlite3.Error) as error:
        print(f"Stopped: {error.strerror if isinstance(error, OSError) else error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
