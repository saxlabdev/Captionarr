"""C44: a library goes on by itself, as far as a person said so. Everything is made up."""

import contextlib
import fcntl
import functools
import hashlib
import io
import itertools
import os
import pathlib
import shutil
import sqlite3
import tempfile
import unittest
from unittest import mock

from captionarr import folders, jobs, library, lookup, online, orders, presence, remote, rewrite, sharing, store as st
from captionarr.migrations import MIGRATIONS, ORDERS
from captionarr.store import Store, StoreError
from tests import test_demonstrate_episode as made
from tests.test_make_subtitles import ONE, TWO, Case
from tools import provision_model, run_library as tool


class Enough(Exception):
    """The worker would wait now."""


class Running(Case):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for name, picture in (("d", "indigo"), ("e", "coral"), ("f", "khaki")):  # a video belongs to one episode only
            made.episode(cls.made / f"{name}.mkv", picture=picture)

    def setUp(self):
        super().setUp()
        self.store = Store(self.state)
        self.addCleanup(self.store.close)
        self.said, self.asked = [], 0
        self.words = []  # what the dashboard would show
        self.worker = self.start()

    def start(self, out="", **more):
        def ears(names=()):
            self.asked += 1
            return self.listener

        return tool.Worker(self.store, self.state, str(self.out) if out == "" else out, ears, self.said.append,
                           shows=self.words.append, **more)  # fmt: skip

    def turns(self, worker=None, most=20):
        """As many turns as there are until it would wait. Gives what was said."""
        self.said.clear()
        with mock.patch.object(library, "SETTLED", 0.0), contextlib.redirect_stderr(io.StringIO()):
            for _ in range(most):
                if not (worker or self.worker).turn():
                    break
            else:
                self.fail("it goes round in circles")
        for private in (made.SECRET, "Lanterns", "Vacant", str(self.top)):
            self.assertNotIn(private, "".join(self.said))
        return self.said

    def give(self, answer, show=None):
        return orders.give(self.store, answer, "a test", show)

    def show(self, title):
        return next(f.show for f in library.files(self.store) if title in f.path)

    def test_without_an_answer_nothing_happens(self):
        with mock.patch.object(library, "sweep", side_effect=AssertionError):
            self.assertEqual(self.turns(), ["Waiting for an answer: sample or all"])
            self.assertEqual(self.turns(), [])  # said once
            self.assertEqual(self.turns(self.start()), ["Waiting for an answer: sample or all"])  # as after a restart
        self.assertEqual((self.listener.heard, self.out.exists()), (0, False))

    def test_the_folder_list_is_not_read_while_nothing_is_to_do(self):
        """A disk that sleeps is left asleep, apart from one look at the start."""
        (self.top / "empty").mkdir()
        library.add(self.store, self.top / "empty", "anime")
        with mock.patch.object(folders, "offer") as offer, mock.patch.object(folders, "drop_gone", return_value=0) as drop:
            self.turns()
            self.turns()
            self.assertEqual((offer.call_count, drop.call_count), (1, 1))
            self.give("all")
            self.turns()
            self.assertGreater(offer.call_count, 1)
            self.assertGreater(drop.call_count, 1)

    def test_a_folder_that_is_gone_does_not_keep_a_sample_waiting(self):
        for one in self.videos[:3]:  # so nothing is ready
            library.choose(self.store, "off", "a test", show=self.show(one.name.split(" - ")[0]))
        gone = self.top / "gone"
        gone.mkdir()
        library.add(self.store, gone, "anime")
        gone.rmdir()
        self.give("sample")
        self.assertIn("No video is ready for a sample", self.turns())
        self.assertEqual(orders.newest(self.store).end, "nothing_ready")

    def test_what_is_missing_is_said_before_a_sample_is_asked_for(self):
        self.worker.ears = mock.Mock(side_effect=tool.Missing("there is no model"))
        with self.assertRaises(KeyboardInterrupt):
            self.worker.run(mock.Mock(side_effect=KeyboardInterrupt))
        self.assertEqual((self.said, self.words), (["Waiting: there is no model"], ["model"]))
        self.words.clear()
        with mock.patch.object(tool, "_closed", lambda folder: folder == str(self.top)):  # it would be made in there
            self.turns(self.start())
        self.assertEqual((self.words, self.out.exists()), (["closed"], False))

    def test_a_repair_that_is_missing_is_said_on_the_dashboard(self):
        for reason in rewrite.Stopped.WHY:
            self.assertIn(reason, presence.WORDS)
            self.words.clear()
            worker = self.start(writing=mock.Mock(side_effect=rewrite.Stopped(reason)))
            with self.assertRaises(KeyboardInterrupt):
                worker.run(mock.Mock(side_effect=KeyboardInterrupt))
            self.assertEqual(self.words, [reason])
        self.give("all")
        self.words.clear()
        self.turns(self.start(writing=lambda: mock.Mock(decide=mock.Mock(side_effect=rewrite.Stopped("repair_away")))))
        self.assertEqual((self.words[-1], self.out.exists() and list(self.out.rglob("*.ass"))), ("repair_away", []))

    def test_an_episode_that_was_cut_off_goes_on_at_the_next_start(self):
        self.give("sample")

        def killed(*_):  # nothing is given back
            raise SystemExit

        with mock.patch.object(self.listener, "hear", killed), self.assertRaises(SystemExit):
            self.turns()
        states = lambda: [tuple(r) for r in self.store.db.execute("SELECT state, worker FROM job")]  # noqa: E731
        self.assertEqual(states(), [("claimed", tool.WORKER)])
        jobs.recover(self.store, gone="demonstration")
        self.assertEqual(states(), [("claimed", tool.WORKER)])  # that of another program is left alone
        with mock.patch.object(tool, "Whisper", self.recogniser), mock.patch.object(library, "SETTLED", 0.0), \
                contextlib.redirect_stdout(io.StringIO()) as said:  # fmt: skip
            tool.main([str(self.state), str(self.out), "--model", "made up"], wait=mock.Mock(side_effect=KeyboardInterrupt))
        self.assertIn("The sample is there", said.getvalue())

    def test_it_measures_what_a_video_takes(self):
        times = []
        self.worker.timed = lambda step, seconds: times.append((step, seconds >= 0))
        self.give("sample")
        self.turns()
        self.assertEqual(times, [("make", True)])

    def test_a_sample_is_one_subtitle_also_after_a_restart(self):
        self.give("sample")
        self.assertEqual(self.turns()[-1], "Waiting for an answer: sample or all")
        self.assertIn("The sample is there", self.said)
        self.assertEqual((len(self.subtitles()), self.listener.heard), (1, 1))
        done = orders.newest(self.store)
        made_of = next(f.item for f in library.files(self.store) if f.path == str(self.subtitles()[0]))
        self.assertEqual((done.end, done.item, done.open), ("done", made_of, False))
        self.turns(self.start())
        self.assertEqual(len(self.subtitles()), 1)

    def names(self, *refusals):
        """Lets the worker ask a made-up AniList, which first gives these refusals. Notes which titles were asked for,
        and how many videos were heard before."""
        self.now, self.titles, self.refusals = 1e9, [], list(refusals)
        self.broken, self.wait = (), online.LATER  # the shows that fail, and for how long each rests
        self.whole = False  # whether that is a refusal of the service
        self.allowed = mock.MagicMock(allows=lambda share: share == sharing.ANILIST)

        def get(permissions, share, path, query, accept, post=False):
            if not permissions.allows(share):
                raise sharing.Refused("permission")
            if "'" in query["variables"]["title"]:  # the same show once more, with an apostrophe
                return b'{"data": {"Page": {"media": []}}}'
            self.titles.append((query["variables"]["title"], self.listener.heard))
            if self.broken and query["variables"]["title"] in self.broken:
                raise online.Unanswered("made up", self.wait, whole=self.whole)
            if self.refusals and (no := self.refusals.pop(0)):
                raise online.Unanswered("made up", no)
            return b'{"data": {"Page": {"media": []}}}'

        def sleep(seconds):
            self.now += seconds

        ask = functools.partial(lookup.look_up, get=get, clock=lambda: self.now, sleep=sleep)
        due = lookup.due
        for one in (
            mock.patch.object(tool, "_allowed", side_effect=lambda _: self.allowed),
            mock.patch.object(lookup, "look_up", ask),
            mock.patch.object(lookup, "due", lambda store, allowed, _: due(store, allowed, self.now)),
            mock.patch.object(tool.time, "monotonic", lambda: self.now),
        ):
            self.enterContext(one)

    def known(self):
        return {f.show for f in library.files(self.store) if f.show and f.state in ("ready", "waiting")}

    def test_the_names_of_the_whole_library_are_looked_up_before_anything_is_heard(self):
        self.names()
        shows = self.known()
        self.assertGreater(len(shows), 1)
        self.give("all")
        self.turns()
        self.assertEqual([heard for _, heard in self.titles], [0] * len(shows))
        self.assertEqual(self.said[1], f"Looking up the names of {len(shows)} shows first")
        self.assertEqual(self.subtitles(), self.videos[:3])
        self.titles.clear()
        heard = self.listener.heard
        self.put("Another Show", 1, "d")
        self.turns()
        self.assertEqual(self.titles[0], ("Another Show", heard))  # a new one too, and no other again
        self.assertIn("Looking up the names of 1 shows first", self.said)
        self.assertEqual({t for t, _ in self.titles}, {"Another Show"})

    def test_a_refusal_makes_no_subtitle_without_names(self):
        self.names(60)
        self.give("all")
        self.turns()
        self.assertEqual((len(self.titles), self.subtitles(), self.words[-1]), (1, [], "names_away"))
        self.assertEqual(self.turns(), [])  # said once, and nothing is asked meanwhile
        self.assertEqual(len(self.titles), 1)
        self.give("stop")
        self.assertEqual(self.turns(), ["Stopped"])
        self.give("all")
        self.now += 61
        self.turns()
        self.assertEqual(self.subtitles(), self.videos[:3])
        self.assertEqual(len(self.titles), 1 + len(self.known()))

    def test_videos_whose_names_are_there_do_not_wait(self):
        self.names(None, 3600)
        self.give("all")
        self.turns()
        self.assertGreater(len(self.subtitles()), 0)
        self.assertLess(len(self.subtitles()), 3)
        self.assertEqual(self.words[-1], "names_away")

    def test_a_service_that_stays_away_holds_up_nothing_for_ever(self):
        self.names(*[3600] * 9)
        self.give("all")
        self.turns()
        self.now += 3601
        self.turns()
        self.assertEqual((len(self.titles), self.subtitles()), (2, []))
        self.now += 400
        self.turns()
        self.assertEqual((len(self.titles), self.subtitles()), (2, self.videos[:3]))

    def test_a_show_that_always_fails_takes_no_names_from_others(self):
        one, two = "The Lanterns of Sable Harbor", "Vacant Meridian"
        for broken, healthy, refusals in ((one, two, ()), (two, one, ()), (one, two, (60,)), (two, one, (60,)),
                                          (one, two, (60, 60)), (two, one, (60, 60)), (two, one, (3600,))):  # fmt: skip
            with self.subTest(broken=broken, refusals=refusals):
                self.setUp()
                self.names(*refusals)
                self.broken = (broken,)
                self.give("all")
                began = self.now
                while self.now < began + 9000 and len(self.subtitles()) < 3:
                    self.turns()
                    if [t for t, _ in self.titles].count(healthy) <= len(refusals):  # not answered yet
                        self.assertEqual(self.subtitles(), [])
                    self.now += 60
                self.assertEqual(self.subtitles(), self.videos[:3])
                self.assertEqual([t for t, _ in self.titles].count(healthy), len(refusals) + 1)
                self.assertLessEqual([t for t, _ in self.titles].count(broken), 2)  # once an hour

    def test_a_show_is_not_given_up_just_before_its_rest_ends(self):
        for early in (1, 2, 4):
            with self.subTest(early=early):
                self.setUp()
                self.names()
                self.broken, self.wait = ("Vacant Meridian",), online.SOON
                self.give("all")
                began = self.now
                while not self.titles or self.titles[-1][0] != "Vacant Meridian":
                    self.turns()
                    self.now += 61
                self.broken = ()
                until = self.store.db.execute("SELECT max(until) FROM service_rest WHERE service LIKE '% %'").fetchone()[0]
                self.now = until - early
                self.turns()
                self.assertLess(len(self.subtitles()), 3)
                self.now = until + 1
                self.turns()
                self.assertEqual((self.titles[-1][0], self.subtitles()), ("Vacant Meridian", self.videos[:3]))
                self.assertLess(self.now, began + tool.PATIENCE)

    def test_a_show_that_failed_is_asked_after_those_that_did_not(self):
        shows = ("The Lanterns of Sable Harbor", "Vacant Meridian")
        for broken in shows:  # ready again as soon as the service, as with many that fail one after the other
            with self.subTest(broken=broken):
                self.setUp()
                self.names()
                self.broken, self.wait = (broken,), 60
                self.give("all")
                for _ in range(3):
                    self.turns()
                    self.now += 62
                self.assertEqual({title for title, _ in self.titles[:2]}, set(shows))

    def test_a_show_that_is_always_refused_takes_no_names_from_others(self):
        for broken, healthy in itertools.permutations(("The Lanterns of Sable Harbor", "Vacant Meridian")):
            with self.subTest(broken=broken):
                self.setUp()
                self.names()
                self.broken, self.whole = (broken,), True
                self.give("all")
                began = self.now
                while self.now < began + 9000 and len(self.subtitles()) < 3:
                    self.turns()
                    if healthy not in dict(self.titles):
                        self.assertEqual(self.subtitles(), [])
                    self.now += 60
                self.assertEqual(self.subtitles(), self.videos[:3])

    def test_after_a_network_that_was_gone_for_a_while_every_show_gets_its_names(self):
        self.names(1200)  # so a show fails late in the time that its videos wait
        self.give("all")
        began, real = self.now, lookup.look_up

        def look_up(store, permissions, **how):
            def gone(*_, **__):
                raise online.Unanswered("no answer: made up", online.SOON, whole=False)

            return real(store, permissions, **how, **({"get": gone} if began < self.now < began + 3000 else {}))

        self.enterContext(mock.patch.object(lookup, "look_up", look_up))
        while len(self.subtitles()) < 3 and self.now < began + 9000:
            self.turns()
            self.now += 60
        self.assertEqual(self.subtitles(), self.videos[:3])
        self.assertLess(self.now, began + tool.PATIENCE)  # none was made because its time was over
        self.assertEqual({title for title, _ in self.titles[1:]}, {"The Lanterns of Sable Harbor", "Vacant Meridian"})

    def test_a_new_order_waits_for_names_again(self):
        self.names(3600)
        self.give("all")
        self.turns()
        self.give("stop")
        self.turns()
        self.now += 86400
        self.refusals = [3600]
        self.give("all")
        self.turns()
        self.assertEqual((self.subtitles(), self.words[-1]), ([], "names_away"))

    def test_an_answer_clears_what_was_counted_against_a_show(self):
        self.names()
        maker, noted = self.worker._maker(), library.files(self.store)
        maker.allowed, show = self.allowed, min(self.known())
        given = iter([[], [], [(show, "ann", "found")], [], []])
        self.enterContext(mock.patch.object(lookup, "due", lambda *_: {show: 0}))
        self.enterContext(mock.patch.object(lookup, "look_up", lambda *_, **__: iter(next(given))))
        for _ in range(5):
            self.assertIsNone(self.worker._names(maker, noted, []))

    def test_the_show_of_a_video_that_did_not_work_does_not_come_first(self):
        self.names()
        self.give("all")
        firsts = []  # nothing is made, because the names always take the turn
        self.enterContext(mock.patch.object(self.worker, "_names", lambda maker, noted, first: firsts.append(first)))
        self.enterContext(mock.patch.object(library, "SETTLED", 0.0))
        for _ in range(3):  # a video is taken when it was seen twice
            self.worker.turn()
        self.assertEqual(len(firsts[-1]), 3)
        self.worker.left = {self.worker._key("make", one) for one in self.worker._maker().open()}
        self.worker.turn()
        self.assertEqual(firsts[-1], [])

    def test_the_show_of_the_next_video_comes_first(self):
        self.names()
        order = []
        real = lookup.look_up
        self.enterContext(mock.patch.object(lookup, "look_up", lambda *a, **k: order.extend(k["only"]) or real(*a, **k)))
        self.give("all")
        shows = sorted(self.known())
        maker = self.worker._maker()
        maker.allowed = self.allowed
        noted = library.files(self.store)
        self.assertIsNone(self.worker._names(maker, noted, [shows[1], shows[0]]))
        self.assertEqual(order, [shows[1]])

    def test_a_rest_that_ends_meanwhile_gives_no_show_up(self):
        self.names()
        show = min(self.known())
        turns = iter([{show: 0}] * 2 + [{show: 60}] * 9)
        self.enterContext(mock.patch.object(lookup, "due", lambda *_: next(turns)))
        self.enterContext(mock.patch.object(lookup, "look_up", lambda *_, **__: iter(())))
        maker, noted = self.worker._maker(), library.files(self.store)
        maker.allowed = self.allowed
        self.assertIsNone(self.worker._names(maker, noted, []))
        self.assertIsNone(self.worker._names(maker, noted, []))
        self.assertEqual(self.worker._names(maker, noted, []), {show})  # it waits, and is not passed over

    def test_the_wait_of_a_show_starts_again_when_it_was_answered(self):
        self.names()
        show = min(self.known())
        answers = [{show: 60}, {}, {show: 60}]
        self.enterContext(mock.patch.object(lookup, "due", lambda *_: answers.pop(0)))
        maker, noted = self.worker._maker(), library.files(self.store)
        maker.allowed = self.allowed
        self.assertEqual(self.worker._names(maker, noted, []), {show})
        self.now += 9000
        self.assertEqual(self.worker._names(maker, noted, []), set())
        self.assertEqual(self.worker._names(maker, noted, []), {show})

    def test_a_new_order_gives_a_show_that_was_passed_over_another_chance(self):
        self.names()
        with mock.patch.object(lookup, "look_up", lambda *_, **__: iter(())):
            self.give("all")
            self.turns()
            self.assertTrue(self.worker.passed)
        self.give("stop")
        self.turns()
        self.titles.clear()
        self.give("all")
        self.turns()
        self.assertEqual(len(self.titles), len(self.known()))

    def test_a_rest_is_no_reason_to_say_everything_again(self):
        self.names(None, 60)
        self.give("all")
        whole = f"of {len(self.known())} shows have names"
        said = [*self.turns()]
        self.assertNotIn(whole, "".join(said))  # not before all are answered
        self.now += 61
        said += self.turns()
        self.assertEqual(sum("Looking up" in line for line in said), 1)
        self.assertEqual(sum(whole in line for line in said), 1)

    def test_a_stop_is_obeyed_between_two_shows(self):
        self.names()
        self.give("all")
        with mock.patch.object(library, "SETTLED", 0.0):
            self.assertTrue(self.worker.turn())
        self.give("stop")
        self.turns()
        self.assertEqual((len(self.titles), self.subtitles()), (1, []))

    def test_what_cannot_be_asked_for_is_passed_over(self):
        self.names()
        self.enterContext(mock.patch.object(lookup, "look_up", lambda *_, **__: iter(())))
        self.give("all")
        self.turns()
        self.assertEqual(self.subtitles(), self.videos[:3])

    def test_a_permission_that_is_given_later_counts_at_once(self):
        self.names()
        allowed, self.allowed = self.allowed, mock.MagicMock(allows=lambda _: False)
        self.give("all")
        self.turns()
        self.assertEqual(self.titles, [])
        self.allowed = allowed
        self.turns()
        self.assertEqual(len(self.titles), len(self.known()))

    def test_a_sample_waits_only_for_the_names_of_its_show(self):
        self.names()
        self.give("sample")
        self.turns()
        self.assertEqual(len(self.titles), 1)

    def test_a_sample_of_a_show(self):
        self.give("sample", self.show(TWO))
        self.turns()
        self.assertEqual(self.subtitles(), [self.videos[2]])

    def test_all_goes_on_with_what_comes_later_and_stops_when_told(self):
        self.give("all")
        self.assertEqual(self.turns()[-1], "Nothing to do. New videos are found by themselves")
        self.assertEqual(self.subtitles(), self.videos[:3])
        self.put(ONE, 3, "d")
        self.turns()
        self.assertIn("read: ready, no_captions", self.said)
        self.assertEqual(len(self.subtitles()), 4)
        self.give("stop")
        self.put(ONE, 4, "e")
        self.assertEqual(self.turns(), ["Stopped"])
        self.assertEqual(len(self.subtitles()), 4)

    def test_a_stop_is_obeyed_before_the_next_video(self):
        self.give("all")
        with mock.patch.object(library, "SETTLED", 0.0):
            self.assertTrue(self.worker.turn())
        self.give("stop")
        self.turns()
        self.assertEqual(len(self.subtitles()), 1)

    def test_a_video_gets_its_subtitle_before_the_next_is_read(self):
        self.give("all")
        self.turns()
        self.put(ONE, 3, "d")
        self.put(ONE, 4, "e")
        self.turns()
        steps = [line.split(":")[0] for line in self.said]
        self.assertEqual(steps[:4], ["read", "4", "read", "5"])

    def test_one_that_fails_waits_for_a_change_or_an_answer(self):
        self.give("all")
        with mock.patch.object(tool.Maker, "make", return_value="made_up") as make:
            self.turns()
            self.assertEqual(make.call_count, 3)
            self.turns()
            self.assertEqual(make.call_count, 3)
            self.put(TWO, 1, "f")  # another file at the same path
            self.turns()
            self.assertEqual(make.call_count, 4)
            self.give("all")
            self.turns()
            self.assertEqual(make.call_count, 7)

    def test_a_sample_is_given_up_after_three_failures(self):
        self.put(ONE, 3, "d")
        self.give("sample")
        with mock.patch.object(tool.Maker, "make", return_value="made_up") as make:
            self.turns()
        self.assertEqual((make.call_count, orders.newest(self.store).end), (tool.FAILURES, "failed"))

    def test_a_sample_without_a_ready_video_says_so(self):
        self.give("all")
        self.turns()
        self.give("sample")
        self.assertIn("No video is ready for a sample", self.turns())
        self.assertEqual(orders.newest(self.store).end, "nothing_ready")

    def test_a_library_that_is_away_does_not_end_a_sample(self):
        os.rename(self.anime, self.top / "elsewhere")
        self.give("sample")
        self.assertIn("Waiting for videos that are away or still being copied", self.turns())
        self.assertTrue(orders.newest(self.store).open)
        os.rename(self.top / "elsewhere", self.anime)
        self.turns()
        self.assertEqual(len(self.subtitles()), 1)

    def test_a_video_that_cannot_be_read_is_not_tried_in_a_circle(self):
        self.put(ONE, 3, "d")
        self.give("all")
        with mock.patch.object(library, "look", side_effect=StoreError("made up")) as look:
            self.turns()
            self.turns()
        self.assertEqual(look.call_count, 1)

    def test_a_folder_that_cannot_be_written_to_is_said_before_anything_is_heard(self):
        self.give("sample")
        for out in (str(self.out), None):
            with mock.patch.object(tool, "_closed", return_value=True):
                self.assertIn("cannot be written to", self.turns(self.start(out))[-1])
            self.assertEqual((self.listener.heard, orders.newest(self.store).open), (0, True))
        self.turns(self.start(None))
        self.assertEqual(len(list(self.anime.rglob("*.eng.ass"))), 1)

    def test_a_service_that_is_away_is_said_once_and_asked_again(self):
        self.give("all")
        waits, real = [], self.listener.request
        self.listener.request = mock.Mock(side_effect=remote.Away("away"))

        def wait(seconds):
            waits.append(seconds)
            if sum(waits) == 2 * tool.PAUSE:
                self.listener.request = real
            if sum(waits) > 3 * tool.PAUSE:
                raise Enough

        with mock.patch.object(library, "SETTLED", 0.0), self.assertRaises(Enough):
            self.worker.run(wait)
        self.assertEqual(self.said.count("Waiting: the speech service cannot hear now: away"), 1)
        self.assertEqual([w for n, w in enumerate(self.words) if w != self.words[n - 1] or not n],
                         ["service_away", "working", "nothing"])  # fmt: skip
        self.assertEqual(len(self.subtitles()), 3)

    def test_a_key_or_a_clock_that_is_wrong_is_told_from_a_service_that_is_away(self):
        self.give("all")
        told = ((remote.NoKey("made up"), "key"), (remote.Away("refused"), "key"), (remote.Away("clock"), "clock"),
                (remote.Away("busy"), "service_away"), (remote.Broken("made up"), "trouble"), (tool.Refused("permission"), "not_allowed"))  # fmt: skip
        for error, word in told:
            with self.subTest(word=word, error=type(error)), mock.patch.object(self.worker, "turn", side_effect=error), self.assertRaises(Enough):
                self.worker.run(mock.Mock(side_effect=Enough))
            self.assertEqual(self.words[-1], word)
        real, self.listener.hear = self.listener.hear, mock.Mock(side_effect=remote.NoKey("made up"))  # it goes in the middle of the work
        self.turns()
        self.assertEqual((self.words[-1], self.worker.left), ("key", set()))
        self.listener.hear = real
        self.turns()
        self.assertEqual(len(self.subtitles()), 3)

    def broken(self, minutes):
        """Runs with a model that breaks down for so long, and a while after that."""
        waits, real = [], self.listener.hear
        self.listener.hear = mock.Mock(side_effect=RuntimeError(made.SECRET))

        def wait(seconds):
            waits.append(seconds)
            if sum(waits) == minutes * tool.PAUSE:
                self.listener.hear = real
            if sum(waits) > (minutes + 2) * tool.PAUSE:
                raise Enough

        with mock.patch.object(library, "SETTLED", 0.0), self.assertRaises(Enough):
            self.worker.run(wait)
        self.assertEqual([line for line in self.said if made.SECRET in line], [])

    def test_a_model_that_breaks_down_costs_no_video(self):
        self.give("all")
        self.broken(minutes=2)
        self.assertIn("Waiting: the speech model does not run here", self.said)
        self.assertEqual(len(self.subtitles()), 3)
        self.assertGreater(self.asked, 1)  # loaded anew

    def test_a_video_that_always_breaks_the_model_does_not_hold_up_the_others(self):
        self.give("all")
        self.broken(minutes=3)
        self.assertEqual(len(self.subtitles()), 2)

    def test_a_new_answer_is_seen_soon(self):
        waits = []

        def wait(seconds):
            waits.append(seconds)
            if len(waits) == 2:
                self.give("sample")
            if len(waits) > 2:
                raise Enough

        with mock.patch.object(library, "SETTLED", 0.0), self.assertRaises(Enough):
            self.worker.run(wait)
        self.assertEqual((waits, len(self.subtitles())), ([tool.BLINK] * 3, 1))


class Fetching(unittest.TestCase):
    """A model that is missing is fetched, from an imaginary place."""

    def setUp(self):
        self.dir = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.models, self.said, self.words, self.now = self.dir / "models", [], [], 0.0
        size = lambda body: (len(body), hashlib.sha256(body).hexdigest())
        spec = {"repo": "acme/speech", "commit": "0" * 40}
        catalogue = {"small": spec | {"files": {name: size(b"made up") for name in provision_model.NEEDED}},
                     provision_model.LETTERS: spec | {"folder": "onnx/", "files": {"model.onnx": size(b"letters")}}}  # fmt: skip
        self.mirror = self.dir / "mirror/acme/speech/resolve" / ("0" * 40)
        (self.mirror / "onnx").mkdir(parents=True)
        for name in provision_model.NEEDED:
            (self.mirror / name).write_bytes(b"made up")
        (self.mirror / "onnx/model.onnx").write_bytes(b"letters")
        self.fetched = []
        real = provision_model.fetch
        for patch in (mock.patch.dict(provision_model.MODELS, catalogue, clear=True),
                      mock.patch.object(provision_model, "SOURCE", str(self.dir / "mirror")),
                      mock.patch.object(provision_model, "fetch", lambda *a: (self.fetched.append(a[1].name), real(*a))),
                      mock.patch.object(tool, "Whisper", self.whisper),
                      mock.patch.object(tool.time, "monotonic", lambda: self.now)):  # fmt: skip
            self.enterContext(patch)
        self.ears = self.start("small")

    def start(self, name):
        return tool.Local(self.models / name, self.said.append, self.words.append)

    def whisper(self, folder, **how):
        return folder, how

    def test_it_is_fetched_once_with_the_one_for_the_starts(self):
        self.assertEqual(self.ears(names=("Orrin",)), (self.models / "small", {"names": ("Orrin",)}))
        self.assertEqual(sorted(self.fetched), ["config.json", "model.bin", "model.onnx", "tokenizer.json"])
        for name in provision_model.MODELS:
            provision_model.check(name, self.models)
        self.assertEqual((self.words, len(self.said)), (["fetching"] * 2, 2))
        self.start("small")(), self.ears()
        self.assertEqual((len(self.fetched), len(self.said)), (4, 2))
        self.assertNotIn(str(self.dir), "".join(self.said))

    def test_only_the_missing_one_is_fetched(self):
        self.ears()
        shutil.rmtree(self.models / provision_model.LETTERS)
        self.fetched.clear()
        self.start("small")()
        self.assertEqual(self.fetched, ["model.onnx"])

    def test_what_is_there_is_never_replaced(self):
        for name in ("small", provision_model.LETTERS):
            (self.models / name).mkdir(parents=True)
            (self.models / name / "own").write_text("mine")
        self.ears()
        self.assertEqual((self.fetched, self.words), ([], []))

    def test_neither_a_link_nor_an_empty_folder_is_taken_wrongly(self):
        self.models.mkdir()
        (self.models / "small").symlink_to(self.dir / "gone")
        (self.models / provision_model.LETTERS).mkdir()
        self.ears()
        self.assertEqual((self.fetched, (self.models / "small").is_symlink()), (["model.onnx"], True))

    def test_two_never_fetch_into_one_folder_at_once(self):
        (self.models / ".small").mkdir(parents=True)
        (self.models / ".small" / "model.bin.part").write_text("of the other one")
        other = os.open(self.models, os.O_RDONLY)
        fcntl.flock(other, fcntl.LOCK_EX)
        with self.assertRaisesRegex(tool.Missing, "another run"):
            self.ears()
        self.assertEqual(((self.models / ".small" / "model.bin.part").exists(), self.fetched), (True, []))
        os.close(other)
        self.now += tool.REST
        self.ears()
        provision_model.check("small", self.models)

    def test_a_model_that_a_person_puts_there_meanwhile_is_kept(self):
        real = provision_model.fetch

        def meanwhile(url, path, *more):
            real(url, path, *more)
            (self.models / "small").mkdir(exist_ok=True)
            (self.models / "small" / "own").write_text("mine")

        with mock.patch.object(provision_model, "fetch", meanwhile), self.assertRaisesRegex(tool.Missing, "already there"):
            self.ears()
        self.assertEqual((self.models / "small" / "own").read_text(), "mine")
        self.assertFalse((self.models / ".small").exists())

    def test_a_leftover_that_cannot_be_removed_keeps_no_model_from_being_used(self):
        self.ears()
        (self.models / ".small.old").mkdir()
        with mock.patch.object(provision_model, "recover", side_effect=OSError(30, "Read-only file system")):
            self.start("small")()

    def test_a_leftover_is_left_alone_while_another_run_works(self):
        self.ears()
        (self.models / ".small.old").mkdir()
        other = os.open(self.models, os.O_RDONLY)
        self.addCleanup(os.close, other)
        fcntl.flock(other, fcntl.LOCK_EX)
        with self.assertRaisesRegex(tool.Missing, "another run"):
            self.start("small")()
        self.assertTrue((self.models / ".small.old").exists())

    def test_after_a_forced_fetch_that_was_killed_the_old_model_is_used(self):
        for new in (False, True):  # whether the new one was in place, without its record
            with self.subTest(new=new):
                shutil.rmtree(self.models, ignore_errors=True)
                self.start("small")()
                (self.models / "small").rename(self.models / ".small.old")
                if new:
                    (self.models / "small").mkdir()
                    (self.models / "small" / "model.bin").write_text("the new one")
                    (self.models / ".small.json").write_text("{}")
                self.fetched.clear()
                self.start("small")()
                self.assertEqual((self.fetched, (self.models / ".small.old").exists()), ([], False))
                provision_model.check("small", self.models)

    def test_a_folder_that_cannot_be_read_is_said_without_its_path(self):
        with mock.patch.object(provision_model, "missing", side_effect=PermissionError(13, "Permission denied", str(self.dir))):
            with self.assertRaises(tool.Missing) as no:
                self.ears()
        self.assertIn("Permission denied", str(no.exception))
        self.assertNotIn(str(self.dir), str(no.exception))

    def run_it(self, turns=2):
        """The program itself, until it would wait for the last time."""
        said, waits = io.StringIO(), []

        def wait(seconds):
            waits.append(presence.seen(self.dir / "state"))
            self.now += seconds
            if self.now > turns * tool.PAUSE:
                raise KeyboardInterrupt

        real = mock.Mock(side_effect=lambda folder, **how: mock.Mock(device="cuda", request=lambda: None))
        with mock.patch.object(tool, "Whisper", real), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said), \
                mock.patch.object(tool.rewrite, "chosen", return_value=None):  # fmt: skip
            tool.main([str(self.dir / "state"), str(self.dir / "out"), "--model", str(self.models / "small")], wait=wait)
        self.assertNotIn(str(self.dir), said.getvalue())
        return said.getvalue(), waits

    def test_the_program_fetches_it(self):
        said, waits = self.run_it()
        self.assertIn("Fetching the model small", said)
        self.assertNotIn("model", waits)
        provision_model.check("small", self.models)

    def test_the_program_goes_on_waiting_when_it_cannot(self):
        shutil.rmtree(self.mirror)
        said, waits = self.run_it(turns=3)
        self.assertEqual((set(waits), said.count("could not be fetched")), ({"model"}, 1))

    def test_the_program_fetches_nothing_when_another_computer_hears(self):
        with mock.patch.dict(os.environ, {"CAPTIONARR_SPEECH": "http://192.168.1.20:8687"}):
            self.run_it()
        self.assertEqual((self.fetched, self.models.exists()), ([], False))

    def test_a_model_of_ones_own_is_not_looked_for(self):
        self.start("my-own")()
        self.assertEqual(self.fetched, [])

    def test_without_a_card_nothing_is_fetched(self):
        with mock.patch.object(tool, "Whisper", side_effect=tool.Missing("no card")), self.assertRaises(tool.Missing):
            self.ears()
        self.assertEqual(self.fetched, [])

    def test_after_a_failure_it_rests_and_says_the_same(self):
        (self.mirror / "model.bin").write_bytes(b"mad3 up")
        said = []
        for self.now, many in ((0.0, 1), (tool.REST - 1, 1), (tool.REST, 2)):
            with self.assertRaises(tool.Missing) as no:
                self.ears()
            said.append(str(no.exception))
            self.assertEqual(self.fetched.count("model.bin"), many)
        self.assertEqual(len(set(said)), 1)
        self.assertIn("not here yet", said[0])
        self.assertNotIn(str(self.dir), said[0])
        self.assertFalse((self.models / "small").exists())
        (self.mirror / "model.bin").write_bytes(b"made up")
        self.now += tool.REST
        self.ears()
        provision_model.check("small", self.models)

    def test_a_full_disk_is_noticed_before(self):
        with mock.patch.object(provision_model.shutil, "disk_usage", return_value=mock.Mock(free=20)):
            with self.assertRaisesRegex(tool.Missing, "free"):
                self.ears()
        self.assertEqual(self.fetched, [])


class Answers(Case):
    def test_what_is_refused(self):
        with Store(self.state) as store:
            for wrong in (("start", "me", None), ("all", "", None), ("all", "me", 1), ("sample", "me", 99)):
                with self.subTest(wrong), self.assertRaises(StoreError):
                    orders.give(store, *wrong)
            sample = orders.give(store, "sample", "me")
            for wrong in (("done", None), ("failed", 1), ("other", None)):
                with self.subTest(wrong), self.assertRaises(StoreError):
                    orders.end(store, sample, *wrong)
            orders.end(store, sample, "failed")
            for change in ("DELETE FROM library_order_end", "UPDATE library_order SET answer = 'all'"):
                with self.assertRaises(sqlite3.IntegrityError):
                    store.db.execute(change)
            with self.assertRaises(StoreError):
                orders.end(store, orders.give(store, "all", "me"), "failed")

    def test_an_older_version_drops_the_answers_and_nothing_else(self):
        with Store(self.state) as store:
            orders.give(store, "all", "me")
            st.migrate(store.db, store.folder, MIGRATIONS.index(ORDERS) + 1)  # what came later is not asked here
            before = [tuple(r) for r in store.db.execute("SELECT * FROM file")]
            st.migrate(store.db, store.folder, MIGRATIONS.index(ORDERS))
            self.assertEqual([tuple(r) for r in store.db.execute("SELECT * FROM file")], before)
        with Store(self.state) as store:
            self.assertIsNone(orders.newest(store))  # so nothing starts after going back and forth

    def later(self, *steps, more=(), out=None):
        """Starts it with an empty state folder and does one step at every wait. Gives what was said."""
        state, todo, said = self.top / "later", list(steps), io.StringIO()

        def wait(seconds):
            self.assertEqual(seconds, tool.BLINK)
            if not todo:
                raise KeyboardInterrupt
            with Store(state) as store:
                todo.pop(0)(store)

        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.object(tool, "Whisper", self.recogniser):  # fmt: skip
            code = tool.main([str(state), str(out or self.out), "--model", "made up", *map(str, more)], wait=wait)
        self.assertEqual((code, todo), (130, []))
        self.assertNotIn(str(self.top), said.getvalue())
        return said.getvalue().splitlines()[:-1]

    def test_it_makes_an_empty_library_and_counts_once_a_folder_is_named(self):
        """So the web interface can start before there is a folder. Nothing is read without an answer."""
        seen = []
        said = self.later(
            lambda store: seen.append(store.db.execute("SELECT count(*) FROM file").fetchone()[0]),
            lambda store: library.add(store, self.anime, "anime"),
            lambda store: seen.extend((f.reason for f in library.files(store))),
        )
        self.assertEqual(said, [tool.NO_FOLDER, "4 videos", "Waiting for an answer: sample or all"])
        self.assertEqual((seen, self.listener.heard), ([0] + ["still_copying"] * 4, 0))

    def test_a_page_names_one_of_the_folders_that_it_offers(self):
        def choose(store):
            offered = folders.folders(store).offered
            self.assertEqual([f.name for f in offered], [str(self.anime), *(str(p) for p in sorted(self.anime.iterdir()))])
            folders.choose(store, offered[0].number, "anime")

        self.assertIn("4 videos", self.later(choose, lambda store: None, more=("--offer", self.anime)))

    def test_one_that_was_deleted_after_it_was_offered_is_dropped_again(self):
        gone = self.top / "shelf" / "Gone"
        gone.mkdir(parents=True)

        def choose(store):
            number = next(f.number for f in folders.folders(store).offered if f.name == str(gone))
            gone.rmdir()
            folders.choose(store, number, "anime")

        def look(store):
            now = folders.folders(store)
            self.assertEqual((now.named, [f.name for f in now.offered]), ((), [str(gone.parent)]))

        said = self.later(choose, look, more=("--offer", gone.parent))
        self.assertEqual(said, [tool.NO_FOLDER, "A library folder without videos is gone, so it was dropped", tool.NO_FOLDER])

    def test_a_dropped_one_is_no_longer_offered_beside_a_library_that_stays(self):
        gone = self.top / "shelf" / "Gone"
        gone.mkdir(parents=True)

        def choose(store):
            number = next(f.number for f in folders.folders(store).offered if f.name == str(gone))
            gone.rmdir()
            folders.choose(store, number, "anime")

        def look(store):
            now = folders.folders(store)
            self.assertEqual([f.name for f in now.named], [str(self.anime)])
            self.assertEqual([f.name for f in now.offered], [str(gone.parent)])

        self.later(lambda store: library.add(store, self.anime, "anime"), choose, look, more=("--offer", gone.parent))

    def test_the_image_says_which_folder_is_offered(self):
        def look(store):
            self.assertEqual(folders.folders(store).offered[0].name, str(self.anime))

        with mock.patch.dict(os.environ, {"CAPTIONARR_OFFER": str(self.anime)}):
            self.later(look)

    def test_a_folder_that_holds_the_state_or_the_subtitles_is_not_offered(self):
        def look(store):
            names = [f.name for f in folders.folders(store).offered]
            self.assertEqual(names, [str(self.anime), str(self.state)])  # that is another state folder, no longer in use

        self.later(look, more=("--offer", self.top))

    def test_an_empty_folder_is_looked_at_again(self):
        empty = self.top / "empty"
        empty.mkdir()
        library_folder = lambda store: library.add(store, empty, "anime")  # noqa: E731
        film = lambda store: (empty / "Paper Moon - S01E01.mkv").touch()  # noqa: E731
        rest = [lambda store: None] * int(tool.PAUSE / tool.BLINK)
        self.assertIn("1 videos", self.later(library_folder, film, *rest))

    def test_no_subtitles_go_into_a_library_folder_that_was_named_later(self):
        said = self.later(lambda store: library.add(store, self.anime, "anime"), out=self.anime / "out")
        self.assertIn("Waiting: the output folder must not lie in a library folder", said)
        self.assertFalse((self.anime / "out").exists())

    def test_with_an_answer_a_new_folder_is_worked_on_at_once(self):
        said = self.later(lambda store: orders.give(store, "all", "a test"), lambda store: library.add(store, self.anime, "anime"))
        self.assertIn("Waiting for videos that are away or still being copied", said)

    def test_the_command(self):
        def call(*more):
            said = io.StringIO()
            with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                return tool.main([str(self.state), *more], wait=mock.Mock(side_effect=KeyboardInterrupt)), said.getvalue()

        self.assertEqual(call("--answer", "sample"), (0, "noted\n"))
        with mock.patch.object(tool, "Whisper", self.recogniser), mock.patch.object(library, "SETTLED", 0.0):
            code, said = call(str(self.out), "--model", "made up")
        self.assertEqual((code, len(self.subtitles())), (130, 1))
        self.assertIn("The sample is there", said)
        self.assertEqual(call("--answer", "sample", "--show", "99")[0], 1)
        self.assertEqual(call(str(self.anime / "out"), "--model", "made up")[0], 1)
        for wrong in ((), ("a", "--beside", "--model", "m"), ("a", "--answer", "all"), ("--answer", "all", "--show", "1"),
                      ("a",)):  # fmt: skip
            with self.subTest(wrong), self.assertRaises(SystemExit):
                call(*wrong)
