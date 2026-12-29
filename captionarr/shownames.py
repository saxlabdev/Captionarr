"""The names of a show for the page Names: what the lookup found, and what a person says about it.

A person can add names, write a found one in another way, or leave it out. All of that is a personal choice of
:mod:`captionarr.glossary` for this one show. So it stands above every source, it stays when a source changes, and
taking it back shows what was found. Nothing is asked online here, and no subtitle that is there changes.

These classes are part of the contract of ``/api/v1``. ``seen`` tells which choice the page showed. An answer to another
one is refused with ``changed``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from . import glossary, lookup
from .answers import shown
from .private import Refused
from .store import Store, _writing

MOST = 2000  # choices of a person for one show


@dataclass(frozen=True)
class Counted:
    show: int
    title: str = field(repr=False)
    year: int | None
    found: int  # different names of the lookup
    own: int  # choices of a person


@dataclass(frozen=True)
class ShowNames:
    lookup: bool  # a service for names is allowed. Without one, what it found is not used
    shows: tuple[Counted, ...]


@dataclass(frozen=True)
class NameSource:
    """An entry that names come from. ANN wants to be named with this link wherever its names are shown."""

    service: str  # "wikidata" or "ann"
    page: str


@dataclass(frozen=True)
class Name:
    name: str = field(repr=False)  # as it was found or added. An answer is about this
    text: str | None = field(repr=False)  # how it is written in the subtitles, or None if it is left out
    services: tuple[str, ...]  # that found it. Without one a person added it
    seen: int  # the choice of a person, or 0


@dataclass(frozen=True)
class Names:
    show: int
    title: str = field(repr=False)
    answer: str  # see ``lookup.State``, or "unused" for a show without a video that gets a subtitle
    names: tuple[Name, ...]  # those that only a person gave come first
    sources: tuple[NameSource, ...]


def _scope(show: int) -> glossary.Scope:
    return glossary.Scope(series=str(show))


def _own(store: Store, show: int) -> dict[str, glossary.Choice]:
    scope = _scope(show)
    return {c.term: c for c in glossary.choices(store) if c.scope == scope and c.term is not None}


def shows(store: Store, allowed: bool = False) -> ShowNames:
    sql = """SELECT w.id, w.title, w.year, (SELECT count(DISTINCT n.text) FROM show_name n WHERE n.show = w.id) found
        FROM show w WHERE w.id IN (SELECT show FROM file) ORDER BY w.title COLLATE NOCASE, w.year, w.id"""
    own: dict[str | None, int] = {}
    for c in glossary.choices(store):
        if c.term is not None and c.scope == glossary.Scope(series=c.scope.series):
            own[c.scope.series] = own.get(c.scope.series, 0) + 1
    rows = store.db.execute(sql).fetchall()
    return ShowNames(allowed, tuple(Counted(n, shown(title), year, found, own.get(str(n), 0)) for n, title, year, found in rows))


def _title(store: Store, show: int) -> str:
    """The title of a show of the library. Any other is refused."""
    row = None
    if 0 <= show < 2**63:
        sql = "SELECT title FROM show WHERE id = ? AND id IN (SELECT show FROM file)"
        row = store.db.execute(sql, (show,)).fetchone()
    if row is None:
        raise Refused("changed")
    return shown(row["title"])


def names(store: Store, show: int) -> Names:
    title, own = _title(store, show), _own(store, show)
    services: dict[str, list[str]] = {}
    pages: dict[tuple[str, str], None] = {}
    for one in lookup.names(store, show):
        by = services.setdefault(one.text, [])
        if one.service not in by:
            by.append(one.service)
        pages[one.service, lookup.PAGES[one.service].format(one.entry)] = None

    def row(name: str) -> Name:
        choice = own.get(name)
        text = name if choice is None else None if choice.left_out else choice.text
        return Name(name, text, tuple(services.get(name, ())), choice.order if choice else 0)

    order = [*(name for name in own if name not in services), *services]
    answer = next((s.answer for s in lookup.states(store) if s.show == show), "unused")
    return Names(show, title, answer, tuple(map(row, order)), tuple(NameSource(*page) for page in pages))


def _line(text: str | None) -> str:
    text = " ".join((text or "").split())
    if not glossary._plain(text) or not text.isprintable() or not any(c.isalpha() for c in text):
        raise Refused("name")
    return text


def _room(own: int) -> None:
    if own > MOST:
        raise Refused("many")


def add(store: Store, show: int, texts: Iterable[str]) -> None:
    """All of them or none. A name that is there already stays as it is, also if it was corrected or left out."""
    new = list(dict.fromkeys(map(_line, texts)))
    with _writing(store.db):
        _title(store, show)
        own = _own(store, show)
        there = {*own, *(c.text for c in own.values()), *(n.text for n in lookup.names(store, show))}
        new = [text for text in new if text not in there]
        _room(len(own) + len(new))
        for text in new:
            glossary._record(store, glossary.Choice(text, _scope(show), term=text), text)


def say(store: Store, show: int, name: str, answer: str, text: str | None, seen: int) -> None:
    """``answer`` is "is" with a text, "out", or "open", which takes back what a person said."""
    wanted = _line(text) if answer == "is" else name
    with _writing(store.db):
        _title(store, show)
        own = _own(store, show)
        old = own.get(name)
        if (old.order if old else 0) != seen or (old is None and name not in {n.text for n in lookup.names(store, show)}):
            raise Refused("changed")
        if answer == "open":
            if old is None:
                raise Refused("changed")
            glossary._record(store, old, None)
            return
        _room(len(own) + (old is None))
        glossary._record(store, glossary.Choice(wanted, _scope(show), term=name, left_out=answer == "out"), wanted)
