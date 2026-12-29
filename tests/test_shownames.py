"""C31: the names of a show on a page, and what a person says about them. Everything is made up."""

import pathlib
import tempfile
import unittest

from captionarr import glossary, library, lookup, shownames, store as st
from captionarr.migrations import LEFT_OUT, MIGRATIONS
from captionarr.private import Refused
from captionarr.store import Store


class Names(unittest.TestCase):
    def setUp(self):
        top = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (top / "media").mkdir()
        for name in ("Glass Tide", "Paper Moon"):
            (top / "media" / name).mkdir()
            (top / "media" / name / f"{name} - S01E01.mkv").touch()
        self.store = self.enterContext(Store(top / "state"))
        library.add(self.store, top / "media", "anime")
        library.sweep(self.store, now=0)
        self.show, self.other = (one.show for one in shownames.shows(self.store).shows)
        for service, entry, text in (("wikidata", "Q7", "Orin Vale"), ("ann", "11", "Orin Vale"), ("ann", "11", "Quillon")):
            sql = "INSERT INTO show_name (show, service, entry, text, created) VALUES (?, ?, ?, ?, 1)"
            self.store.db.execute(sql, (self.show, service, entry, text))

    def rows(self, show=None):
        return {n.name: n for n in shownames.names(self.store, show or self.show).names}

    def holds(self, show=None):
        """What an episode would get."""
        show = show or self.show
        scope = glossary.Scope(series=str(show))
        found = glossary.resolve(lookup.spellings(self.store, show, scope), glossary.choices(self.store), scope)
        return {t.text: t.source for t in found}

    def say(self, name, answer, text=None, seen=None, show=None):
        seen = self.rows(show)[name].seen if seen is None and name in self.rows(show) else seen or 0
        shownames.say(self.store, show or self.show, name, answer, text, seen)

    def refused(self, *given, **more):
        before = self.store._all("SELECT * FROM spelling_choice")
        with self.assertRaises(Refused) as no:
            self.say(*given, **more)
        self.assertEqual(self.store._all("SELECT * FROM spelling_choice"), before)
        return no.exception.reason

    def test_each_found_name_is_there_once_with_its_sources(self):
        now = shownames.names(self.store, self.show)
        self.assertEqual([(n.name, n.text, n.services, n.seen) for n in now.names],
                         [("Orin Vale", "Orin Vale", ("wikidata", "ann"), 0), ("Quillon", "Quillon", ("ann",), 0)])  # fmt: skip
        self.assertEqual([(s.service, s.page) for s in now.sources], [
            ("wikidata", "https://www.wikidata.org/wiki/Q7"),
            ("ann", "https://www.animenewsnetwork.com/encyclopedia/anime.php?id=11"),
        ])  # fmt: skip
        self.assertEqual((now.title, now.answer, self.rows(self.other)), ("Glass Tide", "no_number", {}))
        self.store.db.execute("UPDATE file SET state = 'ready', reason = 'no_captions'")
        self.assertEqual(shownames.names(self.store, self.show).answer, "no_number")

    def test_added_names_hold_for_this_show_alone(self):
        shownames.add(self.store, self.show, ["Vess", "Sable  Harbor", "Vess"])
        self.assertEqual(self.holds(), {"Orin Vale": "wiki_metadata", "Quillon": "wiki_metadata",
                                        "Vess": "personal", "Sable Harbor": "personal"})  # fmt: skip
        self.assertEqual((self.holds(self.other), self.rows()["Vess"].services), ({}, ()))
        self.assertEqual([(s.title, s.found, s.own) for s in shownames.shows(self.store).shows],
                         [("Glass Tide", 2, 2), ("Paper Moon", 0, 0)])  # fmt: skip

    def test_adding_changes_nothing_that_was_decided(self):
        self.say("Orin Vale", "is", "Orrin Vale")
        self.say("Quillon", "out")
        before = self.store._all("SELECT * FROM spelling_choice")
        shownames.add(self.store, self.show, ["Orin Vale", "Quillon", "Orrin Vale"])
        self.assertEqual(self.store._all("SELECT * FROM spelling_choice"), before)

    def test_a_corrected_name_replaces_the_found_one(self):
        self.say("Orin Vale", "is", " Orrin Vale ")
        self.assertEqual(self.holds(), {"Orrin Vale": "personal", "Quillon": "wiki_metadata"})
        self.assertEqual(self.rows()["Orin Vale"].text, "Orrin Vale")
        self.say("Orin Vale", "open")
        self.assertEqual(self.holds(), {"Orin Vale": "wiki_metadata", "Quillon": "wiki_metadata"})

    def test_a_name_that_is_left_out_is_not_used_and_can_come_back(self):
        self.say("Orin Vale", "is", "Orrin Vale")
        self.say("Orin Vale", "out")
        self.assertEqual(self.holds(), {"Quillon": "wiki_metadata"})
        self.assertIsNone(self.rows()["Orin Vale"].text)
        self.say("Orin Vale", "open")  # and not the older correction
        self.assertEqual(self.rows()["Orin Vale"].text, "Orin Vale")
        self.assertIn("Orin Vale", self.holds())

    def test_an_added_name_is_gone_once_it_is_taken_back(self):
        shownames.add(self.store, self.show, ["Vess"])
        self.say("Vess", "open")
        self.assertEqual((self.holds().get("Vess"), "Vess" in self.rows()), (None, False))

    def test_what_a_person_said_stays_when_the_lookup_is_forgotten(self):
        self.say("Orin Vale", "is", "Orrin Vale")
        self.say("Quillon", "out")
        for service in ("ann", "wikidata"):
            lookup.forget(self.store, service)
        self.assertEqual(self.holds(), {"Orrin Vale": "personal"})
        self.assertEqual({n: r.text for n, r in self.rows().items()}, {"Orin Vale": "Orrin Vale", "Quillon": None})

    def test_an_old_page_changes_nothing(self):
        self.say("Orin Vale", "is", "Orrin Vale")
        self.assertEqual(self.refused("Orin Vale", "out", seen=0), "changed")
        self.assertEqual(self.refused("Nobody", "out"), "changed")
        self.assertEqual(self.refused("Quillon", "open"), "changed")
        for show in (99, 2**70):
            with self.assertRaisesRegex(Refused, "changed"):
                shownames.names(self.store, show)
            with self.assertRaisesRegex(Refused, "changed"):
                shownames.add(self.store, show, ["Vess"])

    def test_what_is_no_name_is_refused_and_nothing_of_it_is_kept(self):
        for text in ("", "  ", "x" * 121, "\ud800", "12", "a\x07b", None):
            self.assertEqual(self.refused("Quillon", "is", text), "name", repr(text))
            if text is not None:
                with self.assertRaisesRegex(Refused, "name"):
                    shownames.add(self.store, self.show, ["Vess", text])
        self.assertNotIn("Vess", self.rows())

    def test_there_is_a_limit_for_each_show(self):
        shownames.add(self.store, self.show, [f"Name {n}" for n in range(shownames.MOST)])
        with self.assertRaisesRegex(Refused, "many"):
            shownames.add(self.store, self.show, ["Vess"])
        shownames.add(self.store, self.other, ["Vess"])

    def test_an_older_version_has_the_choices_but_leaves_nothing_out(self):
        self.say("Quillon", "out")
        shownames.add(self.store, self.show, ["Vess"])
        st.migrate(self.store.db, self.store.folder, MIGRATIONS.index(LEFT_OUT))
        st.migrate(self.store.db, self.store.folder)
        self.assertEqual({n: r.text for n, r in self.rows().items()},
                         {"Orin Vale": "Orin Vale", "Quillon": "Quillon", "Vess": "Vess"})  # fmt: skip


if __name__ == "__main__":
    unittest.main()
