"""Makes the subtitles of a few videos that ``read_library.py`` found ready, into a folder of their own.

    python3 -B tools/make_subtitles.py /config/state /config/subtitles --model /models/large-v3-turbo --each 1 --limit 5

It takes videos that have an English dub and no captions of it, and those of the shows that you chose with
``answer_questions.py``. It does the same with each as ``demonstrate_episode.py``. The library folders are only
read. A subtitle has the name of its video, in the same folders below the output folder, so it can be opened with the
video in a player.

With ``--beside`` in place of the output folder, a subtitle goes next to its video, where a player looks for it. Then
Captionarr writes into the library folders. A file that somebody else put there is never replaced, and
``remove_subtitles.py`` takes back what was put there.

A language model at OpenRouter repairs the lines. That needs the permission on the page Access, and the file with your key
there in ``CAPTIONARR_REPAIR_KEY``. Without them nothing is made.

A video that has its subtitle there already is not done again. ``--each 1`` makes one for every show, and what is there
already counts. What was heard is kept in the state folder, so a run that was stopped goes on. The episode it was at is
held for up to 15 minutes, in case the other run is still alive.

If you allowed Wikidata and Anime News Network on the page Access, it looks up the names of characters for the shows of
this run. Each episode is heard once more with the names that its translation has, and that corrects misheard ones. Names
that only the translation has are given too, and need no permission, because nothing is looked up. Where the two hearings
have other words too, the translation decides which one fits. An episode without a translation is heard once.

``--signs`` adds what a translated track in the video has. To compare, give it another output folder: a subtitle that is
there already stays as it is, and in a new folder nothing is heard again. The same goes for the names, but for them the
second hearing is new.

What it prints holds no names, so it can be shown to others. The output folder has them.
"""

from __future__ import annotations

import argparse
import collections
import contextlib
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from captionarr import captions, exports, glossary, library, lookup, publish, remote, rewrite, shownames, signs  # noqa: E402
from captionarr.access import Access  # noqa: E402
from captionarr.observe import Unusable  # noqa: E402
from captionarr.sharing import ANILIST, WIKIDATA, Sharing  # noqa: E402
from captionarr.store import Store, StoreError  # noqa: E402
from captionarr.whisper import Whisper  # noqa: E402
from tools.demonstrate_episode import WORKER, run  # noqa: E402
from tools.read_library import STOPS, _outside, slow, stopped  # noqa: E402

# Results that the next video would have too. Going on would only open every video for nothing.
FOR_ALL = {
    "away": "the speech service does not answer",
    "busy": "the speech service is busy",
    "changed": "the speech service has another version or model now",
    "refused": "the key of the speech service is missing or wrong",
    "clock": "the clock of this computer and the one of the speech service differ",
    "permission": "the speech service has to be allowed first, on the page Access of this library",
    "another_worker": "another run is at work, or was stopped less than 15 minutes ago",
} | rewrite.Stopped.WHY

CLOSED = "Stopped: the folder of a subtitle cannot be written to any more; what was heard is kept"

SHOWN = (
    ("observe", "seconds", " for {} seconds of video"),
    ("speech", "words", ", {} words"),
    ("check", "cues", ", {} subtitles"),
    ("check", "review", ", {} places to review"),
    ("top", "shown", ", {} signs and lyrics"),
    ("lines", "changed", ", {} lines repaired"),
    ("lines", "dollars", " for {} dollars"),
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


def _terms(store: Store, show: int | None, allowed: bool) -> tuple[glossary.Term, ...]:
    """The personal names of this show, and below them what a lookup found, if that is ``allowed``."""
    return () if show is None else shownames.terms(store, show, allowed)


def _left_out(store: Store, show: int | None) -> list[str]:
    return [] if show is None else shownames.left_out(store, show)


def _lines(store: Store, path: str) -> list[str]:
    """What the translations of a video say, which has no captions of its dub. A file that fails says nothing."""
    try:
        found = [signs.read(text) for text in captions.english(path).values()]
        if not any(one.dialogue for one in found):
            found += [signs.read(text) for text in captions.written(store, path)]
    except (Unusable, OSError):
        return []
    return [x.text for one in found for x in (*one.lines, *one.others)]


def _look_up(store: Store, allowed: Sharing, shows: set[int], say) -> None:
    list(lookup.look_up(store, allowed, only=shows))
    _named(store, allowed, shows, say)


def _named(store: Store, allowed: Sharing, shows: set[int], say) -> None:
    """Says how many shows have names, and why others have none. Asks nothing."""
    named = {show for show in shows if _terms(store, show, True)}
    why = collections.Counter(s.answer for s in lookup.states(store, allowed.allows(ANILIST)) if s.show in shows - named)
    line = f"{len(named)} of {len(shows)} shows have names to correct with"
    say(line + "".join(f", {why[answer]} {words}" for answer, words in NAMELESS.items() if why[answer]))
    if not any(allowed.allows(one) for one in (WIKIDATA, ANILIST)):
        say("Neither Wikidata nor AniList is allowed, and Anime News Network alone finds no names")
    if shows & lookup.due(store, allowed, time.time()).keys():
        say("A service for names does not answer now, so names can be missing in this run")


class Maker:
    """Makes the subtitles of single videos of a library. ``out`` is None for beside the video. With ``allowed``, names
    are looked up. Those and the ones that a person corrected are given to the recogniser that ``hearing`` makes."""

    def __init__(self, store: Store, recognizer, out: str | None, say, top=False, allowed: Sharing | None = None,
                 hearing=None, worker=WORKER, writer=None):  # fmt: skip
        self.writer = writer
        self.store, self.recognizer, self.out, self.say, self.top = store, recognizer, out, say, top
        self.allowed, self.hearing, self.said, self.worker = allowed, hearing, {}, worker

    def open(self, each: int | None = None) -> list[library.File]:
        """The videos without their subtitle, as the library was at its last sweep. ``each`` counts what is there."""
        self.ready = [f for f in library.files(self.store) if f.state == "ready"]
        there = _made(self.store)
        self.done = {f.path for f in self.ready if self._has(f, there)}
        self.taken = {
            f.path for f in self.ready if f.path not in self.done and _taken(self.store, _stem(self.out, f.path))
        }
        of_show = collections.Counter(f.show for f in self.ready if f.path in self.done)
        todo = []
        for one in self.ready:
            if one.path in self.done | self.taken or (each is not None and of_show[one.show] >= each):
                continue
            of_show[one.show] += 1
            todo.append(one)
        return todo

    def _has(self, one, there: set[str]) -> bool:
        stem = _stem(self.out, one.path)
        now = self.store.db.execute(
            "SELECT source FROM sighting WHERE path = ? AND until IS NULL", (os.fsencode(one.path),)
        ).fetchone()
        if now is None:
            return False
        old = [exports.published(self.store, d) for d in there if d.startswith(stem + ".")]
        if any(o and o.track.source == now["source"] for o in old):  # and not of a file it took the place of
            return True
        return _renamed(self.store, stem, now["source"])

    def look_up(self, todo) -> None:
        """Asks for the names of these videos' shows, if that is allowed and due."""
        shows = {f.show for f in todo} - {None}
        if self.allowed and shows:
            _look_up(self.store, self.allowed, shows, self.say)

    def _others(self, one) -> list[str]:
        """What the translations of other episodes say. Each file is read once, because it is read to its end."""
        beside = [
            f.path for f in self.ready if f.show == one.show and f.path != one.path and f.reason == "no_captions"
        ][:OTHERS]
        out = []
        for path in beside:
            with contextlib.suppress(OSError):  # one that is gone says nothing
                now = os.stat(path)
                file = now.st_size, now.st_mtime_ns  # it can be replaced while run_library.py goes on
                if self.said.get(path, (None,))[0] != file:
                    self.said[path] = file, _lines(self.store, path)
                out += self.said[path][1]
        return out

    def make(self, n: int, one: library.File) -> str | None:
        """Gives "done", the reason why there is no subtitle, or None if its folder takes none."""
        started, found = time.monotonic(), {}
        place = None
        if self.out is not None:
            place = os.path.dirname(_stem(self.out, one.path))
            os.makedirs(place, exist_ok=True)
        folder = place or os.path.dirname(one.path)
        if _closed(folder):
            self.say(CLOSED)
            return None
        terms = _terms(self.store, one.show, bool(self.allowed))
        result = run(self.store, one.path, self.recognizer, lambda step, **more: found.setdefault(step, more),
                     into=place, signs_too=self.top, anyway=one.reason == "chosen",
                     terms=terms, hearing=self.hearing, others=self._others(one), worker=self.worker,
                     writer=self.writer, left_out=_left_out(self.store, one.show))  # fmt: skip
        line = f"{n}: {result}, {time.monotonic() - started:.0f} seconds"
        for step, key, words in SHOWN:
            if key in found.get(step, {}):
                line += words.format(found[step][key])
        if found.get("names", {}).get("chosen") and "repair" in found:
            line += f", {found['names']['chosen']} names given, {found['repair']['replaced']} words corrected"
        self.say(line)
        if result in FOR_ALL:
            self.say(f"Stopped: {FOR_ALL[result]}")
        elif result != "done" and _closed(folder):
            self.say(CLOSED)
            return None
        return result


def make(maker: Maker, limit: int | None, each: int | None) -> bool:
    """Whether it came to its end. A video that cannot be done does not stop the others."""
    library.sweep(maker.store)
    todo = maker.open(each)[:limit]
    maker.say(f"{len(maker.ready)} videos are ready, {len(maker.done)} have their subtitle, {len(todo)} are made now")
    if maker.taken:
        maker.say(f"{len(maker.taken)} are left out, because another file has the name of the subtitle")
    if maker.out is None and not all(os.access(os.path.dirname(f.path), os.W_OK | os.X_OK) for f in todo):
        raise StoreError("a folder of these videos cannot be written to; nothing was heard or changed")
    if maker.writer and todo:
        maker.say(f"The repair of the lines costs about {rewrite.USUAL * len(todo):.2f} dollars at OpenRouter")
    maker.look_up(todo)
    for n, one in enumerate(todo, 1):
        result = maker.make(n, one)
        if result is None or result in FOR_ALL:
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
            writer = rewrite.chosen(args.state)
            maker = Maker(store, recognizer, out, lambda t: print(t, flush=True), args.signs, _allowed(args.state),
                          lambda names: ears(names=names), writer=writer)  # fmt: skip
            whole = make(maker, args.limit, args.each)
            return 0 if whole else 1
    except KeyboardInterrupt:
        print("stopped; the next run goes on from here", flush=True)
        return 130
    except STOPS as error:
        return stopped(error)


if __name__ == "__main__":
    raise SystemExit(main())
