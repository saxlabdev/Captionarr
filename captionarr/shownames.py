"""The names of a show for its page: what the lookup found, and what a person says about it.

A person can write a found name in another way, or leave it out. Both are personal choices of :mod:`captionarr.glossary`
for this one show. So they stand above every source, stay when a source changes, and taking one back shows what was found.
Found names that differ only in capitals, in the kind of apostrophe or in how an accent is stored are one name here.
Nothing is asked online here, and no subtitle that is there changes.

These classes are part of the contract of ``/api/v1``. ``seen`` tells which choice the page showed. An answer to another
one is refused with ``changed``.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from . import glossary, lookup, names as spelled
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
    """What a person said about the names of this show, by what is the same for all spellings of one."""
    scope = _scope(show)
    return {spelled._key(c.term): c for c in glossary.choices(store) if c.scope == scope and c.term is not None}


def terms(store: Store, show: int, allowed: bool) -> tuple[glossary.Term, ...]:
    """The names for an episode of this show. Those that a lookup found count only if that is ``allowed``.

    A person's choice is always there together with the name that it is about. The translation of an episode often has
    that one, and without it nothing would lead to the correction."""
    own, scope = _own(store, show), _scope(show)
    known = lookup.spellings(store, show, scope)
    found, whole = known if allowed else (), {s.text for s in known if s.whole}
    about = {key: choice.term for key, choice in own.items()}
    spellings = [replace(s, name=about.get(spelled._key(s.text), s.name)) for s in found]
    missing = set(about.values()) - {s.text for s in found}
    spellings += [glossary.Spelling(term, term, "wiki_metadata", scope, whole=term in whole) for term in sorted(missing)]
    return glossary.resolve(spellings, glossary.choices(store), scope)


def left_out(store: Store, show: int) -> list[str]:
    """The names that a person does not want in this show, as they were found."""
    return [choice.term for choice in _own(store, show).values() if choice.left_out]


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
    called = {key: choice.term for key, choice in own.items()}  # each name in one spelling
    pages: dict[tuple[str, str], None] = {}
    for one in lookup.names(store, show):
        by = services.setdefault(called.setdefault(spelled._key(one.text), one.text), [])
        if one.service not in by:
            by.append(one.service)
        pages[one.service, one.page] = None

    def row(key: str, name: str) -> Name:
        choice = own.get(key)
        text = name if choice is None else None if choice.left_out else choice.text
        return Name(name, text, tuple(services.get(name, ())), choice.order if choice else 0)

    order = sorted(called.items(), key=lambda one: (one[1].casefold(), one[1]))
    answer = next((s.answer for s in lookup.states(store, titles) if s.show == show), "unused")
    return Names(show, answer, tuple(row(*one) for one in order), tuple(NameSource(*page) for page in pages))


def _line(text: str | None) -> str:
    text = " ".join((text or "").split())
    if not glossary._plain(text) or not text.isprintable() or not any(c.isalpha() for c in text):
        raise Refused("name")
    return text


def say(store: Store, show: int, name: str, answer: str, text: str | None, seen: int) -> None:
    """``answer`` is "is" with a text, "out", or "open", which takes back what a person said."""
    wanted = _line(text) if answer == "is" else name  # a choice needs a text. Of one that is left out it is not used
    with _writing(store.db):
        _known(store, show)
        own = _own(store, show)
        old = own.get(spelled._key(name))
        if (old.order if old else 0) != seen or (old is None and name not in {n.text for n in lookup.names(store, show)}):
            raise Refused("changed")
        if answer == "open":
            if old is None:
                raise Refused("changed")
            glossary._record(store, old, None)
            return
        glossary._record(store, glossary.Choice(wanted, _scope(show), term=old.term if old else name, left_out=answer == "out"), wanted)
