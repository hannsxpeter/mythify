"""Exercise the on-demand release check without consuming plan usage."""

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import importlib
import io
import json
import os
from pathlib import Path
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

    def test_runner_rejects_scheduled_actions_before_reading_settings(self):
        for action in ("poll", "install-scheduler"):
            with (self.subTest(action=action), redirect_stderr(io.StringIO()),
                  patch.object(live_mcp, "ROOT", self.path),
                  patch.object(release, "read_json", side_effect=AssertionError("unexpected settings read"))):
                with self.assertRaises(SystemExit) as rejected:
                    release.main([action, TAG, "--project", str(self.path), "--config", str(self.config)])
                self.assertEqual(rejected.exception.code, 2)

    def test_requested_release_must_be_public_on_github_and_npm(self):
        published = {"tag_name": TAG, "draft": False, "prerelease": False, "published_at": "now"}
        package = {"version": TAG[1:], "name": "@hxp-tools/mythify"}
        with patch.object(release, "public_json", side_effect=[published, {}]):
            self.assertFalse(release.published_release(TAG))
        with patch.object(release, "public_json", side_effect=[published, package]) as request:
            self.assertTrue(release.published_release(TAG))
            self.assertEqual([call.args[0] for call in request.call_args_list], [
                release.GITHUB_RELEASES + "/tags/" + TAG, release.NPM_PACKAGE + "/" + TAG[1:],
            ])
        for invalid in (dict(published, prerelease=True), dict(published, tag_name="v1.2.2")):
            with self.subTest(release=invalid), patch.object(release, "public_json", return_value=invalid) as request:
                self.assertFalse(release.published_release(TAG))
                request.assert_called_once()

    def test_manual_run_blocks_the_wrong_install_before_launching_any_host(self):
        catalog = live_mcp.host_catalog()
        status = subprocess.CompletedProcess(
            live_mcp.DOCTOR, 0, json.dumps(dict(self.doctor, version="1.2.2")), "",
        )
        with (patch.object(live_mcp, "ROOT", self.path),
              patch.object(live_mcp, "host_catalog", return_value=catalog),
              patch.object(release, "published_release", return_value=True),
              patch.object(live_mcp.subprocess, "run", return_value=status),
              patch.object(release, "selected_bins") as select,
              redirect_stderr(io.StringIO()) as errors):
            self.assertEqual(release.main(["run", TAG, "--project", str(self.path), "--config", str(self.config)]), 1)
            self.assertIn("doctor did not return " + TAG[1:], errors.getvalue())
            select.assert_not_called()
        self.assertFalse(self.directory.exists())

    def test_manual_run_blocks_an_unpublished_tag_before_checks(self):
        with (patch.object(live_mcp, "ROOT", self.path),
              patch.object(release, "published_release", return_value=False),
              patch.object(release, "execute") as execute,
              redirect_stderr(io.StringIO()) as errors):
            self.assertEqual(release.main(["run", TAG, "--project", str(self.path), "--config", str(self.config)]), 1)
            self.assertIn(TAG + " must be published on GitHub and npm", errors.getvalue())
            execute.assert_not_called()

    def test_default_config_prefers_the_new_location_and_reads_existing_settings(self):
        config_home = self.path / "xdg-config"
        config = config_home / "mythify/live-mcp.json"
        previous = self.path / ".local/share/mythify-live-mcp/config.json"
        previous.parent.mkdir(parents=True)
        config.parent.mkdir(parents=True)
        with patch.object(Path, "home", return_value=self.path), patch.dict(os.environ, {}, clear=True):
            self.assertEqual(release.default_config(), self.path / ".config/mythify/live-mcp.json")
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(config_home)}):
                self.assertEqual(release.default_config(), config)
                release.save(previous, {})
                self.assertEqual(release.default_config(), previous)
                release.save(config, {})
                self.assertEqual(release.default_config(), config)

    def test_run_uses_the_default_settings_when_no_config_is_given(self):
        release.save(self.config, {"cursor": {"executable": "chosen"}})
        with (patch.object(live_mcp, "ROOT", self.path),
              patch.object(release, "default_config", return_value=self.config),
              patch.object(release, "published_release", return_value=True),
              patch.object(release, "execute", return_value=0) as execute):
            self.assertEqual(release.main(["run", TAG, "--project", str(self.path)]), 0)
        self.assertEqual(execute.call_args.args[1], {"cursor": {"executable": "chosen"}})

    def test_confirm_billing_requires_every_observation_detail(self):
        details = {"--host": ["claude"], "--paid-disabled": [], "--source": ["settings page"]}
        base = ["confirm-billing", TAG, "--project", str(self.path), "--config", str(self.config)]
        for missing in (*details, None):
            given = [part for flag, value in details.items() if flag != missing for part in (flag, *value)]
            with (self.subTest(missing=missing), patch.object(live_mcp, "ROOT", self.path),
                  patch.object(release, "confirm") as confirm, redirect_stderr(io.StringIO()) as errors):
                self.assertEqual(release.main(base + given), 1 if missing else 0)
                self.assertEqual(confirm.called, missing is None)
                self.assertEqual("confirm-billing requires" in errors.getvalue(), missing is not None)

    def test_run_fails_when_another_process_owns_the_check(self):
        self.directory.parent.mkdir(parents=True)
        lock_path = self.directory.parent / (self.directory.name + ".lock")
        with (lock_path.open("a", encoding="utf-8") as lock,
              patch.object(release, "execute_locked") as locked):
            release.fcntl.flock(lock, release.fcntl.LOCK_EX | release.fcntl.LOCK_NB)
            self.assertEqual(self.invoke(), 1)
            locked.assert_not_called()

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
                self.assertEqual(self.invoke(), 1)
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

    @staticmethod
    def codex_caps(used=5, balance="7341.25"):
        return {
            "ordinaryUsageAllowed": True, "accountId": "acct-sentinel-9f3",
            "rateLimits": {"limitId": "codex", "planType": "pro",
                           "primary": {"usedPercent": used},
                           "credits": {"hasCredits": balance is not None, "unlimited": False, "balance": balance}},
        }

    def test_codex_blocks_unknown_credit_balance_or_insufficient_quota_before_launch(self):
        host = adapters.Host(self.path, self.path, "codex", {"model": "allowed"}, "", self.fail)
        ordinary = self.codex_caps()["rateLimits"]
        for caps in (
            dict(self.codex_caps(), ordinaryUsageAllowed=False),
            dict(self.codex_caps(), ordinaryUsageAllowed=None),
            dict(self.codex_caps(), accountId=None),
            self.codex_caps(used=50),
            self.codex_caps(balance="NaN"),
            self.codex_caps(balance="Infinity"),
            self.codex_caps(balance="0"),
            self.codex_caps(balance="-1"),
            self.codex_caps(used=4.5),
            dict(self.codex_caps(), rateLimits=dict(ordinary, primary=None)),
            dict(self.codex_caps(), rateLimits=dict(ordinary, credits=None)),
            dict(self.codex_caps(), rateLimits=dict(ordinary, limitId="other")),
            dict(self.codex_caps(), rateLimits=dict(ordinary, planType="plus")),
            dict(self.codex_caps(), rateLimits=dict(ordinary, spendControlReached=True)),
            dict(self.codex_caps(), rateLimits=dict(ordinary, rateLimitReachedType="rate_limit_reached")),
            dict(self.codex_caps(), rateLimits=dict(ordinary, limitReachedType="rate_limit_reached")),
            dict(self.codex_caps(), rateLimits=dict(ordinary, credits=dict(ordinary["credits"], unlimited=True))),
            dict(self.codex_caps(), rateLimitsByLimitId={"another": {"primary": {"usedPercent": 99}}}),
            dict(self.codex_caps(), rateLimitsByLimitId={"another": self.codex_caps(balance="1")["rateLimits"]}),
        ):
            with (self.subTest(caps=caps), patch.object(host, "run") as run,
                  patch.object(adapters, "codex_limits", return_value=("pro", caps))):
                with self.assertRaises(live_mcp.EvidenceError):
                    adapters.codex(host, None)
                run.assert_not_called()

    def codex_events(self):
        native = str(uuid4())
        response = {"content": [{"type": "text", "text": json.dumps(self.doctor) + "\nexit_code: 0"}]}
        return [
            {"type": "thread.started", "thread_id": native},
            {"type": "item.completed", "item": {"type": "mcp_tool_call", "server": "mythify",
             "tool": "doctor", "status": "completed", "arguments": live_mcp.ARGS, "result": response}},
            {"type": "turn.completed"},
        ]

    def test_codex_rpc_distinguishes_failed_reads_from_invalid_evidence(self):
        config = {"model_provider": "openai", "forced_login_method": adapters.CODEX_SIGN_IN,
                  f"{adapters.CODEX_SIGN_IN}_base_url": adapters.CODEX_ACCOUNT_URL}
        providers = {"defaultProviderId": "openai", "data": [{"id": "openai", "settings": {"type": "openai"}}]}
        account = {"account": {"type": adapters.CODEX_SIGN_IN, "planType": "pro"}}
        replies = [json.dumps({"id": index, "result": result})
                   for index, result in enumerate(({}, {"config": config}, providers, account), 1)]
        host = adapters.Host(self.path, self.path, "codex", {}, "", self.fail)
        for reply, error, broken_pipe in (
            (None, adapters.CodexReadError, False),
            (adapters.Empty(), adapters.CodexReadError, False),
            (json.dumps({"id": 5, "error": {"code": -32603}}), adapters.CodexReadError, False),
            (None, adapters.CodexReadError, True),
            (json.dumps({"id": 5}), live_mcp.EvidenceError, False),
        ):
            with (self.subTest(reply=reply, broken_pipe=broken_pipe),
                  patch.object(adapters.subprocess, "Popen") as popen,
                  patch.object(adapters, "Thread"), patch.object(adapters, "Queue") as queue):
                server = popen.return_value.__enter__.return_value
                queue.return_value.get.side_effect = [*replies, reply]
                if broken_pipe:
                    server.stdin.write.side_effect = BrokenPipeError()
                with self.assertRaises(error) as raised:
                    adapters.codex_limits(host)
                self.assertIs(type(raised.exception), error)
                server.kill.assert_called_once()
                server.wait.assert_called_once_with(timeout=8)

    def test_codex_does_not_retry_a_rejected_account_route_or_start_a_turn(self):
        host = adapters.Host(self.path, self.path, "codex", {"model": "local"}, "", self.fail)
        rejection = live_mcp.EvidenceError("a first-party personal subscription is required")
        with (patch.object(adapters, "sleep") as pause, patch.object(host, "run") as run,
              patch.object(adapters, "codex_limits", side_effect=rejection) as limits):
            with self.assertRaisesRegex(live_mcp.EvidenceError, str(rejection)):
                adapters.codex(host, None)
        limits.assert_called_once_with(host)
        pause.assert_not_called()
        run.assert_not_called()

    def test_codex_preserves_the_native_result_under_the_pinned_account_route(self):
        events = self.codex_events()
        host = adapters.Host(self.path, self.path, "codex", {"model": "local"}, "", self.fail)
        for balance in ("7341.25", None):
            caps = self.codex_caps(balance=balance)
            after = dict(self.codex_caps(used=51, balance=balance), ordinaryUsageAllowed=False)
            with (self.subTest(balance=balance), patch.object(adapters, "sleep") as delay,
                  patch.object(adapters, "codex_limits", side_effect=[("pro", caps), ("pro", after), ("pro", after)]),
                  patch.object(host, "run", return_value=events) as run):
                receipt = adapters.codex(host, None)
            self.assertEqual(delay.call_count, int(balance is not None))
            self.assertEqual(run.call_args.args[:len(adapters.CODEX_ACCOUNT_ARGS)], adapters.CODEX_ACCOUNT_ARGS)
            self.assertEqual(receipt["session"], events[0]["thread_id"])
            self.assertEqual(receipt["tool"]["response"], events[1]["item"]["result"])
            before_text = (self.path / "usage-before.json").read_text(encoding="utf-8")
            after_text = (self.path / "usage-after.json").read_text(encoding="utf-8")
            proof = json.loads(after_text)
            self.assertIs(proof["paid_credit_balance_unchanged"], True)
            for contents in (before_text, after_text, json.dumps(receipt)):
                self.assertNotIn("acct-sentinel-9f3", contents)
                self.assertNotIn("7341.25", contents)

    def test_codex_recovers_a_failed_billing_read_with_one_native_turn(self):
        events = self.codex_events()
        account = ("pro", self.codex_caps())
        host = adapters.Host(self.path, self.path, "codex", {"model": "local"}, "", self.fail)
        for index, delays in ((0, [1, 30]), (1, [1, 30]), (2, [30, 1])):
            observations = [account] * 3
            observations.insert(index, adapters.CodexReadError("account API timed out"))
            with (self.subTest(read=index), patch.object(adapters, "sleep") as pause,
                  patch.object(adapters, "codex_limits", side_effect=observations) as limits,
                  patch.object(host, "run", return_value=events) as run):
                receipt = adapters.codex(host, None)
                run.assert_called_once()
                self.assertEqual(limits.call_count, 4)
                self.assertEqual([entry.args[0] for entry in pause.call_args_list], delays)
                self.assertEqual(receipt["session"], events[0]["thread_id"])
                self.assertEqual(receipt["tool"]["response"], events[1]["item"]["result"])

    def test_codex_exhausts_billing_retries_without_replaying_the_native_turn(self):
        host = adapters.Host(self.path, self.path, "codex", {"model": "local"}, "", self.fail)
        failed_read = adapters.CodexReadError("account API closed before replying")
        for index, delays in ((0, [1, 2]), (1, [1, 2]), (2, [30, 1, 2])):
            observations = [("pro", self.codex_caps())] * index + [failed_read] * 3
            with (self.subTest(read=index), patch.object(adapters, "sleep") as pause,
                  patch.object(adapters, "codex_limits", side_effect=observations) as limits,
                  patch.object(host, "run", return_value=self.codex_events()) as run):
                message = "paid credit balance could not be confirmed" if index else str(failed_read)
                with self.assertRaisesRegex(live_mcp.EvidenceError, message):
                    adapters.codex(host, None)
                self.assertEqual(run.call_count, int(index > 0))
                self.assertEqual(limits.call_count, len(observations))
                self.assertEqual([entry.args[0] for entry in pause.call_args_list], delays)
                if index:
                    proof = live_mcp.read_json(self.path / "usage-after.json")
                    self.assertFalse(proof["paid_credit_balance_unchanged"])
                    self.assertEqual(proof["observation_error"], "CodexReadError")

    def test_codex_compares_the_recovered_billing_read_to_the_original_balance(self):
        host = adapters.Host(self.path, self.path, "codex", {"model": "local"}, "", self.fail)
        observations = [("pro", self.codex_caps()), adapters.CodexReadError("account API timed out"),
                        ("pro", self.codex_caps(balance="1"))]
        with (patch.object(adapters, "sleep") as pause,
              patch.object(adapters, "codex_limits", side_effect=observations) as limits,
              patch.object(host, "run", return_value=self.codex_events()) as run):
            with self.assertRaisesRegex(live_mcp.EvidenceError, "paid credit balance changed"):
                adapters.codex(host, None)
        run.assert_called_once()
        self.assertEqual(limits.call_count, 3)
        pause.assert_called_once_with(1)

    def test_codex_withholds_receipt_if_paid_balance_or_account_changes(self):
        host = adapters.Host(self.path, self.path, "codex", {"model": "local"}, "", self.fail)
        for after in (self.codex_caps(balance="49"), dict(self.codex_caps(), accountId="different")):
            with (self.subTest(after=after), patch.object(host, "run", return_value=[]) as run,
                  patch.object(adapters, "codex_limits", side_effect=[("pro", self.codex_caps()), ("pro", after)])):
                with self.assertRaisesRegex(live_mcp.EvidenceError, "paid credit balance changed"):
                    adapters.codex(host, None)
                run.assert_called_once()
                proof = json.loads((self.path / "usage-after.json").read_text(encoding="utf-8"))
                self.assertIs(proof["paid_credit_balance_unchanged"], False)

    def test_codex_withholds_receipt_if_delayed_balance_changes(self):
        host = adapters.Host(self.path, self.path, "codex", {"model": "local"}, "", self.fail)
        caps = self.codex_caps()
        observations = [("pro", caps), ("pro", caps), ("pro", self.codex_caps(balance="1"))]
        with (patch.object(adapters, "sleep"), patch.object(host, "run", return_value=[]),
              patch.object(adapters, "codex_limits", side_effect=observations)):
            with self.assertRaisesRegex(live_mcp.EvidenceError, "paid credit balance changed"):
                adapters.codex(host, None)
        proof = json.loads((self.path / "usage-after.json").read_text(encoding="utf-8"))
        self.assertIs(proof["immediate_balance_unchanged"], True)
        self.assertIs(proof["delayed_balance_unchanged"], False)
        self.assertIs(proof["paid_credit_balance_unchanged"], False)

    def test_codex_preserves_native_error_and_saves_failed_postflight(self):
        host = adapters.Host(self.path, self.path, "codex", {"model": "local"}, "", self.fail)
        evidence = self.path / "usage-after.json"
        evidence.write_text('{"paid_credit_balance_unchanged": true}', encoding="utf-8")
        observations = [("pro", self.codex_caps()), OSError("account unavailable")]
        with (patch.object(host, "run", side_effect=live_mcp.EvidenceError("native error")),
              patch.object(adapters, "codex_limits", side_effect=observations)):
            with self.assertRaisesRegex(live_mcp.EvidenceError, "native error"):
                adapters.codex(host, None)
        proof = json.loads(evidence.read_text(encoding="utf-8"))
        self.assertEqual(proof, {"observed": False, "paid_credit_balance_unchanged": False,
                                 "observation_error": "OSError"})

    def test_codex_reports_billing_change_when_native_turn_fails(self):
        host = adapters.Host(self.path, self.path, "codex", {"model": "local"}, "", self.fail)
        native_error = live_mcp.EvidenceError("native error")
        observations = [("pro", self.codex_caps()), ("pro", self.codex_caps(balance="1"))]
        with (patch.object(host, "run", side_effect=native_error),
              patch.object(adapters, "codex_limits", side_effect=observations)):
            with self.assertRaisesRegex(live_mcp.EvidenceError, "paid credit balance changed") as err:
                adapters.codex(host, None)
        self.assertIs(err.exception.__cause__, native_error)
        proof = json.loads((self.path / "usage-after.json").read_text(encoding="utf-8"))
        self.assertIs(proof["paid_credit_balance_unchanged"], False)

    def test_codex_missing_delayed_observation_blocks_receipt(self):
        host = adapters.Host(self.path, self.path, "codex", {"model": "local"}, "", self.fail)
        caps = self.codex_caps()
        observations = [("pro", caps), ("pro", caps), RuntimeError("unreported provider error")]
        with (patch.object(adapters, "sleep"), patch.object(host, "run", return_value=[]),
              patch.object(adapters, "codex_limits", side_effect=observations)):
            with self.assertRaisesRegex(live_mcp.EvidenceError, "paid credit balance could not be confirmed"):
                adapters.codex(host, None)
        proof = json.loads((self.path / "usage-after.json").read_text(encoding="utf-8"))
        self.assertIs(proof["immediate_balance_unchanged"], True)
        self.assertIs(proof["paid_credit_balance_unchanged"], False)
        self.assertEqual(proof["observation_error"], "RuntimeError")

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

if __name__ == "__main__":
    unittest.main()
