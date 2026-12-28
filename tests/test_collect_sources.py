"""The sources of a release are complete or not written at all. Every package and image here is imaginary."""

import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tools" / "library_sources.json"

# Stands in for Docker. It answers the question for the version of av, and lays out what apt would fetch.
DOCKER = r"""#!/usr/bin/env python3
import json, pathlib, sys
said = json.loads(pathlib.Path(__file__).with_name("images.json").read_text())
args = sys.argv[1:]
image = next(one for one in said if one in args)
if "python3" in args:
    print(said[image]["av"])
    raise SystemExit
folders = {spec.rsplit(":", 1)[1]: pathlib.Path(spec.rsplit(":", 1)[0]) for flag, spec in zip(args, args[1:]) if flag == "-v"}
if said[image].get("fails"):
    print("E: Unable to find a source package", file=sys.stderr)
    raise SystemExit(100)
(folders["/lists"] / args[-2]).write_text("".join(one + "\n" for one in said[image]["installed"]))
for name in said[image]["came"]:
    (folders["/out"] / name).write_text(name)
"""
DRIVER = """
import pathlib, sys
sys.path.insert(0, {tools!r})
import collect_sources as tool
tool.MANIFEST, tool.ROOT, tool.time.sleep = pathlib.Path({manifest!r}), pathlib.Path({root!r}), lambda _: None
{before}
sys.exit(tool.main(sys.argv[1:]))
"""


def digest(body):
    return hashlib.sha256(body).hexdigest()


class CollectSourcesTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.dir = Path(work.name)
        (self.dir / "bin").mkdir()
        docker = self.dir / "bin" / "docker"
        docker.write_text(DOCKER, encoding="utf-8")
        docker.chmod(0o755)
        self.images = {
            "app": {"av": "1.0", "installed": ["acl=2.3-1", "zlib=1:1.3-2"], "came": ["acl_2.3-1.dsc", "zlib_1.3-2.dsc"]},
            "web": {"av": "none", "installed": ["acl=2.3-1"], "came": ["acl_2.3-1.dsc"]},
        }
        (self.dir / "far.tar.gz").write_bytes(b"far")
        (self.dir / "kept.tar.gz").write_bytes(b"kept")
        self.sources = [
            {"file": "far.tar.gz", "url": (self.dir / "far.tar.gz").as_uri(), "sha256": digest(b"far")},
            {"file": "kept.tar.gz", "url": "https://gone.invalid/x", "path": "kept.tar.gz", "sha256": digest(b"kept")},
        ]
        self.out = self.dir / "out"

    def run_tool(self, *images, before=""):
        (self.dir / "bin" / "images.json").write_text(json.dumps(self.images), encoding="utf-8")
        manifest = self.dir / "library_sources.json"
        manifest.write_text(json.dumps({"av": "1.0", "sources": self.sources}), encoding="utf-8")
        driver = DRIVER.format(tools=str(ROOT / "tools"), manifest=str(manifest), root=str(self.dir), before=before)
        env = {**os.environ, "PATH": f"{self.dir / 'bin'}{os.pathsep}{os.environ['PATH']}"}
        return subprocess.run([sys.executable, "-B", "-c", driver, str(self.out), *(images or ("app", "web"))],
                              text=True, capture_output=True, env=env, check=False)

    def refused(self, wanted, *images, before=""):
        answer = self.run_tool(*images, before=before)
        self.assertEqual(answer.returncode, 1, answer.stdout + answer.stderr)
        self.assertIn(wanted, answer.stderr)
        self.assertFalse(self.out.exists())
        self.assertEqual([p.name for p in self.dir.glob(".out*")], [])

    def test_it_writes_both_archives_with_their_checksums(self):
        answer = self.run_tool()
        self.assertEqual(answer.returncode, 0, answer.stderr)
        names = {}
        for kind in ("debian", "libraries"):
            with tarfile.open(self.out / f"captionarr-sources-{kind}.tar") as archive:
                names[kind] = {one.name for one in archive if one.isfile()}
                self.assertEqual({(one.uid, one.uname, one.mtime) for one in archive}, {(0, "", 0)})
        self.assertEqual(names["debian"], {"debian/acl_2.3-1.dsc", "debian/zlib_1.3-2.dsc",
                                           "debian/installed/image-1.txt", "debian/installed/image-2.txt"})
        self.assertEqual(names["libraries"], {"libraries/far.tar.gz", "libraries/kept.tar.gz",
                                              "libraries/library_sources.json"})
        for line in (self.out / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
            want, name = line.split("  ")
            self.assertEqual(want, digest((self.out / name).read_bytes()))

    def test_a_changed_source_stops_it(self):
        (self.dir / "far.tar.gz").write_bytes(b"other")
        self.refused("far.tar.gz is not the file")

    def test_a_source_that_is_gone_stops_it(self):
        (self.dir / "far.tar.gz").unlink()
        self.refused("far.tar.gz could not be fetched")

    def test_a_source_that_only_trickles_stops_it(self):
        self.refused("far.tar.gz could not be fetched: TimeoutError", before="tool.LIMIT = -1")

    def test_a_debian_source_that_did_not_come_stops_it(self):
        self.images["app"]["came"].pop()
        self.refused("the source of zlib 1:1.3-2 did not come")

    def test_a_failure_of_apt_stops_it(self):
        self.images["web"]["fails"] = True
        self.refused("Unable to find a source package")

    def test_an_image_without_a_package_list_stops_it(self):
        self.images["web"]["installed"] = []
        self.refused("names no Debian package")

    def test_another_version_of_av_stops_it(self):
        self.images["app"]["av"] = "2.0"
        self.refused("belongs to av 1.0")

    def test_images_without_av_stop_it(self):
        self.refused("belongs to av 1.0", "web")

    def test_it_never_writes_over_a_folder(self):
        self.out.mkdir()
        (self.out / "mine").write_text("mine", encoding="utf-8")
        self.assertEqual(self.run_tool().returncode, 1)
        self.assertEqual([p.name for p in self.out.iterdir()], ["mine"])


class ManifestTest(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    def test_it_belongs_to_the_pinned_av_and_the_page_names_its_build(self):
        pins = (ROOT / "requirements-speech.txt").read_text(encoding="utf-8")
        self.assertIn(f"\nav=={self.manifest['av']}\n", pins)
        page = (ROOT / "docs" / "install.md").read_text(encoding="utf-8")
        self.assertIn(self.manifest["build"], page)
        urls = {one["url"] for one in self.manifest["sources"]}
        for name in ("ffmpeg-9.1.tar.xz", "x264-", "x265_4.3.tar.gz"):
            self.assertTrue(any(name in url and url in page for url in urls), name)

    def test_every_entry_is_complete_and_kept_files_are_the_named_ones(self):
        names = [one["file"] for one in self.manifest["sources"]]
        self.assertEqual(len(names), len(set(names)))
        for one in self.manifest["sources"]:
            self.assertRegex(one["sha256"], r"^[0-9a-f]{64}$")
            self.assertRegex(one["url"], r"^https://")
            if "path" in one:
                self.assertEqual(digest((ROOT / one["path"]).read_bytes()), one["sha256"])


if __name__ == "__main__":
    unittest.main()
