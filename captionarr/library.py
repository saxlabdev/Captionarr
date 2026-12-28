"""Finds the videos of the operator's folders and says for each why it gets a subtitle, waits, is left out or asks.

    add      a folder to look through: only anime, or mixed
    sweep    lists the folders. Cheap, and it finds what no event told
    arrived  the same for one file, when somebody says that it is there
    look     reads one video to its end: which episode it is, which dub, and whether it has official captions
    look_all looks at every video that waits, one after another
    choose   what a person answers, for a show or for one episode
    sounds   the audio streams of the videos where a person has to say which one, and choose_sounds takes the answers
    unnamed  the videos whose name says no episode, or two shows, and name takes what a person says about them
    files    every video with its state and the reason, worked out from what is noted

Nothing is ever changed in a media folder, and nothing here starts work. A name never decides that a show of a mixed
folder is anime, and a folder that is not there never means that its videos are gone.
"""

from __future__ import annotations

import collections
import contextlib
import hashlib
import json
import os
import stat
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace

from . import captions, naming, sound
from .observe import Audio, Unusable, observe, state
from .store import Store, StoreError, _writing

SETTLED = 60.0  # seconds for which a file has to look the same. The clock of a network drive is not asked
KINDS = ("anime", "mixed")
# "belongs": it is wanted here. "on": also if it has official captions. "off": leave it out. "open" takes it back.
ANSWERS = ("belongs", "on", "off", "open")
OFFICIAL = ("official_captions", "captions_beside", "captions_doubtful")
ANOTHER = '{"because": "another sound was chosen"}'  # the evidence of a verdict that only a choice made
SOUND = ("performance_unknown", "audio_unclear", "chosen_dub_missing")  # settled by choosing a sound
SKIPPED_FOLDERS = ("@eadir", "#recycle", "$recycle.bin", "lost+found", "system volume information")
UNCLEAR = ("which_episode", "which_show")  # settled by saying which episode this one video is
WAITS_FOR = ("incomplete_video",)  # may still become whole


@dataclass(frozen=True)
class File:
    """``state`` is "ready", "waiting", "skipped", "asks" or "held", and ``reason`` a fixed word."""

    path: str = field(repr=False)
    show: int | None
    item: int | None
    state: str
    reason: str


@dataclass(frozen=True)
class Question:
    """A show with something open, or with an answer. ``yes`` is the answer that gets it subtitles and says no more than
    it has to: "on" only if its captions are what is unclear. ``None`` means that no such answer would help."""

    show: int
    title: str = field(repr=False)
    year: int | None
    open: dict[str, int]  # videos by the reason why they ask now
    official: int  # videos with captions of this dub that were read. "on" is also for these
    yes: str | None
    answer: str | None
    own: int = 0  # of the open ones, those whose episode has an answer of its own, which wins over that of the show


@dataclass(frozen=True)
class Episode:
    """One episode of a show, or a film. ``answer`` is for it alone, and so is ``yes``: the answer that gets it a
    subtitle, or takes away what stands in the way. ``None`` means that no answer would."""

    item: int | None  # None until one of its files was read
    season: int | None
    episode: str
    now: tuple[tuple[str, str], ...]  # state and reason of each of its files
    yes: str | None
    answer: str | None
    official: bool  # one of its files has official captions, also where another reason comes first


@dataclass(frozen=True)
class Sounds:
    """Videos of one show whose files say the same about their audio streams, so one answer is for all of them.

    ``number`` stays the same as long as its oldest video does. A file that takes the place of another gets a new one."""

    number: int
    title: str = field(repr=False)
    year: int | None
    reasons: tuple[str, ...]
    streams: tuple[Audio, ...]
    chosen: tuple[int, ...]  # positions of the sound that was chosen
    videos: tuple[tuple[int, str], ...] = field(repr=False)  # where each was seen, as a number, and its path


@dataclass(frozen=True)
class Unnamed:
    """A video with an unclear name, or one that a person named. ``number`` is for exactly this file: one that takes its
    place gets a new one."""

    number: int
    name: str = field(repr=False)  # its path below the library folder
    now: tuple[str, str]  # state and reason
    answer: str | None  # "is" or "off"
    title: str | None = field(repr=False)  # and the rest is what it "is"
    year: int | None
    season: int | None
    episode: str | None


@dataclass(frozen=True)
class Swept:
    videos: int
    away: tuple[int, ...]  # library folders that are not there now. Nothing about them was changed
    closed: int = 0  # folders within the others that cannot be read


@dataclass(frozen=True)
class _Found:
    path: bytes
    root: int
    size: int
    changed: int
    beside: str
    extra: bool
    name: naming.Name | None
    told: naming.Told


# --- folders --------------------------------------------------------------------------------------------------------


def add(store: Store, folder, kind: str) -> int:
    if kind not in KINDS:
        raise StoreError("a library folder is anime or mixed")
    path = os.path.realpath(folder)
    if not os.path.isdir(path):
        raise StoreError("there is no such folder")
    with _writing(store.db):
        if overlaps(path, [os.fsdecode(row["path"]) for row in store.db.execute("SELECT path FROM root")]):
            raise StoreError("this folder is a library folder already, or one lies within the other")
        return insert(store, path, kind)


def overlaps(path: str, others: list[str]) -> bool:
    """Whether it is one of them, or one lies within the other."""
    return any(os.path.commonpath([other, path]) in (other, path) for other in others)


def insert(store: Store, path: str, kind: str) -> int:
    """Within a change, for a real path that overlaps with no other library folder."""
    sql = "INSERT INTO root (path, kind, created) VALUES (?, ?, ?)"
    return store.db.execute(sql, (os.fsencode(path), kind, time.time())).lastrowid


def skipped(name: str) -> bool:
    """Whether a folder with this name is never looked into."""
    return name.casefold() in SKIPPED_FOLDERS or name[0] == "."


def _files_below(top: str) -> tuple[dict[str, list[os.DirEntry]], list[str]]:
    """The entries of every folder, and the folders that could not be read. Links to folders are not followed."""
    found, failed, todo = {}, [], [top]
    while todo:
        folder = todo.pop()
        try:
            with os.scandir(folder) as entries:
                here = sorted(entries, key=lambda e: e.name)
            below = [e for e in here if e.is_dir(follow_symlinks=False)]
        except OSError:
            failed.append(folder)
            continue
        found[folder] = [e for e in here if e not in below]
        todo += [e.path for e in below if not skipped(e.name)]
    return found, failed


def _told(top: str, path: str, known: dict, read) -> naming.Told:
    """What the nearest ``.nfo`` file of the show or film says, up to the library folder."""
    stem = os.path.splitext(path)[0] + ".nfo"
    folder, places = os.path.dirname(path), [stem]
    while len(folder) > len(top):
        places += [os.path.join(folder, "tvshow.nfo"), os.path.join(folder, "movie.nfo")]
        folder = os.path.dirname(folder)
    said = []
    for place in places:
        if place not in known:
            known[place] = read(place)
        said.append(known[place])
    # The file of an episode has numbers of its own, which are not those of the show.
    shows = said[1:]
    film = said[0] if not any(s != naming.Told() for s in shows) else naming.Told()
    kind = next((s.kind for s in [*shows, film] if s.kind), None)
    return naming.Told(kind, next((s.ids for s in shows if s.ids), ()))


def _gather(root, entries, known: dict, ours: set[bytes], told=naming.told) -> list[_Found]:
    top, found = os.fsdecode(root["path"]), []
    texts = captions.TEXT_FILES + captions.PICTURE_FILES
    for entry in entries:
        if os.path.splitext(entry.name)[1].lower() not in naming.VIDEOS or entry.name[0] == ".":
            continue
        try:
            seen = entry.stat()
            if not stat.S_ISREG(seen.st_mode):
                continue
            stem = os.path.splitext(entry.name)[0]
            beside = [
                (e.name, s.st_size, s.st_mtime_ns)
                for e in entries
                if e.name.startswith(stem + ".") and os.path.splitext(e.name)[1].lower() in texts
                if os.fsencode(e.path) not in ours
                for s in [e.stat()]
            ]
        except OSError:  # it went away just now, so the next sweep sees
            continue
        parts = os.path.relpath(entry.path, top).split(os.sep)
        digest = hashlib.sha256(repr(beside).encode("utf-8", "surrogateescape")).hexdigest() if beside else ""
        found.append(
            _Found(
                *(os.fsencode(entry.path), root["id"], seen.st_size, seen.st_mtime_ns, digest),
                *(naming.is_extra(parts), naming.read(parts), _told(top, entry.path, known, told)),
            )
        )
    return found


def _ours(store: Store) -> set[bytes]:
    """Where Captionarr itself put a subtitle. One of those beside a video is nothing new about it."""
    return {os.fsencode(row["destination"]) for row in store.db.execute("SELECT DISTINCT destination FROM delivery")}


def sweep(store: Store, now: float | None = None, told=naming.told) -> Swept:
    """Notes every video of every library folder, and which ones are gone. All that is slow comes before writing.

    ``told`` reads a ``.nfo`` file, which is all that a sweep ever opens."""
    now, away, total, closed = time.time() if now is None else now, [], 0, 0
    for root in store.db.execute("SELECT * FROM root ORDER BY id").fetchall():
        top, known = os.fsdecode(root["path"]), {}
        folders, failed = _files_below(top)
        noted = {row["path"] for row in store.db.execute("SELECT path FROM file WHERE root = ?", (root["id"],))}
        if top in failed or (noted and not _filled(top)):
            away.append(root["id"])
            continue
        ours = _ours(store)
        found = [f for entries in folders.values() for f in _gather(root, entries, known, ours, told)]
        lost = [
            path
            for path in noted - {f.path for f in found}
            if not any(os.fsdecode(path).startswith(folder + os.sep) for folder in failed) and _left(store, path)
        ]
        shows = {}  # every show is looked for once
        with _writing(store.db):
            for one in found:
                _note(store, one, now, shows)
            for path in lost:
                store.db.execute("DELETE FROM file WHERE path = ?", (path,))
        for path in lost:
            store.gone(os.fsdecode(path))
        if lost:  # a file that disagreed with one of them is read once more
            with _writing(store.db):
                _again(store, "other_episode")
        with _writing(store.db):
            _settled(store)
        total += len(found)
        closed += len(failed)
    return Swept(total, tuple(away), closed)


def arrived(store: Store, path, now: float | None = None) -> bool:
    """Notes one video that somebody told about. False if it is not in a library folder, or no video. Being told twice
    changes nothing, and not being told is made up for by :func:`sweep`."""
    path = os.path.join(os.path.realpath(os.path.dirname(os.path.abspath(path))), os.path.basename(path))
    for root in store.db.execute("SELECT * FROM root").fetchall():
        top = os.fsdecode(root["path"])
        parts = os.path.relpath(path, top).split(os.sep)
        if parts[0] == os.pardir or any(p[0] == "." or p.casefold() in SKIPPED_FOLDERS for p in parts[:-1]):
            continue
        try:
            with os.scandir(os.path.dirname(path)) as entries:
                here = [e for e in entries if not e.is_dir(follow_symlinks=False)]
        except OSError:
            return False
        found = [f for f in _gather(root, here, {}, _ours(store)) if f.path == os.fsencode(path)]
        with _writing(store.db):
            for one in found:
                _note(store, one, time.time() if now is None else now, {})
        return bool(found)
    return False


def _left(store: Store, path: bytes) -> bool:
    """Whether the file is gone, and not only the drive it was on. Outside the library folders nobody can tell."""
    if os.path.lexists(path):
        return False
    for row in store.db.execute("SELECT path FROM root").fetchall():
        if path.startswith(row["path"] + b"/"):
            return _filled(os.fsdecode(row["path"]))
    return False


def _filled(top: str) -> bool:
    """Whether anything is in a library folder. An unmounted drive leaves an empty one, or one with a hidden mark."""
    with contextlib.suppress(OSError), os.scandir(top) as entries:
        return any(e.name[0] != "." and e.name.casefold() not in SKIPPED_FOLDERS for e in entries)
    return False


def _show(store: Store, found: _Found, now: float) -> int | None:
    """The show with one of these numbers, or else with this name and year. ``None`` if that would be two shows."""
    db, name, ids = store.db, found.name, dict(found.told.ids) | dict(found.name.ids)
    if len(dict(name.ids)) != len(name.ids):  # two numbers of one service
        return None
    if any(dict(found.told.ids).get(p, v) != v for p, v in found.name.ids):  # the folder says one, the file another
        return None
    known = {
        row["show"]
        for pair in ids.items()
        for row in db.execute("SELECT show FROM show_id WHERE provider = ? AND value = ?", pair)
    }
    if not known:
        for row in db.execute("SELECT id, title FROM show WHERE year IS ?", (name.year,)).fetchall():
            theirs = dict(db.execute("SELECT provider, value FROM show_id WHERE show = ?", (row["id"],)).fetchall())
            if row["title"].casefold() == name.show.casefold() and all(theirs.get(p, v) == v for p, v in ids.items()):
                known.add(row["id"])
    if len(known) > 1:
        return None
    if known:
        show = known.pop()
        theirs = dict(db.execute("SELECT provider, value FROM show_id WHERE show = ?", (show,)).fetchall())
        if any(theirs.get(p, v) != v for p, v in ids.items()):  # it has another number of this service
            return None
    else:
        sql = "INSERT INTO show (title, year, created) VALUES (?, ?, ?)"
        show = db.execute(sql, (name.show, name.year, now)).lastrowid
    for pair in ids.items():
        db.execute("INSERT OR IGNORE INTO show_id (provider, value, show) VALUES (?, ?, ?)", (*pair, show))
    return show


def _note(store: Store, one: _Found, now: float, shows: dict) -> None:
    show, given = None, _given(store, one.path, one.size, one.changed)
    if not given and not one.extra and one.name:
        key = (one.name.show, one.name.year, one.name.ids, one.told.ids)
        if key not in shows:
            shows[key] = _show(store, one, now)
        show = shows[key]
    season, episode = (one.name.season, one.name.episode) if show else (None, None)
    if given:
        show, season, episode = given["show"], given["season"], given["episode"]
    row = store.db.execute("SELECT * FROM file WHERE path = ?", (one.path,)).fetchone()
    same = row and (row["size"], row["changed"]) == (one.size, one.changed)
    # What was read stays only as long as the video, its name and the subtitles beside it do.
    kept = same and (row["beside"], row["show"], row["season"], row["episode"]) == (one.beside, show, season, episode)
    unclear = "extra" if one.extra else "which_episode" if one.name is None else "which_show" if show is None else None
    if given:
        unclear = "off" if given["answer"] == "off" else None
    elif unclear in UNCLEAR:
        sql = "INSERT OR IGNORE INTO unnamed (path, size, changed, unclear) VALUES (?, ?, ?, ?)"
        store.db.execute(sql, (one.path, one.size, one.changed, unclear))
    store.db.execute(
        "INSERT OR REPLACE INTO file (path, root, size, changed, beside, since, unclear, show, season, episode, kind,"
        " item, state, reason, sounds) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            *(one.path, one.root, one.size, one.changed, one.beside, row["since"] if same else now, unclear),
            *(show, season, episode, one.told.kind),
            *((row["item"], row["state"], row["reason"]) if kept else (None, None, None)),
            row["sounds"] if same else None,
        ),
    )


# --- what a person answers ------------------------------------------------------------------------------------------


def choose(store: Store, answer: str, by: str, *, show: int | None = None, item: int | None = None) -> None:
    """The newest answer counts. One for an episode wins over that of its show, which also covers later episodes."""
    if answer not in ANSWERS or not by or (show is None) == (item is None):
        raise StoreError("an answer is for one show or one episode, and says who gave it")
    with _writing(store.db):
        table, number = ("show", show) if item is None else ("item", item)
        if not store.db.execute(f"SELECT 1 FROM {table} WHERE id = ?", (number,)).fetchone():
            raise StoreError(f"there is no such {table}")
        _answer(store, answer, by, show, item)


def _answer(store, answer, by, show, item) -> None:
    sql = "INSERT INTO wanted (show, item, answer, given_by, created) VALUES (?, ?, ?, ?, ?)"
    store.db.execute(sql, (show, item, answer, by, time.time()))


def _answers(store: Store, of: str) -> dict[int, str]:
    rows = store.db.execute(f"SELECT {of}, answer FROM wanted WHERE {of} IS NOT NULL ORDER BY id")
    newest = {number: answer for number, answer in rows}
    return {number: answer for number, answer in newest.items() if answer != "open"}


def episodes(store: Store, show: int, now: float | None = None) -> tuple[Episode, ...]:
    """What is known of every episode of a show, and which answer would get it a subtitle without the others."""
    now = time.time() if now is None else now
    with store.reading():
        if not store.db.execute("SELECT 1 FROM show WHERE id = ?", (show,)).fetchone():
            raise StoreError("there is no such show")
        answers, of_show = _answers(store, "item"), _answers(store, "show").get(show)
        alike = collections.defaultdict(list)
        noted = {f.path: f for f in _files(store, now) if f.show == show}
        sql = "SELECT f.*, r.kind AS root_kind FROM file f JOIN root r ON r.id = f.root WHERE f.show = ?"
        for row in store.db.execute(sql, (show,)):
            one = noted[os.fsdecode(row["path"])]
            alike[row["season"], row["episode"], one.item].append((row, one))
    out = []
    for (season, episode, item), found in alike.items():
        yes = None
        if any(row["reason"] in OFFICIAL for row, _ in found):
            yes = "on"
        else:
            for row, _ in found:
                then = _why(row, row["root_kind"], "belongs", now)
                if then[0] == "ready" or then != _why(row, row["root_kind"], of_show, now):
                    yes = "belongs"
        states = tuple((one.state, one.reason) for _, one in found)
        official = any(row["reason"] == "official_captions" for row, _ in found)
        out.append(Episode(item, season, episode, states, yes, answers.get(item), official))
    return tuple(sorted(out, key=_order))


def _order(one: Episode) -> tuple:
    """By season, with specials first and numbering without seasons last, and "2" before "10"."""
    parts = [(int(p), "") if p.isdigit() else (0, p) for p in one.episode.replace("-", " ").split()]
    return one.season is None, one.season or 0, parts


def sounds(store: Store, answered: bool = False, now: float | None = None) -> tuple[tuple[Sounds, ...], int]:
    """The videos that wait for a choice of sound or, with ``answered``, those that have one. And how many of these have
    to be read first. No video is opened."""
    now = time.time() if now is None else now
    alike, unread = collections.defaultdict(list), 0
    with store.reading():
        sql = (
            "SELECT f.*, s.id AS seen, s.source, w.title, w.year FROM file f JOIN show w ON w.id = f.show"
            " JOIN sighting s ON s.path = f.path AND s.until IS NULL WHERE f.sounds IS NOT NULL OR"
            " EXISTS (SELECT 1 FROM source o JOIN cut c ON c.id = o.cut JOIN choice h ON h.item = c.item"
            " WHERE o.id = s.source)"
        )
        rows = {os.fsdecode(row["path"]): row for row in store.db.execute(sql)}
        for one in _files(store, now) if rows else ():
            if one.path not in rows:
                continue
            row, asks = rows[one.path], one.state == "asks" and one.reason in SOUND
            chosen = tuple(store.chosen(row["source"]))
            if not ((chosen and not asks) if answered else asks):
                continue
            if row["sounds"] is None or row["item"] is None:
                unread += one.reason in ("not_read", "still_copying")
                continue
            streams = tuple(Audio("", 0.0, 0.0, (), n, *said) for n, said in enumerate(json.loads(row["sounds"])))
            alike[row["show"], streams, chosen].append((row, one))
    found = [
        Sounds(
            *(min(row["seen"] for row, _ in videos), videos[0][0]["title"], videos[0][0]["year"]),
            *(tuple(sorted({one.reason for _, one in videos})), streams, chosen),
            tuple((row["seen"], one.path) for row, one in videos),
        )
        for (_, streams, chosen), videos in alike.items()
    ]
    return tuple(sorted(found, key=lambda s: (s.title.casefold(), s.number))), unread


def said(audio: tuple[Audio, ...]) -> str:
    """What a file says about its sounds, to be kept with it."""
    return json.dumps([(a.language, a.channels, a.title, a.default, a.comment, a.descriptive) for a in audio])


def choose_sounds(store: Store, answers: list[tuple[Sounds, int]], by: str) -> None:
    """Keeps the sound at this position for every video of each group, or nothing at all. The videos are read once more
    after it, because whether one has captions already depends on its sound.

    A sound that the episode was chosen or worked on for before counts as another dub, unless it is known to be the same.
    Otherwise it would ask for ever whether the words of the old subtitle hold for the new sound. So it is heard again."""
    kept = []
    with _writing(store.db):
        for group, position in answers:
            for seen, path in group.videos:
                row = store.db.execute(
                    "SELECT s.source, f.item FROM file f JOIN sighting s ON s.path = f.path AND s.until IS NULL"
                    " WHERE s.id = ? AND f.path = ? AND f.item IS NOT NULL",
                    (seen, os.fsencode(path)),
                ).fetchone()
                if row is None:
                    raise StoreError("a video changed in the meantime, so list them again")
                heard = store.recordings(row["source"])
                if not 0 <= position < len(heard):
                    raise StoreError("there is no such sound")
                kept.append((row["item"], heard[position]))
        for item, recording in kept:
            sql = "SELECT recording FROM choice WHERE item = ? UNION SELECT recording FROM job WHERE item = ?"
            for (old,) in store.db.execute(sql, (item, item)).fetchall():
                if store.compare(old, recording) == "unknown":
                    store._add(
                        "INSERT INTO verdict (a, b, answer, given_by, evidence, created) VALUES (?, ?, ?, ?, ?, ?)",
                        *(*sorted((old, recording)), "other", by, ANOTHER, time.time()),
                    )
        for item, recording in kept:
            store._choose(item, recording, by)
        _judge_again(store, (item for item, _ in kept))


def undo_sounds(store: Store, groups: list[Sounds], by: str) -> None:
    """Takes back the choice that each group lists, or nothing at all. The videos are read once more and ask again.

    What a choice said about two sounds goes with it. Otherwise they would count as two known dubs, which is no question."""
    with _writing(store.db):
        items = {}
        for group in groups:
            for seen, path in group.videos:
                row = store.db.execute(
                    "SELECT s.source, f.item FROM file f JOIN sighting s ON s.path = f.path AND s.until IS NULL"
                    " WHERE s.id = ? AND f.path = ? AND f.item IS NOT NULL",
                    (seen, os.fsencode(path)),
                ).fetchone()
                if row is None or not group.chosen or tuple(store.chosen(row["source"])) != group.chosen:
                    raise StoreError("a video or its sound changed in the meantime, so list them again")
                items[row["item"]] = store._choice(row["source"])["id"]
        for item, choice in items.items():
            sql = "INSERT INTO choice_undone (choice, given_by, created) VALUES (?, ?, ?)"
            store.db.execute(sql, (choice, by, time.time()))
            store.db.execute(
                "INSERT INTO verdict (a, b, answer, given_by, evidence, created)"
                " SELECT a, b, 'unknown', ?, NULL, ? FROM verdict WHERE evidence = ? AND id IN (SELECT max(v.id)"
                " FROM verdict v JOIN recording r ON r.id = v.a WHERE r.item = ? GROUP BY v.a, v.b)",
                (by, time.time(), ANOTHER, item),
            )
        _judge_again(store, items)


def _judge_again(store: Store, items) -> None:
    """Every file of these episodes, because a choice is for all of them."""
    sql = "UPDATE file SET state = NULL, reason = NULL WHERE item = ?"
    store.db.executemany(sql, [(item,) for item in items])


def _given(store: Store, path: bytes, size: int, changed: int):
    """What a person said about exactly this file, if it was not taken back. Size and time are what a sweep knows a file
    by, so another video at the same path asks again, and so does this one at another path."""
    row = store.db.execute(
        "SELECT n.* FROM named n JOIN unnamed u ON u.id = n.unnamed WHERE u.path = ? AND u.size = ? AND u.changed = ?"
        " ORDER BY n.id DESC LIMIT 1",
        (path, size, changed),
    ).fetchone()
    return row if row and row["answer"] != "open" else None


def _unnamed(store: Store) -> dict[int, tuple]:
    """Each video that can be named, and what was said about it, by number."""
    sql = (
        "SELECT u.*, f.unclear AS now, f.season, f.episode, w.title, w.year, r.path AS top FROM unnamed u"
        " JOIN file f ON (f.path, f.size, f.changed) = (u.path, u.size, u.changed) JOIN root r ON r.id = f.root"
        " LEFT JOIN show w ON w.id = f.show ORDER BY u.path"
    )
    rows = [(row, _given(store, row["path"], row["size"], row["changed"])) for row in store.db.execute(sql).fetchall()]
    return {row["id"]: (row, given) for row, given in rows if given or row["now"] in UNCLEAR}


def unnamed(store: Store, now: float | None = None) -> tuple[Unnamed, ...]:
    """The videos that ask which episode or show they are, and those that a person answered this for."""
    with store.reading():
        states = {f.path: (f.state, f.reason) for f in _files(store, time.time() if now is None else now)}
        return tuple(
            Unnamed(
                *(number, os.path.relpath(path := os.fsdecode(row["path"]), os.fsdecode(row["top"])), states[path]),
                *(given and given["answer"], row["title"], row["year"], row["season"], row["episode"]),
            )
            for number, (row, given) in _unnamed(store).items()
        )


def name(store: Store, answers: dict[int, tuple | str], by: str) -> None:
    """Keeps for each number that it is ``(show, season, episode)``, "off" to leave it out, or "open" to take the answer
    back. All of them or none. ``show`` is a number, or a title and year for one that may be new."""
    with _writing(store.db):
        known = _unnamed(store)
        shows = {n for (n,) in store.db.execute("SELECT DISTINCT show FROM file WHERE show IS NOT NULL")}
        for number, what in answers.items():
            if number not in known:
                raise StoreError(f"{number} is not in the list")
            row, given = known[number]
            if what == "open" and not given:
                raise StoreError(f"{number} has no answer")
            answer, show, season, episode = (what, None, None, None) if isinstance(what, str) else ("is", *what)
            if isinstance(show, tuple):
                show = _titled(store, *show)
            elif show is not None and show not in shows:
                raise StoreError(f"there is no show {show}")
            store.db.execute(
                "INSERT INTO named (unnamed, answer, show, season, episode, given_by, created)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (number, answer, show, season, episode, by, time.time()),
            )
            if given and given["answer"] == "is":
                _let_go(store, row["path"])
            store.db.execute(
                "UPDATE file SET unclear = ?, show = ?, season = ?, episode = ?, item = NULL, state = NULL,"
                " reason = NULL WHERE path = ?",
                ({"is": None, "off": "off", "open": row["unclear"]}[answer], show, season, episode, row["path"]),
            )
        _again(store, "other_episode")
        _settled(store)


def _titled(store: Store, title: str, year: int | None) -> int:
    """The show with this name and year, as for a folder without numbers, or a new one."""
    rows = store.db.execute("SELECT id, title FROM show WHERE year IS ?", (year,)).fetchall()
    known = [row["id"] for row in rows if row["title"].casefold() == title.casefold()]
    if len(known) > 1:
        raise StoreError("two shows have this name; give the number of one")
    sql = "INSERT INTO show (title, year, created) VALUES (?, ?, ?)"
    return known[0] if known else store.db.execute(sql, (title, year, time.time())).lastrowid


def _let_go(store: Store, path: bytes) -> None:
    """An answer that is no longer given leaves the episode free, if nothing but such answers ever filed a video there.
    Otherwise the right video would join the wrong one. The item keeps its picture and gets its next name with it."""
    row = store.db.execute(
        "SELECT c.item FROM sighting s JOIN source o ON o.id = s.source JOIN cut c ON c.id = o.cut"
        " WHERE s.path = ? AND s.until IS NULL",
        (path,),
    ).fetchone()
    if row is None or store.places(row["item"]) != [os.fsdecode(path)]:
        return
    answered = {place for (place,) in store.db.execute("SELECT path FROM unnamed")}
    if {os.fsencode(p) for p in store.places(row["item"], past=True)} <= answered:
        store.db.execute("UPDATE item SET show = NULL, season = NULL, episode = NULL WHERE id = ?", (row["item"],))


def _twice(store: Store, row, picture: str | None = None) -> bool:
    """Whether another video is said to be this episode too, and one of them only by an answer. Two names that say the
    same are two versions of it, but an answer may be a slip. The one that asks already does not hold up the other.

    With ``picture``, which is known as this episode, only one that was read and has another picture counts."""
    others = store.db.execute(
        "SELECT path, size, changed, item FROM file WHERE show = ? AND season IS ? AND episode = ? AND path <> ?"
        " AND reason IS NOT 'two_videos'",
        (row["show"], row["season"], row["episode"], row["path"]),
    ).fetchall()
    if picture:
        sql = (
            "SELECT 1 FROM sighting s JOIN source o ON o.id = s.source JOIN cut c ON c.id = o.cut"
            " WHERE s.path = ? AND s.until IS NULL AND c.fingerprint <> ?"
        )
        others = [o for o in others if o["item"] and store.db.execute(sql, (o["path"], picture)).fetchone()]
    return bool(others) and any(_given(store, o["path"], o["size"], o["changed"]) for o in (row, *others))


def _settled(store: Store) -> None:
    """What asked because of a second video is read again once there is none."""
    for row in store.db.execute("SELECT * FROM file WHERE reason = 'two_videos'").fetchall():
        if not _twice(store, row):
            sql = "UPDATE file SET item = NULL, state = NULL, reason = NULL WHERE path = ?"
            store.db.execute(sql, (row["path"],))


def _again(store: Store, reason: str) -> None:
    store.db.execute("UPDATE file SET item = NULL, state = NULL, reason = NULL WHERE reason = ?", (reason,))


# --- why ------------------------------------------------------------------------------------------------------------


def _why(row, root_kind: str, answer: str | None, now: float) -> tuple[str, str]:
    """The state of a file and the reason, from what is noted. The first thing that decides wins."""
    if row["unclear"] == "off":
        return "skipped", "chosen"
    if row["unclear"]:
        return ("skipped", "extra") if row["unclear"] == "extra" else ("asks", row["unclear"])
    if answer == "off":
        return "skipped", "chosen"
    if answer is None and root_kind == "mixed" and row["kind"] != "anime":
        return ("skipped", "not_anime") if row["kind"] == "other" else ("asks", "is_it_anime")
    if now - row["since"] < SETTLED:
        return "waiting", "still_copying"
    if row["state"] is None:
        return "waiting", "not_read"
    if answer == "on" and row["reason"] in OFFICIAL:
        return "ready", "chosen"
    return row["state"], row["reason"]


def files(store: Store, now: float | None = None) -> tuple[File, ...]:
    """Every video of the library folders. Only looks at what is noted."""
    with store.reading():
        return _files(store, time.time() if now is None else now)


def _files(store: Store, now: float) -> tuple[File, ...]:
    shows, items = _answers(store, "show"), _answers(store, "item")
    rows = store.db.execute(
        "SELECT f.*, r.kind AS root_kind, coalesce(f.item, i.id) AS known FROM file f JOIN root r ON r.id = f.root"
        " LEFT JOIN item i ON i.show = f.show AND i.season IS f.season AND i.episode = f.episode ORDER BY f.path"
    ).fetchall()
    return tuple(
        File(os.fsdecode(row["path"]), row["show"], row["known"],
             *_why(row, row["root_kind"], items.get(row["known"], shows.get(row["show"])), now))
        for row in rows
    )  # fmt: skip


def questions(store: Store, now: float | None = None) -> tuple[Question, ...]:
    """What one answer for a show can settle, by title. A video whose name is unclear has no show."""
    now = time.time() if now is None else now
    with store.reading():
        answers, found = _answers(store, "show"), collections.defaultdict(list)
        open_ = {f.path: f for f in _files(store, now) if f.state == "asks"}
        items = _answers(store, "item")
        rows = "SELECT f.*, r.kind AS root_kind FROM file f JOIN root r ON r.id = f.root"
        for row in store.db.execute(rows):
            found[row["show"]].append(row)
        shows = store.db.execute("SELECT id, title, year FROM show ORDER BY title COLLATE NOCASE, year, id").fetchall()
    out = []
    for show, title, year in shows:
        of_show = found[show]
        asks = [open_[p] for p in (os.fsdecode(r["path"]) for r in of_show) if p in open_]
        here = collections.Counter(f.reason for f in asks)
        if not here and show not in answers:
            continue
        yes = None
        if any(r["reason"] in ("captions_beside", "captions_doubtful") for r in of_show):
            yes = "on"
        elif answers.get(show) != "belongs" and any(
            _why(r, r["root_kind"], None, now)[1] == "is_it_anime" for r in of_show
        ):
            yes = "belongs"
        official = sum(r["reason"] == "official_captions" for r in of_show)
        own = sum(f.item in items for f in asks)
        out.append(Question(show, title, year, dict(here), official, yes, answers.get(show), own))
    return tuple(out)


# --- one video ------------------------------------------------------------------------------------------------------

# Words heard in these spans of one audio stream, or None if nobody can listen.
Hear = Callable[..., "list | None"]
Tell = Callable[[captions.Decision], object]


def look(
    store: Store, path, hear: Hear | None = None, now: float | None = None, again: bool = False,
    tell: Tell | None = None,
) -> File:  # fmt: skip
    """Reads one video that waits to be read, or ``again`` one that was. Every other one is left as it is.

    ``hear(source, position, path, seen, spans)`` is only called if there is a text to compare with. ``tell`` gets
    the decision about its captions, if it comes to that."""
    path = os.path.abspath(path)
    before = _file(store, path, now)
    place = os.fsencode(path)
    row = store.db.execute("SELECT * FROM file WHERE path = ?", (place,)).fetchone()
    was_read = again and row["state"] is not None and (before.state, before.reason) == (row["state"], row["reason"])
    if before.reason != "not_read" and not was_read:
        return before
    item = choice = told = None
    try:
        seen = observe(path)
        if (seen.state[2], seen.state[3]) != (row["size"], row["changed"]):
            raise Unusable("incomplete_video", "this is not the file that was noted")
        item, state, reason = _identify(store, path, row, seen)
        choice = _last_choice(store, item)
        if state is None:
            source = store.record(path, seen, item).source
            state, reason = _judge(store, path, source, seen, hear, tell)
    except Unusable as no:
        if not os.path.lexists(path):  # it says nothing about the video if the drive goes away
            return before
        state, reason = ("waiting" if no.reason in WAITS_FOR else "held"), no.reason
    with _writing(store.db):  # if the file was noted anew in the meantime, this answer is about an old one
        if _last_choice(store, item) != choice:  # and if another sound was chosen, about that of another
            state = reason = None
        if reason in SOUND or (_last_choice(store, item) or (0, 0))[1]:
            told = said(seen.audio)
        store.db.execute(
            "UPDATE file SET item = ?, state = ?, reason = ?, sounds = ? WHERE path = ? AND size = ? AND changed = ?"
            " AND beside = ? AND show = ? AND season IS ? AND episode = ?",
            (item, state, reason, told, place, *(row[k] for k in ("size", "changed", "beside", "show", "season", "episode"))),
        )
    return _file(store, path, now)


def _last_choice(store: Store, item: int | None) -> tuple[int, bool] | None:
    """The newest choice, and whether it still stands."""
    sql = "SELECT id, id NOT IN (SELECT choice FROM choice_undone) FROM choice WHERE item = ? ORDER BY id DESC LIMIT 1"
    row = store.db.execute(sql, (item,)).fetchone()
    return row and (row[0], bool(row[1]))


def look_all(
    store: Store, hear: Hear | None = None, clock: Callable[[], float] = time.time, tried: set[str] | None = None,
    each: int | None = None, tell: Tell | None = None,
) -> Iterator[File]:  # fmt: skip
    """Looks at every video that waits to be read, and gives each as soon as it is done. It can be left at any time,
    and the next call goes on with the rest.

    What was too slow before is tried once more, after all others, because a busy drive may have been the reason. A
    video that cannot be noted for another reason is given as "failed". Nothing is kept of that, so it is tried again
    the next time, and the others go on. Two calls that share ``tried`` do not try a slow one twice.

    ``each`` is the most videos of one show. Those read before count, whatever came out. One that was too slow has its
    place already, so it is tried again only while the others of its show leave one."""
    tried = set() if tried is None else tried
    for reason in ("not_read", "too_slow"):
        noted = files(store, clock())
        open_ = ("not_read", "still_copying") if reason == "not_read" else ("not_read", "still_copying", "too_slow")
        of_show = collections.Counter(f.show for f in noted if f.path in tried or f.reason not in open_)
        for one in [f for f in noted if f.reason == reason]:
            if reason == "too_slow" and one.path in tried:
                continue
            if each is not None and of_show[one.show] >= each:
                continue
            of_show[one.show] += 1
            tried.add(one.path)
            try:
                yield look(store, one.path, hear, clock(), again=reason == "too_slow", tell=tell)
            except StoreError:
                yield replace(one, state="held", reason="failed")


def read_again(store: Store, reason: str) -> int:
    """Every video that was read with this result waits to be read once more, as after a correction in Captionarr. The
    words that were heard stay."""
    with _writing(store.db):
        return store.db.execute("UPDATE file SET state = NULL, reason = NULL WHERE reason = ?", (reason,)).rowcount


def _file(store: Store, path: str, now: float | None) -> File:
    found = next((f for f in files(store, now) if f.path == path), None)
    if found is None:
        raise StoreError("this video is not noted in a library folder")
    return found


def _identify(store: Store, path: str, row, seen) -> tuple[int | None, str | None, str | None]:
    """The item, or the question that comes first. The picture decides over the name, unless the old file is gone:
    then the video was renamed, and the item takes the new name with it."""
    db, named = store.db, (row["show"], row["season"], row["episode"])
    with _writing(db):
        title = db.execute("SELECT title FROM show WHERE id = ?", (row["show"],)).fetchone()["title"]
        sql = "SELECT id FROM item WHERE show = ? AND season IS ? AND episode = ?"
        wanted = db.execute(sql, named).fetchone()
        cut = db.execute("SELECT item FROM cut WHERE fingerprint = ?", (seen.picture.fingerprint,)).fetchone()
        if cut is None:
            if wanted is None:
                sql = "INSERT INTO item (show, season, episode, work, created) VALUES (?, ?, ?, ?, ?)"
                return db.execute(sql, (*named, title, time.time())).lastrowid, None, None
            if _twice(store, row):
                return None, "asks", "two_videos"
            return wanted["id"], None, None
        if wanted and wanted["id"] == cut["item"]:
            if _twice(store, row, seen.picture.fingerprint):
                return None, "asks", "two_videos"
            return cut["item"], None, None
        elsewhere = [p for p in map(os.fsencode, store.places(cut["item"])) if p != os.fsencode(path)]
        old = db.execute("SELECT show FROM item WHERE id = ?", (cut["item"],)).fetchone()["show"]
        if wanted or (old is not None and not all(_left(store, p) for p in elsewhere)):
            return None, "asks", "other_episode"
        if old not in (None, row["show"]):
            _take_along(store, old, row["show"])
        sql = "UPDATE item SET show = ?, season = ?, episode = ?, work = ? WHERE id = ?"
        db.execute(sql, (*named, title, cut["item"]))
        return cut["item"], None, None


def _take_along(store: Store, old: int, new: int) -> None:
    """A show that was renamed keeps its answer. The new name is that of a renamed show if nothing is known of it."""
    sql = "SELECT 1 FROM item WHERE show = ? UNION SELECT 1 FROM wanted WHERE show = ?"
    if not store.db.execute(sql, (new, new)).fetchone() and (answer := _answers(store, "show").get(old)):
        _answer(store, answer, "renamed", new, None)


def _judge(store: Store, path: str, source: int, seen, hear: Hear | None, tell: Tell | None) -> tuple[str, str]:
    chosen = sound.settle(store, source, path, seen)
    if chosen.question:
        return "skipped" if chosen.question in ("no_audio", "no_english_audio") else "asks", chosen.question
    tracks = captions.inside(path, seen.picture.start) + captions.beside(store, path)
    spans, heard = captions.windows(seen.picture.end - seen.picture.start), None
    if hear and any(t.words and not t.generated for t in tracks):
        heard = hear(source, chosen.outputs[0].positions[0], path, seen, spans)
    found = captions.judge(heard, tracks, spans)
    if tell:
        tell(found)
    return {"process": "ready", "skip": "skipped", "ask": "asks"}[found.action], found.reason
