"""C31: the names of a show from Wikidata, ANN and AniList. Every answer here is made up, and no test leaves the computer."""

import contextlib
import http.server
import json
import threading
import unittest
from unittest import mock

from captionarr import glossary, library, lookup, names, online, sharing
from captionarr import store as st
from captionarr.lookup import ANILIST, ANN, WEEK, WIKIDATA
from captionarr.migrations import MIGRATIONS, SHOW_NAMES
from tests.test_access import Case as AccessCase
from tests.test_library import Case as LibraryCase

SCOPE = glossary.Scope(series="s")


def table(*rows):
    return json.dumps({"results": {"bindings": [{k: {"value": v} for k, v in r.items()} for r in rows]}}).encode()


def items(*pairs):
    return table(*({"w": f"http://www.wikidata.org/entity/{w}"} | ({"a": a} if a else {}) for w, a in pairs))


def cast(entry, *roles, sequel=None, rel="sequel", tag="anime"):
    lines = "".join(f'<cast lang="{lang}"><role>{role}</role><person id="1">Nobody</person></cast>' for lang, role in roles)
    link = f'<related-next rel="{rel}" id="{sequel}"/>' if sequel else ""
    return f'<{tag} id="{entry}">{link}{lines}</{tag}>'


def ann(*entries):
    return f"<ann>{''.join(entries)}</ann>".encode()


def entry(number, title="Sable Harbor", year=2016, form="TV", names=("Mira Voss",), links=(), pages=1):
    """What AniList has: a work, and the pages of its characters."""
    return {
        "id": number, "format": form, "startDate": {"year": year}, "synonyms": ["Port Sable"],
        "title": {"romaji": title, "english": None, "native": None}, "names": names, "pages": pages,
        "relations": {"edges": [{"relationType": how, "node": {"id": to, "type": kind}} for how, to, kind in links]},
    }  # fmt: skip


class Case(LibraryCase):
    def setUp(self):
        super().setUp()
        self.now, self.asked, self.slept = 1e9, [], []
        self.items, self.people = items(("Q7", "11")), table({"l": "Mira Voss", "a": "The Lamplighter"}, {"l": "Oren"})
        self.casts = {"11": cast("11", ("EN", "Mira Voss"), ("JA", "Tamsin Reed/Old Tamsin (young)"), ("FR", "Nul"))}
        self.allowed, self.broken, self.works = {sharing.WIKIDATA, sharing.ANN}, {}, {}

    def video(self, name="Sable Harbor [tvdbid-100]/Season 01/Sable Harbor - S01E01.mkv", state="ready"):
        path = self.put(name, name)
        library.sweep(self.store, self.now - 1000)
        self.store.db.execute("UPDATE file SET state = ?, reason = 'no_captions' WHERE path = ?", (state, str(path).encode()))
        return path

    def allows(self, share):
        return share in self.allowed

    @contextlib.contextmanager
    def sending(self, share):
        if share not in self.allowed:
            raise sharing.Refused("permission")
        yield

    def search(self, work, given):
        """As AniList does it: a missing apostrophe finds nothing."""
        title = (work["title"] or {}).get("romaji") or ""
        return "title" in given and ("'" not in title or title == given["title"])

    def anilist(self, given):
        found = [w for w in self.works.values()
                 if w["id"] == given.get("id") or w["id"] == given.get("mal", 0) + 1000 or self.search(w, given)]  # fmt: skip
        if "page" not in given:
            return json.dumps({"data": {"Page": {"media": found}}}).encode()
        out = []
        for one in found:
            edges = [{"node": {"name": {"full": n, "alternative": ["Lamplighter", "灯", "the third child of Oren", "A Child Of The Lamp"]}}} for n in one["names"]]
            more = {"characters": {"edges": edges, "pageInfo": {"hasNextPage": given["page"] < one["pages"]}}}
            out.append(one | more)
        return json.dumps({"data": {"Page": {"media": out}}}).encode()

    def get(self, permissions, share, path, query, accept, post=False):
        self.assertEqual(post, share == sharing.ANILIST)
        with permissions.sending(share):
            self.asked.append((share.recipient, query["variables"] if post else next(iter(query.values()))))
            if post and share not in self.broken:
                return self.anilist(query["variables"])
            if share in self.broken:
                raise self.broken[share]
            if share == sharing.ANN:
                return ann(*(self.casts[e] for e in query["anime"].split("/") if e in self.casts))
            return self.items if "P1985" in query["query"] else self.people

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds

    def run_it(self):
        with mock.patch.object(library.time, "time", lambda: self.now):
            return [x[1:] for x in lookup.look_up(self.store, self, self.get, lambda: self.now, self.sleep)]

    def texts(self, service=None):
        return [n.text for n in lookup.names(self.store, 1) if service in (None, n.service)]

    def state(self):
        with mock.patch.object(library.time, "time", lambda: self.now):
            return [s.answer for s in lookup.states(self.store)]


class Asking(Case):
    def test_names_come_with_their_service_entry_and_time(self):
        self.video()
        self.assertEqual(self.state(), ["open"])
        self.assertEqual(self.run_it(), [(WIKIDATA, "found"), (ANN, "found")])
        self.assertEqual(self.texts(WIKIDATA), ["Mira Voss", "The Lamplighter", "Oren"])
        self.assertEqual(self.texts(ANN), ["Mira Voss", "Tamsin Reed", "Old Tamsin"])
        first, last = lookup.names(self.store, 1)[0], lookup.names(self.store, 1)[-1]
        self.assertEqual((first.entry, first.page), ("Q7", "https://www.wikidata.org/wiki/Q7"))
        self.assertEqual(last.page, "https://www.animenewsnetwork.com/encyclopedia/anime.php?id=11")
        self.assertAlmostEqual(last.found, self.now, delta=5)
        self.assertEqual(self.state(), ["found"])
        self.assertNotIn("Mira", repr(first))

    def test_only_numbers_are_sent(self):
        self.video()
        self.run_it()
        sent = " ".join(text for _, text in self.asked)
        self.assertIn('wdt:P4835 "100"', sent)
        for private in ("Sable", "Harbor", "S01", str(self.media)):
            self.assertNotIn(private, sent)

    def test_the_names_can_be_used_by_the_glossary(self):
        self.video()
        self.run_it()
        found = lookup.spellings(self.store, 1, SCOPE)
        self.assertEqual([s.text for s in found].count("Mira Voss"), 1)
        terms = glossary.resolve(found, [], SCOPE)
        self.assertEqual({t.source for t in terms}, {"wiki_metadata"})
        self.assertIn("Tamsin Reed", [t.text for t in names.hint(terms, ["Where is Tamsin Reed?"], []).names])

    def test_without_a_permission_nothing_is_sent(self):
        self.video()
        self.allowed = set()
        self.assertEqual((self.run_it(), self.asked, self.state()), ([], [], ["open"]))
        self.allowed = {sharing.ANN}  # it cannot be asked without the number that Wikidata knows
        self.assertEqual((self.run_it(), self.asked), ([], []))
        self.allowed = {sharing.WIKIDATA}
        self.assertEqual(self.run_it(), [(WIKIDATA, "found")])
        self.allowed.add(sharing.ANN)
        self.asked.clear()
        self.assertEqual(self.run_it(), [(ANN, "found")])
        self.assertEqual(self.asked, [("Anime News Network", "11")])

    def test_a_permission_that_is_taken_back_stops_the_next_request(self):
        self.video()
        get = self.get

        def once(*given, **more):
            answer = get(*given, **more)
            self.allowed = set()
            return answer

        self.get = once
        self.assertEqual((self.run_it(), len(self.asked), self.texts()), ([], 1, []))

    def test_only_a_show_with_a_video_that_gets_a_subtitle_is_asked_for(self):
        self.video(state="skipped")
        self.assertEqual((self.run_it(), self.asked, self.state()), ([], [], []))

    def test_no_number_or_two_answers_is_no_guess(self):
        self.video("Sable Harbor/Season 01/Sable Harbor - S01E01.mkv")
        self.assertEqual((self.run_it(), self.asked, self.state()), ([], [], ["no_number"]))

    def test_two_entries_for_one_number_give_no_names(self):
        self.video()
        self.items = items(("Q7", "11"), ("Q8", "12"))
        self.assertEqual(self.run_it(), [(WIKIDATA, "two_answers")])
        self.assertEqual((self.state(), len(self.asked)), (["two_answers"], 1))
        self.now += 10 * WEEK
        self.assertEqual(self.run_it(), [])

    def test_no_entry_is_said_and_not_asked_for_again(self):
        self.video()
        self.items = items()
        self.assertEqual((self.run_it(), self.state()), ([(WIKIDATA, "unknown")], ["unknown"]))
        self.assertEqual(self.run_it(), [])
        self.store.db.execute("INSERT INTO show_id VALUES ('imdb', 'tt0000100', 1)")  # but with a new number it is
        self.items = items(("Q7", None))
        self.assertEqual(self.run_it(), [(WIKIDATA, "found")])
        self.assertIn('wdt:P345 "tt0000100"', self.asked[-2][1])

    def test_an_entry_that_is_none_gives_no_names(self):
        self.video()
        self.items = table({"x": "Q7"}, {"w": "http://www.wikidata.org/entity/P7"})
        self.assertEqual(self.run_it(), [(WIKIDATA, "unknown")])

    def test_a_film_has_other_numbers_than_a_show(self):
        self.video("Clockwork Orchard (2016) [tmdbid-5]/Clockwork Orchard (2016).mkv")
        self.run_it()
        self.assertIn('wdt:P4947 "5"', self.asked[0][1])
        self.assertNotIn("P4983", self.asked[0][1])

    def test_a_value_that_is_no_number_never_gets_into_the_question(self):
        self.video("Sable Harbor [tvdbid-10a]/Season 01/Sable Harbor - S01E01.mkv")
        self.assertEqual((self.run_it(), self.asked, self.state()), ([], [], ["no_number"]))


class Again(Case):
    def setUp(self):
        super().setUp()
        self.first = self.video()
        self.run_it()
        self.asked.clear()

    def test_nothing_changed_means_no_request(self):
        self.now += 10 * WEEK
        self.assertEqual((self.run_it(), self.asked), ([], []))

    def test_a_renamed_or_replaced_file_means_no_request(self):
        self.first.unlink()
        self.now += 10 * WEEK
        self.video("Sable Harbor [tvdbid-100]/Season 01/Sable Harbor - S01E01 - Better.mkv")
        self.assertEqual((self.run_it(), self.asked), ([], []))

    def test_new_episodes_ask_again_after_a_week(self):
        self.video("Sable Harbor [tvdbid-100]/Season 01/Sable Harbor - S01E02.mkv")
        self.now += WEEK / 2
        self.assertEqual((self.run_it(), self.asked), ([], []))
        self.now += WEEK
        self.casts["11"] = cast("11", ("EN", "Somebody New"))
        self.assertEqual(self.run_it(), [(WIKIDATA, "found"), (ANN, "found")])
        self.assertEqual(self.texts(ANN), ["Somebody New"])
        self.assertEqual(self.run_it(), [])

    def test_a_new_show_is_asked_for_and_the_others_are_not(self):
        self.video("Tin Meadow [tvdbid-200]/Season 01/Tin Meadow - S01E01.mkv")
        self.items = items(("Q9", None))
        self.assertEqual(self.run_it(), [(WIKIDATA, "found")])
        self.assertIn('"200"', self.asked[0][1])

    def test_a_failure_keeps_the_names(self):
        before = self.texts()
        self.video("Sable Harbor [tvdbid-100]/Season 01/Sable Harbor - S01E02.mkv")
        self.now += 2 * WEEK
        self.broken = {s: online.Unanswered("the service answered 503") for s in sharing.KNOWN}
        self.assertEqual(self.run_it(), [(WIKIDATA, "failed"), (ANN, "failed")])
        self.assertEqual((self.texts(), self.state()), (before, ["found"]))

    def test_the_names_of_one_service_can_be_deleted(self):
        lookup.forget(self.store, ANN)
        self.assertEqual((self.texts(ANN), len(self.texts(WIKIDATA))), ([], 3))
        self.assertEqual(self.run_it(), [(ANN, "found")])


class AniList(Case):
    PLAIN = "Sable Harbor (2016)/Season 01/Sable Harbor - S01E01.mkv"

    def setUp(self):
        super().setUp()
        self.allowed = {sharing.ANILIST}
        self.works = {5: entry(5)}

    def test_a_show_without_a_number_is_found_by_title_and_year(self):
        self.video(self.PLAIN)
        self.works = {5: entry(5, names=("Mira Voss", "灯 Tomori"))}
        self.assertEqual(self.run_it(), [(ANILIST, "found")])
        self.assertEqual(self.texts(), ["Mira Voss", "Lamplighter"])  # in letters that a dub is written in
        self.assertEqual(lookup.names(self.store, 1)[0].page, "https://anilist.co/anime/5")
        self.assertEqual([v for _, v in self.asked], [{"title": "Sable Harbor"}, {"id": 5, "page": 1}])
        self.assertEqual((self.run_it(), self.state()), ([], ["found"]))

    def test_only_the_same_title_and_year_is_the_show(self):
        self.video(self.PLAIN)
        for works, answer in (
            ((entry(5, "Sable Harbor II"),), "unknown"), ((entry(5, year=2001),), "unknown"), ((), "unknown"),
            ((entry(5, form="MOVIE"),), "unknown"), ((entry(5, form="MUSIC"),), "unknown"),
            ((entry(5, "SABLE: harbor!"),), "found"), ((entry(5, "Something", names=("Oren",)),), "unknown"),
            ((entry(5, year=2001), entry(6)), "found"), ((entry(5), entry(6)), "two_answers"),
            ((entry(5, form="OVA"), entry(6)), "two_answers"), ((entry(5, form="OVA"), entry(6, year=2017)), "found"),
            ((entry(5), entry(6, year=2017)), "found"), ((entry(5, year=2015), entry(6, year=2017)), "two_answers"),
            ((entry(5, "Sable Harbor (2016)"), entry(6, year=2001)), "found"), ((entry(5, year=2017),), "found"), ((entry(5, year=None),), "unknown"),
        ):  # fmt: skip
            with self.subTest(works=[(w["title"]["romaji"], w["startDate"], w["format"]) for w in works]):
                lookup.forget(self.store, ANILIST)
                self.works = {w["id"]: w for w in works}
                self.assertEqual(self.run_it(), [(ANILIST, answer)])

    def test_another_name_of_the_work_counts(self):
        self.video("Port Sable (2016)/Season 01/Port Sable - S01E01.mkv")
        self.assertEqual(self.run_it(), [(ANILIST, "found")])

    def test_without_a_year_two_works_are_no_guess(self):
        self.video("Sable Harbor/Season 01/Sable Harbor - S01E01.mkv")
        self.works[6] = entry(6, "Sable Harbor (2001)", year=2001)
        self.assertEqual((self.run_it(), self.texts()), ([(ANILIST, "two_answers")], []))

    def test_a_film_is_a_film(self):
        self.video("Sable Harbor (2016)/Sable Harbor (2016).mkv")
        self.works = {5: entry(5), 6: entry(6, form="MOVIE", names=("Oren",))}
        self.run_it()
        self.assertEqual(self.texts()[0], "Oren")

    def test_a_number_goes_before_the_title(self):
        for provider, number, sent in (("anilist", "5", {"id": 5, "page": 1}), ("mal", "8", {"mal": 8})):
            with self.subTest(provider):
                self.video(self.PLAIN)
                lookup.forget(self.store, ANILIST)
                self.works = {n: entry(n, "Another Title") for n in (5, 1008)}
                self.asked.clear()
                self.store.db.execute("DELETE FROM show_id")
                self.store.db.execute("INSERT INTO show_id VALUES (?, ?, 1)", (provider, number))
                self.assertEqual((self.run_it(), self.asked[0][1]), ([(ANILIST, "found")], sent))
                self.assertNotIn("Sable", str(self.asked))

    def test_the_number_that_wikidata_has_goes_before_the_title(self):
        self.video()
        self.allowed = {sharing.WIKIDATA, sharing.ANILIST}
        self.items = table(*({"w": "http://www.wikidata.org/entity/Q7", "a": "11", "n": n} for n in ("6", "5")))
        self.works = {n: entry(n, "Another Title", names=(f"Name {n}",)) for n in (5, 6)}
        self.assertEqual(self.run_it(), [(WIKIDATA, "found"), (ANILIST, "found")])
        self.assertEqual([v for r, v in self.asked if r == "AniList"], [{"id": 5, "page": 1}, {"id": 6, "page": 1}])
        self.assertIn("wdt:P8729", self.asked[0][1])
        self.allowed.add(sharing.ANN)
        self.asked.clear()
        self.run_it()
        self.assertEqual(self.asked, [("Anime News Network", "11")])  # which gets only its own

    def test_a_title_without_its_apostrophe_is_found(self):
        self.video("Orrins Lamps (2016)/Season 01/Orrins Lamps - S01E01.mkv")
        self.works = {5: entry(5, "Orrin's Lamps")}
        self.assertEqual(self.run_it(), [(ANILIST, "found")])
        sent = [v.get("title") for _, v in self.asked]
        self.assertEqual(sent, ["Orrins Lamps", "Orrin's Lamps", None])
        lookup.forget(self.store, ANILIST)
        self.asked.clear()
        self.works = {}
        self.assertEqual((self.run_it(), len(self.asked)), ([(ANILIST, "unknown")], 3))

    def test_a_work_without_other_titles_does_not_hide_the_right_one(self):
        self.video(self.PLAIN)
        self.works[6] = entry(6, "Something") | {"synonyms": None}
        self.assertEqual(self.run_it(), [(ANILIST, "found")])

    def test_every_page_and_season_is_read_but_no_other_work(self):
        self.video(self.PLAIN)
        self.works = {5: entry(5, pages=2, links=(("SEQUEL", 6, "ANIME"), ("SIDE_STORY", 7, "ANIME"), ("PREQUEL", 8, "MANGA"), ("PREQUEL", 9, "ANIME")))}
        self.works |= {n: entry(n, names=(f"Name {n}",), year=2001) for n in (6, 7, 8, 9)}
        self.run_it()
        self.assertEqual([v for _, v in self.asked[1:]], [{"id": 5, "page": 1}, {"id": 5, "page": 2}, {"id": 6, "page": 1}, {"id": 9, "page": 1}])
        self.assertIn("Name 6", self.texts())

    def test_a_long_line_of_sequels_and_pages_ends(self):
        self.video(self.PLAIN)
        self.works = {n: entry(n, year=2016 if n == 5 else 1990, pages=99, links=(("SEQUEL", n + 1, "ANIME"),)) for n in range(5, 60)}
        self.run_it()
        self.assertEqual(len(self.asked), 1 + lookup.ENTRIES * lookup.PAGES_OF_ONE)

    def test_it_is_asked_at_half_the_speed(self):
        self.video(self.PLAIN)
        self.run_it()
        self.assertEqual([round(s, 1) for s in self.slept], [2.2])

    def test_an_answer_of_another_form_is_a_failure(self):
        self.video(self.PLAIN)
        errors = b'{"data": {"Page": {"media": []}}, "errors": [{"message": "made up"}]}'
        for data in (b"", b"[]", b'{"data": null}', b'{"data": {"Page": {"media": null}}}', errors):
            with self.subTest(data=data), mock.patch.object(self, "anilist", lambda _, d=data: d):
                self.assertEqual((self.run_it(), self.run_it()), ([(ANILIST, "failed")], []))
                self.now += online.LATER + 1

    def test_a_part_that_is_missing_holds_up_nothing(self):
        self.video(self.PLAIN)
        odd = {"id": 6, "format": None, "startDate": None, "title": None, "synonyms": None}
        self.works |= {n: entry(n) | odd | {"id": n} for n in (6,)}
        self.works[7] = entry(7, "Sable Harbor") | {"startDate": None}
        self.assertEqual(self.run_it(), [(ANILIST, "found")])
        for part in ({"characters": None}, {"relations": None}, {"characters": {"edges": [None, {"node": None}], "pageInfo": None}},
                     {"characters": {"edges": [{"node": {"name": None}}, {"node": {"name": {"full": None, "alternative": [None, "Oren"]}}}],
                                     "pageInfo": {}}, "relations": {"edges": [None, {"relationType": "SEQUEL", "node": None}]}}):  # fmt: skip
            with self.subTest(part):
                lookup.forget(self.store, ANILIST)
                whole = {"id": 5, "characters": {"edges": [], "pageInfo": {"hasNextPage": False}}, "relations": {"edges": []}}
                answer = json.dumps({"data": {"Page": {"media": [whole | part]}}}).encode()
                real = self.anilist
                with mock.patch.object(self, "anilist", lambda given, a=answer, r=real: a if "page" in given else r(given)):
                    self.assertIn(self.run_it(), ([(ANILIST, "none")], [(ANILIST, "found")]))

    def test_a_title_of_signs_alone_is_like_no_other(self):
        self.assertEqual(lookup._same([entry(5, "***")], "!!!", None, False), [])

    def test_a_better_way_to_ask_replaces_the_names_of_another_work(self):
        self.video()
        self.allowed = {sharing.ANILIST}
        self.works = {5: entry(5, names=("Wrong",), year=1999), 6: entry(6, "Another Title", names=("Right",))}
        self.run_it()
        self.assertEqual(self.texts()[0], "Wrong")
        self.store.db.execute("INSERT INTO show_id VALUES ('anilist', '6', 1)")
        self.assertEqual((self.run_it(), self.texts()[0]), ([(ANILIST, "found")], "Right"))
        self.assertEqual(self.run_it(), [])

    def test_a_number_that_anilist_lacks_deletes_no_names(self):
        self.video()
        self.allowed = {sharing.ANILIST}
        self.works = {5: entry(5, names=("Orrin",), year=1999)}
        self.run_it()
        before = self.texts()
        self.store.db.execute("INSERT INTO show_id VALUES ('mal', '77', 1)")
        self.assertEqual(self.run_it(), [(ANILIST, "unknown")])
        self.assertEqual((self.texts(), [s.answer for s in lookup.states(self.store)]), (before, ["found"]))
        self.assertEqual(self.run_it(), [])

    def test_a_failure_of_one_show_rests_that_show_and_not_the_service(self):
        self.video(self.PLAIN)
        self.video("Tin Comet/Season 01/Tin Comet - S01E01.mkv")
        self.works[9] = entry(9, "Tin Comet")
        self.broken = {sharing.ANILIST: online.Unanswered("the service answered 500", whole=False)}
        self.assertEqual(self.run_it(), [(ANILIST, "failed")])
        self.assertEqual(lookup.due(self.store, self, self.now), {1: online.LATER, 2: lookup.BUSY})
        self.broken = {}
        self.now += lookup.BUSY + 1
        self.assertEqual(lookup.due(self.store, self, self.now)[2], 0)
        self.assertEqual(self.run_it(), [(ANILIST, "found")])  # the other one alone
        self.assertEqual(list(lookup.due(self.store, self, self.now)), [1])
        self.now += online.LATER
        self.assertEqual(self.run_it(), [(ANILIST, "found")])
        self.assertEqual(lookup.due(self.store, self, self.now), {})

    def test_an_answer_in_another_form_rests_that_show_alone(self):
        self.video(self.PLAIN)
        self.works = None
        self.assertEqual(self.run_it(), [(ANILIST, "failed")])
        self.now += lookup.BUSY + 1
        self.assertEqual(lookup._left(self.store, ANILIST, self.now), 0)
        self.assertGreater(lookup.due(self.store, self, self.now)[1], online.LATER - 100)

    def test_names_that_are_deleted_can_be_asked_for_at_once(self):
        self.video(self.PLAIN)
        self.store.db.execute("INSERT INTO service_rest VALUES ('wikidata 1', ?)", (self.now + 999,))
        self.broken = {sharing.ANILIST: online.Unanswered("the service answered 500", whole=False)}
        self.run_it()
        self.broken = {}
        lookup.forget(self.store, ANILIST)
        self.assertGreater(lookup._left(self.store, "wikidata 1", self.now), 0)  # and those of another stay
        self.now += lookup.BUSY + 1
        self.assertEqual(self.run_it(), [(ANILIST, "found")])

    def test_only_a_number_that_anilist_lacks_keeps_names(self):
        self.video(self.PLAIN)
        self.assertEqual(self.run_it(), [(ANILIST, "found")])
        self.assertTrue(self.texts())
        self.works[6] = entry(6)
        self.store.db.execute("UPDATE show SET year = 2017")  # another way to ask, and now two works fit
        self.works[5]["startDate"] = self.works[6]["startDate"] = {"year": 2017}
        self.assertEqual((self.run_it(), self.texts()), ([(ANILIST, "two_answers")], []))
        self.store.db.execute("INSERT INTO show_id VALUES ('mal', '77', 1)")
        self.assertEqual(self.run_it(), [(ANILIST, "unknown")])
        self.assertEqual([s.answer for s in lookup.states(self.store)], ["unknown"])  # there were no names to keep

    def test_a_show_waits_only_as_long_as_the_first_service(self):
        self.video()
        self.allowed = {sharing.WIKIDATA, sharing.ANILIST}
        self.store.db.execute("INSERT INTO show_id VALUES ('mal', '77', 1)")
        for service, wait in ((WIKIDATA, 900), (ANILIST, 300)):
            self.store.db.execute("INSERT INTO service_rest VALUES (?, ?)", (service, self.now + wait))
        self.assertEqual(lookup.due(self.store, self, self.now), {1: 300})

    def test_the_title_waits_for_a_number_that_wikidata_may_have(self):
        self.video()
        self.allowed = {sharing.WIKIDATA, sharing.ANILIST}
        self.works = {5: entry(5, year=1999)}
        self.broken = {sharing.WIKIDATA: online.Unanswered("the service answered 429", 1000)}
        self.assertEqual(self.run_it(), [(WIKIDATA, "failed")])
        self.assertEqual([r for r, _ in self.asked], ["Wikidata"])
        self.broken = {}
        self.now += 1001
        self.assertEqual(self.run_it(), [(WIKIDATA, "found"), (ANILIST, "found")])

    def test_an_answer_of_wikidata_from_before_is_asked_for_again_once(self):
        self.video()
        self.allowed = {sharing.WIKIDATA}
        self.run_it()
        self.store.db.execute("UPDATE asked SET leads = '[\"11\"]'")  # as an older version wrote it
        self.assertEqual((self.run_it(), self.run_it()), ([(WIKIDATA, "found")], []))

    def test_many_numbers_are_cut_to_the_limit(self):
        self.video()
        self.allowed = {sharing.WIKIDATA, sharing.ANILIST}
        self.items, self.works = table(*({"w": "http://www.wikidata.org/entity/Q7", "n": str(n)} for n in range(100, 140))), {}
        self.assertEqual(self.run_it()[-1], (ANILIST, "unknown"))
        self.assertEqual(sum(r == "AniList" for r, _ in self.asked), lookup.ENTRIES)

    def test_an_apostrophe_is_tried_three_times_at_most(self):
        self.assertEqual(len(lookup._apostrophes("Orrins Lamps Burns Coals Winters")), 3)

    def test_what_is_due_and_how_long_it_waits(self):
        self.video(self.PLAIN)
        due = lambda: lookup.due(self.store, self, self.now)
        self.assertEqual(due(), {1: 0})
        self.allowed = set()
        self.assertEqual(due(), {})
        self.allowed = {sharing.ANILIST}
        self.broken = {sharing.ANILIST: online.Unanswered("the service answered 429", 60)}
        self.run_it()
        self.assertEqual(due(), {1: 60})
        self.broken = {}
        self.now += 61
        self.assertEqual(due(), {1: 0})
        self.run_it()
        self.assertEqual(due(), {})

    def test_the_others_are_asked_without_it_and_it_without_them(self):
        self.video()
        self.allowed = {sharing.WIKIDATA, sharing.ANN, sharing.ANILIST}
        self.works = {5: entry(5, year=1999)}  # the library knows no year here
        self.assertEqual(self.run_it(), [(WIKIDATA, "found"), (ANN, "found"), (ANILIST, "found")])

    def test_a_video_that_was_not_read_yet_counts_and_one_that_may_be_no_anime_does_not(self):
        self.video(self.PLAIN)
        for state, asked in (("ready", 1), (None, 1), ("skipped", 0), ("asks", 0), ("held", 0)):
            with self.subTest(state):
                lookup.forget(self.store, ANILIST)
                self.store.db.execute("UPDATE file SET state = ?, reason = 'no_captions'", (state,))
                self.assertEqual(len(self.run_it()), asked)


class Seasons(Case):
    def test_sequels_are_followed_and_other_works_are_not(self):
        self.video()
        self.casts = {
            "11": cast("11", ("EN", "One"), sequel="12"),
            "12": cast("12", ("EN", "Two"), sequel="11"),
        }
        self.run_it()
        self.assertEqual(self.texts(ANN), ["One", "Two"])
        self.assertEqual([q for r, q in self.asked if r != "Wikidata"], ["11", "12"])

        lookup.forget(self.store, ANN)
        self.casts["11"] = cast("11", ("EN", "One"), sequel="12", rel="spinoff")
        self.run_it()
        self.assertEqual(self.texts(ANN), ["One"])

    def test_the_numbers_of_all_seasons_are_asked_together(self):
        self.video()
        self.items = items(("Q7", "11"), ("Q7", "12"))
        self.casts = {n: cast(n, ("EN", f"Name {n}")) for n in ("11", "12")}
        self.run_it()
        self.assertIn("wdt:P527?/wdt:P1985", self.asked[0][1])
        self.assertEqual((self.asked[-1][1], self.texts(ANN)), ("11/12", ["Name 11", "Name 12"]))

    def test_a_long_line_of_sequels_ends(self):
        self.video()
        self.casts = {str(n): cast(n, ("EN", f"Name {n}"), sequel=n + 1) for n in range(11, 60)}
        self.run_it()
        self.assertEqual(len(self.texts(ANN)), lookup.ENTRIES)

    def test_an_entry_without_a_cast(self):
        self.video()
        self.people, self.casts = table(), {"11": cast("11")}
        self.assertEqual(self.run_it(), [(WIKIDATA, "none"), (ANN, "none")])
        self.assertEqual(self.state(), ["none"])


class Pace(Case):
    def test_requests_to_one_service_keep_their_distance(self):
        self.video()
        self.casts = {"11": cast("11", sequel="12"), "12": cast("12")}
        self.run_it()
        self.assertEqual(len(self.asked), 4)
        self.assertEqual([round(s, 1) for s in self.slept], [1.1, 1.1])

    def test_a_service_that_refuses_is_left_alone_as_long_as_it_says(self):
        self.video()
        self.video("Tin Meadow [tvdbid-200]/Season 01/Tin Meadow - S01E01.mkv")
        self.broken = {sharing.WIKIDATA: online.Unanswered("the service answered 429", 1000)}
        self.assertEqual((self.run_it(), len(self.asked)), ([(WIKIDATA, "failed")], 1))  # the second show waits too
        self.broken = {}
        self.now += 900
        self.assertEqual((self.run_it(), len(self.asked), self.slept), ([], 1, []))
        self.now += 101
        self.assertEqual(len(self.run_it()), 4)

    def test_a_request_of_another_process_is_not_joined(self):
        self.video()
        until = self.now + lookup.BUSY - 1
        self.store.db.execute("INSERT INTO service_rest VALUES ('wikidata', ?)", (until,))
        self.assertEqual((self.run_it(), self.asked), ([], []))
        self.store.db.execute("UPDATE service_rest SET until = ?", (self.now + 1e8,))  # written with a wrong clock
        self.assertEqual(len(self.run_it()), 2)

    def test_an_answer_of_another_form_is_a_failure(self):
        self.video()
        for data in (b"", b"<html>", b"[]", b'{"results": 1}', b'{"results": {"bindings": [{"w": 1}]}}'):
            with self.subTest(data=data):
                self.items = data
                self.assertEqual(self.run_it(), [(WIKIDATA, "failed")])
                self.assertEqual(self.run_it(), [])
                self.now += online.LATER + 1
        self.items = items(("Q7", "11"))
        entity = b'<!DOCTYPE ann [<!ENTITY a "b">]><ann></ann>'
        for n, data in enumerate((b"", b"<html></html>", entity, b"<ann>")):
            with self.subTest(data=data), mock.patch("tests.test_lookup.ann", lambda *_, d=data: d):
                self.assertEqual(self.run_it()[-1], (ANN, "failed"), n)
                self.now += online.LATER + 1

    def test_a_text_that_is_no_name_is_left_out(self):
        self.video()
        self.people = table({"l": "x" * 200}, {"l": "123"}, {"l": " "}, {"l": "Mira\n  Voss"})
        self.run_it()
        self.assertEqual(self.texts(WIKIDATA), ["Mira Voss"])


class Migration(Case):
    def test_going_back_takes_only_the_names(self):
        self.video()
        self.run_it()
        st.migrate(self.store.db, self.store.folder, MIGRATIONS.index(SHOW_NAMES))
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM show").fetchone()[0], 1)
        st.migrate(self.store.db, self.store.folder)
        self.assertEqual((self.texts(), self.state()), ([], ["open"]))


class Online(AccessCase):
    def setUp(self):
        super().setUp()
        case = self

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                case.sent = self.rfile.read(int(self.headers["Content-Length"]))
                self.do_GET()

            def do_GET(self):
                case.seen.append((self.path, dict(self.headers)))
                status, headers, body = case.answer
                self.send_response(status)
                for pair in headers.items():
                    self.send_header(*pair)
                self.end_headers()
                with contextlib.suppress(OSError):
                    self.wfile.write(body)

            def log_message(self, *_):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.seen, self.answer = [], (200, {}, b"hello")
        self.share = sharing.Share("Made-up", "names", f"127.0.0.1:{server.server_port}", "A number.")
        self.sharing = sharing.Sharing(self.access, (self.share,))
        self.token = self.ready()
        for one in (mock.patch.object(online, "SCHEME", "http"), mock.patch.dict("os.environ", {"no_proxy": "*"})):
            one.start()
            self.addCleanup(one.stop)

    def get(self):
        return online.get(self.sharing, self.share, "/x", {"q": "a b&c"}, "text/plain")

    def failed(self):
        with self.assertRaises(online.Unanswered) as caught:
            self.get()
        self.assertNotIn("127.0.0.1", str(caught.exception))
        return caught.exception.wait

    def test_it_asks_only_with_a_permission(self):
        self.refused("permission", self.get)
        self.assertEqual(self.seen, [])
        self.sharing.choose(self.token, self.share.id, True)
        self.assertEqual(self.get(), b"hello")
        path, headers = self.seen[0]
        self.assertEqual((path, headers["User-Agent"]), ("/x?q=a+b%26c", online.AGENT))

    def test_a_question_can_go_in_the_body(self):
        self.sharing.choose(self.token, self.share.id, True)
        query = {"query": "x", "variables": {"id": 5}}
        self.assertEqual(online.get(self.sharing, self.share, "/x", query, "text/plain", post=True), b"hello")
        self.assertEqual((self.seen[0][0], json.loads(self.sent)), ("/x", query))
        self.assertEqual(self.seen[0][1]["Content-Type"], "application/json")

    def test_it_goes_nowhere_else(self):
        self.sharing.choose(self.token, self.share.id, True)
        self.answer = (302, {"Location": f"http://{self.share.address}/other"}, b"")
        self.assertEqual(self.failed(), online.LATER)
        self.assertEqual(len(self.seen), 1)

    def test_a_refusal_is_for_everything_and_other_failures_are_not(self):
        self.sharing.choose(self.token, self.share.id, True)
        for status, headers, whole, wait in ((429, {}, True, online.LATER), (503, {}, True, online.LATER),
                                             (500, {"Retry-After": "90"}, True, 90), (500, {}, False, online.SOON),
                                             (404, {}, False, online.LATER)):  # fmt: skip
            self.answer = (status, headers, b"")
            with self.assertRaises(online.Unanswered) as caught:
                self.get()
            self.assertEqual((caught.exception.whole, caught.exception.wait), (whole, wait), status)
        with self.assertRaises(online.Unanswered) as caught:
            online.get(self.sharing, self.share, "/x", {}, "text/plain", timeout=0.0)
        self.assertEqual((caught.exception.whole, caught.exception.wait), (False, online.SOON))
        for headers, limit, wait in (({"Transfer-Encoding": "chunked"}, online.LARGEST, online.SOON), ({}, 4, online.LATER)):
            self.answer = (200, headers, b"hello")  # breaks off, and is too large
            with mock.patch.object(online, "LARGEST", limit), self.assertRaises(online.Unanswered) as caught:
                self.get()
            self.assertEqual((caught.exception.whole, caught.exception.wait), (False, wait))

    def test_one_permission_can_be_for_every_wiki_of_a_host(self):
        share = sharing.Share("Made-up", "names", "*.example.com", "A title.")
        sharings = sharing.Sharing(self.access, (share,))
        sharings.choose(self.token, share.id, True)
        for at in (None, "", "a.b", "a/b", "a@b", "-a", "A", "a:1", "x" * 64):
            with self.subTest(at), self.assertRaises(ValueError):
                online.get(sharings, share, "/x", {}, "text/plain", at=at)
        with self.assertRaises(ValueError):
            online.get(self.sharing, self.share, "/x", {}, "text/plain", at="a")
        asked = []
        with mock.patch.object(online.urllib.request.OpenerDirector, "open", lambda _, r, **k: asked.append(r.full_url) or 1 / 0):
            with self.assertRaises(ZeroDivisionError):
                online.get(sharings, share, "/x", {"q": 1}, "text/plain", at="a-1")
        self.assertEqual(asked, ["http://a-1.example.com/x?q=1"])
        for to, moved in (("https://b.example.com/y", "b"), ("https://b.c.example.com/y", None), ("https://b.example.com.evil.org/", None),
                          ("http://b.example.com/", None), ("https://b.example.com@evil.org/", None), ("/y", None), ("", None)):  # fmt: skip
            self.assertEqual(online._moved(share, {"Location": to}), moved, to)
        self.assertIsNone(online._moved(self.share, {"Location": "https://b.example.com/"}))

    def test_how_long_a_service_wants_to_be_left_alone(self):
        self.sharing.choose(self.token, self.share.id, True)
        for said, wait in (("1000", 1000), ("5", 60), ("9999999999", online.LONGEST), ("soon", online.LATER),
                           ("Wed, 21 Oct 2015 07:28:00 GMT", 60)):  # fmt: skip
            self.answer = (429, {"Retry-After": said}, b"")
            self.assertEqual(self.failed(), wait, said)

    def test_an_answer_has_a_largest_size(self):
        self.sharing.choose(self.token, self.share.id, True)
        with mock.patch.object(online, "LARGEST", 4):
            self.failed()



class Address(unittest.TestCase):
    def test_the_connection_is_encrypted(self):
        self.assertEqual(online.SCHEME, "https")
        self.assertTrue(all("/" not in s.address and ":" not in s.address for s in sharing.KNOWN))


if __name__ == "__main__":
    unittest.main()
