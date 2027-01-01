"""Synthetic, offline ranking experiment for #412. See docs/GLOSSARY.md.

The supplied first hearing never changes. No answers are accepted by replay.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

from captionarr import glossary, names
from tools.study_term_retrieval import Source, available, candidates


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    text: str


def model_counter(folder, model):
    """Load only the local tokenizer bytes pinned by the provisioning catalogue."""
    from tools.provision_model import MODELS

    expected = MODELS.get(model, {}).get("files", {}).get("tokenizer.json")
    if not expected:
        raise ValueError("unknown speech tokenizer")
    try:
        with (Path(folder) / "tokenizer.json").open("rb") as stream:
            data = stream.read(expected[0] + 1)
    except OSError:
        raise ValueError("unreadable speech tokenizer") from None
    if (len(data), hashlib.sha256(data).hexdigest()) != expected:
        raise ValueError("tokenizer differs from the frozen model")
    try:
        import tokenizers
    except ImportError:
        raise RuntimeError("install the pinned speech tokenizer") from None
    pins = Path(__file__).resolve().parents[1] / "requirements-speech.txt"
    if f"tokenizers=={tokenizers.__version__}" not in pins.read_text(encoding="utf-8").splitlines():
        raise RuntimeError("tokenizer version differs from the speech requirements")
    # Parse the verified buffer, never reopen a path that may have changed.
    tokenizer = tokenizers.Tokenizer.from_buffer(data)

    def count(prompt):
        return len(tokenizer.encode(prompt, add_special_tokens=False).ids)

    return count


def freeze_model(plans, folder, model):
    """Use one verified tokenizer and Captionarr's production limit for all orders."""
    from captionarr.whisper import ROOM

    return freeze(plans, budget=ROOM, count=model_counter(folder, model))


def _fit(order, budget, count):
    """Mirror Whisper's whole-prefix cutoff with a caller-supplied token counter."""
    for n in range(1, len(order) + 1):
        cost = count(" " + ", ".join(order[:n]))
        if type(cost) is not int or cost <= 0:
            raise ValueError("invalid prompt cost")
        if cost > budget:
            return tuple(order[:n - 1])
    return tuple(order)


@dataclass(frozen=True, repr=False)
class Relation:
    show: str
    dub: str
    anchor: int
    target: int
    known: int
    source: Source


@dataclass(frozen=True, repr=False)
class Appearance:
    show: str
    dub: str
    target: int
    first: int
    last: int
    known: int
    source: Source


def _signals(local, nearby, lookup, show, dub, episode, relations, appearances, fact_sources):
    """Only rank eligible episode names. Neither signal can introduce a new anchor."""
    identities = {}
    for text in local:
        ids = lookup(text)
        if len(ids) == 1:
            identities[text] = next(iter(ids))
    anchors = {i for text, i in identities.items() if text in nearby}

    def allowed(fact):
        return (fact.show == show and fact.dub == dub
                and available(fact.known, episode, fact.source, fact_sources))

    related = {r.target for r in relations if allowed(r) and r.anchor in anchors}
    present = {a.target for a in appearances if allowed(a) and 1 <= a.first <= episode <= a.last}

    def prioritize(targets):
        direct = [text for text in local if text in nearby]
        rest = [text for text in local if text not in nearby]
        return direct + sorted(rest, key=lambda text: identities.get(text) not in targets)

    return prioritize(related), prioritize(present)


def _phrase_hits(spans, spellings, corrections, lookup):
    """Match verified multiword mistakes inside a span, never across sentence punctuation."""
    def tokens(text):
        return tuple(text.casefold().lstrip('“"(').rstrip('.,?!;:”)"').split())

    protected = {tokens(s.text) for s in spellings}
    mistakes = {}
    for fix in corrections:
        phrase = tokens(fix.heard)
        if (len(phrase) >= 2 and all(word.isalpha() for word in phrase)
                and fix.identity in lookup(fix.heard, (fix,))):
            mistakes.setdefault(phrase, set()).add(fix.identity)
    if not mistakes:
        return set()

    sizes = {len(p) for p in protected | mistakes.keys() if p}
    hits = set()
    for span in spans:
        words = span.text.casefold().split()
        blocked, matches = set(), []
        for start in range(len(words)):
            for size in sizes:
                end = start + size
                if end > len(words):
                    continue
                key = tokens(" ".join(words[start:end]))
                positions = range(start, end)
                if key in protected:
                    blocked.update(positions)
                if key in mistakes:
                    matches.append((positions, mistakes[key]))
        for positions, ids in matches:
            if len(ids) == 1 and blocked.isdisjoint(positions) and all(
                ids == other or positions.stop <= other_span.start or other_span.stop <= positions.start
                for other_span, other in matches
            ):
                hits.update(ids)
    return hits


def replay(*, show, dub, episode, terms, lines, hearing, window, corrections, live, transcripts, budget, count,
           relations=(), appearances=(), fact_sources=frozenset()):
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
    contained = [span for span in hearing if inside(span)]
    for span in contained:
        hits = lookup(span.text, corrections)
        if len(hits) == 1 and not lookup(span.text):
            verified.update(hits)

    def promote(text):
        ids = lookup(text)
        return len(ids) == 1 and bool(ids & verified)

    history = sorted(local, key=lambda text: not promote(text))
    related, present = _signals(local, nearby, lookup, show, dub, episode, relations, appearances, fact_sources)
    matched = _phrase_hits(contained, spellings, corrections, lookup)
    phrase = sorted(local, key=lambda text: text not in nearby or not (lookup(text) & matched))
    orders = dict(episode=order, local=local, history=history, relationship=related, appearance=present,
                  phrase=phrase)
    return {label: _fit(sequence, budget, count) for label, sequence in orders.items()}


def compare(before, after, relevant):
    """Score a frozen pair against separate labels, counting spellings once per window."""
    left, right = set(before), set(after)
    return dict(relevant=len(right & relevant), unrelated=len(right - relevant),
                gained=len((right - left) & relevant), displaced=len((left - right) & relevant))


@dataclass(frozen=True, repr=False)
class _Window:
    key: tuple[str, str, int, int, int]
    no_translation: bool
    orders: tuple[tuple[str, ...], ...]


_ARMS = ("episode", "local", "history", "relationship", "appearance", "phrase")


def freeze(plans, *, budget, count):
    """Run one plan per episode under a shared budget. Keep the resulting tuple private."""
    seen, frozen = set(), []
    for plan in plans:
        inputs = dict(plan)
        windows = sorted(tuple(w) for w in inputs.pop("windows"))
        episode = (inputs["show"], inputs["dub"], inputs["episode"])
        if (not windows or episode in seen or type(episode[2]) is not int or episode[2] < 1
                or not all(isinstance(s, str) and s.strip() for s in episode[:2])):
            raise ValueError("invalid or duplicate episode")
        seen.add(episode)
        # A generator must not silently run dry after the first window.
        for name in ("terms", "lines", "hearing", "corrections"):
            inputs[name] = tuple(inputs[name])
        inputs["live"] = frozenset(inputs["live"])
        for name in ("relations", "appearances", "fact_sources"):
            inputs[name] = tuple(inputs.get(name, ()))
        no_translation = not any(s.text.strip() for s in inputs["lines"])
        previous = 0
        for start, end in windows:
            if type(start) is not int or type(end) is not int or start < previous or end <= start:
                raise ValueError("invalid or overlapping windows")
            previous = end
            result = replay(**inputs, window=(start, end), budget=budget, count=count)
            frozen.append(_Window((*episode, start, end), no_translation, tuple(result[k] for k in _ARMS)))
    if not frozen:
        raise ValueError("empty plan")
    return tuple(frozen)


def coverage(frozen, labels):
    """Return anonymous show/dub reports in first appearance order. Only labelled windows score."""
    answers, reports, seen = {}, {}, set()
    for key, relevant in labels:
        if (not isinstance(key, tuple) or len(key) != 5 or not all(type(n) is int for n in key[2:])
                or not all(isinstance(s, str) for s in key[:2]) or key in answers
                or not isinstance(relevant, (set, frozenset))
                or not all(isinstance(s, str) and s.strip() for s in relevant)):
            raise ValueError("invalid or duplicate answer")
        answers[key] = frozenset(relevant)
    for item in frozen:
        if item.key in seen:
            raise ValueError("duplicate frozen window")
        seen.add(item.key)
        scope = item.key[:2]
        if scope not in reports:
            reports[scope] = dict(windows=0, no_translation=0, unlabelled=0, relevant=0)
            for arm in _ARMS:
                reports[scope][arm] = dict(relevant=0, unrelated=0, gained=0, displaced=0, empty=0)
        report = reports[scope]
        report["windows"] += 1
        report["no_translation"] += item.no_translation
        relevant = answers.pop(item.key, None)
        if relevant is None:
            report["unlabelled"] += 1
            continue
        report["relevant"] += len(relevant)
        orders = dict(zip(_ARMS, item.orders, strict=True))
        for arm, order in orders.items():
            before = orders["episode" if arm in ("episode", "local") else "local"]
            totals = report[arm]
            totals["empty"] += not order
            for metric, value in compare(before, order, relevant).items():
                totals[metric] += value
    if answers:
        raise ValueError("answer outside frozen plan")
    for report in reports.values():
        for arm in _ARMS:
            totals = report[arm]
            totals["coverage"] = totals["relevant"] / report["relevant"] if report["relevant"] else None
    return list(reports.values())
