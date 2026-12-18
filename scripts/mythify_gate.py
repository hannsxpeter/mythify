"""Read-only evidence and campaign scope checks for stop and pre-commit hooks."""

import json
import shlex
import sys

from mythify_campaigns import (
    CampaignPolicyError, CampaignScopeViolation, check_campaign_scope,
    first_unfinished_step, ordered_campaign,
)
from mythify_import_guard import completed_import_issue, import_issue
from mythify_plans import active_pointer_path, find_plan_slug, load_plan, plan_path
from mythify_review_cover import unreadable_reviews
from mythify_step_gate import evaluate_step_evidence


def _failure(verdict):
    """(short label, kind) for a verdict the gate does not pass, else None."""
    if verdict["satisfying"] is None:
        if any("changed since the run" in text for _level, text in verdict["messages"]):
            return "the check changed since its last passing run, so that run no longer counts", "evidence"
        return "no passing executed run was recorded since the step started", "evidence"
    if verdict["moved"]:
        return "the passing run predates the current source state ({0})".format(verdict["moved"]), "evidence"
    if verdict["zero_tests"]:
        return "the passing run executed zero tests ({0})".format(verdict["zero_tests"]), "zero_tests"
    if verdict["partial_blocked"]:
        return "the step holds a recorded partial pass and no run has restored its test floor", "partial"
    if not verdict["ok"] and verdict["test_drop"]:
        return "the passing run executed fewer tests than the step's baseline", "test_drop"
    if not verdict["ok"]:
        return "high-risk paths changed without a covering review and the person's approval", "risk"
    return None


def _verify_hint(step, slug):
    if str(step.get("verify_command") or "").strip():
        # plan verify is scoped to this step and runs its stored verifier.
        return "mythify plan verify {0} --plan {1}".format(step.get("id"), shlex.quote(slug))
    return 'mythify verify run "COMMAND" --claim {0}'.format(
        shlex.quote("step {0}".format(step.get("id"))))


def _next_command(step, slug, kind):
    quoted, step_id = shlex.quote(slug), step.get("id")
    if kind == "partial" or (kind == "evidence" and "test_drop_partial" in step):
        return ("restore the removed tests, then re-run the verifier: {0} (a partial pass is recorded "
                "on this step, so only a run at or above its floor completes it), then: mythify step "
                "{1} completed RESULT --plan {2}".format(_verify_hint(step, slug), step_id, quoted))
    if kind == "test_drop":
        return ("restore the removed tests and re-run the verifier, or record a partial pass (the step "
                "stays open) with: mythify step {0} completed RESULT --plan {1} "
                "--accept-test-drop REASON".format(step_id, quoted))
    if kind == "risk":
        return ("get a review that covers the current source (mythify review round NAME --clean), "
                "ask the person to approve, then: mythify step {0} completed RESULT --plan {1} "
                "--human-input TEXT".format(step_id, quoted))
    if str(step.get("verify_command") or "").strip():
        return "mythify plan verify {0} --plan {1}".format(step_id, quoted)
    return 'mythify verify run "COMMAND" --claim "step {0}"'.format(step_id)


def _plan_to_judge(state, plan_name):
    """(slug, plan, error): the plan the gate judges.

    No active pointer at all means nothing is in flight: (None, None, None).
    A pointer or --plan that names a plan which is missing or cannot be read is
    an error, so a typo in a hook never passes silently.
    """
    if plan_name:
        slug = find_plan_slug(state, plan_name)
        if slug is None:
            return None, None, "Plan not found: {0}".format(plan_name)
    else:
        pointer = active_pointer_path(state)
        if not pointer.is_file():
            return None, None, None
        try:
            slug = pointer.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            return None, None, "The active plan pointer cannot be read: {0}".format(pointer)
        if not slug:
            return None, None, None
        if not plan_path(state, slug).exists():
            return slug, None, "The active plan does not exist: {0}".format(slug)
    plan = load_plan(state, slug)
    if plan is None:
        return slug, None, "Plan {0} cannot be loaded: its file is unreadable or malformed.".format(slug)
    return slug, plan, None


def _import_row(step, issue):
    return {
        "id": step.get("id"), "title": step.get("title"), "ok": False,
        "reasons": [issue["message"]], "next": issue["next"], "import_issue": issue,
    }


def evaluate_gate(state, plan_name=None):
    """The gate verdict: {"ok", "plan", "steps": [{id, title, ok, reasons, next}]}.

    Evidence is judged for in-progress steps. Check completed imported
    requirements, plus the next step's requirements when no step is open.
    With no active plan pointer nothing is
    in flight. A plan that is named or pointed at but missing or unreadable
    adds an "error" key and a False "ok": the gate refuses rather than pass.
    """
    slug, plan, error = _plan_to_judge(state, plan_name)
    view = {"ok": error is None, "plan": slug, "steps": []}
    if error:
        view["error"] = error
        return view
    if plan:
        completed, issue = completed_import_issue(plan, state=state)
        if issue:
            view["steps"].append(_import_row(completed, issue))
            view["ok"] = False
    snapshot, changed, current = None, None, None
    try:
        if plan is not None and ordered_campaign(plan):
            current = first_unfinished_step(plan)
            active_step = current if current and current["status"] == "in_progress" else None
            snapshot, changed = check_campaign_scope(state, plan, active_step)
    except CampaignScopeViolation as exc:
        view.update(ok=False, scope_violation=str(exc))
        return view
    except CampaignPolicyError as exc:
        view.update(ok=False, error=str(exc))
        return view
    steps = (plan or {}).get("steps", [])
    in_progress = [step for step in steps if step.get("status") == "in_progress"]
    if not in_progress:
        if current is None:
            current = next((step for step in steps if step.get("status") in ("pending", "failed")), None)
        issue = import_issue(plan, current, state=state) if current is not None else None
        if issue:
            view["steps"].append(_import_row(current, issue))
            view["ok"] = False
        return view
    for step in in_progress:
        verdict = evaluate_step_evidence(
            state, slug, plan, step, scope_snapshot=snapshot, scope_paths=changed)
        if verdict.get("import_issue"):
            view["steps"].append(_import_row(step, verdict["import_issue"]))
            view["ok"] = False
            continue
        failure = _failure(verdict)
        row = {"id": step.get("id"), "title": step.get("title"), "ok": failure is None,
               "reasons": [], "next": ""}
        if failure is not None:
            row["reasons"] = [failure[0]] + [text for _level, text in verdict["messages"]]
            if failure[1] == "risk" and unreadable_reviews(state):
                row["reasons"].append("Review file(s) {0} could not be read and were ignored; they "
                                      "cover nothing.".format(", ".join(unreadable_reviews(state))))
            row["next"] = _next_command(step, slug, failure[1])
            view["ok"] = False
        view["steps"].append(row)
    return view


def cmd_verify_gate(args, state):
    view = evaluate_gate(state, args.plan)
    if view.get("error"):
        sys.stderr.write("[FAIL] verify gate cannot judge: {0}\n".format(view["error"]))
        return 1
    if view.get("scope_violation"):
        sys.stderr.write("[FAIL] {0}\n".format(view["scope_violation"]))
    for row in view["steps"]:
        if row["ok"]:
            continue
        label = "Imported requirement" if row.get("import_issue") else "Unverified work in flight"
        sys.stderr.write("[FAIL] {0}: plan {1} step {2} ({3}): {4}.\n".format(
            label, view["plan"], row["id"], row["title"], row["reasons"][0].rstrip(".")))
        sys.stderr.write("Next: {0}\n".format(row["next"]))
    if args.json_output:
        print(json.dumps(view, indent=2))
    elif view["ok"]:
        print("[OK] Gate passed: {0}.".format(
            "plan {0} has {1} in-progress step(s), all with current passing evidence".format(
                view["plan"], len(view["steps"])) if view["steps"]
            else "no in-progress step to verify"))
    return 0 if view["ok"] else 2


def add_gate_parser(actions):
    """Register `verify gate` under the `verify` action parsers."""
    p = actions.add_parser(
        "gate",
        help="Check campaign scope and in-progress step evidence (read-only).",
        description=(
            "Read-only check for host hooks. Judges each in-progress step of the "
            "active (or named) plan with the same rules as step completed, "
            "including stale evidence, a test-count drop and a high-risk change "
            "under strict context. Also checks scoped campaign paths, even with "
            "no step open. Checks completed imports and, when idle, the next imported step. "
            "Never runs a verifier or writes state. Exits 0 when the checks pass, "
            "2 for a scope violation, a changed or unavailable requirement or missing evidence, "
            "and 1 when the active or named plan or campaign scope cannot be inspected."
        ),
    )
    p.add_argument("--plan", help="Plan name; defaults to the active plan.")
    p.add_argument("--json", dest="json_output", action="store_true", help="Print JSON.")
    # "readonly": resolve the state directory without creating any of it.
    p.set_defaults(handler=cmd_verify_gate, needs_state="readonly")
