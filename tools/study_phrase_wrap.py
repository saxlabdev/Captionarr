"""Synthetic single-speaker line breaks. Run python3 -B -m tools.study_phrase_wrap."""

import json
from collections import Counter
from dataclasses import replace

from captionarr import breaks, render
from tools.study_presentation import ass_cues
from tools.study_structure import wrap


def rewrap(cue, occurrences=()):
    """Occurrences are (zero-based token offset, exact tokens) in this cue only."""
    words = " ".join(cue.lines).split()
    blocked = set()
    for start, tokens in occurrences:
        if (type(start) is not int or start < 0 or not isinstance(tokens, tuple)
                or len(tokens) < 2 or tuple(words[start:start + len(tokens)]) != tokens):
            raise ValueError("stale occurrence")
        blocked.update(range(start + 1, start + len(tokens)))
    prepositions = set()
    for i, word in enumerate(words[:-1], 1):
        token = word.lower().replace("’", "'")
        if token.endswith(("n't", "'ll", "'ve", "'re", "'m")):
            blocked.add(i)
        if token in ("because", "instead", "out") and words[i].lower() == "of":
            blocked.add(i)
            prepositions.add(i)
        if token == "according" and words[i].lower() == "to":
            blocked.add(i)
            prepositions.add(i)
    if len(cue.lines) != 2 or len(cue.lines[0].split()) not in blocked:
        return cue, False
    boundary = len(cue.lines[0].split())
    if boundary in prepositions:
        # Prefer the start of the whole phrase. Never push the split into its object.
        blocked.update(range(boundary, len(words)))
    rows = wrap([" ".join(words)], blocked=blocked)
    if rows is None or len(rows) != 2 or breaks._line_score(*[row.split() for row in rows]) <= -200:
        return cue, True
    return replace(cue, lines=rows), False


def fixtures():
    # Name evidence is supplied only for the specified occurrence.
    names = [(name, tail) for name in ("Ana de Silva", "Jo van Dalen", "Mira del Mar")
             for tail in ("before the next train leaves.", "as soon as possible.",
                          "about the missing keys.", "tomorrow morning please.")]
    verbs = [("we'll leave", "tomorrow morning."), ("they’re waiting", "outside the station."),
             ("you've forgotten", "something important."), ("we can't stay", "much longer than planned."),
             ("we'll leave", "because of the weather."), ("they’re waiting", "for another train.")]
    phrases = [("because of", "the latest report."), ("instead of", "following the original plan."),
               ("according to", "several reliable witnesses."),
               ("according to", "multiple independent observers."), ("because of", "unexpected engine trouble.")]
    for category, prefixes, examples in (
        ("name", ("Please contact", "We should find", "Someone should call"), names),
        ("verb", ("My brother says", "Everyone knows", "The captain thinks"), verbs),
        ("preposition", ("We had to leave", "They turned back", "We changed the route"), phrases),
    ):
        for prefix in prefixes:
            for phrase, tail in examples:
                tokens = tuple(phrase.split())
                offset = len(prefix.split())
                words = (prefix + " " + phrase + " " + tail).split()
                cue = render.Cue(50, 450, breaks.lines(words, 42), tuple(range(len(words))))
                evidence = [(offset, tokens)] if category == "name" else []
                yield category, cue, evidence, range(offset + 1, offset + len(tokens))


def check(cue):
    events, skipped = ass_cues(render.ass([cue]).decode())
    if skipped or len(events) != 1:
        raise ValueError("incomplete ASS")
    start, end, rows = events[0]
    if (start, end, tuple(rows)) != (cue.start * 10, cue.end * 10, cue.lines):
        raise ValueError("ASS mismatch")
    if len(rows) > 2 or max(map(len, rows)) > 42:
        raise ValueError("invalid shape")
    return len(rows[0].split()) if len(rows) == 2 else None


def sweep():
    results = {}
    for category, cue, evidence, inside in fixtures():
        totals = results.setdefault(category, Counter(excluded=0))
        candidate, held = rewrap(cue, evidence)
        if (replace(candidate, lines=cue.lines) != cue
                or " ".join(candidate.lines) != " ".join(cue.lines)):
            raise ValueError("changed content or timing")
        before, after = check(cue) in inside, check(candidate) in inside
        totals.update(requested=1, completed=1, eligible=1, before=before, after=after,
                      changed=cue != candidate, held=held, regressions=after and not before)
    return results


if __name__ == "__main__":
    print(json.dumps(sweep(), indent=2))
