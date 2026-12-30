"""The container files agree with each other and with the tools they call. No Docker daemon needed."""

import re
import unittest
from pathlib import Path

from captionarr import ear

ROOT = Path(__file__).resolve().parents[1]


class DockerfileTest(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "Dockerfile").read_text(encoding="utf-8")

    def test_the_images_that_see_the_videos_offer_them_to_the_page(self):
        """In the image and not in the command, so that a template works with an older image too."""
        base = self.text.split(" AS base\n")[1].split("\nFROM ")[0]
        self.assertIn("CAPTIONARR_OFFER=/media", base)
        self.assertNotIn("--offer", (ROOT / "compose.yaml").read_text(encoding="utf-8"))
        self.assertNotIn("--offer", (ROOT / "unraid" / "captionarr.xml").read_text(encoding="utf-8"))

    def test_the_base_is_pinned_by_tag_and_digest(self):
        self.assertRegex(self.text, r"FROM python:3\.\d+-slim@sha256:[0-9a-f]{64} AS base")

    def test_there_is_a_standard_and_a_gpu_target_and_standard_is_the_default(self):
        stages = re.findall(r"^FROM \S+ AS (\w+)$", self.text, flags=re.M)
        self.assertIn("standard", stages)
        self.assertIn("gpu", stages)
        self.assertEqual(stages[-1], "standard")

    def test_a_model_is_never_copied_in_and_the_three_volumes_exist(self):
        self.assertNotIn("provision_model.py large-v3-turbo", self.text)
        self.assertIn('VOLUME ["/models", "/config", "/media"]', self.text)
        self.assertIn("mkdir -p /app /models /config /media", self.text)

    def test_the_licence_is_in_every_image_and_the_labels_name_the_commit_and_version(self):
        self.assertIn("!LICENSE", (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines())
        self.assertIn("COPY LICENSE /app/LICENSE", self.text)
        labels = re.findall(r'org\.opencontainers\.image\.(\w+)="([^"]*)"', self.text)
        self.assertGreaterEqual(len(labels), 8)  # base and web stages
        for wanted in ("source", "revision", "version", "licenses"):
            self.assertIn(wanted, {name for name, _ in labels})
        self.assertIn("GPL-3.0-only", {value for name, value in labels if name == "licenses"})
        self.assertIn("https://github.com/saxlabdev/Captionarr", {value for name, value in labels if name == "source"})

    def test_the_speech_requirements_are_copied_and_installed_before_the_code(self):
        self.assertIn("pip install --no-cache-dir -r requirements-speech.txt", self.text)
        self.assertLess(self.text.index("COPY requirements-speech.txt"), self.text.index("COPY . /app"))
        self.assertLess(self.text.index("pip install --no-cache-dir -r requirements-speech.txt"), self.text.index("COPY . /app"))

    def test_both_targets_have_a_command(self):
        self.assertEqual(self.text.count('CMD ["python3", "-B", "tools/check_install.py"'), 2)

    def test_the_gpu_target_names_the_cuda_libraries_on_the_library_path(self):
        self.assertIn("nvidia-cublas-cu12", self.text)
        self.assertIn("nvidia-cudnn-cu12", self.text)
        self.assertIn("LD_LIBRARY_PATH=", self.text)


class ComposeTest(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "compose.yaml").read_text(encoding="utf-8")

    def test_the_three_volumes_are_the_ones_the_tools_use(self):
        for line in (
            "\n      - ${CAPTIONARR_MODELS:-./models}:/models\n",
            ":/config",
            ":/media:ro",
        ):
            self.assertIn(line, self.text)
        self.assertIn("--state /config/state", self.text)

    def test_the_service_is_built_from_standard_and_reaps_children(self):
        self.assertIn("CAPTIONARR_REPAIR_KEY: /config/openrouter.key", self.text)
        self.assertIn("target: standard\n    image: captionarr\n", self.text)
        self.assertIn("CAPTIONARR_DEVICE: ${CAPTIONARR_DEVICE:-}", self.text)  # never the processor by itself
        self.assertIn("init: true", self.text)

    def test_the_healthcheck_runs_the_install_check_against_the_model_volume(self):
        self.assertIn("tools/check_install.py", self.text)
        self.assertIn("--model /models/", self.text)

    def test_the_default_model_is_large_v3_turbo(self):
        self.assertIn("CAPTIONARR_MODEL: ${CAPTIONARR_MODEL:-large-v3-turbo}", self.text)
        self.assertIn("/models/${CAPTIONARR_MODEL:-large-v3-turbo}", self.text)


class WebTest(unittest.TestCase):
    def setUp(self):
        self.image = (ROOT / "Dockerfile").read_text(encoding="utf-8").split(" AS pages\n")[1].split("\nFROM speech AS standard")[0]
        compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        self.captionarr, self.web = compose.split("\n  ear:\n")[0].split("\n  web:\n")

    def test_the_image_has_only_the_code_and_the_pages(self):
        self.assertEqual(re.findall(r"^COPY (.+)$", self.image.split(" AS web\n")[1], flags=re.M), [
            "LICENSE /app/LICENSE", "requirements-web.txt ./", "captionarr ./captionarr",
            "--from=pages /web/dist ./web/dist",
        ])  # fmt: skip
        self.assertNotIn("ffmpeg", self.image)
        self.assertNotIn("speech", self.image)

    def test_every_base_is_pinned(self):
        for base in re.findall(r"^FROM (\S+)", (ROOT / "Dockerfile").read_text(encoding="utf-8"), flags=re.M):
            self.assertRegex(base, r"^(base|speech|\S+@sha256:[0-9a-f]{64})$")

    def test_it_is_published_on_this_computer_only(self):
        port = "${CAPTIONARR_WEB_PORT:-8686}"
        ports = self.web.split("    ports:\n")[1].split("    volumes:")[0].strip()
        self.assertEqual(ports, f'- "127.0.0.1:{port}:{port}"')
        self.assertIn(f"--port={port}", self.web)
        self.assertNotIn("network_mode", self.web)

    def test_it_gets_neither_media_nor_models_nor_more_rights(self):
        volumes = self.web.split("    volumes:\n")[1].split("    read_only: true\n")[0].split()
        self.assertEqual(volumes, ["-", "${CAPTIONARR_CONFIG:-./config}:/config"])
        for line in ('cap_drop: ["ALL"]', "no-new-privileges:true", "read_only: true", 'profiles: ["web"]'):
            self.assertIn(line, self.web)
        self.assertNotIn("ports:", self.captionarr)


class EarTest(unittest.TestCase):
    def setUp(self):
        self.ear = (ROOT / "compose.yaml").read_text(encoding="utf-8").split("\n  ear:\n")[1]

    def under(self, name):
        """The entries of a list in the service."""
        return re.findall(r"^      - (.+)$", re.split(r"^    \w", self.ear.split(f"    {name}:\n")[1], flags=re.M)[0], flags=re.M)

    def test_it_starts_only_when_asked_for_from_the_image_with_the_card(self):
        for line in ('profiles: ["ear"]', "target: gpu", "image: captionarr:gpu", "driver: nvidia", "init: true"):
            self.assertIn(line, self.ear)

    def test_it_is_published_on_this_computer_until_an_address_is_named(self):
        self.assertEqual(self.under("ports"), [f'"${{CAPTIONARR_EAR:-127.0.0.1}}:{ear.PORT}:{ear.PORT}"'])

    def test_it_gets_no_media_and_no_rights(self):
        self.assertEqual([v.split("}:")[1] for v in self.under("volumes")], ["/models:ro", "/config"])
        for line in ('cap_drop: ["ALL"]', "no-new-privileges:true", "read_only: true", "user: ${CAPTIONARR_USER:-1000:1000}"):
            self.assertIn(line, self.ear)
        self.assertNotIn("cap_add", self.ear)

    def test_its_key_is_where_the_other_side_looks(self):
        command = self.under("command")
        self.assertIn("captionarr.ear", command)
        self.assertIn("/models/${CAPTIONARR_MODEL:-large-v3-turbo}", command)
        self.assertIn("--key=/config/speech.key", command)
        self.assertIn("CAPTIONARR_SPEECH_KEY: /config/speech.key", (ROOT / "compose.yaml").read_text(encoding="utf-8"))


class DockerignoreTest(unittest.TestCase):
    def test_only_the_wanted_paths_enter_the_build_context(self):
        lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("*", lines)
        for wanted in ("!captionarr", "!tools", "!tests", "!requirements-speech.txt", "!requirements-web.txt", "!web"):
            self.assertIn(wanted, lines)
        for made in ("web/dist", "web/node_modules", "web/test-results"):  # the last line that fits counts
            self.assertGreater(lines.index(made), lines.index("!web"))


class InstallPageTest(unittest.TestCase):
    def test_the_page_documents_the_container_path_with_the_same_paths(self):
        page = (ROOT / "docs/install.md").read_text(encoding="utf-8")
        self.assertIn("docker build -t captionarr .", page)
        self.assertIn("docker compose up -d", page)
        self.assertIn("/models", page)
        self.assertIn("/config", page)
        self.assertIn("what leaves the machine", page.lower())
        self.assertIn("only what you allow on the page access", page.lower())

    def test_the_page_names_the_default_model_and_the_zero_word_run(self):
        page = (ROOT / "docs/install.md").read_text(encoding="utf-8")
        self.assertIn("`large-v3-turbo` is the default model", page)
        self.assertIn("/models/large-v3-turbo", page)
        self.assertIn("coverage", page)


if __name__ == "__main__":
    unittest.main()
