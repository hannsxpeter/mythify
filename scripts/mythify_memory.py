"""Memory and lesson stores plus command handlers for the Mythify CLI."""

from __future__ import annotations

import hashlib
import json
import re
import sys
import uuid
from pathlib import Path

from mythify_io import jsonl_file_lock, read_json, write_json_atomic

WORKSPACE_DIR_NAME = ".mythify"
MEMORY_CATEGORIES = ("fact", "decision", "discovery", "state")
MEMORY_DEFAULT_CATEGORY = "fact"
LESSON_ID = re.compile(r"[A-Za-z0-9_.-]{1,80}")
LESSON_STATUSES = ("proposed", "accepted", "disabled", "superseded")
MEMORY_CLEAR_CLI_REFUSAL = (
    "[FAIL] Refusing to clear memory: pass KEY to remove a single entry, or "
    "--all to clear every entry."
)


def _missing_dependency(*_args, **_kwargs):
    raise RuntimeError("mythify_memory dependencies are not configured")


now_iso = _missing_dependency
now_stamp = _missing_dependency
slugify = _missing_dependency


def fail(message):
    print(message, file=sys.stderr)


def configure_memory_store(
    *,
    now_iso_func=None,
    now_stamp_func=None,
    slugify_func=None,
    fail_func=None,
):
    global now_iso, now_stamp, slugify, fail
    if now_iso_func is not None:
        now_iso = now_iso_func
    if now_stamp_func is not None:
        now_stamp = now_stamp_func
    if slugify_func is not None:
        slugify = slugify_func
    if fail_func is not None:
        fail = fail_func


def global_lessons_dir():
    return Path.home() / WORKSPACE_DIR_NAME / "lessons"


# ---------------------------------------------------------------------------
# Memory store
# ---------------------------------------------------------------------------

def default_memory():
    stamp = now_iso()
    return {
        "entries": [],
        "metadata": {"created": stamp, "last_updated": stamp, "total_entries": 0},
    }


def load_memory(state):
    memory = read_json(state / "memory.json", None)
    if not isinstance(memory, dict) or not isinstance(memory.get("entries"), list):
        memory = default_memory()
    if not isinstance(memory.get("metadata"), dict):
        memory["metadata"] = default_memory()["metadata"]
    return memory


def save_memory(state, memory):
    memory["metadata"]["last_updated"] = now_iso()
    memory["metadata"]["total_entries"] = len(memory["entries"])
    write_json_atomic(state / "memory.json", memory)


# ---------------------------------------------------------------------------
# Lesson store
# ---------------------------------------------------------------------------

def lesson_filename(title, lesson_id):
    base = slugify(title)[:50] or "lesson"
    return "{0}-{1}-{2}.json".format(base, now_stamp(), lesson_id)


def write_lesson(directory, title, detail, tags, **metadata):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    lesson_id = "l-" + uuid.uuid4().hex
    record = {
        "id": lesson_id, "title": title, "detail": detail, "tags": list(tags),
        "created": now_iso(), "status": "proposed", **metadata,
    }
    path = directory / lesson_filename(title, lesson_id)
    write_json_atomic(path, record)
    return path


def _lesson_files(directory, scope_label):
    directory = Path(directory)
    if not directory.is_dir():
        return
    for path in sorted(directory.glob("*.json")):
        try:
            if path.resolve() != directory.resolve() / path.name:
                continue
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, RuntimeError, ValueError):
            continue
        if not isinstance(record, dict) or record.get("title") is None:
            continue
        if not isinstance(record.get("id"), str) or not LESSON_ID.fullmatch(record["id"]):
            identifier = "{0}/{1}".format(scope_label, path.name)
            record["id"] = "l-" + hashlib.sha256(identifier.encode("utf-8")).hexdigest()[:32]
        if record.get("status") not in LESSON_STATUSES:
            record["status"] = "proposed"
        yield path, record


def load_lessons(directory, scope_label):
    return [(scope_label, record) for _, record in _lesson_files(directory, scope_label)]


def cmd_memory_set(args, state):
    memory = load_memory(state)
    stamp = now_iso()
    for entry in memory["entries"]:
        if entry.get("key") == args.key:
            entry["value"] = args.value
            entry["category"] = args.category
            entry["timestamp"] = stamp
            break
    else:
        memory["entries"].append(
            {
                "key": args.key,
                "value": args.value,
                "category": args.category,
                "timestamp": stamp,
            }
        )
    save_memory(state, memory)
    print("[OK] Stored memory entry: {0} (category: {1})".format(args.key, args.category))
    return 0


def cmd_memory_get(args, state):
    memory = load_memory(state)
    entries = memory["entries"]
    if not entries:
        print("No memory entries yet.")
        return 0
    query = (args.query or "").lower()
    matches = []
    for entry in entries:
        if args.category and entry.get("category") != args.category:
            continue
        if query:
            haystack = (
                str(entry.get("key", "")).lower() + "\n" + str(entry.get("value", "")).lower()
            )
            if query not in haystack:
                continue
        matches.append(entry)
    if not matches:
        print("No matching memory entries.")
        return 0
    print("[OK] Memory entries ({0}):".format(len(matches)))
    for entry in matches:
        print(
            "  [{0}] {1} = {2} ({3})".format(
                entry.get("category"), entry.get("key"), entry.get("value"),
                entry.get("timestamp"),
            )
        )
    return 0


def cmd_memory_clear(args, state):
    if not args.key and not args.clear_all:
        fail(MEMORY_CLEAR_CLI_REFUSAL)
        return 1
    memory = load_memory(state)
    if args.clear_all:
        removed = len(memory["entries"])
        memory["entries"] = []
        save_memory(state, memory)
        print("[OK] Cleared all memory entries ({0} removed).".format(removed))
        return 0
    before = len(memory["entries"])
    memory["entries"] = [e for e in memory["entries"] if e.get("key") != args.key]
    if len(memory["entries"]) == before:
        print("[WARN] No memory entry with key: {0}".format(args.key))
        return 0
    save_memory(state, memory)
    print("[OK] Cleared memory entry: {0}".format(args.key))
    return 0


def _check_acceptance(state, record):
    from mythify_learning import check_lesson_evidence

    if record["status"] == "accepted" and not any(
        row["verified"] for row in check_lesson_evidence(state, record)
    ):
        raise ValueError("Accepting a lesson requires intact evidence from a passing executed check.")


def cmd_lesson_add(args, state):
    from mythify_learning import capture_lesson_evidence

    tags = [tag.strip() for tag in (args.tags or "").split(",") if tag.strip()]
    scope = "global" if args.global_scope else "project"
    directory = global_lessons_dir() if args.global_scope else state / "lessons"
    metadata = {
        key: value for key, value in {
            "original_words": args.original_words, "rule": args.rule,
            "applicability": args.applicability, "plan": args.plan, "step_id": args.step,
            "status": args.status,
        }.items() if value is not None
    }
    try:
        if args.global_scope and (args.plan is not None or args.step is not None or args.evidence):
            raise ValueError("Global lessons cannot reference a project's plans, steps, or checks.")
        evidence = capture_lesson_evidence(state, args.evidence, args.plan, args.step)
        if evidence:
            metadata["evidence"] = evidence
        _check_acceptance(state, metadata)
    except ValueError as exc:
        fail("[FAIL] " + str(exc))
        return 1
    path = write_lesson(directory, args.title, args.detail, tags, **metadata)
    print("[OK] Lesson recorded ({0}): {1}".format(scope, args.title))
    print("Lesson ID: " + "l-" + path.stem.rsplit("-l-", 1)[-1])
    return 0


def cmd_lesson_status(args, state):
    """Update only the explicitly identified project lesson."""
    from mythify_learning import capture_lesson_evidence

    directory = state / "lessons"
    try:
        with jsonl_file_lock(directory):
            matches = [(path, row) for path, row in _lesson_files(directory, "project") if row["id"] == args.id]
            if len(matches) != 1:
                raise ValueError("Expected one project lesson with ID {0}.".format(args.id))
            path, record = matches[0]
            if args.evidence:
                record["evidence"] = capture_lesson_evidence(
                    state, args.evidence, record.get("plan"), record.get("step_id"),
                )
            record["status"] = args.status
            _check_acceptance(state, record)
            record["updated"] = now_iso()
            write_json_atomic(path, record)
    except (ValueError, TimeoutError) as exc:
        fail("[FAIL] " + str(exc))
        return 1
    print("[OK] Lesson {0} is {1}.".format(args.id, args.status))
    return 0


def cmd_lesson_list(args, state):
    items = []
    if args.scope in ("project", "all"):
        items.extend(load_lessons(state / "lessons", "project"))
    if args.scope in ("global", "all"):
        items.extend(load_lessons(global_lessons_dir(), "global"))
    if args.tag:
        items = [(scope, row) for scope, row in items if args.tag in (row.get("tags") or [])]
    if args.status:
        items = [(scope, row) for scope, row in items if row["status"] == args.status]
    items.sort(key=lambda item: str(item[1].get("created", "")))
    if args.json_output:
        print(json.dumps([{**row, "scope": scope} for scope, row in items], indent=2))
        return 0
    if not items:
        print("No lessons recorded.")
        return 0
    print("[OK] Lessons ({0}):".format(len(items)))
    for scope, row in items:
        line = "  ({0}) {1}: {2}".format(scope, row.get("title"), row.get("detail"))
        tags = row.get("tags") or []
        if tags:
            line += " [tags: {0}]".format(", ".join(tags))
        line += " [{0}, {1}]".format(row["status"], row["id"])
        if row.get("plan"):
            line += " [plan: " + row["plan"]
            if row.get("step_id") is not None:
                line += "#{0}".format(row["step_id"])
            line += "]"
        print(line)
    return 0
