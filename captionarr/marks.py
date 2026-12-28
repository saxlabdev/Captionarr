"""Full stops, commas and capitals for long parts that the first hearing wrote without any end of a sentence.

The speech model sometimes falls into a way of writing without full stops. Such a part is heard once more with a short
example of good marks before every window. Only the marks between two words and the capital after them are taken, and only
where both hearings have the same two words side by side. No word is changed, added or removed, and every time stays.
"""

from __future__ import annotations

import difflib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .names import _key, _Token, _tokens
from .recognition import Word
from .repair import CLOSERS, ENDS, Answer, Candidate, Doubt, Question, Reading, Unavailable, _inside

EXAMPLE = "Hello. How are you? I'm fine, thank you. Let's go."  # given like names, so it reaches every window
REASON = "a long part without the end of a sentence was heard again for its marks"
LONG = 40  # words without an end of a sentence that are still left alone
MOST = 240  # seconds of one part, because a speech service takes no more than about 300
AROUND = 0.5  # seconds before and after the words at most
TITLES = {"mr.", "mrs.", "ms.", "dr."}  # they end no sentence


@dataclass(frozen=True)
class Part:
    """Words ``first`` to ``last`` of the first hearing, and the time in which they are heard again."""

    first: int
    last: int
    start: float
    end: float


def _ends(text: str) -> bool:
    return text.rstrip(CLOSERS).endswith(ENDS) and text.lower() not in TITLES


def _stretches(tokens: Sequence[_Token]) -> list[range]:
    """Where more than ``LONG`` words follow each other without an end. The word with the end belongs to it."""
    out, begun = [], 0
    for n, token in enumerate(tokens):
        if _ends(token.text) or n == len(tokens) - 1:
            if n + 1 - begun > LONG:
                out.append(range(begun, n + 1))
            begun = n + 1
    return out


def _short(words: Sequence[Word], tokens: Sequence[_Token], stretch: range) -> list[range]:
    """The stretch, cut at its widest pauses if it takes too long to be heard in one go."""
    out, begun, end = [], stretch.start, stretch.stop

    def start(n):
        return words[tokens[n].first].start

    def pause(n):
        return start(n) - words[tokens[n - 1].last].end

    while words[tokens[end - 1].last].end - start(begun) > MOST:
        near = [n for n in range(begun + 1, end) if start(n) - start(begun) <= MOST]
        late = [n for n in near if start(n) - start(begun) >= MOST / 2]
        cut = max(late, key=pause) if late else near[-1] if near else begun + 1
        if cut >= end:  # one word that is said to last for minutes
            break
        out.append(range(begun, cut))
        begun = cut
    return [*out, range(begun, end)]


def parts(words: Sequence[Word]) -> tuple[Part, ...]:
    """What to hear again, in order."""
    tokens, out = _tokens(words), []
    for stretch in _stretches(tokens):
        numbers = range(tokens[stretch.start].first, tokens[stretch.stop - 1].last + 1)
        if any(words[n].start is None for n in numbers):
            continue
        for piece in _short(words, tokens, stretch):
            first, last = tokens[piece.start].first, tokens[piece.stop - 1].last
            start, end = words[first].start - AROUND, words[last].end + AROUND
            if first and (before := words[first - 1].end) is not None:
                start = max(start, min(words[first].start, (before + words[first].start) / 2))
            if last + 1 < len(words) and (after := words[last + 1].start) is not None:
                end = min(end, max(words[last].end, (words[last].end + after) / 2))
            if out:
                start = max(start, out[-1].end)
            if start < end:
                out.append(Part(first, last, start, end))
    return tuple(out)


def doubts(
    first: Sequence[Word], second: Sequence[Word], heard: Sequence[Part], taken: Iterable[Reading] = ()
) -> tuple[Doubt, ...]:
    """Every word of the first hearing that gets other marks or another capital.

    ``second`` are the words of these parts, each in the piece of sound with the number of its part. ``taken`` are the
    corrections of words: nothing around one is changed, because a word can have one decision only."""
    fixed = {n for one in taken for n in range(one.first, one.last + 1)}
    out = []
    for number, part in enumerate(heard):
        a = [t for t in _tokens(first) if part.first <= t.first and t.last <= part.last]
        b = _tokens([w for w in second if w.chunk == number])
        out += _of_part(a, b, fixed)
    return tuple(out)


def _of_part(a: Sequence[_Token], b: Sequence[_Token], fixed: set[int]) -> list[Doubt]:
    # Where the second hearing has no ends either, its commas are no better than those that are there.
    bare = {n for stretch in _stretches(b) for n in stretch}
    texts = [list(_inside(t.text)) for t in a]
    matcher = difflib.SequenceMatcher(None, [_key(t.text) for t in a], [_key(t.text) for t in b], autojunk=False)
    for i, j, size in matcher.get_matching_blocks():
        for i, j in zip(range(i, i + size - 1), range(j, j + size - 1), strict=True):
            here, after = _inside(b[j].text), _inside(b[j + 1].text)
            if j in bare or not here[1] or not after[1] or fixed & {*_numbers(a[i]), *_numbers(a[i + 1])}:
                continue
            texts[i][2], texts[i + 1][:2] = here[2], after[:2]
    return [
        Doubt(t.first, t.last, REASON, (Candidate("".join(new), "marks"),))
        for t, new in zip(a, texts, strict=True)
        if "".join(new) != t.text
    ]


def _numbers(token: _Token) -> range:
    return range(token.first, token.last + 1)


class Marks:
    """A ``repair.Chooser`` without a model, for the doubts above. The comparison has decided already."""

    name = "marks of a second hearing 1"

    def choose(self, question: Question) -> Answer:
        if len(question.candidates) != 1 or question.candidates[0].source != "marks":
            raise Unavailable
        return Answer(0, "both hearings have the same words here")
