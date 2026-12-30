"""Lines are repaired by a paid service, within limits, and everything uncertain stays as heard. All dialogue is made up."""

import contextlib
import json
import pathlib
import random
import tempfile
import threading
import time
import unittest
import urllib.error
from unittest import mock

from captionarr import online, recognition, render, repair, rewrite
from captionarr.access import Access, Refused
from captionarr.recognition import Word
from captionarr.rewrite import Line, Stopped, Writer
from captionarr.sharing import OPENROUTER
from captionarr.store import Store, _writing
from tests.test_recognition import Fresh

TEXT = "Tell Orrun the bridge is close. Nobody went a cross it. Run! We leave at dawn, all of us."
HEARD = [Word(" " + w, n * 0.5, n * 0.5 + 0.4, 0.9) for n, w in enumerate(TEXT.split())]
KEY = "made-up-key-123456"


def answered(*texts, cost=0.0001):
    rows = json.dumps([{"i": n, "line": t} for n, t in enumerate(texts, 1)])
    return json.dumps({"choices": [{"message": {"content": rows}}], "usage": {"cost": cost}}).encode()


class Case(Fresh):
    def setUp(self):
        super().setUp()
        self.transcript = self.heard(words=HEARD)
        self.sent, self.says, self.pauses = [], [], []
        patch = mock.patch.object(online, "get", self.get)
        patch.start()
        self.addCleanup(patch.stop)
        self.writer = Writer(mock.Mock(), KEY, self.pauses.append)
        self.lines = [Line(0, 5, "Tell Orrun the bridge is close.", "Say it to Orrin."), Line(6, 10, "Nobody went a cross it.", "")]

    def get(self, sharing, share, path, query, accept, **how):
        self.assertEqual((share, how["key"], how["post"]), (OPENROUTER, KEY, True))
        self.assertEqual(self.store._one("SELECT count(*) FROM paid_request WHERE held > 0 AND answer IS NULL")[0] > 0, True)
        self.sent.append(query)
        said = self.says.pop(0)
        if isinstance(said, Exception):
            raise said
        return said

    def decide(self, lines=None):
        return self.writer.decide(self.store, self.transcript, lines or self.lines, ["Orrin"])

    def paid(self):
        return [tuple(r) for r in self.store._all("SELECT cost, answer IS NOT NULL FROM paid_request ORDER BY id")]


class Asking(Case):
    def test_an_answer_becomes_decisions_and_is_not_paid_twice(self):
        self.says = [answered("Tell Orrin the bridge is closed.", "Nobody went across it.")]
        ids = self.decide()
        self.assertEqual(repair.readings(self.store, self.transcript, ids), [
            repair.Reading(0, 5, "Tell Orrin the bridge is closed.", True), repair.Reading(6, 10, "Nobody went across it.", True),
        ])  # fmt: skip
        self.assertEqual((self.decide(), len(self.sent)), (ids, 1))
        self.assertEqual(self.paid(), [(0.0001, 1)])
        self.assertEqual(recognition.words_of(self.store, self.transcript), HEARD)
        asked = self.sent[0]["messages"][0]["content"]
        self.assertIn("1 | Tell Orrun the bridge is close.\n1R| Say it to Orrin.\n1N| Orrin\n1?| \"Orrun\" / \"Orrin\"\n2 | Nobody went a cross it.\n", asked)
        self.assertIn(": Orrin.\n", asked)
        self.assertEqual(self.sent[0]["provider"], {"max_price": rewrite.PRICE, "data_collection": "deny"})

    def test_the_hints_are_in_the_question_that_is_sent(self):
        self.lines = [Line(0, 5, "Tell them the brige is close.", "Orrin has to know: the bridge!"), self.lines[1]]
        self.says = [answered("Tell them the bridge is close.", "1? | Nobody went across it.")]
        ids = self.decide()
        self.assertEqual([r.text for r in repair.readings(self.store, self.transcript, ids)], ["Tell them the bridge is close.", "Nobody went across it."])
        asked = self.sent[0]["messages"][0]["content"]
        self.assertIn('the bridge!\n1N| Orrin\n1?| "brige" / "bridge"\n2 | Nobody', asked)
        self.assertIn(rewrite.PAIRS + rewrite.ABSENT, asked)

    def test_a_name_in_the_line_after_counts_also_in_the_next_request(self):
        lines = [Line(n, n, f"word{n}", "") for n in range(rewrite.GROUP - 1)]
        lines += [Line(20, 20, "He went.", "Orrin went."), Line(21, 21, "Orrin did.", "")]
        self.says = [answered(*(x.text for x in lines[: rewrite.GROUP])), answered("Orrin did.")]
        self.assertEqual((self.decide(lines), len(self.sent)), ([], 2))
        self.assertNotIn("10N|", self.sent[0]["messages"][0]["content"])

    def test_an_answer_that_cannot_be_the_line_is_not_taken(self):
        self.says = [answered("Tell Orrin the bridge is closed, and that nobody can go across it any more.", "Nobody")]
        self.assertEqual(self.decide(), [])
        for text in ("", "Tell Orrun the bridge is close.", "Tell \ud800 the bridge is closed.", "Tell\x00 Orrin the bridge is closed."):
            self.assertFalse(rewrite.taken(self.lines[0].text, text))

    def test_an_answer_of_another_form_changes_nothing_and_is_paid(self):
        for said in ("no", "[]", '[{"i": 1, "line": "x"}]', '[{"i": 1, "line": "x"}, {"i": 1, "line": "y"}]', '[1, 2]',
                     '[{"i": true, "line": "x"}, {"i": 2, "line": "y"}]', '[{"i": 1, "line": 5}, {"i": 2, "line": "y"}]', "[" * 5000 + "]"):  # fmt: skip
            self.assertIsNone(rewrite.answers(said, 2), said[:40])
        self.says = [json.dumps({"choices": [{"message": {"content": "no"}}], "usage": {"cost": 0.001}}).encode()]
        self.assertEqual((self.decide(), self.decide()), ([], []))
        self.assertEqual(self.paid(), [(0.001, 1)])

    def test_ten_lines_in_a_request(self):
        many = [Line(n, n, f"word{n}", "") for n in range(12)]
        self.says = [answered(*(f"word{n}" for n in range(10))), answered("word10", "wort11")]
        (one,) = repair.readings(self.store, self.transcript, self.decide(many))
        self.assertEqual((one.first, one.text, len(self.sent)), (11, "wort11", 2))

    def test_two_at_once_never_pay_twice(self):
        """The second one waits for the first to write. What it then finds is newer than its own question."""
        started, out = threading.Event(), []

        def second():
            with Store(self.root / "state") as store:
                started.set()
                try:
                    out.append(rewrite._reserve(store, self.transcript, "made up"))
                except Stopped as no:
                    out.append(no.reason)

        with _writing(self.store.db):
            other = threading.Thread(target=second)
            other.start()
            started.wait(10)
            time.sleep(0.3)  # it is at the lock now
            self.store._add("INSERT INTO paid_request (transcript, model, question, held, created) VALUES (?, ?, 'made up', 0.001, ?)",
                            self.transcript, rewrite.MODEL, time.time())  # fmt: skip
        other.join(20)
        self.assertEqual(out, ["repair_away"])
        self.assertEqual(self.store._one("SELECT count(*) FROM paid_request")[0], 1)

    def test_a_lost_answer_counts_as_paid_and_is_asked_for_once_more_at_most(self):
        fails = (online.Unanswered("made up", status=s) for s in (None, 408, 502))
        for lost in fails:
            with self.subTest(lost=str(lost)[:20]):
                self.transcript = self.heard(request=recognition.Request("m", str(lost), "r", "en", "", {}, {}), words=HEARD)
                self.sent.clear()
                for _ in range(rewrite.LOST):
                    self.says = [lost]
                    with self.assertRaises(Stopped) as no:
                        self.decide()
                    self.assertEqual(no.exception.reason, "repair_away")
                    with self.assertRaises(Stopped):  # it may still be answered, so nobody asks yet
                        self.decide()
                    self.store.db.execute("UPDATE paid_request SET created = created - ?", (rewrite.TIMEOUT,))
                self.assertEqual((self.decide(), len(self.sent)), ([], rewrite.LOST))
                asked = self.sent[0]["messages"][0]["content"]
                self.assertAlmostEqual(rewrite.spent(self.store, transcript=self.transcript), rewrite.LOST * rewrite.most(asked))
        self.assertEqual(self.pauses, [])

    def many(self, groups):
        return [Line(n, n, f"word{n}", "") for n in range(rewrite.GROUP * (groups - 1) + 1)]

    def good(self, group, groups):
        lines = self.many(groups)[rewrite.GROUP * group :][: rewrite.GROUP]
        return answered(*(x.text.replace("word", "wort") for x in lines))

    def test_an_answer_without_text_is_asked_for_again_after_the_others(self):
        said = lambda text: {"choices": [{"message": {"content": text}}], "usage": {"cost": 0}}
        with mock.patch.object(rewrite, "GROUP", 2):
            want = [r.text for r in repair.readings(self.store, self.transcript, self._all_good())]
            for n, empty in enumerate((None, {"error": {"code": 502}}, said(None), said(""), said(" \n"))):
                with self.subTest(n):
                    empty = b"" if empty is None else json.dumps(empty).encode()
                    self.fresh(str(n))
                    self.says = [self.good(0, 4), empty, self.good(2, 4), empty, self.good(1, 4), self.good(3, 4)]
                    ids = self.decide(self.many(4))
                    self.assertEqual([r.text for r in repair.readings(self.store, self.transcript, ids)], want)
                    self.assertEqual((ids, len(self.sent), self.pauses), (sorted(ids, key=self.first), 6, [rewrite.REST]))
                    asked = [x["messages"][0]["content"] for x in self.sent]
                    self.assertEqual((asked[1], asked[3]), (asked[4], asked[5]))
                    most = rewrite.most(asked[1]) + rewrite.most(asked[3])
                    self.assertAlmostEqual(rewrite.spent(self.store), most + 4 * 0.0001)  # an empty one counts in full
                    self.assertEqual((self.decide(self.many(4)), len(self.sent)), (ids, 6))

    def first(self, number):
        return self.store._one("SELECT first FROM decision WHERE id = ?", number)[0]

    def fresh(self, name):
        self.store.db.execute("DELETE FROM paid_request")
        self.sent.clear(), self.pauses.clear()
        self.transcript = self.heard(request=recognition.Request("m", name, "r", "en", "", {}, {}), words=HEARD)

    def _all_good(self):
        self.says = [self.good(n, 4) for n in range(4)]
        return self.decide(self.many(4))

    def later(self):
        self.store.db.execute("UPDATE paid_request SET created = created - ?", (rewrite.TIMEOUT,))

    def test_two_answers_in_a_row_without_text_stop_the_run(self):
        """That is an outage. It must not use up the lines of an episode in a moment."""
        with mock.patch.object(rewrite, "GROUP", 2):
            self.says = [b"{}", b"{}"]
            for _ in range(2):  # the second one may still be waited for
                with self.assertRaises(Stopped) as no:
                    self.decide(self.many(3))
                self.assertEqual((no.exception.reason, self.says, self.pauses), ("repair_away", [], []))
                self.says = [self.good(0, 3)]
            self.later()
            self.says = [self.good(1, 3), self.good(2, 3)]
            self.assertEqual((len(self.decide(self.many(3))), len(self.sent)), (5, 5))

    def test_lines_without_text_twice_stop_the_run_and_then_stay_as_heard(self):
        self.says = [b"{}", b"{}"]
        with self.assertRaises(Stopped):
            self.decide()
        self.assertEqual((len(self.sent), self.pauses), (2, [rewrite.REST]))
        with self.assertRaises(Stopped):
            self.decide()
        self.later()
        self.assertEqual((self.decide(), len(self.sent)), ([], rewrite.LOST))

    def test_an_answer_that_was_lost_before_counts_with_an_empty_one(self):
        self.says = [online.Unanswered("made up", status=502)]
        with self.assertRaises(Stopped):
            self.decide()
        self.later()
        self.says = [online.Unanswered("made up", status=429)] * 2 + [b"{}"]
        with self.assertRaises(Stopped):  # so that an outage uses up one question at a time
            self.decide()
        self.later()
        self.assertEqual((self.decide(), len(self.sent)), ([], 4))

    def test_what_was_surely_not_billed_is_tried_again_and_costs_nothing(self):
        fails = [online.Unanswered("made up", status=429), online.Unanswered("made up", sent=False)]
        self.says = [*fails, answered(*(x.text for x in self.lines))]
        self.assertEqual((self.decide(), self.pauses), ([], [rewrite.REST] * 2))
        self.assertAlmostEqual(rewrite.spent(self.store), 0.0001)

    def test_what_a_person_has_to_do_is_said_at_once(self):
        for said, reason in ((401, "repair_key"), (403, "repair_key"), (402, "repair_credit"), (None, "repair_off")):
            self.says = [online.Unanswered("made up", status=said) if said else Refused("permission")]
            with self.assertRaises(Stopped) as no:
                self.decide()
            self.assertEqual((no.exception.reason, self.pauses, rewrite.spent(self.store)), (reason, [], 0))

    def test_every_limit_holds_before_anything_is_sent(self):
        room = rewrite.most(rewrite.question(self.lines, ["Orrin"]))
        other = self.heard(request=recognition.Request("m", "other", "r", "en", "", {}, {}), words=HEARD)
        for limit, since, where in ((0.05, 0, self.transcript), (2.0, 86000, other), (10.0, 29 * 86400, other)):
            with self.subTest(limit=limit):
                self.store.db.execute("DELETE FROM paid_request")
                self.store._add("INSERT INTO paid_request (transcript, model, question, held, created) VALUES (?, 'm', 'q', ?, ?)",
                                where, limit - room / 2, time.time() - since)  # fmt: skip
                with self.assertRaises(Stopped) as no:
                    self.decide()
                self.assertEqual((no.exception.reason, self.sent), ("repair_limit", []))
                self.assertEqual(self.store._one("SELECT count(*) FROM paid_request")[0], 1)

    def test_a_price_that_is_not_told_counts_in_full(self):
        for cost in (None, "1", -1, True):
            self.store.db.execute("DELETE FROM paid_request")
            self.says = [answered(*(x.text for x in self.lines), cost=cost)]
            self.decide()
            self.assertGreater(rewrite.spent(self.store), 0.0001)


class Rewording(unittest.TestCase):
    def shown(self, words, *readings):
        return render.shown(words, readings=readings)

    def test_words_that_stay_keep_their_time(self):
        made = self.shown(HEARD, repair.Reading(6, 10, "Nobody went across it.", True), repair.Reading(0, 5, "Tell Orrin the bridge is closed.", True))
        self.assertEqual(" ".join(x.text for x in made[:9]), "Tell Orrin the bridge is closed. Nobody went across")
        self.assertEqual([x.start for x in made[:6]], [w.start for w in HEARD[:6]])
        across = made[8]
        self.assertEqual((across.start, across.end, across.words), (HEARD[8].start, HEARD[9].end, (8, 9)))

    def test_a_line_is_read_after_the_words_in_it(self):
        made = self.shown(HEARD, repair.Reading(1, 1, "Orrin"), repair.Reading(0, 5, "Tell Orrin the bridge is closed.", True))
        self.assertEqual([x.text for x in made[:6]], "Tell Orrin the bridge is closed.".split())

    def test_split_words_are_one(self):
        words = [Word(" It", 0, 0.2), Word("'s", 0.2, 0.3), Word(" clothes.", 0.4, 0.9)]
        made = self.shown(words, repair.Reading(0, 2, "It's closed.", True))
        self.assertEqual([(x.text, x.start, x.end, x.words) for x in made], [("It's", 0, 0.3, (0, 1)), ("closed.", 0.4, 0.9, (2,))])

    def test_no_change_of_a_line_loses_a_word_or_its_order(self):
        chance = random.Random(0)
        for _ in range(3000):
            words = [Word(" " + chance.choice("abcd") + chance.choice(("", ".")), n, n + 0.5) for n in range(chance.randint(1, 9))]
            first = chance.randrange(len(words))
            last = chance.randrange(first, len(words))
            text = " ".join(chance.choice("abcdef") for _ in range(chance.randint(1, 9)))
            made = self.shown(words, repair.Reading(first, last, text, True))
            self.assertEqual([n for x in made for n in x.words], list(range(len(words))))
            said = " ".join(x.text for x in made if first <= x.words[0] <= last)
            self.assertEqual(said, text)
            self.assertEqual([x.start for x in made], sorted(x.start for x in made))
            self.assertTrue(all(x.end > x.start for x in made))


class Choosing(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = pathlib.Path(folder.name)
        self.key = self.state / "openrouter.key"

    def why(self, environ):
        with self.assertRaises(Stopped) as no:
            rewrite.chosen(self.state, environ)
        self.assertNotIn(str(self.state), str(no.exception))
        return no.exception.reason

    def test_it_needs_the_key_and_the_permission(self):
        there = {rewrite.KEY: str(self.key)}
        self.assertEqual((self.why({}), self.why(there)), ("repair_key", "repair_key"))
        for wrong in ("", "two words here", "line\nline-line", "kéy-key-key"):
            self.key.write_text(wrong, "utf-8")
            self.assertEqual(self.why(there), "repair_key")
        self.key.write_text(KEY + "\n")
        self.assertEqual(self.why(there), "repair_off")
        self.assertFalse((self.state / "access.db").exists())
        Access(self.state)
        self.assertEqual(self.why(there), "repair_off")
        with mock.patch.object(Access, "permitted", lambda _, id: id == OPENROUTER.id):
            self.assertIsInstance(rewrite.chosen(self.state, there), Writer)

    def test_the_key_is_in_the_header_and_in_no_message(self):
        sharing, seen = mock.Mock(), []
        sharing.sending = lambda share: contextlib.nullcontext()
        fails = (urllib.error.HTTPError("https://x", 500, KEY, {}, None), urllib.error.URLError(KEY), TimeoutError(KEY))
        for fail, (status, sent) in zip(fails, ((500, True), (None, False), (None, True)), strict=True):
            opener = mock.Mock()
            opener.open = lambda request, timeout, fail=fail: (seen.append(request), (_ for _ in ()).throw(fail))
            with mock.patch("urllib.request.build_opener", return_value=opener), self.assertRaises(online.Unanswered) as no:
                online.get(sharing, OPENROUTER, "/api", {}, "application/json", post=True, key=KEY)
            self.assertNotIn(KEY, str(no.exception) + repr(no.exception))
            self.assertEqual((no.exception.status, no.exception.sent), (status, sent))
            self.assertEqual(seen[-1].get_header("Authorization"), "Bearer " + KEY)
            self.assertNotIn(KEY, seen[-1].full_url)
