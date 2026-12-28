"""Whether something works through a library now, and what it waits for, for the web interface.

It holds a lock on a small file in the state folder, and the system lets go of the lock when the program ends, however
that happens. So one that crashed is never shown as running, and a second one does not start. The file holds one word.
"""

from __future__ import annotations

import fcntl
import os
import pathlib
import time

from .store import StoreError

NAME = "worker"
WORDS = (
    "idle",  # there is nothing that it was told to do
    "working",
    "nothing",  # all that is ready is done
    "videos_away",  # a drive is gone, or files are still being copied
    "closed",  # a folder for subtitles cannot be written to
    "not_allowed",  # the speech service was not allowed
    "service_away",
    "model",  # there is no model that fits, or it does not run here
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
        self.word = None
        self.says("idle")

    def says(self, word: str) -> None:
        if word not in WORDS:
            raise ValueError("no such word")
        if word != self.word:
            os.pwrite(self.file, word.encode().ljust(20), 0)  # always as long, so none is read half
            self.word = word

    def __enter__(self) -> Presence:
        return self

    def __exit__(self, *_) -> None:
        os.close(self.file)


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
        word = os.pread(file, 20, 0).decode("ascii", "replace").strip()
        return word if word in WORDS else "trouble" if word else "idle"  # it has only just started
    finally:
        os.close(file)
