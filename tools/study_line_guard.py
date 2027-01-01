"""Offline experiment with invented, pre-approved spelling pairs and frozen line rewrites.

No automatic eligibility, production decisions, prompts or subtitle writes.
"""

import unicodedata
from collections import Counter
from dataclasses import dataclass

from captionarr.rewrite import taken
from tools.score_captions import WORD, align
from tools.study_ass_terms import WORD as NAME
from tools.study_occurrences import require


@dataclass(frozen=True, repr=False)
class _Trial:
    rewrite: str
    veto: str
    selective: str


def _trial(before, after, rules):
    require(isinstance(before, str) and before.strip() and before.isprintable())
    require(isinstance(after, str) and taken(before, after))
    unchanged = _Trial(after, after, after)
    left, right = list(NAME.finditer(before)), list(NAME.finditer(after))
    if len(left) != len(right):
        return unchanged
    hits = [(i, a, b) for i, (a, b) in enumerate(zip(left, right, strict=True))
            if rules.get(a[0]) == b[0]]
    if len(hits) != 1:
        return unchanged
    i, old, new = hits[0]
    forms = {old[0].casefold(), new[0].casefold()}
    if any(sum(m[0].casefold() in forms for m in row) != 1 for row in (left, right)):
        return unchanged

    def context(text, row):
        # Both neighbours, including spaces and punctuation, must remain intact.
        return (text[row[i-1].start():row[i].start()],
                text[row[i].end():row[i+1].end()])

    if not 0 < i < len(left) - 1 or context(before, left) != context(after, right):
        return unchanged
    if not before[old.start()-1].isspace() or not before[old.end()].isspace():
        return unchanged
    restored = after[:new.start()] + old[0] + after[new.end():]
    if restored != before and not taken(before, restored):
        return unchanged
    return _Trial(after, before, restored)


def freeze(lines, pairs):
    """One show and dub. Supply disjoint (preferred, suspect) pairs before judging."""
    rules, seen = {}, set()
    for preferred, suspect in pairs:
        for word in (preferred, suspect):
            require(isinstance(word, str) and word.isalpha() and word.casefold() not in seen)
            seen.add(word.casefold())
        rules[preferred] = suspect
    trials = tuple(_trial(before, after, rules) for before, after in lines)
    require(trials)
    return trials


def _words(text):
    return [unicodedata.normalize("NFKC", m[0].casefold()) for m in WORD.finditer(text)]


def score(frozen, references):
    """Compare each alternative with the unguarded rewrite, including collateral changes."""
    totals = {key: Counter() for key in ("rewrite", "veto", "selective")}
    require(frozen)
    for trial, reference in zip(frozen, references, strict=True):
        wanted = _words(reference)
        require(wanted)
        for key, counts in totals.items():
            text = getattr(trial, key)
            actual = _words(text)
            errors = sum(i is None or j is None or wanted[i] != actual[j] for i, j in align(wanted, actual))
            if key == "rewrite":
                baseline = errors
            counts.update(lines=1, reference_words=len(wanted), errors=errors, exact_lines=text == reference,
                          changed=text != trial.rewrite, improved=errors < baseline, worsened=errors > baseline)
    return totals
