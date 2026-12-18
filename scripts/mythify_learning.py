"""Read-only links between project lessons, reflections, and executed checks."""

import hashlib
import re
import stat
from collections import defaultdict

from mythify_checks import load_checks, verifier_matches
from mythify_evidence_guard import noop_verifier_reason, zero_test_output_reason
from mythify_import_guard import IMPORT_REVISION, import_issue
from mythify_io import read_jsonl
from mythify_lineage import revision_digest
from mythify_memory import LESSON_STATUSES, load_lessons
from mythify_plans import load_plan
from mythify_runtime_helpers import parse_iso_timestamp

VERIFY_ID = re.compile(r"v-[0-9]{14}-[a-f0-9]{12}")
RECOMMENDATION_LIMIT = 5
EVIDENCE_LIMIT = 16
TRIAL_HINT = "For an instruction change, use trial compare with a pinned manifest and evaluator."


def _log_rows(state, stem):
    # Compaction preserves order and overlaps the active log. The numeric
    # suffix orders multiple archives made within the same second.
    folder = state / "logs" / "archive"
    archives = folder.glob(stem + "-*.jsonl")
    indexed = []
    for path in archives:
        parts = path.stem[len(stem) + 1:].split("-")
        if len(parts) in (1, 2) and all(part.isdigit() for part in parts):
            indexed.append((int(parts[0]), int(parts[1]) if len(parts) == 2 else 1, path))
    for path in [row[2] for row in sorted(indexed)] + [state / (stem + ".jsonl")]:
        try:
            if path.is_file() and path.resolve() == state.resolve() / path.relative_to(state):
                for row in read_jsonl(path):
                    if isinstance(row, dict):
                        yield row
        except (OSError, RuntimeError, ValueError):
            continue


def _timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        return parse_iso_timestamp(value)
    except OverflowError:
        return None


def _attempt_shape(record):
    return (
        record.get("kind") == "executed"
        and isinstance(record.get("id"), str)
        and VERIFY_ID.fullmatch(record["id"]) is not None
        and isinstance(record.get("command"), str)
        and bool(record["command"].strip())
        and (record.get("step_id") is None or type(record["step_id"]) is int)
        and all(record.get(key) is None or isinstance(record[key], str)
                for key in ("plan", "check", "check_template", IMPORT_REVISION))
    )


def _proof_shape(record):
    return (
        not record.get("_ambiguous_learning_id")
        and type(record.get("exit_code")) is int
        and record.get("verified") is (record["exit_code"] == 0)
        and _timestamp(record.get("timestamp")) is not None
        and not any(record.get(key) for key in ("reused_from", "campaign_refusal", "artifact_error"))
        and not isinstance(record.get("partial_pass"), dict)
        and not record.get("timeout")
        and not record.get("timed_out")
        and not noop_verifier_reason(record["command"])
        and not (record["verified"] and (
            record.get("test_count") == 0 or record.get("test_count_drop") or zero_test_output_reason(record)
        ))
    )


def verification_records(state):
    """Index attempts in append order, retaining invalid runs for latest-run checks."""
    records = {}
    for row in _log_rows(state, "verifications"):
        if not _attempt_shape(row):
            continue
        run_id = row["id"]
        previous = records.get(run_id)
        if previous is None:
            records[run_id] = row
        elif previous != row and not previous.get("_ambiguous_learning_id"):
            records.pop(run_id)
            records[run_id] = {**row, "_ambiguous_learning_id": True}
    return records


def _artifacts_valid(state, record):
    files = record.get("artifacts")
    if not isinstance(files, dict):
        return False
    for channel in ("stdout", "stderr"):
        item = files.get(channel)
        relative = "verification-artifacts/{0}/{1}.txt".format(record["id"], channel)
        if not isinstance(item, dict) or item.get("path") != relative:
            return False
        count = item.get("bytes")
        path = state / relative
        try:
            if path.resolve() != state.resolve() / relative:
                return False
            info = path.stat()
            if not stat.S_ISREG(info.st_mode) or type(count) is not int or count != info.st_size:
                return False
            digest = hashlib.sha256()
            with path.open("rb") as handle:
                remaining = count
                while remaining:
                    data = handle.read(min(remaining, 65536))
                    if not data:
                        return False
                    digest.update(data)
                    remaining -= len(data)
                if handle.read(1):
                    return False
            if digest.hexdigest() != item.get("sha256"):
                return False
        except (OSError, RuntimeError, ValueError):
            return False
    return True


def _eligible(state, record):
    return _proof_shape(record) and _artifacts_valid(state, record)


def verification_reference(record):
    return {"id": record["id"], "revision": revision_digest(record)}


def _resolve_reference(state, records, reference):
    run_id = reference.get("id") if isinstance(reference, dict) else None
    record = records.get(run_id) if isinstance(run_id, str) else None
    if record and _eligible(state, record) and reference == verification_reference(record):
        return record
    return None


def _plan_step(state, plan, step_id):
    loaded = load_plan(state, plan) if plan else None
    if plan and loaded is None:
        raise ValueError("No plan named {0}.".format(plan))
    if step_id is None:
        return None
    if not plan:
        raise ValueError("--step requires --plan.")
    for step in loaded["steps"]:
        if isinstance(step, dict) and step.get("id") == step_id:
            issue = import_issue(loaded, step, state=state)
            if issue:
                raise ValueError(issue["message"])
            return step
    raise ValueError("No step {0} in plan {1}.".format(step_id, plan))


def _fits_verifier(state, step, row, checks=None):
    if step is not None and step.get(IMPORT_REVISION) != row.get(IMPORT_REVISION):
        return False
    name = row.get("check")
    if name:
        definitions = load_checks(state) if checks is None else checks
        template = definitions.get(name, {}).get("command")
        if not template or template != row.get("check_template"):
            return False
    stored = (step or {}).get("verify_command")
    return not stored or verifier_matches(
        stored, row["command"], name, step.get("verify_command_literal") is True,
    )


def capture_lesson_evidence(state, ids, plan, step_id):
    """Pin references after checking that the local runs fit the requested scope."""
    step = _plan_step(state, plan, step_id)
    ids = list(dict.fromkeys(ids))
    if len(ids) > EVIDENCE_LIMIT:
        raise ValueError("Cite at most {0} verification IDs per lesson.".format(EVIDENCE_LIMIT))
    records = verification_records(state) if ids else {}
    refs = []
    for run_id in ids:
        row = records.get(run_id)
        if not row or not _eligible(state, row) or (
            plan is not None and row.get("plan") != plan
        ) or (
            step_id is not None and (row.get("step_id") != step_id or not _fits_verifier(state, step, row))
        ):
            raise ValueError("Verification {0} has no usable executed evidence for this lesson scope.".format(run_id))
        refs.append(verification_reference(row))
    return refs


def _matching_scope(lesson, plan, step):
    return (lesson.get("plan") is None or lesson.get("plan") == plan) and (
        lesson.get("step_id") is None or lesson.get("step_id") == step
    )


def check_lesson_evidence(state, lesson, records=None):
    """Resolve all pinned references again; a stale or missing run voids the set."""
    refs = lesson.get("evidence")
    if not isinstance(refs, list) or not 1 <= len(refs) <= EVIDENCE_LIMIT:
        return []
    records = verification_records(state) if records is None else records
    resolved = []
    for ref in refs:
        row = _resolve_reference(state, records, ref)
        if not row or not _matching_scope(lesson, row.get("plan"), row.get("step_id")):
            return []
        resolved.append(row)
    return resolved


def recommendations(state, plan, step):
    """Return accepted project lessons backed by current, relevant executed evidence."""
    if plan is None:
        return []
    applicable = [
        lesson for _, lesson in load_lessons(state / "lessons", "project")
        if lesson.get("status") == "accepted" and _matching_scope(lesson, plan, step)
    ]
    if not applicable:
        return []
    try:
        target = _plan_step(state, plan, step)
    except ValueError:
        return []
    checks = load_checks(state)
    local_steps = {
        item["id"]: item for item in (load_plan(state, plan) or {}).get("steps", [])
        if isinstance(item, dict) and type(item.get("id")) is int
    } if target is None else {}
    records = verification_records(state)
    selected = []
    for lesson in sorted(applicable, key=lambda item: (
        item.get("step_id") is not None, item.get("plan") is not None, str(item.get("created", "")),
    ), reverse=True):
        proofs = check_lesson_evidence(state, lesson, records)
        if target and target.get("verify_command"):
            relevant = [row for row in proofs if _fits_verifier(state, target, row, checks)]
        else:
            relevant = [
                row for row in proofs
                if row.get("plan") == plan and (step is None or row.get("step_id") == step)
                and _fits_verifier(state, local_steps.get(row.get("step_id"), target), row, checks)
            ]
        if any(row["verified"] for row in relevant):
            selected.append({
                "id": lesson["id"], "scope": "project", "plan": lesson.get("plan"),
                "step_id": lesson.get("step_id"), "title": str(lesson.get("title") or "")[:120],
                "rule": str(lesson.get("rule") or lesson.get("detail") or "")[:360],
                "applicability": str(lesson.get("applicability") or "")[:200],
                "evidence": [verification_reference(row) for row in relevant],
            })
            if len(selected) == RECOMMENDATION_LIMIT:
                break
    return selected


def _check_key(row):
    return (
        row.get("plan"), row.get("step_id"), row["command"], row.get("check"),
        row.get("check_template"), row.get(IMPORT_REVISION),
    )


def capture_failed_check(state, run_id):
    """Pin the latest matching failed run before appending an intervention.

    The caller holds the verification ledger lock across capture and append.
    """
    records = verification_records(state)
    failed = records.get(run_id) if isinstance(run_id, str) else None
    if not failed or not _eligible(state, failed) or failed["verified"] or not failed.get("plan") or (
        type(failed.get("step_id")) is not int
    ):
        raise ValueError("--failed-check requires the ID of an executed failure for a plan step.")
    key = _check_key(failed)
    latest = next((row for row in reversed(list(records.values())) if _check_key(row) == key), None)
    if latest != failed:
        raise ValueError("--failed-check must identify the latest matching executed run with intact artifacts.")
    step = _plan_step(state, failed["plan"], failed["step_id"])
    if not _fits_verifier(state, step, failed):
        raise ValueError("--failed-check no longer matches the verifier for its plan step.")
    return {
        "failed_check": verification_reference(failed),
        "plan": failed["plan"], "step_id": failed["step_id"], "command": failed["command"],
        IMPORT_REVISION: failed.get(IMPORT_REVISION),
    }


def _intervention_rows(state, records, grouped, plan):
    interventions = {}
    for row in _log_rows(state, "reflections"):
        row_id = row.get("id")
        if isinstance(row_id, str) and isinstance(row.get("failed_check"), dict):
            interventions[row_id] = row
    rows = []
    for row in interventions.values():
        if plan is not None and row.get("plan") != plan:
            continue
        failed = _resolve_reference(state, records, row["failed_check"])
        first = passing = None
        elapsed = None
        if failed and not failed["verified"] and all(
            failed.get(key) == row.get(key) for key in ("plan", "step_id", "command", IMPORT_REVISION)
        ):
            group, positions = grouped[_check_key(failed)]
            subsequent = group[positions[failed["id"]] + 1:]
            reflected_at = _timestamp(row.get("timestamp"))
            failed_at = _timestamp(failed["timestamp"])
            for check in subsequent:
                checked_at = _timestamp(check.get("timestamp"))
                if reflected_at is None or checked_at is None or checked_at < max(reflected_at, failed_at):
                    continue
                if not _eligible(state, check):
                    continue
                first = first or check
                if check["verified"]:
                    passing = check
                    elapsed = (checked_at - failed_at).total_seconds()
                    break
        rows.append({
            "id": row["id"], "plan": row.get("plan"), "step_id": row.get("step_id"),
            "command": row.get("command"), IMPORT_REVISION: row.get(IMPORT_REVISION),
            "action": row.get("intervention") or row.get("action"),
            "failed_check": row["failed_check"], "timestamp": row.get("timestamp"),
            "reported_outcome": row.get("outcome"),
            "first_followup": verification_reference(first) if first else None,
            "passing_check": verification_reference(passing) if passing else None,
            "seconds_failure_to_pass": elapsed,
        })
    return rows


def learning_view(state, plan=None):
    lessons = {status: 0 for status in LESSON_STATUSES}
    for _, item in load_lessons(state / "lessons", "project"):
        if plan is None or item.get("plan") == plan:
            lessons[item["status"]] += 1
    records = verification_records(state)
    collections = defaultdict(list)
    for row in records.values():
        if plan is None or row.get("plan") == plan:
            collections[_check_key(row)].append(row)
    groups = {
        key: (rows, {row["id"]: i for i, row in enumerate(rows)})
        for key, rows in collections.items()
    }
    interventions = _intervention_rows(state, records, groups, plan)
    observed = defaultdict(list)
    for row in interventions:
        if row["passing_check"]:
            failed = records[row["failed_check"]["id"]]
            key = _check_key(failed)
            observed[key].append(row)

    recurring = []
    suggestions = []
    recorded_failures = 0
    for key, (rows, positions) in groups.items():
        failures = [row["id"] for row in rows if row.get("verified") is False and _eligible(state, row)]
        recorded_failures += len(failures)
        if len(failures) < 2:
            continue
        recurring.append({
            "plan": key[0], "step_id": key[1], "command": key[2], "check": key[3],
            "check_template": key[4], IMPORT_REVISION: key[5],
            "failures": len(failures), "repeated_failures": len(failures) - 1, "failure_ids": failures,
        })
        if rows[-1]["id"] != failures[-1]:
            continue
        previous = [
            row for row in observed[key]
            if positions[row["passing_check"]["id"]] < positions[failures[-1]]
        ]
        if previous:
            try:
                target = _plan_step(state, key[0], key[1])
            except ValueError:
                continue
            if not _fits_verifier(state, target, rows[-1]):
                continue
            best = max(previous, key=lambda row: positions[row["passing_check"]["id"]])
            suggestions.append({
                "intervention_id": best["id"], "action": best["action"],
                "latest_failed_check": failures[-1], "failed_check": best["failed_check"]["id"],
                "passing_check": best["passing_check"]["id"], "trial_hint": TRIAL_HINT,
            })
    if not any(lessons.values()) and not interventions and not recurring:
        return None
    followed = sum(row["first_followup"] is not None for row in interventions)
    passed = sum(row["passing_check"] is not None for row in interventions)
    return {
        "lessons": lessons, "interventions": interventions, "recurring_failures": recurring,
        "suggestions": suggestions,
        "totals": {
            "interventions": len(interventions),
            "interventions_followed_by_run": followed,
            "interventions_followed_by_pass": passed,
            "followup_rate": {"numerator": followed, "denominator": len(interventions)},
            "recorded_failures": recorded_failures,
            "repeated_failures": sum(row["repeated_failures"] for row in recurring),
            "repeated_failure_groups": len(recurring),
        },
    }
