"""Read the current contract for a step imported from an upstream artifact."""

import hashlib
import json
import shlex
from pathlib import Path

from mythify_evidence_guard import noop_verifier_reason
from mythify_godfiles import load_god_artifact
from mythify_plans import load_plan
from mythify_provenance import project_root_for_state

SOURCE_KINDS = ("godplans", "godaudits")
IMPORT_REVISION = "import_revision"


def imported_step(plan, step):
    source = plan.get("source")
    return (
        isinstance(source, dict) and source.get("kind") in SOURCE_KINDS
        and "source_id" in step
    )


def task_definition(task):
    return {
        "success_criteria": task.get("acceptance") or "verify command passes",
        "verify_command": task.get("verify_command") or "",
    }


def _issue(plan, step, reason, detail, changed_fields=()):
    source_id = step.get("source_id")
    path = plan["source"].get("path")
    campaign = plan.get("campaign")
    completed_ordered = (
        step.get("status") == "completed" and isinstance(campaign, dict)
        and ("ordered" in campaign or "scope" in campaign)
    )
    name = shlex.quote(str(plan.get("name") or ""))
    step_id = step.get("id")
    if reason == "task_changed" and completed_ordered:
        remedy = (
            "To preserve ordered campaign history, review the requirements and get the owner's "
            "approval to reopen this step and later attempts. Record the person's words with "
            "mythify plan import --refresh --plan {0} --step {1} --human-input TEXT. "
            "Review and authorize the current verifier before running plan verify."
        ).format(name, step_id)
    elif reason == "task_changed":
        remedy = (
            "Review the current requirements, then run mythify plan import --refresh "
            "--plan {0} --step {1}. Review and authorize the current verifier before "
            "running plan verify."
        ).format(name, step_id)
    elif step.get("status") == "completed" and not completed_ordered:
        remedy = (
            "Resolve the task in its upstream artifact. If the owner retires the task and "
            "authorizes skipping it locally, run mythify step {0} skipped --plan {1}."
        ).format(step_id, name)
    else:
        remedy = "Resolve the task's source in the artifact before continuing."
    return {
        "reason": reason,
        "message": "Imported task {0} {1}. Its saved evidence cannot advance this step.".format(
            source_id, detail),
        "source_id": source_id,
        "source_path": path,
        "changed_fields": list(changed_fields),
        "next": remedy,
    }


def import_source_path(path, *, state=None):
    candidate = Path(path)
    if not candidate.is_absolute() and state is not None:
        candidate = project_root_for_state(state) / candidate
    return candidate


def read_import_source(plan, *, state=None):
    """Load a regular UTF-8 artifact without writes."""
    path = plan["source"].get("path")
    if not isinstance(path, str) or not path:
        return {"load_error": True, "status": "unreadable"}
    return load_god_artifact(import_source_path(path, state=state), plan["source"]["kind"], strict=True)


def inspect_import_step(plan, step, digest):
    """Return (current definition, issue) for a saved imported task."""
    if digest.get("load_error"):
        if digest["status"] == "missing":
            issue = _issue(plan, step, "source_missing", "source file is missing")
        else:
            issue = _issue(plan, step, "source_unreadable", "source file could not be inspected")
        return None, issue
    source_id = step.get("source_id")
    matches = [task for task in digest["tasks"] if task["id"] == source_id]
    if not matches:
        return None, _issue(plan, step, "task_missing", "is missing from its source")
    if len(matches) != 1:
        return None, _issue(plan, step, "task_duplicate", "has duplicate IDs in its source")
    task = matches[0]
    if task["superseded"]:
        return None, _issue(plan, step, "task_superseded", "was superseded in its source")
    definition = task_definition(task)
    command = definition["verify_command"]
    if task.get("ambiguous_fields"):
        return None, _issue(
            plan, step, "task_unverifiable", "has conflicting Acceptance or Verify fields",
            task["ambiguous_fields"])
    if not command or "\0" in command or noop_verifier_reason(command):
        return None, _issue(
            plan, step, "task_unverifiable", "has no usable Verify command", ("verify_command",))
    changed = [field for field, value in definition.items() if step.get(field) != value]
    if not changed:
        return definition, None
    issue = _issue(
        plan, step, "task_changed",
        "changed upstream ({0})".format(", ".join(changed)), changed,
    )
    encoded = json.dumps(definition, sort_keys=True).encode("utf-8")
    issue["definition_digest"] = hashlib.sha256(encoded).hexdigest()
    return definition, issue


def import_issue(plan, step, *, state=None):
    """Return a JSON-safe issue for an imported step, or None if it is current."""
    if not imported_step(plan, step):
        return None
    return inspect_import_step(plan, step, read_import_source(plan, state=state))[1]


def first_import_issue(plan, current=None, *, state=None):
    """Read one artifact for the completed requirements and optional current step."""
    steps = [
        step for step in plan["steps"] if isinstance(step, dict)
        and (step is current or step.get("status") == "completed") and imported_step(plan, step)
    ]
    if steps:
        digest = read_import_source(plan, state=state)
        for step in steps:
            _definition, issue = inspect_import_step(plan, step, digest)
            if issue:
                return step, issue
    return None, None


def completed_import_issue(plan, *, state=None):
    return first_import_issue(plan, state=state)


def import_failure(issue):
    return "[FAIL] {0} {1}".format(issue["message"], issue["next"])


def verification_contract(state, context):
    """Resolve imported step context immediately before command dispatch."""
    slug = context.get("plan")
    if not slug:
        return None, None
    plan = load_plan(state, slug)
    if plan is not None:
        for step in plan["steps"]:
            if step.get("id") == context.get("step_id") and (
                imported_step(plan, step) or step.get(IMPORT_REVISION)
            ):
                return step, import_issue(plan, step, state=state)
    return None, None
