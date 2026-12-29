"""Count which proper terms are said in episodes, of which kind they are, and how many of them a list of names covers.

    python3 tools/study_terms.py PLAN.json [--unsorted NEW_PRIVATE.json] [--reference-style NAME] > counts.json

The plan is one list of shows, with paths beside it or absolute ones. ``sent`` is optional, and the first list is the
one that the others are compared with:

    [{"titles": "titles.json",
      "episodes": [{"input": DIR, "withheld": DIR, "sent": {"now": "a.json", "with-anilist": "b.json"}}]}]

An episode can name the styles of its captions: ``"styles": [NAME]``. ``titles.json`` has the titles of pages by kind: ``{"character": [...], "place": [...], "group": [...], "title": [...],
"phrase": [...]}``. A file under ``sent`` is the list of names that one episode was given, cut to the room it has.

It reads the hidden captions, so its answers may judge a list and never make one. Only counts are printed. The file of
``--unsorted`` has the capitalised words of each show that no kind knows, so that somebody can sort them. It is private.
"""

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

if __package__:
    from . import score_captions as scorer
    from .study_names import SMALL_PARTS, make_terms, small_words, words_of
else:
    import score_captions as scorer
    from study_names import SMALL_PARTS, make_terms, small_words, words_of

InvalidInput = scorer.InvalidInput
KINDS = ("character", "place", "group", "title", "phrase")  # a term of two kinds counts as the first of them
UNSORTED = "unsorted"


@dataclass(frozen=True)
class Said:
    places: list  # (kind, term) for every place in the captions where one is said
    words: frozenset  # that are part of a name there, and no ordinary ones


def kinds_of(titles, small):
    """``{spelling: kind}``, and how many spellings are of more than one kind."""
    if not isinstance(titles, dict) or not titles.keys() <= set(KINDS):
        raise InvalidInput("invalid_titles")
    if not all(isinstance(v, list) and all(isinstance(t, str) for t in v) for v in titles.values()):
        raise InvalidInput("invalid_titles")
    spellings, twice = {}, set()
    for kind in KINDS:
        for key in make_terms(titles.get(kind, []), small)[0]:
            if spellings.setdefault(key, kind) != kind:
                twice.add(key)
    return spellings, len(twice)


def said(words, spellings):
    """Every proper term of the captions: those of the lists, and else words with a capital inside a sentence."""
    found = scorer.find_names(words, {key: key for key in spellings})
    listed = {i + k for i, size, _ in found for k in range(size)}
    places, last = [(i, spellings[term], term) for i, _, term in found], None
    for i, word in enumerate(words):
        # A dash begins what another person says, also where the line before has no full stop.
        opens = word.opens or (i > 0 and words[i - 1].card == word.card and words[i - 1].turn != word.turn)
        if i in listed or opens or not word.raw[0].isupper() or word.text.split("'")[0] == "i":
            continue
        term = scorer.bare([word])
        joined = last == i - 1 and not words[last].mark and words[last].card == word.card
        if joined:  # two such words side by side are one name
            at, kind, before = places.pop()
            places.append((at, kind, f"{before} {term}"))
        else:
            places.append((i, UNSORTED, term))
        last = i
    small = small_words(words)
    own = {scorer.bare([words[i]]) for i in listed}
    own |= {t for w in words if w.raw[0].isupper() and (t := scorer.bare([w])).casefold() not in small}
    return Said([(kind, term) for _, kind, term in sorted(places)], frozenset(own - _small()))


def _small():
    return {form for part in SMALL_PARTS for form in (part, part.capitalize())}


def _words(text):
    return {scorer.bare([w]) for w in words_of([text])} - _small()


def _unsaid(name, words):
    return not _words(name) & words


def count(episodes, arms):
    """One show. ``episodes`` are ``{id: Said}``, and ``arms`` are ``{list: {id: names that were sent}}``."""
    if any(sent.keys() != episodes.keys() for sent in arms.values()):
        raise InvalidInput("list_missing")
    every = [(e, n, kind, term) for e, one in episodes.items() for n, (kind, term) in enumerate(one.places)]
    out = {"kinds": {k: _count(p for p in every if p[2] == k) for k in (*KINDS, UNSORTED)}, "arms": {}}
    first = None
    for arm, sent in arms.items():
        names = {e: [_words(name) for name in texts] for e, texts in sent.items()}
        # One name has to have all words of what is said. Words of two names do not make a third.
        covered = {p for p in every if (want := _words(p[3])) and any(want <= name for name in names[p[0]])}
        unsaid = {(e, name) for e, texts in sent.items() for name in texts if _unsaid(name, episodes[e].words)}
        row = {
            "sent": sum(map(len, sent.values())),
            "unsaid": len(unsaid),
            "covered": {k: _count(p for p in covered if p[2] == k) for k in (*KINDS, UNSORTED)},
        }
        if first:
            row["new"] = _count(covered - first[0]) | {"unsaid": len(unsaid - first[1])}
            row["lost"] = _count(first[0] - covered)
        first = first or (covered, unsaid)
        out["arms"][arm] = row
    return out


def _count(places):
    places = list(places)
    return {"terms": len({p[3] for p in places}), "places": len(places)}


def total(shows):
    """The sum of counts of the same form. The same name in two shows is two terms."""
    if isinstance(shows[0], dict):
        if any(show.keys() != shows[0].keys() for show in shows):
            raise InvalidInput("lists_differ")
        return {k: total([show[k] for show in shows]) for k in shows[0]}
    return sum(shows)


def reference(place, episode, styles):
    given = SimpleNamespace(input=place / episode["input"], withheld=place / episode["withheld"])
    return scorer.read_words(scorer.read_cards(scorer.episode(given)[0], episode.get("styles", styles))[0])


def study(plan, place, styles):
    counts, unsorted = [], []
    for show in plan:
        captions = {str(n): reference(place, one, styles) for n, one in enumerate(show["episodes"])}
        small = set().union(*map(small_words, captions.values()))
        spellings, twice = kinds_of(scorer.load(place / show["titles"]), small)
        episodes = {e: said(words, spellings) for e, words in captions.items()}
        arms = {}
        for n, one in enumerate(show["episodes"]):
            for arm, path in one.get("sent", {}).items():
                names = scorer.load(place / path)
                if not isinstance(names, list) or not all(isinstance(t, str) for t in names):
                    raise InvalidInput("invalid_names")
                arms.setdefault(arm, {})[str(n)] = list(dict.fromkeys(names))
        counts.append({"episodes": len(episodes), "of_two_kinds": twice, **count(episodes, arms)})
        unsorted.append(Counter(t for one in episodes.values() for kind, t in one.places if kind == UNSORTED))
    return {"schema": "captionarr-said-terms-v1", "shows": counts, "all": total(counts)}, unsorted


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--unsorted", type=Path)
    parser.add_argument("--reference-style", action="append")
    args = parser.parse_args(argv)
    try:
        plan = scorer.load(args.plan)
        if not isinstance(plan, list) or not plan:
            raise InvalidInput("invalid_plan")
        try:
            report, unsorted = study(plan, args.plan.parent, args.reference_style)
        except (KeyError, TypeError, AttributeError):
            raise InvalidInput("invalid_plan") from None
        if args.unsorted:
            with args.unsorted.open("x", encoding="utf-8") as file:
                json.dump([dict(c.most_common()) for c in unsorted], file, indent=1, ensure_ascii=False)
    except (InvalidInput, OSError) as error:
        reason = str(error) if isinstance(error, InvalidInput) else type(error).__name__
        print(json.dumps({"error": reason}), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
