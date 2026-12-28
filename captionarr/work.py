"""How the work on the library stands, and what a person says about it, for the dashboard.

The answers are those of :mod:`captionarr.orders`, and ``run_library.py`` acts on them. This starts nothing by itself, so
it also says whether that program runs. These classes are part of the contract of ``/api/v1``. No path goes out.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import library, orders
from .answers import WHO, shown
from .private import Refused
from .store import Store

MADE = "SELECT DISTINCT p.item FROM publication p JOIN delivery d ON d.publication = p.id WHERE d.state = 'verified'"
UNREAD = ("not_read", "still_copying", "too_slow")


@dataclass(frozen=True)
class Sample:
    title: str = field(repr=False)
    season: int | None
    episode: str | None


@dataclass(frozen=True)
class Work:
    worker: str | None  # a word of captionarr/presence.py, or None if nothing runs
    order: int  # the number of the newest answer, or 0. It comes along with the next one
    answer: str | None  # "sample", "all" or "stop"
    end: str | None  # of a sample: "done", "nothing_ready" or "failed"
    sample: Sample | None  # the episode that got the subtitle
    videos: int
    unread: int
    ready: int  # these get subtitles
    made: int  # of the ready ones, those that have one. This does not say that the file is still there


def work(store: Store, worker: str | None) -> Work:
    order, sample = orders.newest(store), None
    files, made = library.files(store), {row[0] for row in store.db.execute(MADE)}  # with the answers of a person
    ready = [f for f in files if f.state == "ready"]
    if order and order.item is not None:
        row = store.db.execute("SELECT work, season, episode FROM item WHERE id = ?", (order.item,)).fetchone()
        sample = Sample(shown(row["work"] or ""), row["season"], row["episode"])
    return Work(
        worker, order.id if order else 0, order and order.answer, order and order.end, sample,
        len(files), sum(f.reason in UNREAD for f in files), len(ready), sum(f.item in made for f in ready),
    )  # fmt: skip


def answer(store: Store, given: str, seen: int) -> None:
    """``seen`` is the order that the page showed. An old page can end the work, but not start it."""
    now = orders.newest(store)
    if given != "stop" and seen != (now.id if now else 0):
        raise Refused("changed")
    orders.give(store, given, WHO)
