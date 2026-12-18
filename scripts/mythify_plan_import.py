"""godplans and godaudits plan import for the Mythify CLI.

Reads a `.godplans/PLAN.mdx` or `.godaudits/AUDIT.mdx` artifact and converts its
live checkbox tasks into a Mythify plan whose steps keep each task's exact
verify command under strict step-scoped evidence. Mythify never writes those
artifacts; checkbox flips stay with the executing agent per the artifact's own
embedded rules.
"""

import sys
import uuid
from pathlib import Path

from mythify_campaigns import check_campaign_scope, first_unfinished_step, ordered_campaign
from mythify_godfiles import (
    GODAUDITS_DIR_NAME,
    GODPLANS_DIR_NAME,
    find_godaudits_file,
    find_godplans_file,
    load_god_artifact,
)
from mythify_import_guard import (
    IMPORT_REVISION, import_failure, import_source_path, imported_step, inspect_import_step,
    read_import_source, task_definition,
)
from mythify_io import jsonl_append_anchor
from mythify_path_risk import RECOVERY_RISK_PATHS
from mythify_plans import target_plan_slug

WORKSPACE_DIR_NAME = ".mythify"


def _missing_dependency(*_args, **_kwargs):
    raise RuntimeError("mythify_plan_import dependencies are not configured")


now_iso = _missing_dependency
slugify = _missing_dependency
list_plan_slugs = _missing_dependency
load_plan = _missing_dependency
plan_slug_taken = _missing_dependency
save_plan = _missing_dependency
set_active_slug = _missing_dependency
describe_next_pending = _missing_dependency
fail = _missing_dependency


def configure_plan_import(
    *,
    now_iso_func,
    slugify_func,
    list_plan_slugs_func,
    load_plan_func,
    plan_slug_taken_func,
    save_plan_func,
    set_active_slug_func,
    describe_next_pending_func,
    fail_func,
):
    global now_iso, slugify, list_plan_slugs, load_plan, plan_slug_taken
    global save_plan, set_active_slug, describe_next_pending, fail
    now_iso = now_iso_func
    slugify = slugify_func
    list_plan_slugs = list_plan_slugs_func
    load_plan = load_plan_func
    plan_slug_taken = plan_slug_taken_func
    save_plan = save_plan_func
    set_active_slug = set_active_slug_func
    describe_next_pending = describe_next_pending_func
    fail = fail_func


def project_root_for_workspace(state):
    return state.parent if state.name == WORKSPACE_DIR_NAME else Path.cwd()


def _same_artifact(state, saved_path, source_path):
    saved, requested = import_source_path(saved_path, state=state), Path(source_path)
    if saved.absolute() == requested.absolute():
        return True
    try:
        return saved.samefile(requested)
    except (OSError, ValueError):
        return False


def _existing_import_slug(state, source_kind, source_path):
    for slug in list_plan_slugs(state):
        plan = load_plan(state, slug)
        if plan is None:
            continue
        source = plan.get("source")
        if (
            isinstance(source, dict)
            and source.get("kind") == source_kind
            and isinstance(source.get("path"), str)
            and _same_artifact(state, source["path"], source_path)
        ):
            return slug
    return None


def _resolve_import_artifact(args, root):
    """Resolve (path, source_kind) for plan import; returns (None, error)."""
    source = args.source
    if args.path:
        path = Path(args.path).expanduser()
        if not path.is_file():
            return None, "[FAIL] Artifact not found: {0}".format(path)
    else:
        plan_file = find_godplans_file(root)
        audit_file = find_godaudits_file(root)
        if source == "godplans":
            path = plan_file
        elif source == "godaudits":
            path = audit_file
        elif plan_file is not None and audit_file is not None:
            return None, (
                "[FAIL] Found both a godplans plan and a godaudits audit. "
                "Pass a PATH or --source to choose one."
            )
        else:
            path = plan_file or audit_file
            source = "godplans" if plan_file is not None else source
            source = "godaudits" if plan_file is None and audit_file is not None else source
        if path is None:
            return None, (
                "[FAIL] No godplans or godaudits artifact found under {0}. Run "
                "the /godplans or /godaudits skill first, or pass a PATH.".format(root)
            )
    if source is None:
        lowered = str(path).lower()
        if "plan" in path.name.lower() or GODPLANS_DIR_NAME in lowered:
            source = "godplans"
        elif "audit" in path.name.lower() or GODAUDITS_DIR_NAME in lowered:
            source = "godaudits"
        else:
            return None, (
                "[FAIL] Cannot infer the artifact kind from {0}. Pass --source "
                "godplans or --source godaudits.".format(path)
            )
    return (path, source), None


def _refresh_step(args, plan):
    steps = [step for step in plan["steps"] if isinstance(step, dict)]
    if args.step is not None:
        matching = [step for step in steps if step.get("id") == args.step]
        return matching[0] if len(matching) == 1 and imported_step(plan, matching[0]) else None
    unfinished = [step for step in steps if step.get("status") not in ("completed", "skipped")]
    active = [step for step in unfinished if step.get("status") == "in_progress"]
    imports = [step for step in (active or unfinished[:1]) if imported_step(plan, step)]
    if len(imports) > 1:
        fail("[FAIL] Multiple imported steps are in progress. Use --step ID to select one to refresh.")
        return None
    return imports[0] if imports else None


def _reopen_step(step):
    history_key = ("previous_import_completions" if step["status"] == "completed"
                   else "previous_import_attempts")
    step.setdefault(history_key, []).append({
        key: value for key, value in step.items()
        if key not in ("previous_import_completions", "previous_import_attempts")
    })
    risk = step.get("risk")
    if isinstance(risk, dict) and risk.get("level") == "high" and risk.get("paths"):
        step[RECOVERY_RISK_PATHS] = risk["paths"]
    for key in ("risk", "risk_gate_waived", "strict_gate_waived", "human_input",
                "verification_attempt", "started_at", "started_commit"):
        step.pop(key, None)
    step.update(status="pending", result=None)


def _renew_evidence(step, stamp, anchor):
    step.update(updated_at=stamp, verification_anchor=anchor)
    step.pop("verification_cursor", None)
    step[IMPORT_REVISION] = uuid.uuid4().hex


def _reopen_ordered_suffix(state, plan, selected, issue, human_input, stamp, anchor):
    first_unfinished_step(plan)
    # Reopening changes which step owns future work. Require the worktree to
    # match the existing checkpoint before interrupting any in-progress step.
    check_campaign_scope(state, plan, None)
    reopened = []
    for step in plan["steps"][plan["steps"].index(selected):]:
        if step.get("status") != "pending" or step.get("verification_attempt") or step.get("started_at"):
            _reopen_step(step)
            _renew_evidence(step, stamp, anchor)
            reopened.append(step["id"])
    plan["campaign"].setdefault("import_recoveries", []).append({
        "human_input": human_input,
        "timestamp": stamp,
        "source_id": selected["source_id"],
        "definition_digest": issue["definition_digest"],
        "reopened_step_ids": reopened,
    })
    return reopened


def refresh_plan_import(args, state):
    if args.path or args.source or args.name:
        fail("[FAIL] --refresh reads the selected plan's saved artifact. Use --plan NAME to select a plan.")
        return 1
    human_input = getattr(args, "human_input", None)
    if human_input is not None and (args.step is None or not human_input.strip()):
        fail("[FAIL] --human-input requires --step ID and the person's own words authorizing recovery.")
        return 1
    slug = target_plan_slug(state, args.plan)
    plan = load_plan(state, slug) if slug else None
    if plan is None:
        fail("[FAIL] No selected plan was found. Pass --plan NAME or select an active plan.")
        return 1
    step = _refresh_step(args, plan)
    if step is None:
        fail("[FAIL] No single imported step was selected in plan {0}. Use --step ID.".format(slug))
        return 1

    digest = read_import_source(plan, state=state)
    definition, issue = inspect_import_step(plan, step, digest)
    if definition is None:
        fail(import_failure(issue))
        return 1
    completed = step.get("status") == "completed"
    ordered_recovery = completed and bool(issue) and ordered_campaign(plan)
    if human_input is not None and not ordered_recovery:
        fail("[FAIL] --human-input applies only when reopening a changed completed ordered step.")
        return 1
    if ordered_recovery and human_input is None:
        fail(import_failure(issue))
        return 1
    if not issue:
        print("[OK] The selected imported requirements are current in plan {0}.".format(slug))
        return 0

    stamp = now_iso()
    anchor = jsonl_append_anchor(state / "verifications.jsonl")
    reopened = []
    if ordered_recovery:
        reopened = _reopen_ordered_suffix(state, plan, step, issue, human_input.strip(), stamp, anchor)
    elif completed:
        _reopen_step(step)
    if step.get("verify_command") != definition["verify_command"] and "test_drop_partial" in step:
        step.setdefault("previous_test_drop_partials", []).append(step.pop("test_drop_partial"))
    step.update(definition)
    if not ordered_recovery:
        _renew_evidence(step, stamp, anchor)
    plan["last_updated"] = stamp
    save_plan(state, slug, plan)
    if reopened:
        print("[OK] Reopened ordered step(s) {0} and preserved the campaign checkpoint.".format(
            ", ".join(str(step_id) for step_id in reopened)))
    print("[OK] Refreshed imported task {0} in plan {1}. "
          "Inspect the current requirements with plan show. Review and authorize the "
          "current verifier before running plan verify.".format(step["source_id"], slug))
    return 0


def _stored_source_path(path, state):
    if state.name != WORKSPACE_DIR_NAME:
        return str(path)
    try:
        relative = path.resolve().relative_to(state.parent.resolve())
    except (OSError, RuntimeError, ValueError):
        return str(path)
    return str(relative)


def cmd_plan_import(args, state):
    if getattr(args, "refresh", False):
        return refresh_plan_import(args, state)
    if (getattr(args, "plan", None) or getattr(args, "step", None) is not None
            or getattr(args, "human_input", None) is not None):
        fail("[FAIL] --plan, --step, and --human-input apply to --refresh.")
        return 1
    root = project_root_for_workspace(state)
    resolved, error = _resolve_import_artifact(args, root)
    if error:
        fail(error)
        return 1
    path, source = resolved
    path = path.absolute()
    digest = load_god_artifact(path, source, strict=True)
    if digest.get("load_error"):
        fail(
            "[FAIL] Cannot import {0}: {1} ({2}).".format(
                path, digest["status"], digest.get("detail", "")
            )
        )
        return 1
    live_tasks = [task for task in digest["tasks"] if not task["superseded"]]
    if not live_tasks:
        fail("[FAIL] No importable tasks found in {0}.".format(path))
        return 1
    existing = _existing_import_slug(state, source, str(path))
    if existing and not args.name:
        fail(
            "[FAIL] {0} was already imported as plan {1}. Archive that plan "
            "first, or pass --name to import a fresh copy.".format(path.name, existing)
        )
        return 1
    base = slugify(args.name) if args.name else (
        (slugify(digest.get("name") or "") or "imported") + "-" + source
    )
    slug = base or "imported-" + source
    suffix = 2
    while plan_slug_taken(state, slug):
        slug = "{0}-{1}".format(base, suffix)
        suffix += 1
    stamp = now_iso()
    steps = []
    for index, task in enumerate(live_tasks):
        # A checked box is the artifact's claim, not executed evidence, so a
        # checked task imports pending and completes only through the strict
        # gate, like every other step.
        step = {
            "id": index + 1,
            "title": "{0} {1}".format(task["id"], task["title"]).strip(),
            **task_definition(task),
            "status": "pending",
            "result": (
                "checked in {0}; re-verify".format(path.name)
                if task["checked"]
                else None
            ),
            "source_id": task["id"],
            IMPORT_REVISION: uuid.uuid4().hex,
            "wave": task.get("wave", ""),
            "phase": task.get("phase_title", ""),
            "updated_at": stamp,
        }
        if task.get("depends_on"):
            step["depends_on"] = task["depends_on"]
        if task.get("fixes"):
            step["fixes"] = task["fixes"]
        if task["checked"]:
            step["artifact_checked"] = True
        steps.append(step)
    plan = {
        "name": slug,
        "goal": "Execute {0} tasks from {1}".format(source, path.name),
        "steps": steps,
        "created": stamp,
        "last_updated": stamp,
        "verification_anchor": jsonl_append_anchor(state / "verifications.jsonl"),
        "strict_context": True,
        "source": {
            "kind": source,
            "path": _stored_source_path(path, state),
            "version": digest.get("plan_version") or digest.get("audit_version"),
            "imported_at": stamp,
        },
    }
    save_plan(state, slug, plan)
    set_active_slug(state, slug)
    checked = sum(1 for step in steps if step.get("artifact_checked"))
    print(
        "[OK] Imported {0} tasks from {1} into plan {2} as pending steps. "
        "Active plan set to {2}.".format(len(steps), path.name, slug)
    )
    if checked:
        print(
            "{0} task(s) are checked in {1}, which is not executed evidence: "
            "each still completes only after its verify command passes while "
            "the step is in progress.".format(checked, path.name)
        )
    unverifiable = [step["source_id"] for step in steps if not (step.get("verify_command") or "").strip()]
    if unverifiable:
        print(
            "[WARN] {0} task(s) in {1} have no Verify command: {2}. Add a "
            "Verify line to the artifact and refresh the corresponding step "
            "before verification or completion.".format(len(unverifiable), path.name, ", ".join(unverifiable)),
            file=sys.stderr,
        )
    if digest.get("counter_drift"):
        print(
            "[WARN] Frontmatter counters disagree with the checkboxes in {0}; "
            "the checkboxes were trusted.".format(path.name)
        )
    print(
        "Checkbox flips in the artifact stay with the executing agent per its "
        "embedded rules; Mythify holds the evidence trail. Complete the step "
        "first, then flip the box: the artifact is part of the fingerprinted "
        "worktree, so editing it between the check and the completion makes "
        "the evidence stale."
    )
    print(describe_next_pending(plan))
    return 0
