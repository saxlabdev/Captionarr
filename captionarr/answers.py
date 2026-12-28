"""What Captionarr asks about the videos of a library, and what a person answers, for the page Questions.

The answers go through :mod:`captionarr.library`, as those of ``answer_questions.py`` and ``name_videos.py`` do. They
start no work. These classes are part of the contract of ``/api/v1``. A video with an unclear name is told by its path
below the library folder, because nothing else says which one it is. No other path goes out.

A page may be old when somebody answers. So an answer names what was seen there, and one that no longer fits is refused
with ``changed``. ``seen`` is the answer that was there, if any, so nobody replaces one that they do not know of. A yes
to "is it anime?" can then never become one that is also for episodes with official captions.
"""

from __future__ import annotations

import contextlib
import os
from collections.abc import Iterator
from dataclasses import dataclass, field

from . import library, naming
from .private import Refused
from .selection import classify
from .store import Store, StoreError

MOST = 200  # of each kind in one answer
WHO = "operator"
KINDS = ("commentary", "descriptive")


@dataclass(frozen=True)
class Known:
    show: int
    title: str = field(repr=False)
    year: int | None


@dataclass(frozen=True)
class Show:
    """A show with something open, or with an answer. See :class:`captionarr.library.Question`."""

    show: int
    title: str = field(repr=False)
    year: int | None
    open: dict[str, int]  # videos by the reason why they ask
    official: int  # videos with official captions. The answer "on" is also for these
    yes: str | None  # the answer that makes subtitles: "belongs", "on", or None if none would
    answer: str | None  # "belongs", "on" or "off"
    own: int  # of the open videos, those whose episode has an answer of its own


@dataclass(frozen=True)
class Video:
    """A video with an unclear name, or one that a person named."""

    number: int
    name: str = field(repr=False)  # below the library folder
    state: str
    reason: str
    answer: str | None  # "is" or "off"
    title: str | None = field(repr=False)
    year: int | None
    season: int | None
    episode: str | None


@dataclass(frozen=True)
class Sound:
    """One audio stream, as its file describes it."""

    position: int
    language: str | None
    channels: int
    title: str = field(repr=False)
    kind: str | None  # "commentary" or "descriptive"


@dataclass(frozen=True)
class Sounds:
    """Videos of one show whose files say the same about their sounds. One choice is for all of them."""

    number: int
    title: str = field(repr=False)
    year: int | None
    reasons: tuple[str, ...]
    streams: tuple[Sound, ...]
    chosen: tuple[int, ...]  # positions, and none while it asks
    videos: int
    example: str = field(repr=False)  # the name of one file, without its folder


@dataclass(frozen=True)
class Questions:
    open: int  # shows and videos that ask, also those that are left out here. A show whose sound is unclear is one
    more: bool
    shows: tuple[Show, ...]  # those that ask, and then those with an answer, the newest first
    videos: tuple[Video, ...]  # the same
    known: tuple[Known, ...]  # the shows that a video can belong to
    sounds: tuple[Sounds, ...]  # those that ask, and then those with a choice


@dataclass(frozen=True)
class Episode:
    item: int | None  # None until one of its files was read. Then it can be answered for
    season: int | None
    episode: str
    reasons: tuple[str, ...]
    ready: bool  # it gets a subtitle
    official: bool
    yes: str | None
    answer: str | None


@dataclass(frozen=True)
class Episodes:
    show: int
    episodes: tuple[Episode, ...]


@contextlib.contextmanager
def opened(folder, write: bool = False) -> Iterator[Store]:
    """The library that is there, for one question or answer. One of another version is refused and left as it is."""
    try:
        store = Store.existing(folder, write=write)
    except StoreError as error:
        raise Refused("version") from error
    with store:
        yield store


def shown(text: str) -> str:
    """A name comes from a file, so it may hold what is no text at all. That could not even be sent."""
    return "".join(c if c.isprintable() else "\ufffd" for c in text)


def _newest(store: Store, sql: str) -> dict[int, int]:
    return dict(tuple(row) for row in store.db.execute(sql))


def questions(store: Store) -> Questions:
    asked, named = library.questions(store), library.unnamed(store)
    shows = [
        Show(q.show, shown(q.title), q.year, q.open, q.official, q.yes, q.answer, q.own)
        for q in asked
    ]
    videos = [
        Video(u.number, shown(u.name), *u.now, u.answer, u.title and shown(u.title), u.year, u.season, u.episode)
        for u in named
    ]
    last = _newest(store, "SELECT show, max(id) FROM wanted WHERE show IS NOT NULL GROUP BY show")
    said = _newest(store, "SELECT unnamed, max(id) FROM named GROUP BY unnamed")
    parts = (
        [s for s in shows if s.open],
        sorted((s for s in shows if not s.open), key=lambda s: -last[s.show]),
        [v for v in videos if not v.answer],
        sorted((v for v in videos if v.answer), key=lambda v: -said[v.number]),
    )
    rows = store.db.execute(
        "SELECT DISTINCT w.id, w.title, w.year FROM show w JOIN file f ON f.show = w.id"
        " ORDER BY w.title COLLATE NOCASE, w.year, w.id"
    )
    known = tuple(Known(row["id"], shown(row["title"]), row["year"]) for row in rows)
    parts += tuple([_sounds(one) for one in library.sounds(store, answered)[0]] for answered in (False, True))
    a, b, c, d, e, f = (tuple(part[:MOST]) for part in parts)
    return Questions(len(parts[0]) + len(parts[2]), any(len(p) > MOST for p in parts), a + b, c + d, known, e + f)


def _sounds(one: library.Sounds) -> Sounds:
    streams = tuple(
        Sound(a.position, a.language, a.channels, shown(a.title), kind if kind in KINDS else None)
        for a, (kind, _) in ((a, classify(a)) for a in one.streams)
    )
    example = shown(os.path.basename(one.videos[0][1]))
    return Sounds(one.number, shown(one.title), one.year, one.reasons, streams, one.chosen, len(one.videos), example)


def episodes(store: Store, show: int) -> Episodes:
    return Episodes(
        show,
        tuple(
            Episode(e.item, e.season, e.episode, tuple(dict.fromkeys(reason for _, reason in e.now)),
                    any(state == "ready" for state, _ in e.now), e.official, e.yes, e.answer)
            for e in _of(store, show).values()
        ),
    )  # fmt: skip


def _of(store: Store, show: int) -> dict:
    """The episodes of a show by their item, or by their place while they have none."""
    if show not in {row[0] for row in store.db.execute("SELECT id FROM show")}:
        raise Refused("changed")
    return {e.item or (e.season, e.episode): e for e in library.episodes(store, show)}


def _fits(one, answer: str, seen: str | None) -> None:
    """Whether this answer is one that the page could offer, and still offers."""
    if one is None or one.answer != seen or (answer == "open" and not seen):
        raise Refused("changed")
    if answer in ("belongs", "on") and answer != one.yes:
        raise Refused("changed")


def for_show(store: Store, show: int, answer: str, seen: str | None = None) -> None:
    _fits({one.show: one for one in library.questions(store)}.get(show), answer, seen)
    library.choose(store, answer, WHO, show=show)


def for_episode(store: Store, show: int, item: int, answer: str, seen: str | None = None) -> None:
    _fits(_of(store, show).get(item), answer, seen)
    library.choose(store, answer, WHO, item=item)


def for_video(
    store: Store,
    number: int,
    answer: str,
    seen: str | None = None,
    *,
    show: int | None = None,
    title: str | None = None,
    episode: str = "",
) -> None:
    """``answer`` is "is", "off" or "open". For "is" there is a show that is known, or else a title, and the episode."""
    _fits({v.number: v for v in library.unnamed(store)}.get(number), answer, seen)
    what: tuple | str = answer
    if answer == "is":
        if show is None and (which := naming.title(title or "")) is None:
            raise Refused("title")
        if show is not None:
            if show not in {row[0] for row in store.db.execute("SELECT DISTINCT show FROM file")}:
                raise Refused("changed")
            which = show
        if (place := naming.place(episode)) is None:
            raise Refused("episode")
        what = (which, *place)
    try:
        library.name(store, {number: what}, WHO)
    except StoreError as error:  # all else was looked at above
        raise Refused("same_title" if title and show is None else "changed") from error


def for_sound(store: Store, number: int, position: int | None, seen: tuple[int, ...] = ()) -> None:
    """The sound at this position, for all videos of this number. ``None`` takes the choice back."""
    both = (one for answered in (False, True) for one in library.sounds(store, answered)[0])
    group = next((one for one in both if one.number == number), None)
    if group is None or _sounds(group).chosen != tuple(seen):
        raise Refused("changed")
    try:
        if position is None:
            library.undo_sounds(store, [group], WHO)
        else:
            library.choose_sounds(store, [(group, position)], WHO)
    except StoreError as error:  # also if there is no such sound, or no choice
        raise Refused("changed") from error
