"""Lists what Captionarr has to ask about the shows of a library, and takes your answers. It opens no video.

    python3 -B tools/answer_questions.py /config/state
    python3 -B tools/answer_questions.py /config/state --make 12 14 --leave 3
    python3 -B tools/answer_questions.py /config/state --show 12 --make 41

The numbers are those of the list. An answer is for the whole show, with every episode that comes later:

``--make``   make subtitles. Where it is unclear whether a show has captions of its dub already, this is also for its
             episodes that do have them.
``--leave``  leave the show out.
``--undo``   take the answer back, so that Captionarr asks again.

``--show 12`` lists the episodes of show 12, also those without a question. The other numbers are then those of episodes,
and an answer is for that episode alone. It wins over the answer for the show. ``--shows`` lists the numbers of all shows.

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
    "two_videos": "two different videos are said to be this episode",
    "which_episode": "which episode is it?",
    "which_show": "which show is it? Its name or numbers fit more than one",
}
SETTLES = {"on": ("is_it_anime", "captions_beside", "captions_doubtful"), "belongs": ("is_it_anime",)}  # --make
STATE = {  # what an episode without a question says
    "no_captions": "gets subtitles", "official_captions": "has official captions", "not_anime": "is not anime",
    "still_copying": "is still being copied", "not_read": "was not read yet", "incomplete_video": "is not complete",
    "no_audio": "has no sound", "no_english_audio": "has no English sound",
}  # fmt: skip
GIVEN = {"on": "make subtitles, also with official captions", "belongs": "make subtitles", "off": "leave out"}


def _name(one) -> str:
    return _named({"title": one.title, "year": one.year})


def _named(row) -> str:
    return " ".join(row["title"].split()) + (f" ({row['year']})" if row["year"] else "")


def _videos(n: int) -> str:
    return f"{n} video{'' if n == 1 else 's'}"


def _place(one) -> str:
    if one.season is None:
        return f"E{one.episode:>02}" if one.episode[0].isdigit() else one.episode
    return f"S{one.season:02}E{one.episode:>02}" if one.episode[0].isdigit() else f"S{one.season:02} {one.episode}"


def _now(state: str, reason: str) -> str:
    if reason == "chosen":
        return "gets subtitles" if state == "ready" else "left out"
    return WHY.get(reason) or STATE.get(reason) or f"cannot be read ({reason})"


def shows(store: Store) -> str:
    rows = store.db.execute("SELECT DISTINCT w.id, w.title, w.year FROM show w JOIN file f ON f.show = w.id"
                            " ORDER BY w.title COLLATE NOCASE, w.year, w.id").fetchall()  # fmt: skip
    return "\n".join(["Private: this list names your library.", "", *(f"{r['id']:6}  {_named(r)}" for r in rows)])


def _title(store: Store, show: int) -> str:
    row = store.db.execute("SELECT title, year FROM show WHERE id = ?", (show,)).fetchone()
    if row is None:
        raise StoreError(f"{show} is not in the list")
    return _named(row)


def of_show(store: Store, show: int) -> str:
    title, found = _title(store, show), library.episodes(store, show)
    out = ["Private: this list names your library.", ""]
    out.append(f"{title}: {len(found)} episode{'' if len(found) == 1 else 's'}")
    for one in found:
        line = "; ".join(dict.fromkeys(_now(*state) for state in one.now))
        line += f" (your answer: {GIVEN[one.answer]})" if one.answer else ""
        if one.official and one.answer != "on" and all(reason != "official_captions" for _, reason in one.now):
            line += "; has official captions already"  # --make is for these too
        out.append(f"{one.item or '-':>6}  {_place(one)}: {line}")
    if any(one.item is None for one in found):
        out += ["", "Without a number it was not read yet. If there is a question about the show, answer that first."]
    return "\n".join(out)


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
        if "two_videos" in one.open:
            out.append("        name_videos.py takes another answer for the one that you named")
        if one.own:
            has = "has an answer of its" if one.own == 1 else "have answers of their"
            out.append(f"        {_videos(one.own)} {has} own; see --show {one.show}")
            if one.own == sum(one.open.values()):
                continue
        yes = one.yes if one.yes != one.answer else None  # one that was given already settles nothing more
        settled = (*library.SOUND, "two_videos", *SETTLES.get(yes, ()))
        if still := [reason for reason in one.open if reason not in settled]:
            if yes is None:
                out.append("        only --leave helps here, for now")
            else:
                out.append("        --make does not settle this: " + "; ".join(WHY.get(r, r) for r in still))
    if answered := [one for one in found if one.answer]:
        out += ["", "Answered"]
        out += [f"{one.show:6}  {_name(one)}: {GIVEN[one.answer]}" for one in answered]
    if names := sum(f.reason in library.UNCLEAR for f in library.files(store)):
        out += ["", f"{_videos(names)} with an unclear name: name_videos.py lists {'it' if names == 1 else 'them'}"
                " and takes your answer."]
    return "\n".join(out)


def answer(store: Store, make, leave, undo, show: int | None = None) -> None:
    """All or nothing: a number that is wrong is noticed before the first answer is kept. The numbers are those of
    shows or, with ``show``, of its episodes."""
    if show is None:
        about, known = "show", {one.show: one for one in library.questions(store)}
    else:
        _title(store, show)
        about, known = "item", {one.item: one for one in library.episodes(store, show) if one.item}
    given = {}
    for numbers, what in ((make, "make"), (leave, "off"), (undo, "open")):
        for number in numbers:
            if number not in known:
                raise StoreError(f"{number} is not in the list")
            if number in given:
                raise StoreError(f"{number} has two answers")
            given[number] = known[number].yes if what == "make" else what
            if given[number] is None:
                raise StoreError(f"--make cannot settle the question about {number}")
    for number, what in given.items():
        library.choose(store, what, "operator", **{about: number})


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("state", help="the state folder of read_library.py")
    for name, text in (("make", "make subtitles for these shows"), ("leave", "leave these shows out"),
                       ("undo", "take the answers for these shows back")):  # fmt: skip
        parser.add_argument(f"--{name}", type=int, nargs="+", action="extend", default=[], metavar="N", help=text)
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--show", type=int, metavar="N", help="list the episodes of this show, and answer for them")
    which.add_argument("--shows", action="store_true", help="list the numbers of all shows")
    args = parser.parse_args(argv)
    if args.shows and (args.make or args.leave or args.undo):
        parser.error("--shows only lists; answer without it")
    shown = sys.stdout.encoding or "utf-8"
    try:
        if not os.path.isfile(os.path.join(args.state, "state.db")):
            raise StoreError("there is no library in this state folder; read_library.py makes one")
        with Store(args.state) as store:
            answer(store, args.make, args.leave, args.undo, args.show)
            text = shows(store) if args.shows else listed(store) if args.show is None else of_show(store, args.show)
            print(text.encode(shown, "backslashreplace").decode(shown))
    except (StoreError, OSError, OverflowError, sqlite3.Error) as error:
        print(f"Stopped: {error.strerror if isinstance(error, OSError) else error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
