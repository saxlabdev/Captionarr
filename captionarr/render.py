"""Turns words into a finished subtitle file: which words share a subtitle, when it shows, and its lines.

One pass groups the words and one pass times them. Every cue keeps the numbers of its words in the transcript, so a
new layout never touches a word or the time it was spoken. Nothing here reads or writes a file, the database or the
network; ``publish`` alone writes subtitles.

Display times are whole hundredths of a second, as ASS stores them, so what is checked is what is shown.
"""

from __future__ import annotations

import difflib
import hashlib
import itertools
import json
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from decimal import Decimal

from . import breaks
from .recognition import INSIDE, Word, joined
from .repair import Reading

VERSION = 15  # raise it when the same words and layout give another file

# In hundredths of a second.
LEAD = 22  # a subtitle may appear this long before its first word when nothing is in the way,
LATE = 12  # and at least this long before it when the previous one is still up
LINGER = 30  # it stays this long after its last word,
SECOND = 100  # for at least a second where there is room,
HOLD = 80  # and up to this long after its last word when it could not be read otherwise
DELAY = 50  # the most a start moves later so that a short one before it can be seen
FLICKER = 50  # display gaps shorter than half a second, at any picture rate
LONGEST = 700
ROW_LEAD = 175  # how early a moved continuation row may appear before its first word
ROW_LIMIT = 400  # maximum combined exposure after moving a full row
VISIBLE = 5  # crowded words get at least this
READ = 20  # characters a second
LONG_PAUSE = 2.0  # seconds of confirmed silence before a delayed answer
LEFT = 0.08  # seconds of a word that stay when its quiet beginning is skipped

# What a recogniser writes where nobody speaks, mostly over music. People say it too, so the words alone prove nothing.
STOCK = frozenset({
    "you", "thank you", "thank you very much", "thank you so much", "thanks for watching", "thank you for watching",
    "thank you so much for watching", "please subscribe",
})  # fmt: skip

# A subtitle with one of these is left out wherever it stands. The list and the rule of ``_stuck`` are from DubTitlerr
# (GPL-3.0, SaxxyToo/DubTitlerr at 68154488: data/hallucination_blocklist.txt and pipeline/hallucination.py).
UNSAID = re.compile(
    r"amara\.org|(thank you|thanks) for watching[.!]*\s*$|thanks for your support[.!]*\s*$|please subscribe"
    r"|subscribe to (the|our|my) channel|like and subscribe|see you (in the )?next (video|time)"
    r"|subtitles by|captions? by|transcri(bed|ption) by|translated by|^\W*this video is a derivative work"
    r"|^\W*original script:|^\W*i.?m sorry for the (poor quality|lack of subtitles)\W*$|copyright|\bwww\.|http"
    r"|^\W*to be continued\W*$|we.?ll be right back"
    r"|[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff9d]",  # Japanese script, which an English dub has no use for
    re.IGNORECASE,
)
STUCK = 10  # times in a row. People repeat a phrase up to 7 times, and a recogniser that is stuck 13 times or more

# Songs are heard as speech. Where the translation is silent for long and the recogniser was unsure too, it is left out.
# Either one alone would also take real speech. In seconds, except ``UNSURE`` and ``ENOUGH``.
SILENCE = 20.0  # without a translated line, at least
EDGE = 1.0  # at both ends of it stays
APART = 15.0  # between two subtitles begins another passage
UNSURE = 0.7  # the mean confidence of the words of a passage, below which it goes
AROUND = 0.3  # its words begin at most this far outside its subtitles
ENOUGH = 50  # lines, or the translation is too short to say anything by its silence, or by what it puts together

DASHED = re.compile(r"(?:^|\s)[-–—]\s?[\"'A-Z]")  # one who speaks, in a line that two share


class RenderError(Exception):
    pass


@dataclass(frozen=True)
class Shown:
    """Text to show, the numbers of the words it stands for, and when they were spoken."""

    text: str = field(repr=False)
    start: float
    end: float
    words: tuple[int, ...]
    voice: object = None  # who speaks, if known; only a change matters
    joins: bool = False  # it is the rest of the word before


@dataclass(frozen=True)
class Layout:
    width: int = 42
    fps: float = 24000 / 1001
    opening: float = 2.0  # seconds. ``invented`` leaves stock phrases out by it, and 0 leaves none out

    def frames(self, count: int) -> int:
        return math.ceil(count * 100 / self.fps - 1e-9)


@dataclass(frozen=True)
class Cue:
    start: int
    end: int
    lines: tuple[str, ...] = field(repr=False)
    words: tuple[int, ...]


def picture_end(duration: float) -> int:
    """Last whole hundredth of the picture, from the difference of two millisecond timestamps."""
    # Discard subtraction noise before truncating. 263.931 - 0.021 is just below 263.91 in binary.
    return int(Decimal(str(round(duration, 6))) * 100)


def revision(layout: Layout = Layout(), *, duration: float | None = None, silent: Sequence[tuple] = (),
             voice: tuple = (), together: Sequence[tuple] = ()) -> str:  # fmt: skip
    """The ``render`` stage of ``planner.Stages``. ``voice`` is what :func:`voice.revision` gave."""
    values = asdict(layout)
    if voice:  # as below
        values["voice"] = voice
    if silent:  # a video without any keeps its file
        values["silent"] = silent, SILENCE, EDGE, APART, UNSURE, AROUND, ENOUGH
    if together:
        values["together"] = together, breaks.TOGETHER, breaks.SEPARATE, breaks.NEAR
    # Preserve existing revisions unless the old calculation could have clipped the last cue differently.
    if duration is not None and (limit := picture_end(duration)) != int(duration * 100):
        values["picture_end"] = limit
    text = json.dumps({"version": VERSION, "weights": breaks.WEIGHTS, **values}, sort_keys=True)
    return f"ass-{VERSION}-" + hashlib.sha256(text.encode()).hexdigest()[:16]


def phrases(words: Sequence[Word]) -> list[range]:
    """The numbers of the words, divided at each end of a sentence and each pause of a second."""
    out, begun = [], 0
    for n, word in enumerate(words):
        after = words[n + 1] if n + 1 < len(words) else None
        pause = after is None or None in (word.end, after.start) or after.start - word.end >= 1
        if pause or word.text.rstrip(" \"'”’")[-1:] in {".", "!", "?", "…"}:
            out.append(range(begun, n + 1))
            begun = n + 1
    return out


def invented(words: Sequence[Word], opening: float) -> frozenset[int]:
    """The numbers of the words before the first line that nobody said, as far as this can tell. They stay in the store.

    Such a phrase is a whole one of ``STOCK``, and ``opening`` seconds or more pass before the first word that belongs
    to none. Later ones stay, whoever said them. Never all words of a video."""
    before: list[range] = []
    for part in phrases(words):
        said = re.sub(r"[^a-z' ]", "", " ".join(words[n].text for n in part).lower())
        if " ".join(said.split()) in STOCK:
            before.append(part)
            continue
        first, out = words[part[0]].start, set()
        for one in before:
            end = words[one[-1]].end
            if opening and None not in (first, end) and first - end >= opening:
                out.update(one)
        return frozenset(out)
    return frozenset()


def without(text: Iterable[Shown], gone: frozenset[int]) -> list[Shown]:
    """What is left when these words are not shown. A reading that also stands for another word stays."""
    return [one for one in text if not gone.issuperset(one.words)]


def silences(lines: Iterable[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
    """Where a translation has no line for ``SILENCE`` or longer, from the start and end of each of its lines."""
    lines, out, last = sorted(lines), [], 0.0
    if len(lines) < ENOUGH:
        return ()
    for start, end in (*lines, (math.inf, math.inf)):
        if start - last >= SILENCE:
            out.append((last + EDGE, start - EDGE))
        last = max(last, end)
    return tuple(out)


def together(lines: Iterable[tuple[float, float, str]]) -> tuple[tuple[float, float], ...]:
    """When a line of the translation is up that one person says, from the start, end and text of each of its lines.
    Sentences in one such line belong together. Two dashes are two people, who stay apart."""
    lines = sorted(lines)
    return tuple((a, b) for a, b, text in lines if len(DASHED.findall(text)) < 2) if len(lines) >= ENOUGH else ()


def _sung(words: Sequence[Word], made: Sequence[Cue], silent: Iterable[tuple[float, float]]) -> list[Cue]:
    """The subtitles of the passages in these silences of the translation that the recogniser was unsure about."""
    out = []
    for first, last in silent:
        passages: list[list[Cue]] = []
        for cue in made:
            if first <= cue.start / 100 and cue.end / 100 <= last:
                if passages and (cue.start - passages[-1][-1].end) / 100 < APART:
                    passages[-1].append(cue)
                else:
                    passages.append([cue])
        for one in passages:
            start, end = one[0].start / 100 - AROUND, one[-1].end / 100 + AROUND
            sure = [w.confidence for w in words if None not in (w.start, w.confidence) and start <= w.start <= end]
            if sure and sum(sure) / len(sure) < UNSURE:
                out += one
    return out


def _stuck(text: Sequence[Shown]) -> list[Shown]:
    """Of a phrase of 2 to 6 words that comes ``STUCK`` times in a row or more, only the first, to the end of its
    sentence. A single word stays, because people do shout a name that often."""
    keys = [" ".join(re.findall(r"[a-z0-9]+", one.text.lower())) for one in text]
    out: list[Shown] = []
    i = 0
    while i < len(text):
        for size in range(2, 7):
            j = i + size
            while j < len(text) and keys[j] == keys[j - size]:
                j += 1
            if j - i >= size * STUCK and all(keys[i : i + size]) and len(set(keys[i : i + size])) > 1:
                ends = (n for n in range(size, 2 * size) if breaks.ends_sentence(text[i + n - 1].text))
                out.extend(text[i : i + next(ends, size)])
                i = j
                break
        else:
            out.append(text[i])
            i += 1
    return out


def _heard(words: Sequence[Word], readings: Iterable[Reading], voices: Mapping[int, object] | None, unvoiced):
    """The numbers of the words that have a voice, and everything else as if only those had been heard.

    A reading of a whole line was made without the others. Any other that stands for one of them goes with it."""
    kept = [n for n in range(len(words)) if n not in unvoiced]
    new, left = {n: k for k, n in enumerate(kept)}, []
    for one in readings:
        there = [new[n] for n in range(one.first, one.last + 1) if n in new]
        if there and (one.line or len(there) == one.last + 1 - one.first):
            left.append(replace(one, first=there[0], last=there[-1]))
    return kept, [words[n] for n in kept], left, {new[n]: v for n, v in (voices or {}).items() if n in new}


def shown(
    words: Sequence[Word], voices: Mapping[int, object] | None = None, readings: Iterable[Reading] = (),
    unvoiced: frozenset[int] = frozenset(),
) -> list[Shown]:  # fmt: skip
    """The words of a transcript as heard, or as :func:`repair.readings` says. ``voices`` says who speaks, by number.

    Words without a time share out the time between their neighbours. A reading of as many words takes the time of each.
    One of more or fewer words is kept together, over the time of all the heard ones. ``unvoiced`` are not shown."""
    if unvoiced:
        kept, some, readings, voices = _heard(words, readings, voices, unvoiced)
        return [replace(one, words=tuple(kept[n] for n in one.words)) for one in shown(some, voices, readings)]
    voices = voices or {}
    if words and all(w.start is None for w in words):
        raise RenderError("no word has a time, so nothing can be placed")
    out: list[Shown] = []
    joins = joined(words)
    i = 0
    while i < len(words):
        z = i
        while z < len(words) and words[z].start is None:
            z += 1
        if z == i:
            z, spans = i + 1, [(words[i].start, words[i].end)]
        else:
            low = out[-1].end if out else words[z].start
            high = max(low, words[z].start) if z < len(words) else low
            sizes = [len(w.text) + 1 for w in words[i:z]]
            edges = [low + (high - low) * sum(sizes[:k]) / sum(sizes) for k in range(len(sizes) + 1)]
            spans = list(itertools.pairwise(edges))
        for n, (start, end) in zip(range(i, z), spans, strict=True):
            out.append(Shown(" ".join(words[n].text.split()), start, end, (n,), voices.get(n), joins[n]))
        i = z
    readings = sorted(readings, key=lambda r: r.first, reverse=True)  # from the end, so earlier places stay right
    for one in (r for r in readings if not r.line):
        heard, parts = out[one.first : one.last + 1], one.text.split()
        if len(parts) == len(heard):
            read = [replace(h, text=part, joins=False) for h, part in zip(heard, parts, strict=True)]
        else:
            numbers = tuple(n for h in heard for n in h.words)
            read = [Shown(one.text, heard[0].start, max(h.end for h in heard), numbers, heard[0].voice)]
        read[0] = replace(read[0], joins=heard[0].joins and read[0].text[:1] in INSIDE)
        out[one.first : one.last + 1] = read
    for one in (r for r in readings if r.line):
        here = [n for n, x in enumerate(out) if one.first <= x.words[0] and x.words[-1] <= one.last]
        if here:
            out[here[0] : here[-1] + 1] = _reworded(out[here[0] : here[-1] + 1], one.text)
    return out


def _reworded(heard: Sequence[Shown], text: str) -> list[Shown]:
    """The words of a line as ``text`` has them. Words that stay keep their time, and a new one takes that of the word in
    its place. Every number of a word stays with one of them."""
    items: list[Shown] = []
    for one in heard:
        if items and one.joins:
            last = items[-1]
            items[-1] = replace(last, text=last.text + one.text, end=max(last.end, one.end), words=last.words + one.words)
        else:
            items.append(one)
    owner = [n for n, one in enumerate(items) for _ in one.text.split()]
    was, now = [part for one in items for part in one.text.split()], text.split()
    parts: list[list[str]] = [[] for _ in items]
    reach = list(range(len(items)))
    for kind, i, j, k, z in difflib.SequenceMatcher(None, was, now, autojunk=False).get_opcodes():
        if j - i == z - k:
            for n in range(j - i):
                parts[owner[i + n]].append(now[k + n])
        elif kind != "delete":
            at = owner[i] if kind == "replace" else owner[max(i - 1, 0)]
            parts[at] += now[k:z]
            reach[at] = max(reach[at], owner[j - 1] if kind == "replace" else at)
    out: list[Shown] = []
    spare: tuple[int, ...] = ()
    for n, one in enumerate(items):
        if parts[n]:
            end = max([one.end, *(items[m].end for m in range(n + 1, reach[n] + 1) if not parts[m])])
            joins = not out and one.joins and parts[n][0][:1] in INSIDE
            out.append(replace(one, text=" ".join(parts[n]), end=end, words=spare + one.words, joins=joins))
            spare = ()
        elif out:
            out[-1] = replace(out[-1], words=out[-1].words + one.words)
        else:
            spare += one.words
    return out


def _whole(text: Sequence[Shown], width: int) -> list[Shown]:
    """Puts split words together again, up to what one line and one subtitle can hold."""
    out: list[Shown] = []
    for one in text:
        last = out[-1] if out else None
        if last and one.joins and one.voice in (None, last.voice) and len(last.text + one.text) <= width:
            end = max(last.end, one.end)
            if (end - last.start) * 100 <= LONGEST:
                out[-1] = replace(last, text=last.text + one.text, end=end, words=last.words + one.words)
                continue
        out.append(one)
    return out


def _lines(part: Sequence[Shown], layout: Layout, *, final: bool = False) -> tuple[str, ...] | None:
    """Two voices get a line and a dash each; three never share a subtitle."""
    sides: list[list[str]] = [[]]
    voice = None
    for one in part:
        if one.voice is not None and voice not in (None, one.voice):
            sides.append([])
        voice = voice if one.voice is None else one.voice
        sides[-1].append(one.text)
    if len(sides) == 1:
        # A repair can put a whole phrase on one speech clock. It must stay
        # in one cue, but its display rows can still break at word boundaries.
        if final and len(part) == 1 and layout.width < len(part[0].text) <= 2 * layout.width + 1:
            words = part[0].text.split()
            if " ".join(words) == part[0].text:
                return breaks.dialogue_lines(words, layout.width)
        wrap = breaks.dialogue_lines if final else breaks.lines
        return wrap(sides[0], layout.width)
    both = tuple("- " + " ".join(side) for side in sides)
    return both if len(both) == 2 and max(map(len, both)) <= layout.width else None


def _times(spans: list[tuple[int, int]], sizes: list[int], layout: Layout, end_of_video: int | None):
    """Shows each one from just before its first word until it can be read, in order and never two at once."""
    gap, least, near = layout.frames(2), layout.frames(20), layout.frames(12)
    starts, ends = [], []
    for i, (first, last) in enumerate(spans):
        start = max(0, first - LEAD, ends[-1] + gap if ends else 0)
        end = max(last + LINGER, start + SECOND, min(start + math.ceil(sizes[i] * 100 / READ), last + HOLD))
        end = min(end, start + LONGEST)
        if i + 1 < len(spans):
            following = spans[i + 1][0] - LATE
            room = max(following, min(start + least + gap, following + DELAY)) - gap
            end = min(end, room)
        starts.append(start)
        ends.append(max(end, start + VISIBLE))
    for i in range(len(spans) - 1):
        if gap < starts[i + 1] - ends[i] < near:  # a gap this short only flickers
            ends[i] = max(ends[i], min(starts[i + 1] - gap, starts[i] + LONGEST))
    limit = end_of_video
    for i in reversed(range(len(spans) if limit is not None else 0)):
        if ends[i] <= limit:
            break
        ends[i], starts[i] = limit, min(starts[i], limit - VISIBLE)
        limit = starts[i] - gap
    if starts and starts[0] < 0:
        raise RenderError("the video is too short for its words")
    return list(zip(starts, ends, strict=True))


def _initial_cues(text: Sequence[Shown], layout: Layout, duration: float | None = None,
                  together: Sequence[tuple[float, float]] = ()):
    """Return the initial display plan and its original speech groups in parallel."""
    text = _whole([one for one in text if one.text], layout.width)
    if not text:
        return [], []

    def fits(i, j):
        spoken = max(one.end for one in text[i:j]) - text[i].start
        return spoken * 100 <= LONGEST and _lines(text[i:j], layout) is not None

    chosen = breaks.choose(
        [one.text for one in text], [(one.start, one.end) for one in text],
        2 * layout.width + 1, fits, together,
    )  # fmt: skip
    parts = [text[i:j] for i, j in chosen]
    laid = [_lines(part, layout, final=True) or (part[0].text,) for part in parts]
    spans = [(round(p[0].start * 100), round(max(one.end for one in p) * 100)) for p in parts]
    times = _times(spans, [len(" ".join(x)) for x in laid], layout, None if duration is None else picture_end(duration))
    made = [
        Cue(start, end, rows, tuple(n for one in part for n in one.words))
        for (start, end), rows, part in zip(times, laid, parts, strict=True)
    ]
    return made, parts


def cues(
    text: Sequence[Shown], layout: Layout = Layout(), duration: float | None = None,
    together: Sequence[tuple[float, float]] = (),
) -> list[Cue]:  # fmt: skip
    """``duration`` is the length of the video in seconds; nothing is shown after it. ``together`` is what
    :func:`together` gave for the translation."""
    return _planned(text, layout, duration, together)[0]


def _reading_time(cue, minimum, speed):
    return max(minimum, math.ceil(100 * sum(map(len, cue.lines)) / speed))


def _planned(text, layout, duration, together):
    """Keep the displayed units with the plan for final-only pause handling."""
    made, parts = _initial_cues(text, layout, duration, together)
    gap = layout.frames(2)
    minimum = max(84, layout.frames(20))  # at least 5/6 second on the ASS clock
    for i in range(len(made) - 1):
        left, right = made[i], made[i + 1]
        space = right.start - left.end
        if gap < space < FLICKER:
            # Twelve frames can be only 200 ms. Close the remaining short gaps
            # without delaying the next cue or exceeding the speech tail budget.
            target = right.start - gap
            offset = max(word.end for word in parts[i])
            if target <= left.start + LONGEST and (target - HOLD) / 100 <= offset:
                made[i] = replace(left, end=target)
        if space != gap:
            continue
        # Only borrow from the next cue's lead. Both edges must move toward speech.
        needed = _reading_time(left, minimum, READ)
        shift = needed - (left.end - left.start)
        if not 0 < shift <= LATE or needed > LONGEST:
            continue
        reserve = _reading_time(right, minimum, 17)
        if right.end - right.start - shift < reserve:
            continue
        offset = max(word.end for word in parts[i])
        onset = min(word.start for word in parts[i + 1])
        if offset > onset or (left.end + shift) / 100 > offset or (right.start + shift) / 100 > onset:
            continue
        made[i] = replace(left, end=left.end + shift)
        made[i + 1] = replace(right, start=right.start + shift)
    return made, parts


def _pause(start, stop):
    """Remove subtraction noise at pause thresholds without snapping to frames."""
    return round(start - stop, 9)


def _finish_phrases(cues, by_words, words, layout):
    """Give a rushed phrase its ending when a stronger pause opens the next clause."""
    gap = layout.frames(2)
    for i in range(len(cues) - 1):
        left, right = cues[i:i + 2]
        if (right.start - left.end != gap
                or 100 * sum(map(len, left.lines)) <= READ * (left.end - left.start)):
            continue
        # A pause split or a previous move is final. Never bridge an omission.
        a, b = by_words.get(left.words), by_words.get(right.words)
        if not a or not b:
            continue
        units = a + b
        if any(len(x.words) != 1 or x.voice != a[0].voice or x.joins
               or words[x.words[0]].start is None or words[x.words[0]].end is None for x in units):
            continue
        if any(y.words[0] != x.words[0] + 1 or y.start < x.end or _pause(y.start, x.end) >= .5
               for x, y in zip(units, units[1:])):
            continue
        if breaks.ends_sentence(a[-1].text) or a[-1].text.endswith((",", ";", ":", "—", "–")):
            continue
        # Usually move at most three words. At a conjunction only move a
        # complete continuation row, and only if lead recovery cannot suffice.
        row = breaks.starts_clause(b[0].text)
        if row and (b[0].text not in ("and", "but") or len(left.lines) != 1 or len(right.lines) != 2
                    or len(left.lines[0]) * 100 <= READ * (left.end - left.start + LATE)
                    or _pause(b[0].start, left.start / 100) > ROW_LEAD / 100):
            continue
        limit = len(b) - 3 if row else min(3, len(b) - 3)
        old_pause = _pause(b[0].start, a[-1].end)
        for n in range(1, limit + 1):
            previous = b[n - 2] if n > 1 else a[-1]
            if _pause(b[n - 1].start, previous.end) >= .1 or breaks.ends_sentence(b[n - 1].text):
                break
            pause = _pause(b[n].start, b[n - 1].end)
            if not breaks.starts_clause(b[n].text) or pause < max(.1, round(old_pause + .05, 9)):
                continue
            end = math.ceil(b[n - 1].end * 100 - 1e-8)
            onset = math.floor(b[n].start * 100 + 1e-8)
            start = max(end + gap, onset - LATE)
            if start > onset or start <= right.start:
                continue
            before = _lines(a + b[:n], layout, final=True)
            after = _lines(b[n:], layout, final=True)
            if not before or not after:
                continue
            if row and (before != left.lines + right.lines[:1] or after != right.lines[1:]
                        or start - gap - left.start > ROW_LIMIT):
                continue
            minimum = max(84, layout.frames(20))
            first, second = start - gap - left.start, right.end - start
            if (not minimum <= first <= LONGEST or second < minimum
                    or 100 * sum(map(len, before)) > READ * first
                    or 100 * sum(map(len, after)) > 17 * second):
                continue
            cues[i] = Cue(left.start, start - gap, before, left.words + right.words[:n])
            cues[i + 1] = Cue(start, right.end, after, right.words[n:])
            break


def _recover_lead(cues, by_words, words, layout):
    """After reflow, use even a partial reading-time gain when both edges approach speech."""
    gap = layout.frames(2)
    minimum = max(84, layout.frames(20))
    for i in range(len(cues) - 1):
        left, right = cues[i:i + 2]
        if right.start - left.end != gap:
            continue
        needed = _reading_time(left, minimum, READ) - (left.end - left.start)
        spare = right.end - right.start - _reading_time(right, minimum, 17)
        if min(needed, spare) <= 0:
            continue
        # Leave splits, clause moves and omissions alone. Inferred times cannot
        # establish that the next line really has unused lead.
        if (left.words not in by_words or right.words not in by_words
                or left.words[-1] + 1 != right.words[0]
                or any(words[k].start is None or words[k].end is None for k in left.words + right.words)):
            continue
        offset = max(words[k].end for k in left.words)
        onset = min(words[k].start for k in right.words)
        if offset > onset:
            continue
        shift = min(needed, spare, LATE, LONGEST - (left.end - left.start),
                    math.floor(offset * 100 + 1e-8) - left.end,
                    math.floor(onset * 100 + 1e-8) - right.start)
        if shift > 0:
            cues[i] = replace(left, end=left.end + shift)
            cues[i + 1] = replace(right, start=right.start + shift)


def _resume_after_pause(cues, words, layout):
    """Avoid previewing a separate answer when the full cue fits from speech onset."""
    minimum = max(84, layout.frames(20))
    for i in range(1, len(cues)):
        previous, cue = cues[i - 1], cues[i]
        if cue.start - previous.end < FLICKER or previous.words[-1] + 1 != cue.words[0]:
            continue
        if any(words[k].start is None or words[k].end is None for k in previous.words + cue.words):
            continue
        stop = max(words[k].end for k in previous.words)
        onset = min(words[k].start for k in cue.words)
        if _pause(onset, stop) < LONG_PAUSE:
            continue
        start = math.ceil(onset * 100 - 1e-8)
        if cue.start < start and cue.end - start >= _reading_time(cue, minimum, 17):
            cues[i] = replace(cue, start=start)


def _pause_split(cue, part, words, layout, limit):
    """Keep a delayed answer out of the preceding dialogue. All pieces must fit."""
    if len(part) < 2 or any(x.voice not in (None, part[0].voice) for x in part):
        return [cue]
    if any(words[n].start is None or words[n].end is None for n in cue.words):
        return [cue]
    # Use source times, including words absorbed by a repair. Never divide a
    # repaired unit or infer silence from the end of an overlapping word.
    groups = []
    previous = stop = None
    for i, unit in enumerate(part):
        onset = min(words[n].start for n in unit.words)
        offset = max(words[n].end for n in unit.words)
        if previous is not None and onset < previous:
            return [cue]
        if stop is None or _pause(onset, stop) >= LONG_PAUSE:
            groups.append((i, onset))
        previous = onset
        stop = offset if stop is None else max(stop, offset)
    if len(groups) == 1:
        return [cue]

    result = []
    for n, (i, onset) in enumerate(groups):
        last = n + 1 == len(groups)
        j = len(part) if last else groups[n + 1][0]
        section = part[i:j]
        rows = _lines(section, layout, final=True)
        if not rows:
            return [cue]
        ids = tuple(k for unit in section for k in unit.words)
        start = cue.start if not n else math.ceil(onset * 100 - 1e-8)
        offset = math.ceil(max(words[k].end for k in ids) * 100 - 1e-8)
        need = max(84, layout.frames(20), math.ceil(100 * sum(map(len, rows)) / READ))
        end = max(start + need, cue.end if last else offset + LINGER)
        if (end > limit or end - start > LONGEST or end < offset or end > offset + HOLD
                or (result and start - result[-1].end < max(FLICKER, layout.frames(2)))):
            return [cue]
        result.append(Cue(start, end, rows, ids))
    return result


def finished(
    words: Sequence[Word], readings: Iterable[Reading] = (),
    layout: Layout = Layout(), duration: float | None = None, voices: Mapping[int, object] | None = None,
    silent: Sequence[tuple[float, float]] = (), unvoiced: frozenset[int] = frozenset(),
    together: Sequence[tuple[float, float]] = (), *, omissions: dict[int, str] | None = None,
) -> tuple[list[Cue], frozenset[int]]:  # fmt: skip
    """The subtitles of a transcript without what nobody said, as far as this can tell, and the numbers of the words that
    were left out for it. They stay in the store. ``silent`` and ``together`` are what :func:`silences` and
    :func:`together` gave for the translation, and ``unvoiced`` what :func:`voice.find` gave.
    If supplied, replace the contents of ``omissions`` with the filter that removed each original word index.
    These are filter decisions, not evidence that the words were absent from the audio."""
    if omissions is not None:
        omissions.clear()
    if unvoiced:
        kept, some, readings, voices = _heard(words, readings, voices, unvoiced)
        inner = {} if omissions is not None else None
        made, gone = finished(some, readings, layout, duration, voices, silent, together=together, omissions=inner)
        if omissions is not None:
            omissions.update(dict.fromkeys(unvoiced, "voice"))
            omissions.update((kept[n], inner[n]) for n in gone)
        return [replace(c, words=tuple(kept[n] for n in c.words)) for c in made], unvoiced | {kept[n] for n in gone}
    if not words:
        return [], frozenset()
    text = shown(words, voices, readings)
    after_opening = without(text, invented(words, layout.opening))
    said = _stuck(after_opening)
    gone = {n for one in text for n in one.words} - {n for one in said for n in one.words}
    made, parts = _planned(said, layout, duration, together)
    kept = [cue for cue in made if not UNSAID.search(" ".join(cue.lines))]
    if omissions is not None:
        # A single reading may cover several words. Count a word only once it has no surviving reading.
        remaining = {n for one in after_opening for n in one.words}
        omissions.update((n, "repeat" if n in remaining else "opening") for n in gone)
    sung = _sung(words, kept, silent)
    if omissions is not None:
        before_song = {n for cue in kept for n in cue.words}
    kept = [cue for cue in kept if cue not in sung]
    gone.update({n for cue in made for n in cue.words} - {n for cue in kept for n in cue.words})
    if omissions is not None:
        for n in gone:
            omissions.setdefault(n, "song" if n in before_song else "stock")
    # Apply only after all omission decisions. Grouping for the repair writer,
    # song detection and stock phrase filtering stays unchanged.
    by_words = {cue.words: part for cue, part in zip(made, parts, strict=True)}
    final = []
    picture = picture_end(duration) if duration is not None else math.inf
    for i, cue in enumerate(kept):
        limit = picture
        if i + 1 < len(kept):
            # Preserve existing short gaps. A longer tail must not create flicker.
            latest = kept[i + 1].start - max(FLICKER, layout.frames(2))
            limit = min(limit, max(cue.end, latest))
        part = by_words[cue.words]
        # Never split a multiword unit or move a particle between speakers.
        if len(cue.lines) == 2 and all(x.voice == part[0].voice and " " not in x.text for x in part):
            rows = breaks.particle_lines(cue.lines, layout.width)
            if rows != cue.lines:
                cue = replace(cue, lines=rows)
        final.extend(_pause_split(cue, part, words, layout, limit))
    _finish_phrases(final, by_words, words, layout)
    _recover_lead(final, by_words, words, layout)
    _resume_after_pause(final, words, layout)
    return final, frozenset(gone)


HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, \
StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Dialogue,Arial,52,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2.5,0.8,2,60,60,60,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _clock(t: int) -> str:
    return f"{t // 360000}:{t // 6000 % 60:02}:{t // 100 % 60:02}.{t % 100:02}"


def _plain(line: str) -> str:
    """Words are never commands: a brace would start one, and a backslash could."""
    return line.replace("\\", "\\\u2060").replace("{", "\\{").replace("}", "\\}")


def ass(shown_cues: Sequence[Cue]) -> bytes:
    rows = (
        f"Dialogue: 0,{_clock(c.start)},{_clock(c.end)},Dialogue,,0,0,0,," + r"\N".join(map(_plain, c.lines))
        for c in shown_cues
    )
    return (HEADER + "".join(row + "\n" for row in rows)).encode()
