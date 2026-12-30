"""The service that hears for a Captionarr on another computer of the same operator.

    /ask   what the recogniser here would use: the ``Request`` with versions, model and settings
    /hear  the words of one piece of sound, if it would still use the same

It answers only who has the key, hears one piece at a time and writes nothing down: no sound, no words, no lines
and no log of requests. The lines of the last video stay in memory until another one is heard. The client is :mod:`captionarr.remote`.

    python3 -m captionarr.ear MODEL --key FILE [--listen ADDRESS] [--port PORT]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import sys
import threading
from collections.abc import Callable
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import signing, speech
from .recognition import Request, Word
from .speech import Limits, Passage, Recognizer

PORT = 8687
ABOUT = 1 << 20  # bytes for everything in a question but the sound
LARGEST = ABOUT + 2 * speech.RATE * (speech.PIECE + 20)
TOGETHER = 8  # connections
PATIENCE = 20.0  # seconds without a byte
GIVEN = {"language": str, "prompt": str, "lines": list}

Make = Callable[..., Recognizer]


class Refusal(Exception):
    """An answer without words. ``reason`` is a fixed word."""

    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status, self.reason = status, reason


def packed(heard) -> list[list]:
    """What a recogniser gives, as JSON can hold it. Numbers come back as the same numbers."""
    out = []
    for one in heard:
        if isinstance(one, Limits):
            out.append(["limits", one.values, one.source])
        elif isinstance(one, Passage):
            out.append(["passage", one.start, one.end, one.no_speech, one.compression, one.logprob, one.temperature])
        else:
            out.append(["word", one.text, one.start, one.end, one.confidence])
    return out


def unpacked(rows) -> list[Word | Passage | Limits]:
    kinds = {"word": (Word, 4), "passage": (Passage, 6), "limits": (Limits, 2)}
    out = []
    for kind, *values in rows:
        made, many = kinds[kind]
        if len(values) != many:
            raise ValueError
        out.append(made(*values))
    return out


def _given(about: dict) -> dict:
    given = about["given"]
    if given.keys() != GIVEN.keys() or not all(isinstance(given[k], kind) for k, kind in GIVEN.items()):
        raise ValueError
    speech.told(given["lines"])
    return given


class Ear:
    """Answers questions. ``make`` gives a recogniser for a language, a prompt and translated lines."""

    def __init__(self, make: Make):
        self.make, self._busy, self._last = make, threading.Lock(), (None, None)

    def _recognizer(self, given: dict) -> Recognizer:
        """The last one is kept, because reading a whole model for its digest takes seconds."""
        if self._last[0] != given:
            self._last = (given, self.make(**given))
        return self._last[1]

    def answer(self, path: str, body: bytes) -> dict:
        about, _, samples = body.partition(b"\n")
        try:
            about = json.loads(about)
            given = _given(about)
            wanted = Request(**about["request"]) if path == "/hear" else None
            begin = about["begin"] if path == "/hear" else 0.0
            if type(begin) not in (int, float) or not math.isfinite(begin):
                raise ValueError
        except (ValueError, OverflowError, TypeError, KeyError, AttributeError, RecursionError):
            raise Refusal(400, "form") from None
        if len(samples) % 2 or bool(samples) != (path == "/hear"):
            raise Refusal(400, "form")
        if not self._busy.acquire(blocking=False):
            raise Refusal(503, "busy")
        try:
            recognizer = self._recognizer(given)
            asked = recognizer.request()
            if wanted is None:
                return {"request": asdict(asked)}
            if asked != wanted:
                raise Refusal(409, "changed")
            return {"heard": packed(recognizer.hear(samples, *([begin] if given["lines"] else [])))}
        except Refusal:
            raise
        except Exception as error:  # the reason may hold a path or a name, so only its kind is told
            self._last = (None, None)  # the files of the model may be others now
            raise Refusal(500, type(error).__name__) from None
        finally:
            self._busy.release()


class _Handler(BaseHTTPRequestHandler):
    timeout = PATIENCE
    server_version, sys_version = "Captionarr", ""

    def do_POST(self):
        server: Server = self.server
        try:
            asked = server.guard.admit(self.path, self.headers)
        except signing.Rejected as no:
            return self._send(403, {"reason": no.reason})
        try:
            body = self._body(asked)
            if self.path not in ("/ask", "/hear"):
                raise Refusal(404, "form")
            status, said = 200, server.ear.answer(self.path, body)
        except Refusal as no:
            status, said = no.status, {"reason": no.reason}
        self._send(status, said, asked.once)

    def _body(self, asked: signing.Asked) -> bytes:
        length = self.headers.get("Content-Length") or ""
        if not (length.isascii() and length.isdigit()) or int(length[:12]) > LARGEST:
            raise Refusal(413, "size")
        body = self.rfile.read(int(length))
        if signing.digest(body) != asked.digest:
            raise Refusal(400, "form")
        return body

    def _send(self, status: int, said: dict, once: str | None = None) -> None:
        try:
            data = json.dumps(said, allow_nan=False).encode()
        except (TypeError, ValueError):
            status, data = 500, b'{"reason": "answer"}'
        self.send_response(status)
        if once is not None:
            for pair in signing.answer(self.server.guard.key, once, status, data).items():
                self.send_header(*pair)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], make: Make, key: str):
        self.guard, self.ear = signing.Guard(key), Ear(make)
        self._room = threading.BoundedSemaphore(TOGETHER)
        super().__init__(address, _Handler)

    def process_request(self, request, client_address):
        if not self._room.acquire(blocking=False):
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._room.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._room.release()

    def handle_error(self, request, client_address):
        pass  # a connection that broke off. Its text would hold an address


def key_in(file: pathlib.Path) -> tuple[str, bool]:
    """The key, and whether it was made just now."""
    try:
        with open(os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
            out.write(signing.new_key() + "\n")
        made = True
    except FileExistsError:
        made = False
    return file.read_text().strip(), made


def main(argv=None) -> int:
    from .whisper import Missing, Whisper

    parser = argparse.ArgumentParser(prog="python3 -m captionarr.ear", description="Hears for another Captionarr.")
    parser.add_argument("model", type=pathlib.Path, help="the folder of the speech model")
    parser.add_argument("--key", type=pathlib.Path, required=True, help="the file with the key; made if it is missing")
    parser.add_argument("--listen", default="127.0.0.1", help="the address of this computer to answer at")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--device", choices=("cuda", "cpu"), help="without it, CAPTIONARR_DEVICE or the card")
    given = parser.parse_args(argv)
    try:
        Whisper(given.model, device=given.device)  # a card that is not there is said now, and not to who asks
        key, made = key_in(given.key)
        server = Server((given.listen, given.port), lambda **how: Whisper(given.model, device=given.device, **how), key)
    except (OSError, ValueError, Missing) as error:
        print(f"The speech service did not start: {getattr(error, 'strerror', None) or error}", file=sys.stderr)
        return 1
    print("A new key was made. Copy its file to the other computer." if made else "The key is there.", flush=True)
    said = f"The speech service answers at port {server.server_port}. Sound and words are readable in this network."
    print(said, flush=True)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
