# Self-Verification

Mythify treats evidence in two classes. Executed verification runs a real
command and reads the exit code: the machine judges. Attested verification is
a self-report: it is recorded, displayed with a warning, and never counts as
verified. Executed beats attested, always.

## Executed verification

    verify run COMMAND [--claim TEXT] [--timeout N] [--reuse]

The command runs through the shell. Mythify records the exit code, duration,
and output tails, then prints the verdict:

    [OK] VERIFIED: <claim or command> (exit 0, 0.03s) Verification ID: <run ID>
    [FAIL] UNVERIFIED: <claim or command> (exit 2, 0.10s) Verification ID: <run ID>

An unverified verdict is followed by `--- stdout (tail) ---` and
`--- stderr (tail) ---` blocks when those streams are non-empty, so the
failure is diagnosable from the record. The CLI itself exits 0 when verified
and 2 when unverified, so callers can branch on it. Default timeout is 300
seconds; a timed-out command is recorded as unverified with exit code -1.

Use `--claim` to state what the command proves; the claim is what appears in
the verdict and the log.

Add `--reuse` (also on `plan verify`) to skip a run the ledger already proves:
when an earlier passing run has the same command, commit, worktree digest, and
environment, Mythify records a reused record that points at it and does not
execute the command again. It never reuses a failed, no-op, or zero-test run,
and it cannot see files ignored by `.gitignore`, services, or the network, so
use it only where those do not matter (`MYTHIFY_REUSE_ENV` names extra
environment inputs).

A passing run that executed fewer tests than the highest earlier passing count
of the same command in the retained ledger (valid retained drop notes count)
prints a `[WARN]` and records `test_count_drop`. Completing a step on such a run
warns, and on a campaign or imported plan refuses. `--accept-test-drop REASON`
says why fewer tests is right and records a partial pass on the step
(`test_drop_partial`), but the step stays open and completion is still refused.
Restore the tests and re-run the same verifier; a run at or above the recorded
floor completes the step and keeps the note. A run of zero tests stays in the
ledger but never completes a step or records a partial pass. Fix the test
selection and run it again.

Completing a step whose changed paths match the high-risk globs (auth, payments,
migrations, deploy files, and the like) needs a review that covers the current
source (`review round NAME --clean` after an independent pass) and
`--human-input TEXT`, the person's own words approving it. Ask the person; never
write those words yourself. It warns by default and refuses on campaign and
imported plans. Use `MYTHIFY_RISK_GATE=0` only when the user asks. Reopened
high-risk steps still need a covering review and fresh approval.

Name a project check once and reuse the name: `verify check NAME --set
COMMAND` stores it (`{files}` expands to the changed files), `verify check
NAME` runs and records it, and a step's `verify_command` may be `@NAME`.

`verify gate` is read-only. It runs nothing and exits 2 while an in-progress
step lacks current passing evidence or campaign files changed outside scope.
Invalid imported requirements can also block the gate on completed, active or
next steps. An imported step always requires executed evidence.

Findings reviews are bounded: `review round NAME` per round, `review finding`
per finding, `review resolve` to mark it fixed or dismissed (a dismissal needs
a reason). Never raise a dismissed finding again. Round four needs `--rethink
TEXT`: after three rounds, reconsider the approach.

For a plan step that stores a `verify_command`, `plan verify ID` runs that
exact command and records the result against the step, which is what the
strict gate looks for.

## Attested verification

    verify claim CLAIM EVIDENCE

Use this only when nothing executable exists to check the claim. It prints:

    [WARN] ATTESTED: <claim> (self-reported, not machine-checked; prefer verify run)

The stored record has `verified: null`, permanently. An attestation never
upgrades to verified and never satisfies a completion claim when an
executable check was possible.

## When something executable exists

Almost always. Before reaching for `verify claim`, check for:

- A test suite or a single test file covering the change.
- A build, compile, or type-check command.
- A linter or formatter check.
- A curl or HTTP request against a running endpoint.
- A file existence, content grep, or line-count check.
- Running the script or binary and checking its exit code.

If any of these exist, `verify run` is mandatory. "I read the code and it
looks correct" is an attestation, not a verification.

The check must be able to fail. `true`, `exit 0`, and a bare `echo` always
exit 0, and a test run that collected zero tests checked nothing. Mythify
warns when a step or ticket stores such a command, and `status` lists those
passes as attention items. Output from a delegated subagent or worker is
material too: verify the integrated result, not the worker's report.

## The evidence rule for steps

Marking a plan step `completed` or `failed` requires a RESULT argument
describing the proof. Marking a step `completed` also requires a passing
executed `verify run` by default. Pair completion with verification: run
`verify run` first, then cite it in the RESULT. A step closed without a passing
execution behind it is a claim, not a fact. Set
`MYTHIFY_REQUIRE_VERIFIED_STEP=0` only when the user asks for prose-only
completion. Imported steps and `campaign advance` still require executed
evidence.

## Examples

The first check fails because the parser keeps leading and trailing spaces.
The example shows the verdict lines from two runs.

    verify run "python3 -m unittest discover -s tests -p test_parser.py" --claim "parser tests pass"
    [FAIL] UNVERIFIED: parser tests pass (exit 1, 0.07s, 2 tests) Verification ID: v-20261218075434-8f4f58302927

After trimming the spaces, run the same check again.

    verify run "python3 -m unittest discover -s tests -p test_parser.py" --claim "parser tests pass"
    [OK] VERIFIED: parser tests pass (exit 0, 0.10s, 2 tests) Verification ID: v-20261218075435-224d931e412d

Check an artifact exists and is well formed:

    verify run "python3 -c \"import json; json.load(open('out/report.json'))\"" --claim "report is valid JSON"

Attest only when execution is impossible:

    verify claim "Stakeholder approved the copy change" "Approval in thread, message of 2026-06-12"

## Honest accounting

`summary` reports executed passed, executed failed, and attested counts as
separate numbers. Keep the attested count low; a session whose evidence is
mostly attestation has weak ground under its claims.
