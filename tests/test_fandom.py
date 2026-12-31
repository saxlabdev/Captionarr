"""C31: the names of a show from its fan wiki at Fandom. Every wiki here is made up, and no test leaves the computer."""

import json
from unittest import mock

from captionarr import fandom, glossary, lookup, names, online, sharing, shownames
from captionarr.lookup import ANILIST, FANDOM, WEEK
from tests import test_lookup
from tests.test_lookup import entry

CAST = ("Mira Voss", "Oren Hale", "Tamsin Reed", "Pell Arden")


def wiki(categories=None, extra=(), articles=500, moved=None):
    """``categories``: name of a category to its members. A member is a title, or a title with its redirects."""
    categories = {"Characters": CAST} if categories is None else categories
    members = {c: [m if isinstance(m, tuple) else (m, ()) for m in of] for c, of in categories.items()}
    return {"categories": members, "pages": {t for of in members.values() for t, _ in of} | set(extra),
            "articles": articles, "moved": moved, "bare": (), "redirects": {r: t for of in members.values() for t, more in of for r in more}}  # fmt: skip


class Case(test_lookup.Case):
    def setUp(self):
        super().setUp()
        self.allowed = {sharing.ANILIST, sharing.FANDOM}
        self.works = {5: entry(5, names=CAST)}
        self.wikis, self.page_size = {"sableharbor": wiki()}, 500

    def get(self, permissions, share, path, query, accept, post=False, at=None):
        if share != sharing.FANDOM:
            return super().get(permissions, share, path, query, accept, post)
        self.assertEqual((path, post), ("/api.php", False))
        with permissions.sending(share):
            self.asked.append(("Fandom", at, query))
            if share in self.broken:
                raise self.broken[share]
            one = self.wikis.get(at)
            if one is None:
                raise online.Unanswered("the service answered 404", whole=False, status=404)
            if one["moved"]:
                raise online.Unanswered("the service answered 301", whole=False, status=301, moved=one["moved"])
            return json.dumps(self.answer(one, query)).encode()

    def answer(self, one, query):
        if "meta" in query:
            asked = query["titles"].split("|")
            self.assertLessEqual(len(asked), 50)
            to = {t: one["redirects"].get(t, t) for t in asked}
            pages = [{"title": t} | ({} if t in one["pages"] else {"missing": True}) for t in dict.fromkeys(to.values())]
            leads = [{"from": a, "to": b} for a, b in to.items() if a != b]
            return {"query": {"statistics": {"articles": one["articles"]}, "pages": pages, "redirects": leads}}
        if query["prop"] == "categoryinfo":
            asked = [t.removeprefix("Category:") for t in query["titles"].split("|")]
            return {"batchcomplete": True, "query": {"pages": [{"title": f"Category:{t}"} | ({"categoryinfo": {}} if t in one["categories"] else {}) | ({} if t in one["categories"] and t not in one["bare"] else {"missing": True}) for t in asked]}}
        of, begin = one["categories"][query["gcmtitle"].removeprefix("Category:")], int(query.get("gcmcontinue", 0))
        pages = [{"ns": 14 if t.startswith("Category:") else 0, "title": t, "redirects": [{"title": r} for r in more]}
                 for t, more in of[begin : begin + self.page_size]]  # fmt: skip
        end = begin + self.page_size
        more = {"continue": {"gcmcontinue": str(end), "continue": "-"}} if end < len(of) else {}
        return (more or {"batchcomplete": True}) | ({"query": {"pages": pages}} if pages else {})

    def at(self):
        return [a[1] for a in self.asked if a[0] == "Fandom"]


class Finding(Case):
    def test_the_wiki_is_found_by_itself_and_its_names_are_kept(self):
        self.wikis = {"sableharbor": wiki({"Characters": CAST, "Locations": ["Lantern Quay"], "Spells": ["Tidecall"]})}
        self.video()
        self.assertEqual(self.run_it(), [(ANILIST, "found"), (FANDOM, "found")])
        self.assertEqual(self.texts(FANDOM), [*CAST, "Lantern Quay", "Tidecall"])
        one = next(n for n in lookup.names(self.store, 1) if n.service == FANDOM)
        self.assertEqual((one.entry, one.page), ("sableharbor", "https://sableharbor.fandom.com"))
        self.assertEqual(self.run_it(), [])

    def test_nothing_is_asked_without_its_own_permission(self):
        self.allowed = {sharing.ANILIST}
        self.video()
        self.assertEqual((self.run_it(), self.at()), ([(ANILIST, "found")], []))
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM service_rest WHERE service LIKE 'fandom%'").fetchone()[0], 0)

    def test_a_wiki_of_another_subject_is_not_taken(self):
        self.wikis = {"sableharbor": wiki({"Characters": ["Somebody", "Mira Voss"]}, articles=9000)}
        self.video()
        self.assertEqual(self.run_it()[-1], (FANDOM, "unknown"))
        self.assertEqual(self.texts(FANDOM), [])

    def test_the_wiki_with_more_of_the_cast_wins(self):
        self.wikis = {"sableharbor": wiki({"Characters": CAST[:3]}), "sable-harbor": wiki()}
        self.video()
        self.run_it()
        self.assertEqual(self.texts(FANDOM), list(CAST))

    def test_the_other_titles_at_anilist_lead_to_it_too(self):
        self.works[5]["title"]["romaji"] = "Sable Harbor"
        self.works[5]["synonyms"] = ["Umi-kaze no Minato: Dai Ichi", "砂"]
        self.wikis = {"umikaze-no-minato": wiki()}
        self.video()
        self.assertEqual(self.run_it()[-1], (FANDOM, "found"))

    def test_first_names_alone_are_weak_proof(self):
        few, many = ("Anna", "Emma", "Leo"), ("Ada", "Bram", "Cleo", "Dov", "Edda", "Finn")
        for cast, answer in ((few, "unknown"), (many, "found")):
            with self.subTest(cast):
                for service in (ANILIST, FANDOM):
                    lookup.forget(self.store, service)
                self.works, self.wikis = {5: entry(5, names=cast)}, {"sableharbor": wiki({"Characters": cast})}
                self.video()
                self.assertEqual(self.run_it()[-1], (FANDOM, answer))

    def test_a_full_name_that_leads_to_a_page_is_strong_proof(self):
        self.wikis = {"sableharbor": wiki({"Characters": [("Mira", ("Mira Voss",)), ("Oren", ("Oren Hale",)), ("Tamsin", ("Tamsin Reed",))]})}
        self.video()
        self.assertEqual(self.run_it()[-1], (FANDOM, "found"))

    def test_a_cast_that_is_known_later_asks_again(self):
        self.allowed = {sharing.WIKIDATA, sharing.FANDOM}
        self.people = test_lookup.table({"l": "Mira Voss"})
        self.works[5]["synonyms"] = []  # no other title, so only the cast is new
        self.video()
        self.assertEqual((self.run_it()[-1], self.run_it()), ((FANDOM, "unknown"), []))
        self.allowed.add(sharing.ANILIST)
        self.assertEqual(self.run_it(), [(ANILIST, "found"), (FANDOM, "found")])

    def test_a_wiki_that_moved_is_followed_to_another_wiki_only(self):
        self.wikis = {"sableharbor": wiki(moved="harbor-of-sable"), "harbor-of-sable": wiki()}
        self.video()
        self.assertEqual(self.run_it()[-1], (FANDOM, "found"))
        self.assertEqual(lookup.names(self.store, 1)[-1].entry, "harbor-of-sable")

    def test_two_wikis_that_lead_to_each_other_end(self):
        self.wikis = {"sableharbor": wiki(moved="other"), "other": wiki(moved="sableharbor")}
        self.video()
        self.assertEqual(self.run_it()[-1], (FANDOM, "unknown"))
        self.assertLess(len(self.at()), 60)

    def test_a_name_in_the_other_order_is_the_same_person(self):
        self.wikis = {"sableharbor": wiki({"Characters": [" ".join(reversed(n.split())) for n in CAST]})}
        self.video()
        self.assertEqual(self.run_it()[-1], (FANDOM, "found"))

    def test_without_a_known_cast_nothing_is_guessed(self):
        self.works = {}
        self.video()
        self.assertEqual((self.run_it(), self.at()), ([(ANILIST, "unknown")], []))

    def test_new_episodes_ask_the_same_wiki_again_after_a_week(self):
        self.wikis = {"umikaze": wiki()}
        self.works[5]["synonyms"] = ["Umikaze"]
        self.video()
        self.run_it()
        self.asked.clear()
        self.video("Sable Harbor [tvdbid-100]/Season 01/Sable Harbor - S01E02.mkv")
        self.now += 2 * WEEK
        self.assertEqual(self.run_it()[-1], (FANDOM, "found"))
        self.assertEqual(set(self.at()), {"umikaze"})

    def test_the_titles_are_asked_for_once_if_an_older_version_did_not_keep_them(self):
        self.allowed = {sharing.ANILIST}
        self.video()
        self.run_it()
        self.store.db.execute("UPDATE asked SET leads = '[]'")
        self.assertEqual((self.run_it(), self.run_it()), ([(ANILIST, "found")], []))
        self.store.db.execute("UPDATE asked SET leads = '[]'")
        self.works = {}  # it knows the show no more, and its names stay
        self.assertEqual((self.run_it(), self.run_it()), ([(ANILIST, "unknown")], []))
        self.assertIn("Mira Voss", self.texts())

    def test_the_other_titles_stay_when_anilist_knows_the_show_no_more(self):
        self.works[5]["synonyms"], self.wikis = ["Umikaze"], {"umikaze": wiki()}
        self.video()
        self.run_it()
        self.works = {}
        self.video("Sable Harbor [tvdbid-100]/Season 01/Sable Harbor - S01E02.mkv")
        self.now += 2 * WEEK
        self.assertEqual(self.run_it(), [(ANILIST, "unknown"), (FANDOM, "found")])
        by = self.store.db.execute("SELECT by FROM asked WHERE service = 'fandom'").fetchone()[0]
        self.assertIn("Umikaze", by)


class Reading(Case):
    def read(self, **categories):
        self.wikis = {"sableharbor": wiki({"Characters": CAST} | categories)}
        self.video()
        self.assertEqual(self.run_it()[-1], (FANDOM, "found"))
        return [t for t in self.texts(FANDOM) if t not in CAST]

    def test_lists_below_a_list_are_read_but_not_those_of_pictures_or_people_of_the_studio(self):
        got = self.read(
            Items=["Category:Weapons of the Sea", "Category:Images of Items", "Category:Voice Actors"],
            **{"Weapons of the Sea": ["Gullspear", "Category:Items"], "Images of Items": ["Wrong"], "Voice Actors": ["Wrong"]},
        )  # fmt: skip
        self.assertEqual(got, ["Gullspear"])

    def test_a_long_list_is_read_to_its_end(self):
        self.page_size = 2
        self.assertEqual(self.read(Places=["Aldmoor", "Brackwater", "Cindermouth", "Dunmere"]), ["Aldmoor", "Brackwater", "Cindermouth", "Dunmere"])

    def test_a_list_without_a_page_of_its_own_is_read(self):
        self.wikis = {"sableharbor": wiki({"Characters": CAST, "Groups": ["Lantern Guard"]}) | {"bare": ("Groups",)}}
        self.video()
        self.run_it()
        self.assertIn("Lantern Guard", self.texts(FANDOM))

    def test_two_titles_that_are_one_name_count_once(self):
        self.assertEqual(self.read(Items=["Gull  Spear", "Gull Spear", "Gull\u00a0Spear"]), ["Gull Spear"])

    def test_a_very_large_wiki_ends(self):
        with mock.patch.object(fandom, "REQUESTS", 5):
            self.read(**{f"Items{n}": [] for n in range(9)}, Items=[f"Category:Items{n}" for n in range(9)])
        self.assertEqual(sum("generator" in a[2] for a in self.asked if a[0] == "Fandom"), 5)

    def test_only_what_can_be_a_name_is_taken(self):
        got = self.read(
            Characters=[*CAST, "Pell Arden (Film)", "Mira Voss/History", "List of Sailors", "Characters", "Jūro", "灯", "Kitō Vān"],
            Items=["Mira's Lantern"], Places=["Hale's Landing"],
        )  # fmt: skip
        self.assertEqual(got, ["Juro", "Kito Van", "Hale's Landing"])

    def test_another_spelling_counts_if_it_is_a_name_of_its_own(self):
        got = self.read(Characters=[
            *CAST[:3], ("Pell Arden", ("Arden Pell", "Pel Ardin", "The Lamplighter", "The third child of the smith", "Pell's Mother", "Lamp")),
        ])  # fmt: skip
        self.assertEqual(got, ["The Lamplighter", "Lamp"])

    def test_a_redirect_is_no_other_spelling_of_a_known_name(self):
        self.works = {5: entry(5, names=(*CAST, "Ruzaki", "Toukei"))}
        self.wikis = {"sableharbor": wiki({"Characters": [
            *CAST[:3], ("Pell Arden", ("Ruuzaki", "Ruzaki", "Ruzaki the Elder", "The Lamplighter")), "Tokei",
        ]})}  # fmt: skip
        self.video()
        self.run_it()
        # The title of a page stays: it is how the wiki itself writes the name.
        self.assertEqual(set(self.texts(FANDOM)) - set(CAST), {"Ruzaki", "The Lamplighter", "Tokei"})

    def test_a_spelling_known_later_rechecks_the_wiki_redirects(self):
        self.allowed = {sharing.WIKIDATA, sharing.FANDOM}
        self.people = test_lookup.table(*({"l": name} for name in CAST))
        self.works = {5: entry(5, names=(*CAST, "Ruzaki"))}
        self.works[5]["synonyms"] = []
        self.wikis = {"sableharbor": wiki({"Characters": [*CAST, ("Other Name", ("Ruuzaki",))]})}
        self.video()
        self.assertIn((FANDOM, "found"), self.run_it())
        self.assertIn("Ruuzaki", self.texts(FANDOM))

        self.allowed.add(sharing.ANILIST)
        self.assertEqual(self.run_it(), [(ANILIST, "found"), (FANDOM, "found")])
        self.assertIn("Ruzaki", self.texts(ANILIST))
        self.assertNotIn("Ruuzaki", self.texts(FANDOM))
        self.assertEqual(self.run_it(), [])

        self.store.db.execute("UPDATE asked SET leads = '[]' WHERE service = ?", (FANDOM,))
        self.assertEqual((self.run_it(), self.run_it()), ([(FANDOM, "found")], []))


class Using(Case):
    def sent(self, *lines):
        terms = lookup.spellings(self.store, 1, test_lookup.SCOPE)
        return [n.text for n in names.hint(glossary.resolve(terms, [], test_lookup.SCOPE), lines).names]

    def test_a_person_is_known_by_a_part_of_the_name_and_a_place_only_by_all_of_it(self):
        self.wikis = {"sableharbor": wiki({"Characters": [*CAST, "Quill Sorrow"], "Locations": ["Royal Pavilion", "Tamsin Bay"], "Terms": ["Pell"]})}
        self.video()
        self.run_it()
        self.assertEqual(self.sent("Did Quill see the Royal Pavilion?"), ["Quill", "Royal Pavilion"])
        self.assertEqual(self.sent("By Royal order, at the Pavilion."), [])
        self.assertEqual(self.sent("Tamsin and Pell are here."), ["Pell", "Tamsin"])  # a part of a person, and a term
        shownames.say(self.store, 1, "Royal Pavilion", "is", "Regal Pavilion", 0)
        for allowed in (True, False):  # a corrected place is a place still
            terms = shownames.terms(self.store, 1, allowed)
            self.assertEqual([n.text for n in names.hint(terms, ["By Royal order."]).names], [])
            self.assertEqual([n.text for n in names.hint(terms, ["The Royal Pavilion."]).names], ["Regal Pavilion"])
        pages = {n.page for n in lookup.names(self.store, 1) if n.service == FANDOM}
        self.assertEqual(pages, {"https://sableharbor.fandom.com"})

    def test_what_the_translation_does_not_say_is_not_sent(self):
        self.video()
        self.run_it()
        self.assertEqual(self.sent("Nobody is here."), [])


class Failing(Case):
    def test_a_missing_wiki_does_not_make_the_next_one_wait(self):
        self.wikis = {"harbor": wiki()}
        self.video()
        self.assertEqual(self.run_it()[-1], (FANDOM, "found"))
        self.assertLess(max(self.slept), 5)

    def test_a_refusal_is_no_verdict(self):
        self.broken = {sharing.FANDOM: online.Unanswered("the service answered 429", 1000)}
        self.video()
        self.assertEqual(self.run_it(), [(ANILIST, "found"), (FANDOM, "failed")])
        self.assertEqual(self.run_it(), [])
        self.broken = {}
        self.now += 1001
        self.assertEqual(self.run_it(), [(FANDOM, "found")])

    def test_an_odd_answer_is_a_failure_and_stops_nothing(self):
        self.video()
        self.run_it()
        self.video("Sable Harbor [tvdbid-100]/Season 01/Sable Harbor - S01E02.mkv")
        page = {"ns": 0, "title": "Wrong"}
        for odd in ({"error": {"code": "ratelimited"}}, {"continue": True, "query": {"pages": [page]}}, {"continue": "x"}, {"query": {"pages": [page | {"title": 5}]}},
                    {"query": {"pages": [page | {"title": None}]}}, {"query": {"pages": [page | {"redirects": [{"title": 5}]}]}}, {"query": []}, [], {}, {"message": "x"},
                    {"continue": {}, "query": {"pages": [page]}}):  # fmt: skip
            with self.subTest(odd):
                self.now += 2 * WEEK
                real = self.answer
                with mock.patch.object(self, "answer", lambda one, q, o=odd: o if "generator" in q else real(one, q)):
                    self.assertEqual(self.run_it()[-1], (FANDOM, "failed"))
                self.assertEqual(self.texts(FANDOM), list(CAST))
        self.now += 2 * WEEK
        self.wikis["sableharbor"]["articles"] = float("inf")
        self.assertEqual(self.run_it()[-1], (FANDOM, "failed"))

    def test_a_wiki_that_is_gone_keeps_the_names(self):
        self.video()
        self.run_it()
        self.works[5]["names"] += ("A New Name",)
        self.video("Sable Harbor [tvdbid-100]/Season 01/Sable Harbor - S01E02.mkv")
        self.now += 2 * WEEK
        self.wikis = {}
        self.assertEqual((self.run_it()[-1], self.run_it()), ((FANDOM, "unknown"), []))
        self.assertEqual((self.texts(FANDOM), self.state()), (list(CAST), ["found"]))
        self.store.db.execute("UPDATE show SET title = 'Tin Meadow'")  # but not those of another show
        self.assertEqual(self.run_it()[-1], (FANDOM, "unknown"))
        self.assertEqual(self.texts(FANDOM), [])

    def test_a_wiki_that_has_another_cast_loses_its_names(self):
        self.video()
        self.run_it()
        self.video("Sable Harbor [tvdbid-100]/Season 01/Sable Harbor - S01E02.mkv")
        self.now += 2 * WEEK
        self.works = {5: entry(5, names=("Ada Bell", "Bram Holt", "Cleo Finch"))}  # another work of the same title
        self.assertEqual(self.run_it()[-1], (FANDOM, "unknown"))
        self.assertEqual(self.texts(FANDOM), [])

    def test_a_failure_in_the_middle_keeps_the_names(self):
        self.video()
        self.run_it()
        self.video("Sable Harbor [tvdbid-100]/Season 01/Sable Harbor - S01E02.mkv")
        self.now += 2 * WEEK
        for data in (b"<html>", b"[]", b'{"query": 1}', b'{"query": {"pages": [1]}}'):
            with self.subTest(data=data):
                real = self.answer
                with mock.patch.object(self, "answer", lambda one, q, d=data: real(one, q) if "meta" in q else None), mock.patch(
                    "tests.test_fandom.json.dumps", lambda v, d=data: d.decode() if v is None else json.JSONEncoder().encode(v)
                ):
                    self.assertEqual(self.run_it()[-1], (FANDOM, "failed"))
                self.assertEqual(self.texts(FANDOM), list(CAST))
                self.now += online.LATER + 100

    def test_it_waits_for_the_cast(self):
        self.broken = {sharing.ANILIST: online.Unanswered("the service answered 503")}
        self.video()
        self.assertEqual((self.run_it(), self.at()), ([(ANILIST, "failed")], []))

    def test_it_waits_for_the_titles_of_anilist_even_with_a_cast_from_elsewhere(self):
        self.allowed.add(sharing.WIKIDATA)
        self.people = test_lookup.table(*({"l": n} for n in CAST))
        self.broken = {sharing.ANILIST: online.Unanswered("the service answered 503")}
        self.video()
        self.assertEqual((self.run_it()[-1], self.at()), ((ANILIST, "failed"), []))


class Addresses(test_lookup.unittest.TestCase):
    def test_what_a_title_can_be_called_there(self):
        found = fandom.addresses(["Clockwork Orchard: Tale of the Brass-Bee (2016)"])
        for one in ("clockworkorchard", "clockwork-orchard", "tale-of-the-brassbee", "clockwork"):
            self.assertIn(one, found)
        self.assertEqual(fandom.addresses(["灯", "", "!"]), [])
        self.assertLessEqual(len(fandom.addresses([f"Title {n} of Many Words" for n in range(50)])), fandom.ADDRESSES)
        for one in fandom.addresses(["a.evil.com/x?", "-Dash-", "Wo'rd é"]):
            self.assertRegex(one, r"^[a-z0-9]+(-[a-z0-9]+)*$")
