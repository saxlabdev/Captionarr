"""What unproven copies take up can be seen, and looking changes nothing (#170). Synthetic files only."""

import contextlib
import hashlib
import io
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from captionarr import publish, views
from captionarr.store import Store
from tests import test_staged_leftovers as staged
from tools import show_leftovers

FOREIGN = b"somebody's own text"


def tree(root):
    """Every file with its bytes, its size and the time of its last change."""
    return {
        str(p): (p.lstat().st_mtime_ns, p.is_dir() or hashlib.sha256(p.read_bytes()).digest())
        for p in sorted(Path(root).rglob("*"))
    }


class ShowLeftovers(unittest.TestCase):
    setUp, reserve = staged.StagedLeftovers.setUp, staged.StagedLeftovers.reserve
    killed, recover = staged.StagedLeftovers.killed, staged.StagedLeftovers.recover

    def leave(self, data=FOREIGN):
        """A copy that recovery could not prove, and its place."""
        _, _, marker = self.killed(lambda path: path.write_bytes(data))
        self.assertEqual(self.recover(), "unresolved")
        return marker

    def found(self):
        return [(one.path, one.state, one.size) for one in publish.leftovers(self.store.db)]

    def said(self, *more):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = show_leftovers.main([str(self.store.folder), *more])
        return code, out.getvalue(), err.getvalue()

    def test_nothing_is_left_after_a_whole_delivery(self):
        self.assertEqual(self.found(), [])
        code, out, _ = self.said()
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("No unproven copy is recorded."))

    def test_a_copy_that_recovery_may_still_settle_is_not_counted(self):
        self.killed(lambda path: path.write_bytes(staged.NEW[:3]))
        self.assertEqual(self.found(), [])

    def test_a_kept_copy_is_counted_with_its_bytes_beside_a_newer_delivery(self):
        marker = self.leave()
        job, attempt = self.reserve()
        self.assertEqual(self.t.put(job, attempt, staged.NEW)["state"], "verified")
        self.assertEqual(self.found(), [(str(marker), "kept", len(FOREIGN))])
        self.assertEqual(marker.read_bytes(), FOREIGN)
        self.assertEqual(self.dest.read_bytes(), staged.NEW)

    def test_an_outside_edit_counts_with_its_size_of_now(self):
        marker = self.leave()
        marker.write_bytes(FOREIGN * 3)
        self.assertEqual(self.found(), [(str(marker), "kept", len(FOREIGN) * 3)])

    def test_it_is_still_known_after_a_restart(self):
        marker = self.leave()
        self.store.close()
        with Store(self.store.folder) as again:
            self.assertEqual([one.path for one in publish.leftovers(again.db)], [str(marker)])

    def test_a_file_that_is_gone_is_not_called_cleaned_up_or_counted_as_space(self):
        self.leave().unlink()
        self.assertEqual([one[1:] for one in self.found()], [("gone", None)])
        self.assertTrue(self.said()[1].startswith("1 recorded copy has no file at the place."))  # and no "0 bytes" before it

    def test_a_kept_copy_stays_recorded_when_its_delivery_is_verified(self):
        _, _, marker = self.killed(lambda path: path.write_bytes(FOREIGN))
        self.dest.write_bytes(staged.NEW)
        self.assertEqual(self.recover(), "verified")
        self.assertEqual((self.t.delivery()["state"], marker.read_bytes()), ("verified", FOREIGN))
        self.assertEqual(self.found(), [(str(marker), "kept", len(FOREIGN))])

    def test_it_stays_recorded_when_it_cannot_be_read_or_removed(self):
        for broken in ("_remove_if_ours", "_look"):
            with self.subTest(broken=broken):
                _, _, marker = self.killed(lambda path: path.write_bytes(FOREIGN))
                self.dest.write_bytes(staged.NEW)
                unread = {"return_value": ("unknown", None)}
                how = unread if broken == "_look" else {"side_effect": PermissionError(13, "no")}
                with mock.patch.object(publish, broken, **how):
                    self.assertEqual(self.recover(), "verified")
                self.assertEqual(self.t.delivery()["marker"], str(marker))
                self.assertEqual(marker.read_bytes(), FOREIGN)

    def test_a_retry_that_finds_another_file_keeps_it_recorded(self):
        job, attempt, marker = self.killed(lambda path: path.write_bytes(FOREIGN))
        with self.assertRaises(FileExistsError):
            self.t.put(job, attempt, staged.NEW)
        self.assertEqual(self.t.delivery()["state"], "failed")
        self.assertEqual(self.found(), [(str(marker), "kept", len(FOREIGN))])

    def test_a_stop_while_a_refused_copy_is_removed_does_not_lose_it(self):
        job, attempt = self.reserve()
        advance = publish._advance

        def edited(store, delivery_id, at, from_state, **fields):
            if from_state == "pending":
                self.dest.write_bytes(b"edited by a person")
            return advance(store, delivery_id, at, from_state, **fields)

        with mock.patch.object(publish, "_advance", edited), \
                mock.patch.object(publish, "_remove", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.t.put(job, attempt, staged.NEW)
        marker = Path(self.t.delivery()["marker"])
        self.assertEqual(marker.read_bytes(), staged.NEW)
        self.recover()  # it finds the file by its record, and nothing is forgotten
        self.assertEqual([one[0] for one in self.found()], [str(marker)] if marker.exists() else [])

    def test_the_output_says_that_an_earlier_version_could_forget_one(self):
        self.assertIn("An earlier version could forget such a file", self.said()[1])

    def test_a_folder_that_is_away_does_not_make_the_file_gone(self):
        self.leave()
        os.rename(self.dest.parent, self.dest.parent.with_name("away"))
        self.assertEqual([one[1:] for one in self.found()], [("unknown", None)])
        self.assertIn("1 recorded copy cannot be looked at", self.said()[1])

    def test_a_place_that_cannot_be_read_is_unknown(self):
        self.leave()
        with mock.patch.object(publish.os, "lstat", side_effect=PermissionError(13, "no")):
            self.assertEqual([one[1:] for one in self.found()], [("unknown", None)])

    def test_a_link_or_folder_at_that_name_is_not_counted_as_our_space(self):
        marker = self.leave()
        marker.unlink()
        os.symlink(self.dest, marker)
        self.assertEqual([one[1:] for one in self.found()], [("unknown", None)])
        marker.unlink()
        marker.mkdir()
        self.assertEqual([one[1:] for one in self.found()], [("unknown", None)])

    def test_looking_changes_no_file_and_no_record(self):
        self.leave()
        before = tree(self.t.root), list(self.store.db.iterdump())
        self.found()
        self.said("--places")
        self.assertEqual((tree(self.t.root), list(self.store.db.iterdump())), before)
        # The command cannot write at all: its connection only reads.
        with self.assertRaises(sqlite3.OperationalError):
            views.ask(self.store.folder, lambda db: db.execute("DELETE FROM delivery"))

    def test_the_output_names_no_place_unless_it_is_asked_for(self):
        marker = self.leave()
        code, out, err = self.said()
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"1 unproven copy is kept and takes up {len(FOREIGN)} bytes.", out)
        for private in (marker.name, self.dest.name, str(self.t.root)):
            self.assertNotIn(private, out)
        self.assertIn(str(marker), self.said("--places")[1])
        self.assertNotIn(str(marker), repr(publish.leftovers(self.store.db)))

    def test_without_a_library_it_says_so_and_makes_none(self):
        with tempfile.TemporaryDirectory() as empty, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(show_leftovers.main([empty]), 1)
            self.assertEqual(list(Path(empty).iterdir()), [])
        self.assertIn("There is no Captionarr", err.getvalue())


if __name__ == "__main__":
    unittest.main()
