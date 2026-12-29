"""Posters and backdrops for the pages, from the operator's own Jellyfin, Sonarr and Radarr.

It only reads there, and only with a permission of :mod:`captionarr.sharing` for each of the three. A page never talks
to them and never sees a key: this program fetches the pictures and keeps them in memory, so nothing has to be stored
or cleaned up. Jellyfin comes first, because a person chooses the pictures there.

A show gets the pictures of an entry with the same public number, or else of the only one with its title and year. Without a year a title says too little.
Without a certain match it has none, and the page draws a card with its title.

Each service has two variables, such as ``CAPTIONARR_SONARR``, the address, and ``CAPTIONARR_SONARR_KEY``, the file with
its API key. Without the first one the service is not used.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import ipaddress
import json
import logging
import os
import pathlib
import re
import socket
import threading
import time
import urllib.parse
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from . import views
from .access import Refused
from .remote import HOME
from .sharing import Share, Sharing

KINDS = ("poster", "backdrop")
FRESH = 3600.0  # seconds until a service is asked again
AGAIN = 300.0  # the same after it did not answer
SOON = 30.0  # the same when there is a show that it was not asked about
TIMEOUT = 10.0  # seconds without a byte
EACH = 20.0  # seconds for one picture
LONGEST = 300.0  # seconds for one visit
LIST = 64 << 20  # bytes of a list
PICTURE = 4 << 20  # bytes of a picture
ROOM = 96 << 20  # bytes of all pictures
IDS = ("tvdb", "tmdb", "imdb", "anidb", "anilist", "mal")  # as in captionarr/naming.py
TYPES = ((b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "image/png"))


class Unusable(Exception):
    """The service gives no pictures now. The reason is a fixed word: "away", "address", "key" or "answer"."""


class _TooLarge(Exception):
    pass


@dataclass(frozen=True)
class Entry:
    """A show or film as a service has it, with the path and the version of each of its pictures."""

    title: str = field(repr=False)
    year: int | None
    film: bool
    ids: Mapping[str, str]
    pictures: Mapping[str, tuple[str, str]] = field(repr=False)


@dataclass(frozen=True)
class Wanted:
    """A show of the library. ``film`` is None if that is not known."""

    show: int
    title: str = field(repr=False)
    year: int | None
    film: bool | None
    ids: Mapping[str, str]


@dataclass(frozen=True)
class Picture:
    version: str  # changes with the picture
    type: str
    data: bytes = field(repr=False)


@dataclass(frozen=True)
class Pictures:
    """The version of each picture, or None where there is none."""

    show: int
    poster: str | None
    backdrop: str | None


@dataclass(frozen=True)
class Source:
    name: str
    state: str  # "new", "good", "off" (not allowed), "address" (not one that may be used), "key", "away",
    #             "answer" (another one than expected) or "full" (no room for more pictures)


@dataclass(frozen=True)
class Artwork:
    looking: bool  # more may come in a moment
    shows: tuple[Pictures, ...]
    sources: tuple[Source, ...]


# --- the three services ---------------------------------------------------------------------------------------------


def _text(value) -> str:
    return value if isinstance(value, str) else ""


def _year(value) -> int | None:
    return value if isinstance(value, int) and value > 0 else None


def _ids(found: Mapping) -> dict[str, str]:
    """The public numbers that say something. These services write 0 or nothing for one they do not know."""
    named = {str(k).casefold(): str(v).casefold() for k, v in found.items() if type(v) in (str, int) and v}
    return {k: named[k] for k in IDS if named.get(k, "0") != "0"}


def _arr(rows, film: bool) -> list[Entry]:
    what = {"poster": "poster-500.jpg", "fanart": "fanart-360.jpg"}
    out = []
    for row in rows:
        pictures = {}
        for image in row.get("images") or ():
            if (kind := image.get("coverType")) in what:
                path = f"/api/v3/mediacover/{int(row['id'])}/{what[kind]}"
                # The address of its own picture ends with when that one was written.
                pictures["poster" if kind == "poster" else "backdrop"] = path, _text(image.get("url"))
        ids = _ids({name: row.get(f"{name}Id") for name in ("tvdb", "tmdb", "imdb")})
        out.append(Entry(_text(row.get("title")), _year(row.get("year")), film, ids, pictures))
    return out


def _jellyfin(rows, _) -> list[Entry]:
    out = []
    for row in rows["Items"]:
        at, pictures = f"/Items/{urllib.parse.quote(row['Id'], safe='')}/Images", {}
        if tag := (row.get("ImageTags") or {}).get("Primary"):
            pictures["poster"] = f"{at}/Primary?maxWidth=500&quality=85&format=Jpg", str(tag)
        if tags := row.get("BackdropImageTags"):
            pictures["backdrop"] = f"{at}/Backdrop/0?maxWidth=1280&quality=80&format=Jpg", str(tags[0])
        ids = _ids(row.get("ProviderIds") or {})
        out.append(Entry(_text(row.get("Name")), _year(row.get("ProductionYear")), row["Type"] == "Movie", ids, pictures))
    return out


@dataclass(frozen=True)
class Service:
    name: str
    path: str  # of the list
    read: Callable[..., list[Entry]]
    film: bool
    header: str
    value: str = "{}"  # with the key in it

    @property
    def setting(self) -> str:
        return f"CAPTIONARR_{self.name.upper()}"


SERVICES = (
    Service("Jellyfin", "/Items?Recursive=true&IncludeItemTypes=Series,Movie&Fields=ProviderIds", _jellyfin, False,
            "Authorization", 'MediaBrowser Token="{}"'),
    Service("Sonarr", "/api/v3/series", _arr, False, "X-Api-Key"),
    Service("Radarr", "/api/v3/movie", _arr, True, "X-Api-Key"),
)  # fmt: skip


# --- the setting ----------------------------------------------------------------------------------------------------


def _split(service: Service, address: str) -> tuple[str, str, int, str]:
    try:
        parts = urllib.parse.urlsplit(address)
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        parts = None
    if not parts or parts.port == 0 or parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
        raise ValueError(f"{service.setting} has to be http:// or https:// with a name and a port")
    if parts.query or parts.fragment or not re.fullmatch(r"(/[A-Za-z0-9._~-]+)*/?", parts.path) or ".." in parts.path:
        raise ValueError(f"{service.setting} has to end after the port, or after a plain path")
    return parts.scheme, parts.hostname, port, parts.path.rstrip("/")


def named(environ: Mapping[str, str] = os.environ) -> tuple[tuple[Service, str], ...]:
    """The services with an address, which is always written in the same way."""
    out = []
    for service in SERVICES:
        if given := environ.get(service.setting, "").strip():
            scheme, host, port, path = _split(service, given)
            out.append((service, f"{scheme}://{f'[{host}]' if ':' in host else host}:{port}{path}"))
    return tuple(out)


def share(service: Service, address: str) -> Share:
    return Share(
        f"Your own {service.name}", "posters", address,
        f"Your key for it, and the question which shows and films it has, with their pictures. Nothing about your"
        f" library. Captionarr changes nothing in {service.name}. At an http address, whoever can listen in your network"
        " can read the key and the answers.",
    )  # fmt: skip


def known(environ: Mapping[str, str] = os.environ) -> tuple[Share, ...]:
    return tuple(share(*one) for one in named(environ))


def _key(service: Service, environ: Mapping[str, str]) -> str:
    try:
        key = pathlib.Path(environ.get(f"{service.setting}_KEY", "")).read_text("ascii").strip()
    except (OSError, ValueError):
        raise Unusable("key") from None
    if not re.fullmatch(r"[A-Za-z0-9._-]{8,200}", key):  # so it cannot end the header that it is in
        raise Unusable("key")
    return key


# --- asking ---------------------------------------------------------------------------------------------------------


class _Link:
    """One connection to one service. It follows no redirect, because the permission is for one recipient."""

    def __init__(self, service: Service, address: str, key: str):
        scheme, host, port, self.top = _split(service, address)
        found = {row[4][0] for row in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
        where = [ipaddress.ip_address(a.partition("%")[0]) for a in found]
        if any(a.is_link_local for a in where):
            raise Unusable("address")
        if scheme == "http" and not all(any(a in net for net in HOME) for a in where):
            raise Unusable("address")  # the key would cross the internet openly
        if scheme == "https":
            self.link = http.client.HTTPSConnection(host, port, timeout=TIMEOUT)
        else:
            self.link = http.client.HTTPConnection(sorted(found)[0], port, timeout=TIMEOUT)  # and not looked up again
        self.link.connect()
        self.link.auto_open = 0  # or it would connect again by itself, without a look at the permission
        name = f"[{host}]" if ":" in host else host
        self.headers = {"Host": f"{name}:{port}", service.header: service.value.format(key), "User-Agent": "Captionarr"}

    def get(self, path: str, largest: int, seconds: float) -> tuple[int, bytes]:
        """The whole answer. One that takes longer than this is ended, also if a byte comes now and then."""
        sock, late = self.link.sock, threading.Event()

        def end():
            late.set()
            with contextlib.suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)

        timer = threading.Timer(seconds, end)
        timer.daemon = True
        timer.start()
        try:
            self.link.request("GET", self.top + path, headers=self.headers)
            answer = self.link.getresponse()
            data = answer.read(largest + 1)
        finally:
            timer.cancel()
        if len(data) > largest:
            raise _TooLarge
        if late.is_set() or answer.length:  # http.client says nothing of an answer that ends too early
            raise ConnectionError("the answer is not whole")
        return answer.status, data


def _type(data: bytes) -> str | None:
    """What it is by its first bytes. What a service says about it is not believed, and an SVG could hold a script."""
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return next((kind for start, kind in TYPES if data.startswith(start)), None)


def _plain(title: str) -> str:
    return " ".join(re.findall(r"\w+", title.casefold()))


def match(one: Wanted, entries: list[Entry]) -> Entry | None:
    """The entry that surely is this show. TMDB and TVDB number films and series
    apart, so the kind has to be the same."""
    fit = [
        e for e in entries
        if one.film in (None, e.film) and all(e.ids.get(p, v) == v for p, v in one.ids.items())
    ]  # fmt: skip
    same = [e for e in fit if any(p in e.ids and (p not in ("tmdb", "tvdb") or one.film is not None) for p in one.ids)]
    if not same:
        same = [e for e in fit if _plain(e.title) == _plain(one.title) != "" and one.year == e.year is not None]
    return same[0] if len(same) == 1 else None


def wanted(db) -> tuple[Wanted, ...]:
    """The shows with an episode. A film is a show with nothing but films in it."""
    ids: dict[int, dict[str, str]] = {}
    for row in db.execute("SELECT show, provider, value FROM show_id"):
        ids.setdefault(row["show"], {})[row["provider"]] = row["value"].casefold()
    rows = db.execute(
        "SELECT s.id, s.title, s.year, min(i.season IS NULL AND i.episode = 'Film') AS film,"
        " max(i.season IS NULL AND i.episode = 'Film') AS any FROM show s JOIN item i ON i.show = s.id"
        " GROUP BY s.id ORDER BY s.id"
    )
    return tuple(
        Wanted(r["id"], r["title"], r["year"], bool(r["film"]) if r["film"] == r["any"] else None, ids.get(r["id"], {}))
        for r in rows
    )


class Gallery:
    """The pictures of one library. It is asked for by the pages and looks for more in a thread of its own."""

    def __init__(self, folder, sharing: Sharing, environ: Mapping[str, str] = os.environ, clock=time.monotonic):
        self.folder, self.sharing, self.environ, self.clock = folder, sharing, environ, clock
        self.services = named(environ)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._found: dict[str, dict[tuple[int, str], Picture]] = {s.name: {} for s, _ in self.services}
        self._state = {s.name: "new" for s, _ in self.services}
        self._next = {s.name: float("-inf") for s, _ in self.services}
        self._turn = {s.name: 0 for s, _ in self.services}  # rises when a service is forgotten, which ends its visit
        self._failed: set[str] = set()  # versions of pictures that did not come. They are asked for last
        self._asked: dict[str, tuple[float, frozenset[int]]] = {}

    def _allowed(self) -> list[tuple[Service, str]]:
        return [(s, a) for s, a in self.services if self.sharing.allows(share(s, a))]

    def _due(self, service: Service, shows: tuple[Wanted, ...]) -> bool:
        at, there = self._asked.get(service.name, (0.0, frozenset()))
        now = self.clock()
        more = self._state[service.name] == "good" and {w.show for w in shows} - there and now >= at + SOON
        return now >= self._next[service.name] or bool(more)

    def look(self) -> Artwork:
        """What there is now. If a service has to be asked again, that begins, and nobody waits for it."""
        allowed = self._allowed()
        shows = views.ask(self.folder, wanted) if self.services else ()
        with self._lock:
            for service, _ in self.services:  # what is forbidden needs no room
                if service not in [s for s, _ in allowed] and self._state[service.name] != "new":
                    self._forget(service.name)
            due = [one for one in allowed if self._due(one[0], shows)] if shows else []
            if due and not (self._thread and self._thread.is_alive()):
                self._thread = threading.Thread(target=self._fetch, args=(due, shows), daemon=True)
                self._thread.start()
            looking = bool(self._thread and self._thread.is_alive())
            names = {s.name for s, _ in allowed}
            sources = tuple(Source(s.name, self._state[s.name] if s.name in names else "off") for s, _ in self.services)
        found = []
        for one in shows:
            versions = [p and p.version for p in (self._best(names, one.show, kind) for kind in KINDS)]
            if any(versions):
                found.append(Pictures(one.show, *versions))
        return Artwork(looking, tuple(found), sources)

    def _best(self, names, show: int, kind: str) -> Picture | None:
        """From the first service that has one. What is no longer allowed is no longer shown."""
        return next((p for s, _ in self.services if s.name in names and (p := self._found[s.name].get((show, kind)))), None)

    def picture(self, show: int, kind: str) -> Picture | None:
        return self._best({s.name for s, _ in self._allowed()}, show, kind)

    def _forget(self, name: str) -> None:
        """As before the first visit, so that a service is asked at once if it is allowed again."""
        self._found[name], self._state[name], self._next[name] = {}, "new", float("-inf")
        self._asked.pop(name, None)
        self._turn[name] += 1

    def _keep(self, name: str, turn: int, found: dict[tuple[int, str], Picture]) -> None:
        with self._lock:
            if self._turn[name] != turn:
                raise Refused("permission")
            self._found[name] = found

    def _fetch(self, due, shows) -> None:
        for service, address in due:
            state, wait, turn = "away", AGAIN, self._turn[service.name]
            try:
                state, wait = self._ask(service, address, shows, turn)
            except Refused:  # the permission was taken back
                with self._lock:
                    self._forget(service.name)
                continue
            except Unusable as error:
                state = str(error)
            except _TooLarge:
                state = "answer"
            except (OSError, http.client.HTTPException):
                pass
            except (KeyError, TypeError, ValueError, AttributeError):  # a list of another form
                state = "answer"
            except Exception as error:  # noqa: BLE001 -- the record cannot be written
                logging.getLogger("uvicorn.error").error("No pictures from %s: %s", service.name, type(error).__name__)
            with self._lock:
                if self._turn[service.name] != turn:  # forbidden in the meantime, so it is asked again if it is allowed
                    continue
                now = self.clock()
                self._state[service.name], self._next[service.name] = state, now + wait
                self._asked[service.name] = now, frozenset(w.show for w in shows)

    @contextlib.contextmanager
    def _linked(self, service: Service, address: str, key: str):
        """One connection, with a look at the permission and a line in the record before it."""
        with self.sharing.sending(share(service, address)):
            link = _Link(service, address, key)
            with contextlib.closing(link.link):
                yield link

    def _ask(self, service: Service, address: str, shows: tuple[Wanted, ...], turn: int) -> tuple[str, float]:
        """Reads the list and the pictures that are new. The state, and how long the service is left alone."""
        key, end = _key(service, self.environ), time.monotonic() + LONGEST
        with self._linked(service, address, key) as link:
            status, data = link.get(service.path, LIST, LONGEST)
            if status != 200:
                raise Unusable("key" if status in (401, 403) else "answer")
            entries = service.read(json.loads(data), service.film)
            before, found, new = self._found[service.name], {}, []
            for one in shows:
                entry = match(one, entries)
                for kind, (path, tag) in (entry.pictures if entry else {}).items():
                    version = hashlib.sha256(f"{service.name} {path} {tag}".encode()).hexdigest()[:16]
                    if old := before.get((one.show, kind)):  # an older one stays until the new one is here
                        found[one.show, kind] = old
                    if not old or old.version != version:
                        new.append((one.show, kind, path, version))
            self._keep(service.name, turn, found)
            new.sort(key=lambda n: n[3] in self._failed)  # so that none of those keeps the others waiting
            wished, tried, idle = tuple(new), set(), 0  # connections in a row without a picture
            full = self._get(service, address, link, new, tried, end, turn)
        while new and idle < 3 and time.monotonic() < end:
            left = len(new)
            with self._linked(service, address, key) as link:
                full = self._get(service, address, link, new, tried, end, turn) or full
            idle = idle + 1 if len(new) == left else 0
        if new:  # go on at once only if a picture came. Giving some up is no progress
            here = self._found[service.name]
            came = any((p := here.get((show, kind))) and p.version == version for show, kind, _, version in wished)
            return ("good", 0.0) if came and time.monotonic() >= end else ("away", AGAIN)
        return ("full" if full else "good"), FRESH

    def _get(self, service, address, link: _Link, new: list, tried: set[str], end: float, turn: int) -> bool:
        """Takes pictures from the front of ``new`` until this connection ends. Whether there was no room for one."""
        full = False
        while new and link.link.sock and (left := end - time.monotonic()) > 0:
            show, kind, path, version = new[0]
            old = self._found[service.name].get((show, kind))
            if self._size() - (len(old.data) if old else 0) + PICTURE > ROOM:
                new.pop(0)
                full = True
                continue
            if not self.sharing.allows(share(service, address)):
                raise Refused("permission")
            try:
                status, data = link.get(path, PICTURE, min(left, EACH))
            except _TooLarge:
                new.pop(0)
                self._failed.add(version)
                return full  # the rest of it is still on its way here
            except (OSError, http.client.HTTPException):
                if time.monotonic() >= end:  # the visit is over, which says nothing about the picture
                    return full
                if version in tried:  # the first time, the service may only have ended an idle connection
                    new.pop(0)
                    self._failed.add(version)
                tried.add(version)
                return full
            new.pop(0)
            if status == 200 and (type_ := _type(data)):
                self._failed.discard(version)
                # Shown at once. A dictionary is replaced and never changed, because others read it.
                here = {**self._found[service.name], (show, kind): Picture(version, type_, data)}
                self._keep(service.name, turn, here)
            else:
                self._failed.add(version)
        return full

    def _size(self) -> int:
        return sum(len(p.data) for found in self._found.values() for p in found.values())
