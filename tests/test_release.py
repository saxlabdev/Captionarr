"""The release workflow and the first pre-release pages. No network and no Docker daemon needed."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
TAG_GUARD = ROOT / "tools" / "check_release_tags.sh"
INSTALL = ROOT / "docs" / "install.md"
TEMPLATE = ROOT / "unraid" / "captionarr.xml"
README = ROOT / "README.md"


class ReleaseWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_it_is_started_by_hand_only_and_pushes_only_when_asked(self):
        self.assertIn("workflow_dispatch:", self.text)
        self.assertNotIn("\non:\n  push", self.text)
        self.assertNotIn("tags:", self.text)
        self.assertIn("default: false", self.text)
        self.assertIn("type: boolean", self.text)
        self.assertIn("if: ${{ inputs.push == true }}", self.text)
        self.assertIn("Upload the tested images (only when pushing)", self.text)
        self.assertIn("Upload the image file lists", self.text)

    def test_the_web_step_makes_a_library_first_and_keeps_logs_on_failure(self):
        self.assertIn("tools/read_library.py /config/state", self.text)
        self.assertIn("--mixed /media", self.text)
        self.assertNotIn("--name release-web --rm", self.text)
        self.assertIn("docker logs release-web", self.text)

    def test_it_refuses_an_existing_tag_and_checks_web_labels_and_ids(self):
        self.assertIn("docker manifest inspect", TAG_GUARD.read_text(encoding="utf-8"))
        self.assertIn("refusing to overwrite", TAG_GUARD.read_text(encoding="utf-8"))
        self.assertIn("image-ids.txt", self.text)
        self.assertIn("org.opencontainers.image.revision", self.text)
        self.assertIn("tools/check_image_files.py", self.text)
        self.assertIn("GH_TOKEN: ${{ github.token }}", self.text)
        self.assertIn('echo "$GH_TOKEN" | docker login', self.text)

    def test_the_largest_permission_belongs_to_the_pushing_job_alone(self):
        self.assertEqual(self.text.count("packages: write"), 1)
        before, after = self.text.split("\n  push:\n", 1)
        self.assertNotIn("packages: write", before)
        self.assertIn("packages: write", after)
        self.assertIn(
            "permissions:\n      contents: read\n      packages: write\n      id-token: write\n      attestations: write",
            after,
        )
        for permission in ("id-token: write", "attestations: write"):
            self.assertEqual(self.text.count(permission), 1)
            self.assertNotIn(permission, before)

    def test_it_builds_and_tests_normal_and_web_without_gpu_and_without_latest(self):
        self.assertIn('"captionarr:$VERSION"', self.text)
        self.assertIn("--target web", self.text)
        self.assertNotIn("--target gpu", self.text)
        self.assertNotIn(":latest", self.text)
        self.assertIn("v0.1.0-pre.1", INSTALL.read_text(encoding="utf-8"))

    def test_it_checks_the_commit_is_on_next_with_green_checks(self):
        for wanted in (
            'test "$(git rev-parse HEAD)" = "$COMMIT"',
            "git merge-base --is-ancestor HEAD origin/next",
            "check-runs",
            "Documentation and synthetic tests",
            "Web interface",
        ):
            self.assertIn(wanted, self.text)
        self.assertIn("COMMIT: ${{ inputs.commit }}", self.text)
        self.assertIn('if [ "$GITHUB_REF" != refs/heads/main ]; then echo "start this workflow on main"; exit 1; fi', self.text)

    def test_it_tests_the_built_images_before_they_are_pushed(self):
        for wanted in (
            "tools/check_install.py",
            "tools/demonstrate_episode.py",
            "tools/provision_model.py",
            "/api/v1/access",
            "find /app -type f",
            "docker save",
            "docker load",
        ):
            self.assertIn(wanted, self.text)
        build, push = self.text.split("\n  push:\n", 1)
        self.assertIn("--network none", build)
        self.assertNotIn("docker push", build)
        self.assertIn("docker push", push)
        self.assertIn("actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02", build)
        self.assertIn("actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093", push)

    def test_every_action_is_pinned_by_commit(self):
        for uses in re.findall(r"^\s*uses: (.+)$", self.text, flags=re.M):
            self.assertRegex(uses, r"^[^@\s]+@[0-9a-f]{40}$")

    def test_the_push_job_uses_the_fail_closed_tag_guard(self):
        _, push = self.text.split("\n  push:\n", 1)
        guard = 'bash tools/check_release_tags.sh "$normal" "$web"'
        checkout = "uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803"
        self.assertIn(guard, push)
        self.assertIn(checkout, push)
        self.assertLess(push.index(checkout), push.index(guard))
        between = push[push.index(checkout):push.index(guard)]
        self.assertIn("ref: ${{ inputs.commit }}", between)
        self.assertIn("persist-credentials: false", between)

    def test_the_sources_are_collected_before_the_images_are_handed_to_the_push_job(self):
        build, push = self.text.split("\n  push:\n", 1)
        collect = 'tools/collect_sources.py "$RUNNER_TEMP/sources"'
        self.assertIn(collect, build)
        self.assertLess(build.index(collect), build.index("name: tested-images"))
        self.assertIn("name: sources", build)
        self.assertIn("needs: build", push)

    def test_the_workflow_and_page_name_the_provenance_attestations(self):
        self.assertNotIn("Build provenance attestations are not generated", self.text)
        self.assertIn("build provenance attestations", self.text)
        install = INSTALL.read_text(encoding="utf-8")
        self.assertIn("build provenance attestations", install)
        self.assertNotIn("do not carry build provenance attestations", install)
        self.assertIn("v0.1.0-pre.2", install)
        self.assertIn("org.opencontainers.image.revision", install)
        self.assertIn(
            "gh attestation verify oci://ghcr.io/saxlabdev/captionarr:v0.1.0-pre.2 --repo saxlabdev/Captionarr",
            install,
        )

    def test_it_attests_the_pushed_image_digests(self):
        _, push = self.text.split("\n  push:\n", 1)
        self.assertIn("- name: Push to GHCR by tag\n        id: push", push)
        action = "uses: actions/attest-build-provenance@4d101475d8b20a2381f78447822ac1eab6504dd8"
        self.assertEqual(push.count(action), 2)
        self.assertIn("subject-name: ${{ steps.push.outputs.normal_name }}", push)
        self.assertIn("subject-digest: ${{ steps.push.outputs.normal_digest }}", push)
        self.assertIn("subject-name: ${{ steps.push.outputs.web_name }}", push)
        self.assertIn("subject-digest: ${{ steps.push.outputs.web_digest }}", push)
        self.assertEqual(push.count("push-to-registry: true"), 2)
        self.assertIn("awk -v prefix=\"$normal_name@\"", push)
        self.assertIn("awk -v prefix=\"$web_name@\"", push)
        self.assertIn('echo "normal_digest=$normal_digest" >> "$GITHUB_OUTPUT"', push)
        self.assertIn('echo "web_digest=$web_digest" >> "$GITHUB_OUTPUT"', push)
        self.assertLess(push.index('docker push "$normal"'), push.index(action))


class ImageFileListTest(unittest.TestCase):
    def test_it_accepts_the_expected_files_and_rejects_others(self):
        from tools import check_image_files

        good_normal = ["/app/LICENSE", "/app/captionarr/web.py", "/app/tools/read_library.py",
                       "/app/tests/test_install.py", "/app/web/src/app.js", "/app/requirements-speech.txt"]
        self.assertEqual(check_image_files.offenders("normal", good_normal), [])
        self.assertIn("/app/.env", check_image_files.offenders("normal", ["/app/LICENSE", "/app/.env"]))
        self.assertIn("/app/docs/install.md", check_image_files.offenders("normal", ["/app/docs/install.md"]))
        self.assertEqual(check_image_files.offenders("web", ["/app/LICENSE", "/app/captionarr/a.py", "/app/web/dist/x"]), [])
        self.assertIn("/app/tools/read_library.py", check_image_files.offenders("web", ["/app/tools/read_library.py"]))


class PreReleasePagesTest(unittest.TestCase):
    def setUp(self):
        self.page = INSTALL.read_text(encoding="utf-8")
        self.readme = README.read_text(encoding="utf-8")
        self.template = TEMPLATE.read_text(encoding="utf-8")

    def test_the_page_gives_the_fixed_tags_and_excludes_the_gpu_image(self):
        for wanted in (
            "ghcr.io/saxlabdev/captionarr:v0.1.0-pre.1",
            "ghcr.io/saxlabdev/captionarr:v0.1.0-pre.1-web",
            "no `latest` tag",
            "NVIDIA image is **not published**",
            "no stable promise",
        ):
            self.assertIn(wanted, self.page)
        self.assertIn("ghcr.io/saxlabdev/captionarr:v0.1.0-pre.1", self.template)
        self.assertIn("<Tag>v0.1.0-pre.1</Tag>", self.template)
        self.assertIn("not published in the first pre-release", self.template)

    def test_the_upgrade_path_says_to_stop_copy_and_restore_the_config(self):
        for wanted in (
            "Stop **all** Captionarr containers",
            "Copy the whole Config folder",
            "newer Captionarr wrote this database",
            "move the current Config folder away",
            "put the copied folder in its place",
        ):
            self.assertIn(wanted, self.page)

    def test_the_pages_hold_before_and_after_the_images_are_public(self):
        self.assertIn("once the image package is public", self.page)
        self.assertIn("until then build", self.page.lower())
        self.assertIn("default branch", self.page)
        self.assertIn("refuses every branch but `main`", self.page)
        self.assertIn("once the image package is public", self.readme)
        self.assertIn("once the image package is public", self.template)

    def test_the_normal_image_gpl_ffmpeg_libraries_are_named(self):
        self.assertIn("PyAV", self.page)
        self.assertIn("libx264", self.page)
        self.assertIn("libx265", self.page)
        for source in ("ffmpeg.org/releases/ffmpeg-9.1.tar.xz", "x264-0480cb05fa188d37ae87e8f4fd8f1aea3711f7ee.tar.bz2",
                       "x265_4.3.tar.gz", "pyav-ffmpeg/tree/9.1-2"):
            self.assertIn(source, self.page)

    def test_the_named_sources_belong_to_the_pinned_pyav(self):
        pins = (ROOT / "requirements-speech.txt").read_text(encoding="utf-8").splitlines()
        self.assertIn("av==19.1.0", pins)
        self.assertIn("Python 3.12 or later", self.page)
        self.assertIn("`av` 19.1.0", self.page)

    def test_the_licence_and_ffmpeg_source_are_named(self):
        self.assertIn("GPL-3.0-only", self.page)
        self.assertIn("sources.debian.org/src/ffmpeg/", self.page)
        self.assertIn("org.opencontainers.image.source", self.page)

    def test_the_readme_drops_planned_and_names_what_it_cannot_do(self):
        self.assertNotIn("planned self-hosted", self.readme.lower())
        self.assertNotIn("no installable release", self.readme.lower())
        for wanted in ("What it cannot do yet", "no editor", "not passed the quality checks"):
            self.assertIn(wanted, self.readme)


if __name__ == "__main__":
    unittest.main()
