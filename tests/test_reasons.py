"""C45: what the page Library says about every video. Everything is made up."""

from captionarr import answers, library, reasons
from captionarr.work import MADE
from tests import test_library as made
from tests.test_library import ANIME, FILM, SHOW, setUpModule, tearDownModule, video  # noqa: F401 - unittest looks for them


class Reasons(made.Case):
    kind = "mixed"

    def setUp(self):
        super().setUp()
        self.put(f"{SHOW}/tvshow.nfo", ANIME)
        for number in (10, 2, 1):
            self.episode(number, number)
        self.put(f"{SHOW}/A <b>Door</b>.mkv", b"a")
        self.put(f"{SHOW}/Extras/Making of.mkv", b"b")
        self.put(f"{FILM}/{FILM}.mkv", b"c")
        self.put(f"{FILM}/{FILM}.nfo", made.CRIME)

    def groups(self):
        with answers.opened(self.top / "state") as store:
            found = reasons.reasons(store, self.now)
        self.assertEqual(sum(g.videos for g in found.groups), found.videos)
        self.assertEqual(found.videos, len(library.files(self.store, self.now)))
        return {(g.state, g.reason): g.videos for g in found.groups}

    def listed(self, *group, limit=200):
        with answers.opened(self.top / "state") as store:
            return reasons.listed(store, *group, limit, self.now)

    def test_every_video_is_in_one_group(self):
        self.sweep(wait=False)
        self.assertEqual(self.groups()["waiting", "still_copying"], 3)
        self.run_all()
        self.assertEqual(self.groups(), {("ready", "no_captions"): 3, ("asks", "which_episode"): 1,
                                         ("skipped", "extra"): 1, ("skipped", "not_anime"): 1})  # fmt: skip

    def test_the_groups_and_the_lists_agree(self):
        self.run_all()
        for group, videos in self.groups().items():
            found = self.listed(*group)
            self.assertEqual((found.videos, len(found.rows)), (videos, videos), group)
        self.assertEqual(self.listed("ready", "chosen"), reasons.Listed(0, ()))

    def test_episodes_are_in_their_order_and_a_long_list_says_how_long_it_is(self):
        self.run_all()
        found = self.listed("ready", "no_captions")
        self.assertEqual([(r.title, r.season, r.episode, r.name) for r in found.rows],
                         [(SHOW, 1, n, None) for n in ("1", "2", "10")])  # fmt: skip
        short = self.listed("ready", "no_captions", limit=2)
        self.assertEqual((short.videos, short.rows), (3, found.rows[:2]))

    def test_only_a_video_without_a_show_is_told_by_its_name(self):
        self.run_all()
        (door,), (extra,) = self.listed("asks", "which_episode").rows, self.listed("skipped", "extra").rows
        self.assertEqual((door.title, door.name), (None, f"{SHOW}/A <b>Door</b>.mkv"))
        self.assertEqual((extra.title, extra.name), (None, f"{SHOW}/Extras/Making of.mkv"))
        self.assertNotIn(str(self.top), repr([vars(r) for r in (door, extra)]))

    def test_an_answer_counts_at_once(self):
        self.run_all()
        show = self.store.db.execute("SELECT id FROM show WHERE title = ?", (SHOW,)).fetchone()[0]
        library.choose(self.store, "off", "a test", show=show)
        self.assertEqual(self.groups()["skipped", "chosen"], 3)

    def test_one_that_has_its_subtitle_is_apart_from_those_that_wait_for_it(self):
        self.run_all()
        item = self.store.db.execute("SELECT id FROM item WHERE episode = '2'").fetchone()[0]
        with made.mock.patch.object(reasons, "MADE", f"SELECT {item}"):
            self.assertEqual((self.groups()["done", "made"], self.groups()["ready", "no_captions"]), (1, 2))
            self.assertEqual([r.episode for r in self.listed("done", "made").rows], ["2"])
        self.assertEqual(reasons.MADE, MADE)  # the same question as on the dashboard
