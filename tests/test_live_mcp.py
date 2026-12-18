"""Exercise the maintainer's release check without contacting any host."""

from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("live_mcp", ROOT / "docs/maintainers/live_mcp.py")
live_mcp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(live_mcp)
VERSION = "1.2.3"
PROBE_FILE = "/install/mythify/1.2.3/cli/scripts/mythify.py"


class LiveMcpTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name) / "release"
        self.hosts = live_mcp.supported_hosts()
        self.checks = [
            {"code": "install_manifest", "status": "ok"},
            {"code": "mcp.probe", "status": "ok", "subject": PROBE_FILE},
            *[{"code": "mcp_stdio", "status": "ok", "host": host} for host in self.hosts],
        ]
        self.doctor = {
            "version": VERSION, "status": "ok", "checks": self.checks,
            "summary": {"ok": len(self.checks), "warn": 0, "error": 0, "skip": 0},
        }
        self.process = self.enter_mock(patch.object(live_mcp.subprocess, "run"))
        self.process.side_effect = lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 0, json.dumps(self.doctor), ""
        )

    def enter_mock(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def invoke(self, action):
        out = io.StringIO()
        with redirect_stdout(out):
            code = live_mcp.main([action, "v" + VERSION, "--run-dir", str(self.directory), "--json"])
        return code, out.getvalue()

    def prepare(self):
        code, out = self.invoke("prepare")
        self.assertEqual(code, 0, out)
        self.metadata = json.loads((self.directory / "run.json").read_text())

    def receipt(self, index):
        return {
            "run": self.metadata["id"], "host": self.hosts[index],
            "session": f"native-session-{index}", "source": f"tool-event-{index}", "plan": "Included usage",
            "usage": {"before": "limit verified", "after": "no overage", "no_extra_spend": True},
            "tool": {"server": "mythify", "name": "doctor", "arguments": dict(live_mcp.ARGS),
                     "response": {"isError": False, "content": [
                         {"type": "text", "text": json.dumps(self.doctor) + "\nexit_code: 0"}
                     ]}},
        }

    def write(self, index, receipt):
        (self.directory / f"{index + 1:02d}.json").write_text(json.dumps(receipt))

    def card(self):
        return (f"Version: {VERSION}\nStatus: ok\nSummary:\n"
                f"  Ok: {len(self.checks)}\n  Warn: 0\n  Error: 0\n  Skip: 0\nChecks:")

    def result(self):
        code, out = self.invoke("report")
        return code, json.loads(out)

    def test_report_uses_every_host_and_preserves_native_evidence_class(self):
        with patch.dict(os.environ, {"MYTHIFY_DIR": "/unrelated/project/.mythify"}):
            self.prepare()
            self.assertEqual(self.process.call_args.kwargs["env"]["MYTHIFY_DIR"], str(ROOT / ".mythify"))
            self.assertEqual(self.process.call_args.kwargs["cwd"], ROOT)
        for index, host in enumerate(self.hosts):
            receipt = self.receipt(index)
            if index == 1:
                del receipt["tool"]["response"]
                receipt["tool"]["card_excerpt"] = self.card()
            elif index == 2:
                del receipt["tool"]["response"]["isError"]
            self.write(index, receipt)
        code, results = self.result()
        self.assertEqual(code, 0)
        self.assertTrue(results["passed"])
        self.assertEqual(list(results["hosts"]), self.hosts)
        for index, host in enumerate(self.hosts):
            receipt = self.receipt(index)
            evidence = "observed native card" if index == 1 else "native response"
            self.assertEqual(results["hosts"][host], {
                "status": "pass", "evidence": evidence, "session": receipt["session"],
                "source": receipt["source"], "plan": receipt["plan"], "summary": self.doctor["summary"],
            })
        self.assertEqual(self.process.call_count, 2)
        self.assertEqual(self.process.call_args.args[0], live_mcp.DOCTOR)
        self.assertIn(self.metadata["id"], (self.directory / "prompt.txt").read_text())
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(live_mcp.report(self.directory, VERSION, self.hosts, as_json=False), 0)
        lines = [f"[OK] {host} | {row['evidence']} | Included usage" for host, row in results["hosts"].items()]
        lines.append(f"[OK] Mythify {VERSION} | {len(self.hosts)}/{len(self.hosts)} live MCP hosts passed")
        self.assertEqual(out.getvalue().splitlines(), lines)

    def test_report_keeps_other_hosts_when_one_receipt_is_blocked_or_missing(self):
        self.prepare()
        self.write(0, self.receipt(0))
        self.write(1, {"run": self.metadata["id"], "host": self.hosts[1], "blocked": "Included quota exhausted"})
        code, results = self.result()
        self.assertEqual(code, 1)
        self.assertEqual(results["hosts"][self.hosts[0]]["status"], "pass")
        self.assertEqual(results["hosts"][self.hosts[1]]["status"], "blocked")
        self.assertEqual(results["hosts"][self.hosts[2]]["status"], "missing")

    def test_report_rejects_the_same_session_on_two_hosts(self):
        self.prepare()
        first, second = self.receipt(0), self.receipt(1)
        second["session"] = first["session"]
        self.write(0, first)
        self.write(1, second)
        code, results = self.result()
        self.assertEqual(code, 1)
        for host in self.hosts[:2]:
            self.assertEqual(results["hosts"][host]["reason"], "session reused across hosts")

    def test_card_requires_correct_version_status_and_counts(self):
        self.prepare()
        receipt = self.receipt(0)
        del receipt["tool"]["response"]
        card = self.card()
        receipt["tool"]["card_excerpt"] = card
        result = live_mcp.validate_receipt(receipt, self.hosts[0], self.metadata, self.doctor["summary"], PROBE_FILE)
        self.assertEqual(result["evidence"], "observed native card")
        for excerpt in (None, card.replace(VERSION, "1.2.2"), card.replace("Status: ok", "Status: warn"),
                        card.replace(f"Ok: {len(self.checks)}", "Ok: 0"),
                        *(card.replace(f"{count}: 0", f"{count}: 1") for count in ("Warn", "Error", "Skip"))):
            with self.subTest(excerpt=excerpt), self.assertRaisesRegex(live_mcp.EvidenceError, "native card"):
                receipt["tool"]["card_excerpt"] = excerpt
                live_mcp.validate_receipt(receipt, self.hosts[0], self.metadata, self.doctor["summary"], PROBE_FILE)

    def test_receipt_rejects_stale_or_wrong_host_call_and_unconfirmed_spend(self):
        self.prepare()
        summary = self.doctor["summary"]
        for field, value, message in (
            ("run", "older-run", "different run"),
            ("host", self.hosts[1], "different host"),
            ("usage", {"before": "limit verified", "after": "overage", "no_extra_spend": False}, "no extra spend"),
            ("tool", {"server": "mythify", "name": "status"}, "native Mythify doctor"),
        ):
            with self.subTest(field=field), self.assertRaisesRegex(live_mcp.EvidenceError, message):
                receipt = dict(self.receipt(0), **{field: value})
                live_mcp.validate_receipt(receipt, self.hosts[0], self.metadata, summary, PROBE_FILE)
        receipt = self.receipt(0)
        receipt["tool"]["arguments"]["strict"] = 1
        with self.assertRaisesRegex(live_mcp.EvidenceError, "strict=true"):
            live_mcp.validate_receipt(receipt, self.hosts[0], self.metadata, summary, PROBE_FILE)

    def test_receipt_requires_source_usage_and_exact_arguments(self):
        self.prepare()
        for section, key in (("", "session"), ("", "source"), ("", "plan"),
                             ("usage", "before"), ("usage", "after")):
            receipt = self.receipt(0)
            fields = receipt[section] if section else receipt
            del fields[key]
            message = "before and after evidence" if section else "native session ID, tool evidence source and included plan"
            with self.subTest(key=key), self.assertRaisesRegex(live_mcp.EvidenceError, message):
                live_mcp.validate_receipt(
                    receipt, self.hosts[0], self.metadata, self.doctor["summary"], PROBE_FILE
                )
        without_probe = dict(live_mcp.ARGS)
        del without_probe["probe"]
        for args in (without_probe, dict(live_mcp.ARGS, verbose=True)):
            with self.subTest(args=args), self.assertRaisesRegex(live_mcp.EvidenceError, "strict=true"):
                receipt = self.receipt(0)
                receipt["tool"]["arguments"] = args
                live_mcp.validate_receipt(
                    receipt, self.hosts[0], self.metadata, self.doctor["summary"], PROBE_FILE
                )

    def test_report_keeps_invalid_json_and_empty_blocker_as_failed_rows(self):
        self.prepare()
        (self.directory / "01.json").write_text("{")
        self.write(1, {"run": self.metadata["id"], "host": self.hosts[1], "blocked": ""})
        code, results = self.result()
        self.assertEqual(code, 1)
        self.assertEqual(results["hosts"][self.hosts[0]], {"status": "failed", "reason": "01.json is not valid JSON"})
        self.assertEqual(results["hosts"][self.hosts[1]], {"status": "failed", "reason": "blocked receipt needs a reason"})

    def test_report_rejects_a_native_probe_of_a_different_runtime_file(self):
        self.prepare()
        self.checks[1]["subject"] = "/other/install/mythify/1.2.3/cli/scripts/mythify.py"
        self.write(0, self.receipt(0))
        self.checks[1]["subject"] = PROBE_FILE
        code, results = self.result()
        self.assertEqual(code, 1)
        self.assertEqual(results["hosts"][self.hosts[0]]["reason"], "native doctor probed a different runtime file")

    def test_report_rejects_standalone_baseline_drift(self):
        self.prepare()
        for drift in ("runtime file", "check count"):
            with self.subTest(drift=drift):
                if drift == "runtime file":
                    self.checks[1]["subject"] = "/other/install/mythify.py"
                else:
                    self.checks[1]["subject"] = PROBE_FILE
                    self.checks.append({"code": "launcher", "status": "ok"})
                    self.doctor["summary"]["ok"] += 1
                err = io.StringIO()
                with redirect_stderr(err):
                    self.assertEqual(self.invoke("report")[0], 1)
                self.assertIn("installed doctor check count or runtime file changed", err.getvalue())

    def test_raw_response_rejects_failed_probe_nonzero_exit_and_old_version(self):
        data = dict(self.doctor, checks=[*self.checks])
        data["checks"][1] = {"code": "mcp.probe", "status": "error"}
        for report, code, message in (
            (self.doctor, 2, "exit_code: 0"),
            (data, 0, "passing checks"),
            (dict(self.doctor, version="1.2.2"), 0, "did not return"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(live_mcp.EvidenceError, message):
                live_mcp.raw_doctor(f"{json.dumps(report)}\nexit_code: {code}", VERSION, self.hosts)
        with self.assertRaisesRegex(live_mcp.EvidenceError, "complete doctor report"):
            live_mcp.raw_doctor("{\nexit_code: 0", VERSION, self.hosts)

    def test_raw_response_rejects_explicit_mcp_error_even_with_successful_stdout(self):
        self.prepare()
        response = self.receipt(0)["tool"]["response"]
        response["isError"] = True
        with self.assertRaisesRegex(live_mcp.EvidenceError, "successful native MCP text response"):
            live_mcp.raw_doctor(response, VERSION, self.hosts)

    def test_preparation_rejects_bare_probe_and_missing_install_or_host(self):
        for excluded, message in (("mcp.probe", "one successful MCP probe"),
                                  ("install_manifest", "versioned installation"),
                                  (self.hosts[-1], "full host catalog")):
            checks = [row for row in self.checks if excluded not in row.values()]
            data = dict(self.doctor, checks=checks, summary=dict(self.doctor["summary"], ok=len(checks)))
            with self.subTest(missing=excluded), self.assertRaisesRegex(live_mcp.EvidenceError, message):
                live_mcp.validate_doctor(data, VERSION, self.hosts)
        del self.checks[1]["subject"]
        with self.assertRaisesRegex(live_mcp.EvidenceError, "one successful MCP probe"):
            live_mcp.validate_doctor(self.doctor, VERSION, self.hosts)

    def test_preparation_does_not_save_a_run_when_installed_cli_cannot_run(self):
        for process_result, message in (
            (subprocess.CompletedProcess(live_mcp.DOCTOR, 2, "", ""), f"MYTHIFY_DIR set to {ROOT / '.mythify'}"),
            (subprocess.CompletedProcess(live_mcp.DOCTOR, 0, "{", ""), "doctor did not return JSON"),
            (FileNotFoundError("local launcher missing"), "local launcher missing"),
            (subprocess.TimeoutExpired(live_mcp.DOCTOR, 30), "timed out"),
        ):
            with self.subTest(message=message):
                self.process.side_effect = [process_result]
                err = io.StringIO()
                with redirect_stderr(err):
                    self.assertEqual(self.invoke("prepare")[0], 1)
                self.assertIn(message, err.getvalue())
                self.assertFalse(self.directory.exists())

    def test_a_second_prepare_preserves_existing_run(self):
        self.prepare()
        with self.assertRaisesRegex(live_mcp.EvidenceError, "already exists"):
            live_mcp.prepare(self.directory, VERSION, self.hosts)
        self.assertEqual(json.loads((self.directory / "run.json").read_text()), self.metadata)
        self.assertEqual(self.process.call_count, 1)


if __name__ == "__main__":
    unittest.main()
