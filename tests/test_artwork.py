"""C45: posters come from the operator's own services, with a permission and only for a certain match."""

import contextlib
import http.server
import json
import pathlib
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest import mock

from captionarr import access, artwork, sharing
from captionarr.artwork import Entry, Gallery, Wanted, match
from captionarr.store import Store

JPEG, PNG = b"\xff\xd8\xff made up", b"\x89PNG\r\n\x1a\n made up"
KEY = "madeupkey0123456789"
GOOD = "a made-up password"


def entry(title="Harbor", year=2020, film=False, **ids):
    return Entry(title, year, film, ids, {})


class Matching(unittest.TestCase):
    def found(self, one, *entries):
        return match(one, list(entries))

    def test_a_public_number_wins_over_a_title(self):
        right = entry("Another title", 1999, tvdb="5")
        self.assertIs(self.found(Wanted(1, "Harbor", 2020, False, {"tvdb": "5"}), entry(), right), right)

    def test_the_same_title_with_another_number_is_another_show(self):
        self.assertIsNone(self.found(Wanted(1, "Harbor", 2020, False, {"tvdb": "5"}), entry(tvdb="6")))

    def test_a_number_at_tmdb_or_tvdb_counts_for_the_same_kind_only(self):
        for name in ("tmdb", "tvdb"):
            film, series = entry("A", film=True, **{name: "5"}), entry("B", **{name: "5"})
            self.assertIs(self.found(Wanted(1, "x", None, True, {name: "5"}), series, film), film)
            self.assertIs(self.found(Wanted(1, "x", None, False, {name: "5"}), series, film), series)
            self.assertIsNone(self.found(Wanted(1, "x", None, None, {name: "5"}), series))

    def test_a_number_is_one_whatever_its_letters(self):
        self.assertEqual(artwork._ids({"Imdb": "TT12", "tvdb": True, "tmdb": 0}), {"imdb": "tt12"})

    def test_a_title_needs_the_year_and_has_to_be_the_only_one(self):
        old, new = entry(year=1990), entry("harbor!", 2020)
        self.assertIs(self.found(Wanted(1, "Harbor", 2020, False, {}), old, new), new)
        for one in ((old, new), (old,), (entry(year=None),)):  # without a year a title says too little
            self.assertIsNone(self.found(Wanted(1, "Harbor", None, False, {}), *one))
        self.assertIsNone(self.found(Wanted(1, "Harbor", 2021, False, {}), old, new))
        self.assertIsNone(self.found(Wanted(1, "!!", None, False, {}), entry("??")))


class Setting(unittest.TestCase):
    def test_an_address_is_always_written_in_the_same_way(self):
        found = artwork.named({"CAPTIONARR_SONARR": " http://192.168.1.5:8989/sonarr/ ", "CAPTIONARR_RADARR": ""})
        self.assertEqual([(s.name, a) for s, a in found], [("Sonarr", "http://192.168.1.5:8989/sonarr")])

    def test_what_is_no_address_is_refused_and_not_repeated(self):
        for bad in ("192.168.1.5", "ftp://a", "http://me:secret@a", "http://a/?key=secret", "http://a/../b", "http://a:x", "http://a:0"):
            with self.subTest(bad), self.assertRaises(ValueError) as caught:
                artwork.named({"CAPTIONARR_SONARR": bad})
            self.assertNotIn("secret", str(caught.exception))

    def test_only_pictures_are_taken_for_one(self):
        self.assertEqual([artwork._type(d) for d in (JPEG, PNG, b"RIFF1234WEBP", b"<svg>", b"<html>", b"")],
                         ["image/jpeg", "image/png", "image/webp", None, None, None])  # fmt: skip


class Served(unittest.TestCase):
    """Three made-up services at one address, each below a path of its own."""

    def setUp(self):
        self.asked, self.status, self.closes, self.special = [], 200, False, {}
        self.lists = {
            "/s/api/v3/series": [{"id": 7, "title": "Harbor", "year": 2020, "tvdbId": 5, "tmdbId": 0, "images": [
                {"coverType": "poster", "url": "/MediaCover/7/poster.jpg?lastWrite=1"},
                {"coverType": "fanart", "url": "/MediaCover/7/fanart.jpg?lastWrite=1"}, {"coverType": "banner"}]}],
            "/j/Items": {"Items": [{"Id": "ab", "Name": "Harbor", "ProductionYear": 2020, "Type": "Series",
                         "ProviderIds": {"Tvdb": "5"}, "ImageTags": {"Primary": "t1"}, "BackdropImageTags": []}]},
        }  # fmt: skip
        self.pictures = {"/s": JPEG, "/j": PNG}
        case = self

        class Answers(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                case.asked.append((self.path, dict(self.headers)))
                path = self.path.partition("?")[0]
                if path in case.special:
                    return case.special[path](self)
                body = json.dumps(case.lists[path]).encode() if path in case.lists else case.pictures[path[:2]]
                self.send_response(case.status)
                self.send_header("Content-Length", str(len(body)))
                if case.status == 302:
                    self.send_header("Location", "/s/elsewhere")
                if case.closes:
                    self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answers)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        with Store(self.folder) as store:
            self.add(store, 1, "Harbor", 2020, ("tvdb", "5"))
            self.add(store, 2, "Nobody knows it", 2001)
        (self.folder / "key").write_text(f"{KEY}\n", encoding="ascii")
        top = f"http://127.0.0.1:{server.server_address[1]}"
        self.environ = {"CAPTIONARR_SONARR": f"{top}/s", "CAPTIONARR_SONARR_KEY": str(self.folder / "key"),
                        "CAPTIONARR_JELLYFIN": f"{top}/j", "CAPTIONARR_JELLYFIN_KEY": str(self.folder / "key")}  # fmt: skip
        previous = access.COST
        access.COST = (2**4, 8, 1)
        self.addCleanup(setattr, access, "COST", previous)
        self.access = access.Access(self.folder)
        self.token = self.access.set_up(self.access.invite(), GOOD)
        self.sharing = sharing.Sharing(self.access, artwork.known(self.environ))
        self.now = 0.0
        self.gallery = Gallery(self.folder, self.sharing, self.environ, lambda: self.now)

    def add(self, store, number, title, year, *ids):
        store.db.execute("INSERT INTO show (id, title, year, created) VALUES (?, ?, ?, 0)", (number, title, year))
        store.db.execute("INSERT INTO item (show, season, episode, created) VALUES (?, 1, '1', 0)", (number,))
        for pair in ids:
            store.db.execute("INSERT INTO show_id (provider, value, show) VALUES (?, ?, ?)", (*pair, number))

    def allow(self, name, yes=True):
        one = next(s for s in self.sharing.known if name in s.recipient)
        self.sharing.choose(self.token, one.id, yes)

    def looked(self):
        """What there is once nothing more comes."""
        self.gallery.look()
        if self.gallery._thread:
            self.gallery._thread.join(20)
        return self.gallery.look()

    def state(self, name):
        return next(s.state for s in self.looked().sources if s.name == name)

    def test_without_a_permission_nobody_is_asked(self):
        found = self.looked()
        self.assertEqual((found.shows, self.asked), ((), []))
        self.assertEqual({s.state for s in found.sources}, {"off"})

    def test_a_certain_match_gets_both_pictures_and_the_other_show_none(self):
        self.allow("Sonarr")
        (one,) = self.looked().shows
        self.assertEqual(one.show, 1)
        self.assertTrue(one.poster and one.backdrop)
        self.assertEqual((self.gallery.picture(1, "poster").type, self.gallery.picture(1, "poster").data), ("image/jpeg", JPEG))
        self.assertIsNone(self.gallery.picture(2, "poster"))
        self.assertEqual([p for p, _ in self.asked],
                         ["/s/api/v3/series", "/s/api/v3/mediacover/7/poster-500.jpg", "/s/api/v3/mediacover/7/fanart-360.jpg"])  # fmt: skip

    def test_the_key_is_in_a_header_and_in_no_address(self):
        self.allow("Sonarr")
        self.allow("Jellyfin")
        self.looked()
        for path, headers in self.asked:
            self.assertNotIn(KEY, path)
            self.assertIn(KEY, headers["X-Api-Key"] if path.startswith("/s") else headers["Authorization"])

    def test_the_picture_that_was_chosen_in_jellyfin_comes_first(self):
        self.allow("Sonarr")
        self.allow("Jellyfin")
        self.looked()
        self.assertEqual(self.gallery.picture(1, "poster").data, PNG)
        self.assertEqual(self.gallery.picture(1, "backdrop").data, JPEG)  # Jellyfin has none

    def test_what_is_no_longer_allowed_is_no_longer_shown(self):
        self.allow("Sonarr")
        self.assertTrue(self.looked().shows)
        self.allow("Sonarr", False)
        self.assertEqual(self.looked().shows, ())
        self.assertIsNone(self.gallery.picture(1, "poster"))

    def test_a_visit_is_one_line_in_the_record(self):
        self.allow("Sonarr")
        self.looked()
        lines = [x for x in self.access.record.read(None, 100, "send").lines]
        self.assertEqual([(x.about, x.result) for x in lines], [("Your own Sonarr: posters", "done")])

    def test_only_a_picture_that_changed_is_fetched_again(self):
        self.allow("Sonarr")
        first = self.looked().shows
        self.asked.clear()
        self.assertEqual((self.looked().shows, self.asked), (first, []))
        self.now += artwork.FRESH
        self.lists["/s/api/v3/series"][0]["images"][0]["url"] = "/MediaCover/7/poster.jpg?lastWrite=2"
        second = self.looked().shows
        self.assertEqual([p for p, _ in self.asked], ["/s/api/v3/series", "/s/api/v3/mediacover/7/poster-500.jpg"])
        self.assertNotEqual(first[0].poster, second[0].poster)
        self.assertEqual(first[0].backdrop, second[0].backdrop)

    def test_a_new_show_does_not_wait_for_an_hour(self):
        self.allow("Sonarr")
        self.looked()
        with contextlib.closing(sqlite3.connect(self.folder / "state.db", isolation_level=None)) as db:
            db.execute("INSERT INTO show (id, title, year, created) VALUES (3, 'New', 2026, 0)")
            db.execute("INSERT INTO item (show, season, episode, created) VALUES (3, 1, '1', 0)")
        self.lists["/s/api/v3/series"].append({"id": 8, "title": "New", "year": 2026, "images": [{"coverType": "poster"}]})
        self.now += artwork.SOON
        self.assertEqual([s.show for s in self.looked().shows], [1, 3])

    def test_it_says_what_is_wrong_and_goes_on_later(self):
        self.allow("Sonarr")
        for status, said in ((401, "key"), (500, "answer"), (302, "answer")):
            self.status = status
            self.assertEqual(self.state("Sonarr"), said)
            self.now += artwork.AGAIN
        self.assertNotIn("/s/elsewhere", [p for p, _ in self.asked])
        self.status, good = 200, self.lists["/s/api/v3/series"]
        for odd in ({}, [5], [{"id": "x", "images": [{"coverType": "poster"}]}]):
            self.lists["/s/api/v3/series"] = odd
            self.assertIn(self.state("Sonarr"), ("answer", "good"))
            self.now += artwork.FRESH
        self.lists["/s/api/v3/series"] = good
        self.assertEqual(self.state("Sonarr"), "good")
        self.assertTrue(self.looked().shows)

    def test_a_key_that_is_none_is_not_sent(self):
        self.allow("Sonarr")
        for text in ("", "short", f"{KEY}\r\nX-Other: 1"):
            (self.folder / "key").write_text(text, encoding="ascii")
            self.assertEqual(self.state("Sonarr"), "key")
            self.now += artwork.AGAIN
        self.assertEqual(self.asked, [])

    def test_what_is_no_picture_is_left_out(self):
        self.allow("Sonarr")
        self.pictures["/s"] = b"<svg xmlns='http://www.w3.org/2000/svg'><script/></svg>"
        self.assertEqual(self.looked().shows, ())

    def many(self, count=5):
        """Shows 11 and so on, each with a poster at Sonarr."""
        with Store(self.folder) as store:
            for n in range(11, 11 + count):
                self.add(store, n, f"Show {n}", 2000)
        self.lists["/s/api/v3/series"] = [
            {"id": n, "title": f"Show {n}", "year": 2000, "images": [{"coverType": "poster"}]} for n in range(11, 11 + count)]

    def sends(self, headers, *parts, wait=0.0):
        def answer(handler):
            handler.send_response(200)
            for name, value in headers.items():
                handler.send_header(name, value)
            handler.end_headers()
            with contextlib.suppress(OSError):
                for part in parts:
                    handler.wfile.write(part)
                    handler.wfile.flush()
                    time.sleep(wait)
            handler.close_connection = True

        return answer

    def test_a_permission_that_is_taken_back_during_a_visit_ends_it(self):
        for closes in (False, True):
            with self.subTest(closes=closes):
                self.closes = closes
                if not closes:
                    self.many()
                body = json.dumps(self.lists["/s/api/v3/series"]).encode()

                def answer(handler, body=body):
                    self.allow("Sonarr", False)
                    self.sends({"Content-Length": len(body), **({"Connection": "close"} if self.closes else {})}, body)(handler)
                    handler.close_connection = self.closes

                self.special["/s/api/v3/series"] = answer
                self.allow("Sonarr")
                self.asked.clear()
                self.gallery.look()
                self.gallery._thread.join(20)
                self.assertEqual([p for p, _ in self.asked], ["/s/api/v3/series"])
                self.assertEqual((self.gallery.look().shows, self.state("Sonarr")), ((), "off"))

    def test_a_service_that_ends_every_connection_still_gives_all_and_each_is_in_the_record(self):
        self.many()
        self.closes = True
        self.allow("Sonarr")
        self.assertEqual([s.show for s in self.looked().shows], [11, 12, 13, 14, 15])
        self.assertEqual(len(self.access.record.read(None, 100, "send").lines), 6)

    def test_a_bad_picture_holds_up_no_other_one(self):
        self.many()
        self.allow("Sonarr")
        path = "/s/api/v3/mediacover/12/poster-500.jpg"
        large = JPEG + bytes(artwork.PICTURE)
        for name, answer in {
            "too large": self.sends({"Content-Length": len(large)}, large),
            "cut off": self.sends({"Content-Length": 1000}, JPEG),
            "slow": self.sends({"Content-Length": 1000}, JPEG, *[b"x"] * 60, wait=0.05),
            "silent": self.sends({}),
        }.items():
            with self.subTest(name), mock.patch.object(artwork, "EACH", 0.5):
                self.special[path] = answer
                found = self.looked()
                self.assertEqual([s.show for s in found.shows], [11, 13, 14, 15])
                self.assertEqual(found.sources[1].state, "good")
                self.gallery._forget("Sonarr")
        self.special.clear()
        self.assertEqual(len(self.looked().shows), 5)

    def test_a_visit_that_takes_too_long_is_ended_and_taken_up_again(self):
        self.many()
        self.allow("Sonarr")
        slow = self.sends({"Content-Length": len(JPEG)}, b"", JPEG, wait=0.25)
        self.special = {f"/s/api/v3/mediacover/{n}/poster-500.jpg": slow for n in range(11, 16)}
        with mock.patch.object(artwork, "LONGEST", 0.7):
            self.gallery.look()
            self.gallery._thread.join(20)
            self.assertLess(len(self.gallery._found["Sonarr"]), 5)
            for _ in range(8):
                self.looked()
        self.assertEqual(len(self.looked().shows), 5)

    def test_pictures_that_all_stall_are_not_asked_for_without_a_pause(self):
        self.many()
        self.allow("Sonarr")
        stalled = self.sends({"Content-Length": 1000}, JPEG, b"", wait=0.4)
        self.special = {f"/s/api/v3/mediacover/{n}/poster-500.jpg": stalled for n in range(11, 16)}
        with mock.patch.object(artwork, "LONGEST", 0.7), mock.patch.object(artwork, "EACH", 0.1):
            self.assertEqual(self.state("Sonarr"), "away")
            visits = [p for p, _ in self.asked].count("/s/api/v3/series")
            for _ in range(3):
                self.looked()
        self.assertEqual((visits, [p for p, _ in self.asked].count("/s/api/v3/series")), (1, 1))

    def test_forbidding_and_allowing_during_a_picture_loses_no_other_one(self):
        self.many()
        self.allow("Sonarr")
        self.assertEqual(len(self.looked().shows), 5)
        self.now += artwork.FRESH
        self.lists["/s/api/v3/series"][0]["images"][0]["url"] = "changed"
        path = "/s/api/v3/mediacover/11/poster-500.jpg"

        def answer(handler):
            del self.special[path]
            self.allow("Sonarr", False)
            self.gallery.look()
            self.allow("Sonarr")
            self.sends({"Content-Length": len(JPEG)}, JPEG)(handler)

        self.special[path] = answer
        self.looked()
        self.assertEqual(len(self.looked().shows), 5)

    def test_an_old_picture_stays_if_the_new_one_does_not_come(self):
        self.allow("Sonarr")
        self.looked()
        self.lists["/s/api/v3/series"][0]["images"][0]["url"] = "changed"
        self.special["/s/api/v3/mediacover/7/poster-500.jpg"] = self.sends({"Content-Length": 1000}, JPEG)
        self.now += artwork.FRESH
        self.looked()
        self.assertEqual(self.gallery.picture(1, "poster").data, JPEG)

    def test_what_is_forbidden_takes_no_room_and_a_full_one_is_said(self):
        self.allow("Jellyfin")
        with mock.patch.object(artwork, "ROOM", artwork.PICTURE + 5):  # for one picture
            self.assertTrue(self.looked().shows)
            self.allow("Sonarr")
            self.assertEqual(self.state("Sonarr"), "full")
            self.allow("Jellyfin", False)
            self.now += artwork.FRESH
            self.looked()
            self.assertEqual(self.gallery.picture(1, "poster").data, JPEG)

    def test_the_log_holds_no_key_and_no_address(self):
        self.allow("Sonarr")
        with (mock.patch.object(self.sharing, "sending", side_effect=sqlite3.OperationalError(KEY)),
              self.assertLogs("uvicorn.error") as log):  # fmt: skip
            self.assertEqual(self.state("Sonarr"), "away")
        self.assertEqual([r.getMessage() for r in log.records], ["No pictures from Sonarr: OperationalError"])

    def test_a_key_never_crosses_the_internet_openly(self):
        for address in ("http://93.184.216.34:80", "http://169.254.169.254:80", "https://169.254.169.254:443"):
            with self.subTest(address), self.assertRaisesRegex(artwork.Unusable, "address"):
                artwork._Link(artwork.SERVICES[1], address, KEY)


if __name__ == "__main__":
    unittest.main()
