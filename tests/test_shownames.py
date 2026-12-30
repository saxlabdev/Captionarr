"""C31: the names of a show on a page, and what a person says about them. Everything is made up."""

import pathlib
import tempfile
import unittest

from captionarr import library, lookup, shownames, store as st
from captionarr.migrations import LEFT_OUT, MIGRATIONS
from captionarr.names import hint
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
        self.show, self.other = (n for n, in self.store.db.execute("SELECT id FROM show ORDER BY title"))
        for service, entry, text in (("wikidata", "Q7", "Orin Vale"), ("ann", "11", "Orin Vale"), ("ann", "11", "Quillon")):
            sql = "INSERT INTO show_name (show, service, entry, text, created) VALUES (?, ?, ?, ?, 1)"
            self.store.db.execute(sql, (self.show, service, entry, text))

    def rows(self, show=None):
        return {n.name: n for n in shownames.names(self.store, show or self.show).names}

    def holds(self, show=None, allowed=True):
        """What an episode would get."""
        show = show or self.show
        return {t.text: t.source for t in shownames.terms(self.store, show, allowed)}

    def sent(self, line, allowed=True):
        """The names that an episode with this translated line would be heard with."""
        return [n.text for n in hint(shownames.terms(self.store, self.show, allowed), [line]).names]

    def find(self, *names):
        """What another lookup found, in place of what was there."""
        self.store.db.execute("DELETE FROM show_name")
        sql = "INSERT INTO show_name (show, service, entry, text, created) VALUES (?, 'ann', '11', ?, 1)"
        self.store.db.executemany(sql, [(self.show, name) for name in names])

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
        self.assertEqual((now.answer, self.rows(self.other)), ("no_number", {}))
        self.assertEqual(shownames.names(self.store, self.show, titles=True).answer, "open")
        self.store.db.execute("UPDATE file SET state = 'skipped', reason = 'official_captions'")
        self.assertEqual(shownames.names(self.store, self.show).answer, "unused")

    def test_a_corrected_name_replaces_the_found_one(self):
        self.say("Orin Vale", "is", " Orrin Vale ")
        self.assertEqual(self.holds(), {"Orrin Vale": "personal", "Quillon": "wiki_metadata"})
        self.assertEqual(self.rows()["Orin Vale"].text, "Orrin Vale")
        self.assertEqual((self.holds(self.other), self.rows(self.other)), ({}, {}))  # for this show alone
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
                shownames.say(self.store, show, "Quillon", "out", None, 0)

    def test_what_is_no_name_is_refused(self):
        for text in ("", "  ", "x" * 121, "\ud800", "12", "a\x07b", None):
            self.assertEqual(self.refused("Quillon", "is", text), "name", repr(text))

    def test_an_older_version_has_the_choices_but_leaves_nothing_out(self):
        self.say("Quillon", "out")
        self.say("Orin Vale", "is", "Orrin Vale")
        st.migrate(self.store.db, self.store.folder, MIGRATIONS.index(LEFT_OUT))
        st.migrate(self.store.db, self.store.folder)
        self.assertEqual({n: r.text for n, r in self.rows().items()}, {"Orin Vale": "Orrin Vale", "Quillon": "Quillon"})

    def test_a_correction_holds_where_the_translation_has_the_found_name(self):
        self.find("Orrin", "Vess")
        self.say("Orrin", "is", "Orryn")
        line = "Then Orrin and Vess left."
        self.assertEqual(sorted(self.sent(line)), ["Orryn", "Vess"])
        self.assertEqual(self.sent(line, allowed=False), ["Orryn"])  # what was only looked up needs the permission
        for names in ((), ("Vess",), ("Orrin Vale",)):  # it is no longer found, or only a longer one
            self.find(*names)
            self.assertIn("Orryn", self.sent(line), names)
            self.assertNotIn("Orrin", self.sent(line), names)
        self.say("Orrin", "open")
        self.assertEqual(self.sent(line, allowed=False), [])

    def test_a_corrected_full_name_is_known_by_its_parts_too(self):
        self.say("Orin Vale", "is", "Orrin Vale")
        self.assertEqual(self.sent("Then Orin left."), ["Orrin"])
        self.say("Orin Vale", "is", "Orrin")
        self.assertEqual(self.sent("Then Orin Vale left."), ["Orrin"])
        self.assertEqual((self.sent("Then Orin left."), self.sent("Then Vale left.")), ([], []))  # which part became which is not known

    def test_a_name_in_another_order_does_not_mix_its_parts(self):
        self.find("Vess Quillon")
        for right in ("Quillon Vess", "Quillonn Vesse"):  # which part became which is not known in the second one
            self.say("Vess Quillon", "is", right)
            self.assertEqual(self.sent("Then Vess Quillon left."), [right])
            for part in ("Vess", "Quillon"):
                self.assertIn(self.sent(f"Then {part} left."), ([part], []), right)

    def test_spellings_that_differ_in_capitals_or_apostrophes_are_one_name(self):
        for one, other in (("Orrin", "ORRIN"), ("O'Rin", "O\u2019Rin"), ("Or\u00edn", "Ori\u0301n")):
            for names in ((one, other), (other, one)):
                self.find(*names)
                (row,) = self.rows().values()
                self.assertEqual((row.name, row.services), (names[0], ("ann",)))
                self.say(row.name, "is", "Orryn")
                for text in names:
                    self.assertEqual(self.sent(f"Then {text} left."), ["Orryn"], names)
                self.find(*reversed(names))
                (row,) = self.rows().values()
                self.assertEqual((row.name, row.text), (names[0], "Orryn"))  # another order later is no other name
                self.assertEqual(self.refused(names[1], "is", "Orren", 0), "changed")  # from a page of before
                self.say(names[1], "is", "Orren", row.seen)
                self.assertEqual([(r.name, r.text) for r in self.rows().values()], [(names[0], "Orren")])
                self.say(row.name, "out")
                self.assertEqual((self.holds(), self.sent(f"Then {names[1]} left.")), ({}, []))
                self.say(row.name, "open")
        self.find("Orrin", "Orr\u00edn")
        self.assertEqual(len(self.rows()), 2)  # another accent is another name


if __name__ == "__main__":
    unittest.main()
