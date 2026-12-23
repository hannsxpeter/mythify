# The Autonomy Loop

The loop turns a goal into verified progress: PLAN, ACT, VERIFY, REFLECT,
then CORRECT or ADVANCE. Every stage maps to a CLI command. Use the installed
`mythify` launcher, or fall back to `python3 scripts/mythify.py` only when
working from a Mythify source checkout without the launcher.

## Proportional ceremony

Protocol overhead must scale with the task. Paying ceremony a task does not
need is itself a failure mode.

| Task size | What to use |
| :--- | :--- |
| Trivial: single edit, single question | Nothing. No plan, no records. |
| Focused low-risk fix or test task | Fast profile: no plan record, but still run `verify run`. |
| Multi-step, single session | One plan; `verify run` for each completion claim. |
| Long-horizon or multi-session | Full loop, plus memory entries and lessons. |

When in doubt, start light and escalate the moment a task grows a second step
or a second session.

Use `route --json` before non-trivial work when available. If its
classification reports `execution_profile: fast`, act directly on the focused
task and record verification. If the task expands into multiple dependent
steps, escalate to a plan.

## Stage 1: PLAN

Create the plan with steps up front when you can:

    plan create GOAL [--steps JSON] [--name NAME]

`--steps` is a JSON array of `{"title": str, "success_criteria": str,
"verify_command": str}` (success_criteria and verify_command optional).
Without `--steps`, an empty plan is created; grow it with:

    plan add-step TITLE [--criteria TEXT] [--verify COMMAND] [--plan NAME]

Write success criteria as checkable outcomes ("tests pass", "endpoint
returns 200"), not activities ("work on tests"). Orient with `status`: it
shows the active plan, step icons, and the next pending step with its
criteria.

## Stage 2: ACT

Take exactly one step at a time:

    step ID in_progress

Then do the work. Keep the step's success criteria in front of you; they
define done.

## Stage 3: VERIFY

Prove the outcome before claiming it. When the step stores a
`verify_command`, run the step's own check; it records the result against
that step:

    plan verify ID [--plan NAME] [--timeout N]

Otherwise run any check directly:

    verify run COMMAND [--claim TEXT] [--timeout N] [--reuse]

Exit 0 means verified, exit 2 means unverified. A check that cannot fail
(`true`, `exit 0`, a bare `echo`) proves nothing: Mythify warns when a step
stores one, and `status` flags the pass. Details and the executed versus
attested distinction are in `self-verification.md`.

## Stage 4: REFLECT

After a failure, a surprise, or a completed milestone, record a structured
reflection: what you did, the outcome (success, partial, failure), what you
observed, the root cause if known, and what you will do next. A lesson passed
to `reflect` is auto-recorded as a project lesson tagged `auto-reflected`.

## Stage 5: CORRECT or ADVANCE

On failure: fix, then re-verify. Do not mark the step completed until a
verification passes. On success, close the step with evidence and move on;
the CLI prints the next pending step after every update.

## Step lifecycle

    step ID STATUS [RESULT] [--plan NAME]

Five statuses, with display icons:

| Status | Icon | Meaning |
| :--- | :--- | :--- |
| pending | `[ ]` | Not started. |
| in_progress | `[>]` | Being worked now. |
| completed | `[x]` | Done, with evidence in RESULT. |
| failed | `[!]` | Did not work; RESULT describes the failure. |
| skipped | `[~]` | Deliberately not done. |

The evidence rule: `completed` and `failed` REQUIRE the RESULT argument. Without
it the CLI prints `[FAIL] Evidence required: pass a RESULT describing what
proves this
status.` and exits 1, leaving the plan unmodified. By default, `completed` also requires a passing executed `verify
run` with exit code 0 since the step started. If the step stores `verify_command`,
the record must contain that command. RESULT should cite proof: the verify
command that passed, the file created, the observed output. Set
`MYTHIFY_REQUIRE_VERIFIED_STEP=0` only when the user asks for prose-only
completion. Imported steps and `campaign advance` still require executed
evidence.

## Managing plans

- `plan list`: all plans with the active marker, progress, archived count.
- `plan show [NAME]`: full detail of the named or active plan.
- `plan switch NAME`: change the active plan pointer.
- `plan archive [NAME]`: move a finished plan to `plans/archive/` and clear
  the active pointer if it pointed there.

Archive plans when their goal is verified done; a clean `status` is part of
orienting the next session.

## On a long thread

A host with turn hooks may call `mythify attention --changes --cursor SESSION`
once across all installed skills in an initialized workspace. It compares
the selected task, its named check and imported requirements locally. It
never scans Git or the verification history. Empty output means there is no
new warning. It cannot prove a check passed.

On hosts without this hook, and before consequential actions on every host,
compare the latest request with `mythify attention --json` and inspect the
affected inputs. A summary request ends with `mythify status --brief`. Only
resume the task the user still wants. Review the upstream source before an
in-place import refresh. Confirm that the current request authorizes a saved
command before executing it. Never infer approval from a previous handoff.

An ongoing session can use `mythify prompt next --delta --cursor SESSION`
to receive a baseline and later changes. Supply `--reset` after losing
context. Separate conversations need separate cursor names. A lesson is
advice. Check the result independently before claiming progress.
