"""The names of a show from Wikidata, Anime News Network (ANN), AniList and its fan wiki (decisions 0015, 0018 and 0021).

    look_up    asks for every show that is new or has new episodes, one request after another
    states     what is known of each show, and why one has no names
    names      the names of a show, each with its service, entry and time
    spellings  the same for ``glossary.resolve``
    forget     deletes everything of one service

Only a show with a video that gets a subtitle, or that may once it is read, is asked for. Wikidata gets its public
number and says which entry of ANN belongs to it. AniList gets a number too, or else the title and year, and only a work
with the same ones counts. Fandom comes last: the characters that the others gave prove which wiki it is. ANN and AniList have an entry for each season, so their links to sequels are followed.
Nothing here starts by itself, and nothing changes a subtitle.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass, field

from . import fandom, glossary, library, online, sharing
from .access import Refused
from .store import Store, _writing

WIKIDATA, ANN, ANILIST, FANDOM = "wikidata", "ann", "anilist", "fandom"
SHARES = {WIKIDATA: sharing.WIKIDATA, ANN: sharing.ANN, ANILIST: sharing.ANILIST, FANDOM: sharing.FANDOM}
PAGES = {
    WIKIDATA: "https://www.wikidata.org/wiki/{}",
    ANN: "https://www.animenewsnetwork.com/encyclopedia/anime.php?id={}",
    ANILIST: "https://anilist.co/anime/{}",
    FANDOM: "https://{}.fandom.com",
}
WEEK = 7 * 86400.0
PACE = 1.1  # seconds between two requests to one service. ANN asks for one
AT_ANILIST = "anilist:"  # before its numbers, where those of ANN stand alone
KIND = "#"  # between a wiki and "place", "group" or "term". A person has none
TITLED = "title:"  # before the other titles that AniList has
SLOWER = {ANILIST: 2, FANDOM: 0.3}  # AniList takes 30 in a minute now, and a wiki needs up to 180 requests
BUSY = 60.0  # seconds after which a request of a process that ended is no longer waited for, or after a failure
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
        return PAGES[self.service].format(self.entry.partition(KIND)[0])

    @property
    def whole(self) -> bool:
        """No person, so a part of it that stands alone means nothing: "Royal" of a "Royal Pavilion"."""
        return KIND in self.entry


@dataclass(frozen=True)
class _Show:
    id: int
    title: str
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
            out.append(_Show(show, title, tuple(numbers), by, frozenset(f"{s}/{e}" for s, e in there)))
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
    if service == WIKIDATA and last["answer"] in ("found", "none") and AT_ANILIST not in json.loads(last["leads"]):
        return True  # it is from a version that did not ask for the numbers of AniList
    if service == ANILIST and last["answer"] in ("found", "none") and TITLED not in json.loads(last["leads"]):
        return True  # nor did it keep the other titles
    if service == FANDOM:
        cast, known = _fandom_sources(names(store, show.id))
        if json.loads(last["leads"]) != _fandom_leads(cast, known):
            return True
    if json.loads(last["by"]) != by and (service != WIKIDATA or last["answer"] in ("unknown", "two_answers")):
        return True
    return not show.episodes <= set(json.loads(last["episodes"])) and not 0 <= now - last["created"] < WEEK


def _entries(store: Store, show: int, service: str) -> list[str]:
    """The entries of another service that Wikidata leads to."""
    last = _last(store, show, WIKIDATA)
    leads = json.loads(last["leads"]) if last else []
    if service == ANILIST:
        return [lead.removeprefix(AT_ANILIST) for lead in leads if lead.startswith(AT_ANILIST) and lead != AT_ANILIST]
    return [lead for lead in leads if not lead.startswith(AT_ANILIST)]


def _by(store: Store, show: _Show, service: str, permissions: sharing.Sharing, now: float) -> list:
    """What a service would be asked with. Nothing, if there is nothing or if something else has to be known first."""
    if service == WIKIDATA:
        return [list(n) for n in show.numbers]
    if service == ANN:
        return _entries(store, show.id, ANN)
    if service == FANDOM:
        if not permissions.allows(SHARES[FANDOM]):
            return []
        if permissions.allows(SHARES[ANILIST]) and _due(store, show, ANILIST, _by(store, show, ANILIST, permissions, now), now):
            return []  # it may still give the cast and other titles
        last = _last(store, show.id, ANILIST)
        titles = [lead.removeprefix(TITLED) for lead in json.loads(last["leads"]) if lead != TITLED] if last else []
        cast, _ = _fandom_sources(names(store, show.id))
        return list(dict.fromkeys([show.title, *titles])) if cast else []
    # A number of the library, or else one that Wikidata has, or else the title.
    if show.anilist[0] != "title":
        return list(show.anilist)
    if numbers := _entries(store, show.id, ANILIST):
        return ["anilist", *map(int, numbers)]
    if permissions.allows(SHARES[WIKIDATA]) and _due(store, show, WIKIDATA, _by(store, show, WIKIDATA, permissions, now), now):
        return []  # Wikidata may still have a number, and then no title is sent
    return list(show.anilist)


def _fandom_sources(stored: tuple[Name, ...]) -> tuple[list[str], set[str]]:
    """The cast that proves a wiki, and the spellings that can displace a redirect."""
    found = [name for name in stored if name.service != FANDOM]
    # AniList has the main characters first.
    cast = [n.text for n in sorted(found, key=lambda n: n.service != ANILIST) if _latin(n.text)][: fandom.TITLES]
    return cast, {n.text.casefold() for n in found}


def _fandom_leads(cast: list[str], known: set[str]) -> list[str]:
    """Remember which source names the wiki lookup used without storing a second copy of them."""
    inputs = json.dumps([cast, sorted(known)]).encode()
    return ["names:" + hashlib.sha256(inputs).hexdigest()]


def _left(store: Store, service: str, now: float) -> float:
    """How many seconds a service is still left alone."""
    row = store.db.execute("SELECT until FROM service_rest WHERE service = ?", (service,)).fetchone()
    left = row["until"] - now if row else 0
    return left if 0 < left <= online.LONGEST else 0  # more than that was written with a wrong clock


def _short(service: str) -> float:
    """Only the distance between two requests, and no refusal."""
    return 2 * PACE * SLOWER.get(service, 1)


def _of(service: str, show: int | str) -> str:
    """Under which name the rest of one show is kept, beside that of the service."""
    return f"{service} {show}"


def failed(store: Store, show: int) -> float:
    """Until when a show rested after its last failure or refusal, or 0 if there was none."""
    return store.db.execute("SELECT max(until) FROM service_rest WHERE service LIKE ?", (_of("%", show),)).fetchone()[0] or 0


def due(store: Store, permissions: sharing.Sharing, now: float) -> dict[int, float]:
    """The shows that an allowed service still has to be asked for, and in how many seconds the first one can be."""
    out = {}
    for show in _shows(store):
        waits = []
        for service in SHARES:
            by = _by(store, show, service, permissions, now) if permissions.allows(SHARES[service]) else []
            if _due(store, show, service, by, now):
                left, own = _left(store, service, now), _left(store, _of(service, show.id), now)
                waits.append(max(left if left > _short(service) else 0, own))  # its own rest is not slept through
        if waits:
            out[show.id] = min(waits)
    return out


def states(store: Store, titles: bool = False) -> tuple[State, ...]:
    """With ``titles`` a show without a number can be asked for too."""
    out = []
    for show in _shows(store):
        said = [last["answer"] for service in SHARES if (last := _last(store, show.id, service))]
        order = ("found", "none", "two_answers", "unknown")
        answer = next((a for a in order if a in said), "open" if show.numbers or titles else "no_number")
        out.append(State(show.id, answer))
    return tuple(out)


# --- asking ---------------------------------------------------------------------------------------------------------


class _Asking:
    show = 0  # the one that is asked for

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
                if not (left := _left(self.store, service, now)):
                    self._hold(service, now + BUSY)
                    return
            if left > _short(service):
                raise _Resting
            self.sleep(left)

    def ask(self, service: str, path: str, query: dict, accept: str, read: Callable[[bytes], object], **how):
        """One request, and what ``read`` makes of the answer."""
        self._turn(service)
        wait = PACE * SLOWER.get(service, 1)
        try:
            try:
                return read(self.get(self.permissions, SHARES[service], path, query, accept, **how))
            except online.Unanswered as no:
                if service == FANDOM and no.status in GONE:
                    return no.moved  # which is an answer too: there is no such wiki, or it has another address
                raise
            except (ValueError, KeyError, TypeError, AttributeError, LookupError, ET.ParseError, RecursionError,
                    OverflowError):  # fmt: skip
                raise online.Unanswered("the answer has another form", whole=False) from None
        except online.Unanswered as no:
            wait = no.wait if no.whole else BUSY  # it may be this show alone that fails
            raise
        finally:
            with _writing(self.store.db):
                self._hold(service, self.clock() + wait)

    def wiki(self, at: str, query: dict, read: Callable[[dict], object]) -> tuple[str, object] | None:
        """See ``fandom.Ask``. A wiki that moved is followed."""
        query = {"action": "query", "format": "json", "formatversion": 2} | query

        def said(data: bytes) -> tuple[object]:
            answer = json.loads(data)
            if "error" in answer:  # it comes as if all were well, and must not look like an empty list
                raise ValueError
            return (read(answer),)

        for _ in range(3):
            answer = self.ask(FANDOM, "/api.php", query, "application/json", said, at=at)
            if answer is None or isinstance(answer, tuple):
                return answer and (at, answer[0])
            at = answer
        return None

    def query(self, text: str) -> list[dict[str, str]]:
        def read(data):
            rows = json.loads(data)["results"]["bindings"]
            return [{key: str(one["value"]) for key, one in row.items()} for row in rows]

        return self.ask(WIKIDATA, "/sparql", {"query": text}, "application/sparql-results+json", read)


    def works(self, query: str, read: Callable[[list[dict]], object], **given):
        """What ``read`` makes of the works that AniList finds. As a page, because one that is not there is an error."""
        query = f"query({', '.join(f'${k}: {GIVEN[k]}' for k in given)}) {{ Page(perPage: 10) {{ media({query} }} }}"

        def media(data):
            answer = json.loads(data)
            if answer.get("errors"):
                raise ValueError
            return read([one for one in answer["data"]["Page"]["media"] if isinstance(_at(one, "id"), int)])

        return self.ask(ANILIST, "/", {"query": query, "variables": given}, "application/json", media, post=True)


def _at(one, *keys):
    """A part of an answer of AniList, or None. Any part can be missing there, and one work must not hold up others."""
    for key in keys:
        one = one.get(key) if isinstance(one, dict) else None
    return one


def _texts(*given) -> list[str]:
    return [t for t in given if isinstance(t, str) and t]


def _list(given) -> list:
    return given if isinstance(given, list) else []


GONE = (301, 302, 307, 308, 404, 410)  # what an address without a wiki of its own answers
GIVEN = {"title": "String", "mal": "Int", "id": "Int", "page": "Int"}
FIND = """type: ANIME) {
    id format startDate { year } title { romaji english native } synonyms }"""
CAST = """id: $id, type: ANIME) {
    id title { romaji english } synonyms relations { edges { relationType node { id type } } }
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
    leads += [AT_ANILIST, *(AT_ANILIST + number for number in numbers)]  # the first says that they were asked for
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
    found: dict[int, list[int]] = {}  # by how many years they are apart
    for one in works:
        titles = _texts(*(_at(one, "title", kind) for kind in ("romaji", "english", "native")), *_list(_at(one, "synonyms")))
        there, form = _at(one, "startDate", "year"), _at(one, "format")
        if form == "MUSIC" or (form == "MOVIE") != film or not _plain(title) or _plain(title) not in map(_plain, titles):
            continue
        apart = 0 if year is None else abs(there - year) if isinstance(there, int) else 2
        if apart <= 1:  # some count from the first showing
            found.setdefault(apart, []).append(one["id"])
    return found[min(found)] if found else []


def _apostrophes(title: str) -> list[str]:
    """The title with one apostrophe put back. File names often lack it, and then the search of AniList finds nothing."""
    ends = [m.end() - 1 for m in re.finditer(r"\b\w{2,}[^\W\ds]s\b", title)][:TRIES]
    return [f"{title[:at]}'{title[at:]}" for at in ends]


def _people(works: list[dict]) -> tuple[list[str], list[int], bool, list[str]] | None:
    """The names of one page, the sequels and prequels, whether there is another page, and the titles of the work."""
    if not works:
        return None
    one, texts = works[0], []
    for edge in _list(_at(one, "characters", "edges")):
        name = _at(edge, "node", "name")
        texts += _texts(_at(name, "full")) + [t for t in _texts(*_list(_at(name, "alternative"))) if _called(t)]
    links = [
        _at(link, "node", "id") for link in _list(_at(one, "relations", "edges"))
        if _at(link, "relationType") in ("SEQUEL", "PREQUEL") and _at(link, "node", "type") == "ANIME"
    ]  # fmt: skip
    links = [number for number in links if isinstance(number, int)]
    titles = _texts(_at(one, "title", "romaji"), _at(one, "title", "english"), *_list(_at(one, "synonyms")))
    titles = [t for t in _clean(titles) if _latin(t)]
    return [t for t in _clean(texts) if _latin(t)], links, _at(one, "characters", "pageInfo", "hasNextPage") is True, titles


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
        todo = [value, *more][:ENTRIES]
    if kind != "anilist" and len(todo) != 1:
        return "two_answers" if todo else "unknown", [TITLED], []
    names, asked, there, called = [], [], False, []
    while todo:
        entry, page = todo.pop(0), 1
        asked.append(entry)
        while page and (found := asking.works(CAST, _people, id=entry, page=page)):
            there, (texts, links, more_pages, titles) = True, found
            called = called or titles  # those of the first work, and not of its sequels
            names += [(str(entry), text) for text in texts]
            todo = [n for n in dict.fromkeys((*todo, *links)) if n not in asked][: ENTRIES - len(asked)]
            page = page + 1 if more_pages and page < PAGES_OF_ONE else 0
    leads = [TITLED, *(TITLED + title for title in called)]
    return "found" if names else "none" if there else "unknown", leads, list(dict.fromkeys(names))[:MOST]


def _fandom(asking: _Asking, by: list) -> tuple[str, list[str], list[tuple[str, str]] | None]:
    """The names in the lists of the wiki that has the show's characters, or None if the old ones stay."""
    stored = names(asking.store, asking.show)
    old = next((name.entry.partition(KIND)[0] for name in stored if name.service == FANDOM), None)
    cast, known = _fandom_sources(stored)
    leads = _fandom_leads(cast, known)
    answered = set()

    def ask(wiki: str, query: dict, read):
        if answer := asking.wiki(wiki, query, read):
            answered.add(wiki)
        return answer

    if (wiki := fandom.find(ask, by, cast, old)) is None:
        # A wiki that is gone does not make its names wrong. One that has another cast does, and so has another title.
        gone = old and old not in answered and json.loads(_last(asking.store, asking.show, FANDOM)["by"])[0] == by[0]
        return "unknown", leads, None if gone else []
    try:
        found: dict[str, str] = {}
        for kind, name in fandom.names(asking.wiki, wiki, known):
            for text in filter(_latin, _clean([name])):
                found.setdefault(text, kind)
    except LookupError:  # it went away in the middle
        raise online.Unanswered("the wiki is gone", whole=False) from None
    entry = {kind: wiki if kind == fandom.PERSON else wiki + KIND + kind for kind in fandom.LISTS}
    return "found" if found else "none", leads, [(entry[kind], text) for text, kind in found.items()][:MOST]


def look_up(
    store: Store, permissions: sharing.Sharing, get=online.get, clock: Callable[[], float] = time.time,
    sleep: Callable[[float], object] = time.sleep, *, only: Collection[int] | None = None,
) -> Iterator[tuple[int, str, str]]:  # fmt: skip
    """Asks what is due and gives (show, service, answer) after each. It can be left at any time. ``only`` are the shows
    to ask for, and without it all that get a subtitle.

    A service without a permission is not asked. One that refuses ("failed") is left alone for as long as it says or an
    hour, also by the next call. After any other failure this show alone waits, and the service only a minute,
    because one show may be the reason. The names of the last answer stay."""
    asking, out_of_reach = _Asking(store, permissions, get, clock, sleep), set()
    for show in _shows(store):
        if only is not None and show.id not in only:
            continue
        for service, ask in ((WIKIDATA, _wikidata), (ANN, _ann), (ANILIST, _anilist), (FANDOM, _fandom)):
            by = _by(store, show, service, permissions, clock())
            if service in out_of_reach or not _due(store, show, service, by, clock()):
                continue
            if _left(store, _of(service, show.id), clock()):
                continue
            asking.show = show.id
            try:
                answer, leads, names = ask(asking, by)
            except (Refused, _Resting):
                out_of_reach.add(service)
                continue
            except online.Unanswered as no:
                out_of_reach.add(service)
                with _writing(store.db):  # after a refusal too, so that others go first when the service is back
                    asking._hold(_of(service, show.id), clock() + no.wait)
                yield show.id, service, "failed"
                continue
            now, last = clock(), _last(store, show.id, service)
            # A number that AniList lacks does not make names wrong that it gave for another number or the title.
            kept = service == ANILIST and answer == "unknown" and last is not None and last["answer"] == "found"
            if kept:
                leads = json.loads(last["leads"]) or leads
            kept = kept or names is None
            with _writing(store.db):
                store.db.execute(
                    "INSERT OR REPLACE INTO asked (show, service, by, episodes, answer, leads, created)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (show.id, service, json.dumps(by), json.dumps(sorted(show.episodes)),
                     "found" if kept else answer, json.dumps(leads), now),
                )
                if not kept:
                    store.db.execute("DELETE FROM show_name WHERE show = ? AND service = ?", (show.id, service))
                store.db.executemany(
                    "INSERT INTO show_name (show, service, entry, text, created) VALUES (?, ?, ?, ?, ?)",
                    [(show.id, service, entry, text, now) for entry, text in names or ()],
                )
            yield show.id, service, answer


# --- what is there --------------------------------------------------------------------------------------------------


def names(store: Store, show: int) -> tuple[Name, ...]:
    sql = "SELECT text, service, entry, created FROM show_name WHERE show = ? ORDER BY id"
    return tuple(Name(*row) for row in store.db.execute(sql, (show,)))


def spellings(store: Store, show: int, scope: glossary.Scope) -> tuple[glossary.Spelling, ...]:
    """Each spelling once, as a name of its own: no service says which of them are about the same one."""
    whole: dict[str, bool] = {}
    for n in names(store, show):
        whole[n.text] = n.whole and whole.get(n.text, True)
    return tuple(glossary.Spelling(text, text, "wiki_metadata", scope, whole=yes) for text, yes in whole.items())


def forget(store: Store, service: str) -> None:
    """Deletes the names of a service and that it was asked. With a permission, the next call asks again."""
    with _writing(store.db):
        store.db.execute("DELETE FROM show_name WHERE service = ?", (service,))
        store.db.execute("DELETE FROM asked WHERE service = ?", (service,))
        store.db.execute("DELETE FROM service_rest WHERE service LIKE ?", (_of(service, "%"),))
