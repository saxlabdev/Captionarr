"""Rehearse a read-only glossary projection on disposable databases only (#411)."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from captionarr import glossary, shownames, store
from captionarr.migrations import MIGRATIONS

BASE = len(MIGRATIONS)
UP = """CREATE VIEW study_choices AS
    SELECT id, text IS NULL AS inherited, id IN (SELECT choice FROM left_out) AS excluded
    FROM spelling_choice WHERE id IN (
        SELECT max(id) FROM spelling_choice
        GROUP BY name, term, franchise, series, season, community_slug
    )"""
DOWN = "DROP VIEW study_choices"


class ChoiceMigration(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.library = self.enterContext(store.Store(self.folder))
        self.db = self.library.db
        self.db.execute("INSERT INTO show (id, title, created) VALUES (1, 'Glass Tide', 1)")
        self.db.execute("INSERT INTO show_name (show, service, entry, text, created) VALUES (1,'ann','7','Orin',1)")
        self.choose("Orrin", "Orin")
        self.choose("Oren", "Orin")
        glossary.reset(self.library, glossary.choices(self.library))
        self.choose("Vale", "Vale", excluded=True)
        self.choose("Mira", "Mirror")
        self.choose("Vail", "Vale", season=2)

    def choose(self, text, term, excluded=False, season=None):
        scope = glossary.Scope(series="1", season=season)
        glossary.choose(self.library, glossary.Choice(text, scope, term=term, left_out=excluded))

    def move(self, up, interrupt=False):
        failure = ("SELECT * FROM no_such_fixture_table",) if interrupt else ()
        step = ((UP,) + failure, (DOWN,) + failure)
        store.migrate(self.db, self.folder, BASE + int(up), MIGRATIONS + (step,))

    def projection(self):
        return [tuple(row) for row in self.db.execute("SELECT * FROM study_choices ORDER BY id")]

    def snapshot(self):
        return (list(self.db.iterdump()), glossary.choices(self.library),
                [shownames.terms(self.library, 1, allowed) for allowed in (False, True)])

    def test_reset_and_exclusion_follow_the_latest_row_in_each_scope(self):
        before = self.snapshot()
        self.assertNotEqual(*before[2])
        for _ in range(2):
            self.move(True)
            self.assertEqual(self.projection(), [(3, 1, 0), (4, 0, 1), (5, 0, 0), (6, 0, 0)])
            self.assertEqual([i for i, reset, _ in self.projection() if not reset], [c.order for c in before[1]])
            self.assertEqual(self.snapshot()[1:], before[1:])
            self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])
            with self.assertRaises(sqlite3.OperationalError):
                self.db.execute("DELETE FROM study_choices")
            self.move(False)
            self.assertEqual(self.snapshot(), before)

    def test_later_personal_choice_survives_downgrade(self):
        self.move(True)
        self.choose("Vael", "Vale")
        self.assertEqual(self.projection(), [(3, 1, 0), (5, 0, 0), (6, 0, 0), (7, 0, 0)])
        expected = self.snapshot()[1:]
        self.move(False)
        self.assertEqual(self.snapshot()[1:], expected)
        self.move(True)
        self.assertEqual(self.projection()[-1], (7, 0, 0))

    def test_failure_after_ddl_rolls_back_both_directions(self):
        for up in (True, False):
            before = self.snapshot()
            version = store.version(self.db)
            with self.assertRaisesRegex(sqlite3.OperationalError, "no_such_fixture_table"):
                self.move(up, interrupt=True)
            self.assertEqual(store.version(self.db), version)
            self.assertEqual(self.snapshot(), before)
            self.move(up)

    def test_backup_opens_at_original_version_and_old_reader_refuses_new_schema(self):
        before = self.snapshot()[0]
        self.move(True)
        with self.assertRaises(store.StoreError):
            with store.Store.existing(self.folder):
                self.fail("old reader accepted trial version")
        backup, = self.folder.glob("before-change-*.db")
        with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as copy:
            self.assertEqual(store.version(copy), BASE)
            self.assertEqual(list(copy.iterdump()), before)
            self.assertEqual(copy.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_reset_from_stale_reader_cannot_discard_newer_choice(self):
        old = next(c for c in glossary.choices(self.library) if c.left_out)
        self.move(True)
        self.choose("Vael", "Vale")
        self.assertEqual(glossary.reset(self.library, [old]), 0)
        self.assertEqual(self.projection()[-1], (7, 0, 0))
        current = glossary.choices(self.library)[-1]
        self.assertEqual(glossary.reset(self.library, [current]), 1)
        self.assertEqual(self.projection()[-1], (8, 1, 0))
        self.move(False)
        self.assertFalse(any(c.scope.series == "1" and c.scope.season is None and c.term == "Vale"
                             for c in glossary.choices(self.library)))

    def test_same_text_cannot_join_distinct_keys(self):
        for scope in (glossary.Scope(series="1"), glossary.Scope(series="2"),
                      glossary.Scope(series="1", community_slug="local"), glossary.Scope(franchise="1")):
            glossary.choose(self.library, glossary.Choice("Vale", scope, name="Vale"))
        self.move(True)
        self.assertEqual([i for i, reset, _ in self.projection() if not reset],
                         [c.order for c in glossary.choices(self.library)])
        self.assertEqual(len(self.projection()), 8)
