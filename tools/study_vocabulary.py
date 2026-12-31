"""Synthetic prototype of the series vocabulary: identity, evidence, choice and undo, no storage. See docs/VOCABULARY.md.

A term is one local record. A form (spelling) joins it only on a trusted source identity or a person's confirmation —
never by edit distance, sound key or a shared spelling alone. Evidence is about one occurrence. A choice is a revision
that keeps the state before it.

    python3 -B tools/study_vocabulary.py

Prints the counts of the synthetic cases only; no words, no paths.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

if __package__:
    from .study_term_retrieval import Source, available
else:
    from study_term_retrieval import Source, available

CATEGORIES = ("person", "place", "group", "organisation", "title", "ability", "object", "event", "phrase")

# The only two bases that may join a form to a term. Everything else is refused and counted.
SOURCE = "source_identity"
PERSON = "person"


@dataclass(frozen=True)
class Alias:
    spelling: str
    known: int
    source: Source | None

    def eligible(self, episode: int, live: set[Source]) -> bool:
        if self.source is None:
            return self.known <= episode
        return available(self.known, episode, self.source, live)


@dataclass(frozen=True)
class Term:
    id: int
    show: str
    dub: str
    category: str
    preferred: str = ""
    aliases: tuple[Alias, ...] = ()
    misheard: tuple[str, ...] = ()
    source: Source | None = None  # the provider record that identifies it, if any
    first: int = 1  # first applicable episode
    last: int | None = None
    state: str = "proposed"  # proposed | approved | excluded
    linked: Term | None = None

    def spellings(self, episode: int, live: set[Source]) -> tuple[str, ...]:
        if episode < self.first or (self.source is not None and not available(self.first, episode, self.source, live)):
            return ()
        forms = tuple(a.spelling for a in self.aliases if a.eligible(episode, live))
        return (self.preferred, *forms) + (self.linked.spellings(episode, live) if self.linked else ())


@dataclass(frozen=True)
class Change:
    revision: int
    what: str
    before: tuple[Term, ...]
    after: tuple[Term, ...]


class Refused(ValueError):
    """A join or a change the rules do not allow."""


class Vocabulary:
    def __init__(self) -> None:
        self._terms: dict[int, Term] = {}
        self._changes: list[Change] = []
        self._next = 1
        self.refused = 0

    def terms(self) -> tuple[Term, ...]:
        return tuple(self._terms[i] for i in sorted(self._terms))

    def changes(self) -> tuple[Change, ...]:
        return tuple(self._changes)

    def _apply(self, before: tuple[Term, ...], after: tuple[Term, ...], what: str) -> None:
        expected = {t.id: t for t in before}
        affected = expected.keys() | {t.id for t in after}
        if any(self._terms.get(i) != expected.get(i) for i in affected):
            raise Refused("identity changed since this revision")
        for i in expected:
            del self._terms[i]
        self._terms.update((t.id, t) for t in after)
        self._changes.append(Change(self._next, what, before, after))
        self._next += 1

    def add(self, show: str, dub: str, category: str, preferred: str, *, first: int = 1,
            last: int | None = None, source: Source | None = None, state: str = "proposed") -> int:
        if category not in CATEGORIES or not preferred.strip():
            raise Refused("unknown category or empty spelling")
        if state not in ("proposed", "approved", "excluded"):
            raise Refused("unknown state")
        if source is not None and not isinstance(source, Source):
            raise Refused("expected a versioned source")
        term = Term(self._next, show, dub, category, preferred, (), (), source, first, last, state)
        self._apply((), (term,), "add")
        return term.id

    def add_form(self, term: int, form: str, *, basis: str, source: Source | None = None,
                 person: bool = False, known: int | None = None) -> None:
        """A form joins a term only from the same source record, or when a person says so."""
        before = self._terms[term]
        if not form.strip():
            raise Refused("empty form")
        trusted = basis == SOURCE and source is not None and source == before.source
        confirmed = basis == PERSON and person is True
        if not (trusted or confirmed):
            self.refused += 1
            raise Refused(f"not a trusted source identity and no person: {basis}")
        if type(known) is not int or known < 1:
            raise Refused("alias needs an availability episode")
        if source is not None and not isinstance(source, Source):
            raise Refused("expected a versioned source")
        after = replace(before, aliases=(*before.aliases, Alias(form, known, source)))
        self._apply((before,), (after,), "add_form")

    def evidence(self, term: int, episode: int, words: tuple[int, int], text: str) -> dict:
        """One occurrence, for review. It never changes the term."""
        return dict(term=term, episode=episode, words=words, text=text, review=True)

    def exclude(self, term: int) -> None:
        before = self._terms[term]
        after = replace(before, state="excluded")
        self._apply((before,), (after,), "exclude")

    def take_back(self, revision: int) -> None:
        """Reverse one complete operation only if all affected identities still match."""
        change = next((c for c in self._changes if c.revision == revision), None)
        if change is None:
            raise Refused("unknown revision")
        self._apply(change.after, change.before, "take_back")

    def merge(self, keep: int, other: int, *, person: bool = False) -> int:
        if person is not True or keep == other or keep not in self._terms or other not in self._terms:
            raise Refused("merge needs a person and two records")
        a, b = self._terms[keep], self._terms[other]
        if (a.show, a.dub, a.category, a.first, a.last, a.state) != (
                b.show, b.dub, b.category, b.first, b.last, b.state):
            raise Refused("different scope, category or eligibility")
        if a.linked or b.linked or a.state == "excluded":
            raise Refused("only two independent, eligible records can merge")
        # Keep the second record intact. Its spellings never acquire the survivor's source.
        self._apply((a, b), (replace(a, linked=b),), "merge")
        return keep

    def split(self, term: int, form: str, *, person: bool = False) -> int:
        if person is not True or term not in self._terms:
            raise Refused("split needs a person and an existing record")
        before = self._terms[term]
        if before.state == "excluded":
            raise Refused("cannot split an excluded term")
        if before.linked:
            child = before.linked
            if form != child.preferred:
                raise Refused("split the linked identity before separating individual aliases")
            after = replace(before, linked=None)
        else:
            matches = [a for a in before.aliases if a.spelling == form]
            if len(matches) != 1:
                raise Refused("split needs one unambiguous alias")
            alias = matches[0]
            after = replace(before, aliases=tuple(a for a in before.aliases if a != alias))
            child = Term(self._next, before.show, before.dub, before.category, form,
                         source=alias.source, first=max(alias.known, before.first), last=before.last)
        self._apply((before,), (after, child), "split")
        return child.id

    def in_scope(self, term: int, show: str, dub: str, episode: int) -> bool:
        t = self._terms[term]
        return (t.show == show and t.dub == dub and t.first <= episode
                and (t.last is None or episode <= t.last))

    def candidates(self, show: str, dub: str, episode: int, spelling: str, *,
                   live: set[Source] | None = None) -> tuple[int, ...]:
        """Every term in scope whose preferred spelling or alias is this spelling. A homonym gives two."""
        live = set() if live is None else live
        return tuple(t.id for t in self.terms()
                     if t.state != "excluded" and spelling in t.spellings(episode, live)
                     and self.in_scope(t.id, show, dub, episode))


def cases() -> dict[str, int]:
    """The synthetic cases from docs/VOCABULARY.md, counted."""
    out: dict[str, int] = {}
    sources = {i: Source("catalog", str(i), "v1") for i in range(1, 9)}
    live = set(sources.values())

    # homonyms: one spelling, two identities — no join, two candidates
    v = Vocabulary()
    a = v.add("S", "en", "person", "Mira", source=sources[1])
    v.add("S", "en", "person", "Mira", source=sources[2])
    out["homonym_candidates"] = len(v.candidates("S", "en", 1, "Mira", live=live))
    try:
        v.add_form(a, "Mira", basis="spelling")
    except Refused:
        pass
    out["homonym_refused"] = v.refused

    # shared surname: a sound key or a spelling joins nothing
    v = Vocabulary()
    p = v.add("S", "en", "person", "Orrin Vess", source=sources[3])
    v.add("S", "en", "person", "Kira Vess", source=sources[4])
    for basis in ("sound", "spelling", "edit_distance"):
        try:
            v.add_form(p, "Vess", basis=basis)
        except Refused:
            pass
    out["surname_refused"] = v.refused

    # reboot: another show is another record; alternate dub: another scope
    v = Vocabulary()
    v.add("S", "en", "title", "Nightguard", source=sources[5])
    out["reboot_candidates"] = len(v.candidates("OtherShow", "en", 1, "Nightguard", live=live))
    out["alt_dub_candidates"] = len(v.candidates("S", "de", 1, "Nightguard", live=live))
    out["dub_scope_ok"] = len(v.candidates("S", "en", 1, "Nightguard", live=live))

    # spoiler boundary: first applicable episode
    v = Vocabulary()
    v.add("S", "en", "person", "Tavi", first=7)
    out["spoiler_before"] = len(v.candidates("S", "en", 6, "Tavi", live=live))
    out["spoiler_after"] = len(v.candidates("S", "en", 7, "Tavi", live=live))

    # merge and split round trip, revision keeps the state before
    v = Vocabulary()
    x = v.add("S", "en", "group", "Nightguard", source=sources[6])
    y = v.add("S", "en", "group", "Night Guard", source=sources[7])
    v.merge(x, y, person=True)
    out["after_merge"] = len(v.terms())
    v.split(x, "Night Guard", person=True)
    out["after_split"] = len(v.terms())
    out["revisions"] = len(v.changes())

    # exclude and take back restores the state
    v = Vocabulary()
    t = v.add("S", "en", "place", "North Vale", source=sources[8])
    v.exclude(t)
    out["excluded_candidates"] = len(v.candidates("S", "en", 1, "North Vale", live=live))
    v.take_back(v.changes()[-1].revision)
    out["take_back_candidates"] = len(v.candidates("S", "en", 1, "North Vale", live=live))
    return out


if __name__ == "__main__":
    print(cases())
