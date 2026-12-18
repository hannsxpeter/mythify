"""Read-only local installation diagnostics."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from mythify_mcp import CLI_PATH, FALLBACK_PROTOCOL_VERSION, SERVER_NAME

STATUSES = ("ok", "warn", "error", "skip")
PROBE_TIMEOUT = 12


def _safe_text(value):
    return "".join(char if char.isprintable() else ascii(char)[1:-1] for char in str(value))


def _diagnose(version, add):
    try:
        from mythify_doctor_runtime import runtime_checks
        from mythify_doctor_hosts import host_checks
    except ImportError:
        add("doctor.modules", "error", CLI_PATH.parent,
            "The installation could not load its diagnostic modules.",
            "Reinstall this Mythify release.")
        return
    context = runtime_checks(version, add)
    host_checks(context, add)


def _probe_requests(version):
    requests = [
        {"id": 1, "method": "initialize", "params": {
            "protocolVersion": FALLBACK_PROTOCOL_VERSION, "capabilities": {},
            "clientInfo": {"name": "mythify-doctor", "version": version},
        }},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
        {"id": 3, "method": "tools/call", "params": {
            "name": "status", "arguments": {"json": True, "recent": 0},
        }},
    ]
    return "".join(json.dumps({"jsonrpc": "2.0", **request}) + "\n" for request in requests)


def _probe_result(stdout, version, state):
    try:
        responses = [json.loads(line) for line in stdout.splitlines()]
        if [item["id"] for item in responses] != [1, 2, 3] or any(
            item["jsonrpc"] != "2.0" or "error" in item for item in responses
        ):
            return "The MCP server returned unexpected responses."
        hello, listed, call = (item["result"] for item in responses)
        if hello["serverInfo"] != {"name": SERVER_NAME, "version": version}:
            return "The MCP server identified a different release."
        if hello["protocolVersion"] != FALLBACK_PROTOCOL_VERSION:
            return "The MCP server did not negotiate the requested protocol."
        if {"doctor", "status"} - {tool["name"] for tool in listed["tools"]}:
            return "The MCP tool list was missing doctor or status."
        block, = call["content"]
        output, _, exit_code = block["text"].rpartition("\n")
        if call["isError"] is not False or block["type"] != "text" or exit_code != "exit_code: 0":
            return "The MCP status call did not succeed."
        if json.loads(output)["state_dir"] != str(state):
            return "The MCP status call used a different workspace."
    except (KeyError, TypeError, ValueError, RecursionError):
        return "The MCP server returned an invalid diagnostic response."
    return None


def _probe(version):
    if not Path(sys.executable).is_absolute():
        return "The current Python executable has no absolute path."
    try:
        with tempfile.TemporaryDirectory(prefix="mythify-doctor-") as temporary:
            root = Path(temporary).resolve()
            cwd = root / "empty"
            cwd.mkdir()
            state = root / "project" / ".mythify"
            state.mkdir(parents=True)
            env = {
                "HOME": str(root),
                "USERPROFILE": str(root),
                "PATH": str(cwd),
                "MYTHIFY_DIR": str(state),
                "MYTHIFY_DISABLE_RUN": "1",
                "MYTHIFY_MCP_CALL_TIMEOUT": "3",
            }
            if os.name == "nt" and "SystemRoot" in os.environ:
                env["SystemRoot"] = os.environ["SystemRoot"]
            process = subprocess.run(
                [sys.executable, "-IB", "-S", str(CLI_PATH), "mcp"],
                cwd=cwd, env=env, input=_probe_requests(version),
                capture_output=True, encoding="utf-8", timeout=PROBE_TIMEOUT,
            )
            if process.returncode:
                return "The MCP server exited unsuccessfully."
            return _probe_result(process.stdout, version, state)
    except subprocess.TimeoutExpired:
        return "The MCP probe timed out."
    except (OSError, ValueError):
        return "The MCP probe could not run in a temporary workspace."


def _human_line(check, count=1):
    status = check["status"]
    subject = check["subject"]
    host = check.get("host")
    parts = [host] if host else []
    if check["code"] == "mcp.probe":
        parts.append("MCP probe")
        if status in ("ok", "skip"):
            subject = None
    if count > 1:
        parts.append(f"{count} checks")
    elif subject and subject != host:
        parts.append(subject)
    parts.append(check["message"])
    line = f"[{status.upper()}] " + " | ".join(parts)
    if status in ("ok", "skip") and check["remedy"]:
        line += " " + check["remedy"]
    return line


def _print_human(report):
    summary = report["summary"]
    counts = ", ".join(f"{summary[name]} {name}" for name in ("error", "warn", "ok", "skip"))
    print(f"Mythify doctor v{report['version']} [{report['status'].upper()}] ({counts})")
    detailed_hosts = {
        check["host"] for check in report["checks"]
        if "host" in check and check["code"] != "host_present"
    }
    findings = {"error": {}, "warn": {}}
    successes = {}
    skips = []
    for check in report["checks"]:
        status = check["status"]
        remedy = check["remedy"]
        if check["code"] == "host_present" and check.get("host") in detailed_hosts:
            continue
        if status in findings:
            findings[status].setdefault(remedy, []).append(check)
        elif status == "ok":
            key = (check.get("host"), check["code"], check["message"], remedy)
            successes.setdefault(key, []).append(check)
        else:
            skips.append(check)

    for groups in findings.values():
        for remedy, checks in groups.items():
            for check in checks:
                print(_human_line(check))
            if remedy:
                print(f"  {remedy}")
    for checks in successes.values():
        print(_human_line(checks[0], len(checks)))
    for check in skips:
        print(_human_line(check))


def run(args, version):
    checks = []

    def add(code, status, subject, message, remedy="", *, host=None):
        check = {
            "code": _safe_text(code), "status": status, "subject": _safe_text(subject),
            "message": _safe_text(message), "remedy": _safe_text(remedy),
        }
        if host is not None:
            check["host"] = _safe_text(host)
        checks.append(check)

    _diagnose(version, add)
    if args.probe:
        failure = _probe(version)
        if failure:
            add("mcp.probe", "error", CLI_PATH, failure,
                "Check the local Python installation and reinstall Mythify if the problem persists.")
        else:
            add("mcp.probe", "ok", CLI_PATH,
                "The MCP server negotiated the protocol, listed tools, and read the temporary workspace.")
    else:
        add("mcp.probe", "skip", CLI_PATH, "MCP server probe is opt-in.", "Use mythify doctor --probe to run it.")
    summary = {status: sum(item["status"] == status for item in checks) for status in STATUSES}
    status = "error" if summary["error"] else "warn" if summary["warn"] else "ok"
    report = {"version": _safe_text(version), "status": status, "summary": summary, "checks": checks}
    if args.json_output:
        print(json.dumps(report, indent=2))
    else:
        _print_human(report)
    return 2 if summary["error"] or (args.strict and summary["warn"]) else 0
