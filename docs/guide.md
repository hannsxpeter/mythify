# Feature guide

Mythify is built around one loop: plan, act, verify. This guide covers each
part in the order you tend to need it. You do not need all of it on day one.
The shortest path to a working loop is [start-here.md](start-here.md), and
every command and flag is in [commands.md](commands.md).

## Plans and steps

A **plan** is a goal plus ordered **steps**. Each step can carry a
`verify_command`: the exact command that proves it is done. `plan verify ID`
runs that command and files the result against the step, which is what lets
`step ID completed` succeed. Definition of done is a check you can run.

`mythify step ID completed` needs a RESULT and a passing `verify run` recorded
after the step started. If the step stores a `verify_command`, the recorded
command must match it. The legacy `MYTHIFY_REQUIRE_VERIFIED_STEP=0` waiver
is recorded on eligible steps. Imported steps always need executed evidence.

For work that spans sessions, `mythify campaign start "GOAL" --plan NAME`
attaches to an existing plan, and `mythify campaign prompt NAME` resumes it.
Campaigns reuse the plan's steps and verification records and complete steps
only through the strict evidence gate. See [campaigns.md](campaigns.md).

## Catch up and continuation

For "Where did we stop?", run `mythify status --brief`. It shows the goal,
current step, relevant evidence and any pending decision. Stop there. A
summary grants no permission to edit files, run saved commands or deliver work.

For "Keep going", compare the latest request with `mythify route "Keep going"`
and the current files. `mythify attention --json` explains which plan step
needs work, why, and which checks support that conclusion. Resolve a pending
human decision with the person's words before proceeding.

Suppose GP-101 was checked upstream and step 1 passed `test -s old`. The
owner then changes its verifier to `test -s current`. The old file still
exists. Catch-up reports the change. Continuation points to the same plan.
The old result cannot complete the step.

1. Read GP-101 and confirm the change fits the request. Use
   `mythify plan import --refresh --step 1` to update the existing step.
   This leaves the artifact and evidence history intact and runs nothing.
2. Read `mythify plan show`. Only if authorized, run `mythify plan verify 1`.
   Fix any failure within scope. An outcome's retry limits still apply.
3. After the new check passes, record the actual result with
   `mythify step 1 completed "test -s current passed"`.

The same rules apply to GodAudits remediation tasks and changes in acceptance
criteria. A missing, duplicate or superseded task needs upstream review.
For a completed step, refresh requires an explicit step ID and retains the
previous result. With multiple active imports, specify the reviewed step.
When the upstream owner retires a completed task in a non-ordered plan,
review the reason and get authorization before marking that step skipped.

A completed ordered task requires the person's explicit authorization to
reopen. Use `mythify plan import --refresh --step ID --human-input TEXT`
with their actual words. First resolve uncheckpointed changes in a scoped
campaign. Even an edit to a tracked artifact counts if it falls within the
checkpoint. Import refresh cannot change the scope baseline. Mythify keeps
the existing IDs, history and scope checkpoint. It reopens the changed task and the later work that depended on it. Verify each
step again in order. The permission to reopen cannot approve a later change.

### Optional updates for long sessions

- If the host already has a turn hook, have it run
  `mythify attention --changes --cursor chat` once for the project. It records
  a local marker and warns once per relevant change to the task definition.
  It skips Git, verification logs and network access. At resume and before
  acting, use the full attention check even when the hook is quiet.
- `mythify prompt next --delta --cursor chat` returns a baseline, then only
  changes. Add `--reset` to restore the baseline after losing context.
  Give each consumer a separate cursor. The plain prompt remains available.
- `mythify attention --cursor chat` shows the current recommendation and
  fingerprint. To acknowledge that exact item, repeat the command with
  `--ack FINGERPRINT --reason "Reviewing the changed requirement"`. A new
  fingerprint brings the item back. Neither seeing nor acknowledging a
  message satisfies a gate. Ordinary reports have a separate cursor.

## Verification: proof, not promises

`verify run "COMMAND"` runs a command and records the exit code as evidence,
with the output, the git commit and a fingerprint of uncommitted changes, and a
hash chain that makes later edits to the ledger visible in `status`. Exit 0
records `VERIFIED`; a failing command exits 2 and records `UNVERIFIED`.

`verify claim "CLAIM" "EVIDENCE"` records a statement when nothing can run. It
is marked second-class and never counts as proof.

### Reuse

`--reuse` records an earlier passing run instead of running the command again,
but only when the command, git commit, worktree fingerprint, and environment
all match. It does not see ignored files, services, or the network. `plan
verify --reuse` works the same way.

### Named checks and the verify gate

`verify check NAME` runs a named command from `.mythify/checks.json` (define it
with `--set`), optionally on only the changed files through a `{files}`
placeholder. A step can use `@NAME` as its `verify_command`. `verify gate` is a
read-only check for a host's stop or pre-commit hook. It runs nothing. Exit 2
means a campaign scope violation, missing evidence on an active step or an
invalid imported requirement. The gate checks completed imports and active
steps. When idle it also checks the next step. An unreadable plan exits 1.

### Checks that cannot fail

Mythify warns when a step or ticket stores `true`, `exit 0`, or a bare `echo`
as its verifier, and `status` flags passing runs that checked nothing or ran
zero tests.

### Test-count drops

A run that executes fewer tests than the highest earlier passing count of the
same command in the retained ledger (including retained drop notes) is flagged.
Campaign plans and imported plans refuse to complete on it. Other plans warn.
`--accept-test-drop REASON` on `step ID completed` or `campaign advance` records
the current run as a partial pass on the step (`test_drop_partial`: reason,
baseline, current count, verifier) and still refuses completion with a nonzero
exit. The step stays open, `verify gate` stays red, and any later run that is
below the floor, has no test count, or belongs to another verifier is refused,
even on a plan that otherwise only warns. A fresh passing run of the same
verifier at or above the floor completes the step normally and keeps the note,
but a run whose source has since moved is refused once a partial is recorded.
Stale or risk-refused evidence records nothing and says so. A named check must
keep the definition it had when the partial was recorded (restore it with
`verify check NAME --set`); a completed step never gains a partial. Recovery is
scoped to the held step: only a run stamped to that plan and step closes it, so
a full run recorded for another plan does not. A step that stored no verifier
adopts the judged run's verifier when the partial is recorded (`@NAME` for a
named check, otherwise the exact command, marked `verify_command_literal` when
the command itself looks like `@NAME`), so `plan verify ID --plan SLUG` is
always the retry. For a named check that uses `{files}`, pass
`plan verify ID --plan SLUG --files PATH ...` to choose the files on a clean
tree; a literal verifier refuses `--files` before anything runs. The note never
names a command: a malformed or mismatched note is refused, not run. The flag
cannot be combined with `MYTHIFY_REQUIRE_VERIFIED_STEP=0`; without the flag that
opt-out keeps its documented meaning. A run that executed zero tests (a recorded
count of 0, or recognized zero-test output with no count) never completes a
step, with or without that reason; fix the test selection and re-run. The legacy
opt-out skips the evidence gate on eligible steps only.

## Maps: deciding before planning

When the route to the finish is not visible yet, a plan is the wrong tool. A
**map** holds the questions to settle instead. Each ticket is a question with a
type that decides who may answer it: `research` and `task` tickets the agent can
close; `grilling` and `prototype` tickets, and task tickets added with
`--mode hitl`, need `--human-input` with the person's words. Setting
`MYTHIFY_REQUIRE_HUMAN_INPUT=0` waives this for map tickets: Mythify prints a
warning and marks the decision as waived. Use it only when the person asks. When
no open ticket and no fog remain, `map promote` hands the settled destination,
its decisions, and its out-of-scope list to a plan. The design is adapted from
Matt Pocock's
[wayfinder skill](https://github.com/mattpocock/skills/blob/main/skills/engineering/wayfinder/SKILL.md).

## Outcome loops: autonomy on a leash

```bash
mythify outcome start "make the suite green" \
  --success "all tests pass" \
  --verify "python3 -m unittest discover -s tests" \
  --max-iterations 5 --escalate-after 3 --allowed-paths "src,tests"
mythify outcome check               # after each attempt
```

Each `outcome check` runs the verifier and records the attempt. The loop ends
at success, at the iteration budget, or at a change inside `--frozen-paths`
(checked by hashing the files on disk). A change outside `--allowed-paths` is
named in the next action.

Start the loop with `--agent "COMMAND"` and run `mythify outcome run` to let
Mythify fire that command each round; it can be any program, an agent CLI or a
plain script. `outcome run` also stops on a change outside `--allowed-paths`,
after `--escalate-after` failures in a row (handing back to you), and when the
total cost the command reports with `MYTHIFY_COST=<n>` reaches `--max-cost`.
Each round's iteration and a default cost of 1 are charged before the command
starts, so a run that is killed or times out still spends its round.

## Blast-radius safety cases

When the dangerous behavior sits outside the visible diff, `review blast-radius`
records one safety fact, an exact source fingerprint, the risks, and the
cheapest command that would catch the real failure. `review prove` runs that
command and links the evidence only while the reviewed tree is unchanged.

## Findings reviews and path risk

A findings review records an independent reviewer's rounds: `review round`
opens one stamped with the source it saw, `review finding` and `review resolve`
track what was raised and settled (a dismissed finding cannot be raised
again), and a fourth round needs `--rethink TEXT`. Three rounds are the limit
unless `--rethink` explains why the approach still stands.

A step that touches high-risk paths (auth, secrets, migrations, schema, deploy
and CI config, payments) needs a review that covers the current source and the
person's own words (`--human-input`) before it completes. Like the test-count
drop, this check warns by default and refuses on campaign plans and imported
plans; `MYTHIFY_RISK_GATE=0` records a waiver on eligible steps. Previously
approved high-risk paths on reopened steps still need review and fresh approval.

## Memory and lessons

`memory set KEY VALUE --category fact|decision|discovery|state` and
`memory get QUERY` hold what cost effort to learn. `lesson add TITLE DETAIL`
records something learned the hard way; `--global` makes it apply to every
project. The protocol tells the agent to read memory at the start of a session
and lessons before working in an unfamiliar area.

For a scoped project lesson, add `--plan NAME --step ID --evidence RUN_ID`.
Keep the user's wording in `--original-words`, the proposed rule in `--rule`
and when it applies in `--applicability`. Review the proposal with
`lesson list --json`. Use `lesson status ID accepted` to include it in
relevant `next`, `handoff`, `failure` and campaign prompts. A scoped lesson
appears when the current step uses the check that proved it. Decision map
and review prompts carry no lessons.
Acceptance requires matching passing evidence.
Use `disabled` or `superseded` to withdraw a lesson.

To carry a lesson into later plans, leave out `--plan` and `--step` and say
when it applies.

```bash
mythify lesson add "Empty input" "Splitting an empty string gives one field" \
  --rule "Guard empty input before splitting" \
  --applicability "Any parser step" --evidence RUN_ID --status accepted
```

Prompts list up to five lessons proven by the current step's own verifier,
then up to five project-wide ones, newest first. Mythify does not judge
whether `--applicability` fits the task. The agent does. A lesson drops out
if its evidence is missing or changed, if the named check behind it is
redefined, or if the imported task behind it changes. Global lessons carry no evidence, so read those with `lesson list`.

When correcting a failure, add `--failed-check RUN_ID --intervention TEXT`
to `reflect`. `report --metrics --plan NAME` links the failure to subsequent
runs of that verifier. A recurring failure can surface an earlier correction.
A later pass alone cannot establish what caused it. Use [trials](trials.md)
to compare instruction changes.

## Routing: "what should I even do here?"

`mythify route "your task"` reads your request alongside your current state and
recommends one move: just do it, plan, map, outcome loop, review, recover from
a failure, or resume. It advises only. `mythify loop-fit` answers a narrower
question: should this run hands-off, supervised, or by hand? `route --json`
also rates the paths you have already changed (`classification.diff_risk`) and
asks for an independent review when they are riskier than your wording.

When `route` sees work that splits into independent parts, it says so
(`parallelism.fit`). Your agent decides whether to use subagents, which ones,
and on which models. Whatever comes back is material, not proof: it gets
merged, and the merged result is verified like anything else.

### The agent policy block

If you keep a routing policy file of your own, `route` shows what it says about
the task. Set `MYTHIFY_AGENT_POLICY` to its path, or leave it at
`~/.agents/policy.json`. With a file present, the text output ends with a
`Delegation` section and `--json` gains a `delegation` object: the policy step
the task falls under (production, question, design, image, bulk,
browser_check, or build), that step's action and role, the options and effort
the file lists for the role, and the review tier for the task's risk.

It is a copy of your file, not a choice. Options your own banned-model list
names are left out, an effort above your ceiling (or one your file forbids) is
lowered to the highest allowed level, and any banned model name or forbidden
effort word in the text it prints is replaced with `[withheld]` (a name
containing a banned model or forbidden effort word is partly withheld).

Step 1 (production, deploys, servers, or money) prefers recall: a clause whose
main verb is an operation verb (deploy, ship, release, publish, restart, roll
back, and the like), ssh, scp, or rsync as the main verb (whatever follows), or
an explicit money phrase is step 1, with or without an environment word. Only
clear code work on a component stays out ("write a deploy script", "add a
--deploy flag"), and an ambiguous prompt goes to step 1. Step 1 and wording
that names risky code (auth, billing, checkout, migration, secrets, and
similar) raise the printed review tier to at least high, and the block says
why.

A missing file changes nothing. An unreadable or invalid file prints one
`[WARN]` line and is ignored. A minimal file, with invented names:

```json
{
  "version": 1,
  "routing": [
    {"step": 1, "id": "production", "when": "Deploys or money?", "role": null, "action": "stop_and_ask"},
    {"step": 7, "id": "build", "when": "Anything that writes code?", "role": "builder", "action": "delegate"}
  ],
  "roles": {
    "builder": {
      "options": [{"tool": "Appone", "model": "Modelone"}],
      "effort": {"default": "medium", "tricky": "high"}
    }
  },
  "review_tiers": [
    {"id": "low", "reviewer_effort": null, "user_review": false},
    {"id": "normal", "reviewer_effort": "high", "user_review": false},
    {"id": "high", "reviewer_effort": "xhigh", "user_review": true}
  ],
  "review_rounds_max": 3,
  "hard_rules": {"banned_models": ["Modelzero"], "effort_ceiling": "xhigh", "never_efforts": ["max"]}
}
```

## Drop-in protocol files

`AGENTS.md` is the protocol your agent reads: a short spine of rules, the loop,
and the command list. Copy it into your project root. `CLAUDE.md` is a short
pointer that imports it with an `@AGENTS.md` line, for hosts that look for that
name; copy it too if your host reads it. If your project already has a
`CLAUDE.md`, do not overwrite it. Add an `@AGENTS.md` line to it if you want it
to load the protocol, and check with `mythify protocol check AGENTS.md`,
because a bare `protocol check` also checks `CLAUDE.md` and fails on any file
that is not the generated pointer. Both files are generated from
`protocol/PROTOCOL.md`, and `mythify protocol check`, run in your project,
exits 1 when a copy no longer matches your installed CLI.

## Agent tooling (MCP)

`mythify mcp`, installed as `mythify-mcp`, serves Mythify as MCP tools over
stdio. Every tool runs the CLI underneath, so the evidence rules are identical.
See [mcp.md](mcp.md) for the config block, where common hosts keep it, the tool
list, and how exit codes map to tool errors.

## Check an installation

Run `mythify doctor` from the project root to check the current installation
and the host settings that apply there. It respects `MYTHIFY_DIR` and can
run before `mythify init`.
If the launcher is broken or too old, use the absolute path to
`scripts/mythify.py` in a trusted checkout with the same version.

```bash
mythify doctor
mythify doctor --probe
mythify doctor --json --strict
```

Start with the first error and its suggested fix. For example, if another
launcher wins on `PATH`, put your install's `bin` directory first and run
the check again. The scan leaves your installation, settings and project
alone. It never deletes old versions or runs a command from a host file.

- **Installation.** Check the manifest, ownership markers, launcher targets,
  interpreter paths and runtime files. New installs record SHA-256 hashes
  for the runtime and skills. Older manifests allow fewer content checks.
  An older version in the same data directory triggers a warning. Check
  whether any host still needs it before removing it. The scan works
  offline and makes no comparison with a package registry.
- **Hosts.** Check installed skills, links and Mythify entries in known
  user and project [MCP settings](mcp.md). The report distinguishes an
  absent integration from a settings file it could not safely inspect.
  Neither counts as a successful MCP check. A malformed file with a
  recognizable Mythify entry raises a warning. Python 3.11 or newer
  provides the standard library TOML reader. On older Python versions a
  detected Mythify TOML table raises a warning. The scan skips dynamic
  paths and unknown wrappers. It can identify an obsolete MCP target from
  a versioned install path or a version in a directly configured CLI script.
- **Local MCP probe.** With `--probe`, the running copy of Mythify starts
  its own server in a temporary workspace. It checks both initialization
  and stateless discovery, then lists tools and calls `status` through
  each protocol path. To confirm that a particular host loaded the configuration,
  call `status` from that host and check the reported project path.

The exit code is 2 for errors and 0 for a clean scan or warnings alone.
`--strict` also returns 2 for warnings. Skipped checks never fail a scan.
`--json` reports `version`, `status`, `summary` counts and a `checks` list.
Each check includes a code, status, subject, message and suggested remedy.
Review local paths before sharing a report.

## Standalone archive, uninstalling, and skills

Download `mythify-cli-VERSION.tar.gz` from a
[release](https://github.com/hannsxpeter/mythify/releases/latest), unpack it,
and run its `scripts/install_user.sh`. The archive is deterministic: the same
source tree always produces the same bytes (`python3 scripts/package_cli.py`).

`mythify-uninstall` removes what the installer added and nothing else. An
ownership manifest records a content hash for each launcher and a per-install
token in each directory the installer owns (the runtime and each skill
folder). If a launcher's hash or a directory's token is missing or changed,
uninstall stops without deleting anything. Only `doctor` checks the hashes
of individual files inside owned directories. Uninstall removes those
directories with their contents, so copy out any skill you customized
first. Project `.mythify` folders are never touched.

The installer also copies four chat skills (`mythify`, `mythify-work`,
`mythify-route`, `mythify-verify`) into the `skills` folder of `~/.agents` and
of three agent config directories, for each that exists, or into
`~/.agents/skills` when none does. `doctor` recognizes more hosts than that, so
name any other folder yourself with `--skills-root PATH`, or skip the skills
with `--skip-skills`. Invoke the skills the way your host runs skills.

`mythify report --metrics` adds read-only flow numbers (runs, failures, reused
runs, seconds saved, time to first failure and first pass, findings rounds)
without moving the report cursor; `--json` and `--plan NAME` are available.
