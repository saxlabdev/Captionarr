"""Compare listed terms in frozen ASS files. Only aggregate counts are printed.

    python3 -B tools/study_ass_terms.py finished.ass withheld.ass names.json [--first first.ass | --state folder | --baseline old.ass]

See docs/GLOSSARY.md for exclusions and timing assumptions. Diagnostic only.
"""

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from captionarr import exports, publish, recognition, render, repair
from captionarr.store import MIGRATIONS, Store, StoreError, version
from tools import score_captions as scorer, study_occurrences as study


@dataclass(frozen=True)
class Token:
    text: str
    term: str | None
    start: int
    end: int

    def key(self):
        return self.term or self.text.lower()


# Keep punctuation inside names. Sentence punctuation outside a name is not part of it.
WORD = re.compile(r"[^\W_]+(?:[-'‐‑][^\W_]+)*")


def vocabulary(names):
    study.require(isinstance(names, dict) and names)
    forms, terms = {}, {}
    for name, aliases in names.items():
        study.require(isinstance(name, str))
        forms[name] = []
        for spelling in [name, *study.sequence(aliases)]:
            study.require(isinstance(spelling, str))
            # Match the scorer's visible dialogue normalization before checking aliases for collisions.
            spelling = re.sub("[‘’]", "'", unicodedata.normalize("NFKC", spelling))
            spelling = " ".join(spelling.split())
            study.require(spelling and WORD.search(spelling) and WORD.match(spelling) and spelling[-1].isalnum())
            study.require(terms.setdefault(spelling.lower(), name) == name)
            forms[name].append(spelling)
    return forms, terms


def stream(data, styles, terms):
    cards, hidden = scorer.read_cards(data, styles)
    longest = max(len(WORD.findall(term)) for term in terms)
    result = []
    for card in cards:
        study.require(card.start < card.end)
        lines = []
        for line in card.lines:
            if lines and not scorer.DASH.match(line):
                lines[-1] += " " + line
            else:
                lines.append(line)
        tokens = []
        for line in lines:
            words = list(WORD.finditer(line))
            i = 0
            while i < len(words):
                for end in range(min(i + longest, len(words)), i, -1):
                    text = line[words[i].start():words[end - 1].end()]
                    term = terms.get(text.lower())
                    if term or end == i + 1:
                        tokens.append(Token(text, term, card.start, card.end))
                        i = end
                        break
        if tokens:
            result.append(tokens)
    return result, hidden


def windows(reference, candidate):
    """Connected components of overlapping cue times. Never reuse a cue."""
    events = [(words[0].start, side, words) for side, cards in enumerate((reference, candidate)) for words in cards]
    group, limit = ([], []), -1
    for start, side, words in sorted(events, key=lambda item: item[0]):
        if start >= limit and limit >= 0:
            yield group
            group = ([], [])
        group[side].append(words)
        limit = max(limit, words[0].end)
    if limit >= 0:
        yield group


DELETE, INSERT, PAIR = 1, 2, 4


def _describe_ties(left, back, detail):
    """Walk every optimal predecessor edge once, without enumerating complete paths."""
    width = len(back[-1])
    reachable = bytearray(width)
    reachable[-1] = 1
    for token, steps in zip(reversed(left), reversed(back), strict=True):
        previous = bytearray(width)
        positions = 0
        deleted = False
        # Insertions stay on this row, so visit larger columns first.
        for j in range(width - 1, -1, -1):
            if not reachable[j]:
                continue
            if steps[j] & INSERT:
                reachable[j - 1] = 1
            if steps[j] & DELETE:
                previous[j] = 1
                deleted = True
            if steps[j] & PAIR:
                previous[j - 1] = 1
                positions += 1
        if token.term:
            if positions == 0:
                detail["always_deleted"] += 1
            elif positions == 1 and not deleted:
                detail["same_position"] += 1
            else:
                detail["ambiguous_position"] += 1
        reachable = previous


def unique_alignment(left, right, *, detail=None):
    """Unit edit costs, allowing a diagonal only across overlapping times. Reject any tied best path."""
    if len(left) * len(right) > 250_000:
        if detail is not None:
            detail["size_limit"] += sum(t.term is not None for t in left)
        return None
    costs = list(range(len(right) + 1))
    back = []
    for i, a in enumerate(left, 1):
        row, steps = [i], bytearray([DELETE])
        for j, b in enumerate(right, 1):
            options = [costs[j] + 1, row[-1] + 1]
            if a.start < b.end and b.start < a.end:
                options.append(costs[j - 1] + (a.key() != b.key()))
            best = min(options)
            mask = DELETE if options[0] == best else 0
            if options[1] == best:
                mask |= INSERT
            if len(options) == 3 and options[2] == best:
                mask |= PAIR
            steps.append(mask)
            row.append(best)
        costs = row
        back.append(steps)
    i, j = len(left), len(right)
    pairs = []
    while i or j:
        step = back[i - 1][j] if i else INSERT
        if step & (step - 1):
            if detail is not None:
                _describe_ties(left, back, detail)
            return None
        pairs.append((i - 1 if step != INSERT else None, j - 1 if step != DELETE else None))
        i -= step != INSERT
        j -= step != DELETE
    return pairs[::-1]


def extract(reference, candidate, *, detail=None):
    """Index by position in the frozen reference token stream. A missing key is unresolved."""
    aligned, excluded = {}, Counter()
    extra = ambiguous = offset = 0
    for group in windows(reference, candidate):
        left, right = ([word for cue in cards for word in cue] for cards in group)
        reason = None
        if not left or not right:
            reason = "unpaired"
        elif any(a[0].end > b[0].start for cards in group for a, b in zip(cards, cards[1:])):
            reason = "overlap"
        elif (pairs := unique_alignment(left, right, detail=detail)) is None:
            reason = "tie_or_limit"
        if reason:
            excluded[reason] += sum(t.term is not None for t in left)
            ambiguous += sum(t.term is not None for t in right)
        else:
            for i, j in pairs:
                if i is not None and left[i].term:
                    aligned[offset + i] = right[j].text if j is not None else ""
                elif j is not None and right[j].term:
                    extra += 1
        offset += len(left)
    return aligned, extra, ambiguous, excluded


class FrozenStore(Store):
    """Only a closed, standalone database. Ordinary read-only SQLite can still create WAL sidecars."""

    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        path = self.folder / "state.db"
        study.require(path.is_file() and not path.is_symlink())
        for suffix in ("-wal", "-shm", "-journal"):
            study.require(not path.with_name(path.name + suffix).exists())
        self.db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
        self.db.row_factory = sqlite3.Row


def verified_run(folder, data):
    """Recover only the transcript and decisions attached to one verified export revision."""
    digest = publish.digest_bytes(data)
    with FrozenStore(folder) as store, store.reading():
        study.require(version(store.db) == len(MIGRATIONS))
        keys = store._all(
            "SELECT DISTINCT j.desired_revision FROM delivery d JOIN publication p ON p.id = d.publication "
            "JOIN job j ON j.id = p.job WHERE d.state = 'verified' AND j.action = 'subtitle' "
            "AND d.installed_digest = ? AND d.intended_digest = ? LIMIT 2", digest, digest)
        study.require(len(keys) == 1)
        key = keys[0][0]
        track = exports._stream(store.db, key)
        study.require(track is not None)
        identity, number, correction, _ = exports._parse(key)[2]
        transcript = int(number)
        run = recognition._run_of(store, transcript)
        study.require(store.fits(run["source"], run["position"], track["source"], track["position"]) == "same")
        asked = recognition.request_of(store, transcript)
        request = json.dumps(asdict(asked), sort_keys=True)
        study.require(hashlib.sha256(request.encode()).hexdigest()[:16] == identity)
        ids = () if correction == "as-heard" else tuple(map(int, correction.split(",")))
        study.require(len(set(ids)) == len(ids))
        words = recognition.words_of(store, transcript)
        readings = repair.readings(store, transcript, ids)
        study.require(words and all(0 <= r.first <= r.last < len(words) for r in readings))

    return (*replay_stages(words, readings), asked)


def replay_stages(words, readings):
    # Reflow for alignment only. No voice mask, song suppression, or new decisions.
    def replay(changes):
        return render.ass(render.cues(render.shown(words, readings=changes)))

    first = replay([])
    changes = [r for r in readings if not r.line]
    middle = replay(changes) if changes else first
    return first, middle, replay(readings) if len(changes) != len(readings) else middle


def stored_stages(folder, data):
    first, _, repaired, _ = verified_run(folder, data)
    return first, repaired


def prompt_paths(request, evidence, answers):
    """Compare full entries in the recorded first prompt. No span-level selection inference."""
    entries = set()
    status = "unknown"
    if request.prompt == "":
        status = "empty"
    elif request.prompt and (request.settings or {}).get("prompt_as") in ("names", "hotwords"):
        parts = request.prompt.split(", ")
        if all(part.strip() and "," not in part for part in parts):
            entries = {" ".join(re.sub("[‘’]", "'", unicodedata.normalize("NFKC", p)).split()) for p in parts}
            status = "unlisted"
    lower = {entry.lower() for entry in entries}
    paths = {}
    for row, answer in zip(evidence, answers, strict=True):
        if row["final"] is None:
            continue
        forms = answer["forms"]
        bucket = status
        if entries.intersection(forms):
            bucket = "listed"
        elif any(form.lower() in lower for form in forms):
            bucket = "case_variant"
        path = "/".join(study.outcome(row[k], forms) for k in ("first", "repair", "final"))
        paths.setdefault(bucket, Counter())[path] += 1
    return paths


def repair_paths(evidence, answers, middle):
    """Keep each transition paired on the same final-scorable reference slot."""
    paths = Counter()
    steps = {key: Counter() for key in ("word", "line", "delivery")}
    for row, answer in zip(evidence, answers, strict=True):
        if row["final"] is None:
            continue
        texts = (row["first"], middle.get(row["words"][0]), row["repair"], row["final"])
        outcomes = [study.outcome(text, answer["forms"]) for text in texts]
        paths["/".join(outcomes)] += 1
        for counts, before, after in zip(steps.values(), outcomes[:-1], outcomes[1:], strict=True):
            if "unknown" in (before, after):
                result = "unknown"
            elif before == "exact":
                result = "preserved" if after == "exact" else "damaged"
            else:
                result = "fixed" if after == "exact" else "still_wrong"
            counts[result] += 1
    return paths, steps


def compare(final, reference, names, *, first=None, repaired=None, styles=None, reference_styles=None,
            first_styles=None, first_request=None, word_repaired=None):
    forms, terms = vocabulary(names)
    output, hidden = stream(final, styles, terms)
    early, first_hidden = stream(first, first_styles, terms) if first is not None else ([], None)
    corrected, repair_hidden = stream(repaired, None, terms) if repaired is not None else ([], None)
    refs, ref_hidden = stream(reference, reference_styles, terms)
    detail = Counter()
    observed, extra, ambiguous, unresolved = extract(refs, output, detail=detail)
    baseline = extract(refs, early)[0] if first is not None else {}
    after = extract(refs, corrected)[0] if repaired is not None else {}
    evidence, answers = [], []
    for index, token in enumerate(word for cue in refs for word in cue):
        if token.term:
            # Both sides now share the unique alignment slot. Never match by cue number.
            slot = dict(ms=[token.start, token.end], words=[index, index + 1])
            answers.append(dict(slot, forms=forms[token.term]))
            evidence.append(dict(slot, first=baseline.get(index), repair=after.get(index), final=observed.get(index)))
    result = study.study([[dict(episode="one", state="delivered", rows=evidence)]],
                         [dict(episode="one", rows=answers)], "characters")["shows"][0]
    result.update(unmatched_output=extra, ambiguous_output=ambiguous, unresolved_by_reason=unresolved,
                  tie_or_limit_detail=detail, excluded=dict(final=hidden, reference=ref_hidden, first=first_hidden))
    if word_repaired is not None:
        study.require(first is not None and repaired is not None)
        if word_repaired == repaired:
            middle = after
        elif word_repaired == first and not first_styles:
            middle = baseline
        else:
            middle = extract(refs, stream(word_repaired, None, terms)[0])[0]
        result["repair_paths"], result["repair_steps"] = repair_paths(evidence, answers, middle)
    if first_request is not None:
        result["first_prompt_paths"] = prompt_paths(first_request, evidence, answers)
    if repaired is not None:
        result["excluded"]["repair"] = repair_hidden
    return result


def paired(baseline, candidate, reference, names, *, baseline_styles=None, styles=None, reference_styles=None):
    """Compare finished outputs by position in one reference, keeping uncertainty on both sides."""
    forms, terms = vocabulary(names)
    old, old_hidden = stream(baseline, baseline_styles, terms)
    new, new_hidden = stream(candidate, styles, terms)
    refs, hidden = stream(reference, reference_styles, terms)
    slots = {i: forms[t.term] for i, t in enumerate(word for cue in refs for word in cue) if t.term}

    def arm(output, excluded):
        detail = Counter()
        aligned, extra, ambiguous, reasons = extract(refs, output, detail=detail)
        outcomes = {i: study.outcome(text, slots[i]) for i, text in aligned.items()}
        totals = Counter(outcomes.values())
        if len(outcomes) < len(slots):
            totals["unresolved"] = len(slots) - len(outcomes)
        return outcomes, dict(outcomes=totals, unmatched_output=extra, ambiguous_output=ambiguous,
                              unresolved_by_reason=reasons, tie_or_limit_detail=detail, excluded=excluded)

    left, before = arm(old, old_hidden)
    right, after = arm(new, new_hidden)
    shared = left.keys() & right.keys()
    coverage = dict(both=len(shared), baseline_only=len(left) - len(shared),
                    candidate_only=len(right) - len(shared), neither=len(slots.keys() - left.keys() - right.keys()))
    transitions = Counter(f"{left[i]}/{right[i]}" for i in shared)
    for report, outcomes in ((before, left), (after, right)):
        exact = sum(outcomes[i] == "exact" for i in shared)
        report["paired_exact"] = exact
        report["paired_exact_rate"] = exact / len(shared) if shared else None
    return dict(references=len(slots), reference_excluded=hidden, baseline=before, candidate=after,
                coverage=coverage, transitions=transitions,
                gained=sum(left[i] != "exact" and right[i] == "exact" for i in shared),
                lost=sum(left[i] == "exact" and right[i] != "exact" for i in shared))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("final", "reference", "names"):
        parser.add_argument(name, type=Path)
    earlier = parser.add_mutually_exclusive_group()
    earlier.add_argument("--baseline", type=Path, help="another finished output for paired comparison")
    earlier.add_argument("--first", type=Path)
    earlier.add_argument("--state", type=Path, help="closed snapshot folder containing state.db")
    for name in ("style", "reference-style", "first-style", "baseline-style"):
        parser.add_argument("--" + name, action="append")
    args = parser.parse_args()
    try:
        names = json.loads(args.names.read_text(encoding="utf-8"))
        final = args.final.read_bytes()
        study.require(not args.first_style or args.first)
        study.require(not args.baseline_style or args.baseline)
        if args.baseline:
            result = paired(args.baseline.read_bytes(), final, args.reference.read_bytes(), names,
                            baseline_styles=args.baseline_style, styles=args.style,
                            reference_styles=args.reference_style)
        else:
            if args.state:
                first, middle, repaired, request = verified_run(args.state, final)
            else:
                first = args.first.read_bytes() if args.first else None
                middle = repaired = request = None
            result = compare(final, args.reference.read_bytes(), names, first=first, repaired=repaired,
                             first_request=request, word_repaired=middle,
                             styles=args.style, first_styles=args.first_style, reference_styles=args.reference_style)
            if args.state:
                result["reconstructed"] = ["first", "word_repair", "repair"]
    except (OSError, ValueError, RecursionError, sqlite3.Error, StoreError, render.RenderError, AttributeError,
            TypeError, KeyError, IndexError, OverflowError):
        print('{"error":"invalid_or_unreadable_input"}', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
