"""Count why words of the official captions are missing from finished subtitles.

    python3 -B tools/study_missing.py PLAN.json > counts.json

PLAN.json is a list of episodes, with paths beside it or absolute ones:

    [{"show": 1, "subtitles": "finished.ass", "captions": "official-dub.ass", "first": "first.json", "second": "second.json"}]

``first`` and ``second`` are the words of the two hearings as they were stored, before anything was left out:
``[[start, end, text, confidence], ...]`` in seconds from the start of the picture. ``subtitles_styles`` and
``captions_styles`` can name the styles that are dialogue. Both files are read as in score_captions.py, so songs and sound
descriptions that are marked as such do not count, and a word is missing exactly where that tool says so.

An episode may also supply ``translation``, a translated ASS file timed to the picture, and ``translation_styles`` for its
dialogue. Among the missing words heard by neither pass, with no differing word beside them and excluding small sounds,
``translation`` reports which captions overlap translated dialogue for at least 200 ms after applying the episode shift.
Episodes without a translation are unmeasured. An overlap is timing evidence only.

Every missing word is counted by:

    heard     which hearing has this very word at that moment, unshown. So it was lost later. "neither" is no proof that it
              was not heard: the captions can word it differently, and a hearing can have a wrong word
    beside    the gap touches a word that differs. Many of these are other wordings, "I am going to" for "I'm gonna"
    where     whether no word of the caption was matched to one of ours, or some were
    gap       how many words in a row are missing. The counts are words and not gaps
    empty     nothing of ours is shown at that time
    small     a sound such as "oh" or "yeah"
    together  two people speak in the caption, or two captions are shown at once

``shifts`` has how many milliseconds our subtitles are later, for each episode, and how many places say so. With few of
them the times are not to be trusted. ``untimed`` words of a hearing are left out. Only counts are printed.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from collections import Counter
from collections.abc import Sequence
from statistics import median

if __package__ in (None, ""):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from tools import score_captions as scorer

InvalidInput = scorer.InvalidInput
FILES = ("subtitles", "captions", "first", "second")
STYLES = ("subtitles_styles", "captions_styles", "translation_styles")
KEYS = ("heard", "where", "gap", "beside", "empty", "small", "together")
AROUND = 1000  # milliseconds before and after a caption in which a heard word counts for it
OVERLAP = 200  # milliseconds that two subtitles share at least, to be shown at the same time
SMALL = frozenset("ah aah aha ahh aw eh er gah gee ha hah hey hm hmm hmph huh mhm mm mmm oh ooh oops ow ugh uh uhh um "
                  "whoa wow yeah".split())  # fmt: skip


def _heard(rows) -> tuple[list[tuple[int, str]], int]:
    """``(the middle in milliseconds, word)`` in the order of time, with the words cut up as the scorer does, and how many
    words had no time."""
    out, untimed = [], 0
    try:
        for start, end, text, _ in rows:
            if start is None or end is None:
                untimed += 1
                continue
            card = scorer.Card(0, 0, "", scorer.visible(str(text)))
            out += [(round(500 * (float(start) + float(end))), w.text) for w in scorer.read_words([card])]
    except (TypeError, ValueError, OverflowError):
        raise InvalidInput("invalid_words") from None
    return sorted(out, key=lambda w: w[0]), untimed


class _Lost:
    """The words of a hearing that the finished subtitle does not show. Each stands for one missing word."""

    def __init__(self, heard, shown: Sequence[str]):
        pairs = scorer.align([w for _, w in heard], shown)
        self.times: dict[str, list[int]] = {}
        for i, j in pairs:
            if i is not None and (j is None or heard[i][1] != shown[j]):
                self.times.setdefault(heard[i][1], []).append(heard[i][0])

    def take(self, word: str, start: int, end: int) -> bool:
        """Whether it has the word in this time. Then it is used up."""
        times = self.times.get(word, [])
        found = next((n for n, t in enumerate(times) if start - AROUND <= t <= end + AROUND), None)
        return found is not None and bool(times.pop(found) or True)


def _together(a, b, shift=0) -> bool:
    return min(a.end + shift, b.end) - max(a.start + shift, b.start) >= OVERLAP


def _gap(size: int) -> str:
    return "1" if size == 1 else "2-4" if size < 5 else "5+"


def episode(captions, subtitles, first, second) -> tuple[Counter, list[int]]:
    """How many words are missing by ``KEYS``, and how much later our subtitles are, with the number of places that say
    so. ``first`` and ``second`` are lists of ``_heard``."""
    found, shifts, _ = _episode(captions, subtitles, first, second, None)
    return found, shifts


def _episode(captions, subtitles, first, second, translation):
    ref, cand = scorer.read_words(captions), scorer.read_words(subtitles)
    pairs = scorer.align([w.text for w in ref], [w.text for w in cand])
    starts = [subtitles[cand[j].card].start - captions[ref[i].card].start for i, j in pairs
              if None not in (i, j) and ref[i].text == cand[j].text and ref[i].opens and cand[j].opens]  # fmt: skip
    shift = round(median(starts)) if starts else 0
    kept = {ref[i].card for i, j in pairs if None not in (i, j)}
    other = lambda k: 0 <= k < len(pairs) and None not in pairs[k] and ref[pairs[k][0]].text != cand[pairs[k][1]].text
    # By missing word: the length of its gap, and whether another word stands beside that. The scorer puts the gap first.
    gaps, k = {}, 0
    while k < len(pairs):
        z = k
        while z < len(pairs) and pairs[z][1] is None:
            z += 1
        gaps |= dict.fromkeys((i for i, _ in pairs[k:z]), (_gap(z - k), other(z)))
        k = max(z, k + 1)
    over = {n for a in range(len(captions)) for b in range(a + 1, min(a + 6, len(captions)))
            if _together(captions[a], captions[b]) for n in (a, b)}  # fmt: skip
    turns = Counter(w.card for w in {w.turn: w for w in ref}.values())
    lost = [_Lost(heard, [w.text for w in cand]) for heard in (first, second)]
    out, coverage = Counter(), Counter()
    overlaps: dict[int, bool] = {}
    for i in sorted(gaps):
        word, n = ref[i], ref[i].card
        has = [one.take(word.text, captions[n].start + shift, captions[n].end + shift) for one in lost]
        heard = "first" if has[0] else "second" if has[1] else "neither"
        gap, beside = gaps[i]
        small = word.text in SMALL
        out[heard, "part" if n in kept else "whole", gap, beside,
            not any(_together(captions[n], c, shift) for c in subtitles), small, n in over or turns[n] > 1] += 1  # fmt: skip
        if heard == "neither" and not beside and not small:
            if translation is None:
                coverage["unmeasured"] += 1
            else:
                if n not in overlaps:
                    overlaps[n] = any(_together(captions[n], card, shift) for card in translation)
                coverage["with_dialogue" if overlaps[n] else "without_dialogue"] += 1
    return out, [shift, len(starts)], coverage


def summed(found: Counter, *, coverage: Counter, report_translation: bool, **more) -> dict:
    by = lambda place, *names: {name: sum(n for k, n in found.items() if k[place] == name) for name in names}
    yes = {key: sum(n for k, n in found.items() if k[place]) for place, key in enumerate(KEYS) if place > 2}
    result = {
        **more,
        "missing": found.total(),
        "heard": by(0, "first", "second", "neither"),
        "where": by(1, "whole", "part"),
        "gaps": by(2, "1", "2-4", "5+"),
        **yes,
        "kinds": [dict(zip(KEYS, k, strict=True)) | {"words": n} for k, n in found.most_common()],
    }
    if report_translation:
        result["translation"] = {
            "episodes": coverage["episodes"],
            "with_dialogue": coverage["with_dialogue"],
            "without_dialogue": coverage["without_dialogue"],
            "unmeasured": coverage["unmeasured"],
        }
    return result


def load(path) -> list[dict]:
    try:
        plan = json.loads(pathlib.Path(path).read_text("utf-8"))
    except (OSError, ValueError):
        raise InvalidInput("invalid_plan") from None
    if not isinstance(plan, list) or not plan:
        raise InvalidInput("invalid_plan")
    for one in plan:
        if not isinstance(one, dict) or not set(one) <= {"show", "translation", *FILES, *STYLES} or type(one.get("show")) is not int or not all(isinstance(one.get(k), str) for k in FILES):
            raise InvalidInput("invalid_plan")
        if ("translation" in one and not isinstance(one["translation"], str)) or ("translation_styles" in one and "translation" not in one):
            raise InvalidInput("invalid_plan")
        if not all(isinstance(one[k], list) and all(isinstance(s, str) for s in one[k]) for k in STYLES if k in one):
            raise InvalidInput("invalid_plan")
    return plan


def study(plan: Sequence[dict], place: pathlib.Path) -> dict:
    shows: dict[int, dict] = {}
    report_translation = any("translation" in one for one in plan)
    for one in plan:
        paths = (*FILES, "translation") if "translation" in one else FILES
        try:
            files = {k: (place / one[k]).read_bytes() for k in paths}
            hearings = [json.loads(files[k]) for k in FILES[2:]]
        except (OSError, ValueError):
            raise InvalidInput("unreadable_file") from None
        cards = {k: scorer.read_cards(files[k], one.get(f"{k}_styles"))[0] for k in FILES[:2]}
        (first, gone), (second, more) = map(_heard, hearings)
        translated = scorer.read_cards(files["translation"], one.get("translation_styles"))[0] if "translation" in files else None
        found, shift, coverage = _episode(cards["captions"], cards["subtitles"], first, second, translated)
        have = shows.setdefault(one["show"], {"found": Counter(), "words": 0, "untimed": 0, "shifts": [], "coverage": Counter()})
        have["coverage"].update(coverage)
        have["coverage"]["episodes"] += translated is not None
        have["found"] += found
        have["words"] += len(scorer.read_words(cards["captions"]))
        have["untimed"] += gone + more
        have["shifts"].append(shift)
    ordered = [shows[n] for n in sorted(shows)]
    total = {"found": sum((x["found"] for x in ordered), Counter()), "words": sum(x["words"] for x in ordered),
             "untimed": sum(x["untimed"] for x in ordered), "shifts": [s for x in ordered for s in x["shifts"]]}  # fmt: skip
    total["coverage"] = sum((x["coverage"] for x in ordered), Counter())
    return {
        "shows": {str(n): summed(**shows[n], report_translation=report_translation) for n in sorted(shows)},
        "total": summed(**total, report_translation=report_translation),
    }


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
