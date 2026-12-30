"""Keeps running and makes the subtitles of a library, as far as a person said so:

    python3 -B tools/run_library.py /config/state /config/subtitles --model /models/large-v3-turbo

It does nothing until there is an answer, and the newest one counts. Give it on the dashboard, or from another terminal:

    python3 -B tools/run_library.py /config/state --answer sample

``sample`` makes one subtitle and stops, ``all`` goes on with every video that is ready and with those that come later,
and ``stop`` ends the work after the episode that it is at. ``--show N`` takes the sample from this show, with the number
that answer_questions.py lists.

The folders of the library are named on the page Library of the web interface, or with read_library.py --only-add. Until
then it waits. The page can choose from the folders after ``--offer`` and those directly in them. The videos of a new
folder are counted, and none is read without an answer.

A video gets its subtitle as soon as it was read, so the first ones come before the whole library is read. One that
cannot be done is left until the next answer or the next start. If the speech service is away, or a folder cannot be
written to, it says so once and tries again every minute. The dashboard of the web interface shows that too. The choices for the output are those of make_subtitles.py.

What it prints holds no names, so it can be shown to others.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import pathlib
import sqlite3
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from captionarr import folders, jobs, library, lookup, orders, presence, recognition, remote, rewrite, speech  # noqa: E402
from captionarr.store import Store, StoreError  # noqa: E402
from captionarr.whisper import Changed, Missing, Whisper  # noqa: E402
from tools import provision_model  # noqa: E402
from tools.make_subtitles import CLOSED, FOR_ALL, Maker, _allowed, _closed, _named  # noqa: E402
from tools.read_library import STOPS, NoFolder, Refused, _outside, slow, stopped, why  # noqa: E402

PAUSE = 60.0  # seconds between two looks when there is nothing to do
WORKER = "library"  # only this program claims work under this name, and only one of it runs
REST = 600.0  # seconds after a model could not be fetched. It is large, and the reason rarely passes at once
BLINK = 5.0  # seconds between two looks for a new answer
PATIENCE = 4000.0  # seconds that videos wait for the names of their show. A service that refuses is mostly asked again in an hour
FAILURES = 3  # so many videos may fail before a sample is given up
UNREAD = ("not_read", "too_slow")  # in this order
NO_FOLDER = "Waiting for a library folder. Name one on the page Library, or with read_library.py --only-add"
WAITS = ((Refused, "not_allowed"), (remote.Away, "service_away"), ((Missing, Changed), "model"))
HELD = {None: "closed", "permission": "not_allowed", "another_worker": "another_run", "refused": "key", "clock": "clock",
        **{word: word for word in rewrite.Stopped.WHY}}  # fmt: skip
BROKEN = (RuntimeError, MemoryError)  # of the speech model: a full graphics card, or one of its libraries is missing


class Local:
    """Makes a recogniser for this computer. If its model is missing and in the catalogue, it is fetched first."""

    def __init__(self, folder, say, shows=lambda word: None):
        self.folder, self.say, self.shows = pathlib.Path(folder).absolute(), say, shows
        self.failed: tuple[float, str] | None = None

    def __call__(self, **how):
        recognizer = Whisper(self.folder, **how)  # says first whether there is a card, so nothing is fetched in vain
        try:
            for name in provision_model.missing(self.folder):
                if self.failed and time.monotonic() - self.failed[0] < REST:
                    raise Missing(self.failed[1])
                size = sum(one[0] for one in provision_model.MODELS[name]["files"].values())
                self.shows("fetching")
                self.say(f"Fetching the model {name}, {size / 2**20:.0f} MiB. This is done once")
                provision_model.provision(name, self.folder.parent)
        except (provision_model.Refused, OSError) as error:
            text = str(error) if isinstance(error, provision_model.Refused) else provision_model.why(error)
            self.failed = time.monotonic(), f"the speech model could not be fetched: {text}"
            raise Missing(self.failed[1]) from None
        return recognizer


class Worker:
    """``ears`` makes a recogniser, with names if it is given some. It is made when the first video needs it."""

    def __init__(self, store: Store, state, out: str | None, ears, say, top=False, shows=lambda word: None,
                 timed=lambda step, seconds: None, offers=(), writing=lambda: None):  # fmt: skip
        self.writing = writing
        self.shows, self.timed = shows, timed  # for the web interface, as in captionarr/presence.py
        self.store, self.state, self.out, self.ears, self.say, self.top = store, state, out, ears, say, top
        self.maker = self.order = self.told = None
        self.offers, self.roots, self.counted = offers, None, set()  # folders for the page, and those of the library
        self.left, self.count, self.failed = set(), 0, 0  # what did not work, as in _key
        self.tries = {}  # how often the model broke down at a video
        self.naming = False  # whether names are being looked up, and that was said
        self.unnamed: dict[int, float] = {}  # since when the names of a show wait for a service
        self.passed: dict[int, int] = {}  # how often nothing was asked for a show, although it should have been possible
        self.announced: set[int] = set()  # the shows whose lookup was said

    def tell(self, text: str, word: str) -> None:
        """Says what it waits for, but not again every minute."""
        self.shows(word)
        if text != self.told:
            self.say(text)
        self.told = text

    def _key(self, step: str, one: library.File) -> tuple:
        """A file that was replaced since is another one, and gets its chance."""
        row = self.store.db.execute("SELECT size, changed FROM file WHERE path = ?", (os.fsencode(one.path),)).fetchone()
        return step, one.path, *(row or ())

    def _roots(self) -> set[int]:
        return {row["id"] for row in self.store.db.execute("SELECT id FROM root")}

    def _folders(self, going: bool) -> None:
        """Offers folders to the page, and counts the videos of a new one. A disk that sleeps is not woken for more."""
        first, gone, self.roots = self.roots is None, 0, self._roots()
        if going or self.roots - self.counted:
            gone = folders.drop_gone(self.store)
        if gone:
            self.say("A library folder without videos is gone, so it was dropped")
            self.told, self.roots = None, self._roots()
        if first or going or gone or not self.roots:
            folders.offer(self.store, self.offers, [p for p in (self.state, self.out) if p])
        if self.out is not None:
            with contextlib.suppress(NoFolder):
                _outside(self.state, [], self.out)
        known = {row["root"] for row in self.store.db.execute("SELECT DISTINCT root FROM file")}
        if going or not (self.roots - known - self.counted or (self.roots and not known)):
            return
        swept = library.sweep(self.store)
        if swept.videos or self.roots - self.counted:
            self.say(f"{swept.videos} videos")
        self.counted = self.roots

    def turn(self) -> bool:
        """At most one video. Whether there may be more to do at once."""
        order = orders.newest(self.store)
        self._folders(bool(order and order.open))
        if not self.roots:
            self.order = order
            self._maker()  # as below
            self.tell(NO_FOLDER, "idle")
            return False
        if order is None or not order.open:
            self.order = order
            self._maker()  # a model or a service that cannot be used is said before anyone asks for a sample
            if self.out is not None and _closed(_there(self.out)):
                self.tell(CLOSED, "closed")
                return False
            self.tell("Waiting for an answer: sample or all" if order is None or order.answer == "sample" else "Stopped", "idle")
            return False
        if self.order is None or self.order.id != order.id:
            self.left, self.failed, self.tries, self.count = set(), 0, {}, 0
            self.naming, self.passed, self.announced, self.unnamed = False, {}, set(), {}
            self.say("Making one sample" if order.answer == "sample" else "Going on with all")
        self.order = order
        if self.out is not None:
            os.makedirs(self.out, exist_ok=True)
            if _closed(self.out):
                self.tell(CLOSED, "closed")
                return False
        swept = library.sweep(self.store)
        maker = self._maker()
        maker.allowed = _allowed(self.state)
        noted = [f for f in library.files(self.store) if order.show in (None, f.show)]
        todo = [("make", f) for f in maker.open() if order.show in (None, f.show)]
        todo += [("read", f) for reason in UNREAD for f in noted if f.reason == reason]
        held = set()
        if order.answer == "all" and maker.allowed:
            if (held := self._names(maker, noted, [f.show for step, f in todo if step == "make" and self._key(step, f) not in self.left])) is None:
                return True
        closed = away = nameless = 0
        for step, one in todo:
            if self._key(step, one) in self.left:
                continue
            if not os.path.isfile(one.path):  # its drive is gone, and that is no failure of the video
                away += 1
                continue
            if self.out is None and _closed(os.path.dirname(one.path)):  # said before anything of it is heard
                closed += 1
                continue
            if step == "make" and one.show in held:
                nameless += 1
                continue
            self.shows("working")
            return self._make(maker, one) if step == "make" else self._read(maker, one)
        if nameless:
            self.tell(f"{nameless} videos wait for a service for names that does not answer now", "names_away")
        elif closed:
            self.tell(f"{closed} videos wait, because their folder cannot be written to", "closed")
        elif away or swept.away or any(f.reason == "still_copying" for f in noted):
            self.tell("Waiting for videos that are away or still being copied", "videos_away")
        elif order.answer == "all":
            self.tell("Nothing to do. New videos are found by themselves", "nothing")
        else:
            orders.end(self.store, order, "failed" if self.failed else "nothing_ready")
            self.say("No sample could be made" if self.failed else "No video is ready for a sample")
            self.shows("idle")
        return False

    def _names(self, maker: Maker, noted: list[library.File], first: list[int]) -> set[int] | None:
        """Looks up the names of one show, and gives None. If none can be asked for now, it gives the shows whose videos
        wait, because a service rests. They wait ``PATIENCE``, so that a service that is gone holds up nothing for ever.
        ``first`` are the shows with videos to make."""
        shows = {f.show for f in noted if f.show is not None}
        due = {show: wait for show, wait in lookup.due(self.store, maker.allowed, time.time()).items()
               if show in shows and self.passed.get(show, 0) < FAILURES}  # fmt: skip
        self.unnamed = {show: since for show, since in self.unnamed.items() if show in due}
        if ready := [show for show, wait in due.items() if not wait]:
            self.shows("working")
            if not self.announced.issuperset(ready):  # and not after each rest of a service
                self.naming, self.told = True, None
                self.say(f"Looking up the names of {len(ready)} shows first")
                self.announced.update(ready)
            # Those that were never refused and never failed go first, and then the one that waits the longest. Else many shows
            # that always fail would be ready again before others had their turn.
            show = min([*(s for s in first if s in ready), *ready], key=lambda s: lookup.failed(self.store, s))
            answers = [answer for *_, answer in lookup.look_up(self.store, maker.allowed, only={show})]
            # Once can be a rest that ended meanwhile, but more often it would be asked for again and again.
            self.passed[show] = 0 if answers else self.passed.get(show, 0) + 1
            return None
        now = time.monotonic()
        held = {show for show in due if now - self.unnamed.setdefault(show, now) < PATIENCE}
        if self.naming and not held:
            self.naming = False
            _named(self.store, maker.allowed, shows, self.say)
        return held

    def _fail(self, key: tuple) -> None:
        self.left.add(key)
        self.failed += 1
        if self.order.answer == "sample" and self.failed == FAILURES:
            orders.end(self.store, self.order, "failed")
            self.say("No sample could be made")

    def _broken(self, key: tuple) -> bool:
        """The model broke down. That is rarely the video's fault, so it is tried again later, but not for ever."""
        self.maker = None
        self.tell("Waiting: the speech model does not run here", "model")
        self.tries[key] = self.tries.get(key, 0) + 1
        if self.tries[key] == FAILURES:
            self._fail(key)
        return False

    def _maker(self) -> Maker:
        if self.maker is None:
            recognizer = self.ears()
            slow(recognizer)
            recognizer.request()  # a model that is not there is said before anything is read
            self.maker = Maker(self.store, recognizer, self.out, self.say, self.top,
                               hearing=lambda names: self.ears(names=names), worker=WORKER,
                               writer=self.writing())  # fmt: skip
        return self.maker

    def _read(self, maker: Maker, one: library.File) -> bool:
        def hear(source, position, path, seen, spans):
            heard = speech.transcribe(self.store, source, position, path, seen, maker.recognizer, spans=spans)
            return recognition.words_of(self.store, heard)

        key, started = self._key("read", one), time.monotonic()
        try:
            found = library.look(self.store, one.path, hear, again=one.reason == "too_slow")
        except StoreError:
            self.left.add(key)
            self.say("read: failed")
            return True
        except BROKEN:
            return self._broken(key)
        if found.reason in UNREAD:
            self.left.add(key)
        else:
            self.timed("read", time.monotonic() - started)
        self.say(f"read: {found.state}, {found.reason}")
        self.told = None
        return True

    def _make(self, maker: Maker, one: library.File) -> bool:
        key, started = self._key("make", one), time.monotonic()
        maker.look_up([one])
        self.count += 1
        result = maker.make(self.count, one)
        if result in [error.__name__ for error in BROKEN]:
            return self._broken(key)
        self.told = None
        if result is None or result in FOR_ALL:
            self.maker = None  # the speech service may have another model when it is back
            self.shows(HELD.get(result, "service_away"))
            return False
        if result != "done":
            self._fail(key)
            return True
        self.timed("make", time.monotonic() - started)
        if self.order.answer == "sample":
            item = self.store.db.execute("SELECT item FROM file WHERE path = ?", (os.fsencode(one.path),)).fetchone()[0]
            orders.end(self.store, self.order, "done", item)
            self.say("The sample is there")
        return True

    def run(self, wait=time.sleep) -> None:
        while True:
            try:
                more = self.turn()
            except STOPS as error:
                word = next((w for kind, w in WAITS if isinstance(error, kind)), "trouble")
                self.tell("Waiting: " + why(error), HELD.get(getattr(error, "reason", ""), word))
                more = self.maker = None  # and starts again with a model as it is then
            waited = 0.0
            while not more and waited < PAUSE:
                wait(BLINK)
                waited += BLINK
                with contextlib.suppress(sqlite3.Error):  # said by the next turn, if it lasts
                    now = orders.newest(self.store)
                    more = (now and now.id) != (self.order and self.order.id) or self._roots() != self.roots


def _there(folder: str) -> str:
    """The folder, or the one above it that it would be made in."""
    while not os.path.isdir(folder) and os.path.dirname(folder) != folder:
        folder = os.path.dirname(folder)
    return folder


def main(argv=None, wait=time.sleep) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("state", help="the state folder of read_library.py")
    parser.add_argument("out", nargs="?", help="the folder for the subtitles, outside every library folder")
    parser.add_argument("--beside", action="store_true", help="put each next to its video, in place of such a folder")
    parser.add_argument("--model", help="folder of a faster-whisper model, which is fetched if"
                        " it is missing and provision_model.py knows its name. Not used with CAPTIONARR_SPEECH")  # fmt: skip
    parser.add_argument("--offer", action="append", metavar="FOLDER", help="the web interface may add this folder, or"
                        " one directly in it, to the library. Without it, CAPTIONARR_OFFER names one")  # fmt: skip
    parser.add_argument("--signs", action="store_true", help="also show translated signs and lyrics at the top")
    parser.add_argument("--answer", choices=orders.ANSWERS, help="only give this answer, for the one that runs")
    parser.add_argument("--show", type=int, metavar="N", help="with --answer sample: a video of this show")
    args = parser.parse_args(argv)
    if args.answer:
        if args.out or args.beside:
            parser.error("--answer makes nothing, so it takes no place for subtitles")
    elif bool(args.out) == args.beside:
        parser.error("name a folder for the subtitles, or --beside, and not both")
    if args.show is not None and args.answer != "sample":
        parser.error("--show needs --answer sample")
    try:
        if not args.answer and remote.address() is None and not args.model:
            parser.error("--model is needed without CAPTIONARR_SPEECH")
    except ValueError as error:
        parser.error(str(error))
    try:
        if args.answer:
            if not os.path.isfile(os.path.join(args.state, "state.db")):
                raise StoreError("there is no library in this state folder; read_library.py makes one")
            with Store(args.state) as store:
                orders.give(store, args.answer, "owner", args.show)
            print("noted")
            return 0
        out = None if args.beside else os.path.realpath(args.out)
        with contextlib.suppress(NoFolder):  # a container starts this before a person could name one
            _outside(args.state, [])
            if out:
                _outside(args.state, [], out)

        offers = args.offer or [f for f in [os.environ.get("CAPTIONARR_OFFER")] if f]

        with Store(args.state) as store, presence.Presence(args.state) as here:
            local = args.model and Local(args.model, lambda t: print(t, flush=True), here.says)

            def ears(**how):
                return remote.chosen(args.state, local)(**how)

            jobs.recover(store, gone=WORKER)  # of one that was ended in the middle of an episode
            Worker(store, args.state, out, ears, lambda t: print(t, flush=True), args.signs, here.says, here.timed,
                   offers, lambda: rewrite.chosen(args.state)).run(wait)  # fmt: skip
    except KeyboardInterrupt:
        print("stopped; the next run goes on from here", flush=True)
        return 130
    except STOPS as error:
        return stopped(error)


if __name__ == "__main__":
    raise SystemExit(main())
