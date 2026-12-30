"""C47: hearing on another computer. The recogniser is made up, and both ends are on this one."""

import contextlib
import dataclasses
import http.client
import json
import os
import pathlib
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from captionarr import ear, recognition, remote, sharing, signing, speech
from captionarr.access import Access
from captionarr.recognition import Word
from captionarr.remote import Away, Broken, Remote
from captionarr.speech import Limits, Passage
from captionarr.store import Store
from tests import test_speech
from tests.test_access import GOOD
from tests.test_access import Case as AccessCase
from tests.test_speech import SECRET, Tones

KEY = "k" * 40
SOUND = bytes(range(256)) * 20


class Made(Tones):
    """Remembers how it was made, and says everything that a recogniser can say."""

    def __init__(self, language="en", prompt="", lines=()):
        super().__init__(language=language, prompt=" ".join(text for *_, text in lines) or prompt)

    def hear(self, samples, begin=0.0):
        yield Limits({"a": 0.1 + 0.2, "b": None}, "made up")
        yield from super().hear(samples)
        yield Word(" naïve “word”", 0.1, 1 / 3, 0.7000000000000001)
        yield Word("untimed", None, None, None)
        yield Word(f"from {begin}", None, None, None)
        yield Passage(0.0, 1 / 3, 0.25, 1.5, -0.123456789012345, None)


class Case(unittest.TestCase):
    make = Made

    def setUp(self):
        self.made, self.sent = [], 0
        self.server = ear.Server(("127.0.0.1", 0), self.build, KEY)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def build(self, **how):
        self.made.append(self.make(**how))
        return self.made[-1]

    @contextlib.contextmanager
    def sending(self):
        self.sent += 1
        yield

    def remote(self, key=KEY, **how):
        return Remote(f"http://127.0.0.1:{self.port}", key, self.sending, **how)

    def away(self, reason, call, *given):
        with self.assertRaises(Away) as caught:
            call(*given)
        self.assertEqual(caught.exception.reason, reason)
        self.assertNotIn(SECRET, str(caught.exception))

    def raw(self, path, body, headers):
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        with contextlib.closing(link):
            link.request("POST", path, body, headers)
            answer = link.getresponse()
            return answer.status, json.loads(answer.read()), answer.getheader(signing.SIGN)


class Hearing(Case):
    def test_it_says_the_same_as_the_recogniser_itself(self):
        lines = [(0.5, 2.0, "Hello, Mira."), (301.0, 302.0, "Orrin?")]
        there, here = self.remote(lines=lines), Made(lines=lines)
        self.assertEqual(there.request(), here.request())
        self.assertEqual(there.hear(SOUND), list(here.hear(SOUND)))
        self.assertEqual(there.hear(SOUND, 300.0), list(here.hear(SOUND, 300.0)))
        self.assertEqual(len(self.made), 1)  # and is made once, because that reads the whole model

    def test_each_connection_asks_for_the_permission(self):
        there = self.remote()
        there.hear(SOUND)
        self.assertEqual(self.sent, 3)

        @contextlib.contextmanager
        def never():
            raise sharing.Refused("permission")
            yield

        there.sending = never
        with self.assertRaises(sharing.Refused):
            there.hear(SOUND)
        self.assertEqual(len(self.made[0].heard), 1)

    def test_another_version_is_refused_before_the_sound_leaves(self):
        there = self.remote()
        there.request()
        self.made[0].asked = dataclasses.replace(self.made[0].asked, engine="tones 2")
        with mock.patch.object(there, "_post", wraps=there._post) as post:
            self.away("changed", there.hear, SOUND)
        self.assertEqual([c.args[0] for c in post.call_args_list], ["/ask"])
        with mock.patch.object(there, "_ask", return_value=there.request()):  # changed just after the question
            self.away("changed", there.hear, SOUND)
        self.assertEqual(self.made[0].heard, [])

    def test_one_piece_at_a_time(self):
        there = self.remote()
        there.request()
        with self.server.ear._busy:
            self.away("busy", there.hear, SOUND)
        self.assertEqual(len(there.hear(SOUND)), 6)

    def test_a_recogniser_that_breaks_is_no_reason_to_wait(self):
        there = self.remote()
        there.request()
        with mock.patch.object(Made, "hear", side_effect=RuntimeError(f"/path/{SECRET}")):
            with self.assertRaises(Broken) as caught:
                there.hear(SOUND)
        self.assertIn("RuntimeError", str(caught.exception))
        self.assertNotIn(SECRET, str(caught.exception))
        there.hear(SOUND)
        self.assertEqual(len(self.made), 2)  # a broken one is not used again

    def test_an_answer_that_json_cannot_hold(self):
        there = self.remote()
        with mock.patch.object(Made, "hear", return_value=[Word("a", float("nan"), 1.0, None)]):
            self.assertRaises(Broken, there.hear, SOUND)


class Guarded(Case):
    def question(self, body=b"", path="/ask", key=KEY, now=None):
        clock = self.server.guard.clock() if now is None else now
        return signing.question(key.encode(), path, body, clock)

    body = json.dumps({"given": {"language": "en", "prompt": "", "lines": []}}).encode() + b"\n"

    def test_without_the_key_nothing_is_heard(self):
        self.away("refused", self.remote(key="x" * 40).request)
        for headers in ({}, {signing.SIGN: "ü" * 64}, {**self.question(self.body), signing.TIME: "1"}):
            status, said, sign = self.raw("/ask", self.body, {k: v.encode("latin-1") for k, v in headers.items()})
            self.assertEqual((status, said, sign), (403, {"reason": "key"}, None))
        for at in ("", "soon", "-5", "²"):  # signed, and still no time
            sign = signing._sign(KEY.encode(), "question", "POST", "/ask", at, "1", "2")
            guard, headers = self.server.guard, {signing.TIME: at, signing.ONCE: "1", signing.DIGEST: "2"}
            with self.assertRaises(signing.Rejected):
                guard.admit("/ask", {**headers, signing.SIGN: sign})
        self.assertEqual(self.made, [])

    def test_the_key_and_the_names_of_the_sender_are_not_sent(self):
        sent = []
        real = http.client.HTTPConnection.send
        with mock.patch.object(http.client.HTTPConnection, "send", lambda s, d: (sent.append(bytes(d)), real(s, d))[1]):
            self.remote().hear(SOUND)
        everything = b"".join(sent)
        self.assertIn(SOUND, everything)
        for private in (KEY.encode(), socket.gethostname().encode(), str(pathlib.Path.home()).encode()):
            self.assertNotIn(private, everything)

    def test_a_question_works_once(self):
        headers = self.question(self.body)
        self.assertEqual(self.raw("/ask", self.body, headers)[0], 200)
        self.assertEqual(self.raw("/ask", self.body, headers)[:2], (403, {"reason": "repeated"}))
        self.assertEqual(self.raw("/hear", self.body, self.question(self.body))[0], 403)  # signed for the other path

    def test_a_body_that_was_changed_on_the_way(self):
        self.assertEqual(self.raw("/ask", self.body.replace(b'"en"', b'"de"'), self.question(self.body))[0], 400)
        self.assertEqual(self.made, [])

    def test_clocks_that_differ(self):
        there = self.remote()
        there.clock = lambda: self.server.guard.clock() - signing.DRIFT - 5
        self.away("clock", there.request)

    def test_old_questions_are_forgotten_only_when_they_are_too_old_anyway(self):
        now = 1e9
        guard = signing.Guard(KEY, lambda: now)
        headers = signing.question(KEY.encode(), "/ask", b"", now + signing.DRIFT)  # from a clock that is ahead
        guard.admit("/ask", headers)
        for now in (now + signing.DRIFT, now + 2 * signing.DRIFT, now + 2 * signing.DRIFT + 1):
            with self.assertRaises(signing.Rejected):
                guard.admit("/ask", headers)

    def test_a_body_without_a_signature_is_never_read(self):
        with socket.create_connection(("127.0.0.1", self.port), 5) as link:
            link.sendall(b"POST /hear HTTP/1.1\r\nContent-Length: 9000000\r\n\r\n")
            self.assertIn(b"403", link.recv(100))

    def test_too_large_or_of_another_form(self):
        large = self.question(self.body) | {"Content-Length": str(ear.LARGEST + 1)}
        with socket.create_connection(("127.0.0.1", self.port), 5) as link:
            link.sendall("\r\n".join(["POST /ask HTTP/1.1", *(f"{k}: {v}" for k, v in large.items()), "", ""]).encode())
            self.assertIn(b"413", link.recv(100))
        for body in (b"", b"[]\n", b'{"given": {}}\n', self.body + b"ab", self.body.replace(b"[]", b"[1]")):
            with self.subTest(body=body):
                self.assertEqual(self.raw("/ask", body, self.question(body))[:2], (400, {"reason": "form"}))
        for begin in ("NaN", "Infinity", '"5"', "true", "null", "1" + "0" * 400):
            asked = json.dumps({**json.loads(self.body), "request": dataclasses.asdict(Made().request())})
            body = f'{asked[:-1]}, "begin": {begin}}}'.encode() + b"\nab"
            with self.subTest(begin=begin[:9]):
                self.assertEqual(self.raw("/hear", body, self.question(body, "/hear"))[:2], (400, {"reason": "form"}))
        odd = json.dumps({**json.loads(self.body), "request": dataclasses.asdict(Made().request())}).encode() + b"\nabc"
        self.assertEqual(self.raw("/hear", odd, self.question(odd, "/hear"))[0], 400)

    def test_an_answer_that_nobody_signed(self):
        for sign in ({}, {signing.SIGN: "0" * 64}):
            with mock.patch.object(ear.signing, "answer", return_value=sign):
                self.away("refused", self.remote().request)

    def test_only_a_few_connections_at_once(self):
        with contextlib.ExitStack() as open_:
            for _ in range(ear.TOGETHER):
                link = open_.enter_context(socket.create_connection(("127.0.0.1", self.port), 5))
                link.sendall(b"POST")
            self.away("away", self.remote().request)


class Addresses(unittest.TestCase):
    def there(self, address):
        return Remote(address, KEY, contextlib.nullcontext)

    def test_only_an_address(self):
        for wrong in ("192.168.1.5:8687", "ftp://a", "http://", "http://u:p@10.0.0.1", "http://a/x", "http://a:x", "http://a?b"):
            with self.subTest(wrong), self.assertRaises(ValueError):
                self.there(wrong)

    def test_plain_http_stays_at_home(self):
        def found(*addresses):
            rows = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, 1)) for a in addresses]
            return mock.patch.object(socket, "getaddrinfo", return_value=rows)

        with mock.patch.object(http.client.HTTPConnection, "connect", autospec=True, side_effect=OSError) as connect:
            for wrong in (["8.8.8.8"], ["169.254.169.254"], ["192.168.1.5", "8.8.8.8"], ["0.0.0.0"], ["::ffff:8.8.8.8"]):
                with self.subTest(wrong), found(*wrong), self.assertRaises(Broken):
                    self.there("http://ear.example").request()
            connect.assert_not_called()
            for right in ("192.168.1.5", "10.1.2.3", "fd00::1"):
                with self.subTest(right), found(right), self.assertRaises(Away):
                    self.there("http://ear.example").request()
            # The address that was checked, because a second look could give another one.
            self.assertEqual([c.args[0].host for c in connect.call_args_list], ["192.168.1.5", "10.1.2.3", "fd00::1"])

    def test_nobody_is_there(self):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            with self.assertRaises(Away) as caught:
                self.there(f"http://127.0.0.1:{free.getsockname()[1]}").request()
        self.assertEqual(caught.exception.reason, "away")

    def test_a_key_that_is_too_short(self):
        self.assertRaises(ValueError, Remote, "http://127.0.0.1", "short", contextlib.nullcontext)

    def test_a_key_file_is_made_once_and_only_for_its_owner(self):
        with tempfile.TemporaryDirectory() as folder:
            file = pathlib.Path(folder) / "key"
            key, made = ear.key_in(file)
            self.assertEqual((made, stat.S_IMODE(file.stat().st_mode)), (True, 0o600))
            self.assertEqual(ear.key_in(file), (key, False))
            signing.checked(key)


class Program(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = pathlib.Path(folder.name)
        self.cards(1)

    def cards(self, count):
        """A stand-in for the library that knows how many graphics cards there are."""
        (self.library / "ctranslate2.py").write_text(f"def get_cuda_device_count():\n    return {count}\n")
        self.about = {**os.environ, "PYTHONPATH": str(self.library)}

    def test_without_the_card_it_does_not_start(self):
        self.cards(0)
        key = self.library / "key"
        run = [sys.executable, "-B", "-m", "captionarr.ear", str(self.library), "--key", str(key), "--port", "0"]
        place = pathlib.Path(ear.__file__).parents[1]
        said = subprocess.run(run, cwd=place, env=self.about, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual((said.returncode, said.stdout, key.exists()), (1, "", False))
        self.assertIn("did not start: no NVIDIA graphics card", said.stderr)

    def test_the_processor_can_be_chosen_by_the_setting_that_the_message_names(self):
        self.cards(0)
        self.about["CAPTIONARR_DEVICE"] = "cpu"
        self.test_it_says_at_once_that_it_answers()

    def test_it_says_at_once_that_it_answers(self):
        with tempfile.TemporaryDirectory() as folder:
            key = pathlib.Path(folder) / "key"
            run = [sys.executable, "-B", "-m", "captionarr.ear", folder, "--key", str(key), "--port", "0"]
            place = pathlib.Path(ear.__file__).parents[1]
            with subprocess.Popen(run, cwd=place, env=self.about, stdout=subprocess.PIPE, text=True) as program:
                try:
                    said = [program.stdout.readline() for _ in range(2)]
                finally:
                    program.terminate()
            self.assertIn("A new key was made", said[0])
            self.assertRegex(said[1], "answers at port [0-9]+")
            self.assertNotIn(key.read_text().strip(), "".join(said))
            self.assertNotIn(folder, "".join(said))


class Setting(Case):
    """The variables, the page Access and the service together, with a real permission."""

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        (self.folder / "key").write_text(KEY + "\n")
        self.environ = {remote.SETTING: f"http://127.0.0.1:{self.port}/", remote.KEY: str(self.folder / "key")}

    def chosen(self, **changes):
        return remote.chosen(self.folder, self.never, self.environ | changes)

    def never(self, **_):
        raise AssertionError("it was heard here")

    def test_without_the_setting_nothing_changes(self):
        for none in ({}, {remote.SETTING: " "}):
            self.assertEqual(remote.chosen(self.folder, self.never, none), self.never)
            self.assertEqual(remote.known(none), sharing.KNOWN)
        self.assertEqual([p.name for p in self.folder.iterdir()], ["key"])

    def test_it_is_heard_there_after_somebody_allowed_it(self):
        make = self.chosen()
        with self.assertRaises(sharing.Refused):
            make().request()
        self.assertEqual([p.name for p in self.folder.iterdir()], ["key"])
        entrance = Access(self.folder)
        token = entrance.set_up(entrance.invite(), GOOD)
        with self.assertRaises(sharing.Refused):
            make().request()
        permissions = sharing.Sharing(entrance, remote.known(self.environ))
        mine = permissions.choices()[-1]
        self.assertEqual((mine.address, mine.allowed), (f"http://127.0.0.1:{self.port}", False))
        permissions.choose(token, mine.id, True)
        self.assertEqual(make(lines=[(0, 1, "Mira")]).hear(SOUND), list(Made(lines=[(0, 1, "Mira")]).hear(SOUND)))
        permissions.choose(token, mine.id, False)
        with self.assertRaises(sharing.Refused):
            make().request()

    def test_a_key_that_is_not_there(self):
        for wrong in ("", str(self.folder / "none"), str(self.folder)):
            with self.subTest(wrong), self.assertRaises(Broken) as caught:
                self.chosen(**{remote.KEY: wrong})
            self.assertNotIn(str(self.folder), str(caught.exception))
        (self.folder / "key").write_text("short")
        self.assertRaises(Broken, self.chosen)

    def test_an_address_has_one_form(self):
        for given, one in (("http://Ear:8687/", "http://ear:8687"), ("http://ear", "http://ear:8687"),
                           ("https://ear", "https://ear:443"), ("http://[fd00::1]:9", "http://[fd00::1]:9")):  # fmt: skip
            self.assertEqual(remote.address({remote.SETTING: given}), one)

    def test_what_can_pass_by_itself(self):
        passes = [r for r in ("away", "busy", "changed", "clock", "refused") if Away(r).passes]
        self.assertEqual(passes, ["away", "busy", "changed"])


class Allowed(AccessCase):
    def test_the_permission_holds_for_this_address_only(self):
        token = self.ready()
        one, other = remote.share("http://10.0.0.5:8687"), remote.share("http://10.0.0.6:8687")
        permissions = sharing.Sharing(self.access, (one, other))
        permissions.choose(token, one.id, True)
        self.assertEqual([c.allowed for c in permissions.choices()], [True, False])


@mock.patch.multiple(speech, PIECE=6, LOOK=3)
class Whole(Case):
    """The speech step of an episode, with the service in place of a recogniser."""

    make = staticmethod(lambda **_: Tones())

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        test_speech.sound(self.root / "a.wav")
        self.video, self.seen = test_speech.Speech.make.__func__(self, "a.mkv", "a.wav")

    def hear(self, name, recognizer):
        with Store(self.root / name) as store:
            source = store.record(self.video, self.seen).source
            transcript = speech.transcribe(store, source, 0, self.video, self.seen, recognizer)
            return recognition.words_of(store, transcript)

    def test_an_episode_is_the_same_and_goes_on_after_the_service_was_away(self):
        here = self.hear("here", Tones())
        self.assertEqual(self.hear("there", self.remote()), here)

        real, calls = Remote._post, []

        def going(there, path, *more):
            calls.append(path)
            if calls.count("/hear") == 3:
                self.stop()
            return real(there, path, *more)

        with mock.patch.object(Remote, "_post", going):
            self.away("away", self.hear, "again", self.remote())
        before = sum(len(m.heard) for m in self.made)
        self.server = ear.Server(("127.0.0.1", self.port), self.build, KEY)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.assertEqual(self.hear("again", self.remote()), here)
        whole = len(self.made[0].heard) - 2  # the first two of the second episode came from the same one
        self.assertEqual(sum(len(m.heard) for m in self.made) - before, whole - 2)


if __name__ == "__main__":
    unittest.main()
