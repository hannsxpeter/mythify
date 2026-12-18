"""Read-only diagnostics for the versioned user installation."""

import hashlib
import json
import os
import re
import shlex
import shutil
import stat
from itertools import islice
from pathlib import Path

from mythify_mcp import project_root

LAUNCHERS = ("mythify", "mythify-mcp", "mythify-uninstall")
SKILL_NAMES = ("mythify", "mythify-work", "mythify-route", "mythify-verify")
MANIFEST = "install-manifest.json"
MARKER = ".mythify-owned"
HOST_CATALOG = "scripts/host_paths.json"
INVENTORIES = {"runtime_files", "skill_files"}
VERSION = re.compile(r"[0-9]{1,9}(?:\.[0-9]{1,9}){2}")
CLI_VERSION = re.compile(rb'^VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"$', re.MULTILINE)
DIGEST = re.compile(r"[0-9a-f]{64}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{8,128}")
RUNTIME_FILES = (
    "scripts/mythify.py",
    "scripts/install_user.sh",
    "scripts/mythify_parser.py",
    "scripts/mythify_mcp.py",
    "scripts/mythify_io.py",
    "protocol/PROTOCOL.md",
    "protocol/classification-rules.json",
    "protocol/prose-quality.json",
    "protocol/workflow-router.json",
)
RUNTIME_KEY = re.compile(
    r"scripts/mythify_[a-z0-9_]+\.py|protocol/[\w.-]+\.(?:md|json)"
)
REFERENCE = re.compile(r"[a-z0-9_-]+\.mdx?")
REPAIR = "Reinstall Mythify from a trusted checkout or release."
REVIEW_OLDER = "Review whether a separate launcher or host still uses this version."
MAX_MANIFEST = 256 * 1024
MAX_PAYLOAD = 1024 * 1024


def read_regular(path, limit):
    """Read at most limit bytes from a regular file without following its final link."""
    if not stat.S_ISREG(path.lstat().st_mode):
        raise OSError("Expected a regular file")
    flags = os.O_RDONLY
    for flag in ("O_NONBLOCK", "O_NOFOLLOW", "O_BINARY"):
        flags |= getattr(os, flag, 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise OSError("Unsafe file type or size")
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise OSError("File exceeds read limit")
    return data


def directory(path):
    try:
        return stat.S_ISDIR(path.lstat().st_mode)
    except OSError:
        return False


def marked(path, token):
    if not token or not directory(path):
        return False
    try:
        return read_regular(path / MARKER, 256).strip() == token.encode("ascii")
    except OSError:
        return False


def canonical(path):
    return Path(os.path.realpath(path))


def absolute(raw):
    if isinstance(raw, str) and 0 < len(raw) <= 4096 and raw.isprintable():
        path = Path(raw)
        if path.is_absolute() and ".." not in path.parts:
            return path
    raise ValueError("Invalid absolute path")


def load_manifest(root):
    raw = read_regular(root / MANIFEST, MAX_MANIFEST)
    document = json.loads(raw.decode("utf-8"))
    if not isinstance(document, dict) or type(document.get("schema")) is not int:
        raise ValueError("Invalid manifest schema")
    if document["schema"] not in (1, 2) or not isinstance(document.get("config"), dict):
        raise ValueError("Invalid manifest schema")
    return document


def validate_token(document):
    token = document.get("token")
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        raise ValueError("Invalid marker token")
    return token


def manifest_context(document, root):
    config = document["config"]
    token = validate_token(document)
    prefix = absolute(config.get("prefix"))
    if absolute(config.get("install_root")) != canonical(root):
        raise ValueError("Mismatched installation root")
    names = document.get("skill_names")
    if not isinstance(names, list) or any(name not in SKILL_NAMES for name in names):
        raise ValueError("Invalid skill names")
    if not names or len(set(names)) != len(names):
        raise ValueError("Invalid skill names")
    directories = document.get("directories")
    if not isinstance(directories, list) or len(directories) > 256:
        raise ValueError("Invalid directory list")
    directories = {absolute(item) for item in directories}
    if document["schema"] == 2:
        roots = config.get("skills_roots")
        if not isinstance(roots, list) or len(roots) > 64:
            raise ValueError("Invalid skill roots")
        roots = list(dict.fromkeys(absolute(item) for item in roots))
    else:
        # In older manifests, infer roots from the recorded skill directories.
        roots = sorted({item.parent for item in directories if item.name in names})
        if config.get("skip_skills") is True:
            roots = []
    if any(token in str(path) for path in [prefix] + roots):
        raise ValueError("Invalid manifest path")
    if any(skill_root / name not in directories for skill_root in roots for name in names):
        raise ValueError("Unrecorded skill directory")
    if canonical(root) / "cli" not in directories:
        raise ValueError("Unrecorded runtime directory")
    if not isinstance(document.get("files"), dict):
        raise ValueError("Invalid launcher digest list")
    return prefix, roots, names, token


def skill_key(key, names):
    parts = key.split("/")
    return parts[0] in names and (
        parts[1:] == ["SKILL.md"]
        or (len(parts) == 3 and parts[1] == "references" and REFERENCE.fullmatch(parts[2]))
    )


def manifest_inventory(document, key, known, required):
    if not INVENTORIES.intersection(document):
        return {}
    inventory = document.get(key)
    if not isinstance(inventory, dict) or len(inventory) > 256:
        raise ValueError("Invalid file inventory")
    if not required <= inventory.keys():
        raise ValueError("Incomplete file inventory")
    for name, expected in inventory.items():
        if len(name) > 200 or not known(name) or not isinstance(expected, str) or not DIGEST.fullmatch(expected):
            raise ValueError("Invalid file inventory entry")
    return inventory


def current_project(add):
    cwd = Path.cwd()
    override = os.environ.get("MYTHIFY_DIR")
    try:
        if override:
            # A missing directory can be initialized later. Existing files and
            # cyclic paths cannot serve as the workspace.
            try:
                mode = Path(override).expanduser().stat().st_mode
            except FileNotFoundError:
                pass
            else:
                if not stat.S_ISDIR(mode):
                    raise ValueError("Expected a directory")
        return project_root(cwd)
    except (OSError, RuntimeError, ValueError):
        subject = "MYTHIFY_DIR" if override else str(cwd)
        add("project_path", "warn", subject, "Project directory could not be resolved. Checking the current directory.",
            "Check the workspace path and any symbolic links.")
        return cwd


def checkout_skill_hashes(source, names):
    hashes = {}
    base = source / "skills"
    if not directory(base):
        return hashes
    for name in names:
        skill = base / name
        if not directory(skill):
            continue
        candidates = [skill / "SKILL.md"]
        references = skill / "references"
        if directory(references):
            try:
                with os.scandir(references) as entries:
                    candidates.extend(references / entry.name for entry in islice(entries, 128)
                                      if REFERENCE.fullmatch(entry.name))
            except OSError:
                pass
        for path in candidates:
            try:
                hashes[path.relative_to(base).as_posix()] = hashlib.sha256(
                    read_regular(path, MAX_PAYLOAD)
                ).hexdigest()
            except OSError:
                continue
    return hashes


def check_payload(cli, version, required, inventory, add):
    if not directory(cli):
        add("runtime_missing", "error", str(cli), "Runtime directory is missing or unsafe.", REPAIR)
        return
    missing = False
    for workdir in ("scripts", "protocol"):
        if not directory(cli / workdir):
            missing = True
            add("runtime_missing", "error", str(cli / workdir), "Runtime payload directory is missing or unsafe.", REPAIR)
    if missing:
        return
    digests = inventory or {}
    for relative in sorted(required | digests.keys()):
        path = cli / relative
        try:
            content = read_regular(path, MAX_PAYLOAD)
        except OSError:
            missing = True
            add("runtime_file", "error", str(path), "Runtime file is missing, unreadable or unsafe.", REPAIR)
            continue
        expected = digests.get(relative)
        if expected and hashlib.sha256(content).hexdigest() != expected:
            missing = True
            add("runtime_hash", "error", str(path), "Runtime file differs from its installed digest.", REPAIR)
        if relative == "scripts/mythify.py":
            match = CLI_VERSION.search(content)
            if not match or match[1].decode("ascii") != version:
                missing = True
                add("runtime_version", "error", str(path), "CLI version differs from its installation directory.", REPAIR)
        if relative in ("scripts/mythify.py", "scripts/install_user.sh") and not os.access(path, os.X_OK):
            missing = True
            add("runtime_mode", "error", str(path), "Runtime entry point lacks execute permission.", REPAIR)
    if not missing and inventory is not None:
        message = "Runtime payload matches its recorded digests." if inventory else "Essential runtime files are present."
        add("runtime_payload", "ok", str(cli), message)


def generated_command(data):
    lines = data.decode("utf-8").splitlines()
    if len(lines) != 3 or lines[:2] != ["#!/usr/bin/env sh", "set -eu"]:
        raise ValueError("Invalid launcher")
    args = shlex.split(lines[2])
    if len(args) < 4 or args[0] != "exec" or args[-1] != "$@":
        raise ValueError("Invalid launcher command")
    args = args[1:-1]
    if lines[2] != 'exec {} "$@"'.format(" ".join(shlex.quote(arg) for arg in args)):
        raise ValueError("Unsupported launcher command")
    return args


def executable(path):
    try:
        return stat.S_ISREG(path.stat().st_mode) and os.access(path, os.X_OK)
    except OSError:
        return False


def validate_launcher(data, name, root, prefix):
    try:
        command, target, *args = generated_command(data)
        script = "install_user.sh" if name == "mythify-uninstall" else "mythify.py"
        if canonical(absolute(target)) != canonical(root / "cli" / "scripts" / script):
            return "Launcher targets a different runtime."
        if name == "mythify-uninstall":
            if (
                command != "sh" or len(args) < 5 or args[:2] != ["--uninstall", "--data-root"]
                or args[3] != "--prefix"
            ):
                return "Uninstaller has an unexpected command."
            if canonical(absolute(args[2])) != canonical(root) or canonical(absolute(args[4])) != canonical(prefix):
                return "Uninstaller targets a different installation."
        else:
            expected_args = ["mcp"] if name == "mythify-mcp" else []
            if Path(command).name != "python3" or args != expected_args:
                return "Launcher has an unexpected Python command."
        shell = shutil.which("sh")
        if not shell or not executable(Path(shell)) or not executable(Path("/usr/bin/env")):
            return "Launcher requires /usr/bin/env and an executable shell on PATH."
        interpreter = shutil.which(command)
        if not interpreter or not executable(Path(interpreter)):
            return "Launcher interpreter is missing or lacks execute permission."
    except ValueError:
        return "Launcher has an unreadable or unexpected command."
    return None


def check_launchers(prefix, root, manifest, add):
    recorded = manifest.get("files", {})
    for name in LAUNCHERS:
        path = prefix / "bin" / name
        expected = recorded.get(str(canonical(path)))
        try:
            data = read_regular(path, 64 * 1024)
        except OSError:
            add("launcher_file", "error", str(path), "Launcher is missing, unreadable or unsafe.", REPAIR)
        else:
            has_execute_permission = os.access(path, os.X_OK)
            if not has_execute_permission:
                add("launcher_mode", "error", str(path), "Launcher lacks execute permission.", REPAIR)
            if not isinstance(expected, str) or not DIGEST.fullmatch(expected):
                add("launcher_hash", "error", str(path), "Launcher digest is missing or invalid.", REPAIR)
            elif hashlib.sha256(data).hexdigest() != expected:
                add("launcher_hash", "error", str(path), "Launcher differs from its installed digest.", REPAIR)
            else:
                problem = validate_launcher(data, name, root, prefix)
                if problem:
                    add("launcher_target", "error", str(path), problem, REPAIR)
                elif has_execute_permission:
                    add("launcher", "ok", str(path), "Launcher digest, target and interpreter check passed.")
        found = shutil.which(name)
        if not found:
            add("path_missing", "warn", str(path), "Launcher name is unavailable on PATH.", "Add the install prefix bin directory to PATH.")
        elif canonical(found) != canonical(path):
            add("path_shadowed", "warn", str(path), "A different launcher wins on PATH.", "Put the intended install prefix bin directory first on PATH.")


def version_key(value):
    return tuple(map(int, value.split(".")))


def check_older(root, version, add):
    if not VERSION.fullmatch(version):
        return
    try:
        with os.scandir(root.parent) as entries:
            siblings = sorted(entry.name for entry in islice(entries, 513))
    except FileNotFoundError:
        return
    except OSError:
        add("version_scan", "warn", str(root.parent), "Version directory could not be listed.", "Check the data-directory permissions.")
        return
    if len(siblings) > 512:
        add("version_scan", "warn", str(root.parent), "Version listing exceeded the scan limit.", "Review sibling installations manually.")
        return
    for name in siblings:
        path = root.parent / name
        if not VERSION.fullmatch(name) or version_key(name) >= version_key(version):
            continue
        if not directory(path):
            if path.is_symlink():
                add("older_install", "warn", str(path), "Older version entry has an unsafe directory link.", REVIEW_OLDER)
            continue
        legacy = directory(path / "mcp-server")
        try:
            manifest = load_manifest(path)
            _, _, _, token = manifest_context(manifest, path)
            owned = marked(path / "cli", token)
            if legacy:
                owned = owned and marked(path / "mcp-server", token)
            ownership = "matching ownership markers" if owned else "unverified ownership"
        except FileNotFoundError:
            ownership = "unverified ownership and no manifest"
        except (OSError, ValueError, RecursionError):
            ownership = "unverified ownership"
        message = "Older installation"
        if legacy:
            message += " with a legacy MCP runtime"
        message += " has " + ownership + "."
        add("older_install", "warn", str(path), message, REVIEW_OLDER)


def runtime_checks(version, add):
    """Report installation health and return context for host checks."""
    source = Path(__file__).resolve().parents[1]
    installed = (
        source.name == "cli" and source.parent.parent.name == "mythify"
        and VERSION.fullmatch(source.parent.name)
    )
    home = Path.home()
    data_home = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    root = source.parent if installed else canonical(data_home / "mythify") / version
    prefix = home / ".local"
    context = {
        "prefix": prefix,
        "skills_roots": [],
        "skill_names": list(SKILL_NAMES),
        "skill_hashes": {},
        "token": "",
        "version": version,
        "project": current_project(add),
    }

    check_older(root, root.name, add)
    if not directory(root):
        if not installed and not os.path.lexists(root):
            add("install_missing", "warn", str(root), "Running from a checkout or extracted release without a matching user install.", "Install Mythify with scripts/install_user.sh.")
        else:
            add("install_missing", "error", str(root), "Versioned user installation is missing or unsafe.", REPAIR)
        return context

    manifest = {}
    manifest_path = str(root / MANIFEST)
    try:
        document = load_manifest(root)
        prefix, roots, names, token = manifest_context(document, root)
    except (OSError, ValueError, RecursionError):
        add("install_manifest", "error", manifest_path, "Ownership manifest is missing, unreadable or invalid.", REPAIR)
    else:
        add("install_manifest", "ok", manifest_path, "Installation manifest matches the versioned directory.")
        manifest = document
        context.update(prefix=prefix, skills_roots=roots, skill_names=names, token=token)
        if not marked(root / "cli", token):
            add("runtime_ownership", "error", str(root / "cli" / MARKER), "Runtime marker is absent or differs from the manifest.", REPAIR)
        else:
            add("runtime_ownership", "ok", str(root / "cli" / MARKER), "Runtime ownership marker matches the manifest.")

    required = set(RUNTIME_FILES)
    if INVENTORIES.intersection(manifest):
        required.add(HOST_CATALOG)
    try:
        inventory = manifest_inventory(
            manifest, "runtime_files", lambda name: name in required or RUNTIME_KEY.fullmatch(name), required
        )
    except ValueError:
        add("install_inventory", "error", manifest_path, "Runtime file inventory is incomplete or invalid.", REPAIR)
        inventory = None

    names = context["skill_names"]
    required_skills = {f"{name}/SKILL.md" for name in names} if context["skills_roots"] else set()
    try:
        skill_hashes = manifest_inventory(
            manifest, "skill_files", lambda name: skill_key(name, names), required_skills
        )
    except ValueError:
        add("install_inventory", "error", manifest_path, "Skill file inventory is incomplete or invalid.", REPAIR)
        skill_hashes = {}

    if context["skills_roots"]:
        context["skill_hashes"] = skill_hashes or checkout_skill_hashes(source, names)
    check_payload(root / "cli", root.name, required, inventory, add)
    if manifest:
        check_launchers(prefix, root, manifest, add)
    return context
