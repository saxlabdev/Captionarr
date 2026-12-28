"""C31: the names of a show from Wikidata and ANN. Every answer here is made up, and no test leaves the computer."""

import contextlib
import http.server
import json
import threading
import unittest
from unittest import mock

from captionarr import glossary, library, lookup, names, online, sharing
from captionarr import store as st
from captionarr.lookup import ANN, WEEK, WIKIDATA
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


class Case(LibraryCase):
    def setUp(self):
        super().setUp()
        self.now, self.asked, self.slept = 1e9, [], []
        self.items, self.people = items(("Q7", "11")), table({"l": "Mira Voss", "a": "The Lamplighter"}, {"l": "Oren"})
        self.casts = {"11": cast("11", ("EN", "Mira Voss"), ("JA", "Tamsin Reed/Old Tamsin (young)"), ("FR", "Nul"))}
        self.allowed, self.broken = {sharing.WIKIDATA, sharing.ANN}, {}

    def video(self, name="Sable Harbor [tvdbid-100]/Season 01/Sable Harbor - S01E01.mkv", state="ready"):
        path = self.put(name, name)
        library.sweep(self.store, self.now - 1000)
        self.store.db.execute("UPDATE file SET state = ?, reason = 'no_captions' WHERE path = ?", (state, str(path).encode()))
        return path

    @contextlib.contextmanager
    def sending(self, share):
        if share not in self.allowed:
            raise sharing.Refused("permission")
        yield

    def get(self, permissions, share, path, query, accept):
        with permissions.sending(share):
            self.asked.append((share.recipient, next(iter(query.values()))))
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

        def once(*given):
            answer = get(*given)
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

    def test_it_goes_nowhere_else(self):
        self.sharing.choose(self.token, self.share.id, True)
        self.answer = (302, {"Location": f"http://{self.share.address}/other"}, b"")
        self.assertEqual(self.failed(), online.LATER)
        self.assertEqual(len(self.seen), 1)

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
