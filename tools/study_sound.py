"""Count how often the sound itself tells which of two words that sound alike was said.

    python3 -B tools/study_sound.py PLAN.json MODEL_FOLDER > counts.json

MODEL_FOLDER is that of wav2vec2-base-960h, which already places the start of each word. PLAN.json is a list of
episodes, with paths beside it or absolute ones:

    [{"show": 1, "subtitles": "finished.ass", "captions": "official-dub.ass", "translation": "lines.json",
      "names": "sent.json", "sound": "sound.wav"}]

``translation`` is ``[[start, end, text], ...]`` in seconds, as the repair gets it, and ``names`` the list that the second
hearing was given. ``sound`` has 16,000 samples a second, one channel, 16 bits. ``captions_styles`` can name the styles
that are dialogue in the captions.

A place is a word of a finished subtitle that sounds like one of the translation of that moment, or like a sent name. The
model says how likely the line is with each of the two. The captions are read only to judge that. Only counts are printed.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import wave
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

if __package__ in (None, ""):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from captionarr import align, alike
from tools import score_captions as scorer

InvalidInput = scorer.InvalidInput
FILES = ("subtitles", "captions", "translation", "names", "sound")
SOURCES = ("translation", "names")
LIMITS = (0, 1, 2, 3, 5, 8)  # how much likelier the other word has to be, as a natural logarithm
AROUND = 0.2  # seconds of sound on each side of a subtitle
TRUTHS = {"other": "fixed", "heard": "broken", "neither": "neither"}


@dataclass(frozen=True)
class Place:
    source: str
    start: float
    end: float
    text: str = field(repr=False)
    other: str = field(repr=False)
    truth: str


def letters(text: str) -> list[int]:
    """The letters as the model has them, with a space between two words."""
    out: list[int] = []
    for word in text.split():
        if one := align.spelled(word):
            out += [1, *one] if out else one
    return out


def total(numpy, chances, said: Sequence[int]) -> float:
    """The logarithm of how likely the letters are, over every way to say them."""
    states = numpy.zeros(2 * len(said) + 1, dtype=numpy.int64)
    states[1::2] = said
    of = chances[:, states]
    leap = numpy.zeros(len(states), dtype=bool)
    leap[3::2] = states[3::2] != states[1:-2:2]
    best = numpy.full(len(states), -numpy.inf)
    best[:2] = of[0, :2]
    for n in range(1, len(chances)):
        ways = best.copy()
        ways[1:] = numpy.logaddexp(ways[1:], best[:-1])
        ways[2:] = numpy.where(leap[2:], numpy.logaddexp(ways[2:], best[:-2]), ways[2:])
        best = ways + of[n]
    return float(numpy.logaddexp(best[-1], best[-2]))


def _named(word: str, parts: dict[str, str]) -> str | None:
    """The part of a sent name that sounds like this word."""
    key = alike._key(word)
    if key in parts or not alike._telling(key):
        return None
    near = max(((alike._likeness(key, p), p) for p in parts if not alike._same_stem(key, p)), default=(0.0, ""))
    return parts[near[1]] if near[0] >= alike.ALIKE else None


def places(cards, translation, names, truth) -> list[Place]:
    words = scorer.read_words(cards)
    said = {j: truth[i].text for i, j in scorer.align([w.text for w in truth], [w.text for w in words]) if None not in (i, j)}
    parts = {alike._key(w): alike._bare(w) for name in names for w in alike._WORD.findall(name)}
    parts = {k: w for k, w in parts.items() if w[0].isupper() and alike._telling(k) and k not in alike.TITLES}
    out = []
    for n, card in enumerate(cards):
        text, start, end = " ".join(card.lines), card.start / 1000, card.end / 1000
        meant = " ".join(t for a, b, t in translation if b > start and a < end)
        instead = {heard: ("translation", other) for heard, other in alike.pairs(text, meant)}
        mine = [j for j, w in enumerate(words) if w.card == n]
        for found in alike._WORD.finditer(text):
            word = found[0]
            source, other = instead.pop(word, None) or ("names", _named(word, parts))
            if not other:
                continue
            here = [j for j in mine if alike._key(words[j].raw) == alike._key(word)]
            before = sum(alike._key(w) == alike._key(word) for w in alike._WORD.findall(text[: found.start()]))
            if before >= len(here):
                continue
            was = alike._key(said.get(here[before], ""))
            result = "other" if was == alike._key(other) else "heard" if was == alike._key(word) else "neither"
            changed = text[: found.start()] + alike._bare(other) + word[len(alike._bare(word)) :] + text[found.end() :]
            out.append(Place(source, start, end, text, changed, result))
    return out


def count(found) -> dict:
    """``found`` are ``(source, truth, how much likelier the other word is)``."""
    out = {}
    for source in (*SOURCES, "all"):
        own = [(t, d) for s, t, d in found if source in (s, "all")]
        taken = {str(limit): Counter(t for t, d in own if d > limit) for limit in LIMITS}
        taken = {"always": Counter(t for t, _ in own)} | taken
        out[source] = {
            "places": {t: taken["always"][t] for t in TRUTHS},
            "taken": {limit: {name: c[t] for t, name in TRUTHS.items()} for limit, c in taken.items()},
        }
    return out


def ears(folder):
    """Says how likely each of some texts is in a part of the sound."""
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"
    import numpy
    import onnxruntime

    model = pathlib.Path(folder) / "model.onnx"
    if not model.is_file():
        raise InvalidInput("no_model")
    aligner = align.Aligner(onnxruntime.InferenceSession(str(model), providers=["CPUExecutionProvider"]), numpy)

    def score(sound: bytes, start: float, end: float, texts) -> list[float]:
        samples = numpy.frombuffer(sound, "<i2").astype("float32") / 32768
        part = samples[max(0, round((start - AROUND) * align.RATE)) : round((end + AROUND) * align.RATE)]
        if len(part) < align.RATE // 20:
            return [0.0] * len(texts)
        chances = aligner._chances(part)
        return [total(numpy, chances, letters(text)) for text in texts]

    return score


def load(path):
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


def episode(place, one) -> tuple[list[Place], bytes]:
    try:
        now, captions = ((place / one[k]).read_bytes() for k in FILES[:2])
        lines, names = (json.loads((place / one[k]).read_text("utf-8")) for k in FILES[2:4])
        with wave.open(str(place / one["sound"])) as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, align.RATE):
                raise InvalidInput("invalid_sound")
            sound = w.readframes(w.getnframes())
    except (OSError, ValueError, EOFError, wave.Error) as error:
        raise error if isinstance(error, InvalidInput) else InvalidInput("unreadable_file") from None
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise InvalidInput("invalid_names")
    try:
        lines = [(float(a), float(b), str(text)) for a, b, text in lines]
    except (TypeError, ValueError):
        raise InvalidInput("invalid_translation") from None
    cards = scorer.read_cards(now, one.get("subtitles_styles"))[0]
    truth = scorer.read_words(scorer.read_cards(captions, one.get("captions_styles"))[0])
    return places(cards, lines, names, truth), sound


def study(plan, place, score) -> dict:
    shows: dict[int, list] = {}
    for one in plan:
        found, sound = episode(place, one)
        for p in found:
            heard, other = score(sound, p.start, p.end, (p.text, p.other))
            shows.setdefault(one["show"], []).append((p.source, p.truth, other - heard))
        shows.setdefault(one["show"], [])
    return {"shows": {str(n): count(shows[n]) for n in sorted(shows)}, "total": count([x for f in shows.values() for x in f])}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plan")
    parser.add_argument("model")
    args = parser.parse_args(argv)
    try:
        said = study(load(args.plan), pathlib.Path(args.plan).resolve().parent, ears(args.model))
    except InvalidInput as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(said, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
