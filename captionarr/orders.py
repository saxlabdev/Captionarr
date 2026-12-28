"""What a person said about the library as a whole: make one sample, go on with all, or stop.

The newest answer counts. Without one nothing is read, heard or written, so an install or an update starts nothing.
A sample is over once its end is noted, also after a restart. The answers stay as they were given.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from .private import Refused
from .store import Store, StoreError, _writing

ANSWERS = ("sample", "all", "stop")
ENDS = ("done", "nothing_ready", "failed")


@dataclass(frozen=True)
class Order:
    id: int
    answer: str
    show: int | None  # only for a sample, if the person named one
    created: float
    end: str | None  # of a sample: one of ENDS
    item: int | None  # the episode that got the subtitle

    @property
    def open(self) -> bool:
        return self.answer == "all" or (self.answer == "sample" and self.end is None)


def newest(store: Store) -> Order | None:
    row = store.db.execute(
        "SELECT o.*, e.result, e.item FROM library_order o LEFT JOIN library_order_end e ON e.library_order = o.id"
        " ORDER BY o.id DESC LIMIT 1"
    ).fetchone()
    return row and Order(row["id"], row["answer"], row["show"], row["created"], row["result"], row["item"])


def give(store: Store, answer: str, by: str, show: int | None = None, seen: int | None = None) -> Order:
    """``seen`` is the order that the person knew, or 0. If there is a newer one, only a stop is kept."""
    if answer not in ANSWERS or not by or (show is not None and answer != "sample"):
        raise StoreError("an answer is sample, all or stop, says who gave it, and only a sample can name a show")
    with _writing(store.db):
        now = newest(store)
        if seen is not None and answer != "stop" and seen != (now.id if now else 0):
            raise Refused("changed")
        if show is not None and not store.db.execute("SELECT 1 FROM show WHERE id = ?", (show,)).fetchone():
            raise StoreError("there is no such show")
        sql = "INSERT INTO library_order (answer, show, given_by, created) VALUES (?, ?, ?, ?)"
        store.db.execute(sql, (answer, show, by, time.time()))
    return newest(store)


def end(store: Store, order: Order, result: str, item: int | None = None) -> None:
    if order.answer != "sample" or result not in ENDS or (item is not None) != (result == "done"):
        raise StoreError("only a sample ends, and only one that is done has an episode")
    with _writing(store.db):
        sql = "INSERT INTO library_order_end (library_order, result, item, created) VALUES (?, ?, ?, ?)"
        store.db.execute(sql, (order.id, result, item, time.time()))
