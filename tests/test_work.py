"""C44: what the dashboard knows about the work on a library, and whether something works on it. All is made up."""

import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from captionarr import demo, library, orders, presence, work
from captionarr import store as store_module
from captionarr.private import Refused
from captionarr.store import Store, StoreError

ROOT = pathlib.Path(__file__).parents[1]


class Work(unittest.TestCase):
    def setUp(self):
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        demo.fill(self.folder)
        self.store = self.enterContext(Store(self.folder))

    def test_it_counts_and_starts_nothing(self):
        now = work.work(self.store, None)
        self.assertEqual((now.order, now.answer, now.end, now.sample), (0, None, None, None))
        self.assertEqual((now.videos, now.unread, now.ready, now.made), (8, 0, 4, 2))
        self.assertEqual(now.folders, 1)
        self.assertIsNone(orders.newest(self.store))

    def test_the_answers_of_a_person_count(self):
        show = next(f.show for f in library.files(self.store) if f.reason == "captions_doubtful")
        library.choose(self.store, "on", "a test", show=show)
        self.assertEqual(work.work(self.store, None).ready, 5)
        library.choose(self.store, "off", "a test", show=show)
        now = work.work(self.store, None)
        self.assertEqual((now.ready, now.made), (0, 0))

    def test_the_time_for_the_rest(self):
        self.assertIsNone(work.work(self.store, None).hours)
        self.assertEqual(work.work(self.store, None, {"make": 90.0}).hours, 0.05)  # two are left
        self.assertIsNone(work._hours(2, 5, {"make": 90.0}))  # nobody knows how long the unread ones take
        self.assertEqual(work._hours(2, 5, {"read": 60.0, "make": 180.0}), round((7 * 180 + 5 * 60) / 3600, 2))

    def test_the_sample_is_named_when_it_is_there(self):
        work.answer(self.store, "sample", 0)
        orders.end(self.store, orders.newest(self.store), "done", 2)
        now = work.work(self.store, "idle")
        self.assertEqual((now.answer, now.end, now.sample), ("sample", "done", work.Sample(demo.SHOW, 1, "2")))

    def test_an_old_page_can_stop_but_not_start(self):
        work.answer(self.store, "sample", 0)
        for answer in ("sample", "all"):
            with self.assertRaises(Refused) as no:
                work.answer(self.store, answer, 0)
            self.assertEqual(no.exception.reason, "changed")
        work.answer(self.store, "stop", 0)
        self.assertEqual(orders.newest(self.store).answer, "stop")
        work.answer(self.store, "all", orders.newest(self.store).id)
        self.assertEqual(orders.newest(self.store).answer, "all")

    def test_a_stop_at_the_same_moment_is_not_missed(self):
        """The order is compared while nobody else can write, and not before."""
        real = store_module._writing

        def stopped_just_before(db):
            with Store(self.folder) as other, mock.patch.object(orders, "_writing", real):
                orders.give(other, "stop", "a test")
            return real(db)

        with mock.patch.object(orders, "_writing", stopped_just_before), self.assertRaises(Refused):
            work.answer(self.store, "all", 0)
        self.assertEqual(orders.newest(self.store).answer, "stop")


class Presence(unittest.TestCase):
    def setUp(self):
        self.folder = self.enterContext(tempfile.TemporaryDirectory())

    def test_it_is_seen_while_it_is_there(self):
        self.assertIsNone(presence.seen(self.folder))
        with presence.Presence(self.folder) as here:
            for word in presence.WORDS:  # longer and shorter ones after each other
                here.says(word)
                self.assertEqual(presence.seen(self.folder), word)
            with self.assertRaises(ValueError):
                here.says("a name")
        self.assertIsNone(presence.seen(self.folder))

    def test_one_that_has_only_just_started_is_no_trouble(self):
        with presence.Presence(self.folder) as here:
            os.ftruncate(here.file, 0)
            self.assertEqual(presence.seen(self.folder), "idle")

    def test_how_long_a_video_takes_is_kept(self):
        self.assertEqual(presence.took(self.folder), {})
        with presence.Presence(self.folder) as here:
            self.assertEqual(presence.took(self.folder), {})
            here.timed("make", 100.0)
            self.assertEqual(presence.took(self.folder), {"make": 100.0})
            here.timed("read", 40.0)
            here.says("videos_away")
        with presence.Presence(self.folder) as here:
            here.timed("make", 200.0)
            here.timed("read", 1e12)  # too long for its place
            self.assertEqual(presence.took(self.folder)["make"], 120.0)
            self.assertEqual(presence.seen(self.folder), "idle")

    def test_a_second_one_does_not_start(self):
        with presence.Presence(self.folder) as here:
            here.says("working")
            with self.assertRaisesRegex(StoreError, "already"):
                presence.Presence(self.folder)
            self.assertEqual(presence.seen(self.folder), "working")
        presence.Presence(self.folder).__exit__()

    def test_one_that_was_killed_is_gone(self):
        code = ("import sys, time; from captionarr.presence import Presence; here = Presence(sys.argv[1]);"
                " here.says('working'); print('there', flush=True); time.sleep(60)")  # fmt: skip
        other = subprocess.Popen([sys.executable, "-B", "-c", code, self.folder], cwd=ROOT, stdout=subprocess.PIPE)
        self.addCleanup(other.stdout.close)
        self.addCleanup(other.kill)
        other.stdout.readline()
        self.assertEqual(presence.seen(self.folder), "working")
        os.kill(other.pid, signal.SIGKILL)
        other.wait()
        self.assertIsNone(presence.seen(self.folder))


if __name__ == "__main__":
    unittest.main()
