"""Compare listed terms in frozen ASS files. Only aggregate counts are printed.

    python3 -B tools/study_ass_terms.py finished.ass withheld.ass names.json [--first first.ass]

See docs/GLOSSARY.md for exclusions and timing assumptions. Diagnostic only.
"""

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

if __package__:
    from . import score_captions as scorer, study_occurrences as study
else:
    import score_captions as scorer
    import study_occurrences as study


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


def unique_alignment(left, right):
    """Unit edit costs, allowing a diagonal only across overlapping times. Reject any tied best path."""
    if len(left) * len(right) > 250_000:
        return None
    costs = list(range(len(right) + 1))
    back = []
    for i, a in enumerate(left, 1):
        row, steps = [i], bytearray([1])
        for j, b in enumerate(right, 1):
            options = [costs[j] + 1, row[-1] + 1]
            if a.start < b.end and b.start < a.end:
                options.append(costs[j - 1] + (a.key() != b.key()))
            best = min(options)
            steps.append(0 if options.count(best) > 1 else options.index(best) + 1)
            row.append(best)
        costs = row
        back.append(steps)
    i, j = len(left), len(right)
    pairs = []
    while i or j:
        step = back[i - 1][j] if i else 2
        if not step:
            return None
        pairs.append((i - 1 if step != 2 else None, j - 1 if step != 1 else None))
        i -= step != 2
        j -= step != 1
    return pairs[::-1]


def extract(reference, candidate):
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
        elif (pairs := unique_alignment(left, right)) is None:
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


def compare(final, reference, names, *, first=None, styles=None, reference_styles=None, first_styles=None):
    forms, terms = vocabulary(names)
    output, hidden = stream(final, styles, terms)
    early, first_hidden = stream(first, first_styles, terms) if first is not None else ([], None)
    refs, ref_hidden = stream(reference, reference_styles, terms)
    observed, extra, ambiguous, unresolved = extract(refs, output)
    baseline = extract(refs, early)[0] if first is not None else {}
    evidence, answers = [], []
    for index, token in enumerate(word for cue in refs for word in cue):
        if token.term:
            # Both sides now share the unique alignment slot. Never match by cue number.
            slot = dict(ms=[token.start, token.end], words=[index, index + 1])
            answers.append(dict(slot, forms=forms[token.term]))
            evidence.append(dict(slot, first=baseline.get(index), final=observed.get(index)))
    result = study.study([[dict(episode="one", state="delivered", rows=evidence)]],
                         [dict(episode="one", rows=answers)], "characters")["shows"][0]
    result.update(unmatched_output=extra, ambiguous_output=ambiguous, unresolved_by_reason=unresolved,
                  excluded=dict(final=hidden, reference=ref_hidden, first=first_hidden))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("final", "reference", "names"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--first", type=Path)
    for name in ("style", "reference-style", "first-style"):
        parser.add_argument("--" + name, action="append")
    args = parser.parse_args()
    try:
        names = json.loads(args.names.read_text(encoding="utf-8"))
        final = args.final.read_bytes()
        first = args.first.read_bytes() if args.first else None
        result = compare(final, args.reference.read_bytes(), names, first=first, styles=args.style,
                         first_styles=args.first_style, reference_styles=args.reference_style)
    except (OSError, ValueError, RecursionError):
        print('{"error":"invalid_or_unreadable_input"}', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
