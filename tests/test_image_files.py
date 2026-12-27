"""The image file-list allowlist used by the release workflow."""

import unittest

from tools import check_image_files


class ImageFileListTest(unittest.TestCase):
    def test_it_accepts_the_expected_normal_files(self):
        good = [
            "/app/LICENSE",
            "/app/captionarr/web.py",
            "/app/tools/read_library.py",
            "/app/tests/test_install.py",
            "/app/web/src/app.js",
            "/app/requirements-speech.txt",
            "/app/requirements-web.txt",
        ]
        self.assertEqual(check_image_files.offenders("normal", good), [])

    def test_it_accepts_the_expected_web_files(self):
        good = ["/app/LICENSE", "/app/captionarr/a.py", "/app/web/dist/x", "/app/requirements-web.txt"]
        self.assertEqual(check_image_files.offenders("web", good), [])

    def test_it_rejects_files_that_do_not_belong(self):
        self.assertIn("/app/.env", check_image_files.offenders("normal", ["/app/LICENSE", "/app/.env"]))
        self.assertIn("/app/docs/install.md", check_image_files.offenders("normal", ["/app/docs/install.md"]))
        self.assertIn("/app/tools/read_library.py", check_image_files.offenders("web", ["/app/tools/read_library.py"]))
        self.assertIn("not-listed", check_image_files.offenders("normal", ["not-listed"]))

    def test_main_exit_codes_follow_the_list(self):
        import pathlib
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            good = pathlib.Path(folder, "good.txt")
            good.write_text("/app/LICENSE\n/app/captionarr/a.py\n", encoding="utf-8")
            bad = pathlib.Path(folder, "bad.txt")
            bad.write_text("/app/LICENSE\n/app/.env\n", encoding="utf-8")
            self.assertEqual(check_image_files.main(["normal", str(good)]), 0)
            self.assertEqual(check_image_files.main(["normal", str(bad)]), 1)
            self.assertEqual(check_image_files.main(["bad-kind", str(good)]), 2)
