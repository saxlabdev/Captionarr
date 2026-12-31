"""Disposable series vocabulary experiment for #411. Run tests.test_study_term_retrieval.

Inputs are synthetic, pre-linked facts. A fixture author supplies trusted identity
links, current permissions and transcript revisions. No identity inference,
storage, automatic replacements or production integration.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    provider: str
    record: str
    revision: str


def available(known, episode, source, live):
    """Only a dated observation from a currently permitted record revision."""
    return type(known) is int and 1 <= known <= episode and isinstance(source, Source) and source in live


@dataclass(frozen=True)
class Term:
    identity: int
    show: str
    dub: str
    first: int
    last: int
    preferred: str
    known: int  # earliest episode where both preferred spelling and approval are available
    state: str
    source: Source


@dataclass(frozen=True)
class Form:
    identity: int
    spelling: str
    known: int
    source: Source


@dataclass(frozen=True)
class Correction:
    identity: int
    heard: str
    episode: int
    verified_at: int
    transcript: str
    start: int
    stop: int
    after: str
    origin: str


def candidates(text, show, dub, episode, terms, forms, corrections, live, transcripts):
    """Return all matching local IDs for review, including ties.

    live contains only currently permitted source revisions. Episode numbers
    follow one playback order within the show and dub. Corrections become
    usable only after the episode in which they were verified.
    """
    eligible, seen = {}, set()
    for term in terms:
        if term.identity in seen:
            raise ValueError("duplicate local identity")
        seen.add(term.identity)
        if (term.show == show and term.dub == dub and term.state == "approved"
                and 1 <= term.first <= episode <= term.last
                and available(term.known, episode, term.source, live)):
            eligible[term.identity] = term

    query = text.strip().casefold()
    if not query:
        return set()
    hits = {i for i, term in eligible.items() if term.preferred.casefold() == query}
    for form in forms:
        if (form.identity in eligible and available(form.known, episode, form.source, live)
                and form.spelling.casefold() == query):
            hits.add(form.identity)
    for fix in corrections:
        term = eligible.get(fix.identity)
        revision, words = transcripts.get((show, dub, fix.episode), (None, ()))
        if (term and fix.origin == "verified" and fix.after == term.preferred
                and term.first <= fix.episode <= fix.verified_at < episode
                and fix.transcript and revision == fix.transcript
                and 0 <= fix.start < fix.stop <= len(words)
                and " ".join(words[fix.start:fix.stop]) == fix.heard
                and fix.heard.casefold() == query):
            hits.add(fix.identity)
    return hits
