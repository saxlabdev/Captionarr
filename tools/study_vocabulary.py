"""Synthetic prototype of the series vocabulary: identity, evidence, choice and undo, no storage. See docs/VOCABULARY.md.

A term is one local record. A form (spelling) joins it only on a trusted source identity or a person's confirmation —
never by edit distance, sound key or a shared spelling alone. Evidence is about one occurrence. A choice is a revision
that keeps the state before it.

    python3 -B tools/study_vocabulary.py

Prints the counts of the synthetic cases only; no words, no paths.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

CATEGORIES = ("person", "place", "group", "organisation", "title", "ability", "object", "event", "phrase")

# The only two bases that may join a form to a term. Everything else is refused and counted.
SOURCE = "source_identity"
PERSON = "person"


@dataclass(frozen=True)
class Term:
    id: int
    show: str
    dub: str
    category: str
    preferred: str = ""
    aliases: tuple[str, ...] = ()
    misheard: tuple[str, ...] = ()
    source: str | None = None  # the provider record that identifies it, if any
    first: int = 1  # first applicable episode
    last: int | None = None
    state: str = "proposed"  # proposed | approved | excluded
    linked: Term | None = None

    def spellings(self) -> tuple[str, ...]:
        own = (self.preferred, *self.aliases)
        return own + self.linked.spellings() if self.linked else own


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
            last: int | None = None, source: str | None = None, state: str = "proposed") -> int:
        if category not in CATEGORIES or not preferred.strip():
            raise Refused("unknown category or empty spelling")
        if state not in ("proposed", "approved", "excluded"):
            raise Refused("unknown state")
        term = Term(self._next, show, dub, category, preferred, (), (), source, first, last, state)
        self._apply((), (term,), "add")
        return term.id

    def add_form(self, term: int, form: str, *, basis: str, source: str | None = None, person: bool = False) -> None:
        """A form joins a term only from the same source record, or when a person says so."""
        before = self._terms[term]
        if not form.strip():
            raise Refused("empty form")
        trusted = basis == SOURCE and source is not None and source == before.source
        confirmed = basis == PERSON and person
        if not (trusted or confirmed):
            self.refused += 1
            raise Refused(f"not a trusted source identity and no person: {basis}")
        after = replace(before, aliases=(*before.aliases, form))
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
            if form not in before.aliases:
                raise Refused("not an alias of this term")
            after = replace(before, aliases=tuple(a for a in before.aliases if a != form))
            child = Term(self._next, before.show, before.dub, before.category, form,
                         first=before.first, last=before.last)
        self._apply((before,), (after, child), "split")
        return child.id

    def in_scope(self, term: int, show: str, dub: str, episode: int) -> bool:
        t = self._terms[term]
        return (t.show == show and t.dub == dub and t.first <= episode
                and (t.last is None or episode <= t.last))

    def candidates(self, show: str, dub: str, episode: int, spelling: str) -> tuple[int, ...]:
        """Every term in scope whose preferred spelling or alias is this spelling. A homonym gives two."""
        return tuple(t.id for t in self.terms()
                     if t.state != "excluded" and spelling in t.spellings()
                     and self.in_scope(t.id, show, dub, episode))


def cases() -> dict[str, int]:
    """The synthetic cases from docs/VOCABULARY.md, counted."""
    out: dict[str, int] = {}

    # homonyms: one spelling, two identities — no join, two candidates
    v = Vocabulary()
    a = v.add("S", "en", "person", "Mira", source="Q1")
    v.add("S", "en", "person", "Mira", source="Q2")
    out["homonym_candidates"] = len(v.candidates("S", "en", 1, "Mira"))
    try:
        v.add_form(a, "Mira", basis="spelling")
    except Refused:
        pass
    out["homonym_refused"] = v.refused

    # shared surname: a sound key or a spelling joins nothing
    v = Vocabulary()
    p = v.add("S", "en", "person", "Orrin Vess", source="Q3")
    v.add("S", "en", "person", "Kira Vess", source="Q4")
    for basis in ("sound", "spelling", "edit_distance"):
        try:
            v.add_form(p, "Vess", basis=basis)
        except Refused:
            pass
    out["surname_refused"] = v.refused

    # reboot: another show is another record; alternate dub: another scope
    v = Vocabulary()
    v.add("S", "en", "title", "Nightguard", source="Q5")
    out["reboot_candidates"] = len(v.candidates("OtherShow", "en", 1, "Nightguard"))
    out["alt_dub_candidates"] = len(v.candidates("S", "de", 1, "Nightguard"))
    out["dub_scope_ok"] = len(v.candidates("S", "en", 1, "Nightguard"))

    # spoiler boundary: first applicable episode
    v = Vocabulary()
    v.add("S", "en", "person", "Tavi", first=7)
    out["spoiler_before"] = len(v.candidates("S", "en", 6, "Tavi"))
    out["spoiler_after"] = len(v.candidates("S", "en", 7, "Tavi"))

    # merge and split round trip, revision keeps the state before
    v = Vocabulary()
    x = v.add("S", "en", "group", "Nightguard", source="Q6")
    y = v.add("S", "en", "group", "Night Guard", source="Q7")
    v.merge(x, y, person=True)
    out["after_merge"] = len(v.terms())
    v.split(x, "Night Guard", person=True)
    out["after_split"] = len(v.terms())
    out["revisions"] = len(v.changes())

    # exclude and take back restores the state
    v = Vocabulary()
    t = v.add("S", "en", "place", "North Vale", source="Q8")
    v.exclude(t)
    out["excluded_candidates"] = len(v.candidates("S", "en", 1, "North Vale"))
    v.take_back(v.changes()[-1].revision)
    out["take_back_candidates"] = len(v.candidates("S", "en", 1, "North Vale"))
    return out


if __name__ == "__main__":
    print(cases())
