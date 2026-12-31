"""Fills an empty folder with a made-up library, through the same functions that a real one goes through.

Every title, name and line here is invented. It shows each state that the web interface has to tell apart, a title that
looks like a page, an episode that nobody named yet, and what Captionarr asks about the videos of a library.
"""

from __future__ import annotations

import math
import os
import pathlib
import struct
import zlib
from functools import cache

from . import artwork, exports, folders, jobs, library, lookup, planner, publish, recognition, repair, views
from .observe import Audio, Observation, Stream
from .recognition import Word
from .repair import Candidate, Doubt
from .sharing import Share
from .store import Store, StoreError

WORKER = "made-up"
LEASE = 10 * 365 * 86400.0  # work that is shown as going on may not end by itself
SAID = "Tell Orange that the harbor is closed. Nobody leaves before morning."
SHOW, OTHER = "The Lanterns of Sable Harbor", "Clockwork <b>Orchard</b> & Sons"
EPISODES = (  # title, season, episode, and what happened to it
    (SHOW, 1, "1", "done"),
    (SHOW, 1, "2", "doubt"),
    (SHOW, 1, "3", "held"),
    (SHOW, 1, "4", "working"),
    (SHOW, 1, "5", "queued"),
    (OTHER, None, "Film", "paused"),
    (None, None, None, "new"),
)

SHARES = (  # nobody is behind these names, and nothing is ever sent
    Share("Made-up Speech", "speech", "speech.example", "The sound of the dub, cut into pieces."),
    Share("Made-up Catalogue", "character names", "names.example", "A name that is in doubt, and the public number of the show."),
    Share("Made-up Repair", "repair of misheard lines", "repair.example", "The lines that were heard."),
)


VIDEOS = (*(f"{SHOW}/{SHOW} - S01E0{n}.mkv" for n in range(1, 6)), f"{SHOW}/A <b>Door</b>.mkv",
          "Paper Boats (2019)/Paper Boats (2019).mkv", "Glass Tide (2021)/Glass Tide (2021).mkv")  # fmt: skip

FOUND = ("Orin Vale", "Mira Voss", "The <b>Lamplighter</b>", "Tamsin Reed", "Quillon")

TITLES = ("Studio <b>A</b>", "Studio B")


def _seen(n: int) -> Observation:
    """What :func:`captionarr.observe.observe` would say of a video with one English dub."""
    return Observation(
        Stream(f"made-up picture {n}", 0.0, 1440.0, (1_440_000,)),
        (Audio(f"made-up dub {n}", 0.0, 1440.0, (1_440_000,), 0, "eng", 2),),
    )


def _heard(store, source, slow: bool) -> int:
    words = [Word(" " + text, 60 + n * 0.5, 60.4 + n * 0.5, 0.9, None) for n, text in enumerate(SAID.split())]
    if slow:  # the last word takes far too long
        words[-1] = Word(words[-1].text, words[-1].start, words[-1].start + 9, 0.4, None)
    asked = recognition.Request("made-up 1", "made-up", "1", "en", "", {}, {})
    return recognition.finish(store, recognition.begin(store, source, 0, asked), words)


def _episode(store, folder, n, title, season, episode, fate):
    video = folder / f"{n}.mkv"  # there is no such file, and nothing reads it
    item = store.add_item(title, season, episode)
    source = store.record(video, _seen(n), item).source
    recording = store.recordings(source)[0]
    if fate == "new":
        return

    def job(action, transcript="new", correction="-"):
        stages = planner.Stages("made-up", str(transcript), correction, "-")
        wanted = exports.revision(store, video, 0, stages)
        return jobs.enqueue(store, item=item, recording=recording, action=action, desired_revision=wanted)["id"]

    def claim():
        got = jobs.claim(store, worker=WORKER, lease=LEASE)
        return {"job_id": got["id"], "worker": WORKER, "attempt": got["attempt"]}

    speech = job("speech")
    if fate == "queued":
        return
    if fate == "paused":
        jobs.pause(store, job_id=speech)
        return
    claimed = claim()
    if fate == "working":
        return
    jobs.complete(store, **claimed)
    transcript, decisions = _heard(store, source, fate == "doubt"), []
    if fate == "doubt":
        doubt = Doubt(1, 1, "a known mishearing", (Candidate("Orrin", "glossary"),))
        decisions = repair.settle(store, transcript, [doubt], None)
    job("subtitle", transcript, ",".join(map(str, decisions)) or "as-heard")
    claimed = claim()
    if fate == "held":
        jobs.fail(store, reason="unverified_delivery", **claimed)
        return
    destination = str(folder / f"{n}.en.dub.ass")
    jobs.request_publication(store, destination=destination, **claimed)
    publish.publish(store, job=claimed["job_id"], worker=WORKER, attempt=claimed["attempt"], destination=destination,
                    data=b"made up\n")  # fmt: skip
    jobs.complete(store, **claimed)


def _asked(store, folder) -> None:
    """A library folder with empty files. What reading them would find is noted here, because there is nothing to read."""
    media = folder / "media"
    for name in VIDEOS:
        (media / name).parent.mkdir(parents=True, exist_ok=True)
        (media / name).touch()
    (media / SHOW / "tvshow.nfo").write_text("<tvshow><genre>Anime</genre></tvshow>", encoding="utf-8")
    (media / VIDEOS[-1]).with_suffix(".nfo").write_text("<movie><genre>Anime</genre></movie>", encoding="utf-8")
    library.add(store, media, "mixed")
    library.sweep(store, now=0)
    for n in range(1, 6):
        found = ("asks", "captions_doubtful") if n == 5 else ("ready", "no_captions")
        sql = "UPDATE file SET item = ?, state = ?, reason = ? WHERE episode = ?"
        store.db.execute(sql, (n, *found, str(n)))
    path = media / VIDEOS[-1]  # with two dubs, or two mixes of one
    dubs = tuple(Audio(f"made-up dub {k}", 0.0, 1440.0, (1_440_000,), k, "eng", 2, title) for k, title in enumerate(TITLES))
    item = store.add_item("Glass Tide", None, "Film")
    store.record(path, Observation(Stream("made-up film", 0.0, 1440.0, (1_440_000,)), dubs), item)
    sql = "UPDATE file SET item = ?, state = 'asks', reason = 'performance_unknown', sounds = ? WHERE path = ?"
    store.db.execute(sql, (item, library.said(dubs), os.fsencode(path)))


def _named(store) -> None:
    """What a lookup of names would have found. Nobody was asked."""
    (show,) = store.db.execute("SELECT id FROM show WHERE title = ?", (SHOW,)).fetchone()
    found = [(lookup.WIKIDATA, "Q0", name) for name in FOUND[:3]] + [(lookup.ANN, "0", name) for name in FOUND[1:]]
    sql = "INSERT INTO show_name (show, service, entry, text, created) VALUES (?, ?, ?, ?, 0)"
    store.db.executemany(sql, [(show, *one) for one in found])


def _together(store) -> None:
    """Episodes with a file belong to its show, as after a real reading."""
    store.db.execute("UPDATE item SET show = (SELECT f.show FROM file f WHERE f.item = item.id)")


@cache
def picture(number: int, width: int, height: int) -> artwork.Picture:
    """A moon over the sea, in other colours for every number. It is drawn here, so no real poster is needed."""
    top, low = (((18, 22, 58), (196, 92, 88)), ((10, 44, 52), (222, 164, 96)), ((44, 18, 60), (92, 128, 190)))[number % 3]
    middle, at, size = width * (0.3 + 0.2 * (number % 3)), height * 0.28, height * 0.09
    rows = bytearray()
    for y in range(height):
        share = min(1.0, y / (height * 0.62))
        sky = [round(a + (b - a) * share) for a, b in zip(top, low, strict=True)]
        rows.append(0)  # no filter
        for x in range(width):
            wave = sum(y > height * (0.62 + 0.12 * n) + height * 0.02 * math.sin(x / width * 9 + 2 * n + number) for n in range(3))
            if wave:
                rows += bytes(c // (1 + 2 * wave) for c in sky)
            else:
                rows += bytes((246, 236, 214)) if math.hypot(x - middle, y - at) < size else bytes(sky)

    def part(name: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    head = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + part(b"IHDR", head) + part(b"IDAT", zlib.compress(bytes(rows))) + part(b"IEND", b"")
    return artwork.Picture(f"made-up-{number}", "image/png", data)


class Gallery:
    """Pictures for the made-up shows, in the place of :class:`captionarr.artwork.Gallery`. It asks nobody."""

    def __init__(self, folder):
        self.folder = folder

    def look(self) -> artwork.Artwork:
        shows = views.ask(self.folder, artwork.wanted)
        found = (artwork.Pictures(s.show, *[f"made-up-{s.show}"] * 2) for s in shows)
        return artwork.Artwork(False, tuple(found), ())

    def picture(self, show: int, kind: str) -> artwork.Picture | None:
        if all(s.show != show for s in views.ask(self.folder, artwork.wanted)):
            return None
        return picture(show, *((200, 300) if kind == "poster" else (480, 270)))


def _offered(store, folder) -> None:
    """Folders that a page can add to the library."""
    for name in ("Anime", "Films"):
        (folder / "more" / name).mkdir(parents=True)
    folders.offer(store, [folder / "more"])


def fill(folder) -> None:
    folder = pathlib.Path(folder).resolve()
    if any(folder.iterdir()):
        raise StoreError("made-up data goes into an empty folder only")
    with Store(folder) as store:
        for n, one in enumerate(EPISODES, 1):
            _episode(store, folder, n, *one)
        _asked(store, folder)
        _together(store)
        _offered(store, folder)
        _named(store)
