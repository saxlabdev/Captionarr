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
    hours: float | None  # at most, for all that is left, from what one video took. None while that is not known
    made: int  # of the ready ones, those that have one. This does not say that the file is still there


def _hours(ready: int, unread: int, took: dict[str, float]) -> float | None:
    """As if every video that was not looked at yet got a subtitle."""
    if "make" not in took or (unread and "read" not in took):
        return None
    return round(((ready + unread) * took["make"] + unread * took.get("read", 0.0)) / 3600, 2)


def work(store: Store, worker: str | None, took: dict[str, float] | None = None) -> Work:
    order, sample = orders.newest(store), None
    files, made = library.files(store), {row[0] for row in store.db.execute(MADE)}  # with the answers of a person
    ready = [f for f in files if f.state == "ready"]
    if order and order.item is not None:
        row = store.db.execute("SELECT work, season, episode FROM item WHERE id = ?", (order.item,)).fetchone()
        sample = Sample(shown(row["work"] or ""), row["season"], row["episode"])
    unread, there = sum(f.reason in UNREAD for f in files), sum(f.item in made for f in ready)
    return Work(
        worker, order.id if order else 0, order and order.answer, order and order.end, sample,
        len(files), unread, len(ready), _hours(len(ready) - there, unread, took or {}), there,
    )  # fmt: skip


def answer(store: Store, given: str, seen: int) -> None:
    """``seen`` is the order that the page showed. An old page can end the work, but not start it."""
    now = orders.newest(store)
    if given != "stop" and seen != (now.id if now else 0):
        raise Refused("changed")
    orders.give(store, given, WHO)
