"""Prepare and check live MCP release evidence without launching model sessions."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[2]
ARGS = {"probe": True, "strict": True, "json": True}
BAD_COUNTS = {"warn": 0, "error": 0, "skip": 0}
DOCTOR = ["mythify", "doctor", "--probe", "--strict", "--json"]
NATIVE_CARD = re.compile(
    r"Version: ([\d.]+)\s+Status: ok\s+Summary:\s+"
    r"Ok: (\d+)\s+Warn: 0\s+Error: 0\s+Skip: 0(?:\s|$)"
)


class EvidenceError(ValueError):
    """Evidence is missing or disagrees with the release check."""


def need(condition, message):
    if not condition:
        raise EvidenceError(message)


def read_json(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise EvidenceError(f"{path.name} is not valid JSON") from exc
    need(isinstance(value, dict), f"{path.name} must contain a JSON object")
    return value


def label(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def supported_hosts():
    return [entry["name"] for entry in host_catalog()]


def host_catalog():
    return read_json(ROOT / "scripts" / "host_paths.json")["hosts"]


def validate_doctor(data, version, hosts):
    need(isinstance(data, dict), "doctor result must be a JSON object")
    need(data.get("version") == version, f"doctor did not return {version}")
    need(data.get("status") == "ok", "doctor did not report ok")
    checks = data.get("checks")
    need(isinstance(checks, list) and checks and all(
        isinstance(row, dict) and row.get("status") == "ok" for row in checks
    ), "doctor must show passing checks with zero warnings, errors or skips")
    summary = {"ok": len(checks), **BAD_COUNTS}
    reported = data.get("summary")
    need(isinstance(reported, dict) and reported == summary
         and all(type(count) is int for count in reported.values()),
         "doctor summary disagrees with its passing checks")
    probes = [row.get("subject") for row in checks if row.get("code") == "mcp.probe"]
    need(len(probes) == 1 and label(probes[0]),
         "doctor did not record one successful MCP probe")
    configured = [row.get("host") for row in checks if row.get("code") == "mcp_stdio"]
    need(all(label(host) for host in configured) and set(configured) == set(hosts),
         "doctor did not verify the MCP settings for the full host catalog")
    need(any(row.get("code") == "install_manifest" for row in checks),
         "doctor did not verify a versioned installation")
    return summary, probes[0]


def installed_doctor(version, hosts):
    env = dict(os.environ, MYTHIFY_DIR=str(ROOT / ".mythify"))
    run = subprocess.run(DOCTOR, cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)
    need(run.returncode == 0, f"installed doctor exited {run.returncode}. For details, run "
         f"{' '.join(DOCTOR)} from this checkout with MYTHIFY_DIR set to {env['MYTHIFY_DIR']}")
    try:
        data = json.loads(run.stdout)
    except ValueError as exc:
        raise EvidenceError("installed doctor did not return JSON") from exc
    validate_doctor(data, version, hosts)
    return data


def prompt(version, marker):
    return (
        f"Mythify {version} live MCP release check {marker}. "
        "Call server mythify's local MCP tool doctor exactly once with "
        f"{json.dumps(ARGS)}. Use native tool discovery if needed. "
        "Report the version, summary, mcp.probe status and exit code from the tool result. "
        "If the tool is unavailable, report the blocker and stop. "
        "Use the selected included plan. Do not run a shell, read files, edit, "
        "delegate, use other tools, or switch providers."
    )


def receipt_slots(hosts):
    return [(host, f"{index:02d}.json") for index, host in enumerate(hosts, 1)]


def prepare(directory, version, hosts):
    need(not directory.exists(), f"{directory} already exists. Keep its receipts or use --run-dir for a new run")
    data = installed_doctor(version, hosts)
    marker = uuid4().hex
    directory.mkdir(mode=0o700, parents=True)
    metadata = {
        "id": marker, "version": version, "hosts": hosts,
        "started_at": datetime.now(timezone.utc).isoformat(), "doctor": data,
    }
    (directory / "run.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    (directory / "prompt.txt").write_text(prompt(version, marker) + "\n", encoding="utf-8")
    print(f"[OK] Mythify {version} installation passed strict doctor. Evidence directory {directory}")
    for host, name in receipt_slots(hosts):
        print(f"  {name}  {host}")
    print("Use prompt.txt in a fresh session in each host after checking included-plan settings.")


def raw_doctor(response, version, hosts):
    if isinstance(response, dict):
        content = response.get("content")
        need(response.get("isError", False) is False and isinstance(content, list) and len(content) == 1
             and isinstance(content[0], dict) and content[0].get("type") == "text",
             "expected one successful native MCP text response")
        response = content[0].get("text")
    need(isinstance(response, str), "missing native MCP response")
    raw, _, trailer = response.rstrip().rpartition("\n")
    need(trailer == "exit_code: 0", "native MCP reply did not end with exit_code: 0")
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise EvidenceError("native MCP reply did not contain a complete doctor report") from exc
    return validate_doctor(data, version, hosts)


def validate_receipt(receipt, host, run, summary, probe_file):
    need(receipt.get("run") == run["id"], "receipt belongs to a different run")
    need(receipt.get("host") == host, "receipt names a different host")
    if "blocked" in receipt:
        need(label(receipt["blocked"]), "blocked receipt needs a reason")
        return {"status": "blocked", "reason": receipt["blocked"]}
    need(all(label(receipt.get(key)) for key in ("session", "source", "plan")),
         "receipt needs a native session ID, tool evidence source and included plan")
    usage = receipt.get("usage")
    need(isinstance(usage, dict) and usage.get("no_extra_spend") is True
         and all(label(usage.get(key)) for key in ("before", "after")),
         "receipt needs before and after evidence that the existing plan incurred no extra spend")
    tool = receipt.get("tool")
    need(isinstance(tool, dict) and tool.get("server") == "mythify" and tool.get("name") == "doctor",
         "receipt must identify the native Mythify doctor tool")
    args = tool.get("arguments")
    need(isinstance(args, dict) and args.keys() == ARGS.keys() and all(value is True for value in args.values()),
         "native doctor must use probe=true, strict=true and json=true")
    if "response" in tool:
        actual, target = raw_doctor(tool["response"], run["version"], run["hosts"])
        need(actual == summary, "native doctor check count differs from the installed baseline")
        need(target == probe_file, "native doctor probed a different runtime file")
        evidence = "native response"
    else:
        excerpt = tool.get("card_excerpt")
        match = NATIVE_CARD.match(excerpt.strip()) if isinstance(excerpt, str) else None
        need(match and match[1] == run["version"] and match[2] == str(summary["ok"]),
             "expected the original native card's version, status and complete summary")
        evidence = "observed native card"
    return {
        "status": "pass", "evidence": evidence, "session": receipt["session"],
        "source": receipt["source"], "plan": receipt["plan"], "summary": summary,
    }


def report(directory, version, hosts, as_json):
    run = read_json(directory / "run.json")
    need(run.get("version") == version and run.get("hosts") == hosts and label(run.get("id")),
         "saved run does not match this release and host catalog")
    summary, probe_file = validate_doctor(run.get("doctor"), version, hosts)
    current = installed_doctor(version, hosts)
    need(validate_doctor(current, version, hosts) == (summary, probe_file),
         "installed doctor check count or runtime file changed since preparation")
    rows = {}
    for host, slot in receipt_slots(hosts):
        try:
            receipt = read_json(directory / slot)
            rows[host] = validate_receipt(receipt, host, run, summary, probe_file)
        except FileNotFoundError:
            rows[host] = {"status": "missing", "reason": f"no receipt in {slot}"}
        except EvidenceError as exc:
            rows[host] = {"status": "failed", "reason": str(exc)}
        except OSError:
            rows[host] = {"status": "failed", "reason": f"could not read {slot}"}
    sessions = Counter(row["session"] for row in rows.values() if row["status"] == "pass")
    for row in rows.values():
        if row["status"] == "pass" and sessions[row["session"]] > 1:
            row.update(status="failed", reason="session reused across hosts")
    passed = all(row["status"] == "pass" for row in rows.values())
    if as_json:
        print(json.dumps({"version": version, "run": run["id"], "passed": passed, "hosts": rows}, indent=2))
    else:
        for host, row in rows.items():
            if row["status"] == "pass":
                print(f"[OK] {host} | {row['evidence']} | {row['plan']}")
            else:
                print(f"[FAIL] {host} | {row['status']} | {row['reason']}")
        count = sum(row["status"] == "pass" for row in rows.values())
        print(f"[{'OK' if passed else 'FAIL'}] Mythify {version} | {count}/{len(hosts)} live MCP hosts passed")
    return 0 if passed else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "report"))
    parser.add_argument("tag", help="published tag in the form vX.Y.Z")
    parser.add_argument("--run-dir", type=Path, help="override the local evidence directory")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", args.tag):
        parser.error("tag must be in the form vX.Y.Z")
    directory = args.run_dir or ROOT / ".mythify" / "live-mcp" / args.tag
    version = args.tag[1:]
    try:
        hosts = supported_hosts()
        if args.action == "report":
            return report(directory, version, hosts, args.json)
        prepare(directory, version, hosts)
    except (OSError, EvidenceError, subprocess.TimeoutExpired) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
