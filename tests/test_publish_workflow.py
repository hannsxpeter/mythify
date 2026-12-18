import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path


WORKFLOW = (
    Path(__file__).resolve().parents[1] / ".github" / "workflows" / "publish.yml"
).read_text(encoding="utf-8")
TAG = "v1.2.3"


def workflow_script(name):
    step = WORKFLOW.split(f"- name: {name}\n", 1)[1].split("\n      - ", 1)[0]
    body = step.split("        run: |\n", 1)[1]
    return textwrap.dedent(re.match(r"(?: {10}[^\n]*\n|\n)+", body).group())


class PublishWorkflowTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        home = self.root / "home"
        home.mkdir()
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(
            HOME=str(home),
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_TEMPLATE_DIR="",
        )

    def run_step(self, name, checkout=None, **env):
        return subprocess.run(
            ["bash", "-e", "-o", "pipefail", "-c", workflow_script(name)],
            cwd=checkout or self.root,
            env={**self.env, **env},
            capture_output=True,
            text=True,
            timeout=30,
        )

    def select_tag(self, requested_tag, event="workflow_dispatch", ref="refs/heads/main"):
        return self.run_step(
            "Select release tag",
            GITHUB_EVENT_NAME=event,
            GITHUB_REF=ref,
            GITHUB_OUTPUT=str(self.root / "output"),
            REQUESTED_TAG=requested_tag,
        )

    def test_dispatch_requires_a_tag_and_uses_the_tag_namespace(self):
        self.assertRegex(
            WORKFLOW,
            r"(?m)^  workflow_dispatch:\n    inputs:\n      tag:\n"
            r"(?: {8}[^\n]*\n)* {8}required: true$",
        )
        self.assertIn("REQUESTED_TAG: ${{ inputs.tag }}", WORKFLOW)
        self.assertIn(
            "ref: ${{ github.event_name == 'workflow_dispatch' && "
            "format('refs/tags/{0}', steps.release.outputs.tag) || github.sha }}",
            WORKFLOW,
        )
        for value in ("", "main", f"refs/heads/{TAG}", f"refs/tags/{TAG}", f"{TAG}\nother"):
            with self.subTest(value=value):
                result = self.select_tag(value)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse((self.root / "output").exists())

        result = self.select_tag(TAG)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.root / "output").read_text(encoding="utf-8"), f"tag={TAG}\n")

    def test_push_selects_the_event_tag(self):
        result = self.select_tag("v8.8.8", event="push", ref=f"refs/tags/{TAG}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.root / "output").read_text(encoding="utf-8"), f"tag={TAG}\n")

    def test_push_rejects_a_malformed_tag(self):
        result = self.select_tag("", event="push", ref=f"refs/tags/{TAG}-rc.1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("A release tag in the form vX.Y.Z is required.", result.stdout)
        self.assertFalse((self.root / "output").exists())

    def git(self, directory, *args):
        return subprocess.run(
            ["git", "-c", "user.name=Release Test", "-c", "user.email=test@example.com",
             "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
            cwd=directory,
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout.strip()

    def test_checks_the_tag_commit_on_main_for_both_events(self):
        origin = self.root / "source"
        origin.mkdir()
        self.git(origin, "init", "-b", "main")
        self.git(origin, "commit", "--allow-empty", "-m", "release")
        self.git(origin, "tag", "-a", TAG, "-m", "Release")
        release = self.git(origin, "rev-parse", f"{TAG}^{{commit}}")
        self.git(origin, "commit", "--allow-empty", "-m", "new main")
        main = self.git(origin, "rev-parse", "HEAD")
        self.git(origin, "checkout", "-b", "topic")
        self.git(origin, "commit", "--allow-empty", "-m", "off main")
        self.git(origin, "tag", "v9.9.9")
        self.git(origin, "branch", "v8.8.8")
        topic = self.git(origin, "rev-parse", "HEAD")
        checkout = self.root / "checkout"
        self.git(self.root, "clone", "--no-local", "--branch", "main", str(origin), str(checkout))
        tag_object = self.git(checkout, "rev-parse", f"refs/tags/{TAG}")

        cases = (
            ("workflow_dispatch", TAG, release, topic, None),
            ("workflow_dispatch", TAG, main, main, "does not match tag"),
            ("workflow_dispatch", "v9.9.9", topic, main, "not on main"),
            ("workflow_dispatch", "v8.8.8", topic, main, "does not resolve to a commit"),
            ("push", TAG, release, release, None),
            ("push", TAG, release, tag_object, None),
            ("push", TAG, release, main, "does not match the push event"),
            ("push", "v9.9.9", topic, topic, "not on main"),
        )
        for event, tag, head, event_sha, error in cases:
            with self.subTest(event=event, tag=tag, head=head, event_sha=event_sha):
                self.git(checkout, "checkout", "--detach", head)
                result = self.run_step(
                    "Verify release checkout",
                    checkout=checkout,
                    GITHUB_EVENT_NAME=event,
                    GITHUB_SHA=event_sha,
                    RELEASE_TAG=tag,
                )
                output = result.stdout + result.stderr
                if error is None:
                    self.assertEqual(result.returncode, 0, output)
                else:
                    self.assertNotEqual(result.returncode, 0, output)
                    self.assertIn(error, output)

    @unittest.skipUnless(  # check-tests: allow Node.js is optional on Python-only hosts
        shutil.which("node"), "Node.js is needed for the release version check"
    )
    def test_release_tag_must_match_package_and_cli_versions(self):
        cli = self.root / "scripts" / "mythify.py"
        cli.parent.mkdir()
        package = self.root / "package.json"
        cases = (
            ("1.2.3", "1.2.3", None),
            ("1.2.4", "1.2.4", "does not match package.json version"),
            ("1.2.3", "1.2.4", "does not match CLI VERSION"),
        )
        for package_version, cli_version, error in cases:
            with self.subTest(package_version=package_version, cli_version=cli_version):
                package.write_text(f'{{"version": "{package_version}"}}\n', encoding="utf-8")
                cli.write_text(f'VERSION = "{cli_version}"\n', encoding="utf-8")
                result = self.run_step("Verify release versions", RELEASE_TAG=TAG)
                output = result.stdout + result.stderr
                if error is None:
                    self.assertEqual(result.returncode, 0, output)
                else:
                    self.assertNotEqual(result.returncode, 0, output)
                    self.assertIn(error, output)

    def test_publish_job_uses_trusted_publishing_without_an_npm_token(self):
        self.assertIn("permissions:\n  contents: read\n  id-token: write\n", WORKFLOW)
        for setting in ("registry-url:", "NODE_AUTH_TOKEN", "NPM_TOKEN", "secrets.", "_authToken"):
            self.assertFalse(setting in WORKFLOW, f"Publish workflow contains {setting}")

    def run_publish(self, published=False, request_url="", request_token=""):
        bin_dir = self.root / "bin"
        bin_dir.mkdir(exist_ok=True)
        bash = bin_dir / "bash"
        if not bash.exists():
            bash.symlink_to(shutil.which("bash"))
        calls = self.root / "npm-calls"
        calls.write_text("", encoding="utf-8")
        node = bin_dir / "node"
        node.write_text("#!/bin/bash\nprintf '%s\\n' 1.2.3\n", encoding="utf-8")
        node.chmod(0o700)
        npm = bin_dir / "npm"
        npm.write_text(
            "#!/bin/bash\n"
            "printf '%s\\n' \"$*\" >> \"$NPM_CALLS\"\n"
            "case \"$1\" in\n"
            "  view) exit \"$NPM_VIEW_STATUS\" ;;\n"
            "  publish) exit 0 ;;\n"
            "  *) exit 2 ;;\n"
            "esac\n",
            encoding="utf-8",
        )
        npm.chmod(0o700)

        result = self.run_step(
            "Publish",
            PATH=str(bin_dir),
            NPM_CALLS=str(calls),
            NPM_VIEW_STATUS="0" if published else "1",
            ACTIONS_ID_TOKEN_REQUEST_URL=request_url,
            ACTIONS_ID_TOKEN_REQUEST_TOKEN=request_token,
        )
        return result, calls.read_text(encoding="utf-8").splitlines()

    def test_new_version_publishes_to_npm_with_provenance(self):
        result, calls = self.run_publish(
            request_url="https://example.test/oidc",
            request_token="test-oidc-token",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(calls, [
            "view @hxp-tools/mythify@1.2.3 version --registry https://registry.npmjs.org",
            "publish --provenance --access public --registry https://registry.npmjs.org",
        ])

    def test_new_version_requires_both_oidc_request_variables(self):
        for request_url, request_token in (
            ("", "test-oidc-token"),
            ("https://example.test/oidc", ""),
            ("", ""),
        ):
            with self.subTest(request_url=request_url, request_token=request_token):
                result, calls = self.run_publish(
                    request_url=request_url,
                    request_token=request_token,
                )
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("GitHub Actions OIDC is unavailable", result.stdout)
                self.assertEqual(calls, [
                    "view @hxp-tools/mythify@1.2.3 version --registry https://registry.npmjs.org",
                ])

    def test_published_version_skips_publish_without_oidc(self):
        result, calls = self.run_publish(published=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("@hxp-tools/mythify@1.2.3 is already published", result.stdout)
        self.assertEqual(calls, [
            "view @hxp-tools/mythify@1.2.3 version --registry https://registry.npmjs.org",
        ])

    def test_dispatch_and_push_share_tag_concurrency(self):
        self.assertIn(
            "concurrency:\n  group: publish-${{ inputs.tag || github.ref_name }}\n",
            WORKFLOW,
        )

    def test_checkout_is_verified_before_package_execution(self):
        verify = WORKFLOW.index("- name: Verify release checkout")
        self.assertLess(verify, WORKFLOW.index("actions/setup-node@"))
        self.assertLess(verify, WORKFLOW.index("npm install"))
        self.assertLess(verify, WORKFLOW.index("node -p"))


if __name__ == "__main__":
    unittest.main()
