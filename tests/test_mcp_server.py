"""Tests for the zero-dependency Python MCP stdio server (mythify mcp).

Stdlib only. Each test spawns `python3 scripts/mythify.py mcp` and talks
newline-delimited JSON-RPC 2.0 to it, so the transport, the generated tool
schemas, and the evidence gates are exercised through the real CLI.
"""

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import subprocess_env  # noqa: E402,F401  (faster subprocesses, same behavior)
import warm_cli  # noqa: E402  (runs the CLI forked from a warm interpreter)

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI = REPO_ROOT / "scripts" / "mythify.py"
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import lint  # noqa: E402
import mythify_mcp  # noqa: E402

RESPONSE_TIMEOUT_SECONDS = 60
JSON_TYPES = {"string", "integer", "number", "boolean", "array", "object"}
CUT_COMMAND_TOOLS = (
    "classify",
    "dashboard",
    "harness",
    "background",
    "progress",
    "readiness",
    "timeline",
    "phase",
    "research_start",
    "design_create",
    "workspace_show",
    "artifact_probe",
    "trace_analyze",
    "eval_scan",
    "review_create",
    "prompt_research",
    "prompt_analysis",
    "mcp",
    "product_create",
    "product_outcome",
    "product_non_goal",
    "product_bet",
    "product_risk",
    "product_check",
    "product_approve",
    "product_decide",
    "product_promote",
    "product_measure",
    "product_show",
    "product_list",
    "prompt_product",
)


def shell_py(code):
    return "{0} -c {1}".format(json.dumps(sys.executable), json.dumps(code))


class McpClient:
    """Minimal newline-delimited JSON-RPC 2.0 client for the stdio server."""

    def __init__(self, cwd, env):
        self.process = subprocess.Popen(
            [sys.executable, str(CLI), "mcp"],
            cwd=str(cwd),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self.next_id = 1
        self.messages = queue.Queue()
        self.stashed = []
        self.stderr_lines = []
        self.bad_lines = []
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()

    def _read_stdout(self):
        for line in self.process.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                self.messages.put(json.loads(line))
            except ValueError:
                self.bad_lines.append(line)

    def _read_stderr(self):
        for line in self.process.stderr:
            self.stderr_lines.append(line.rstrip("\n"))

    def send_raw(self, text):
        self.process.stdin.write(text + "\n")
        self.process.stdin.flush()

    def send(self, message):
        self.send_raw(json.dumps(message))

    def notify(self, method, params=None):
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self.send(message)

    def start_request(self, method, params=None):
        request_id = self.next_id
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            message["params"] = params
        self.send(message)
        return request_id

    def request(self, method, params=None):
        """Send a request and return the whole response message."""
        return self.wait_for(self.start_request(method, params))

    def wait_for(self, request_id, timeout=RESPONSE_TIMEOUT_SECONDS):
        for index, message in enumerate(self.stashed):
            if message.get("id") == request_id:
                return self.stashed.pop(index)
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError(
                    "No JSON-RPC response for id {0!r} within {1}s. Server stderr:\n{2}".format(
                        request_id, timeout, "\n".join(self.stderr_lines)
                    )
                )
            try:
                message = self.messages.get(timeout=remaining)
            except queue.Empty:
                continue
            if message.get("id") == request_id:
                return message
            self.stashed.append(message)

    def drain(self, wait=0.3):
        """Return every message that arrives within WAIT seconds."""
        found = list(self.stashed)
        self.stashed = []
        deadline = time.monotonic() + wait
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return found
            try:
                found.append(self.messages.get(timeout=remaining))
            except queue.Empty:
                return found

    def call(self, name, arguments=None, meta=None):
        params = {"name": name, "arguments": arguments if arguments is not None else {}}
        if meta is not None:
            params["_meta"] = meta
        message = self.request("tools/call", params)
        if "error" in message:
            raise AssertionError("tools/call {0} failed: {1}".format(name, message["error"]))
        return message["result"]

    def close(self):
        try:
            self.process.stdin.close()
        except OSError:
            pass
        try:
            self.process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=10)
        for stream in (self.process.stdout, self.process.stderr):
            try:
                stream.close()
            except OSError:
                pass


def result_text(result):
    blocks = result["content"]
    assert len(blocks) == 1 and blocks[0]["type"] == "text", blocks
    return blocks[0]["text"]


def exit_code(result):
    match = re.search(r"^exit_code: (-?\d+)$", result_text(result), re.MULTILINE)
    assert match, result_text(result)
    return int(match.group(1))


class McpServerCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="mythify-mcp-test-")
        base = Path(self._tmp.name).resolve()
        self.project = base / "project"
        self.home = base / "home"
        self.elsewhere = base / "elsewhere"
        for path in (self.project, self.home, self.elsewhere):
            path.mkdir()
        self.addCleanup(self._tmp.cleanup)

    def env(self, **extra):
        env = dict(os.environ)
        env.pop("MYTHIFY_DIR", None)
        env.pop("MYTHIFY_MCP_CALL_TIMEOUT", None)
        env.pop("MYTHIFY_REQUIRE_VERIFIED_STEP", None)
        env["HOME"] = str(self.home)
        env.update(extra)
        return env

    def start(self, cwd=None, **env_extra):
        client = McpClient(cwd or self.project, self.env(**env_extra))
        self.addCleanup(client.close)
        return client

    def initialize(self, client, version="2025-11-25"):
        message = client.request(
            "initialize",
            {
                "protocolVersion": version,
                "capabilities": {},
                "clientInfo": {"name": "mythify-mcp-test", "version": "1.0.0"},
            },
        )
        client.notify("notifications/initialized")
        return message

    def init_project(self):
        result = warm_cli.run(["init"], cwd=str(self.project), env=self.env(), timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.project / ".mythify"


class TestHandshake(McpServerCase):
    def test_classic_initialize_echoes_supported_version(self):
        client = self.start()
        message = self.initialize(client, "2025-06-18")
        result = message["result"]
        self.assertEqual(result["protocolVersion"], "2025-06-18")
        self.assertEqual(result["capabilities"], {"tools": {}})
        self.assertEqual(result["serverInfo"]["name"], "mythify-mcp")
        self.assertRegex(result["serverInfo"]["version"], r"^\d+\.\d+\.\d+$")
        self.assertIn("verify_run", result["instructions"])
        self.assertIn("map_resolve", result["instructions"])
        self.assertNotIn("product", result["instructions"])
        self.assertNotIn("_meta", result)
        self.assertNotIn("resultType", result)
        listed = client.request("tools/list")["result"]
        self.assertNotIn("resultType", listed)
        self.assertNotIn("ttlMs", listed)
        self.assertNotIn("cacheScope", listed)
        self.assertNotIn("resultType", client.call("status", {"json": True, "recent": 0}))
        legacy_meta = {"io.modelcontextprotocol/protocolVersion": "2025-06-18"}
        listed_with_meta = client.request("tools/list", {"_meta": legacy_meta})["result"]
        self.assertEqual(listed_with_meta.pop("_meta"), {
            "io.modelcontextprotocol/serverInfo": result["serverInfo"],
        })
        self.assertEqual(listed_with_meta, listed)
        rejected = client.call("status", {"json": "invalid"})
        self.assertEqual(rejected, {
            "isError": True,
            "content": [{"type": "text", "text": "[FAIL] Argument 'json' must be a boolean."}],
        })

    def test_initialize_falls_back_for_unsupported_version(self):
        client = self.start()
        message = self.initialize(client, "1999-01-01")
        self.assertEqual(message["result"]["protocolVersion"], "2025-11-25")

    def test_server_discover_and_stateless_requests(self):
        client = self.start()
        meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}
        discovered = client.request("server/discover", {"_meta": meta})["result"]
        self.assertEqual(discovered["resultType"], "complete")
        self.assertEqual(discovered["ttlMs"], 0)
        self.assertEqual(discovered["cacheScope"], "private")
        self.assertEqual(
            discovered["supportedVersions"],
            ["2026-07-28", "2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"],
        )
        self.assertEqual(discovered["capabilities"], {"tools": {}})
        self.assertTrue(discovered["instructions"])
        server_info = discovered["_meta"]["io.modelcontextprotocol/serverInfo"]
        self.assertEqual(server_info["name"], "mythify-mcp")
        self.assertEqual(client.request("server/discover")["result"], discovered)

        listed = client.request("tools/list", {"_meta": meta})["result"]
        self.assertEqual(listed["resultType"], "complete")
        self.assertEqual(listed["ttlMs"], 0)
        self.assertEqual(listed["cacheScope"], "private")
        self.assertIn("verify_run", [tool["name"] for tool in listed["tools"]])
        self.assertEqual(listed["_meta"]["io.modelcontextprotocol/serverInfo"], server_info)

        called = client.call("route", {"task": "fix the parser", "json": True}, meta=meta)
        self.assertFalse(called["isError"], result_text(called))
        self.assertEqual(called["resultType"], "complete")
        self.assertNotIn("ttlMs", called)
        self.assertEqual(called["_meta"]["io.modelcontextprotocol/serverInfo"], server_info)
        rejected = client.call("status", {"json": "invalid"}, meta=meta)
        self.assertTrue(rejected["isError"])
        self.assertEqual(rejected["resultType"], "complete")
        self.assertEqual(result_text(rejected), "[FAIL] Argument 'json' must be a boolean.")
        self.assertEqual(client.request("ping", {"_meta": meta})["result"]["resultType"], "complete")

    def test_ping_and_notifications(self):
        client = self.start()
        client.notify("notifications/initialized")
        client.notify("notifications/cancelled", {"requestId": 999, "reason": "test"})
        client.notify("some/unknown_notification", {})
        pong = client.request("ping")
        self.assertEqual(pong["result"], {})
        self.assertEqual(client.drain(), [])

    def test_malformed_and_invalid_messages(self):
        client = self.start()
        client.send_raw("{not json")
        parsed = client.messages.get(timeout=RESPONSE_TIMEOUT_SECONDS)
        self.assertIsNone(parsed["id"])
        self.assertEqual(parsed["error"]["code"], -32700)

        client.send({"jsonrpc": "2.0", "id": 41})
        invalid = client.wait_for(41)
        self.assertEqual(invalid["error"]["code"], -32600)

        client.send({"jsonrpc": "1.0", "id": 42, "method": "ping"})
        self.assertEqual(client.wait_for(42)["error"]["code"], -32600)

        client.send_raw("[]")
        batch = client.messages.get(timeout=RESPONSE_TIMEOUT_SECONDS)
        self.assertEqual(batch["error"]["code"], -32600)

        unknown = client.request("resources/list")
        self.assertEqual(unknown["error"]["code"], -32601)

        bad_params = client.request("tools/call", ["status"])
        self.assertEqual(bad_params["error"]["code"], -32602)
        self.assertEqual(client.bad_lines, [])


class TestToolList(McpServerCase):
    def check_property(self, prop, where):
        self.assertIsInstance(prop, dict, where)
        if "description" in prop:
            self.assertIsInstance(prop["description"], str, where)
        kind = prop.get("type")
        if "enum" in prop:
            self.assertIsInstance(prop["enum"], list, where)
            self.assertTrue(prop["enum"], where)
        else:
            self.assertIn(kind, JSON_TYPES, where)
        if kind == "array":
            self.check_property(prop["items"], where + ".items")
        if kind is not None and "enum" in prop:
            for value in prop["enum"]:
                self.assertTrue(self.matches_type(value, kind), (where, value))
        if "default" in prop and kind is not None:
            self.assertTrue(self.matches_type(prop["default"], kind), (where, prop["default"]))

    @staticmethod
    def matches_type(value, kind):
        if kind == "string":
            return isinstance(value, str)
        if kind == "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        if kind == "number":
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        if kind == "boolean":
            return isinstance(value, bool)
        if kind == "array":
            return isinstance(value, list)
        return isinstance(value, dict)

    def test_tools_list_is_allowlist_plus_escape_hatch_with_valid_schemas(self):
        client = self.start()
        self.initialize(client)
        tools = client.request("tools/list")["result"]["tools"]
        names = [tool["name"] for tool in tools]
        expected = [mythify_mcp.tool_name(path) for path in mythify_mcp.TOOL_ALLOWLIST]
        self.assertEqual(names, expected + ["mythify"])
        self.assertEqual(len(names), len(set(names)))
        for cut in CUT_COMMAND_TOOLS:
            self.assertNotIn(cut, names)
        self.assertEqual([name for name in names if name.startswith("product")], [])
        hatch = next(tool for tool in tools if tool["name"] == "mythify")
        self.assertNotIn("product", hatch["description"])
        # Tools of the removed routing layer, such as the host model switch.
        self.assertEqual(lint.removed_identifier_keys(names), [])
        for tool in tools:
            name = tool["name"]
            self.assertRegex(name, r"^[a-z][a-z0-9_]*$")
            self.assertTrue(tool["description"].strip(), name)
            schema = tool["inputSchema"]
            self.assertEqual(schema["type"], "object", name)
            self.assertIs(schema["additionalProperties"], False, name)
            self.assertIsInstance(schema["properties"], dict, name)
            for key, prop in schema["properties"].items():
                self.assertRegex(key, r"^[a-z][a-z0-9_]*$", name)
                self.check_property(prop, "{0}.{1}".format(name, key))
            if "required" in schema:
                self.assertTrue(schema["required"], name)
                for key in schema["required"]:
                    self.assertIn(key, schema["properties"], name)
            json.dumps(tool)

        by_name = {tool["name"]: tool["inputSchema"] for tool in tools}
        step = by_name["step"]
        self.assertEqual(step["required"], ["id", "status"])
        self.assertEqual(step["properties"]["result"]["type"], "string")
        verify = by_name["verify_run"]
        self.assertEqual(verify["required"], ["command"])
        self.assertEqual(verify["properties"]["timeout"]["type"], "number")
        self.assertEqual(verify["properties"]["parent"]["type"], "array")
        self.assertEqual(verify["properties"]["output"]["enum"], ["compact", "full"])
        # Commands reached through the escape hatch still generate valid
        # schemas, so promoting one to a typed tool is a one-line change.
        import mythify
        import mythify_parser

        parser = mythify_parser.build_parser(vars(mythify))
        extra = {}
        for path in (("review", "blast-radius"), ("memory", "clear"), ("protocol", "check")):
            tool, _spec = mythify_mcp.build_tool(parser, path)
            extra[tool["name"]] = tool["inputSchema"]
        blast = extra["review_blast_radius"]
        self.assertEqual(blast["properties"]["proof_depth"]["enum"], [1, 2, 3])
        self.assertEqual(blast["properties"]["proof_depth"]["type"], "integer")
        self.assertEqual(extra["memory_clear"]["properties"]["all"]["type"], "boolean")
        self.assertEqual(extra["protocol_check"]["properties"]["paths"]["type"], "array")
        self.assertNotIn("required", extra["protocol_check"])
        self.assertEqual(by_name["mythify"]["required"], ["args"])
        # Model-agnostic: route takes only the task and --json, and outcome
        # start has no visibility knob.
        self.assertEqual(sorted(by_name["route"]["properties"]), ["json", "task"])
        self.assertNotIn("visibility", by_name["outcome_start"]["properties"])
        doctor = by_name["doctor"]
        self.assertNotIn("required", doctor)
        self.assertEqual(
            {key: prop["type"] for key, prop in doctor["properties"].items()},
            {"json": "boolean", "probe": "boolean", "strict": "boolean"},
        )


class TestSchemaGeneration(unittest.TestCase):
    """Generator coverage for argparse shapes the current CLI does not use."""

    def build(self):
        import argparse

        parser = argparse.ArgumentParser(prog="mythify.py")
        sub = parser.add_subparsers(dest="command")
        leaf = sub.add_parser("demo", help="Demo command.")
        leaf.add_argument("first")
        leaf.add_argument("rest", nargs="+", type=int)
        leaf.add_argument("--quiet", action="store_false", help="Disable output.")
        leaf.add_argument("--level", type=int, choices=(1, 2), default=1)
        leaf.add_argument("--ratio", type=float)
        leaf.add_argument("--tag", action="append")
        leaf.add_argument("--verbose", "-v", action="count")
        group = leaf.add_mutually_exclusive_group()
        group.add_argument("--fast", action="store_true")
        group.add_argument("--slow", action="store_true")
        tool, spec = mythify_mcp.build_tool(parser, ("demo",))
        return parser, tool, spec

    def test_schema_covers_argparse_shapes(self):
        _parser, tool, _spec = self.build()
        props = tool["inputSchema"]["properties"]
        self.assertEqual(tool["inputSchema"]["required"], ["first", "rest"])
        self.assertEqual(props["rest"], {"type": "array", "items": {"type": "integer"}})
        self.assertEqual(props["quiet"]["type"], "boolean")
        self.assertIs(props["quiet"]["default"], True)
        self.assertEqual(props["level"]["enum"], [1, 2])
        self.assertEqual(props["level"]["default"], 1)
        self.assertEqual(props["ratio"]["type"], "number")
        self.assertEqual(props["tag"]["type"], "array")
        self.assertEqual(props["verbose"]["type"], "integer")
        self.assertIn("Mutually exclusive arguments: fast, slow.", tool["description"])

    def test_argv_round_trips_through_argparse(self):
        parser, _tool, spec = self.build()
        argv = mythify_mcp.build_argv(
            spec,
            {
                "first": "-dash",
                "rest": [3, 4],
                "quiet": False,
                "level": 2,
                "ratio": 0.5,
                "tag": ["a", "-b"],
                "verbose": 2,
                "fast": True,
            },
        )
        parsed = parser.parse_args(argv)
        self.assertEqual(parsed.first, "-dash")
        self.assertEqual(parsed.rest, [3, 4])
        self.assertIs(parsed.quiet, False)
        self.assertEqual(parsed.level, 2)
        self.assertEqual(parsed.ratio, 0.5)
        self.assertEqual(parsed.tag, ["a", "-b"])
        self.assertEqual(parsed.verbose, 2)
        self.assertIs(parsed.fast, True)

    def test_unknown_and_missing_keys_are_rejected(self):
        _parser, _tool, spec = self.build()
        with self.assertRaisesRegex(mythify_mcp.ToolInputError, "'bogus'"):
            mythify_mcp.build_argv(spec, {"first": "x", "rest": [1], "bogus": 1})
        with self.assertRaisesRegex(mythify_mcp.ToolInputError, "'rest'"):
            mythify_mcp.build_argv(spec, {"first": "x"})
        with self.assertRaisesRegex(mythify_mcp.ToolInputError, "boolean"):
            mythify_mcp.build_argv(spec, {"first": "x", "rest": [1], "quiet": "no"})


class TestToolCalls(McpServerCase):
    def test_doctor_returns_a_local_diagnostic_verdict_without_initializing(self):
        client = self.start(
            XDG_DATA_HOME=str(self.home / "data"), XDG_CONFIG_HOME=str(self.home / "config"),
            CODEX_HOME=str(self.home / "host-a"), CLAUDE_CONFIG_DIR=str(self.home / "host-b"),
            APPDATA=str(self.home / "appdata"),
        )
        result = client.call("doctor", {"json": True, "strict": True, "probe": True})
        self.assertFalse(result["isError"], result_text(result))
        self.assertEqual(exit_code(result), 2)
        report = json.loads(result_text(result).rsplit("\n", 1)[0])
        checks = {(check["code"], check["status"]) for check in report["checks"]}
        self.assertIn(("install_missing", "warn"), checks)
        self.assertIn(("mcp.probe", "ok"), checks)
        self.assertFalse((self.project / ".mythify").exists())

    def test_import_recovery_and_quiet_updates_through_typed_tools(self):
        client = self.start()
        self.initialize(client)

        def call(name, code=0, **kwargs):
            result = client.call(name, kwargs)
            self.assertEqual(exit_code(result), code, result_text(result))
            return result_text(result)

        call("init")
        file = self.project / ".godaudits" / "AUDIT.mdx"
        file.parent.mkdir()
        file.write_text("---\nname: demo\naudit_version: 2\n---\n## Remediation plan\n"
                        "- [x] GA-101 [W1.1] Check marker\n  - Acceptance: exists\n"
                        "  - Verify: `test -s old`\n")
        (self.project / "old").write_text("present")
        call("plan_import", source="godaudits")
        call("step", id="1", status="in_progress")
        call("plan_verify", id="1")
        args = {"delta": True, "cursor": "chat", "json": True}
        self.assertIn('"baseline"', call("prompt_next", **args))
        self.assertIn('"unchanged"', call("prompt_next", **args))
        file.write_text(file.read_text().replace("-s old", "-s new"))
        source = file.read_bytes()
        self.assertIn("GA-101", call("attention", json=True))
        self.assertIn("--refresh", call("prompt_next", **args))
        self.assertIn('"unchanged"', call("prompt_next", **args))
        call("verify_gate", code=2, json=True)
        refused = client.call("plan_verify", {"id": "1"})
        self.assertNotEqual(exit_code(refused), 0, result_text(refused))
        call("plan_import", refresh=True)
        call("verify_gate", code=2, json=True)
        self.assertFalse((self.project / "new").exists())
        (self.project / "new").write_text("present")
        call("plan_verify", id="1")
        call("verify_gate", json=True)
        call("step", id="1", status="completed", result="Checked current marker")
        self.assertEqual(file.read_bytes(), source)

        call("campaign_start", goal="Keep marker current", plan="demo-godaudits", ordered=True)
        file.write_text(file.read_text().replace("Acceptance: exists", "Acceptance: current"))
        self.assertIn('"ask_human"', call("attention", json=True))
        call("plan_import", code=1, refresh=True, step=1)
        call("plan_import", refresh=True, step=1, human_input="Reopen the marker task for review")
        call("campaign_advance", code=1, result="Old marker")
        call("plan_verify", id="1")
        call("campaign_advance", result="Verified current marker")

    def test_ordered_scope_flags_and_advance_through_typed_tools(self):
        git_env = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                   "XDG_CONFIG_HOME": str(self.home)}
        client = self.start(**git_env)
        self.initialize(client)
        tools = client.request("tools/list")["result"]["tools"]
        start = next(tool for tool in tools if tool["name"] == "campaign_start")
        props = start["inputSchema"]["properties"]
        self.assertEqual([props[name]["type"] for name in ("ordered", "allowed_paths", "frozen_paths")],
                         ["boolean", "string", "string"])
        self.assertEqual(exit_code(client.call("init")), 0)
        for name in ("editable.txt", "trusted.txt"):
            (self.project / name).write_text("original\n")
        for args in (("init", "-q"), ("add", "."), ("commit", "-qm", "Initial")):
            git = subprocess.run(
                ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                 "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false", *args],
                cwd=self.project, env=self.env(**git_env),
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(git.returncode, 0, git.stdout + git.stderr)
        verifier = shell_py("assert 2 + 2 == 4")
        created = client.call("campaign_start", {
            "goal": "Scoped", "ordered": True, "allowed_paths": "editable.txt,trusted.txt",
            "frozen_paths": "trusted.txt", "verify": verifier,
            "tasks": json.dumps([{"title": "First"}, {"title": "Second"}]),
        })
        self.assertEqual(exit_code(created), 0, result_text(created))
        self.assertEqual(exit_code(client.call("step", {"id": "1", "status": "in_progress"})), 0)
        for tool, arguments in (("step", {"id": "2", "status": "in_progress"}), ("plan_verify", {"id": "2"})):
            refused = client.call(tool, arguments)
            self.assertEqual(exit_code(refused), 1, result_text(refused))
            self.assertIn("first unfinished step is 1", result_text(refused))
        frozen = self.project / "trusted.txt"
        frozen.write_text("tampered")
        refused = client.call("plan_verify", {"id": "1"})
        self.assertEqual(exit_code(refused), 1, result_text(refused))
        self.assertIn("Frozen campaign paths changed", result_text(refused))
        frozen.write_text("original\n")
        (self.project / "editable.txt").write_text("allowed")
        extra = self.project / "outside.txt"
        extra.write_text("outside scope")
        green = client.call("verify_run", {"command": verifier})
        self.assertEqual(exit_code(green), 0, result_text(green))
        self.assertIn("[OK] VERIFIED", result_text(green))
        refused = client.call("campaign_advance", {"result": "Independent check passed"})
        self.assertEqual(exit_code(refused), 1, result_text(refused))
        self.assertIn("Paths outside campaign scope: 'outside.txt'", result_text(refused))
        extra.unlink()
        self.assertEqual(exit_code(client.call("plan_verify", {"id": "1"})), 0)
        advanced = client.call("campaign_advance", {"result": "Edit verified"})
        self.assertEqual(exit_code(advanced), 0, result_text(advanced))

    def test_campaign_uses_plan_gate_through_mcp(self):
        client = self.start()
        self.initialize(client)
        self.assertEqual(exit_code(client.call("init")), 0)
        created = client.call("campaign_start", {
            "goal": "Deliver", "verify": shell_py("assert 2 + 2 == 4"),
        })
        self.assertEqual(exit_code(created), 0, result_text(created))
        self.assertEqual(exit_code(client.call("step", {"id": "1", "status": "in_progress"})), 0)
        refused = client.call("campaign_advance", {"result": "looks done"})
        self.assertTrue(refused["isError"], result_text(refused))
        self.assertIn("Verified evidence required", result_text(refused))
        self.assertEqual(exit_code(client.call("plan_verify", {"id": "1"})), 0)
        self.assertEqual(exit_code(client.call("campaign_advance", {"result": "Verifier passed"})), 0)
        status = client.call("campaign_status", {"json": True})
        self.assertIn('"status": "completed"', result_text(status))
        learned = client.call("campaign_learn", {"lesson": "Reuse checks", "apply_next": True})
        self.assertEqual(exit_code(learned), 0, result_text(learned))
        for tool in ("campaign_prompt", "prompt_campaign"):
            prompt = client.call(tool)
            self.assertEqual(exit_code(prompt), 0, result_text(prompt))
            self.assertIn("Reuse checks", result_text(prompt))

    def test_strict_step_gate_through_mcp(self):
        client = self.start()
        self.initialize(client)
        created = client.call("init")
        self.assertFalse(created["isError"], result_text(created))
        self.assertTrue((self.project / ".mythify").is_dir())

        plan = client.call(
            "plan_create",
            {
                "goal": "Ship the parser",
                "steps": [{"title": "Fix parser", "success_criteria": "tests pass"}],
                "name": "parser",
            },
        )
        self.assertFalse(plan["isError"], result_text(plan))
        self.assertEqual(exit_code(plan), 0)

        started = client.call("step", {"id": "1", "status": "in_progress"})
        self.assertFalse(started["isError"], result_text(started))

        refused = client.call("step", {"id": "1", "status": "completed", "result": "looks done"})
        self.assertTrue(refused["isError"], result_text(refused))
        self.assertEqual(exit_code(refused), 1)
        self.assertIn("Verified evidence required", result_text(refused))

        verified = client.call(
            "verify_run",
            {"command": shell_py("raise SystemExit(0)"), "claim": "parser tests pass"},
        )
        self.assertFalse(verified["isError"], result_text(verified))
        self.assertEqual(exit_code(verified), 0)

        completed = client.call(
            "step",
            {"id": "1", "status": "completed", "result": "verify run exit 0: parser tests pass"},
        )
        self.assertFalse(completed["isError"], result_text(completed))
        self.assertEqual(exit_code(completed), 0)
        stored = json.loads((self.project / ".mythify" / "plans" / "parser.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["steps"][0]["status"], "completed")

    def test_unverified_verdict_is_a_result_not_an_error(self):
        self.init_project()
        client = self.start()
        failed = client.call(
            "verify_run",
            {"command": shell_py("raise SystemExit(3)"), "claim": "expected failure"},
        )
        self.assertFalse(failed["isError"], result_text(failed))
        self.assertEqual(exit_code(failed), 2)

        usage = client.call("mythify", {"args": ["plan", "create"]})
        self.assertTrue(usage["isError"], result_text(usage))
        self.assertIn("error:", result_text(usage))
        self.assertEqual(exit_code(usage), 64)

    def test_verify_run_executes_in_project_root(self):
        state = self.init_project()
        marker_code = "import os, pathlib; pathlib.Path('cwd-marker.txt').write_text(os.getcwd())"
        client = self.start(cwd=self.elsewhere, MYTHIFY_DIR=str(state))
        result = client.call("verify_run", {"command": shell_py(marker_code), "claim": "cwd marker"})
        self.assertFalse(result["isError"], result_text(result))
        self.assertTrue((self.project / "cwd-marker.txt").is_file())
        self.assertFalse((self.elsewhere / "cwd-marker.txt").exists())

        nested = self.project / "src" / "deep"
        nested.mkdir(parents=True)
        (self.project / "cwd-marker.txt").unlink()
        walker = self.start(cwd=nested)
        result = walker.call("verify_run", {"command": shell_py(marker_code), "claim": "walk up"})
        self.assertFalse(result["isError"], result_text(result))
        self.assertTrue((self.project / "cwd-marker.txt").is_file())
        self.assertFalse((nested / "cwd-marker.txt").exists())

    def test_escape_hatch_runs_commands_and_refuses_mcp(self):
        self.init_project()
        client = self.start()
        stored = client.call("mythify", {"args": ["memory", "set", "build", "python3 -m unittest"]})
        self.assertFalse(stored["isError"], result_text(stored))
        found = client.call("memory_get", {"query": "build"})
        self.assertIn("python3 -m unittest", result_text(found))

        for args in (["mcp"], ["--", "mcp"]):
            refused = client.call("mythify", {"args": args})
            self.assertTrue(refused["isError"])
            self.assertIn("mcp command cannot run", result_text(refused))
        bad_type = client.call("mythify", {"args": "status"})
        self.assertTrue(bad_type["isError"])
        extra = client.call("mythify", {"args": ["status"], "cwd": "/tmp"})
        self.assertTrue(extra["isError"])
        self.assertIn("'cwd'", result_text(extra))

    def test_unknown_tool_and_bad_argument_keys(self):
        client = self.start()
        # A 5.x tool name: renamed tools fail loudly instead of running something else.
        unknown = client.request("tools/call", {"name": "workflow_route", "arguments": {}})
        self.assertEqual(unknown["error"]["code"], -32602)
        self.assertIn("workflow_route", unknown["error"]["message"])

        bad_key = client.call("verify_run", {"command": "true", "cmd": "true"})
        self.assertTrue(bad_key["isError"])
        self.assertIn("'cmd'", result_text(bad_key))

        missing = client.call("verify_run", {})
        self.assertTrue(missing["isError"])
        self.assertIn("'command'", result_text(missing))

        refused = client.call("memory_get", {})
        self.assertTrue(refused["isError"], "no workspace is a refusal")

    def test_call_timeout_terminates_the_command(self):
        self.init_project()
        client = self.start(MYTHIFY_MCP_CALL_TIMEOUT="1")
        started = time.monotonic()
        result = client.call(
            "verify_run",
            {"command": shell_py("import time; time.sleep(4)"), "claim": "slow"},
        )
        self.assertLess(time.monotonic() - started, 4)
        self.assertTrue(result["isError"])
        self.assertIn("timed out after 1 seconds", result_text(result))
        self.assertEqual(exit_code(result), 124)

    def test_timed_out_outcome_run_keeps_its_iteration(self):
        # Review round 2: a timed-out outcome run charged nothing, so each new
        # call ran the agent again past --max-iterations.
        self.init_project()
        client = self.start(MYTHIFY_MCP_CALL_TIMEOUT="2")
        agent = shell_py("import time; open('attempts', 'a').write('x'); time.sleep(4)")
        started = client.call("mythify", {"args": [
            "outcome", "start", "g", "--name", "slow", "--success", "s",
            "--verify", "false", "--agent", agent, "--max-iterations", "1",
        ]})
        self.assertFalse(started["isError"], result_text(started))
        for _ in range(3):
            client.call("mythify", {"args": ["outcome", "run", "slow"]})
        self.assertEqual((self.project / "attempts").read_text(encoding="utf-8"), "x")
        goal = json.loads((self.project / ".mythify" / "outcomes" / "slow" / "goal.json").read_text())
        self.assertEqual(goal["status"], "failed")
        self.assertEqual(goal["iteration_count"], 1)

    def test_cancelled_call_gets_no_response(self):
        self.init_project()
        client = self.start()
        slow_id = client.start_request(
            "tools/call",
            {
                "name": "verify_run",
                "arguments": {"command": shell_py("import time; time.sleep(4)"), "claim": "slow"},
            },
        )
        time.sleep(0.5)
        client.notify("notifications/cancelled", {"requestId": slow_id})
        started = time.monotonic()
        status = client.call("status")
        self.assertLess(time.monotonic() - started, 3.5)
        self.assertFalse(status["isError"], result_text(status))
        self.assertNotIn(slow_id, [message.get("id") for message in client.drain()])


if __name__ == "__main__":
    unittest.main()
