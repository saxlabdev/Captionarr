"""Has a language model correct the lines that were heard, ten at a time, with the translation beside them.

    chosen       makes the :class:`Writer` of this installation, or says what is missing
    Writer       asks for all lines of an episode and keeps the answers as decisions of :mod:`captionarr.repair`
    spent        what was paid since a moment

The instructions and the form of the question are from DubTitlerr (GPL-3.0, SaxxyToo/DubTitlerr at 68154488:
pipeline/repair_batch.py). So are the hints about single words, see :mod:`captionarr.alike`. The model never sees captions of the dub. An answer is taken if it is not much longer or
shorter than the line. Everything else stays as heard.

Every request is in ``paid_request`` before it is sent, with the most that it can cost. An answer replaces that by its
price. Without an answer the amount counts as spent, because nobody knows. See docs/PROVIDERS.md.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from . import alike, online, recognition, render, repair
from .access import Access, Refused
from .sharing import OPENROUTER, Sharing
from .store import Store, _writing

KEY = "CAPTIONARR_REPAIR_KEY"  # names the file with the key
MODEL = "qwen/qwen4-35b-a3b"
NAME = f"{MODEL} lines-2"  # raise the number when the instructions or the check change
PRICE = {"prompt": 0.06, "completion": 0.37}  # dollars for a million tokens, at most
ANSWER = 1024  # tokens
GROUP = 10  # lines in one request
MEANT = 300  # characters of the translation beside one line
SHORT, LONG = 0.6, 1.5  # times the length of the line
DAY = 86400.0
LIMITS = (("an episode", None, 0.05), ("a day", DAY, 2.0), ("30 days", 30 * DAY, 10.0))  # dollars
TRIES, REST = 3, 5.0  # for a request that surely was not billed, and seconds between
LOST = 2  # so often a request may stay without an answer before its lines are left as heard
TIMEOUT = 120.0
USUAL = 0.003  # dollars for one episode of 25 minutes, as measured

RULES = """You repair numbered speech-recognition (ASR) lines from one episode of an English dub.

Rules for every line:
- Fix run-together sentences, missing punctuation, missing capitalisation at a sentence
  start, and obviously garbled ordinary words.
- Change a proper noun only when it is a clear misspelling of a REF spelling listed with
  that line.
- Never insert a name that is not already in the line. Keep wording and length almost
  identical.
- A line that needs no fix comes back EXACTLY as given.
- A REF line is a DIFFERENT translation of the same moment. Use it only to confirm a name
  or a garbled word. Never copy its wording and never include it in your output.

Output one JSON array, one object per input line, in input order, nothing else:
[{"i": 1, "line": "<corrected line>"}, {"i": 2, "line": "<corrected line>"}]
"""

PAIRS = """
A ? line lists words on that line that may be misheard: "heard" / "sounds like" (from the REF). Decide by sense:
write the second word when the line only makes sense with it, and keep the first when the line is fine as it is.
Most of these are fine as they are.
"""
ABSENT = """
A N line gives names the REF has and the line does not. The dub often leaves a name out, so most lines are fine.
Write the name only in place of a word on the line that is that name misheard. Never add it.
"""


class Stopped(Exception):
    """No line can be repaired now, and it would be the same for the next video. ``reason`` is a fixed word."""

    WHY = {
        "repair_key": "the key for OpenRouter is missing or not valid",
        "repair_off": "OpenRouter has to be allowed first, on the page Access of this library",
        "repair_credit": "the account at OpenRouter has no credit left",
        "repair_limit": "the spending limit for the repair is reached",
        "repair_away": "OpenRouter does not answer now",
    }

    def __init__(self, reason: str):
        super().__init__(self.WHY[reason])
        self.reason = reason


@dataclass(frozen=True)
class Line:
    """One subtitle as it would be shown, and the words of the transcript that it stands for."""

    first: int
    last: int
    text: str = field(repr=False)
    meant: str = field(repr=False)


def lines(words, cues: Sequence[render.Cue], translation: Iterable[repair.Line]) -> list[Line]:
    out, translation = [], list(translation)
    for cue in cues:
        said = [words[n] for n in cue.words if words[n].start is not None]
        start = min((w.start for w in said), default=cue.start / 100)
        end = max((w.end for w in said), default=cue.end / 100)
        meant = " ".join(" ".join(x.text.split()) for x in translation if x.end > start and x.start < end)
        out.append(Line(min(cue.words), max(cue.words), " ".join(cue.lines), meant[:MEANT]))
    return out


def question(group: Sequence[Line], names: Iterable[str], marks: Sequence[alike.Marks] = ()) -> str:
    """``marks`` are of the same lines. What none of them has is not explained either."""
    rules = RULES + PAIRS * any(m.pairs for m in marks) + ABSENT * any(m.absent for m in marks)
    rows = [rules, f"Correct spellings (verification only, not a list to insert): {', '.join(names)}.", "",
            "LINES (format: <n> | line, <n>R| reference):"]  # fmt: skip
    for n, one in enumerate(group, 1):
        rows.append(f"{n} | {one.text}")
        if one.meant:
            rows.append(f"{n}R| {one.meant}")
        mark = marks[n - 1] if marks else alike.Marks()
        if mark.absent:
            rows.append(f"{n}N| " + ", ".join(mark.absent))
        if mark.pairs:
            rows.append(f"{n}?| " + "; ".join(f'"{heard}" / "{word}"' for heard, word in mark.pairs))
    return "\n".join(rows) + "\n"


def answers(text: str, count: int) -> list[str] | None:
    """The lines of an answer, or ``None`` if it is not whole."""
    found = re.search(r"\[.*\]", text, re.DOTALL)
    try:
        rows = json.loads(found.group()) if found else None
        by = {row["i"]: " ".join(row["line"].split()) for row in rows}
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return None
    if len(rows) != count or any(type(n) is not int for n in by) or set(by) != set(range(1, count + 1)):
        return None
    return [re.sub(r"^\d+\s*[RN?]?\s*\|\s*", "", by[n]) for n in range(1, count + 1)]


def taken(line: str, answer: str) -> bool:
    """Whether the answer is another text, and one that can be this line."""
    return bool(
        answer and answer != line and SHORT <= len(answer) / len(line) <= LONG
        and repair._storable(answer) and answer.isprintable()
    )  # fmt: skip


def most(asked: str) -> float:
    """The most that a request can cost. A token is at least one byte."""
    return (len(asked.encode("utf-8", "replace")) * PRICE["prompt"] + ANSWER * PRICE["completion"]) / 1e6


def spent(store: Store, since: float = 0.0, transcript: int | None = None) -> float:
    sql = "SELECT total(coalesce(cost, held)) FROM paid_request WHERE created >= ? AND (? IS NULL OR transcript = ?)"
    return store._one(sql, since, transcript, transcript)[0]


class Writer:
    def __init__(self, sharing: Sharing, key: str, pause: Callable[[float], object] = time.sleep):
        self.sharing, self._key, self.pause = sharing, key, pause

    def ready(self) -> None:
        """Raises :class:`Stopped` if the permission is missing. Nothing is sent."""
        if not self.sharing.allows(OPENROUTER):
            raise Stopped("repair_off")

    def decide(self, store: Store, transcript: int, asked: Sequence[Line], names: Sequence[str]) -> list[int]:
        """The decisions for the lines that are to be read differently. What was answered before is not asked again."""
        out, marks = [], alike.marks(asked, names)  # of all lines, because the ones before and after count
        groups = [asked[k : k + GROUP] for k in range(0, len(asked), GROUP)]
        questions = [question(asked[k : k + GROUP], names, marks[k : k + GROUP]) for k in range(0, len(asked), GROUP)]
        texts: list[str | None] = []
        for one in questions:  # one without text is left for the end, but two in a row are an outage
            outage = bool(texts) and texts[-1] is None
            texts.append(self._answer(store, transcript, one, outage))
        if None in texts:
            self.pause(REST)
        for group, one, text in zip(groups, questions, texts, strict=True):
            if text is None:
                text = self._answer(store, transcript, one)
            said = answers(text, len(group))
            for one, text in zip(group, said or (), strict=False):
                if taken(one.text, text):
                    out.append(_keep(store, transcript, one, text))
        return out

    def _answer(self, store: Store, transcript: int, asked: str, outage: bool = False) -> str | None:
        """An answer that is kept, or a new one, or "" if it was lost too often. ``None`` is one that came without text.
        In an ``outage``, or if it is the second question for these lines, the run stops instead."""
        for left in reversed(range(TRIES)):
            number, kept = _reserve(store, transcript, asked)
            if number is None:
                return kept
            try:
                text, cost = self._send(asked)
            except Refused:
                _settle(store, number, 0.0)
                raise Stopped("repair_off") from None
            except online.Unanswered as no:
                if no.sent if no.status is None else no.status == 408 or no.status >= 500:  # it may have been billed
                    raise Stopped("repair_away") from None
                _settle(store, number, 0.0)
                if no.status in (401, 402, 403):
                    raise Stopped("repair_credit" if no.status == 402 else "repair_key") from None
                if not left:
                    raise Stopped("repair_away") from None
                self.pause(REST)
                continue
            if text is None:  # an error in place of an answer, or an empty one
                if outage or _unanswered(store, transcript, asked) >= LOST:
                    raise Stopped("repair_away")
                _settle(store, number, most(asked))  # it came, so nobody has to wait for it
                return None
            _settle(store, number, cost, text)
            return text
        raise AssertionError("not reached")

    def _send(self, asked: str) -> tuple[str | None, float | None]:
        body = {
            "model": MODEL, "messages": [{"role": "user", "content": asked}], "temperature": 0, "max_tokens": ANSWER,
            "reasoning": {"enabled": False}, "usage": {"include": True},
            "provider": {"max_price": PRICE, "data_collection": "deny"},
        }  # fmt: skip
        data = online.get(self.sharing, OPENROUTER, "/api/v1/chat/completions", body, "application/json", post=True,
                          key=self._key, timeout=TIMEOUT)  # fmt: skip
        try:
            said = json.loads(data)
            text, cost = said["choices"][0]["message"]["content"], said.get("usage", {}).get("cost")
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
            return None, None
        if said.get("error") or not isinstance(text, str) or not text.strip() or not repair._storable(text):
            return None, None
        known = type(cost) in (int, float) and 0 <= cost < float("inf")
        return text, float(cost) if known else None


def _reserve(store: Store, transcript: int, asked: str) -> tuple[int | None, str]:
    """Notes what the request can cost before it is sent, if every limit has room for it. Without a number nothing is to
    be sent: there is an answer already, or it was lost too often. All in one step, so two at once never pay twice."""
    held = most(asked)
    with _writing(store.db):
        now = time.time()  # not before: another one may have written while this one waited
        rows = store._all(
            "SELECT answer, cost, created FROM paid_request WHERE transcript = ? AND model = ? AND question = ?",
            transcript, MODEL, asked,
        )
        if kept := [r["answer"] for r in rows if r["answer"] is not None]:
            return None, kept[0]
        if any(r["cost"] is None and abs(now - r["created"]) < TIMEOUT for r in rows):  # it may still be answered
            raise Stopped("repair_away")
        if _unanswered(store, transcript, asked) >= LOST:
            return None, ""
        for _, since, limit in LIMITS:
            used = spent(store, transcript=transcript) if since is None else spent(store, now - since)
            if used + held > limit:
                raise Stopped("repair_limit")
        number = store._add(
            "INSERT INTO paid_request (transcript, model, question, held, created) VALUES (?, ?, ?, ?, ?)",
            transcript, MODEL, asked, held, now,
        )  # fmt: skip
        return number, ""


def _unanswered(store: Store, transcript: int, asked: str) -> int:
    """How often these lines were asked for without an answer. What was surely not billed does not count."""
    return store._one(
        "SELECT count(*) FROM paid_request WHERE transcript = ? AND model = ? AND question = ?"
        " AND answer IS NULL AND cost IS NOT 0", transcript, MODEL, asked,
    )[0]  # fmt: skip


def _settle(store: Store, number: int, cost: float | None, answer: str | None = None) -> None:
    """Without a price the reserved amount goes on counting."""
    with _writing(store.db):
        store.db.execute("UPDATE paid_request SET cost = ?, answer = ? WHERE id = ?", (cost, answer, number))


def _keep(store: Store, transcript: int, one: Line, text: str) -> int:
    asked = json.dumps({repair.LINE: one.text, "translation": one.meant}, sort_keys=True, ensure_ascii=False)
    key = (transcript, one.first, one.last, asked, NAME)
    with _writing(store.db):
        row = store._one(
            "SELECT id FROM decision WHERE transcript = ? AND first = ? AND last = ? AND question = ? AND chooser = ?"
            " AND text = ? AND result = 'replaced'", *key, text,
        )  # fmt: skip
        return row["id"] if row else store._add(
            "INSERT INTO decision (transcript, first, last, question, chooser, result, text, why, created)"
            " VALUES (?, ?, ?, ?, ?, 'replaced', ?, 'the line was repaired', ?)", *key, text, time.time(),
        )  # fmt: skip


def shown(store: Store, transcript: int, decisions: Iterable[int], layout: render.Layout,
          duration: float) -> list[render.Cue]:  # fmt: skip
    """Every line, also those that are left out later, so that the words of each are one range."""
    words = recognition.words_of(store, transcript)
    return render.cues(render.shown(words, readings=repair.readings(store, transcript, decisions)), layout, duration)


def chosen(state, environ: Mapping[str, str] = os.environ) -> Writer:
    """``state`` is the folder whose page Access has the permission. Raises :class:`Stopped` if something is missing."""
    try:
        key = pathlib.Path(environ.get(KEY, "")).read_text("ascii").strip()
    except (OSError, ValueError):
        key = ""
    if not re.fullmatch(r"[!-~]{8,500}", key):
        raise Stopped("repair_key")
    if not os.path.isfile(os.path.join(state, "access.db")):  # do not make one only to find nothing in it
        raise Stopped("repair_off")
    writer = Writer(Sharing(Access(state), (OPENROUTER,)), key)
    writer.ready()
    return writer
