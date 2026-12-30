"""Whether something works through a library now, and what it waits for, for the web interface.

It holds a lock on a small file in the state folder, and the system lets go of the lock when the program ends, however
that happens. So one that crashed is never shown as running, and a second one does not start. The file holds one word,
and how long one video took on average, first to look at it and then to make its subtitle.
"""

from __future__ import annotations

import contextlib
import fcntl
import os
import pathlib
import time

from .store import StoreError

NAME = "worker"
WORD, TIME = 20, 10  # bytes in the file, always as many, so nothing is read half
RECENT = 0.2  # how much the newest video counts in the average
STEPS = ("read", "make")
WORDS = (
    "idle",  # there is nothing that it was told to do
    "working",
    "nothing",  # all that is ready is done
    "videos_away",  # a drive is gone, or files are still being copied
    "closed",  # a folder for subtitles cannot be written to
    "not_allowed",  # the speech service was not allowed
    "service_away",
    "names_away",  # a service for names does not answer, and the videos left wait for it a while
    "key",  # there is no key for the speech service, or it has another one
    "clock",  # the clock here and the one of the speech service differ
    "fetching",  # the speech model, at the first start
    "model",  # there is no model that fits, or it does not run here
    "repair_key",  # there is no key for the repair of the lines, or it is not valid
    "repair_off",  # the repair was not allowed
    "repair_credit",
    "repair_limit",
    "repair_away",
    "another_run",  # another program has work that is not finished
    "trouble",  # what the program itself says
)


class Presence:
    def __init__(self, folder):
        self.file = os.open(pathlib.Path(folder) / NAME, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o644)  # another user may show it
        for again in range(10):  # a page that looks holds the lock for a moment
            try:
                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.05)
        else:
            os.close(self.file)
            raise StoreError("another run_library.py works on this library already")
        self.word, self.took = None, _took(self.file)
        self.says("idle")

    def says(self, word: str) -> None:
        if word not in WORDS:
            raise ValueError("no such word")
        if word != self.word:
            os.pwrite(self.file, word.encode().ljust(WORD), 0)
            self.word = word

    def timed(self, step: str, seconds: float) -> None:
        """``step`` is "read" or "make". The average is kept for the next start."""
        old = self.took.get(step)
        self.took[step] = seconds if old is None else old + RECENT * (seconds - old)
        times = (f"{self.took[s]:.1f}" if s in self.took else "" for s in STEPS)
        os.pwrite(self.file, "".join(t[:TIME].ljust(TIME) for t in times).encode(), WORD)

    def __enter__(self) -> Presence:
        return self

    def __exit__(self, *_) -> None:
        os.close(self.file)


def _took(file) -> dict[str, float]:
    said, found = os.pread(file, len(STEPS) * TIME, WORD).decode("ascii", "replace"), {}
    for n, step in enumerate(STEPS):
        with contextlib.suppress(ValueError):  # not known yet
            seconds = float(said[n * TIME : (n + 1) * TIME])
            if 0 <= seconds < float("inf"):
                found[step] = seconds
    return found


def took(folder) -> dict[str, float]:
    """Seconds for one video by step, "read" and "make", as far as they are known."""
    try:
        file = os.open(pathlib.Path(folder) / NAME, os.O_RDONLY | os.O_CLOEXEC)
    except FileNotFoundError:
        return {}
    try:
        return _took(file)
    finally:
        os.close(file)


def seen(folder) -> str | None:
    """One of the words above, or None if nothing runs."""
    try:
        file = os.open(pathlib.Path(folder) / NAME, os.O_RDONLY | os.O_CLOEXEC)
    except FileNotFoundError:
        return None
    try:
        fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return None
    except BlockingIOError:
        word = os.pread(file, WORD, 0).decode("ascii", "replace").strip()
        return word if word in WORDS else "trouble" if word else "idle"  # it has only just started
    finally:
        os.close(file)
