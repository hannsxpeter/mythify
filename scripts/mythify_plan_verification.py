"""Prepare and run the verifier attached to a specific plan step."""

import os

from mythify_campaigns import check_campaign_scope, ordered_campaign, require_ordered_step
from mythify_checks import run_check, step_check
from mythify_evidence_guard import run_disabled
from mythify_import_guard import IMPORT_REVISION, import_failure, import_issue, imported_step
from mythify_plans import load_plan, plan_transaction, save_plan, target_plan_slug
from mythify_runtime_helpers import now_iso
from mythify_step_gate import malformed_partial_message

_deps = {}


def configure_plan_verification(**deps):
    _deps.clear()
    _deps.update(deps)


def cmd_plan_verify(args, state):
    """Run a step's own verify command and record the evidence scoped to it.

    This is the executable half of the evidence spine: a step that carries a
    verify_command can prove its own definition of done. On success the step's
    strict-evidence gate is satisfied, so `step ID completed` will pass.
    """
    if run_disabled(os.environ):
        _deps["fail"](_deps["disabled_message"])
        return 2
    try:
        step_id = int(args.id)
    except ValueError:
        _deps["fail"]("[FAIL] Invalid step id: {0}. Step ids are integers.".format(args.id))
        return 1
    with plan_transaction(state):
        prepared = prepare_plan_verification(args, state, step_id)
    if prepared is None:
        return 1
    command, context, check = prepared
    claim = "step {0}: {1}".format(step_id, context.get("step_title", ""))
    if check:
        record, code = run_check(
            state, check, claim, args.timeout, context, getattr(args, "reuse", False),
            files=getattr(args, "files", None),
        )
        if record is None:
            return code
    else:
        record = _deps["execute"](
            state, command, claim, args.timeout, context, reuse=getattr(args, "reuse", False)
        )
    if record.get("campaign_refusal"):
        _deps["fail"]("[FAIL] " + record["campaign_refusal"])
        return 1
    if record["verified"]:
        print(
            "[OK] VERIFIED step {0}: {1} (exit 0, {2:.2f}s)".format(
                step_id, command, record["duration_seconds"]
            )
        )
        print("Next: mythify step {0} completed \"verify run exit 0\"".format(step_id))
        return 0
    print(
        "[FAIL] UNVERIFIED step {0}: {1} (exit {2}, {3:.2f}s)".format(
            step_id, command, record["exit_code"], record["duration_seconds"]
        )
    )
    if record["stdout_tail"]:
        print("--- stdout (tail) ---")
        print(record["stdout_tail"])
    if record["stderr_tail"]:
        print("--- stderr (tail) ---")
        print(record["stderr_tail"])
    return 2


def prepare_plan_verification(args, state, step_id):
    slug = target_plan_slug(state, args.plan)
    if slug is None:
        _deps["fail"]("[FAIL] No active plan. Create one with: plan create GOAL")
        return None
    plan = load_plan(state, slug)
    if plan is None:
        _deps["fail"]("[FAIL] Plan not found: {0}".format(slug))
        return None
    ordered = ordered_campaign(plan)
    step = next((candidate for candidate in plan["steps"] if candidate.get("id") == step_id), None)
    if step is None:
        _deps["fail"]("[FAIL] Step {0} not found in plan {1}.".format(step_id, slug))
        return None
    issue = import_issue(plan, step, state=state)
    if issue:
        _deps["fail"](import_failure(issue))
        return None
    problem = malformed_partial_message(step)
    if problem:
        # Fail closed before the step is opened or any verifier is dispatched.
        _deps["fail"](problem)
        return None
    if ordered:
        require_ordered_step(plan, step)
        check_campaign_scope(state, plan, None if step["status"] == "pending" else step)
    command = (step.get("verify_command") or "").strip()
    if not command:
        _deps["fail"](
            "[FAIL] Step {0} has no verify_command. Add one with "
            "plan add-step --verify, or run verify run manually.".format(step_id)
        )
        return None
    check = step_check(step)
    if getattr(args, "files", None) and check is None:
        _deps["fail"]("[FAIL] --files only applies to a step whose verifier is a named check (@NAME); "
             "step {0} stores a literal command. Nothing was run.".format(step_id))
        return None
    if step["status"] != "completed" and (not ordered or step["status"] != "in_progress"):
        _deps["open_step"](state, step, ordered)
        step["status"] = "in_progress"
        step["updated_at"] = now_iso()
        plan["last_updated"] = step["updated_at"]
        save_plan(state, slug, plan)
    context = {
        "plan": slug,
        "step_id": step_id,
        "step_title": step.get("title"),
        "step_status": "in_progress",
    }
    if ordered:
        context.update(_plan_verify=True, _attempt=step.get("verification_attempt"))
    if imported_step(plan, step):
        context.update(_import_verify=True, import_revision=step.get(IMPORT_REVISION))
    return command, context, check
