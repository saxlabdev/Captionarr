"""The release tag guard must fail closed when the registry answer is not explicit."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "check_release_tags.sh"


class ReleaseTagGuardTest(unittest.TestCase):
    def run_guard(self, status, output):
        with tempfile.TemporaryDirectory() as tmp:
            docker = Path(tmp) / "docker"
            docker.write_text(
                "#!/bin/sh\n"
                "if [ \"$1\" = manifest ] && [ \"$2\" = inspect ]; then\n"
                "  printf '%s\\n' \"$FAKE_DOCKER_OUTPUT\"\n"
                "  exit \"$FAKE_DOCKER_STATUS\"\n"
                "fi\n"
                "exit 42\n",
                encoding="utf-8",
            )
            docker.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = tmp + os.pathsep + env["PATH"]
            env["FAKE_DOCKER_OUTPUT"] = output
            env["FAKE_DOCKER_STATUS"] = str(status)
            return subprocess.run(
                ["bash", str(SCRIPT), "ghcr.io/example/captionarr:v1", "ghcr.io/example/captionarr:v1-web"],
                text=True,
                capture_output=True,
                env=env,
            )

    def test_it_allows_a_missing_tag(self):
        for output in ("no such manifest: ghcr.io/example/captionarr:v1", "manifest unknown", "NO SUCH MANIFEST"):
            with self.subTest(output=output):
                result = self.run_guard(1, output)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_it_refuses_an_existing_tag(self):
        result = self.run_guard(0, "{}")
        self.assertEqual(result.returncode, 1)
        self.assertIn("tag already exists", result.stderr)

    def test_it_stops_when_the_lookup_fails_for_another_reason(self):
        for output in (
            "unauthorized: authentication required",
            "error: dial tcp: lookup ghcr.io: no such host",
            "Error response from daemon: 500 Internal Server Error",
            "",
        ):
            with self.subTest(output=output):
                result = self.run_guard(1, output)
                self.assertEqual(result.returncode, 1)
                self.assertIn("cannot tell whether", result.stderr)
