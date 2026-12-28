"""Collects the source code of the free software inside the images, to publish it with a release.

    python3 -B tools/collect_sources.py OUT captionarr:TAG captionarr-web:TAG

It needs Docker, a network and about 2.5 GB of free space, and writes three files into the new folder OUT:

* ``captionarr-sources-debian.tar``: the source packages of every Debian package in the images, in the installed
  version. Debian's own ``apt-get source`` fetches them inside a throwaway container of each image and checks
  Debian's signatures.
* ``captionarr-sources-libraries.tar``: what the libraries inside PyAV (``av``) were built from, with the build
  scripts and patches. ``library_sources.json`` names each file with its SHA-256. An entry with a ``path`` is
  taken from this repository, because its address no longer answers.
* ``SHA256SUMS`` for both.

Anything missing, changed or of another version stops the run, and OUT is then not made. The images are not changed.

Not collected: the sources of the Python and web packages other than ``av``. One of them, ``ctranslate2``, brings
its own build of GCC's ``libgomp`` (GPL with the runtime library exception); the Debian archive holds GCC's source,
but not necessarily of that build.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = pathlib.Path(__file__).with_name("library_sources.json")
TRIES = 3
LIMIT = 600  # seconds for one attempt; a server that only trickles would otherwise hold a release up for hours

# Runs as root inside the throwaway container. The list is written first, so it can be compared with what came.
DEBIAN = r"""
set -eu
sed -i 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/debian.sources
apt-get update -qq
cd /out
dpkg-query -W -f='${source:Package}=${source:Version}\n' | LC_ALL=C sort -u > "/lists/$1"
xargs apt-get source -qq --only-source --download-only < "/lists/$1"
chown -R "$2" /out /lists
"""
AV = """
import importlib.metadata as m
try: print(m.version("av"))
except m.PackageNotFoundError: print("none")
"""


class Refused(Exception):
    """The sources are not complete. The message says which one is missing or differs."""


def docker(*args: str) -> str:
    done = subprocess.run(["docker", *args], text=True, capture_output=True, check=False)
    if done.returncode:
        raise Refused("docker failed: " + (done.stderr.strip() or f"exit {done.returncode}")[-600:])
    return done.stdout


def sha256(path: pathlib.Path) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def check_av(images: list[str], want: str) -> None:
    """The named sources belong to one version of ``av``. At least one image must carry it, and none another."""
    found = {docker("run", "--rm", "--network", "none", image, "python3", "-c", AV).strip() for image in images}
    if found - {"none"} != {want}:
        raise Refused(f"library_sources.json belongs to av {want}, the images carry {', '.join(sorted(found))}")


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


def debian(images: list[str], into: pathlib.Path) -> None:
    lists = into / "installed"
    lists.mkdir(parents=True)
    for number, image in enumerate(images, 1):
        name = f"image-{number}.txt"
        docker("run", "--rm", "--user", "0", "--entrypoint", "sh", "-v", f"{into}:/out", "-v", f"{lists}:/lists",
               image, "-c", DEBIAN, "sh", name, f"{os.getuid()}:{os.getgid()}")
        lines = (lists / name).read_text(encoding="utf-8").split()
        if not lines:
            raise Refused(f"{image} names no Debian package")
        for line in lines:
            package, version = line.split("=", 1)
            if not (into / f"{package}_{version.split(':', 1)[-1]}.dsc").is_file():
                raise Refused(f"the source of {package} {version} did not come")


def pack(folder: pathlib.Path, target: pathlib.Path) -> None:
    """One plain archive (its files are compressed already) that holds neither local names nor times."""
    def plain(info: tarfile.TarInfo) -> tarfile.TarInfo:
        info.uid = info.gid = info.mtime = 0
        info.uname = info.gname = ""
        info.mode = 0o755 if info.isdir() else 0o644
        return info
    with tarfile.open(target, "w") as archive:
        archive.add(folder, arcname=folder.name, filter=plain)


def collect(out: pathlib.Path, images: list[str]) -> None:
    if out.exists():
        raise Refused("OUT exists already; name a new folder")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    check_av(images, manifest["av"])
    out = out.absolute()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=f".{out.name}.") as work:
        stage = pathlib.Path(work)
        ready = stage / "ready"
        ready.mkdir()
        libraries(manifest, stage / "libraries")
        debian(images, stage / "debian")
        for kind in ("debian", "libraries"):
            pack(stage / kind, ready / f"captionarr-sources-{kind}.tar")
        sums = "".join(f"{sha256(path)}  {path.name}\n" for path in sorted(ready.iterdir()))
        (ready / "SHA256SUMS").write_text(sums, encoding="utf-8")
        ready.rename(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect the source code of the free software inside the images.")
    parser.add_argument("out", type=pathlib.Path, help="a new folder for the archives")
    parser.add_argument("images", nargs="+", help="the images as they are published, for example captionarr:TAG")
    said = parser.parse_args(argv)
    try:
        collect(said.out, said.images)
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    for path in sorted(said.out.iterdir()):
        print(f"{path.stat().st_size / 1e6:8.0f} MB  {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
