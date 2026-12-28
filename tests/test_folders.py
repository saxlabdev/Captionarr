"""C45: a page names the folders of the library, out of those that the worker offers. Everything is made up."""

import os
import pathlib
import tempfile
import unittest

from captionarr import folders, library, store as st
from captionarr.migrations import MIGRATIONS, OFFERED
from captionarr.private import Refused
from captionarr.store import Store, StoreError


class Folders(unittest.TestCase):
    def setUp(self):
        self.top = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.media, self.state = self.top / "media", self.top / "config" / "state"
        for name in ("Anime", "Films", "Films/Old", ".hidden", "@eaDir"):
            (self.media / name).mkdir(parents=True)
        (self.media / "a file").touch()
        self.store = self.enterContext(Store(self.state))

    def offer(self, *tops, keep=()):
        folders.offer(self.store, tops or (self.media,), keep)
        return self.names()

    def names(self):
        return [f.name.removeprefix(str(self.top)) for f in folders.folders(self.store).offered]

    def number(self, name):
        return next(f.number for f in folders.folders(self.store).offered if f.name == str(self.media / name))

    def test_the_folder_and_those_directly_in_it_are_offered(self):
        (self.media / "Link").symlink_to(self.top)
        self.assertEqual(self.offer(), ["/media", "/media/Anime", "/media/Films"])
        self.assertEqual(self.offer(self.media / "Films", self.top / "nothing here"), ["/media/Films", "/media/Films/Old"])
        folders.offer(self.store, ())
        self.assertEqual(self.names(), [])

    def test_a_number_never_means_another_folder(self):
        self.offer()
        anime, films = self.number("Anime"), self.number("Films")
        (self.media / "Anime").rename(self.media / "Zebra")
        self.offer()
        self.assertEqual(self.number("Films"), films)
        self.assertNotIn(self.number("Zebra"), (anime, films))
        with self.assertRaisesRegex(Refused, "changed"):
            folders.choose(self.store, anime, "anime")

    def test_nothing_is_written_when_nothing_changed(self):
        self.offer()
        asked = []
        self.store.db.set_trace_callback(asked.append)
        self.offer()
        self.assertFalse([sql for sql in asked if sql.startswith("BEGIN")])  # another program may be writing

    def test_what_captionarr_writes_in_is_not_offered(self):
        within = self.media / "Films" / "subtitles"  # not made yet
        self.assertEqual(self.offer(keep=(within,)), ["/media/Anime"])
        self.assertEqual(self.offer(self.top, keep=(self.state,)), ["/media"])

    def test_a_chosen_one_is_a_library_folder_of_its_kind(self):
        self.offer()
        folders.choose(self.store, self.number("Films"), "mixed")
        now = folders.folders(self.store)
        self.assertEqual([(f.name, f.kind, f.videos) for f in now.named], [(str(self.media / "Films"), "mixed", 0)])
        self.assertEqual(self.names(), ["/media/Anime"])  # the one above it overlaps
        (self.media / "Films" / "Old" / "Paper Moon (1999).mkv").touch()
        library.sweep(self.store)
        self.assertEqual(folders.folders(self.store).named[0].videos, 1)

    def test_one_that_overlaps_or_is_there_already_is_refused(self):
        self.offer()
        top, films = self.number(""), self.number("Films")
        folders.choose(self.store, films, "anime")
        for number in (top, films, 999, 10**30):
            with self.assertRaisesRegex(Refused, "changed"):
                folders.choose(self.store, number, "anime")
        with self.assertRaises(StoreError):
            folders.choose(self.store, self.number("Anime"), "other")
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM root").fetchone()[0], 1)

    def test_the_page_can_name_one_that_its_own_process_does_not_see(self):
        """The web interface has no access to the videos, so it cannot ask whether a folder is there."""
        self.offer()
        number = self.number("Anime")
        (self.media).rename(self.top / "only the worker sees this")
        folders.choose(self.store, number, "anime")
        self.assertEqual(len(folders.folders(self.store).named), 1)

    def test_only_a_folder_that_is_gone_and_never_had_a_video_is_dropped(self):
        for name in ("Gone", "Drive/Away", "Had one", "Empty"):
            (self.media / name).mkdir(parents=True)
            library.add(self.store, self.media / name, "anime")
        (self.media / "Had one" / "Paper Moon (1999).mkv").touch()
        library.sweep(self.store)
        for name in ("Gone", "Drive/Away", "Drive", "Had one/Paper Moon (1999).mkv", "Had one"):
            path = self.media / name
            path.unlink() if path.is_file() else path.rmdir()
        self.assertEqual(folders.drop_gone(self.store), 1)
        left = [f.name.removeprefix(f"{self.media}/") for f in folders.folders(self.store).named]
        self.assertEqual(left, ["Drive/Away", "Had one", "Empty"])
        self.assertEqual(folders.drop_gone(self.store), 0)

    def test_a_long_list_is_cut_and_says_so(self):
        for n in range(folders.MOST + 5):
            (self.media / f"Show {n:03}").mkdir()
        self.offer()
        now = folders.folders(self.store)
        self.assertEqual((len(now.offered), now.more, now.offered[0].name), (folders.MOST, True, str(self.media)))

    def test_a_name_that_is_no_text_can_be_shown_and_chosen(self):
        os.mkdir(os.fsencode(self.media) + b"/\xff\n")
        self.offer()
        odd = next(f for f in folders.folders(self.store).offered if "\ufffd" in f.name)
        odd.name.encode()
        folders.choose(self.store, odd.number, "anime")
        self.assertEqual(self.store.db.execute("SELECT path FROM root").fetchone()[0], os.fsencode(self.media) + b"/\xff\n")

    def test_an_older_version_keeps_the_library_folders(self):
        self.offer()
        folders.choose(self.store, self.number("Anime"), "anime")
        st.migrate(self.store.db, self.store.folder, MIGRATIONS.index(OFFERED))
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM root").fetchone()[0], 1)
        st.migrate(self.store.db, self.store.folder)
        self.assertEqual(self.names(), [])
