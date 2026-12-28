"""The character names of a show from Wikidata and Anime News Network (ANN), as decision 0015 allows it.

    look_up    asks for every show that is new or has new episodes, one request after another
    states     what is known of each show, and why one has no names
    names      the names of a show, each with its service, entry and time
    spellings  the same for ``glossary.resolve``
    forget     deletes everything of one service

Only a show with a video that gets a subtitle is asked for, by its public number and never by its title. Wikidata says
which entry of ANN belongs to it. ANN has an entry for each season, so its own links to sequels are followed.
Nothing here starts by itself, and nothing changes a subtitle.
"""

from __future__ import annotations

import json
import os
import re
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from . import glossary, library, online, sharing
from .access import Refused
from .store import Store, _writing

WIKIDATA, ANN = "wikidata", "ann"
SHARES = {WIKIDATA: sharing.WIKIDATA, ANN: sharing.ANN}
PAGES = {
    WIKIDATA: "https://www.wikidata.org/wiki/{}",
    ANN: "https://www.animenewsnetwork.com/encyclopedia/anime.php?id={}",
}
WEEK = 7 * 86400.0
PACE = 1.1  # seconds between two requests to one service. ANN asks for one
BUSY = 60.0  # seconds after which a request of a process that ended is no longer waited for
ENTRIES = 12  # of ANN for one show
MOST = 5000  # names of one answer

# The property of Wikidata for a number of each service. Two of them count shows and films apart.
SERIES = {"tvdb": "P4835", "tmdb": "P4983"}
FILMS = {"tvdb": "P12196", "tmdb": "P4947"}
EITHER = {"imdb": "P345", "anidb": "P5646", "anilist": "P8729", "mal": "P4086"}


@dataclass(frozen=True)
class State:
    """``answer`` is "found", "none" (an entry without names), "unknown" (no entry), "two_answers", "no_number", or
    "open" if nobody was asked yet."""

    show: int
    answer: str


@dataclass(frozen=True)
class Name:
    text: str = field(repr=False)
    service: str
    entry: str
    found: float

    @property
    def page(self) -> str:
        """The entry it is from. ANN has to be named with this link wherever its names are shown."""
        return PAGES[self.service].format(self.entry)


@dataclass(frozen=True)
class _Show:
    id: int
    numbers: tuple[tuple[str, str], ...]  # property of Wikidata and value
    episodes: frozenset[str]


class _Resting(Exception):
    """The service is left alone for now."""


# --- which shows ----------------------------------------------------------------------------------------------------


def _shows(store: Store) -> list[_Show]:
    """The shows with a video that gets a subtitle."""
    ready = {}
    for one in library.files(store):
        if one.state == "ready" and one.show is not None:
            ready.setdefault(one.show, set()).add(one.path)
    out = []
    with store.reading():
        for show, paths in sorted(ready.items()):
            rows = store.db.execute("SELECT path, season, episode FROM file WHERE show = ?", (show,)).fetchall()
            there = {(r["season"], r["episode"]) for r in rows if os.fsdecode(r["path"]) in paths}
            films = [episode == "Film" for _, episode in there]
            kinds = EITHER | (FILMS if all(films) else {} if any(films) else SERIES)
            ids = store.db.execute("SELECT provider, value FROM show_id WHERE show = ? ORDER BY provider", (show,))
            numbers = [(kinds[p], v.lower()) for p, v in ids if p in kinds and re.fullmatch(r"(tt)?\d{1,12}", v.lower())]
            out.append(_Show(show, tuple(numbers), frozenset(f"{s}/{e}" for s, e in there)))
    return out


def _last(store: Store, show: int, service: str):
    return store.db.execute("SELECT * FROM asked WHERE show = ? AND service = ?", (show, service)).fetchone()


def _due(store: Store, show: _Show, service: str, by: list, now: float) -> bool:
    """``by`` is what would be asked with: the numbers of the show, or the entries of ANN."""
    if not by:
        return False
    last = _last(store, show.id, service)
    if last is None:
        return True
    if json.loads(last["by"]) != by and (service == ANN or last["answer"] in ("unknown", "two_answers")):
        return True
    return not show.episodes <= set(json.loads(last["episodes"])) and not 0 <= now - last["created"] < WEEK


def _entries(store: Store, show: int) -> list[str]:
    last = _last(store, show, WIKIDATA)
    return json.loads(last["leads"]) if last else []


def states(store: Store) -> tuple[State, ...]:
    out = []
    for show in _shows(store):
        said = [last["answer"] for service in SHARES if (last := _last(store, show.id, service))]
        order = ("found", "none", "two_answers", "unknown")
        answer = next((a for a in order if a in said), "open" if show.numbers else "no_number")
        out.append(State(show.id, answer))
    return tuple(out)


# --- asking ---------------------------------------------------------------------------------------------------------


class _Asking:
    def __init__(self, store: Store, permissions: sharing.Sharing, get, clock, sleep):
        self.store, self.permissions, self.get, self.clock, self.sleep = store, permissions, get, clock, sleep

    def _hold(self, service: str, until: float) -> None:
        sql = "INSERT OR REPLACE INTO service_rest (service, until) VALUES (?, ?)"
        self.store.db.execute(sql, (service, until))

    def _turn(self, service: str) -> None:
        """Waits for the turn, which other processes see too."""
        while True:
            with _writing(self.store.db):
                now = self.clock()
                row = self.store.db.execute("SELECT until FROM service_rest WHERE service = ?", (service,)).fetchone()
                left = row["until"] - now if row else 0
                if not 0 < left <= online.LONGEST:  # more than that was written with a wrong clock
                    self._hold(service, now + BUSY)
                    return
            if left > 2 * PACE:
                raise _Resting
            self.sleep(left)

    def ask(self, service: str, path: str, query: dict[str, str], accept: str, read: Callable[[bytes], object]):
        """One request, and what ``read`` makes of the answer."""
        self._turn(service)
        wait = PACE
        try:
            try:
                return read(self.get(self.permissions, SHARES[service], path, query, accept))
            except (ValueError, KeyError, TypeError, AttributeError, LookupError, ET.ParseError, RecursionError):
                raise online.Unanswered("the answer has another form") from None
        except online.Unanswered as no:
            wait = no.wait
            raise
        finally:
            with _writing(self.store.db):
                self._hold(service, self.clock() + wait)

    def query(self, text: str) -> list[dict[str, str]]:
        def read(data):
            rows = json.loads(data)["results"]["bindings"]
            return [{key: str(one["value"]) for key, one in row.items()} for row in rows]

        return self.ask(WIKIDATA, "/sparql", {"query": text}, "application/sparql-results+json", read)


def _clean(texts) -> list[str]:
    """Each name once, as short plain lines with a letter in them."""
    lines = dict.fromkeys(" ".join(t.split()) for t in texts)
    return [t for t in lines if glossary._plain(t) and any(c.isalpha() for c in t)][:MOST]


def _wikidata(asking: _Asking, by: list) -> tuple[str, list[str], list[tuple[str, str]]]:
    """The answer, the entries of ANN it leads to, and the names with their entry."""
    either = " UNION ".join(f'{{ ?w wdt:{prop} "{value}" }}' for prop, value in by)
    # The number at ANN is with the show, or only with its parts, which are the seasons.
    rows = asking.query(f"SELECT DISTINCT ?w ?a WHERE {{ {either} OPTIONAL {{ ?w wdt:P527?/wdt:P1985 ?a }} }}")
    items = {found[0] for row in rows if (found := re.search(r"Q\d{1,12}$", row.get("w", "")))}
    if len(items) != 1:
        return "two_answers" if items else "unknown", [], []
    item = items.pop()
    leads = sorted({row["a"] for row in rows if re.fullmatch(r"\d{1,9}", row.get("a", ""))}, key=int)
    rows = asking.query(
        f"SELECT DISTINCT ?l ?a WHERE {{ {{ ?c wdt:P1441 wd:{item} }} UNION {{ wd:{item} wdt:P674 ?c }}"
        " ?c rdfs:label ?l FILTER(lang(?l) IN ('en', 'mul'))"
        " OPTIONAL { ?c skos:altLabel ?a FILTER(lang(?a) = 'en') } } ORDER BY ?l ?a"
    )
    names = _clean(row[key] for row in rows for key in ("l", "a") if key in row)
    return "found" if names else "none", leads, [(item, name) for name in names]


def _ann(asking: _Asking, by: list) -> tuple[str, list[str], list[tuple[str, str]]]:
    """The English and Japanese cast of these entries and of their sequels."""

    def read(data):
        if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
            raise ValueError
        root = ET.fromstring(data)
        if root.tag != "ann":
            raise ValueError
        return {str(one.get("id")): one for one in root.findall("anime")}

    names, asked, there, todo = [], [], False, by[:ENTRIES]
    while todo:
        found = asking.ask(ANN, "/encyclopedia/api.xml", {"anime": "/".join(todo)}, "application/xml", read)
        asked += todo
        there = there or bool(found)
        more = []
        for entry in [e for e in todo if e in found]:
            roles = [c.findtext("role") or "" for c in found[entry].findall("cast") if c.get("lang") in ("EN", "JA")]
            texts = _clean(part for role in roles for part in re.sub(r"\([^()]*\)", " ", role).split("/"))
            names += [(entry, text) for text in texts]
            for link in [*found[entry].findall("related-prev"), *found[entry].findall("related-next")]:
                if link.get("rel") in ("sequel", "sequel of") and re.fullmatch(r"\d{1,9}", link.get("id") or ""):
                    more.append(link.get("id"))
        todo = [e for e in dict.fromkeys(more) if e not in asked][: ENTRIES - len(asked)]
    return "found" if names else "none" if there else "unknown", [], names[:MOST]


def look_up(
    store: Store, permissions: sharing.Sharing, get=online.get, clock: Callable[[], float] = time.time,
    sleep: Callable[[float], object] = time.sleep, *, only: Collection[int] | None = None,
) -> Iterator[tuple[int, str, str]]:  # fmt: skip
    """Asks what is due and gives (show, service, answer) after each. It can be left at any time. ``only`` are the shows
    to ask for, and without it all that get a subtitle.

    A service without a permission is not asked. One that refuses or does not answer ("failed") is left alone for as
    long as it says or an hour, also by the next call, and the names of its last answer stay."""
    asking, out_of_reach = _Asking(store, permissions, get, clock, sleep), set()
    for show in _shows(store):
        if only is not None and show.id not in only:
            continue
        for service, ask in ((WIKIDATA, _wikidata), (ANN, _ann)):
            by = [list(n) for n in show.numbers] if service == WIKIDATA else _entries(store, show.id)
            if service in out_of_reach or not _due(store, show, service, by, clock()):
                continue
            try:
                answer, leads, names = ask(asking, by)
            except (Refused, _Resting):
                out_of_reach.add(service)
                continue
            except online.Unanswered:
                out_of_reach.add(service)
                yield show.id, service, "failed"
                continue
            now = clock()
            with _writing(store.db):
                store.db.execute(
                    "INSERT OR REPLACE INTO asked (show, service, by, episodes, answer, leads, created)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (show.id, service, json.dumps(by), json.dumps(sorted(show.episodes)), answer, json.dumps(leads), now),
                )
                store.db.execute("DELETE FROM show_name WHERE show = ? AND service = ?", (show.id, service))
                store.db.executemany(
                    "INSERT INTO show_name (show, service, entry, text, created) VALUES (?, ?, ?, ?, ?)",
                    [(show.id, service, entry, text, now) for entry, text in names],
                )
            yield show.id, service, answer


# --- what is there --------------------------------------------------------------------------------------------------


def names(store: Store, show: int) -> tuple[Name, ...]:
    sql = "SELECT text, service, entry, created FROM show_name WHERE show = ? ORDER BY id"
    return tuple(Name(*row) for row in store.db.execute(sql, (show,)))


def spellings(store: Store, show: int, scope: glossary.Scope) -> tuple[glossary.Spelling, ...]:
    """Each spelling once, as a name of its own: no service says which of them are about the same one."""
    texts = dict.fromkeys(n.text for n in names(store, show))
    return tuple(glossary.Spelling(text, text, "wiki_metadata", scope) for text in texts)


def forget(store: Store, service: str) -> None:
    """Deletes the names of a service and that it was asked. With a permission, the next call asks again."""
    with _writing(store.db):
        store.db.execute("DELETE FROM show_name WHERE service = ?", (service,))
        store.db.execute("DELETE FROM asked WHERE service = ?", (service,))
