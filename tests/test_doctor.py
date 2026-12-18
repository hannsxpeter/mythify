"""Tests for doctor reporting, routing, and its optional MCP probe."""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import mythify  # noqa: E402
import mythify_doctor  # noqa: E402


class DoctorTests(unittest.TestCase):
    def invoke(self, *flags, runtime_status="ok"):
        runtime = types.ModuleType("mythify_doctor_runtime")
        hosts = types.ModuleType("mythify_doctor_hosts")
        context = object()

        def runtime_checks(version, add):
            self.assertEqual(version, mythify.VERSION)
            add("runtime.test", runtime_status, "/path/to/Mythify", "Runtime check.")
            return context

        def host_checks(received_context, add):
            self.assertIs(received_context, context)
            add("host.test", "skip", "/path/to/host\nsettings", "Config\x1b skipped.",
                "Review settings.", host="Test host\u202e")

        runtime.runtime_checks = runtime_checks
        hosts.host_checks = host_checks
        modules = {runtime.__name__: runtime, hosts.__name__: hosts}
        stdout = io.StringIO()
        with patch.dict(sys.modules, modules), redirect_stdout(stdout):
            with patch.object(mythify, "resolve_state_dir") as resolve:
                code = mythify.main(["doctor", *flags])
            resolve.assert_not_called()
        return code, stdout.getvalue()

    def test_json_report_and_exit_status(self):
        for status, flags, expected in (
            ("ok", (), 0),
            ("warn", (), 0),
            ("warn", ("--strict",), 2),
            ("error", (), 2),
        ):
            with self.subTest(status=status, flags=flags):
                with patch.object(mythify_doctor, "_probe") as probe:
                    code, out = self.invoke("--json", *flags, runtime_status=status)
                probe.assert_not_called()
                self.assertEqual(code, expected)
                report = json.loads(out)
                self.assertEqual(report["version"], mythify.VERSION)
                self.assertEqual(report["status"], status)
                self.assertEqual(report["summary"]["skip"], 2)
                self.assertEqual(report["summary"][status], 1)
                self.assertEqual(report["checks"][1], {
                    "code": "host.test", "status": "skip", "subject": r"/path/to/host\nsettings",
                    "message": r"Config\x1b skipped.", "remedy": "Review settings.",
                    "host": r"Test host\u202e",
                })
                self.assertEqual(report["checks"][2]["status"], "skip")

    def test_human_report_includes_group_path_and_remedy(self):
        code, out = self.invoke(runtime_status="warn")
        self.assertEqual(code, 0)
        self.assertIn("[WARN]", out)
        self.assertIn(r"Test host\u202e", out)
        self.assertIn(r"/path/to/host\nsettings", out)
        self.assertIn("Review settings.", out)
        self.assertNotIn("\x1b", out)
        self.assertLess(out.index("Runtime check."), out.index("Config"))

    def test_repeated_successes_and_advice_are_grouped_only_for_humans(self):
        versions = [f"/releases/7.0.{index}" for index in range(61)]
        remedy = "Review unused versions."

        def diagnose(_version, add):
            for path in versions:
                add("older_install", "warn", path, "Older installation found.", remedy)
            for index in range(16):
                add("skill_shared", "ok", f"/skills/{index}", "Skill uses a shared directory.")
            add("host_present", "ok", "Present host", "Host was detected.", host="Present host")
            add("mcp_unconfigured", "skip", "Present host", "No optional MCP entry was found.", host="Present host")
            add("host_absent", "skip", "Absent host", "Host was not detected.", host="Absent host")
            add("mcp_invalid", "error", "/broken.json", "MCP entry is invalid.", "Check the settings.", host="Broken host")

        with patch.object(mythify_doctor, "_diagnose", diagnose):
            human, structured = io.StringIO(), io.StringIO()
            with redirect_stdout(human):
                self.assertEqual(mythify.main(["doctor"]), 2)
            with redirect_stdout(structured):
                self.assertEqual(mythify.main(["doctor", "--json"]), 2)

        out = human.getvalue()
        self.assertEqual(out.count(remedy), 1)
        self.assertEqual(out.count("Skill uses a shared directory."), 1)
        self.assertIn("[OK] 16 checks | Skill uses a shared directory.", out)
        self.assertIn("[ERROR] Broken host | /broken.json | MCP entry is invalid.\n  Check the settings.", out)
        self.assertIn("[SKIP] Present host | No optional MCP entry was found.", out)
        self.assertIn("[SKIP] Absent host | Host was not detected.", out)
        self.assertEqual(out.count("Present host"), 1)
        self.assertEqual(out.count("Absent host"), 1)
        self.assertIn("[SKIP] MCP probe | MCP server probe is opt-in. Use mythify doctor --probe", out)
        for path in versions:
            self.assertIn(f"[WARN] {path} |", out)

        report = json.loads(structured.getvalue())
        self.assertEqual(report["summary"], {"ok": 17, "warn": 61, "error": 1, "skip": 3})
        self.assertEqual(sum(check["remedy"] == remedy for check in report["checks"]), 61)
        self.assertEqual(sum(check["code"] == "skill_shared" for check in report["checks"]), 16)

    def test_bad_flags_exit_with_usage_code(self):
        for flag in ("--typo", "--stric", "--uninstall"):
            with self.subTest(flag=flag), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    mythify.main(["doctor", flag])
            self.assertEqual(caught.exception.code, 64)

    @unittest.skipUnless(os.name == "posix" and shutil.which("node"), "Requires Node on a POSIX host")  # check-tests: allow npm wrapper requires Node
    def test_npm_launcher_routes_doctor_help_and_rejects_installer_flags(self):
        node = shutil.which("node")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            tool_bin = root / "bin"
            project = root / "project"
            tool_bin.mkdir()
            project.mkdir()
            (tool_bin / "python3").symlink_to(sys.executable)
            cases = [
                ("--help", 0, "mythify.py doctor"),
                ("--install", 64, "unrecognized arguments: --install"),
                ("--uninstall", 64, "unrecognized arguments: --uninstall"),
            ]
            for flag, expected, output in cases:
                with self.subTest(flag=flag):
                    result = subprocess.run(
                        [node, str(ROOT / "bin" / "mythify.js"), "doctor", flag],
                        cwd=project, env={"HOME": str(root), "PATH": str(tool_bin)},
                        capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, expected, result.stderr)
                    self.assertIn(output, result.stdout + result.stderr)
                    self.assertEqual(list(project.iterdir()), [])

    @unittest.skipUnless(os.name == "posix" and shutil.which("node"), "Requires Node on a POSIX host")  # check-tests: allow npm wrapper requires Node
    def test_npm_doctor_filters_only_the_generated_path_prefix(self):
        node = shutil.which("node")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            project = root / "project"
            project.mkdir()
            cache = root / "npm-cache" / "_npx"
            modules = cache / "0123456789abcdef" / "node_modules"
            package = modules / "@hxp-tools" / "mythify"
            (package / "bin").mkdir(parents=True)
            (package / "scripts").mkdir()
            entry = package / "bin" / "mythify.js"
            shutil.copyfile(ROOT / "bin" / "mythify.js", entry)
            shutil.copyfile(ROOT / "package.json", package / "package.json")
            (package / "scripts" / "mythify.py").write_text(
                "import json, os\nprint(json.dumps(os.environ['PATH'].split(os.pathsep)))\n", encoding="utf-8",
            )

            npx_bin = modules / ".bin"
            global_bin = root / "global" / "bin"
            other_npx_bin = cache / "fedcba9876543210" / "node_modules" / ".bin"
            python_bin = root / "python-bin"
            parent_bin = root / "node_modules" / ".bin"
            for directory in (npx_bin, global_bin, other_npx_bin, python_bin, parent_bin):
                directory.mkdir(parents=True)
            (npx_bin / "mythify").symlink_to(entry)
            (global_bin / "mythify").symlink_to(entry)
            (parent_bin / "mythify").symlink_to(entry)
            (other_npx_bin / "mythify").write_text("other executable\n", encoding="utf-8")
            (other_npx_bin / "mythify").chmod(0o755)
            (python_bin / "python3").symlink_to(sys.executable)

            npm = root / "npm"
            npm_exec = npm / "bin" / "npm-cli.js"
            node_gyp = npm / "node_modules" / "@npmcli" / "run-script" / "lib" / "node-gyp-bin"
            caller = [str(global_bin), str(other_npx_bin), str(parent_bin), str(npx_bin), str(python_bin)]
            ancestors = [str(directory / "node_modules" / ".bin") for directory in (project, *project.parents)]
            generated = [str(npx_bin), *ancestors, str(node_gyp), *caller]
            legacy = [*ancestors, str(node_gyp), str(npx_bin), *caller]
            nonadjacent = [*ancestors, str(node_gyp), *caller]
            incomplete = [str(npx_bin), *ancestors, str(root / "unrelated-bin"), *caller]
            cases = (
                ("npm exec", npx_bin / "mythify", "doctor", generated, caller),
                ("legacy npm exec", npx_bin / "mythify", "doctor", legacy, caller),
                ("later launcher", npx_bin / "mythify", "doctor", nonadjacent, nonadjacent),
                ("unknown prefix", npx_bin / "mythify", "doctor", incomplete, incomplete[1:]),
                ("other command", npx_bin / "mythify", "status", generated, generated),
                ("global link", global_bin / "mythify", "doctor", generated, generated),
                ("direct entry", entry, "doctor", generated, generated),
            )
            for label, launcher, command, path_entries, expected in cases:
                with self.subTest(label=label):
                    result = subprocess.run(
                        [node, str(launcher), command], cwd=project,
                        env={"HOME": str(root), "PATH": os.pathsep.join(path_entries), "npm_execpath": str(npm_exec)},
                        capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout), expected)

    def test_probe_executes_the_current_release(self):
        code, out = self.invoke("--json", "--probe")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["checks"][-1]["status"], "ok")

    def test_probe_detects_missing_result_type_in_stateless_responses(self):
        run = subprocess.run
        for method in ("server/discover", "tools/list", "tools/call"):
            with self.subTest(method=method):
                probed = []

                def run_incomplete(argv, **kwargs):
                    requests = [json.loads(line) for line in kwargs["input"].splitlines()]
                    process = run(argv, **kwargs)
                    self.assertEqual(process.returncode, 0)
                    if requests[0]["method"] != "server/discover":
                        return process
                    self.assertNotIn("initialize", {request["method"] for request in requests})
                    probed.append(method)
                    request_id, = (request["id"] for request in requests if request["method"] == method)
                    replies = [json.loads(line) for line in process.stdout.splitlines()]
                    for reply in replies:
                        if reply["id"] == request_id:
                            del reply["result"]["resultType"]
                    process.stdout = "\n".join(json.dumps(reply) for reply in replies)
                    return process

                with patch.object(mythify_doctor.subprocess, "run", side_effect=run_incomplete):
                    code, out = self.invoke("--json", "--probe")
                self.assertEqual(probed, [method])
                self.assertEqual(code, 2, out)
                check = json.loads(out)["checks"][-1]
                self.assertEqual((check["code"], check["status"]), ("mcp.probe", "error"))
                self.assertIn(method, check["message"])
                self.assertIn("resultType", check["message"])

    def test_probe_rejects_invalid_stateless_metadata(self):
        state = Path("/known/project/.mythify")
        server_info = {"name": "mythify-mcp", "version": mythify.VERSION}
        complete = {"resultType": "complete", "_meta": {"io.modelcontextprotocol/serverInfo": server_info}}
        cache = {"ttlMs": 0, "cacheScope": "private"}
        foreign_meta = {"io.modelcontextprotocol/serverInfo": {**server_info, "name": "foreign"}}
        replies = [
            {**complete, **cache, "supportedVersions": ["2026-07-28"], "capabilities": {"tools": {}}},
            {**complete, **cache, "tools": [{"name": "doctor"}, {"name": "status"}]},
            {**complete, "isError": False, "content": [
                {"type": "text", "text": json.dumps({"state_dir": str(state)}) + "\nexit_code: 0"},
            ]},
        ]

        def validate(results):
            stdout = "\n".join(json.dumps({"id": index, "jsonrpc": "2.0", "result": reply})
                               for index, reply in enumerate(results, 1))
            return mythify_doctor._probe_result(stdout, mythify.VERSION, state, stateless=True)

        self.assertIsNone(validate(replies))
        for index, field, value, message in (
            (0, "ttlMs", True, "server/discover did not report valid cache metadata"),
            (1, "ttlMs", -1, "tools/list did not report valid cache metadata"),
            (1, "ttlMs", float("nan"), "tools/list did not report valid cache metadata"),
            (1, "cacheScope", "shared", "tools/list did not report valid cache metadata"),
            (2, "_meta", foreign_meta, "tools/call identified a different release"),
            (0, "supportedVersions", ["2025-11-25"], "did not advertise the requested stateless protocol"),
            (0, "capabilities", {"tools": False}, "did not advertise tool support"),
        ):
            with self.subTest(field=field, value=value):
                invalid = replies[:]
                invalid[index] = {**invalid[index], field: value}
                self.assertIn(message, validate(invalid))
        self.assertIn("invalid diagnostic response", validate([replies[0], [], replies[2]]))

    def test_probe_shares_one_timeout_between_lifecycles(self):
        run = subprocess.run
        budgets = []

        def run_with_budget(argv, **kwargs):
            budgets.append(kwargs["timeout"])
            if len(budgets) == 2:
                raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
            return run(argv, **kwargs)

        with patch.object(mythify_doctor, "time") as clock, patch.object(
            mythify_doctor.subprocess, "run", side_effect=run_with_budget
        ):
            clock.monotonic.side_effect = [100, 101, 100 + mythify_doctor.PROBE_TIMEOUT]
            code, out = self.invoke("--json", "--probe")
        self.assertEqual(budgets, [mythify_doctor.PROBE_TIMEOUT - 1, 0])
        self.assertEqual(code, 2, out)
        check = json.loads(out)["checks"][-1]
        self.assertEqual((check["code"], check["status"]), ("mcp.probe", "error"))
        self.assertEqual(check["message"], "The MCP probe timed out.")

    def test_probe_isolates_subprocess_and_reports_failure_without_its_output(self):
        def fail_probe(argv, **kwargs):
            self.assertEqual(argv, [sys.executable, "-IB", "-S", str(mythify_doctor.CLI_PATH), "mcp"])
            cwd = kwargs["cwd"]
            env = kwargs["env"]
            self.assertEqual(list(cwd.iterdir()), [])
            self.assertEqual(env["PATH"], str(cwd))
            self.assertEqual(env["HOME"], str(cwd.parent))
            state = cwd.parent / "project" / ".mythify"
            self.assertTrue(state.is_dir())
            self.assertEqual(env["MYTHIFY_DIR"], str(state))
            self.assertNotIn("PYTHONPATH", env)
            self.assertNotIn("SECRET_API_TOKEN", env)
            return subprocess.CompletedProcess(argv, 1, "stdout-secret", "stderr-secret")

        with patch.dict("os.environ", {"PYTHONPATH": "/untrusted", "SECRET_API_TOKEN": "123"}):
            with patch.object(mythify_doctor.subprocess, "run", side_effect=fail_probe):
                code, out = self.invoke("--json", "--probe")
        self.assertEqual(code, 2)
        check = json.loads(out)["checks"][-1]
        self.assertEqual(check["status"], "error")
        self.assertNotIn("secret", out)

    def test_probe_rejects_foreign_server_tools_or_workspace(self):
        state = Path("/known/project/.mythify")
        hello = {"serverInfo": {"name": "mythify-mcp", "version": mythify.VERSION},
                 "protocolVersion": "2025-11-25"}
        tools = {"tools": [{"name": "doctor"}, {"name": "status"}]}
        call = {"content": [{"type": "text", "text": json.dumps({"state_dir": str(state)}) + "\nexit_code: 0"}],
                "isError": False}

        def validate(hello, tools, call):
            stdout = "\n".join(json.dumps({"id": index, "jsonrpc": "2.0", "result": value})
                               for index, value in enumerate((hello, tools, call), 1))
            return mythify_doctor._probe_result(stdout, mythify.VERSION, state)

        self.assertIsNone(validate(hello, tools, call))
        self.assertIn("different release", validate({**hello, "serverInfo": {}}, tools, call))
        self.assertIn("missing doctor", validate(hello, {"tools": []}, call))
        self.assertIn("did not succeed", validate(hello, tools, {**call, "isError": True}))
        self.assertIn("different workspace", validate(hello, tools, {
            **call, "content": [{"type": "text", "text": '{"state_dir":"/foreign"}\nexit_code: 0'}],
        }))


if __name__ == "__main__":
    unittest.main()
