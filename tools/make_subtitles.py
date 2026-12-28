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

If you allowed Wikidata and Anime News Network on the page Access, it looks up the names of characters for the shows of
this run and corrects misheard ones: it hears each episode once more with the names that its translation has. That is
the only switch. A show without names, or an episode without a translation, is made as before.

``--signs`` adds what a translated track in the video has. To compare, give it another output folder: a subtitle that is
there already stays as it is, and in a new folder nothing is heard again. The same goes for the names, but for them the
second hearing is new.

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

from captionarr import captions, exports, glossary, library, lookup, publish, remote, signs  # noqa: E402
from captionarr.access import Access  # noqa: E402
from captionarr.observe import Unusable  # noqa: E402
from captionarr.sharing import WIKIDATA, Sharing  # noqa: E402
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

CLOSED = "Stopped: the folder of a subtitle cannot be written to any more; what was heard is kept"

SHOWN = (
    ("observe", "seconds", " for {} seconds of video"),
    ("speech", "words", ", {} words"),
    ("check", "cues", ", {} subtitles"),
    ("check", "review", ", {} places to review"),
    ("top", "shown", ", {} signs and lyrics"),
)


NAMELESS = {  # why a show has no names, by the answer of the lookup
    "open": "were not answered yet",
    "no_number": "have no public number",
    "unknown": "are not known there",
    "two_answers": "have more than one entry there",
    "none": "have no names there",
}
OTHERS = 3  # other episodes of a show whose translations tell which of its names are ordinary words too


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


def _renamed(store: Store, stem: str, source: int) -> bool:
    """Whether a subtitle that was made for this very video has its name, but was put there under another one."""
    try:
        digest = publish.digest_file(stem + ".eng.ass")
    except OSError:
        return False
    sql = "SELECT DISTINCT destination FROM delivery WHERE state = 'verified' AND installed_digest = ?"
    old = [exports.published(store, d) for (d,) in store.db.execute(sql, (digest,))]
    return any(o and o.digest == digest and o.track.source == source for o in old)


def _closed(folder: str) -> bool:
    """A folder that is there, but takes no subtitle. One that is gone is the matter of its videos alone."""
    return os.path.isdir(folder) and not os.access(folder, os.W_OK | os.X_OK)


def _allowed(state) -> Sharing | None:
    """The permissions for the names of characters, if there is one. They are the switch of the correction too."""
    if not os.path.isfile(os.path.join(state, "access.db")):  # do not make one only to find nothing in it
        return None
    given = Sharing(Access(state), tuple(lookup.SHARES.values()))
    return given if any(one.allowed for one in given.choices()) else None


def _terms(store: Store, show: int | None) -> tuple[glossary.Term, ...]:
    """The names of this show that a lookup found, with the personal spellings above them."""
    if show is None:
        return ()
    scope = glossary.Scope(series=str(show))
    return glossary.resolve(lookup.spellings(store, show, scope), glossary.choices(store), scope)


def _lines(path: str) -> list[str]:
    """What the translations inside a video say, which has no captions of its dub. A file that fails says nothing."""
    try:
        found = [signs.read(text) for text in captions.english(path).values()]
    except (Unusable, OSError):
        return []
    return [x.text for one in found for x in (*one.lines, *one.others)]


def _look_up(store: Store, allowed: Sharing, shows: set[int], say) -> None:
    failed = [service for _, service, answer in lookup.look_up(store, allowed, only=shows) if answer == "failed"]
    named = {show for show in shows if lookup.names(store, show)}
    why = collections.Counter(s.answer for s in lookup.states(store) if s.show in shows - named)
    line = f"{len(named)} of {len(shows)} shows have names to correct with"
    say(line + "".join(f", {why[answer]} {words}" for answer, words in NAMELESS.items() if why[answer]))
    if not allowed.access.permitted(WIKIDATA.id):
        say("Wikidata is not allowed, and without it no names are looked up, also not at Anime News Network")
    if failed:
        say("A service for names does not answer now, so names can be missing in this run")


def make(store: Store, recognizer, out: str | None, limit: int | None, each: int | None, say, top=False,
         allowed: Sharing | None = None, hearing=None) -> bool:  # fmt: skip
    """Whether it came to its end. A video that cannot be done does not stop the others. ``out`` is None for beside.
    With ``allowed``, names are looked up and corrected, and ``hearing`` makes a recogniser that is given names."""
    library.sweep(store)
    ready = [f for f in library.files(store) if f.state == "ready"]
    there = _made(store)

    def has(one):
        stem = _stem(out, one.path)
        now = store.db.execute(
            "SELECT source FROM sighting WHERE path = ? AND until IS NULL", (os.fsencode(one.path),)
        ).fetchone()
        if now is None:
            return False
        old = [exports.published(store, d) for d in there if d.startswith(stem + ".")]
        if any(o and o.track.source == now["source"] for o in old):  # and not of a file it took the place of
            return True
        return _renamed(store, stem, now["source"])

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
    shows, said = {f.show for f in todo} - {None}, {}
    if allowed and shows:
        _look_up(store, allowed, shows, say)

    def others(one):
        beside = [f.path for f in ready if f.show == one.show and f.path != one.path and f.reason == "no_captions"]
        for path in beside[:OTHERS]:
            if path not in said:
                said[path] = _lines(path)
        return [line for path in beside[:OTHERS] for line in said[path]]

    for n, one in enumerate(todo, 1):
        started, found = time.monotonic(), {}
        place = None
        if out is not None:
            place = os.path.dirname(_stem(out, one.path))
            os.makedirs(place, exist_ok=True)
        folder = place or os.path.dirname(one.path)
        if _closed(folder):
            say(CLOSED)
            return False
        terms = _terms(store, one.show) if allowed else ()
        result = run(store, one.path, recognizer, lambda step, **more: found.setdefault(step, more), into=place,
                     signs_too=top, anyway=one.reason == "chosen",
                     terms=terms, hearing=hearing, others=others(one) if terms else ())  # fmt: skip
        line = f"{n}: {result}, {time.monotonic() - started:.0f} seconds"
        for step, key, words in SHOWN:
            if key in found.get(step, {}):
                line += words.format(found[step][key])
        if "names" in found and "repair" in found:
            line += f", {found['names']['chosen']} names given, {found['repair']['replaced']} words corrected"
        say(line)
        if result in FOR_ALL:
            say(f"Stopped: {FOR_ALL[result]}")
            return False
        if result != "done" and _closed(folder):
            say(CLOSED)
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
            whole = make(store, recognizer, out, args.limit, args.each, lambda t: print(t, flush=True), args.signs,
                         _allowed(args.state), lambda names: ears(names=names))  # fmt: skip
            return 0 if whole else 1
    except KeyboardInterrupt:
        print("stopped; the next run goes on from here", flush=True)
        return 130
    except STOPS as error:
        return stopped(error)


if __name__ == "__main__":
    raise SystemExit(main())
