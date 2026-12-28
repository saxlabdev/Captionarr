"""How every video of the library stands, and why, for the page Library.

It says what :func:`captionarr.library.files` works out from what is noted, and only reads. These classes are part of the
contract of ``/api/v1``. A video that belongs to no show is told by its path below the library folder, because nothing
else says which one it is. No other path goes out.
"""

from __future__ import annotations

import collections
import os
import re
import time
from dataclasses import dataclass, field

from . import library
from .answers import shown
from .store import Store
from .work import MADE

STATES = ("done", "asks", "held", "ready", "waiting", "skipped")  # what a person can do something about comes early
MOST = 100_000  # rows in one answer


@dataclass(frozen=True)
class Reason:
    state: str  # as in captionarr/library.py, or "done"
    reason: str  # a fixed word. With "done" it is "made"
    videos: int


@dataclass(frozen=True)
class Reasons:
    videos: int
    groups: tuple[Reason, ...]  # every video is in one


@dataclass(frozen=True)
class Seen:
    title: str | None = field(repr=False)
    year: int | None
    season: int | None
    episode: str | None
    name: str | None = field(repr=False)  # below the library folder, only for a video without a show


@dataclass(frozen=True)
class Listed:
    videos: int  # also those that are left out here
    rows: tuple[Seen, ...]


def _grouped(store: Store, now: float | None) -> dict[tuple[str, str], list[str]]:
    """The paths by state and reason. A subtitle that was made does not have to be there still."""
    made, found = {row[0] for row in store.db.execute(MADE)}, collections.defaultdict(list)
    for one in library._files(store, time.time() if now is None else now):
        done = one.state == "ready" and one.item in made
        found[("done", "made") if done else (one.state, one.reason)].append(one.path)
    return found


def reasons(store: Store, now: float | None = None) -> Reasons:
    with store.reading():
        found = _grouped(store, now)
    groups = [Reason(*group, len(paths)) for group, paths in found.items()]
    groups.sort(key=lambda g: (STATES.index(g.state), -g.videos, g.reason))
    return Reasons(sum(g.videos for g in groups), tuple(groups))


def _order(one: Seen) -> tuple:
    def natural(text):
        return re.sub(r"\d+", lambda n: n[0].zfill(12), (text or "").casefold())

    return natural(one.title), one.year or 0, one.season or 0, natural(one.episode), natural(one.name)


def listed(store: Store, state: str, reason: str, limit: int, now: float | None = None) -> Listed:
    with store.reading():
        paths = set(_grouped(store, now).get((state, reason), ()))
        rows = store.db.execute(
            "SELECT f.path, f.season, f.episode, s.title, s.year, r.path AS top FROM file f JOIN root r ON r.id = f.root"
            " LEFT JOIN show s ON s.id = f.show"
        ).fetchall()
    found = []
    for row in rows:
        path = os.fsdecode(row["path"])
        if path not in paths:
            continue
        name = None if row["title"] else shown(os.path.relpath(path, os.fsdecode(row["top"])))
        found.append(Seen(row["title"] and shown(row["title"]), row["year"], row["season"], row["episode"], name))
    return Listed(len(found), tuple(sorted(found, key=_order)[:limit]))
