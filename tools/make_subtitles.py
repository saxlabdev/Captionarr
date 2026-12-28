"""Makes the subtitles of a few videos that ``read_library.py`` found ready, into a folder of their own.

    python3 -B tools/make_subtitles.py /config/state /config/subtitles --model /models/large-v3-turbo --each 1 --limit 5

It takes videos that have an English dub and no captions of it, and those of the shows that you chose with
``answer_questions.py``. It does the same with each as ``demonstrate_episode.py``. The library folders are only
read. A subtitle has the name of its video, in the same folders below the output folder, so it can be opened with the
video in a player.

With ``--beside`` in place of the output folder, a subtitle goes next to its video, where a player looks for it. Then
Captionarr writes into the library folders. A file that somebody else put there is never replaced, and
``remove_subtitles.py`` takes back what was put there.

A video that has its subtitle there already is not done again. ``--each 1`` makes one for every show, and what is there
already counts. What was heard is kept in the state folder, so a run that was stopped goes on. The episode it was at is
held for up to 15 minutes, in case the other run is still alive.

``--signs`` adds what a translated track in the video has. To compare, give it another output folder: a subtitle that is
there already stays as it is, and in a new folder nothing is heard again.

``--names`` corrects character names. It asks Wikidata and Anime News Network for the names of these shows, if you
allowed that on the page Access, and hears each episode a second time with the names that its translation has. A show
without names, or an episode without a translation, is made as usual. To compare, give it another output folder too.

What it prints holds no names, so it can be shown to others. The output folder has them.
"""

from __future__ import annotations

import argparse
import collections
import functools
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from captionarr import captions, exports, glossary, library, lookup, publish, remote, sharing, signs  # noqa: E402
from captionarr.access import Access  # noqa: E402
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
NAMED = (("names", "chosen", ", {} names sent"), ("repair", "replaced", ", {} corrected"))
NAMELESS = {
    "open": "could not be asked for",
    "no_number": "have no public number",
    "unknown": "are not known there",
    "two_answers": "have more than one entry there",
    "none": "have no names there",
}
NEAR = 4  # other episodes whose translations say which words are ordinary ones. The test had 2 to 7 of a show


def _stem(out: str | None, path: str) -> str:
    """The place of the subtitle of this video, without its end. If ``out`` is None, it is beside the video. Below
    ``out`` it has the whole path, so two libraries never share a file."""
    stem = os.path.splitext(os.path.abspath(path))[0]
    return stem if out is None else os.path.join(out, stem.lstrip(os.sep))


def _made(store: Store) -> set[str]:
    """The subtitles that were delivered and are still there."""
    rows = store.db.execute("SELECT DISTINCT destination FROM delivery WHERE state = 'verified'")
    return {d for (d,) in rows if os.path.isfile(d)}


def _taken(store: Store, stem: str) -> bool:
    """Whether a file that is not from here has the name that the subtitle would get. One of ours that was renamed with
    its video is not such a file."""
    place = stem + ".eng.ass"  # the name of the first dub
    if not os.path.lexists(place):
        return False
    try:
        digest = publish.digest_file(place)
    except OSError:
        return True
    return not store.db.execute("SELECT 1 FROM delivery WHERE installed_digest = ?", (digest,)).fetchone()


def _names(store: Store, permissions, shows: set[int], say) -> dict[int, tuple[glossary.Term, ...]]:
    """The names of these shows, after the services were asked for what is not there yet."""
    asked = list(lookup.look_up(store, permissions, only=shows)) if permissions else []
    found = {}
    for show in shows:
        here = glossary.Scope(series=str(show))
        found[show] = glossary.resolve(lookup.spellings(store, show, here), glossary.choices(store), here)
    why = collections.Counter(s.answer for s in lookup.states(store) if s.show in shows and not found[s.show])
    allowed = permissions and permissions.access.permitted(sharing.WIKIDATA.id)
    if why["open"] and not allowed and not any(found.values()):
        raise StoreError(
            "looking up names has to be allowed first, for Wikidata and Anime News Network on the page Access; "
            "nothing was heard or changed"
        )
    line = f"Names: {sum(map(bool, found.values()))} of {len(shows)} shows have some"
    say(line + "".join(f", {why[a]} {words}" for a, words in NAMELESS.items() if why[a]))
    if any(answer == "failed" for *_, answer in asked):
        say("A service for names did not answer. A later run asks it again, but does not change what is made now")
    return found


def _lines(path: str) -> list[str]:
    """What the translations of a video say, or nothing if they cannot be read now."""
    read = [signs.read(text) for text in captions.english(path)]
    return [x.text for one in read for x in (*one.lines, *one.others)]


def make(
    store: Store, recognizer, out: str | None, limit: int | None, each: int | None, say, top=False, hearing=None,
    permissions=None,
) -> bool:  # fmt: skip
    """Whether it came to its end. A video that cannot be done does not stop the others. ``out`` is None for beside.
    ``hearing`` makes a recogniser with names, for the correction of names."""
    library.sweep(store)
    ready = [f for f in library.files(store) if f.state == "ready"]
    there = _made(store)

    def has(one):
        stem = _stem(out, one.path)
        now = store.db.execute(
            "SELECT source FROM sighting WHERE path = ? AND until IS NULL", (os.fsencode(one.path),)
        ).fetchone()
        old = [exports.published(store, d) for d in there if d.startswith(stem + ".")]
        return any(o and now and o.track.source == now["source"] for o in old)  # and not of a file it took the place of

    done = {f.path for f in ready if has(f)}
    of_show = collections.Counter(f.show for f in ready if f.path in done)
    taken = {f.path for f in ready if f.path not in done and _taken(store, _stem(out, f.path))}
    todo = []
    for one in ready:
        if one.path in done or one.path in taken or (each is not None and of_show[one.show] >= each):
            continue
        of_show[one.show] += 1
        todo.append(one)
    todo = todo[:limit]
    say(f"{len(ready)} videos are ready, {len(done)} have their subtitle, {len(todo)} are made now")
    if taken:
        say(f"{len(taken)} are left out, because another file has the name of the subtitle")
    if out is None and not all(os.access(os.path.dirname(f.path), os.W_OK | os.X_OK) for f in todo):
        raise StoreError("a folder of these videos cannot be written to; nothing was heard or changed")
    terms = _names(store, permissions, {f.show for f in todo}, say) if hearing and todo else {}
    read = functools.cache(_lines)

    def others(one):
        """The lines of the nearest episodes of the show. Only those without captions of the dub, so never one of them."""
        row = sorted(f.path for f in ready if f is one or (f.show == one.show and f.reason == "no_captions"))
        here = row.index(one.path)
        near = sorted(range(len(row)), key=lambda n: abs(n - here))[1 : NEAR + 1]
        return [line for n in near for line in read(row[n])]

    for n, one in enumerate(todo, 1):
        started, found = time.monotonic(), {}
        place = None
        if out is not None:
            place = os.path.dirname(_stem(out, one.path))
            os.makedirs(place, exist_ok=True)
        known = terms.get(one.show, ())
        result = run(store, one.path, recognizer, lambda step, **more: found.setdefault(step, more), into=place,
                     signs_too=top, anyway=one.reason == "chosen", terms=known, hearing=hearing,
                     others=others(one) if known else ())  # fmt: skip
        line = f"{n}: {result}, {time.monotonic() - started:.0f} seconds"
        for step, key, words in SHOWN + (NAMED if known else ()):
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
    parser.add_argument("out", nargs="?", help="the folder for the subtitles, outside every library folder")
    parser.add_argument("--beside", action="store_true", help="put each next to its video, in place of such a folder")
    parser.add_argument("--model", help="folder of a faster-whisper model. Not used with CAPTIONARR_SPEECH")
    parser.add_argument("--limit", type=int, metavar="N", help="at most N videos in this run")
    parser.add_argument("--each", type=int, metavar="N", help="at most N videos of each show, with earlier runs")
    parser.add_argument("--signs", action="store_true", help="also show translated signs and lyrics at the top")
    parser.add_argument("--names", action="store_true", help="hear each once more, to correct character names")
    args = parser.parse_args(argv)
    if bool(args.out) == args.beside:
        parser.error("name a folder for the subtitles, or --beside, and not both")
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
        out = None if args.beside else os.path.realpath(args.out)
        if out:
            _outside(args.state, [], out)
        ears = remote.chosen(args.state, lambda **how: Whisper(args.model, **how))
        recognizer = ears()
        slow(recognizer)
        recognizer.request()  # a model that is not there is said now
        with Store(args.state) as store:
            hearing = (lambda chosen: ears(names=chosen)) if args.names else None
            there = args.names and os.path.isfile(os.path.join(args.state, "access.db"))  # and do not make one
            whole = make(store, recognizer, out, args.limit, args.each, lambda t: print(t, flush=True), args.signs,
                         hearing, sharing.Sharing(Access(args.state)) if there else None)  # fmt: skip
            return 0 if whole else 1
    except KeyboardInterrupt:
        print("stopped; the next run goes on from here", flush=True)
        return 130
    except STOPS as error:
        return stopped(error)


if __name__ == "__main__":
    raise SystemExit(main())
