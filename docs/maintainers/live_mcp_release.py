"""Run the live MCP release check on the signed-in maintainer machine."""

import argparse
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import fcntl
import io
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import sqlite3
import subprocess
import sys
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import live_mcp
from live_mcp import EvidenceError, need, read_json
from live_mcp_hosts import ADAPTERS, Host, claude_plan


GITHUB_RELEASES = "https://api.github.com/repos/hannsxpeter/mythify/releases"
NPM_PACKAGE = "https://registry.npmjs.org/@hxp-tools%2fmythify"
LOCAL = Path.home() / ".local/share/mythify-live-mcp"
LABEL = "dev.hxp-tools.mythify-live-mcp"
TAG = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")
HUMAN_BILLING = {"claude", "t3"}
FILES = ("live_mcp.py", "live_mcp_hosts.py", "live_mcp_release.py")
CHECK_ERRORS = (EvidenceError, OSError, ValueError, KeyError, TypeError, IndexError,
                AttributeError, subprocess.SubprocessError, sqlite3.Error)


def save(path, data):
    with NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as file:
        stage = Path(file.name)
        json.dump(data, file, indent=2)
        file.write("\n")
    stage.replace(path)


def public_json(url):
    try:
        with urlopen(Request(url, headers={"User-Agent": LABEL}), timeout=10) as response:
            return json.load(response)
    except HTTPError as exc:
        if exc.code == 404:
            return {}
        raise


def release_tag(tag=None):
    url = GITHUB_RELEASES + ("/tags/" + tag if tag else "/latest")
    release = public_json(url)
    actual = release.get("tag_name", "")
    if (not TAG.fullmatch(actual) or (tag is not None and tag != actual)
            or release.get("draft") is not False or release.get("prerelease") is not False
            or not release.get("published_at")):
        return None
    package = public_json(NPM_PACKAGE + "/" + actual[1:])
    if package.get("name") == "@hxp-tools/mythify" and package.get("version") == actual[1:]:
        return actual
    return None


def engine_key(entry):
    return next((cmd for cmd in entry["commands"] if cmd in ADAPTERS), None)


def run_dir(project, tag):
    return project / ".mythify/live-mcp" / tag


def selected_bins(entry, settings):
    key = engine_key(entry)
    default = entry["commands"][-1] if key == "cursor" else key
    if key == "t3" and "executable" not in settings:
        data = Path.home() / ".t3"
        runtime = data / "userdata/server-runtime.json"
        if runtime.is_file():
            version = read_json(runtime).get("serverVersion", "")
            if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?", version):
                bundled = data / "runtime/versions" / version / "t3"
                default = shutil.which(str(bundled)) or default
    command = settings.get("executable", default)
    need(isinstance(command, str) and not command.startswith("-"), "invalid CLI executable")
    path = shutil.which(str(Path(command).expanduser()))
    need(path, f"{key} executable is missing")
    return path


def confirmation(directory, key, run, account):
    path = directory / (key + "-billing.json")
    need(path.is_file(), f"included billing needs fresh confirmation for {key}")
    proof = read_json(path)
    updated = datetime.fromisoformat(proof["observed_at"])
    need(proof["run"] == run["id"] and proof.get("account") == account and
         timedelta(0) <= datetime.now(timezone.utc) - updated < timedelta(minutes=20) and
         proof.get("paid_disabled") is True and live_mcp.label(proof.get("source")),
         f"included billing confirmation expired or differs from this run for {key}")
    return str(path)


def confirm(project, config, tag, key, source, directory):
    run = read_json(directory / "run.json")
    need(run["version"] == tag[1:] and live_mcp.label(source), "invalid run or billing source")
    entry = next(row for row in live_mcp.host_catalog() if engine_key(row) == "claude")
    cmd = "claude" if key == "t3" else selected_bins(entry, config.get("claude", {}))
    actor = Host(project, directory, cmd, {}, "", None)
    _, account = claude_plan(actor, cmd)
    need(live_mcp.label(account), "personal plan account identifier unavailable")
    save(directory / (key + "-billing.json"), {
        "run": run["id"], "account": account, "source": source,
        "paid_disabled": True, "observed_at": datetime.now(timezone.utc).isoformat(),
    })
    print(f"[OK] Billing observation recorded for {key} for twenty minutes")


def execute(project, config, tag, dry_run=False, scheduled=False, directory=None):
    directory = directory or run_dir(project, tag)
    if scheduled and (directory / "results.json").is_file():
        cached = read_json(directory / "results.json")
        if cached.get("version") == tag[1:] and cached.get("passed") is True:
            return 0
    directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory.parent / (directory.name + ".lock")).open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("[WAIT] Another process owns this release check")
            return 0
        return execute_locked(project, config, tag, directory, dry_run)


def execute_locked(project, config, tag, directory, dry_run):
    version = tag[1:]
    hosts = live_mcp.supported_hosts()
    if not directory.exists():
        live_mcp.prepare(directory, version, hosts)
    run = read_json(directory / "run.json")
    need(run["version"] == version and run["hosts"] == hosts and live_mcp.label(run["id"]),
         "saved run differs from the current release or host catalog")
    summary, target = live_mcp.validate_doctor(run["doctor"], version, hosts)
    need(live_mcp.validate_doctor(live_mcp.installed_doctor(version, hosts), version, hosts) == (summary, target),
         "installed doctor differs from the saved release baseline")
    prompt = live_mcp.prompt(version, run["id"])
    for entry, (host, slot) in zip(live_mcp.host_catalog(), live_mcp.receipt_slots(hosts)):
        receipt = directory / slot
        if receipt.exists():
            try:
                row = live_mcp.validate_receipt(read_json(receipt), host, run, summary, target)
            except CHECK_ERRORS:
                row = {"status": "failed"}
            if row["status"] == "pass":
                continue
        key = engine_key(entry)
        base = {"run": run["id"], "host": host}
        if key is None:
            if not receipt.exists() and not dry_run:
                save(receipt, {**base, "blocked": "Fresh desktop tool card and usage observation needed"})
            print(f"[WAIT] {host} needs its own fresh app session. See {directory / 'prompt.txt'}")
            continue
        proof = directory / (slot[:-5] + "-native")
        proof.mkdir(mode=0o700, exist_ok=True)
        attempt = proof / "attempt.json"
        if attempt.exists():
            print(f"[WAIT] {host} has a prior model attempt. Check its evidence before retrying")
            continue

        def mark_attempt():
            if dry_run:
                raise EvidenceError("preflight passed. No model turn requested")
            with attempt.open("x", encoding="utf-8") as marker:
                json.dump({"run": run["id"], "started_at": datetime.now(timezone.utc).isoformat()}, marker)

        def confirmed(account):
            return confirmation(directory, key, run, account)

        try:
            settings = config.get(key, {})
            need(isinstance(settings, dict), "host settings must be a JSON object")
            actor = Host(project, proof, selected_bins(entry, settings), settings, prompt, mark_attempt)
            result = {**base, **ADAPTERS[key](actor, confirmed)}
            live_mcp.validate_receipt(result, host, run, summary, target)
        except CHECK_ERRORS as exc:
            # Provider tracebacks and malformed JSON may include credentials.
            reason = str(exc) if isinstance(exc, EvidenceError) else type(exc).__name__
            result = {**base, "blocked": reason}
            print(f"[WAIT] {host} | {reason}")
        if not dry_run:
            save(receipt, result)
    if dry_run:
        return 0
    output = io.StringIO()
    with redirect_stdout(output):
        code = live_mcp.report(directory, version, hosts, as_json=True)
    result = json.loads(output.getvalue())
    save(directory / "results.json", result)
    for host, row in result["hosts"].items():
        print(f"{host} | {row['status']} | {row.get('evidence', row.get('reason'))}")
    print(f"Release {tag} evidence saved in {directory}")
    return code


def install_scheduler(project, config, local=LOCAL):
    need(sys.platform == "darwin", "automatic installation requires macOS")
    launch = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    need(not launch.exists(), f"{launch} already exists. Unload and move it before reinstalling")
    local.mkdir(mode=0o700, parents=True, exist_ok=True)
    script_dir = Path(__file__).resolve().parent
    for filename in FILES:
        source = script_dir / filename
        if source != local / filename:
            stage = local / (filename + ".new")
            shutil.copyfile(source, stage)
            stage.replace(local / filename)
    config_path = local / "config.json"
    if config != config_path:
        save(config_path, read_json(config))
    launch.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    paths = os.environ.get("PATH", os.defpath).split(os.pathsep)
    job = {
        "Label": LABEL, "ProgramArguments": [sys.executable, str(local / FILES[-1]), "poll", "--project",
                                            str(project), "--config", str(config_path)],
        "EnvironmentVariables": {"PATH": os.pathsep.join(p for p in paths if Path(p).is_absolute())},
        "StartInterval": 900, "RunAtLoad": True, "ProcessType": "Background",
        "StandardOutPath": str(local / "watch.log"), "StandardErrorPath": str(local / "watch.log"),
    }
    with launch.open("xb") as stream:
        plistlib.dump(job, stream)
    domain = f"gui/{os.getuid()}"
    try:
        subprocess.run(["/bin/launchctl", "bootstrap", domain, str(launch)], check=True, timeout=20)
    except subprocess.CalledProcessError:
        launch.unlink()
        raise
    print(f"[OK] Enabled {LABEL} in {domain}. See {local / 'watch.log'}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "poll", "confirm-billing", "install-scheduler"))
    parser.add_argument("tag", nargs="?")
    parser.add_argument("--project", type=Path, default=live_mcp.ROOT)
    parser.add_argument("--config", type=Path, default=LOCAL / "config.json")
    parser.add_argument("--host", choices=sorted(HUMAN_BILLING))
    parser.add_argument("--paid-disabled", action="store_true", help="confirm paid fallback is disabled for this run")
    parser.add_argument("--source", help="local reference for the observed account settings")
    parser.add_argument("--preflight", action="store_true", help="check prerequisites and send no model turns")
    parser.add_argument("--run-dir", type=Path, help="use a separate release evidence directory")
    args = parser.parse_args(argv)
    try:
        project = args.project.resolve()
        live_mcp.ROOT = project
        config_path = args.config.expanduser().resolve()
        config = read_json(config_path)
        if args.tag and not TAG.fullmatch(args.tag):
            raise EvidenceError("expected a tag in the form vX.Y.Z")
        if args.action == "install-scheduler":
            install_scheduler(project, config_path)
            return 0
        if args.action == "confirm-billing":
            need(args.tag and args.host and args.paid_disabled and args.source,
                 "confirm-billing requires a tag, --host, --paid-disabled and --source")
            confirm(project, config, args.tag, args.host, args.source,
                    args.run_dir or run_dir(project, args.tag))
            return 0
        if args.action == "run":
            need(args.tag, "run requires a release tag")
        tag = release_tag(args.tag)
        if tag is None:
            print("[WAIT] Waiting for publication on GitHub and npm")
            return int(args.action == "run")
        if args.action == "poll":
            current = subprocess.check_output(["mythify", "--version"], cwd=project, text=True, timeout=15)
            if current.strip() != "Mythify " + tag:
                print(f"[WAIT] Waiting for the verified local installation of {tag}")
                return 0
        code = execute(project, config, tag, args.preflight, scheduled=args.action == "poll",
                       directory=args.run_dir)
        return code if args.action == "run" else 0
    except CHECK_ERRORS as exc:
        reason = str(exc) if isinstance(exc, EvidenceError) else type(exc).__name__
        print(f"[FAIL] {reason}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    os.umask(0o077)
    sys.exit(main())
