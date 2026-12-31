"""Synthetic, offline ranking experiment for #412. See docs/GLOSSARY.md.

The supplied first hearing never changes. No answers are accepted by replay.
"""

from dataclasses import dataclass

from captionarr import glossary, names
from tools.study_term_retrieval import candidates


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    text: str


def _fit(order, budget, count):
    """Mirror Whisper's whole-prefix cutoff with a caller-supplied token counter."""
    for n in range(1, len(order) + 1):
        cost = count(" " + ", ".join(order[:n]))
        if type(cost) is not int or cost <= 0:
            raise ValueError("invalid prompt cost")
        if cost > budget:
            return tuple(order[:n - 1])
    return tuple(order)


def replay(*, show, dub, episode, terms, lines, hearing, window, corrections, live, transcripts, budget, count):
    """Compare orders for one half-open window, restricted to the episode's approved whole names."""
    start, end = window
    if not 0 <= start < end or type(budget) is not int or budget < 0:
        raise ValueError("invalid window or budget")

    def inside(span):
        if not 0 <= span.start < span.end:
            raise ValueError("invalid span")
        return start <= span.start and span.end <= end

    terms, lines, corrections = tuple(terms), tuple(lines), tuple(corrections)

    def lookup(text, fixes=()):
        return candidates(text, show, dub, episode, terms, (), fixes, live, transcripts)

    scope = glossary.Scope(series=show)
    spellings = [glossary.Spelling(str(t.identity), t.preferred, "approved_community", scope, whole=True)
                 for t in terms if t.identity in lookup(t.preferred)]
    resolved = glossary.resolve(spellings, [], scope)
    episode_hint = names.hint(resolved, [s.text for s in lines])
    local_hint = names.hint(resolved, [s.text for s in lines if inside(s)])
    order = [s.text for s in episode_hint.names]
    # Rank only the existing episode list. A local window may miss evidence of common usage.
    nearby = {s.text for s in local_hint.names if len(lookup(s.text)) == 1}
    local = sorted(order, key=lambda text: text not in nearby)
    verified = set()
    for span in hearing:
        if inside(span):
            hits = lookup(span.text, corrections)
            if len(hits) == 1 and not lookup(span.text):
                verified.update(hits)

    def promote(text):
        ids = lookup(text)
        return len(ids) == 1 and bool(ids & verified)

    history = sorted(local, key=lambda text: not promote(text))
    return {label: _fit(sequence, budget, count)
            for label, sequence in (("episode", order), ("local", local), ("history", history))}


def compare(before, after, relevant):
    """Score a frozen pair against separate labels, counting spellings once per window."""
    left, right = set(before), set(after)
    return dict(relevant=len(right & relevant), unrelated=len(right - relevant),
                gained=len((right - left) & relevant), displaced=len((left - right) & relevant))
