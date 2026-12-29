"""The names of a show for its page: what the lookup found, and what a person says about it.

A person can write a found name in another way, or leave it out. Both are personal choices of :mod:`captionarr.glossary`
for this one show. So they stand above every source, stay when a source changes, and taking one back shows what was found.
Nothing is asked online here, and no subtitle that is there changes.

These classes are part of the contract of ``/api/v1``. ``seen`` tells which choice the page showed. An answer to another
one is refused with ``changed``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import glossary, lookup
from .private import Refused
from .store import Store, _writing


@dataclass(frozen=True)
class NameSource:
    """An entry that names come from. ANN wants to be named with this link wherever its names are shown."""

    service: str  # see ``lookup.SHARES``
    page: str


@dataclass(frozen=True)
class Name:
    name: str = field(repr=False)  # as it was found. An answer is about this
    text: str | None = field(repr=False)  # how it is written in the subtitles, or None if it is left out
    services: tuple[str, ...]  # that found it. Without one it was found once, and corrected or left out
    seen: int  # the choice of a person, or 0


@dataclass(frozen=True)
class Names:
    show: int
    answer: str  # see ``lookup.State``, or "unused" for a show without a video that gets a subtitle
    names: tuple[Name, ...]
    sources: tuple[NameSource, ...]


def _scope(show: int) -> glossary.Scope:
    return glossary.Scope(series=str(show))


def _own(store: Store, show: int) -> dict[str, glossary.Choice]:
    scope = _scope(show)
    return {c.term: c for c in glossary.choices(store) if c.scope == scope and c.term is not None}


def _known(store: Store, show: int) -> None:
    """Refuses what is no show of the library."""
    sql = "SELECT 1 FROM file WHERE show = ?"
    if not 0 <= show < 2**63 or store.db.execute(sql, (show,)).fetchone() is None:
        raise Refused("changed")


def names(store: Store, show: int, titles: bool = False) -> Names:
    """``titles``: a show without a number can be asked for too, as in :func:`lookup.states`."""
    _known(store, show)
    own = _own(store, show)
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

    order = sorted({*own, *services}, key=lambda name: (name.casefold(), name))
    answer = next((s.answer for s in lookup.states(store, titles) if s.show == show), "unused")
    return Names(show, answer, tuple(map(row, order)), tuple(NameSource(*page) for page in pages))


def _line(text: str | None) -> str:
    text = " ".join((text or "").split())
    if not glossary._plain(text) or not text.isprintable() or not any(c.isalpha() for c in text):
        raise Refused("name")
    return text


def say(store: Store, show: int, name: str, answer: str, text: str | None, seen: int) -> None:
    """``answer`` is "is" with a text, "out", or "open", which takes back what a person said."""
    wanted = _line(text) if answer == "is" else name
    with _writing(store.db):
        _known(store, show)
        own = _own(store, show)
        old = own.get(name)
        if (old.order if old else 0) != seen or (old is None and name not in {n.text for n in lookup.names(store, show)}):
            raise Refused("changed")
        if answer == "open":
            if old is None:
                raise Refused("changed")
            glossary._record(store, old, None)
            return
        glossary._record(store, glossary.Choice(wanted, _scope(show), term=name, left_out=answer == "out"), wanted)
