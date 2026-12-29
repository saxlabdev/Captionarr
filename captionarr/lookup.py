"""The character names of a show from Wikidata, Anime News Network (ANN) and AniList (decisions 0015 and 0018).

    look_up    asks for every show that is new or has new episodes, one request after another
    states     what is known of each show, and why one has no names
    names      the names of a show, each with its service, entry and time
    spellings  the same for ``glossary.resolve``
    forget     deletes everything of one service

Only a show with a video that gets a subtitle, or that may once it is read, is asked for. Wikidata gets its public
number and says which entry of ANN belongs to it. AniList gets a number too, or else the title and year, and only a work
with the same ones counts. ANN and AniList have an entry for each season, so their links to sequels are followed.
Nothing here starts by itself, and nothing changes a subtitle.
"""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from . import glossary, library, online, sharing
from .access import Refused
from .store import Store, _writing

WIKIDATA, ANN, ANILIST = "wikidata", "ann", "anilist"
SHARES = {WIKIDATA: sharing.WIKIDATA, ANN: sharing.ANN, ANILIST: sharing.ANILIST}
PAGES = {
    WIKIDATA: "https://www.wikidata.org/wiki/{}",
    ANN: "https://www.animenewsnetwork.com/encyclopedia/anime.php?id={}",
    ANILIST: "https://anilist.co/anime/{}",
}
WEEK = 7 * 86400.0
PACE = 1.1  # seconds between two requests to one service. ANN asks for one
AT_ANILIST = "anilist:"  # before its numbers, where those of ANN stand alone
SLOWER = {ANILIST: 2}  # it takes 30 in a minute now
BUSY = 60.0  # seconds after which a request of a process that ended is no longer waited for
ENTRIES = 12  # of ANN or AniList for one show
TRIES = 3  # with an apostrophe put back
PAGES_OF_ONE = 4  # with 25 characters each, the main ones first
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
    anilist: tuple  # what AniList is asked with: a number, or the title, the year and whether it is a film
    episodes: frozenset[str]


class _Resting(Exception):
    """The service is left alone for now."""


# --- which shows ----------------------------------------------------------------------------------------------------


def _shows(store: Store) -> list[_Show]:
    """The shows with a video that gets a subtitle, or that was not read yet."""
    ready = {}
    for one in library.files(store):
        if one.state in ("ready", "waiting") and one.show is not None:
            ready.setdefault(one.show, set()).add(one.path)
    out = []
    with store.reading():
        for show, paths in sorted(ready.items()):
            rows = store.db.execute("SELECT path, season, episode FROM file WHERE show = ?", (show,)).fetchall()
            there = {(r["season"], r["episode"]) for r in rows if os.fsdecode(r["path"]) in paths}
            films = [episode == "Film" for _, episode in there]
            kinds = EITHER | (FILMS if all(films) else {} if any(films) else SERIES)
            sql = "SELECT provider, value FROM show_id WHERE show = ? ORDER BY provider"
            ids = dict(store.db.execute(sql, (show,)).fetchall())
            numbers = [(kinds[p], v.lower()) for p, v in ids.items() if p in kinds and re.fullmatch(r"(tt)?\d{1,12}", v.lower())]
            title, year = store.db.execute("SELECT title, year FROM show WHERE id = ?", (show,)).fetchone()
            by = next(((p, int(ids[p])) for p in ("anilist", "mal") if re.fullmatch(r"\d{1,9}", ids.get(p, ""))), None)
            by = by or ("title", title, year, all(films))
            out.append(_Show(show, tuple(numbers), by, frozenset(f"{s}/{e}" for s, e in there)))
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


def _entries(store: Store, show: int, service: str) -> list[str]:
    """The entries of another service that Wikidata leads to."""
    last = _last(store, show, WIKIDATA)
    leads = json.loads(last["leads"]) if last else []
    if service == ANILIST:
        return [lead.removeprefix(AT_ANILIST) for lead in leads if lead.startswith(AT_ANILIST)]
    return [lead for lead in leads if not lead.startswith(AT_ANILIST)]


def _asks_anilist(store: Store, show: _Show) -> list:
    """A number of the library, or else one that Wikidata has, or else the title."""
    if show.anilist[0] == "title" and (numbers := _entries(store, show.id, ANILIST)):
        return ["anilist", *map(int, numbers)]
    return list(show.anilist)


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
            if left > 2 * PACE * SLOWER.get(service, 1):
                raise _Resting
            self.sleep(left)

    def ask(self, service: str, path: str, query: dict, accept: str, read: Callable[[bytes], object], **how):
        """One request, and what ``read`` makes of the answer."""
        self._turn(service)
        wait = PACE * SLOWER.get(service, 1)
        try:
            try:
                return read(self.get(self.permissions, SHARES[service], path, query, accept, **how))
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


    def works(self, query: str, read: Callable[[list[dict]], object], **given):
        """What ``read`` makes of the works that AniList finds. As a page, because one that is not there is an error."""
        query = f"query({', '.join(f'${k}: {GIVEN[k]}' for k in given)}) {{ Page(perPage: 10) {{ media({query} }} }}"
        return self.ask(ANILIST, "/", {"query": query, "variables": given}, "application/json",
                        lambda data: read(json.loads(data)["data"]["Page"]["media"]), post=True)  # fmt: skip


GIVEN = {"title": "String", "mal": "Int", "id": "Int", "page": "Int"}
FIND = """type: ANIME) {
    id format startDate { year } title { romaji english native } synonyms }"""
CAST = """id: $id, type: ANIME) {
    id relations { edges { relationType node { id type } } }
    characters(page: $page, perPage: 25, sort: [ROLE, RELEVANCE, ID]) {
        pageInfo { hasNextPage } edges { node { name { full alternative } } } } }"""


def _clean(texts) -> list[str]:
    """Each name once, as short plain lines with a letter in them."""
    lines = dict.fromkeys(" ".join(t.split()) for t in texts)
    return [t for t in lines if glossary._plain(t) and any(c.isalpha() for c in t)][:MOST]


def _wikidata(asking: _Asking, by: list) -> tuple[str, list[str], list[tuple[str, str]]]:
    """The answer, the entries of ANN it leads to, and the names with their entry."""
    either = " UNION ".join(f'{{ ?w wdt:{prop} "{value}" }}' for prop, value in by)
    # A number at ANN or AniList is with the show, or only with its parts, which are the seasons.
    rows = asking.query(f"SELECT DISTINCT ?w ?a ?n WHERE {{ {either}"
                        " OPTIONAL { ?w wdt:P527?/wdt:P1985 ?a } OPTIONAL { ?w wdt:P527?/wdt:P8729 ?n } }")
    items = {found[0] for row in rows if (found := re.search(r"Q\d{1,12}$", row.get("w", "")))}
    if len(items) != 1:
        return "two_answers" if items else "unknown", [], []
    item = items.pop()
    leads = sorted({row["a"] for row in rows if re.fullmatch(r"\d{1,9}", row.get("a", ""))}, key=int)
    numbers = sorted({row["n"] for row in rows if re.fullmatch(r"\d{1,9}", row.get("n", ""))}, key=int)
    leads += [AT_ANILIST + number for number in numbers]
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


def _plain(title: str) -> str:
    """Two titles that differ only in signs, spaces, capitals and a year at the end are the same."""
    title = re.sub(r"\s*\((19|20)\d\d\)\s*$", "", unicodedata.normalize("NFKC", title))
    return "".join(c for c in title.casefold() if c.isalnum())


def _latin(text: str) -> bool:
    """Whether an English dub could be written with it. Many names stand there in Japanese letters too."""
    return all("LATIN" in unicodedata.name(c, "") for c in text if c.isalpha())


def _called(text: str) -> bool:
    """Whether another name is one, and no description such as "the third child of the smith"."""
    words = text.split()
    return len(words) <= 3 and all(word[:1].isupper() for word in words)


def _same(works: list[dict], title: str, year: int | None, film: bool) -> list[int]:
    """The works that are this show or film. More than one is no answer."""
    found = []
    for one in works:
        texts = [t for t in (*one["title"].values(), *(one["synonyms"] or ())) if t]
        there = one["startDate"]["year"]
        if one["format"] == "MUSIC" or (one["format"] == "MOVIE") != film or _plain(title) not in map(_plain, texts):
            continue
        if year is None or (there is not None and abs(there - year) <= 1):  # some count from the first showing
            found.append((year is not None and there != year, one["format"] not in ("TV", "MOVIE"), one["id"]))
    return [number for *how, number in found if how == list(min(found)[:2])]


def _apostrophes(title: str) -> list[str]:
    """The title with one apostrophe put back. File names often lack it, and then the search of AniList finds nothing."""
    ends = [m.end() - 1 for m in re.finditer(r"\b\w{2,}[^\W\ds]s\b", title)][:TRIES]
    return [f"{title[:at]}'{title[at:]}" for at in ends]


def _people(works: list[dict]) -> tuple[list[str], list[int], bool] | None:
    """The names of one page, the sequels and prequels, and whether there is another page."""
    if not works:
        return None
    (one,) = works
    people = [edge["node"]["name"] for edge in one["characters"]["edges"]]
    texts = _clean(t for name in people for t in (name["full"], *filter(_called, name["alternative"] or ())) if t)
    links = [(link["relationType"], link["node"]) for link in one["relations"]["edges"]]
    links = [n["id"] for how, n in links if how in ("SEQUEL", "PREQUEL") and n["type"] == "ANIME"]
    return [t for t in texts if _latin(t)], links, bool(one["characters"]["pageInfo"]["hasNextPage"])


def _anilist(asking: _Asking, by: list) -> tuple[str, list[str], list[tuple[str, str]]]:
    """The characters of a work and of its sequels and prequels, the main ones first."""
    kind, value, *more = by
    if kind == "title":
        for title in (value, *_apostrophes(value)):
            if todo := asking.works("search: $title, " + FIND, lambda works: _same(works, value, *more), title=title):
                break
    elif kind == "mal":
        todo = asking.works("idMal: $mal, " + FIND, lambda works: [one["id"] for one in works], mal=value)
    else:
        todo = [value, *more]
    if kind != "anilist" and len(todo) != 1:
        return "two_answers" if todo else "unknown", [], []
    names, asked, there = [], [], False
    while todo:
        entry, page = todo.pop(0), 1
        asked.append(entry)
        while page and (found := asking.works(CAST, _people, id=entry, page=page)):
            there, (texts, links, more_pages) = True, found
            names += [(str(entry), text) for text in texts]
            todo = [n for n in dict.fromkeys((*todo, *links)) if n not in asked][: ENTRIES - len(asked)]
            page = page + 1 if more_pages and page < PAGES_OF_ONE else 0
    return "found" if names else "none" if there else "unknown", [], list(dict.fromkeys(names))[:MOST]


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
        for service, ask in ((WIKIDATA, _wikidata), (ANN, _ann), (ANILIST, _anilist)):
            by = (
                _asks_anilist(store, show) if service == ANILIST
                else [list(n) for n in show.numbers] if service == WIKIDATA else _entries(store, show.id, ANN)
            )  # fmt: skip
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
