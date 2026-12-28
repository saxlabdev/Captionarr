"""Collects the source code of the libraries inside PyAV (``av``), to publish it with a release.

    python3 -B tools/collect_sources.py OUT

It needs a network and about 300 MB of free space, and writes two files into the new folder OUT:

* ``captionarr-sources-libraries.tar``: what the libraries were built from, with the build scripts and patches.
  ``library_sources.json`` names each file with its SHA-256. An entry with a ``path`` is taken from this
  repository, because its address no longer answers.
* ``SHA256SUMS`` for it.

Anything missing or changed stops the run, and OUT is then not made. Debian's packages are left out: Debian
publishes their sources itself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = pathlib.Path(__file__).with_name("library_sources.json")
TRIES = 3
LIMIT = 600  # seconds for one attempt; a server that only trickles would otherwise hold a release up for hours


class Refused(Exception):
    """The sources are not complete. The message says which one is missing or differs."""


def sha256(path: pathlib.Path) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def libraries(manifest: dict, into: pathlib.Path) -> None:
    into.mkdir()
    for one in manifest["sources"]:
        path = into / one["file"]
        if "path" in one:
            shutil.copyfile(ROOT / one["path"], path)
        else:
            fetch(one["url"], path)
        if sha256(path) != one["sha256"]:
            raise Refused(f"{one['file']} is not the file that library_sources.json names: its SHA-256 differs")
    shutil.copyfile(MANIFEST, into / MANIFEST.name)


def fetch(url: str, path: pathlib.Path) -> None:
    for left in reversed(range(TRIES)):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "captionarr-sources"})
            with urllib.request.urlopen(request, timeout=120) as answer, open(path, "wb") as out:
                started = time.monotonic()
                while chunk := answer.read(1 << 16):
                    out.write(chunk)
                    if time.monotonic() - started > LIMIT:
                        raise TimeoutError
            return
        except (OSError, ValueError) as error:
            if not left:
                raise Refused(f"{path.name} could not be fetched: {getattr(error, 'code', type(error).__name__)}") from error
            time.sleep(2)


def pack(folder: pathlib.Path, target: pathlib.Path) -> None:
    """One plain archive (its files are compressed already) that holds neither local names nor times."""
    def plain(info: tarfile.TarInfo) -> tarfile.TarInfo:
        info.uid = info.gid = info.mtime = 0
        info.uname = info.gname = ""
        info.mode = 0o755 if info.isdir() else 0o644
        return info
    with tarfile.open(target, "w") as archive:
        archive.add(folder, arcname=folder.name, filter=plain)


def collect(out: pathlib.Path) -> None:
    if out.exists():
        raise Refused("OUT exists already; name a new folder")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    out = out.absolute()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=f".{out.name}.") as work:
        stage = pathlib.Path(work)
        ready = stage / "ready"
        ready.mkdir()
        libraries(manifest, stage / "libraries")
        archive = ready / "captionarr-sources-libraries.tar"
        pack(stage / "libraries", archive)
        (ready / "SHA256SUMS").write_text(f"{sha256(archive)}  {archive.name}\n", encoding="utf-8")
        ready.rename(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect the source code of the libraries inside PyAV.")
    parser.add_argument("out", type=pathlib.Path, help="a new folder for the archive")
    said = parser.parse_args(argv)
    try:
        collect(said.out)
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    for path in sorted(said.out.iterdir()):
        print(f"{path.stat().st_size / 1e6:8.0f} MB  {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
