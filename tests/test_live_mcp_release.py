"""Exercise local release automation without consuming plan usage."""

from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import importlib
import io
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "docs" / "maintainers"), *sys.path]):
    release = importlib.import_module("live_mcp_release")
    adapters = importlib.import_module("live_mcp_hosts")
live_mcp = release.live_mcp
TAG = "v1.2.3"


class ReleaseAutomationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.checks = [
            {"code": "install_manifest", "status": "ok"},
            {"code": "mcp.probe", "status": "ok", "subject": "/runtime"},
            *[{"code": "mcp_stdio", "host": host, "status": "ok"} for host in live_mcp.supported_hosts()],
        ]
        self.doctor = {
            "version": TAG[1:], "status": "ok", "checks": self.checks,
            "summary": {"ok": len(self.checks), "warn": 0, "error": 0, "skip": 0},
        }
        self.directory = release.run_dir(self.path, TAG)
        self.config = self.path / "config.json"
        release.save(self.config, {})

    def result(self):
        return json.loads((self.directory / "results.json").read_text(encoding="utf-8"))

    def invoke(self, **options):
        with redirect_stdout(io.StringIO()), patch.object(live_mcp, "installed_doctor", return_value=self.doctor):
            return release.execute(self.path, {}, TAG, **options)

    def receipt(self, host, confirmed):
        host.mark_attempt()
        return host.receipt(
            str(uuid4()), json.dumps(self.doctor) + "\nexit_code: 0", "Existing plan", "before.json", "after.json"
        )

    def test_watch_requires_both_publications_and_the_matching_install(self):
        published = {"tag_name": TAG, "draft": False, "prerelease": False, "published_at": "now"}
        package = {"version": TAG[1:], "name": "@hxp-tools/mythify"}
        with patch.object(release, "public_json", side_effect=[published, {}]):
            self.assertIsNone(release.release_tag())
        with patch.object(release, "public_json", side_effect=[published, package]) as request:
            self.assertEqual(release.release_tag(TAG), TAG)
            self.assertTrue(request.call_args_list[0].args[0].endswith("/tags/" + TAG))
        with patch.object(release, "public_json", return_value=dict(published, prerelease=True)) as request:
            self.assertIsNone(release.release_tag())
            self.assertEqual(request.call_count, 1)
        with (patch.object(release, "release_tag", return_value=TAG),
              patch.object(release.subprocess, "check_output", return_value="Mythify v1.2.2"),
              patch.object(release, "execute") as execute, redirect_stdout(io.StringIO())):
            self.assertEqual(release.main(["poll", "--config", str(self.config)]), 0)
            execute.assert_not_called()

    def test_six_native_receipts_resume_into_one_matrix_without_another_turn(self):
        catalog = live_mcp.host_catalog()
        desktop = next(i for i, row in enumerate(catalog, 1) if not row["commands"])
        mocks = {key: self.receipt for key in adapters.ADAPTERS}
        with patch.dict(release.ADAPTERS, mocks, clear=True), patch.object(release, "selected_bins", return_value="host"):
            self.assertEqual(self.invoke(), 1)
            rows = self.result()["hosts"]
            self.assertEqual(sum(row["status"] == "pass" for row in rows.values()), 6)
            path = self.directory / f"{desktop:02d}.json"
            evidence = adapters.Host(self.path, self.directory, "", {}, "", lambda: None)
            receipt = self.receipt(evidence, None)
            receipt.update(host=catalog[desktop - 1]["name"], run=self.result()["run"])
            receipt["tool"] = {
                "server": "mythify", "name": "doctor", "arguments": live_mcp.ARGS,
                "card_excerpt": f"Version: {TAG[1:]}\nStatus: ok\nSummary:\n"
                                f"Ok: {len(self.checks)}\nWarn: 0\nError: 0\nSkip: 0\n",
            }
            release.save(path, receipt)
        with patch.object(release, "selected_bins", side_effect=AssertionError("unexpected CLI")):
            self.assertEqual(self.invoke(), 0)
            self.assertEqual(self.invoke(scheduled=True), 0)
        self.assertTrue(self.result()["passed"])
        self.assertEqual(self.result()["hosts"][catalog[desktop - 1]["name"]]["evidence"], "observed native card")

    def test_timeout_after_dispatch_never_automatically_retries(self):
        attempts = []

        def lost(host, confirmed):
            host.mark_attempt()
            attempts.append(host.proof)
            raise subprocess.TimeoutExpired("host", 120)

        with patch.dict(release.ADAPTERS, dict.fromkeys(adapters.ADAPTERS, lost), clear=True):
            with patch.object(release, "selected_bins", return_value="host"):
                self.assertEqual(self.invoke(), 1)
                self.assertEqual(len(attempts), 6)
                self.assertEqual(self.invoke(scheduled=True), 1)
                self.assertEqual(len(attempts), 6)
        self.assertTrue(all((path / "attempt.json").is_file() for path in attempts))

    def test_preflight_does_not_dispatch_or_write_receipts(self):
        with patch.dict(release.ADAPTERS, dict.fromkeys(adapters.ADAPTERS, self.receipt), clear=True):
            with patch.object(release, "selected_bins", return_value="host"):
                self.assertEqual(self.invoke(dry_run=True), 0)
        self.assertEqual(list(self.directory.glob("[0-9][0-9].json")), [])
        self.assertEqual(list(self.directory.glob("*/attempt.json")), [])

    def test_confirmation_binds_account_release_and_time(self):
        self.path.mkdir(exist_ok=True)
        file = self.path / "claude-billing.json"
        proof = {
            "run": "fresh", "account": "account", "paid_disabled": True, "source": "usage panel",
            "observed_at": datetime.now(timezone.utc).isoformat(),
        }
        release.save(file, proof)
        self.assertEqual(release.confirmation(self.path, "claude", {"id": "fresh"}, "account"), str(file))
        for key, value in (
            ("run", "previous"), ("account", "other"), ("paid_disabled", False),
            ("observed_at", (datetime.now(timezone.utc) - timedelta(minutes=21)).isoformat()),
        ):
            with self.subTest(key=key):
                release.save(file, dict(proof, **{key: value}))
                with self.assertRaises(live_mcp.EvidenceError):
                    release.confirmation(self.path, "claude", {"id": "fresh"}, "account")

    def test_codex_blocks_paid_credit_or_exhausted_quota_before_launch(self):
        host = adapters.Host(self.path, self.path, "codex", {"model": "allowed"}, "", self.fail)
        for pool in (
            {"primary": {"usedPercent": 5}, "credits": {"hasCredits": True, "unlimited": False}},
            {"primary": {"usedPercent": 99}, "credits": {"hasCredits": False, "unlimited": False}},
            {"primary": {"usedPercent": 5}, "credits": None},
            {"primary": {"usedPercent": 5}},
            {"primary": {"usedPercent": 5}, "credits": {"unlimited": False}},
            {},
        ):
            with self.subTest(pool=pool), patch.object(adapters, "codex_limits", return_value=("pro", {"rateLimits": pool})):
                with self.assertRaises(live_mcp.EvidenceError):
                    adapters.codex(host, None)

    def test_codex_preserves_the_native_result_under_the_pinned_account_route(self):
        native = str(uuid4())
        response = {"content": [{"type": "text", "text": json.dumps(self.doctor) + "\nexit_code: 0"}]}
        events = [
            {"type": "thread.started", "thread_id": native},
            {"type": "item.completed", "item": {"type": "mcp_tool_call", "server": "mythify",
             "tool": "doctor", "status": "completed", "arguments": live_mcp.ARGS, "result": response}},
            {"type": "turn.completed"},
        ]
        host = adapters.Host(self.path, self.path, "codex", {"model": "local"}, "", self.fail)
        caps = {"rateLimits": {"primary": {"usedPercent": 5}, "credits": {"hasCredits": False, "unlimited": False}}}
        with (patch.object(adapters, "codex_limits", return_value=("pro", caps)),
              patch.object(host, "run", return_value=events) as run):
            receipt = adapters.codex(host, None)
        self.assertEqual(run.call_args.args[:len(adapters.CODEX_ACCOUNT_ARGS)], adapters.CODEX_ACCOUNT_ARGS)
        self.assertEqual(receipt["session"], native)
        self.assertEqual(receipt["tool"]["response"], response)

    def test_subprocess_only_receives_allowlisted_environment(self):
        host = adapters.Host(self.path, self.path, "host", {}, "", self.fail)
        with patch.dict(os.environ, {"PATH": "/bin", "ARBITRARY_TOKEN": "private"}, clear=True):
            with patch.object(adapters.subprocess, "run",
                              return_value=subprocess.CompletedProcess(["host"], 0, "ok", "")) as run:
                self.assertEqual(host.call("host", "status"), "ok")
                self.assertEqual(run.call_args.kwargs["env"], {"PATH": "/bin"})
                self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)

    def test_coding_client_uses_its_native_prefixed_session_identifier(self):
        session = "ses_native123"
        call = {"tool": "mythify.doctor", "input": live_mcp.ARGS, "status": "completed"}
        raw = json.dumps(self.doctor) + "\nexit_code: 0"
        state = {"metadata": {"toolCalls": [call]}, "content": [{"text": raw}]}
        saved = {"info": {"outcome": "succeeded", "cost": 0,
                          "model": {"providerID": adapters.CODING_PROVIDER, "id": "local"}},
                 "messages": [{"type": "assistant", "content": [{"type": "tool", "state": state}]}]}
        events = [{"sessionID": session, "type": "tool_use",
                   "part": {"state": {"metadata": {"metadata": {"toolCalls": [call]}}, "output": raw}}}]
        host = adapters.Host(self.path, self.path, "opencode", {}, "", self.fail)
        with patch.object(host, "json", return_value=saved) as exported:
            receipt = adapters.opencode_evidence(host, events, "local", "usage-before.json")
            exported.assert_called_once_with("opencode", "session", "export", session)
        self.assertEqual(receipt["session"], session)
        self.assertEqual(receipt["tool"]["response"], raw)

    def test_scheduler_uses_a_private_snapshot_and_does_not_replace_a_live_job(self):
        service = self.path / "service"
        with (patch.object(release.sys, "platform", "darwin"),
              patch.object(Path, "home", return_value=self.path),
              patch.object(release.subprocess, "run") as launchctl, redirect_stdout(io.StringIO())):
            release.install_scheduler(ROOT, self.config, local=service)
            plist = self.path / "Library/LaunchAgents" / (release.LABEL + ".plist")
            job = plistlib.loads(plist.read_bytes())
            self.assertEqual(job["ProgramArguments"][1:4], [
                str(service / "live_mcp_release.py"), "poll", "--project",
            ])
            self.assertEqual(job["StartInterval"], 900)
            self.assertTrue(job["RunAtLoad"])
            self.assertEqual(set(f.name for f in service.iterdir()), {*release.FILES, "config.json"})
            with self.assertRaisesRegex(live_mcp.EvidenceError, "already exists"):
                release.install_scheduler(ROOT, self.config, local=service)
            launchctl.assert_called_once()


if __name__ == "__main__":
    unittest.main()
