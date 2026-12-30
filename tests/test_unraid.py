"""The Unraid template agrees with the compose file and the install tools. No Docker daemon needed."""

import json
import re
import subprocess
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def template():
    return ET.parse(ROOT / "unraid" / "captionarr.xml").getroot()


def configs(kind=None):
    found = template().findall("Config")
    if kind is not None:
        found = [c for c in found if c.get("Type") == kind]
    return {c.get("Target"): c for c in found}


def compose_service(text, name):
    return text.split(f"\n  {name}:\n")[1].split("\n  web:\n")[0]


class UnraidTemplateTest(unittest.TestCase):
    def setUp(self):
        self.root = template()
        self.text = (ROOT / "unraid" / "captionarr.xml").read_text(encoding="utf-8")
        self.compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        self.main = compose_service(self.compose, "captionarr")
        self.paths = configs("Path")

    def test_it_is_a_version_2_container_for_the_fixed_pre_release_image(self):
        self.assertEqual(self.root.tag, "Container")
        self.assertEqual(self.root.get("version"), "2")
        self.assertEqual(self.root.findtext("Repository"), "ghcr.io/saxlabdev/captionarr:v0.1.0-pre.4")
        self.assertEqual(self.root.findtext("Branch/Tag"), "v0.1.0-pre.4")
        self.assertNotIn("&hyphen;", self.text)

    def test_its_three_paths_are_the_three_compose_mounts_with_their_modes(self):
        mounts = {}
        for line in self.main.splitlines():
            found = re.match(r"\s+- \$\{[^}]+\}:(/\w+)(?::(ro|rw))?$", line)
            if found:
                mounts[found.group(1)] = found.group(2) or "rw"
        in_template = {target: c.get("Mode") for target, c in self.paths.items()}
        self.assertEqual(mounts, {"/models": "rw",  # a missing model is fetched into it
                                   "/config": "rw", "/media": "ro"})
        self.assertEqual(in_template, mounts)

    def test_the_host_defaults_are_on_the_appdata_and_media_shares(self):
        self.assertEqual(self.paths["/models"].get("Default"), "/mnt/user/appdata/captionarr/models")
        self.assertEqual(self.paths["/config"].get("Default"), "/mnt/user/appdata/captionarr/config")
        self.assertEqual(self.paths["/media"].get("Default"), "/mnt/user/media")
        for config in self.paths.values():
            self.assertEqual(config.get("Type"), "Path")
            self.assertEqual(config.get("Display"), "always")
            self.assertEqual(config.get("Required"), "true")
            self.assertEqual(config.get("Mask"), "false")

    def test_it_keeps_the_same_command_and_the_healthcheck_as_compose(self):
        wanted = ["python3", "-B", "tools/run_library.py", "/config/state", "/config/subtitles", "--model"]
        model = "/models/${CAPTIONARR_MODEL:-large-v3-turbo}"
        self.assertIn(f"    command: {json.dumps([*wanted, model])}\n", self.main)
        post = f"printf '%s\\n' {self.root.findtext('PostArgs')}"  # as the shell of the host takes it apart
        args = subprocess.run(["sh", "-c", post], capture_output=True, check=True, text=True).stdout.splitlines()
        self.assertEqual(args, ["sh", "-c", f"exec {' '.join(wanted)} /models/$CAPTIONARR_MODEL"])
        extra = self.root.findtext("ExtraParams")
        self.assertIn("--restart=unless-stopped", extra)
        self.assertIn("--init", extra)
        self.assertIn("init: true", self.main)
        self.assertIn("--health-cmd=", extra)
        self.assertIn("tools/check_install.py --state /config/state --model /models/", extra)
        self.assertIn("/models/\\$CAPTIONARR_MODEL", extra)
        self.assertIn("--health-interval=30s", extra)
        self.assertIn("--health-timeout=10s", extra)
        self.assertIn("--health-retries=3", extra)
        self.assertIn("--health-start-period=5s", extra)
        args = subprocess.run(["sh", "-c", f"printf '%s\\n' {extra}"], capture_output=True, check=True, text=True).stdout.splitlines()
        self.assertIn("--init", args)
        self.assertIn("--restart=unless-stopped", args)
        self.assertIn(
            "--health-cmd=python3 -B tools/check_install.py --state /config/state --model /models/$CAPTIONARR_MODEL",
            args,
        )
        self.assertIn("python3 -B tools/check_install.py --state /config/state --model /models/", self.main)

    def test_the_model_default_and_the_speech_variables_match_compose(self):
        variables = configs("Variable")
        self.assertEqual(set(variables), {"CAPTIONARR_MODEL", "CAPTIONARR_DEVICE", "CAPTIONARR_SPEECH", "CAPTIONARR_SPEECH_KEY",
                                          "CAPTIONARR_REPAIR_KEY"})  # fmt: skip
        self.assertEqual(variables["CAPTIONARR_REPAIR_KEY"].get("Default"), "/config/openrouter.key")
        self.assertIn("CAPTIONARR_REPAIR_KEY: /config/openrouter.key", self.main)
        self.assertEqual(variables["CAPTIONARR_MODEL"].get("Default"), "large-v3-turbo")
        self.assertEqual(variables["CAPTIONARR_DEVICE"].get("Default"), "")
        self.assertIn("CAPTIONARR_DEVICE: ${CAPTIONARR_DEVICE:-}", self.main)
        self.assertEqual(variables["CAPTIONARR_SPEECH"].get("Default"), "")
        self.assertEqual(variables["CAPTIONARR_SPEECH_KEY"].get("Default"), "/config/speech.key")
        self.assertIn("CAPTIONARR_MODEL: ${CAPTIONARR_MODEL:-large-v3-turbo}", self.main)
        self.assertIn("CAPTIONARR_SPEECH: ${CAPTIONARR_SPEECH:-}", self.main)
        self.assertIn("CAPTIONARR_SPEECH_KEY: /config/speech.key", self.main)
        for config in variables.values():
            self.assertEqual(config.get("Type"), "Variable")
            self.assertEqual(config.get("Mask"), "false")

    def test_it_allows_the_own_speech_service_but_publishes_no_port(self):
        self.assertNotEqual(self.root.findtext("Network"), "none")
        self.assertEqual(self.compose.count("network_mode: ${CAPTIONARR_NETWORK:-bridge}"), 1)
        self.assertEqual(self.root.findall("Config[@Type='Port']"), [])
        requires = self.root.findtext("Requires")
        self.assertIn("CAPTIONARR_SPEECH", requires)
        self.assertIn("speech.key", requires)
        self.assertIn("openrouter.key", requires)
        self.assertIn("bridge", requires)

    def test_the_install_page_names_the_template_and_the_same_paths(self):
        page = (ROOT / "docs" / "install.md").read_text(encoding="utf-8")
        self.assertIn("## On Unraid", page)
        self.assertIn("unraid/captionarr.xml", page)
        self.assertIn("/mnt/user/appdata/captionarr/models", page)
        self.assertIn("provision_model.py large-v3-turbo --into /models", page)
        self.assertIn("--init", self.root.findtext("ExtraParams"))
        self.assertIn("CAPTIONARR_SPEECH_KEY", page)
        self.assertIn("--runtime=nvidia", page)
        self.assertIn("captionarr:web", page)
        self.assertIn("-p 127.0.0.1:8686:8686", page)
        self.assertIn("--cap-drop ALL", page)

    def test_the_provisioner_and_the_mounts_land_on_the_same_model_folder(self):
        source = (ROOT / "tools" / "provision_model.py").read_text(encoding="utf-8")
        self.assertRegex(source, r'--into"[^\n]*default=pathlib\.Path\("models"\)')
        self.assertIn("${CAPTIONARR_MODELS:-./models}:/models\n", self.main)
        self.assertIn("/mnt/user/appdata/captionarr/models:/models", self.text)
        self.assertIn("provision_model.py large-v3-turbo --into /models", self.text)
        self.assertTrue(self.paths["/models"].get("Default").endswith("/models"))


if __name__ == "__main__":
    unittest.main()
