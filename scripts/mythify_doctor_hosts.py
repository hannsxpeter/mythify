"""Read-only checks of chat skills and local MCP configuration."""

import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path

from mythify_trials import read_regular

try:
    import tomllib
except ImportError:
    tomllib = None


MAX_CONFIG_BYTES = 2 * 1024 * 1024
MAX_SKILL_BYTES = 2 * 1024 * 1024
MAX_SKILL_ENTRIES = 256
MCP_DOCS = "See docs/mcp.md for the supported stdio setup."
SKILL_REPAIR = "Reinstall from a trusted Mythify release or restore the skill link."
VERSION_IN_PATH = re.compile(r"(?:^|/)mythify/(\d{1,8}\.\d{1,8}\.\d{1,8})/(?:cli|mcp-server)/")
VERSION_IN_SOURCE = re.compile(rb'^VERSION = "(\d{1,8}\.\d{1,8}\.\d{1,8})"$', re.MULTILINE)
JSON_TOKENS = re.compile(r'["/{}\[\]:,]|[^"/{}\[\]:,\s]+')
JSON_STRING_BOUNDARY = re.compile(r'["\\]')
JSON_LINE_END = re.compile(r"[\r\n]")
MISSING = object()
PYTHON_COMMAND = re.compile(r"python(?:\d+(?:\.\d+)*)?(?:\.exe)?$")
TOML_MYTHIFY = re.compile(
    rb'''(?m)^[ \t]*\[[ \t]*mcp_servers[ \t]*\.[ \t]*["']?mythify["']?[ \t]*[.\]]'''
)


def regular_prefix(path, limit):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise OSError("Expected a regular file")
    return read_regular(path, limit)


def bounded(path, limit):
    data = regular_prefix(path, limit)
    if len(data) > limit:
        raise ValueError("File exceeds the inspection limit")
    return data


def file_kind(path):
    """Read metadata, keeping dangling links distinct from absent paths."""
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        return "broken_link" if path.is_symlink() else "missing"
    except (OSError, ValueError):
        return "unsafe"
    if stat.S_ISDIR(mode):
        return "directory"
    if stat.S_ISREG(mode):
        return "file"
    return "unsafe"


def inspect_skill(skill, hashes, token, enforce_owner, add):
    if enforce_owner:
        try:
            marker = bounded(skill / ".mythify-owned", 256).decode("ascii").strip()
        except (OSError, ValueError):
            marker = None
        if not token or marker != token:
            add("skill_ownership", "warn", str(skill), "Skill ownership marker is missing or differs.", SKILL_REPAIR)

    found_problem = False
    for relative, expected in hashes.items():
        path = skill / relative
        try:
            # The directory itself may be shared through a symlink. Its
            # individual files and subdirectories are installed as copies.
            resolved = path.resolve(strict=True)
            if resolved != skill / relative or path.is_symlink():
                raise ValueError("File follows a link")
            actual = hashlib.sha256(bounded(path, MAX_SKILL_BYTES)).hexdigest()
        except (OSError, ValueError, RuntimeError):
            found_problem = True
            add("skill_file_unavailable", "warn", str(path), "Skill file is missing, unreadable, or unsafe.", SKILL_REPAIR)
            continue
        if actual != expected:
            found_problem = True
            add("skill_drift", "warn", str(path), "Skill file differs from the installed release.", SKILL_REPAIR)
    if not hashes:
        add("skill_baseline_missing", "skip", str(skill), "No release file hashes are available for this skill.")
    elif not found_problem:
        add("skill_contents", "ok", str(skill), "Skill files match the installed release.")
    if hashes and enforce_owner and extra_skill_entries(skill, hashes):
        add("skill_extra_files", "warn", str(skill), "Skill contains extra files or exceeds the inspection limit.", SKILL_REPAIR)


def extra_skill_entries(skill, hashes):
    """Look for stale entries without walking arbitrary paths or symlinks."""
    expected_dirs = {ancestor for relative in hashes for ancestor in relative.parents}
    expected_entries = set(hashes) | expected_dirs | {Path(".mythify-owned")}
    visited = 0
    for directory in sorted(expected_dirs):
        path = skill / directory
        try:
            if path.resolve(strict=True) != path or not path.is_dir():
                continue
            with os.scandir(path) as entries:
                for entry in entries:
                    visited += 1
                    relative = directory / entry.name
                    if visited > MAX_SKILL_ENTRIES:
                        return True
                    if relative not in expected_entries:
                        return True
        except (OSError, RuntimeError):
            # Expected files that cannot be read are reported separately.
            continue
    return False


def skill_checks(context, roots, add):
    recorded = context["skills_roots"]
    token = context["token"]
    if not recorded and token:
        add("skills_skipped", "skip", "chat skills", "The selected installation skipped chat skills.")
    elif not recorded:
        add("skills_unrecorded", "skip", "chat skills", "No managed skill roots are recorded for this runtime.")

    roots = dict.fromkeys([*recorded, *roots])
    inspected = {}
    names = context["skill_names"]
    baselines = {name: {} for name in names}
    for key, digest in context["skill_hashes"].items():
        parts = Path(key).parts
        if len(parts) > 1 and parts[0] in baselines and ".." not in parts:
            baselines[parts[0]][Path(*parts[1:])] = digest

    for root in roots:
        required = root in recorded
        kind = file_kind(root)
        if not required and kind == "missing":
            continue
        if kind != "directory":
            add("skill_root_unavailable", "warn", str(root), "Skill root is missing, unreadable, or unsafe.", SKILL_REPAIR)
            continue
        for name in names:
            candidate = root / name
            kind = file_kind(candidate)
            if not required and kind == "missing":
                continue
            if kind != "directory":
                add("skill_unavailable", "warn", str(candidate), "Skill is missing, unreadable, or has a broken link.", SKILL_REPAIR)
                continue
            try:
                skill = candidate.resolve(strict=True)
            except (OSError, RuntimeError):
                add("skill_unavailable", "warn", str(candidate), "Skill directory cannot be resolved.", SKILL_REPAIR)
                continue
            inspected.setdefault((skill, name), []).append((candidate, required))

    for (skill, name), sources in inspected.items():
        for candidate, _ in sources:
            if candidate != skill:
                add("skill_shared", "ok", str(candidate), "Skill uses a shared directory.")
        enforce_owner = any(required for _, required in sources)
        inspect_skill(skill, baselines[name], token, enforce_owner, add)


def json_tokens(text):
    """Yield token spans, consuming comments and strings without restarting inside them."""
    end = 0
    while (match := JSON_TOKENS.search(text, end)) is not None:
        start, end = match.span()
        kind = text[start]
        if kind == '"':
            while (boundary := JSON_STRING_BOUNDARY.search(text, end)) is not None:
                end = boundary.end()
                if text[boundary.start()] == '"':
                    break
                end += 1
            else:
                yield "unfinished", start, len(text)
                return
            kind = "string"
        elif text.startswith("/*", start):
            close = text.find("*/", start + 2)
            if close == -1:
                yield "unfinished", start, len(text)
                return
            end = close + 2
            kind = "comment"
        elif text.startswith("//", start):
            newline = JSON_LINE_END.search(text, start + 2)
            end = newline.start() if newline else len(text)
            kind = "comment"
        elif kind not in "{}[]:,":
            kind = "literal"
        yield kind, start, end


def jsonc(text):
    parts = []
    cursor = 0
    previous = pending_comma = None
    for kind, start, end in json_tokens(text):
        if kind == "unfinished":
            raise ValueError("Unterminated JSONC string or comment")
        if kind == "comment":
            parts.extend((text[cursor:start], " "))
            cursor = end
            continue
        if kind == ",":
            parts.extend((text[cursor:start], ","))
            pending_comma = len(parts) - 1 if previous in ("string", "literal", "}", "]") else None
            cursor = end
        else:
            if kind in ("}", "]") and pending_comma is not None:
                parts[pending_comma] = ""
            pending_comma = None
        previous = kind
    parts.append(text[cursor:])
    return "".join(parts)


def parse_config(data, suffix):
    text = data.decode("utf-8-sig")
    if not text.strip():
        return {}
    if suffix == ".toml":
        value = tomllib.loads(text)
    elif suffix == ".jsonc":
        value = json.loads(jsonc(text).strip() or "{}")
    else:
        value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("Expected a config object")
    return value


def read_config(path):
    return parse_config(bounded(path, MAX_CONFIG_BYTES), path.suffix)


def indicates_mythify(data, suffix):
    """Recognize a server key in a partial config without accepting it as valid."""
    if suffix == ".toml":
        return TOML_MYTHIFY.search(data) is not None
    if b'"mythify"' not in data:
        return False
    text = data.decode("utf-8", errors="replace")
    containers = []
    previous = key = None
    for kind, start, end in json_tokens(text):
        if kind in ("comment", "unfinished", "literal"):
            continue
        token = text[start:end] if kind == "string" else kind
        if token == "{":
            containers.append(key if previous == ":" else None)
        elif token == "[":
            containers.append(None)
        elif token in ("}", "]"):
            if containers:
                containers.pop()
        elif token == ":":
            key = previous
            if key == '"mythify"' and (
                containers[-1:] in (['"mcpServers"'], ['"mcp"'])
                or containers[-2:] == ['"mcp"', '"servers"']
            ):
                return True
        previous = token
    return False


def mapping(value):
    return value if isinstance(value, dict) else {}


def server_entry(config, key="mcpServers"):
    servers = mapping(config.get(key))
    if key == "mcp":
        servers = mapping(servers.get("servers", servers))
    return servers.get("mythify", MISSING)


def transport_entry(entry):
    transport = entry.get("transport")
    return transport if isinstance(transport, dict) else entry


def state_directory(transport):
    env = transport.get("env", transport.get("environment"))
    if isinstance(env, list):
        # Some desktop hosts store env as name/value records and use a separate
        # secret store. Only consider a directly supplied Mythify state path.
        return next(
            (item.get("value") for item in env
             if isinstance(item, dict) and item.get("name") == "MYTHIFY_DIR"),
            MISSING,
        )
    return mapping(env).get("MYTHIFY_DIR", MISSING)


def dynamic_state_path(state):
    return isinstance(state, str) and (
        "$" in state or (state.startswith("~") and state != "~" and not state.startswith("~/"))
    )


def resolved_state_path(state):
    if not isinstance(state, str) or not state or dynamic_state_path(state):
        return None
    try:
        path = Path(state).expanduser()
        return path.resolve() if path.is_absolute() else None
    except (OSError, ValueError, RuntimeError):
        return None


def disabled_by(settings):
    names = settings.get("disabledMcpServers", [])
    disabled_json = settings.get("disabledMcpjsonServers", [])
    policy = mapping(settings.get("mcp"))
    excluded = policy.get("excluded", [])
    allowed = policy.get("allowed")
    return (
        any(isinstance(values, list) and "mythify" in values for values in (names, disabled_json, excluded))
        or (isinstance(allowed, list) and "mythify" not in allowed)
    )


def scoped_entry(config, descriptor, project):
    entry = server_entry(config, descriptor.get("servers", "mcpServers"))
    scope = descriptor.get("scope")
    disabled = disabled_by(config)
    unidentified = False
    local_scope = "{project}" in descriptor["path"]
    if scope == "project_map":
        local = mapping(mapping(config.get("projects")).get(str(project)))
        override = server_entry(local)
        if override is not MISSING:
            entry = override
            local_scope = True
        disabled = disabled or disabled_by(local)
    elif scope == "project_overrides":
        projects = mapping(config.get("projectSettingsOverrides"))
        override = server_entry(mapping(projects.get(str(project))))
        if override is MISSING:
            matches = []
            for item in projects.values():
                candidate = server_entry(mapping(item))
                if not isinstance(candidate, dict):
                    continue
                state = resolved_state_path(state_directory(transport_entry(candidate)))
                if state is not None and state.parent == project:
                    matches.append(candidate)
            if len(matches) == 1:
                override = matches[0]
            else:
                unidentified = bool(projects)
        if isinstance(entry, dict) and isinstance(override, dict):
            if "transport" not in override and "command" not in override and "url" not in override:
                override = {**entry, **override}
        if override is not MISSING:
            entry = override
            local_scope = True
    return entry, disabled, unidentified, local_scope


def command_args(transport):
    command = transport.get("command")
    args = transport.get("args", [])
    if isinstance(command, list) and command:
        command, *args = command
    if not isinstance(command, str) or not command.strip() or "\x00" in command:
        return None, []
    if not isinstance(args, list) or not all(isinstance(arg, str) and "\x00" not in arg for arg in args):
        return None, []
    return command, args


def version_of(path):
    match = VERSION_IN_PATH.search(path.as_posix())
    if match:
        return match[1]
    # Check the conventional CLI script without importing or executing it.
    if path.name == "mythify.py" and path.parent.name == "scripts":
        try:
            match = VERSION_IN_SOURCE.search(bounded(path, MAX_SKILL_BYTES))
        except (OSError, ValueError):
            return None
        if match:
            return match[1].decode("ascii")
    return None


def inspect_entry(entry, disabled, path, context, host, project, add):
    def finding(code, status, message, remedy=""):
        add(code, status, str(path), message, remedy, host=host)

    if not isinstance(entry, dict):
        finding("mcp_entry_invalid", "error", "The Mythify MCP entry must be an object.", MCP_DOCS)
        return
    if disabled or entry.get("enabled") is False or entry.get("disabled") is True:
        finding("mcp_disabled", "warn", "Mythify MCP is configured and disabled.", "Enable the entry in the host if you use MCP.")
        return
    transport = transport_entry(entry)
    kind = transport.get("type", transport.get("transport", "stdio"))
    if kind not in ("stdio", "local") or "url" in transport or "httpUrl" in transport:
        finding("mcp_non_stdio", "skip", "Mythify MCP uses a transport outside the local stdio check.")
        return

    command, args = command_args(transport)
    if command is None:
        finding("mcp_command_invalid", "error", "Mythify MCP needs a valid command and argument list.", MCP_DOCS)
        return
    if "$" in command or command.startswith("~") or ("/" in command and not Path(command).is_absolute()):
        finding("mcp_dynamic_command", "skip", "The host resolves the command at launch.", "Use an absolute command for an offline check.")
        return
    try:
        executable = shutil.which(command)
    except (OSError, ValueError):
        executable = None
    if not executable or file_kind(Path(executable)) != "file":
        finding("mcp_executable_missing", "error", "Mythify MCP executable was not found or is not executable.", MCP_DOCS)
        return

    target = Path(executable)
    command_name = target.name
    if PYTHON_COMMAND.fullmatch(command_name):
        script_arg = next((index for index, arg in enumerate(args) if not arg.startswith("-")), None)
        if (
            script_arg is None
            or Path(args[script_arg]).name != "mythify.py"
            or any(flag.startswith(("-c", "-m")) for flag in args[:script_arg])
        ):
            finding("mcp_command_unverified", "skip", "The configured Python command cannot be verified as Mythify MCP.", MCP_DOCS)
            return
        target = Path(args[script_arg])
        args = args[script_arg + 1:]
        command_name = target.name
        if not target.is_absolute() or "$" in str(target):
            finding("mcp_dynamic_command", "skip", "The host resolves the Python script path at launch.", MCP_DOCS)
            return
        if file_kind(target) != "file":
            finding("mcp_script_missing", "error", "The configured Mythify Python script is missing or unsafe.", MCP_DOCS)
            return
    if command_name in ("mythify", "mythify.py"):
        if args != ["mcp"]:
            finding("mcp_command_invalid", "error", "The Mythify CLI needs exactly the mcp argument.", MCP_DOCS)
            return
    elif command_name == "mythify-mcp":
        if args:
            finding("mcp_command_invalid", "error", "The Mythify MCP launcher needs no arguments.", MCP_DOCS)
            return
    else:
        finding("mcp_command_unverified", "skip", "The configured executable cannot be verified as Mythify MCP.", MCP_DOCS)
        return

    actual = version_of(target)
    if actual is None:
        try:
            match = VERSION_IN_PATH.search(target.resolve(strict=True).as_posix())
        except (OSError, RuntimeError):
            match = None
        if match:
            actual = match[1]
    expected = context.get("version")
    if actual and expected:
        actual_parts = tuple(map(int, actual.split(".")))
        expected_parts = tuple(map(int, expected.split(".")))
        if actual_parts < expected_parts:
            finding("mcp_stale_version", "warn", "The Mythify MCP target is older than the selected runtime.", MCP_DOCS)

    state = state_directory(transport)
    if state is MISSING:
        finding("mcp_state_implicit", "skip", "No MYTHIFY_DIR is configured. The server uses its starting directory.", MCP_DOCS)
        return
    if dynamic_state_path(state):
        finding("mcp_state_dynamic", "skip", "The host resolves MYTHIFY_DIR at launch.", MCP_DOCS)
        return
    state_path = resolved_state_path(state)
    global_store = resolved_state_path(str(Path.home() / ".mythify"))
    if (
        state_path is None
        or (project is not None and state_path.parent != project)
        or state_path == global_store
        or file_kind(state_path) != "directory"
    ):
        finding("mcp_state_invalid", "error", "MYTHIFY_DIR must point to an existing state directory for this configuration's project.", MCP_DOCS)
    else:
        finding("mcp_stdio", "ok", "The configured executable and project state directory are available.")


def check_host(host, project, context, add):
    name, commands, detection, configs = host
    present = (
        any(file_kind(path) != "missing" for path, _ in configs)
        or any(file_kind(path) != "missing" for path in detection)
        or any(shutil.which(command) for command in commands)
    )
    if not present:
        add("host_absent", "skip", name, "Host installation or local configuration was not detected.", host=name)
        return
    add("host_present", "ok", name, "Host installation or local configuration was detected.", host=name)

    assessed = False
    for path, descriptor in configs:
        if file_kind(path) == "missing":
            continue
        data = b""
        try:
            data = regular_prefix(path, MAX_CONFIG_BYTES)
            if len(data) > MAX_CONFIG_BYTES:
                raise ValueError("File exceeds the inspection limit")
            if path.suffix == ".toml" and tomllib is None:
                if indicates_mythify(data, path.suffix):
                    add("mcp_toml_unavailable", "warn", str(path), "TOML inspection needs Python 3.11 or later.", host=name)
                    assessed = True
                continue
            config = parse_config(data, path.suffix)
        except (OSError, ValueError, RecursionError, OverflowError):
            if indicates_mythify(data, path.suffix):
                add("mcp_config_unreadable", "warn", str(path), "A Mythify MCP entry is indicated, but the host configuration could not be read safely.", MCP_DOCS, host=name)
            else:
                add("mcp_config_unreadable", "skip", str(path), "The optional config could not be read safely. No Mythify entry was identifiable.", host=name)
            assessed = True
            continue
        if path.suffix == ".toml":
            descriptor = {**descriptor, "servers": "mcp_servers"}
        entry, disabled, unidentified, local_scope = scoped_entry(config, descriptor, project)
        if entry is not MISSING:
            assessed = True
            inspect_entry(entry, disabled, path, context, name, project if local_scope else None, add)
        elif unidentified:
            assessed = True
            add("mcp_project_unidentified", "skip", str(path), "No project override could be tied to this project's path.", host=name)
    if not assessed:
        add("mcp_unconfigured", "skip", name, "No optional Mythify MCP entry was found.", host=name)


def catalog_paths(catalog, project):
    locations = {"project": project}
    for name, (variable, fallback) in catalog["locations"].items():
        value = os.environ.get(variable) or fallback
        if value is not None:
            locations[name] = Path(value).expanduser()

    def expand(path):
        try:
            return Path(path.format_map(locations)).expanduser()
        except KeyError:
            return None

    roots = [expand(path) for path in catalog["skill_roots"]]
    hosts = []
    for host in catalog["hosts"]:
        detection = [path for item in host["detect"] if (path := expand(item)) is not None]
        configs = [
            (path, entry)
            for entry in host["configs"]
            if (path := expand(entry["path"])) is not None
        ]
        commands = host["commands"]
        if not isinstance(host["name"], str) or not isinstance(commands, list) or not all(
            isinstance(command, str) for command in commands
        ):
            raise ValueError("Invalid host catalog entry")
        hosts.append((host["name"], commands, detection, configs))
    if not hosts or not roots or any(path is None for path in roots):
        raise ValueError("Incomplete host path catalog")
    return roots, hosts


def host_checks(context, add):
    project = context.get("project", Path.cwd()).resolve()
    try:
        catalog = read_config(Path(__file__).with_name("host_paths.json"))
        roots, hosts = catalog_paths(catalog, project)
    except (AttributeError, KeyError, OSError, ValueError, TypeError, RuntimeError):
        add("host_catalog_unavailable", "error", "host_paths.json", "The bundled host path catalog could not be read.")
        return

    skill_checks(context, roots, add)
    for host in hosts:
        check_host(host, project, context, add)
