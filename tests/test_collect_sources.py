"""The sources of a release are complete or not written at all. Every archive here is imaginary."""

import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tools" / "library_sources.json"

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
        (self.dir / "far.tar.gz").write_bytes(b"far")
        (self.dir / "kept.tar.gz").write_bytes(b"kept")
        self.sources = [
            {"file": "far.tar.gz", "url": (self.dir / "far.tar.gz").as_uri(), "sha256": digest(b"far")},
            {"file": "kept.tar.gz", "url": "https://gone.invalid/x", "path": "kept.tar.gz", "sha256": digest(b"kept")},
        ]
        self.out = self.dir / "out"

    def run_tool(self, before=""):
        manifest = self.dir / "library_sources.json"
        manifest.write_text(json.dumps({"av": "1.0", "sources": self.sources}), encoding="utf-8")
        driver = DRIVER.format(tools=str(ROOT / "tools"), manifest=str(manifest), root=str(self.dir), before=before)
        return subprocess.run([sys.executable, "-B", "-c", driver, str(self.out)],
                              text=True, capture_output=True, check=False)

    def refused(self, wanted, before=""):
        answer = self.run_tool(before)
        self.assertEqual(answer.returncode, 1, answer.stdout + answer.stderr)
        self.assertIn(wanted, answer.stderr)
        self.assertFalse(self.out.exists())
        self.assertEqual([p.name for p in self.dir.glob(".out*")], [])

    def test_it_writes_the_archive_with_its_checksum(self):
        answer = self.run_tool()
        self.assertEqual(answer.returncode, 0, answer.stderr)
        name = "captionarr-sources-libraries.tar"
        self.assertEqual({p.name for p in self.out.iterdir()}, {name, "SHA256SUMS"})
        with tarfile.open(self.out / name) as archive:
            self.assertEqual({(one.uid, one.uname, one.mtime) for one in archive}, {(0, "", 0)})
            self.assertEqual({one.name for one in archive if one.isfile()},
                             {"libraries/far.tar.gz", "libraries/kept.tar.gz", "libraries/library_sources.json"})
        self.assertEqual((self.out / "SHA256SUMS").read_text(encoding="utf-8"),
                         f"{digest((self.out / name).read_bytes())}  {name}\n")

    def test_a_changed_source_stops_it(self):
        (self.dir / "far.tar.gz").write_bytes(b"other")
        self.refused("far.tar.gz is not the file")

    def test_a_source_that_is_gone_stops_it(self):
        (self.dir / "far.tar.gz").unlink()
        self.refused("far.tar.gz could not be fetched")

    def test_a_source_that_only_trickles_stops_it(self):
        self.refused("far.tar.gz could not be fetched: TimeoutError", before="tool.LIMIT = -1")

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
