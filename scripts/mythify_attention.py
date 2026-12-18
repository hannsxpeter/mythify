"""Read the current plan's next action from its existing completion rules."""

import shlex

from mythify_campaigns import (
    CampaignPolicyError, CampaignScopeViolation, campaign_metadata, check_campaign_scope,
    first_unfinished_step, ordered_campaign,
)
from mythify_gate import _plan_to_judge
from mythify_io import read_jsonl_since
from mythify_lineage import revision_digest
from mythify_plans import UnsafePlanPath
from mythify_review_cover import review_covers_current_source
from mythify_step_gate import (
    evaluate_step_evidence, strict_step_evidence_enabled, verification_record_passed,
)


def _view(action, reason, message, *, slug=None, step=None, source_id=None,
          records=(), verify_command=None, next_command=None, revision=None, review=None,
          current_criteria=True, failing_streak=0):
    step = step or {}
    records = [record for record in records if record is not None]
    view = {
        "action": action,
        "reason": reason,
        "message": message,
        "plan": slug,
        "step": step.get("id"),
        "source_id": source_id or step.get("source_id"),
        "criteria": (step.get("success_criteria") or "") if current_criteria else None,
        "evidence_ids": [record["id"] for record in records if record.get("id")],
        "failed_command_streak": failing_streak,
        "verify_command": verify_command,
        "next_command": next_command,
    }
    view["fingerprint"] = revision_digest({
        "view": view,
        "attempt": [step.get(key) for key in (
            "status", "updated_at", "started_at", "verification_anchor", "verify_command", "import_revision",
        )],
        "evidence": [revision_digest(record) for record in records],
        "revision": revision,
        "review": review,
    })
    return view


def _current_step(plan, ordered):
    if ordered:
        return first_unfinished_step(plan)
    steps = plan["steps"]
    if any(not isinstance(step, dict) or type(step.get("id")) is not int for step in steps):
        raise CampaignPolicyError("Plan step metadata is unreadable.")
    in_progress = [step for step in steps if step.get("status") == "in_progress"]
    return next(iter(in_progress), None) or next(
        (step for step in steps if step.get("status") in ("pending", "failed")), None
    )


def _import_attention(state, slug, plan, step, ordered):
    from mythify_import_guard import first_import_issue

    current, issue = first_import_issue(plan, step, state=state)
    if issue:
        if issue["reason"] != "task_changed":
            return _view(
                "recover", issue["reason"], issue["message"] + " " + issue["next"],
                slug=slug, step=current, source_id=issue.get("source_id"), revision=issue,
                current_criteria=False,
            )
        complete = current.get("status") == "completed"
        command = "mythify plan import --refresh --plan {0} --step {1}".format(
            shlex.quote(slug), current["id"])
        if complete and ordered:
            return _view(
                "ask_human", issue["reason"], issue["message"] + " " + issue["next"],
                slug=slug, step=current, source_id=issue.get("source_id"), revision=issue,
                current_criteria=False,
            )
        return _view(
            "recover", issue["reason"], issue["message"], slug=slug, step=current,
            source_id=issue.get("source_id"), revision=issue, next_command=command,
            current_criteria=False,
        )
    return None


def _step_failure_streak(state, plan, step, failed):
    """Look beyond the latest verification attempt to the start of this step."""
    since = step.get("started_at") or plan.get("created", "")
    check = failed.get("check")
    found = False
    streak = 0
    for record in reversed(read_jsonl_since(state / "verifications.jsonl", since)):
        if not found:
            found = record == failed
            if not found:
                continue
        if record.get("kind") != "executed":
            continue
        if any(record.get(key) != failed.get(key) for key in (
            "plan", "step_id", "import_revision", "outcome", "map", "ticket", "review"
        )):
            continue
        if check:
            if (record.get("check"), record.get("check_template")) != (check, failed.get("check_template")):
                continue
        elif record.get("command") != failed.get("command"):
            continue
        if verification_record_passed(record):
            break
        streak += 1
    return streak or 1


def _evidence_attention(state, slug, plan, step, verdict):
    step_id = step["id"]
    stored = step.get("verify_command") or None
    plan_arg = " --plan " + shlex.quote(slug)
    verify = (
        "mythify plan verify {0}{1}".format(step_id, plan_arg) if stored else
        'mythify verify run "COMMAND" --claim "step {0}"'.format(step_id)
    )
    passing = verdict["satisfying"]
    failing, diagnostic = verdict["failing"], verdict["diagnostic"]
    current = {
        "slug": slug, "step": step, "verify_command": stored,
        "records": (passing, failing, diagnostic),
    }
    if failing is not None:
        streak = _step_failure_streak(state, plan, step, failing)
        outcome = failing.get("outcome")
        if outcome:
            command = "mythify outcome status " + shlex.quote(str(outcome))
            remedy = " Inspect the outcome status and its configured stopping rules."
        elif streak >= 2:
            command = "mythify history --json"
            remedy = (
                " Review the {0} consecutive failures before another attempt. Ask the person "
                "if the success criterion needs to change.".format(streak)
            )
        else:
            command = "mythify history --json"
            remedy = " Inspect the failure and fix the cause before re-running it with current authorization."
        message = "The current verifier for plan {0} step {1} exited {2}.".format(
            slug, step_id, failing.get("exit_code"))
        return _view(
            "recover", "verifier_failed", message + remedy, next_command=command,
            failing_streak=streak, **current,
        )
    if verdict["moved"]:
        return _view(
            "verify", "evidence_stale",
            "The passing run predates current source ({0}). Check authorization and "
            "re-run the step verifier.".format(verdict["moved"]),
            next_command=verify, **current,
        )
    if verdict["zero_tests"] or verdict["partial_blocked"] or (
        verdict["test_drop"] and verdict["strict_context"]
    ):
        reason = "zero_tests" if verdict["zero_tests"] else "test_floor_unmet"
        message = ("The passing run executed zero tests. Restore coverage and re-run it."
                   if reason == "zero_tests" else
                   "The run has not restored the step's test floor. Restore the tests and re-run it.")
        return _view("recover", reason, message, next_command=verify, **current)
    if passing is None:
        reason = "verification_required"
        message = "Record current passing evidence for step {0}. Check authorization before running the verifier."
        if verdict["named_check_changed"]:
            reason = "named_check_changed"
            message = "The named check for step {0} changed. Check authorization and run its current definition."
        return _view("verify", reason, message.format(step_id), next_command=verify, **current)
    risk = verdict["risk"]
    if risk and risk["level"] == "high" and not risk["waived"]:
        review = risk["review"] or review_covers_current_source(state)
        if review is None:
            return _view(
                "review", "covering_review_required",
                "This step changed high-risk paths. Obtain an independent review of the current source.",
                next_command="mythify prompt review", **current,
            )
        return _view(
            "ask_human", "human_approval_required",
            "Review {0} covers the current source. Ask the person for their approval of the change.".format(
                review), review=review, **current,
        )
    if verdict["ok"]:
        return _view(
            "complete", "step_verified", "Current evidence supports completing step {0}.".format(step_id),
            next_command="mythify step {0} completed RESULT{1}".format(step_id, plan_arg), **current,
        )
    return _view("verify", "verification_required", "Review the step's evidence before proceeding.",
                 next_command=verify, **current)


def build_attention(state, name=None):
    """Return a deterministic, read-only recommendation for the active or named plan."""
    if state is None:
        return _view("wait", "no_plan", "There is no active plan.")
    try:
        slug, plan, error = _plan_to_judge(state, name)
    except UnsafePlanPath as exc:
        return _view("wait", "plan_unreadable", str(exc), next_command="mythify plan list")
    if error:
        return _view("wait", "plan_unreadable", error, slug=slug, next_command="mythify plan list")
    if plan is None:
        return _view("wait", "no_plan", "There is no active plan.")
    step = None
    plan_arg = " --plan " + shlex.quote(slug)
    try:
        ordered = ordered_campaign(plan)
        step = _current_step(plan, ordered)
        imported = _import_attention(state, slug, plan, step, ordered)
        if imported is not None:
            return imported
        snapshot, paths = check_campaign_scope(
            state, plan, step if step and step.get("status") == "in_progress" else None,
        ) if ordered else (None, None)
    except CampaignScopeViolation as exc:
        return _view("wait", "scope_violation", str(exc), slug=slug, step=step,
                     next_command="mythify verify gate" + plan_arg)
    except CampaignPolicyError as exc:
        return _view("wait", "campaign_unreadable", str(exc), slug=slug, step=step)
    if step is None:
        if plan["steps"] and all(item.get("status") == "completed" for item in plan["steps"]):
            return _view("complete", "plan_completed", "Every plan step is complete.", slug=slug)
        return _view("wait", "no_open_step", "The plan has no eligible open step.", slug=slug)
    step_id = step["id"]
    stored = step.get("verify_command") or None
    status = step.get("status")
    if status == "failed":
        return _view("recover", "step_failed", "Inspect and resolve the recorded step failure.",
                     slug=slug, step=step, verify_command=stored,
                     next_command="mythify plan show " + shlex.quote(slug))
    if status == "skipped":
        return _view("wait", "step_skipped", "Resolve the skipped step before proceeding.",
                     slug=slug, step=step)
    if status != "in_progress":
        return _view("continue", "step_pending", "Start step {0} when authorized.".format(step_id),
                     slug=slug, step=step, verify_command=stored,
                     next_command="mythify step {0} in_progress{1}".format(step_id, plan_arg))
    if campaign_metadata(plan) is not None and not strict_step_evidence_enabled():
        return _view(
            "wait", "strict_evidence_disabled",
            "Campaign advancement requires strict evidence. Unset MYTHIFY_REQUIRE_VERIFIED_STEP.",
            slug=slug, step=step, verify_command=stored,
        )
    verdict = evaluate_step_evidence(state, slug, plan, step, scope_snapshot=snapshot, scope_paths=paths)
    return _evidence_attention(state, slug, plan, step, verdict)


def attention_lines(attention):
    """Render steering text without rendering saved commands as instructions."""
    if attention.get("reason") == "no_plan":
        return []
    lines = ["Action: {0}. {1}".format(attention["action"], attention["message"])]
    if attention.get("evidence_ids"):
        lines.append("Evidence: " + ", ".join(attention["evidence_ids"]))
    if attention.get("next_command"):
        if attention["next_command"].startswith("mythify plan verify "):
            lines.append("Confirm current authorization before running the saved verifier.")
        lines.append("Next: " + attention["next_command"])
    return lines
