"""Count why words of the official captions are missing from finished subtitles.

    python3 -B tools/study_missing.py PLAN.json > counts.json

PLAN.json is a list of episodes, with paths beside it or absolute ones:

    [{"show": 1, "subtitles": "finished.ass", "captions": "official-dub.ass", "first": "first.json", "second": "second.json"}]

``first`` and ``second`` are the words of the two hearings as they were stored, before anything was left out:
``[[start, end, text, confidence], ...]`` in seconds from the start of the picture. ``subtitles_styles`` and
``captions_styles`` can name the styles that are dialogue. Both files are read as in score_captions.py, so songs and sound
descriptions that are marked as such do not count, and a word is missing exactly where that tool says so.

For every missing word it asks: did a hearing have it at that moment, and was it lost later? Is the whole caption gone or a
part of it? Was nothing shown at that time? Is it a small word like "oh"? Do two people speak in the caption, or two
captions at once? Only counts are printed.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from bisect import bisect_left
from collections import Counter
from collections.abc import Sequence
from statistics import median

if __package__ in (None, ""):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from tools import score_captions as scorer

InvalidInput = scorer.InvalidInput
FILES = ("subtitles", "captions", "first", "second")
AROUND = 1000  # milliseconds before and after a caption in which a heard word counts for it
SMALL = frozenset("ah aah aha ahh aw eh er gah gee ha hah hey hm hmm hmph huh mhm mm mmm oh ooh oops ow ugh uh uhh um "
                  "well whoa wow yeah yep yes no okay ok so".split())  # fmt: skip


def _heard(rows) -> list[tuple[int, str]]:
    """``(the middle in milliseconds, word)`` in the order of time, with the words cut up as the scorer does."""
    out = []
    try:
        for start, end, text, _ in rows:
            card = scorer.Card(0, 0, "", scorer.visible(str(text)))
            out += [(round(500 * (float(start) + float(end))), w.text) for w in scorer.read_words([card])]
    except (TypeError, ValueError):
        raise InvalidInput("invalid_words") from None
    return sorted(out)


def _spare(heard, shown: Counter, start: int, end: int) -> Counter:
    """The words of a hearing in this time that the finished subtitle does not show there."""
    there = Counter(w for _, w in heard[bisect_left(heard, (start - AROUND, "")) : bisect_left(heard, (end + AROUND, ""))])
    return there - shown


def _gap(size: int) -> str:
    return "1" if size == 1 else "2-4" if size < 5 else "5+"


def episode(captions, subtitles, first, second) -> tuple[int, Counter]:
    """The words of the captions, and how many are missing by ``(heard, where, gap, empty, small, together)``."""
    ref, cand = scorer.read_words(captions), scorer.read_words(subtitles)
    pairs = scorer.align([w.text for w in ref], [w.text for w in cand])
    starts = [subtitles[cand[j].card].start - captions[ref[i].card].start for i, j in pairs
              if None not in (i, j) and ref[i].text == cand[j].text and ref[i].opens and cand[j].opens]  # fmt: skip
    shift = round(median(starts)) if starts else 0
    missing = [i for i, j in pairs if j is None]
    kept = {ref[i].card for i, j in pairs if None not in (i, j)}
    size, run = {}, []
    for i, j in [*pairs, (0, 0)]:  # an extra word of ours does not end a gap
        if i is not None and j is None:
            run.append(i)
        elif i is not None:
            size |= dict.fromkeys(run, len(run))
            run = []
    latest, over = -1, set()  # captions that are shown together
    for n, card in enumerate(captions):
        if n and card.start < captions[latest].end:
            over |= {n, latest}
        if latest < 0 or card.end > captions[latest].end:
            latest = n
    turns = Counter(w.card for w in {w.turn: w for w in ref}.values())
    spare, out = {}, Counter()
    for i in missing:
        word, n = ref[i], ref[i].card
        start, end = captions[n].start + shift, captions[n].end + shift
        if n not in spare:
            shown = Counter(w.text for w in cand if subtitles[w.card].start < end + AROUND
                            and subtitles[w.card].end > start - AROUND)  # fmt: skip
            spare[n] = [_spare(heard, shown, start, end) for heard in (first, second)]
        which = next((k for k, words in enumerate(spare[n]) if words[word.text]), 2)
        if which < 2:
            spare[n][which][word.text] -= 1
        empty = not any(c.start < end and c.end > start for c in subtitles)
        out[("first", "second", "neither")[which], "part" if n in kept else "whole", _gap(size[i]), empty,
            word.text in SMALL, n in over or turns[n] > 1] += 1  # fmt: skip
    return len(ref), out


def summed(words: int, found: Counter) -> dict:
    by = lambda place, *names: {name: sum(n for k, n in found.items() if k[place] == name) for name in names}
    yes = lambda place: sum(n for k, n in found.items() if k[place])
    keys = ("heard", "where", "gap", "empty", "small", "together")
    return {
        "words": words,
        "missing": found.total(),
        "heard": by(0, "first", "second", "neither"),
        "where": by(1, "whole", "part"),
        "gaps": by(2, "1", "2-4", "5+"),
        "empty": yes(3),
        "small": yes(4),
        "together": yes(5),
        "kinds": [dict(zip(keys, k, strict=True)) | {"words": n} for k, n in found.most_common()],
    }


def load(path) -> list[dict]:
    try:
        plan = json.loads(pathlib.Path(path).read_text("utf-8"))
    except (OSError, ValueError):
        raise InvalidInput("invalid_plan") from None
    if not isinstance(plan, list) or not plan:
        raise InvalidInput("invalid_plan")
    for one in plan:
        if not isinstance(one, dict) or type(one.get("show")) is not int or not all(isinstance(one.get(k), str) for k in FILES):
            raise InvalidInput("invalid_plan")
    return plan


def study(plan: Sequence[dict], place: pathlib.Path) -> dict:
    shows: dict[int, tuple[int, Counter]] = {}
    for one in plan:
        try:
            ours, theirs = ((place / one[k]).read_bytes() for k in FILES[:2])
            first, second = (json.loads((place / one[k]).read_text("utf-8")) for k in FILES[2:])
        except (OSError, ValueError):
            raise InvalidInput("unreadable_file") from None
        cards = [scorer.read_cards(data, one.get(f"{name}_styles"))[0] for name, data in (("captions", theirs), ("subtitles", ours))]
        words, found = episode(*cards, _heard(first), _heard(second))
        before = shows.get(one["show"], (0, Counter()))
        shows[one["show"]] = before[0] + words, before[1] + found
    all_words, all_found = sum(w for w, _ in shows.values()), sum((f for _, f in shows.values()), Counter())
    return {"shows": {str(n): summed(*shows[n]) for n in sorted(shows)}, "total": summed(all_words, all_found)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plan")
    args = parser.parse_args(argv)
    try:
        said = study(load(args.plan), pathlib.Path(args.plan).resolve().parent)
    except InvalidInput as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(said, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
