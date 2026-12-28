"""Which folders are the library, and which ones a page may add to it.

The web interface has no access to the videos. So ``run_library.py``, which has it, notes the folders that it was told to
offer, and those directly in them. A page can only send the number of one of them back, never a path. The classes are
part of the contract of ``/api/v1``.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass, field

from . import library
from .answers import shown
from .private import Refused
from .store import Store, StoreError, _writing

MOST = 200  # so many are listed


@dataclass(frozen=True)
class Named:
    name: str = field(repr=False)  # the whole path, as Captionarr sees it
    kind: str  # "anime" or "mixed"
    videos: int


@dataclass(frozen=True)
class Offered:
    number: int
    name: str = field(repr=False)


@dataclass(frozen=True)
class Folders:
    named: tuple[Named, ...]
    offered: tuple[Offered, ...]  # without those that overlap with a named one
    more: bool  # there are others that are not listed


def _found(tops: Iterable, keep: Iterable) -> set[bytes]:
    kept, found = [os.path.realpath(place) for place in keep], set()
    for top in {os.path.realpath(top) for top in tops}:
        try:
            with os.scandir(top) as entries:
                below = [e.path for e in entries if e.is_dir(follow_symlinks=False) and not library.skipped(e.name)]
        except OSError:  # it is not there, or cannot be read
            continue
        found.update(p for p in (top, *below) if not any(os.path.commonpath([p, place]) == p for place in kept))
    return {os.fsencode(path) for path in found}


def offer(store: Store, tops: Iterable, keep: Iterable = ()) -> None:
    """Notes what may be chosen now. ``keep`` are places that Captionarr writes in: no library folder may hold them."""
    found = _found(tops, keep)
    noted = {row["path"] for row in store.db.execute("SELECT path FROM offered")}
    if found == noted:
        return
    with _writing(store.db):
        store.db.executemany("DELETE FROM offered WHERE path = ?", [(path,) for path in noted - found])
        store.db.executemany("INSERT OR IGNORE INTO offered (path) VALUES (?)", [(path,) for path in sorted(found - noted)])


def _open(store: Store) -> dict[int, str]:
    roots = [os.fsdecode(row["path"]) for row in store.db.execute("SELECT path FROM root")]
    rows = store.db.execute("SELECT id, path FROM offered ORDER BY path").fetchall()
    return {row["id"]: path for row in rows if not library.overlaps(path := os.fsdecode(row["path"]), roots)}


def folders(store: Store) -> Folders:
    sql = "SELECT r.path, r.kind, (SELECT count(*) FROM file f WHERE f.root = r.id) videos FROM root r ORDER BY r.id"
    named = tuple(Named(shown(os.fsdecode(path)), kind, videos) for path, kind, videos in store.db.execute(sql))
    offered = [Offered(number, shown(path)) for number, path in _open(store).items()]
    return Folders(named, tuple(offered[:MOST]), len(offered) > MOST)


def choose(store: Store, number: int, kind: str) -> None:
    """The process of the page does not see the folder, so the worker finds out whether it is still there."""
    if kind not in library.KINDS:
        raise StoreError("a library folder is anime or mixed")
    with _writing(store.db):
        path = _open(store).get(number)
        if path is None:  # no longer offered, or it overlaps with one that was named since
            raise Refused("changed")
        library.insert(store, path, kind)


def drop_gone(store: Store) -> int:
    """Takes back the library folders that were deleted before a video was found in them. Gives how many.

    Where the folder around it is away too, that may be a drive, and nothing is dropped. One that is a drive itself is
    dropped, and offered again at the next start."""
    sql = "SELECT id, path FROM root WHERE id NOT IN (SELECT root FROM file)"
    gone = [(row["id"],) for row in store.db.execute(sql) if _deleted(os.fsdecode(row["path"]))]
    if gone:
        with _writing(store.db):
            store.db.executemany("DELETE FROM root WHERE id = ? AND id NOT IN (SELECT root FROM file)", gone)
    return len(gone)


def _deleted(path: str) -> bool:
    return not os.path.lexists(path) and os.path.isdir(os.path.dirname(path))
