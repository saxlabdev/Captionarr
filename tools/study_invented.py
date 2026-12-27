"""Does ``render.invented`` leave out what nobody said, and keep what somebody did? Hears nothing and changes nothing.

    python3 -B tools/study_invented.py MANIFEST.json

MANIFEST lists episodes that were heard before, each with its official captions of the same dub as ASS:

    [{"show": 1, "state": "FOLDER", "transcript": 12, "reference": "captions.ass", "styles": null}]

``state`` is a state folder and ``transcript`` a number in it. A stock phrase counts as said if the captions have the
same words within two seconds of it. The shows with odd numbers choose the shortest distance that meets the limits, and
those with even numbers have to confirm it. The limits were fixed before any episode was looked at. It prints counts.
"""

from __future__ import annotations

import argparse
import collections
import contextlib
import json
import pathlib
import sqlite3
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from captionarr import recognition, render  # noqa: E402
from captionarr.store import Store, StoreError  # noqa: E402
from tools.score_captions import Card, InvalidInput, read_cards, read_words  # noqa: E402

DISTANCES = (2.0, 5.0, 10.0, 15.0)  # seconds without any other word
NEAR = 2.0
LEAST = 20  # phrases left out in each half. Fewer decide nothing
WRONG = 0.05  # of those left out may be in the captions


def _words(state, transcript):
    """From a copy, because opening an older library would change it."""
    with tempfile.TemporaryDirectory() as folder:
        where = f"{pathlib.Path(state, 'state.db').resolve().as_uri()}?mode=ro"
        with (contextlib.closing(sqlite3.connect(where, uri=True)) as old,
              contextlib.closing(sqlite3.connect(pathlib.Path(folder, "state.db"))) as new):  # fmt: skip
            old.backup(new)
        with Store(folder) as store:
            return recognition.words_of(store, transcript)


def _said(words, part, cards, spoken) -> bool:
    """Whether the captions have these words, in order and together, around this moment."""
    start, end = (words[part[0]].start - NEAR) * 1000, (max(words[n].end for n in part) + NEAR) * 1000
    want = [w.text for w in read_words([Card(0, 1, "", (" ".join(words[n].text for n in part),))])]
    there = [w.text for w in spoken if cards[w.card].start < end and cards[w.card].end > start]
    return any(there[i : i + len(want)] == want for i in range(len(there) - len(want) + 1))


def episode(words, reference: bytes, styles=None) -> dict[float, collections.Counter]:
    cards, _ = read_cards(reference, styles)
    if not cards:
        raise InvalidInput("no_captions")
    spoken, out = read_words(cards), {}
    for distance in DISTANCES:
        gone = render.invented(words, distance)
        parts = [part for part in render.phrases(words) if gone.issuperset(part)]
        said = sum(_said(words, part, cards, spoken) for part in parts)
        out[distance] = collections.Counter(left_out=len(parts), said=said)
    return out


def meets(count) -> bool:
    return count["left_out"] >= LEAST and count["said"] <= WRONG * count["left_out"]


def verdict(halves) -> tuple[float | None, bool]:
    """The distance that the first half chose, and whether the second one confirms it."""
    chosen = next((d for d in DISTANCES if meets(halves[1][d])), None)
    return chosen, chosen is not None and meets(halves[0][chosen])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest")
    args = parser.parse_args(argv)
    halves = {half: {d: collections.Counter() for d in DISTANCES} for half in (1, 0)}
    shows, failed = {1: set(), 0: set()}, collections.Counter()
    for one in json.loads(pathlib.Path(args.manifest).read_text("utf-8")):
        try:
            words = _words(one["state"], one["transcript"])
            found = episode(words, pathlib.Path(one["reference"]).read_bytes(), one.get("styles"))
        except (InvalidInput, StoreError, OSError, sqlite3.Error) as error:  # the message could hold a path
            failed[str(error) if isinstance(error, InvalidInput) else type(error).__name__] += 1
            continue
        half = one["show"] % 2
        shows[half].add(one["show"])
        for distance, count in found.items():
            halves[half][distance].update(count, episodes=1)
    for half, name in ((1, "choose"), (0, "confirm")):
        print(f"{name}: {len(shows[half])} shows, {halves[half][DISTANCES[0]]['episodes']} episodes")
        for distance, count in halves[half].items():
            print(f"  {distance:4.0f} s: {count['left_out']} phrases left out, {count['said']} of them in the captions"
                  f"{', meets the limits' if meets(count) else ''}")  # fmt: skip
    for reason, n in failed.most_common():
        print(f"not used: {n}, {reason}")
    chosen, confirmed = verdict(halves)
    print("no distance passes" if chosen is None else f"{chosen:.0f} s was chosen and is "
          f"{'confirmed' if confirmed else 'not confirmed'}")  # fmt: skip
    return 0 if confirmed else 1


if __name__ == "__main__":
    raise SystemExit(main())
