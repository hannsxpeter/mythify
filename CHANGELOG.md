# Changelog

All notable changes to Mythify are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [7.4.2] - 2026-12-23

### Fixed

- The protocol, the skills and the feature guide said the test-count and
  high-risk path rules refuse completion only on campaign plans. Imported plans
  refuse too, and the docs now say so.
- `docs/mcp.md` listed the commands without a typed tool but left out
  `verify check`, `trial compare`, `review round`, `review finding` and
  `review resolve`. It and `docs/architecture.md` also left commands out of the
  `MYTHIFY_DISABLE_RUN` list. A test now compares these lists with the code.
- The `mythify` skill said a run of zero tests is never recorded. The run stays
  in the ledger and never completes a step.
- `docs/architecture.md` said test counts are display only, omitted `doctor`
  from the commands that need no workspace, and listed old lesson, import,
  outcome and map fields. Its record, gate, attention and environment variable
  sections now match the code.
- `docs/campaigns.md` said campaigns shipped in 6.1.0. That version was never
  tagged or published, so the first release with campaigns is 6.2.0. The two
  changelog comparison links that used the missing tag now use its commit.
- The start guide said Mythify makes an agent back every "done" with a command.
  It now says what the step gate does by default.
- Smaller corrections: which folders the installer adds skills to, when `route`
  suggests `plan import`, what `verify gate` checks, trial manifest limits, the
  MCP exit code table, and the scope of the vendor name lint.

## [7.4.1] - 2026-12-23

### Changed

- The protocol and the `mythify` skill now say Mythify changes how you work,
  instead of how reliably you work. A preregistered study was uninformative on
  whether it reduces unverified completion claims.

### Removed

- Removed scheduled release verification. Maintainers start the seven-host
  live MCP check on demand with their existing plans. If you installed the
  macOS job, [remove the old job](https://github.com/hannsxpeter/mythify/blob/main/docs/maintainers/LIVE-MCP.md#remove-a-previously-installed-macos-job).

### Fixed

- The maintainers' live MCP check now fails when another process already owns
  it. Before, the blocked run exited 0 without checking anything.

## [7.4.0] - 2026-12-23

### Added

- Accepted project-wide lessons that say when they apply now reach the
  `next`, `handoff`, `failure` and campaign prompts of later plans, even when
  the plan uses a different check. Before, a lesson appeared only in
  incremental prompts for a step with the same check. JSON packets list them
  under `lessons`.

## [7.3.8] - 2026-12-19

### Fixed

- The release watcher retries failed Codex billing reads while preserving the
  original MCP call and account balance comparison.

## [7.3.7] - 2026-12-18

### Added

- Added a local watcher for published releases that runs the included-plan
  live MCP checks through installed host CLIs and preserves separate evidence
  for the desktop app. The watcher waits for the matching installed release
  and records blocked billing or integration prerequisites before a turn.

### Fixed

- The live MCP check accepts a signed-in account with an existing credit
  balance only when its provider confirms included quota and the balance
  stays unchanged across a short native probe.

## [7.3.6] - 2026-12-18

### Added

- Added a local post-release check for live MCP sessions across the supported
  host catalog. It verifies the installed release and checks native tool
  results and included-plan usage evidence.

## [7.3.5] - 2026-12-18

### Removed

- Retired the Kimi Code host profile. `mythify doctor` skips its command
  and MCP settings, and the MCP guide lists the remaining supported hosts.

## [7.3.4] - 2026-12-18

### Fixed

- Stateless MCP responses include the required `resultType` and cache
  metadata where applicable, so clients can discover and use Mythify.
- `mythify doctor --probe` exercises both initialization and stateless
  discovery, then verifies tool listing and a status call on each path.

## [7.3.3] - 2026-12-18

### Removed

- `mythify doctor` no longer detects the `gemini` command or checks its
  user and project settings. The MCP guide now focuses on Antigravity
  (`agy`) for this integration.

## [7.3.2] - 2026-12-18

### Added

- `mythify doctor` checks launchers, runtime files, old installs, skills
  and local host settings without changing them. Use `--probe` to test
  Mythify's MCP server, `--json` for a structured report and `--strict` to
  fail on warnings. MCP clients can call the same `doctor` tool.
- New installations save runtime and skill hashes in the existing
  ownership manifest. Older manifests still work.

## [7.3.1] - 2026-12-18

### Added

- The host setup guide covers Grok Build (Cursor) on desktop and in the
  terminal. It also shows how to connect Mythify to one project in T3 Code
  and check which project the server uses.

### Fixed

- The npm release workflow uses GitHub's short-lived identity to publish
  to the public registry. It skips token configuration during Node.js setup
  and checks for the identity request credentials before uploading.
- Manual npm publication now requires an existing release tag and checks
  the commit being published against that tag and `main`. Previously the
  ancestry check used the commit that started the workflow.
- The setup guide and npm help now state the Node.js 18 requirement for
  `npx`. The bug report form lists npm, and the release checklist checks
  the package version, commit and download.
- The npm wrapper links to the installed version's protocol and reminds you
  to keep your own instructions. Uninstalling no longer prints setup advice.
- The architecture guide lists the step gate and metrics modules. A test
  compares the module list with the runtime files.

## [7.3.0] - 2026-12-18

### Added

- `status --brief` gives a read-only catch-up. `attention` identifies the
  current task, evidence, blockers and next action. The CLI and MCP share
  these checks. Hosts can request quiet turn checks with `attention --changes`
  and incremental context with `prompt next --delta` using a named cursor.
- Imported plans support explicit in-place refresh. Changing the current
  acceptance criteria or verifier invalidates earlier evidence. Review the
  updated task and confirm authorization before executing a saved check.
- Scoped lessons can cite executed checks. Reflections link interventions to
  failed checks. `report --metrics` shows subsequent results and recurring failures.

### Changed

- The README introduces Mythify with new lighthouse illustrations and a
  runnable example that shows how failed and passing checks affect a step.
- Catch-up requests stop after the summary. On continuation, check current
  requirements and the relevant verifier before acting. Campaign watchers
  now notice evidence changes while a step stays open.
- A passing run on another step leaves a strict step's evidence unchanged.
  A failure of the same verifier in any scope cancels that evidence. Only a
  fresh pass on the original step restores it.
- The compact `verify run` verdict now ends with its verification ID.
- Imported steps require executed evidence even with the legacy waiver.
  `verify gate` exits 2 for changed or unavailable requirements on completed
  or active imports and the next step when idle. Reopening a completed
  ordered import requires explicit human authorization and fresh checks.
- The generated CLAUDE.md contains only the import line. Protocol checks
  continue to recognize the previous generated pointer.

### Fixed

- The npm wrapper runs in the caller's directory. `--project .` initializes the
  intended project and subsequent commands read its state.
- Installer and uninstaller helpers run in isolated Python mode. They ignore
  `PYTHONPATH` and avoid loading modules from the current directory.

## [7.2.1] - 2026-11-23

Mythify 7.2.1 redraws the README as a pixel arcade.

### Changed

- README art and game layer redrawn as a pixel arcade: a title screen
  (`assets/hero.svg`), a turn-based battle for the plan, act, verify, reflect
  loop (`assets/battle.svg`), and a bestiary of six ways agents fake done, each
  paired with the Mythify rule that beats it (`assets/bestiary.svg`). A trophy
  room lists milestones with the command that proves each one. Replaces
  `assets/quest-map.svg` and `assets/loop.svg`.

## [7.2.0] - 2026-11-23

Mythify 7.2.0 ships as an `@hxp-tools` product: gamified README and brand
assets, a zero-dependency npm install wrapper, and a thinner docs set.

### Added

- `@hxp-tools/mythify` npm package: `npx @hxp-tools/mythify` runs
  `scripts/install_user.sh` through a thin Node wrapper with no npm
  dependencies.
- Brand assets under `assets/` (`hero.svg`, `quest-map.svg`, `loop.svg`) in the
  hxp-tools dark board palette.
- `mythify trial compare MANIFEST --evaluator PATH --evaluator-sha256 HASH`
  compares a small instruction edit against a baseline from pinned raw
  evidence. It stages the exact pinned bytes, runs the pinned evaluator as
  `python -I` through an ordinary recorded verification, and prints a JSON
  decision (`retain`, `replay_required`, `reject`, or `evaluator_failed`).
  It saves each verdict to `verification-artifacts/<id>/trial.json` and ships
  a runnable example,
  `docs/examples/trial_demo.py`. See `docs/trials.md`.
- Stdout artifacts record `raw_sha256` and `invalid_utf8`, so a lossy capture
  is detectable.
- `campaign learn --verification ID` (repeatable) pins a lesson to executed
  ledger records as `verification_refs` in campaign prompts.

### Changed

- README is a product page in the godplans/godaudits style (Press start, quest
  map, evidence loop) and points at `@hxp-tools/mythify`.
- Docs consolidated: named checks, reviews, blast-radius, and prose guidance
  live in `docs/guide.md` and `CONTRIBUTING.md`. Removed standalone
  `docs/blast-radius.md`, `docs/checks-and-gate.md`, `docs/reviews.md`, and
  `docs/prose-quality.md`.
- Lint allows the zero-dependency packaging surface (`package.json`,
  `bin/mythify.js`) and still refuses npm dependency declarations and other
  JavaScript.
- `--accept-test-drop REASON` on `step ID completed` and `campaign advance` now
  records a partial pass (`test_drop_partial`: reason, baseline, current count,
  verifier) and still refuses completion with a nonzero exit, leaving the step
  open. The note keeps the floor when the ledger is compacted. A lower count, a
  run with no test count, an unrelated verifier, or stale evidence never
  completes it, in any mode, and `verify gate` stays red with a hint to restore
  the tests and re-run. A fresh run at or above the floor completes the step
  and keeps the note. A named check is held to its name and the template it had
  when the partial was recorded (a redefined check cannot clear or overwrite it);
  a literal verifier is held to its command. A step that is already completed
  never gains a partial. Steps completed earlier keep `test_drop_accepted`.
  A step with no stored verifier adopts the judged run's
  verifier when a partial is recorded, so `plan verify ID --plan SLUG` is the
  retry; a literal command that looks like `@NAME` is marked
  `verify_command_literal` and never read as a check. A note is validated against
  the step and never supplies a command. `plan verify` takes `--files PATH ...`
  for a named check (refused for a literal verifier before anything runs).

### Fixed

- Step completion and `verify gate` refuse a passing run that executed zero
  tests, even with `--accept-test-drop`. The gate names the zero-test reason and
  points at a re-run.
- The strict test-count gate holds repeated partial passes to the highest earlier
  passing count of the same command in retained ledger evidence. `verify run`
  and `status` continue to flag the drop even after another partial pass.

## [7.1.0] - 2026-11-22

### Added

- Campaigns can require step order with `--ordered` and restrict file changes
  with campaign and step path limits. Scope violations block advancement
  even after a passing verifier.

## [7.0.0] - 2026-11-09

Mythify 7.0.0 narrows the tool to its job: evidence for agent work. Product
planning is removed, which is the breaking change behind the major version.
`route` can also show what your own routing policy file says about a task,
and the README is now a short product page with the full feature guide in
`docs/guide.md`. Existing `.mythify/` state keeps working; leftover product
data is ignored and never deleted.

### Added

- `route` shows what the user's own routing policy file says about the task. With
  `MYTHIFY_AGENT_POLICY` (a path) or `~/.agents/policy.json` present, the text
  output ends with a `Delegation` section and `--json` gains a `delegation`
  object: the matched policy step and action, the role with its options and
  effort (the role's `tricky` effort on high risk, the tier's reviewer effort for
  the reviewer role), and the review tier for the task's risk with every extra
  tier key printed as written. It is advisory: options named in the file's
  banned-model list are withheld, an effort above its ceiling or in its
  never-list is lowered to the highest allowed level (or withheld when none
  is), banned names and forbidden effort words in any printed policy text are
  replaced with `[withheld]` (a name containing one is partly withheld), and
  Mythify still never picks, ranks, or switches a model. Without a file the
  output is byte-for-byte unchanged; an unreadable or invalid file prints one
  `[WARN]` line and is ignored. Step 1 (production, deploys, servers, or money)
  prefers recall: a clause whose operative verb is an operation verb (deploy,
  ship, release, publish, promote, restart, roll back, stop or start a service),
  ssh, scp, or rsync as the main verb, a migration against production, or an explicit
  money phrase is step 1, with or without an environment word. Only clear code
  work stays build: a coding verb whose object is a code noun that the operation
  word modifies (a deploy script, an ssh client); an ambiguous prompt goes to
  step 1. The delegation review tier is at least high for step 1, and also when
  the wording names a risky-code term from the new `high_tier_terms` list (auth,
  billing, checkout, race, migration, secrets, and similar, whole words only),
  with the reason in the basis; route's own classification is unchanged.
  ssh, scp, and rsync are operation verbs whatever follows them, stop, start,
  restart, reload, or kill plus a service, server, container, or worker is step
  1, run or apply a migration with an environment word is step 1, "and" before
  an operation verb starts a new clause, and documentation words (docs, typo,
  notes) cancel step 1 only together with a coding verb. The image step also takes icons
  and favicons. The task-to-step terms for production, image,
  bulk, and browser_check live in a new `policy_steps` section of
  `protocol/classification-rules.json` (schema 6) and do not change the
  `classification` block. The protocol gains one sentence in "Delegation is your
  choice": follow the user's or project's rules on who does what, which `route`
  shows when a policy file is present.

### Changed

- `route` sends requests to write a product roadmap, PRD, RFC, specification,
  requirements document, or design document to planning (`plan`); without the
  product task type they had classified as trivial. These terms count only
  near a creation verb (write, draft, create, prepare, author, produce,
  outline, plan), so "What is an RFC?" still routes as a question and "inspect
  the product requirements document" as a review.
- The README is a short product page: the problem, how it works, who it is
  for, and a quickstart that ends at a first verified step. The full feature
  tour moved to the new `docs/guide.md`.
- Maintainer files moved off the top level: `MAINTAINING.md`,
  `RELEASE-CHECKLIST.md`, and `ROADMAP.md` now live in `docs/maintainers/`.
  User-facing docs no longer carry version numbers or release-history notes;
  the CHANGELOG and the architecture decision log keep that history.
- Most test CLI calls fork from a warm interpreter (`tests/warm_cli.py`) that
  has already imported the runtime. They return the exit code, stdout, and
  stderr of a fresh run, which `tests/test_warm_cli.py` checks, and
  `MYTHIFY_TEST_FRESH_CLI=1` runs every call fresh. The warm server honors the
  timeout a call passes and stops its own child. If a call was delivered and
  its reply is then lost, the runner raises an error and does not run the call
  again.
- `tests/subprocess_env.py` speeds up the test subprocesses. With
  `PYTHONDONTWRITEBYTECODE` set they recompiled every Mythify module, so they
  now share a private `PYTHONPYCACHEPREFIX` that is removed at exit. On macOS,
  when `git` on `PATH` is the `/usr/bin/git` trampoline, the git it runs goes
  first on `PATH`.

### Removed

- Breaking: product planning is removed.
  `mythify product ...` (`create`, `outcome`, `non-goal`, `bet`, `risk`,
  `check`, `approve`, `decide`, `promote`, `measure`, `show`, `list`) is an
  unknown command and exits 64, like any other removed command. Also removed:
  the eleven `product_*` MCP typed tools (the `mythify` tool no longer lists
  `product` either), the `product` route and the `prompt product` packet
  (`route` no longer returns `product`, and prompts about roadmaps, priorities,
  or product strategy now route by the remaining rules, typically `map` or
  `plan`), the `product` task type and its classification terms, the
  `product` lineage kind (`--parent product:NAME` and `lineage attach product`
  are refused), the product lines in `status`, `summary`, and `report`
  (`summary --json` loses its `products` key and `status --json` its
  `active_product` key), `plan show`'s product line, the "Product planning"
  section and product lines in the protocol (`AGENTS.md` follows), the product
  parts of the skills and docs, and `docs/product-planning.md`. Why: Mythify's
  job is evidence for agent work; product strategy belongs in your own tools.
  Leftover state is ignored and left in place: a `.mythify/products/` folder,
  an `active_product` pointer, and a plan's `product_ref` are never read,
  written, or deleted, and ledger records with a `product` key stay scoped
  records that never count for a step. `ROADMAP.md`, which `product show
  --markdown` rendered, is now a static file of outcomes, non-goals, and bets
  at `docs/maintainers/ROADMAP.md`.
  An agent following the old protocol text that runs `product create` now gets a
  usage error and should use `map create` for open decisions or `plan create`
  for work.
- `docs/DRIFT.md` and `docs/evidence/` (efficacy reproduction notes and smoke
  results), which described past releases rather than the current tool.

## [6.2.0] - 2026-11-09

Mythify 6.2.0 makes verification faster and more selective without trusting
self-report. It can reuse an identical passing run, flag a check that ran
fewer tests, name project checks, gate host hooks on evidence, bound review
loops, judge risk from the changed paths, and measure the flow. It adds
commands, flags, and record fields only; the new completion checks warn by
default and refuse only under strict context (plans started by
`campaign start`).

### Added

- `report --metrics [--json] [--plan NAME]` prints read-only flow metrics:
  per step, verify runs, failures, reused runs and seconds saved, executed
  seconds, and time from `started_at` to the first failing and first passing
  run (`n/a` without `started_at`); totals add test-count drops and findings
  review rounds with open, fixed, and dismissed findings. It never moves the
  report cursor and writes nothing.
- CI cancels superseded pull request runs through a workflow `concurrency`
  group; pushes to `main` are never cancelled.
- `verify run --reuse` and `plan verify --reuse` record an earlier passing run
  as reused, without executing the command again, when the command, git
  commit, worktree digest, Mythify version, and environment digest all match.
  The new record carries `reused_from` and `reused_duration_seconds`, counts
  for the step gate like a fresh run, and shows as reused in `history`,
  `status`, and `report`. Zero-test and no-op passes and failed runs are never
  reused. Every executed record gains `provenance.environment_digest`;
  `MYTHIFY_REUSE_ENV` names extra environment variables to include. Reuse is
  opt-in because the digest does not cover files ignored by `.gitignore`,
  services, or the network.
- A test-count ratchet. A passing run that executed fewer tests than the
  previous passing run of the same command records `test_count_drop` and
  warns. `step ID completed` compares the satisfying run with the step's
  baseline run and warns on a lower count; on a `strict_context` plan it
  refuses unless `--accept-test-drop REASON` is given, which is stamped on the
  step as `test_drop_accepted`. `campaign advance` takes the same flag, and
  `status` lists each command whose latest passing run dropped until a later
  run no longer does.
- Findings reviews with bounded rounds: `review round NAME` opens a round
  stamped with the commit and worktree digest it saw (or records a clean pass
  with `--clean`), `review finding` records a finding on the latest round, and
  `review resolve` marks it fixed or dismissed (a dismissal needs a reason).
  A new round is refused while an earlier finding is open, and round 4 needs
  `--rethink TEXT` explaining why the approach still stands after three
  rounds. A finding that repeats a dismissed one is refused; one that repeats
  a fixed one is recorded with `repeat_of` and a warning. `review show`
  reports whether the latest clean round still covers the current source,
  `status` lists open findings, a round-3 review without a clean pass, and a
  stale clean round (newest review only), and `prompt review` carries the
  re-review scope and the dismissed findings. `review prove` still accepts only blast-radius reviews.
- Risk from the changed paths. `protocol/classification-rules.json` (schema 5)
  gains `path_risk` globs, and `classify_paths` rates a list of paths high,
  medium, or low. A step stamps `started_commit` and `started_at` when it goes
  in progress. Completing a step whose changed paths are high risk needs a
  review that covers the current source and `--human-input TEXT`, the person's
  own words approving the change: it warns by default and refuses on a
  `strict_context` plan. The step records `risk`, `human_input`, and, when
  `MYTHIFY_RISK_GATE=0` waived the check, `risk_gate_waived`. `step` and
  `campaign advance` take `--human-input`, `plan show` prints a step's risk,
  and `route --json` adds `classification.diff_risk`, which makes the review
  advisory independent when the changed paths are riskier than the task
  wording.
- Named checks. `verify check NAME --set COMMAND` stores a command in
  `.mythify/checks.json` (names are `[a-z0-9-]+`; a command that cannot fail is
  refused), `verify check` lists them, and `verify check NAME` runs one and
  records an executed verification stamped with `check` and `check_template`.
  `{files}` expands to the changed files, or to `--files`, passed to the
  command as positional parameters (`"$@"`) so a file name is never parsed as
  shell text; with none, nothing runs and nothing is recorded. `--reuse`, `--timeout`,
  `--claim`, and `--json` are supported, and `MYTHIFY_DISABLE_RUN=1` refuses
  with exit 2. A step's `verify_command` may be `@NAME`: `plan verify` runs the
  check, a run of that check made while the step is in progress counts for it,
  and the step gate accepts any passing run of the check whatever its expanded
  text. `plan create` and `plan add-step` warn when `@NAME` is not defined yet.
  Prompt packets (`prompt next`, `prompt handoff`, `campaign prompt`) and
  `status` list the defined checks.
- `verify gate [--plan NAME] [--json]`, a read-only check for host stop or
  pre-commit hooks. It judges each in-progress step with the same rules as
  `step ID completed` (including stale evidence, and a test-count drop or a
  high-risk change under strict context), runs nothing, and writes nothing.
  Exit 0 means nothing is in flight without evidence; exit 2 means unverified
  work is in flight, with the step and the next command on stderr; exit 1
  means the active or named plan is missing or unreadable. See
  `docs/guide.md` (named checks and the verify gate).

### Changed

- The step evidence gate moved out of `scripts/mythify.py` into
  `scripts/mythify_step_gate.py`, with no change in behavior.

### Protocol

An agent following the 6.1 text now also: passes `--reuse` only when an
identical passing run proves the claim; notices a test-count drop and gives
`--accept-test-drop REASON` under strict context; runs named checks with
`verify check NAME`; lets `verify gate` block unverified work in a host hook;
records review rounds, fixes or dismisses each finding with a reason, never
raises a dismissed finding again, and rethinks the approach after three
rounds (`--rethink`); and asks the person for `--human-input` before
completing a step that changed high-risk paths, never writing those words
itself. `MYTHIFY_RISK_GATE=0` waives the risk check with a stamp.

## [6.1.0] - 2026-10-28

### Added

- Plan-backed campaigns: `campaign start|status|prompt|watch|advance|learn`
  and `prompt campaign`. Starting a campaign reuses the current plan unless
  a name is specified, preserving steps, results, and verification anchors.
  Advancement uses the plan's strict evidence gate. Prompts and watchers
  only steer the host; they do not launch another executor.
- Campaign continuation in `prompt next`, resume routing, typed MCP tools,
  and the installed chat skills.
- A campaign guide covering existing-plan preservation, evidence-gated
  advancement, learning, prompt watching, and installed-copy upgrade checks.

### Fixed

- Crafted active-plan pointers and plan-store symlinks can no longer direct
  plan or campaign reads and writes outside the plan directory.
- Campaign inspection leaves corrupt JSON unchanged and refuses to proceed,
  preserving the read-only behavior of status, prompt, and watch commands.

## [6.0.0] - 2026-10-02

### Summary

Major release: one runtime, model agnostic, smaller. Mythify is now standard
library Python 3.9+ end to end: the Node MCP server is gone, and `mythify mcp`
serves MCP over stdio by running the CLI for every tool call. Mythify no
longer names, ranks, routes to, or spawns any model, provider, or vendor CLI;
the host picks any subagent it wants, and delegated output stays material
until a `verify run` on the integrated result passes. The CLI goes from 36 to
22 top-level commands: 16 are removed, seven of them views folded into
`status`, and `product` (product planning with human gates and measured
outcomes) and `mcp` are added. The generated `AGENTS.md` shrinks from 36,510
bytes to 7,777. The 13 bugs reproduced in the 5.8 review, and the gate and
installer bugs found during the release reviews, are fixed with regression
tests. `scripts/lint.py` checks the repository for drift.

### Breaking changes

- Removed commands. The decision log in
  [docs/architecture.md](docs/architecture.md#decision-log) says why each
  went:
  - `classify` (read `classification` from `route --json`) and `host-model
    switch|status|clear`
  - `trace analyze|distill|compare|playbook|install-playbook`
  - `artifact probe|inspect|clean`
  - `eval scan|propose|baseline|verify|adopt|reject|list|show`
  - every `campaign` and `research` subcommand, and `prompt research`,
    `prompt analysis`, and `prompt campaign`
  - `workspace show`, `design create|alternative|approve|show`, and
    `review create`
  - the views `dashboard`, `harness`, `background`, `progress`, `readiness`,
    `timeline`, and `phase`
- Removed flags: `route --triage`, `--triage-engine`, `--triage-model`,
  `--triage-timeout`, `--platform`, `--effort`, `--speed`, `--session-model`,
  `--model-profile`, `--failure-count`, `--spawn-ceiling`, and
  `--reviewer-strength`; `plan create --horizon`, `--archetype`, and
  `--design`; `plan add-step --phase` and `--vertical-slice`; `map promote
  --horizon`; `outcome start --visibility`. The environment variables
  `MYTHIFY_PLAN_HORIZON`, `MYTHIFY_MCP_TOOL_PROFILE`, and
  `MYTHIFY_DISABLE_FANOUT` have no effect.
- Usage errors exit 64 instead of 2. Exit 2 now means only an unverified
  result: a check ran and did not pass (including `product check` gaps and an
  unmet outcome), or a command runner refused under `MYTHIFY_DISABLE_RUN=1`.
- Route ids are `direct`, `plan`, `map`, `product`, `outcome`, `review`,
  `failure_recovery`, and `handoff`. `failure` is renamed
  `failure_recovery`; `research`, `campaign`, and `prompt` are gone. Route
  JSON drops `model_policy`, `execution_adapter`, `plan_archetype`, and
  `maintainability_review`, and adds `loop_fit` and three advisories inside
  `classification`: `framing`, `parallelism` (with `chooser: "host"`), and
  `review`. `protocol/classification-rules.json` is schema 4.
- MCP tools are generated from CLI command paths and their argument keys
  follow the long CLI flag names. The 63-tool 5.8 surface becomes 37 typed
  tools plus the `mythify` tool, which runs any other command from an `args`
  array. Renamed tools:

  | 5.8 tool | 6.0 tool |
  | --- | --- |
  | `workflow_route`, `classify_task` | `route` (`classify_task`: pass `json: true` and read `classification`) |
  | `workflow_status`, `evidence_harness` | `status` |
  | `work_report` | `report` |
  | `plan_update_step` | `step` |
  | `plan_status` | `plan_show` |
  | `memory_store`, `memory_recall` | `memory_set`, `memory_get` |
  | `lesson_record`, `lesson_recall` | `lesson_add`, `lesson_list` |
  | `map_add_ticket`, `map_status` | `map_ticket`, `map_show` |
  | `outcome_progress` | `outcome_status` with no `name` |
  | `memory_clear`, `outcome_results`, `verification_history`, `prompt_packet`, `lineage_attach`, `lineage_status` | `mythify` with `args` such as `["memory", "clear", "KEY"]`, `["outcome", "results"]`, `["history", "--json"]`, `["prompt", "next"]`, `["lineage", "status", "plan", "NAME"]` |
  | `blast_radius_review_create`, `blast_radius_review_prove`, `blast_radius_review_status` | `mythify` with `["review", "blast-radius", ...]`, `["review", "prove", "NAME"]`, `["review", "show", "NAME"]` |

  `plan_create`, `plan_add_step`, `verify_run`, `verify_claim`, `reflect`,
  `outcome_start`, `outcome_check`, `outcome_status`, `outcome_stop`,
  `map_create`, `map_claim`, `map_resolve`, and `map_promote` keep their
  names. The fanout, adapter, probe, profile, design, maintainability,
  workspace, campaign, readiness, timeline, phase, background, and host-model
  tools are removed without a replacement.
- `CLAUDE.md` is a generated pointer that imports `AGENTS.md` with an
  `@AGENTS.md` line. `protocol check` accepts it only when it matches the
  generated text; a CLAUDE.md that adds rules beside the import fails with
  `pointer_drift` (check `AGENTS.md` alone if you keep your own CLAUDE.md).
  `AGENTS.md` is the only full protocol copy.
- `.cursorrules` is no longer generated. `protocol check` labels a leftover
  copy as legacy and checks it.
- Installer: `--claude-skills-root` and `--skip-claude-skills` are removed;
  `--skills-root PATH` is repeatable and, when omitted, installs into
  `DIR/skills` for each existing host directory (`$CLAUDE_CONFIG_DIR` or
  `~/.claude`, `$CODEX_HOME` or `~/.codex`, `~/.cursor`, `~/.agents`), else
  `~/.agents/skills`. `--protocol-profile`, `--install-chat-hook`, and
  `--hook-root` are removed. `--skip-mcp` is accepted and does nothing.
- `readiness` is gone with no user-facing replacement; it graded every
  project against Mythify's own release gates. `protocol check` no longer
  pins a release-gate manifest.
- `outcome status` with no name and no active outcome lists every outcome
  and exits 0, where 5.8 printed `[FAIL] No outcome found` and exited 1.
- `logs compact --json` reports `archived_artifacts` instead of
  `removed_artifacts`, and compaction keeps verification artifacts in place.
- `report --format json` event keys are record ids or content digests, and
  report cursors gain `seen_keys`. The handoff prompt packet's `source` is a
  plan, an outcome, or `workflow_state`.
- State folders and files of removed features (`research/`, `campaigns/`,
  `designs/`, `evals/`, `fanout/`, `host-model.json`, `workspace.json`) are
  ignored, not deleted, and `init` no longer creates them.
- `plan import` imports every task as a pending step. A task already checked
  in the artifact carries `artifact_checked: true` and completes only after
  its verify command passes while the step is in progress; 5.8 imported it
  as completed with no executed evidence.
- `MYTHIFY_DISABLE_RUN` disables every command runner for any value other
  than empty, `0`, `false`, `no`, or `off`; 5.8 runners matched only the
  exact string `1`.
- A concurrent `outcome check`, `outcome run`, or `outcome check --audit` on
  an outcome another process holds exits 1 without running anything.

### Added

- `mythify mcp` (`scripts/mythify_mcp.py`), a standard-library MCP server
  over newline-delimited JSON-RPC 2.0 stdio, launched by the same
  `bin/mythify-mcp`. It supports protocol versions `2026-07-28`, `2025-11-25`,
  `2025-06-18`, `2025-03-26`, and `2024-11-05`, answers `server/discover`,
  runs each call in the project root, bounds calls with
  `MYTHIFY_MCP_CALL_TIMEOUT` (default 900 seconds), and answers `ping` during
  a long call.
- Product planning: `product create`, `outcome`, `non-goal`, `bet`, `risk`,
  `check`, `approve`, `decide`, `promote`, `measure`, `show`, and `list`, with
  records in `.mythify/products/`. `product approve` and `product decide`
  refuse without `--human-input`; `product measure` records executed
  evidence; `product show --markdown` renders a roadmap. The router gains a
  `product` route and `prompt product`, and lineage gains the `product` kind.
  See `docs/product-planning.md` (removed in the next major release).
- `status --json` and `status --recent N`, with the executed and attested
  evidence breakdown, recent records, active plan, outcome, map, and product,
  and attention items (failed checks, no-op or zero-test passes, ledger chain
  breaks, legacy opt-outs, stale outcome evidence) sorted issues first.
- `summary --json`; `summary` lists outcomes, maps, and products.
- `protocol check` validates the CLAUDE.md pointer and the AGENTS.md it
  imports (`pointer_drift`, `missing_target`, `target_drift`), and reports
  `body_drift` when a copy's body no longer matches its header digest.
- `scripts/build_variants.py --check`, `scripts/build_commands_doc.py` with
  the generated [docs/commands.md](docs/commands.md), and `scripts/lint.py`,
  the maintainer drift gate with a self-test.
- [docs/architecture.md](docs/architecture.md) (replaces `docs/design.md`)
  with a decision log, `docs/DRIFT.md`,
  [docs/mcp.md](docs/mcp.md), [MAINTAINING.md](docs/maintainers/MAINTAINING.md), and
  [RELEASE-CHECKLIST.md](docs/maintainers/RELEASE-CHECKLIST.md) (replaces `docs/release.md`).

### Changed

- The protocol spine (`protocol/PROTOCOL.md`) is rewritten for any model and
  checked against the code: no-op verifiers warn rather than fail, `plan
  verify` runs the stored command, and `--mode hitl` task tickets need human
  input.
- Classification: a prompt of twelve words or fewer is trivial only when it
  matches no task, risk, or route term; a destructive verb is high risk
  unless the five words after it name only a code-local object, and a
  destructive object anywhere in the prompt keeps it high. "remove an unused
  import in utils.py" routes direct; "delete the comment column from the
  users table" routes to a plan at high risk. Research-like prompts route to
  `map` when they ask several foggy questions, else `direct`; full-send
  prompts route to `plan`, or to `handoff` when a plan is active.
- The no-op verifier check also flags `/usr/bin/true`, `true` with
  arguments, and `: ignored`.
- The MCP tool listing is about 30 KB, down from about 68 KB.
- `protocol/workflow-router.json` is version 3: the `priority` and
  `output_fields` keys, which no code read, are removed. The selection order
  lives in the router code.
- Help text matches behavior for `plan` (lists `verify`), `outcome start
  --allowed-paths` and `--escalate-after` (`outcome run` enforces both,
  `outcome check` reports scope and counts no failure streak), and `map
  verify` (the resolve gate accepts any passing run of the ticket's command
  since the claim). Every `review` and `lineage` argument
  has help.
- CI's `Repository hygiene` job runs `scripts/lint.py` in place of the
  separate generated-file, prose, and inline ASCII steps, and the release
  workflow runs it before packaging.
- The CLI archive ships `AGENTS.md`, `CLAUDE.md`, and every doc that a
  shipped doc links to.

### Fixed

- `init` rewrote `.gitignore` with mode 0600. It keeps the file's mode, or
  the umask default for a new file.
- `plan import` warns when a task has no Verify command, because such a step
  completes on any passing run, and tells the agent to complete a step before
  flipping its checkbox.
- "build a roadmap" and "create a roadmap" routed to `plan` as features; a
  product term now wins a tie against a generic verb and routes to `product`.
- `~/.mythify`, the global lessons root, was discovered as the workspace for
  every uninitialized project under HOME. Discovery skips it, and `init` in
  HOME exits 1.
- Usage errors exited 2, the code of an unverified verdict. They exit 64.
- `logs compact` invalidated the integer evidence cursors of in-progress
  steps and claimed map tickets, so a passing run was refused afterwards.
  Steps and tickets store `verification_anchor`, a line hash that survives
  compaction.
- `report --since last` dropped events recorded in the same second as the
  cursor. Events are keyed by record id or digest, and the cursor keeps the
  keys it has seen.
- `review prove --command true` satisfied the merge gate. No-op proof
  commands are refused, and only a run of the recorded merge-gate command
  sets `merge_gate.verified`. The no-op check reads the command's `;`,
  `&&`, and `||` list and unwraps `env`, `command`, and `sh -c`, so `true;`,
  `exit 0;`, `(true)`, `sh -c true`, `/bin/echo ok`, and `pytest || true`
  are refused by `review prove` and `product measure` too. It stays a
  heuristic.
- `lineage attach` rewrote immutable blast-radius reviews, orphaning their
  proofs. It refuses kinds `review` and `verification`.
- Host-supervised `outcome check` had no frozen-path baseline, so a
  committed change under a frozen path passed and a file dirty before start
  stopped the loop. `outcome start` records `frozen_baseline.manifest`, the
  sha256 of every covered file on disk, and every check and run iteration
  compares against it.
- Frozen paths and the review fingerprint trusted git's view of the
  worktree, so an edit to a file flagged assume-unchanged or skip-worktree,
  or a file hidden by `.git/info/exclude`, passed as untouched. Frozen paths
  hash files on disk; `worktree_digest` is unavailable (proof refused) while
  a flagged entry exists and covers the exclude files outside the worktree;
  `outcome run` stops when those change.
- `map verify` records carried no `plan` or `step_id` keys, so the step gate
  read them as legacy evidence for every step of every plan. Every executed
  record carries the step keys, and a record scoped to a map ticket, product,
  review, or outcome is never legacy evidence.
- `MYTHIFY_REQUIRE_HUMAN_INPUT=0` waivers showed in `status` only while the
  variable was set in its own environment. `status` lists every waived
  decision that still governs live work, and `map show`, `plan show`, and
  `product show` mark them.
- `status` reported `MYTHIFY_DISABLE_RUN=" 1"` as active while the runners
  still executed. Runners and `status` share one parse.
- Parallel `outcome check` calls each spent the same iteration budget slot.
  check, run, and audit hold a per-outcome lock.
- `outcome run` charged the iteration and cost only after the agent, the
  verifier, and the record write finished. A killed or timed-out run, or an
  agent printing a `MYTHIFY_COST` too large for a float, spent nothing, so
  the agent ran past `--max-iterations` and `--max-cost`. The iteration and
  a default cost of 1.0 are reserved before the agent starts, an attempt
  whose process ended early is logged as interrupted and stays counted, and
  an unrepresentable cost spends the whole budget.
- A metric that printed a number too large for a float crashed
  `outcome check` before it recorded anything. It is recorded as no score.
- `outcome start --metric-floor nan --supersede REASON` retired the active
  loop, then crashed before writing the new one. A non-finite floor is
  refused first, and the new outcome is written before the old one is
  retired.
- `product measure` shipped a bet on a green measurement recorded before
  the bet was promoted, even while the product was a draft. `product
  promote` stores `promoted_anchor`, and shipping and the
  `completed_plan_unmeasured` flag count only measurements after it.
- `install_user.sh --project P` ran `init` with the caller's environment, so
  an exported `MYTHIFY_DIR` or an ancestor `.mythify` received the state
  outside the install transaction. It pins `MYTHIFY_DIR` to `P/.mythify`,
  adds `.mythify/` to `P/.gitignore` itself, and fails (rolling back) when
  the state was not created.
- `loop-fit` told the agent to fan out builder workers for a quality climb.
  It leaves delegation to the host.
- MCP argument building let a multi-value option swallow positionals and
  accepted flag-like items. Options come first, then `--`, then
  positionals.
- An MCP timeout or cancel left the verify child running. The CLI forwards
  SIGTERM and SIGINT to the child's process tree and exits 143 or 130.
- `prompt next` printed `Source: workflow_state None` with no plan or
  outcome. It names the source it used.
- Dead helpers `write_jsonl_atomic`, `self_driving_scope_violations`,
  `verification_freshness`, and `tail_text` are removed.
- `worktree_digest` ran one `git hash-object` per untracked file. One batched
  call computes the same digest.
- `logs compact` deleted verification artifacts that archived records still
  referenced. They stay.
- MCP `verify_run`, `outcome_check`, and `blast_radius_review_prove` ran
  commands in the MCP server's working directory instead of the project
  root. Every call now runs the CLI in the project root.
- The strict step gate and the task-ticket gate of `map resolve` accepted
  any passing run since the step started or the ticket was claimed, so a
  pass followed by a failing run of the same command still completed the
  step or closed the ticket. Only the latest matching run of each command
  counts.
- A new plan reused an archived plan's slug, and a step completed straight
  from `pending` counted the archived plan's records from the same second.
  Every new plan stores `verification_anchor`, and a slug held by a live or
  archived plan is never reused.
- The worktree fingerprint covered the state directory whenever `.mythify/`
  was tracked or not ignored, as after `init` with `MYTHIFY_DIR` set. Every
  ledger write moved it, so `review prove` always failed and an imported
  plan's steps could never complete. The fingerprint leaves the state
  directory out, and `init` with `MYTHIFY_DIR` adds `.mythify/` to the
  parent's `.gitignore` inside a git work tree.
- `outcome start --frozen-paths` with an absolute or misspelled path
  protected nothing while printing that it was enforced. An absolute path
  inside the project root is stored relative to it, and a path outside the
  root or naming no existing file or directory is refused.
- The `model-agnostic` lint missed prefix, flag, and environment-variable
  forms of the removed routing names, and vendor names inside identifiers.
  Routing identifiers match as prefixes with `_` and `-` alike, and model
  and vendor names match between letter-only boundaries.
- The strict step gate filtered runs by step scope before it picked the
  latest run of a command, so a failing run of the step's own
  `verify_command` stamped to another step, a map ticket, a review, or an
  outcome left an earlier pass standing, and the step completed on red. The
  latest run of the command since the step started decides, wherever it was
  recorded; only the passing run must be scoped to the step.
- `verify run` and `outcome check` stamped the first in-progress step of the
  active plan, so with two steps in progress (godplans `[P]` tasks) or a step
  of a non-active plan, `step N completed` was refused after a passing run of
  that step's exact `verify_command`. A run is stamped to the in-progress
  step whose `verify_command` equals the command, searching the active plan
  first and then every other plan, and the refusal names the step a passing
  run was recorded for.
- Upgrading from 5.8.0 left part of the old install behind. A default
  install's `mcp-server/` (its Node code and `node_modules`) was reported as
  files Mythify does not own and never removed, and a `--skip-mcp` install
  was kept whole because it had no `bin/mythify-mcp`. The installer reads the
  launchers and runtime directories from the old manifest and removes each
  one whose marker matches; `--uninstall` on a 5.8.0 data root does the same.

### Removed

- The Node MCP server (`mcp-server/`), its npm package and dependencies, the
  `.mjs` parity checkers, and the Node steps in CI and release workflows.
- Modules for model policy, model routing, model triage, host model, trace,
  artifacts, evals, workflows, workspace, designs, plan horizon, protocol
  profiles, and the status views; `scripts/local_model_eval.py`,
  `scripts/local_eval_policy.py`, and `scripts/mythify_chat_report_hook.sh`.
- `protocol/model-capabilities.json`, `operation-registry.json`,
  `tool-profiles.json`, `surface-manifest.json`, `release-gates.json`,
  `loading-profiles.json`, `artifact-hygiene.json`, and `protocol/variants/`.
- `.cursorrules`, `docs/design.md`, `docs/release.md`, `docs/archive/`, and
  the research, spike, watchlist, and host-specific integration docs.
- The `agents/openai.yaml` files in every skill.

### Migration notes

1. Reinstall: run `scripts/install_user.sh` from the 6.0.0 checkout or CLI
   tarball. Node is no longer needed. MCP host configs that launch
   `bin/mythify-mcp` keep working; see [docs/mcp.md](docs/mcp.md).
2. Regenerate drop-ins: copy the 6.0.0 `AGENTS.md` and `CLAUDE.md` (the
   generated pointer) into each project, and run `mythify protocol check`.
   If your CLAUDE.md holds your own instructions, keep them and run
   `mythify protocol check AGENTS.md`.
3. Delete `.cursorrules`; 6.0 does not maintain it.
4. Update saved prompts, skills, and scripts that name MCP tools, using the
   table above, and scripts that treat exit 2 as a usage error.
5. Replace `classify` with `route --json`, the views with `status` (or
   `status --json`), `readiness` with your own `verify run` checks, and
   `outcome_progress` with `outcome status`.
6. Product replaces design: record the why, user, outcomes, and bets with
   `product create`, `product outcome`, and `product bet`, then `product
   promote` a bet into a plan.
7. Leftover `.mythify/research/`, `campaigns/`, `designs/`, `evals/`,
   `fanout/`, `host-model.json`, and `workspace.json` can be deleted by hand.

## [5.8.0] - 2026-08-19

Minor release: executable blast-radius safety cases. Mythify can now record the
one fact a change depends on, separate confirmed, cleared, and unproven risks,
and bind proof to the exact reviewed worktree instead of accepting a persuasive
writeup or a later dirty state.

### Added

- Added `review blast-radius`, `review prove`, and type-aware `review show`
  commands. A safety case records changed paths, one safety fact, proof depth,
  structured risk likelihood and impact, cleared checks, and the cheapest
  pre-merge verifier.
- Added matching `blast_radius_review_create`,
  `blast_radius_review_prove`, and `blast_radius_review_status` MCP tools with
  the same immutable review and evidence-linking contract.
- Added typed `review` lineage so executed verification records point to the
  exact immutable safety-case revision they prove.
- Added `provenance.worktree_digest`, a SHA-256 fingerprint over the tracked
  binary diff and untracked file hashes. Dirty-to-dirty source movement now has
  a concrete identity in both runtimes.
- Added cross-runtime tests that create a dirty safety case through the CLI,
  prove it through MCP, and confirm that both runtimes use the same fingerprint
  without mutating the parent review.
- Added `docs/blast-radius.md` with the safety-case workflow, proof ladder,
  schema, evidence boundary, and attribution to the MIT-licensed pstack
  `blast-radius` skill.

### Changed

- Review routing now recognizes `blast radius`, `what could this break`, and
  small-diff distrust prompts. Review packets direct agents past symbol search
  into lifecycle timing, wire formats, storage, flags, pinned dependencies,
  local patches, and cross-language consumers.
- Review packets now require one explicit safety fact, proof depth 1-5, honest
  confirmed, cleared, and unproven dispositions, and the cheapest executable
  check before merge. Proof below executed depth 4 remains unproven.
- Expanded the public MCP surface to 63 tools: 60 core tools and 3 fanout tools.

### Security

- Blast-radius proof refuses stale change fingerprints and honors
  `MYTHIFY_DISABLE_RUN=1` before executing a command.
- Proof output uses the existing bounded, redacted verification runner, and a
  passing command that changes reviewed source is refused.
- Safety-case files remain immutable. Proof status is derived from append-only
  verification records with exact review lineage and source provenance.

## [5.7.0] - 2026-08-19

Minor release: concrete user-facing prose with an honest evidence boundary.
Mythify now tightens final responses, documentation, and generated prompt
packets while keeping subjective writing judgment separate from executable
verification.

### Added

- Added a packaged communication-quality reference for chat responses,
  documentation, research summaries, release notes, pull request text, commit
  messages, and prompt-writing tasks. The pass removes boilerplate, vague
  claims, promotional language, and filler while preserving precise domain
  terms, quotations, logs, commands, and legal text.
- Added `protocol/prose-quality.json` and
  `scripts/check_prose_quality.py`. The dependency-free checker scans maintained
  Markdown for configured dash characters, decorative symbols, and canned
  phrases. It reports only mechanical findings and explicitly makes no claim
  about voice, originality, or human authorship.
- Added focused clean and negative fixtures plus tests for manifest scope,
  skill packaging, CLI behavior, Unicode rules, prompt-runtime parity, and
  release-gate wiring.
- Added `docs/prose-quality.md` with the rewrite process, check contract,
  evidence boundary, and attribution to the MIT-licensed pstack `unslop` skill.

### Changed

- Every CLI and MCP workflow prompt packet now carries the same compact
  instruction to name actors, actions, evidence, or measurements and preserve
  exact technical terms.
- The canonical protocol and focused chat skills now apply the rewrite pass to
  final user-facing output.
- The release gate and tag-triggered workflow now run the mechanical prose
  check before packaging and publication.

## [5.6.0] - 2026-08-17

Minor release: HumanLayer-inspired code quality controls. Mythify now preserves
more diagnostic context, makes design intent and artifact relationships durable,
and lets MCP hosts expose only the capability surface they need while keeping
the full backward-compatible default.

### Added

- Added generated `full` and `thin` protocol loading profiles with pinned body
  hashes, installer selection, deterministic instruction-footprint reporting,
  and a fail-closed full fallback.
- Added direct, RPI, and design-heavy plan archetypes, explicit product, system,
  and program design phases, verified vertical-slice contracts, and durable
  design alternatives with approval records.
- Added bounded, redacted stdout and stderr artifacts for shared verifier runs
  in both runtimes. Compact output remains the default, failures point to
  retained artifacts, common test summaries add a display-only test count, and
  log compaction removes retired artifacts.
- Added typed lineage for research, maps, designs, plans, outcomes, and executed
  verifications, including current, stale, missing, and unknown parent states
  surfaced in ordinary dashboard, harness, and summary views.
- Added structured maintainability review records for interface depth, locality,
  seam count, deletion cost, invalid-state exclusion, and test validity. These
  records stay material-only and cannot satisfy executable completion gates.
  Design-heavy and refactor routes return an advisory review packet, and
  recurring concrete findings produce executable eval-scenario candidates.
- Added MCP tool profiles selected through `MYTHIFY_MCP_TOOL_PROFILE`: `core`,
  `workflow`, `execution`, `quality`, `lifecycle`, and the default `full` profile.
  `tool_profile_status` reports exact registered tool and description-byte
  budgets without making a quality claim.
- Added shared `.mythify/workspace.json` and private
  `.mythify/workspace.local.json` configuration. Local repository paths can be
  adapted without weakening shared authorization, frozen paths, or worktree
  isolation, and both CLI and MCP inspection remain read-only.
- Added the source-backed HumanLayer integration study at
  `docs/humanlayer-integration-research.md`.

### Changed

- Expanded the public surface to 36 top-level CLI commands and 60 MCP tools,
  consisting of 57 core tools and 3 fanout tools.
- Split verification command handlers and workspace logic into focused modules
  so all first-party runtime files remain within the source-size guard.

### Security

- Verification artifacts are size-capped and redacted before persistence.
- MCP profile selection validates every tool against the canonical surface and
  refuses unknown profiles.
- Workspace paths must exist inside the project root, identify Git checkouts,
  and preserve shared isolation and authorization constraints.

## [5.5.0] - 2026-08-17

Minor release: guarded artifact hygiene and the MCP 2026 protocol. Mythify can
now use the watermarks-remover project through an external service without
vendoring its cleaners, research models, or heavy backends. The adapter keeps
service output material-only and places explicit trust and mutation boundaries
around artifact inspection and cleaning.

### Added

- Added `artifact probe`, `artifact inspect`, and `artifact clean` to the CLI,
  plus the matching `artifact_probe`, `artifact_inspect`, and `artifact_clean`
  MCP tools. The integration probes health and capabilities, supports exact
  version pinning, defaults to loopback, refuses redirects, restricts bearer
  auth to `WATERMARKS_SERVER_API_KEY`, caps inputs and responses, and requires
  separate remote-service and data-upload acknowledgements.
- Added deterministic and heuristic finding normalization while preserving the
  raw service report. Stylometry remains advisory. Ordinary prose frontmatter
  value matches on `description`, `title`, `summary`, and `keywords` are
  downgraded by default, while provenance keys and suspicious Unicode remain
  actionable. Callers can add exact allowlist entries or disable the built-in
  allowlist.
- Added guarded cleaning for owned or authorized artifacts. Cleaning requires
  explicit authorization and a separate output path, refuses symbolic links
  and implicit overwrites, inspects before cleaning, validates returned base64,
  re-inspects the returned bytes, and writes atomically. If normalization leaves
  no actionable deterministic finding, it writes a byte-identical output
  without calling `/clean`, which prevents allowed-only prose metadata from
  being removed. In-place cleaning is not exposed.
- Added the shared `protocol/artifact-hygiene.json` contract and its packaged
  mirror, focused CLI and MCP tests, live service compatibility validation, and
  user, protocol, architecture, integration, packaging, and release docs.

### Changed

- Updated the MCP server to support the stateless `2026-07-28` protocol while
  retaining legacy `2025-03-26` client compatibility in the test suite.
- Expanded the public surface to 32 top-level CLI commands and 50 MCP tools,
  consisting of 47 core tools and 3 fanout tools.
- Artifact service output explicitly reports
  `artifact_service_output_not_verification`, writes no Mythify state, and
  counts as evidence only when a caller records an executed command through
  `verify run` or `verify_run`.

### Security

- Remote artifact services are denied by default, embedded URL credentials,
  query strings, fragments, and redirects are refused, and remote artifact
  uploads require a separate acknowledgement.
- Cleaning cannot target the input, a symbolic link, or an existing output
  without explicit overwrite intent. Returned bytes are size-capped and must
  pass a second inspection before the atomic destination write.

## [5.4.0] - 2026-08-06

Minor release: the open-ended quality-climb advisory. Some goals have no
executable done-condition at all, only a reference bar ("as good as
Linear"). Mythify previously routed those to "do it directly"; this release
gives them their own honest loop shape, adapted from the community aim-prompt
pattern without importing its epistemology: the critic stays material, the
budget stays mandatory, and the human stays the brake.

### Added

- Added an open-ended quality-climb advisory across the stack, distilled from
  the aim-prompt pattern (fan-out builders, one separate harsh critic, blind
  side-by-side comparison against a named reference) while keeping Mythify's
  evidence rules intact. `classify` and `classify_task` detect quality-climb
  language through a shared `quality_climb` section in
  `protocol/classification-rules.json` (both copies) and return
  `quality_climb`, `quality_climb_reason`, and `quality_climb_protocol`
  fields identically in both runtimes, with interop parity locked by test.
  `loop-fit` gains a fifth gate and a `quality_loop` recommendation for
  open-ended climbs with no machine-checkable done-condition: builder
  fan-out plus one separate harsh critic that blind-compares the integrated
  deliverable with the named reference, critic verdicts recorded with
  `verify claim` as second-class material, any executable check still gating
  completion through `verify run`, and a mandatory brake line stating that
  the loop has no self-stop, so an explicit budget or the human is the
  brake. Quality-climb terms load from the shared manifest, so the classify
  and loop-fit advisories cannot drift.

### Changed

- The review prompt packet (CLI `prompt review` and MCP `prompt_packet`) now
  carries a critic protocol for subjective quality: name a best-in-class
  reference, judge blind side by side, grade the integrated deliverable
  rather than intermediate artifacts, and keep critic verdicts material
  while executed checks stay the completion gate. Both runtimes render
  identical lines, locked by a new interop test.
- `loop-fit` no longer treats the bare imperative "build" as a
  machine-checkable done-condition; only build-outcome phrases ("build
  passes", "build succeeds", "build is green", "green build") count, so
  "build a site at the level of X" reaches the quality-climb gate instead of
  being misread as verifiable.
- The protocol text adds the quality-climb loop shape to the PLAN step,
  extends the fanout delegation discipline with integrated-deliverable
  evidence phrasing, and updates the `classify` and `loop-fit` quick
  reference rows.

### Fixed

- `eval baseline` now checks zero-test output before the green refusal, so a
  verifier that collected no tests is reported as "Baseline unusable" on
  every supported Python. On Python older than 3.12, unittest exits 0 when
  it collects nothing, and the old order misreported that run as a green
  baseline; this was the standing Python 3.9 CI failure on main.

## [5.3.0] - 2026-08-06

Minor release: the eval evolution loop. Mythify could measure whether the
protocol helps but had no way to grow the harness that measures it. This
release adds that path and builds it out of refusals, so an agent cannot
propose, pass, and adopt its own evals.

### Added

- Added the eval evolution loop, a CLI-only `eval` command family
  (`scan`, `propose`, `baseline`, `verify`, `adopt`, `reject`, `list`,
  `show`) that grows the local evaluation harness without an agent grading
  its own homework. `eval scan` surfaces failure reflections, failing
  executed verifications, repeated failing commands, and recent lessons as
  read-only material. `eval propose` registers one validated candidate
  scenario per proposal, refuses a scenario verifier that can never fail or
  never pass, and fixes the proposal's verify command to its own red-baseline
  check with no override. `eval baseline` refuses a candidate whose verifier
  already passes on the unmodified files, and also refuses a nonzero exit that
  means the verifier never ran (not found, not executable, collected no
  tests, or zero-test output). `eval adopt` requires both the human's words
  (`--human-input`, waivable only by `MYTHIFY_REQUIRE_HUMAN_INPUT=0` with a
  stamped waiver) and a passing executed run stamped with that proposal, so
  another proposal's run, an unrelated run of the same command, and evidence
  renumbered by `logs compact` all behave correctly. Adopted registry entries
  carry an `adoption` provenance block; entries written by hand are reported
  as unprovenanced. State lives in `.mythify/evals/proposals.json` and
  `.mythify/evals/scenarios.json`.
- Added external scenario loading to `scripts/local_model_eval.py`:
  `--scenario-file PATH` (repeatable, with `MYTHIFY_EVAL_SCENARIOS` as the
  flagless fallback) loads validated scenarios beside the built-ins, so the
  adopted registry runs through the same harness and the same
  verifier-exit-code metric. Validation is shared with the CLI through the
  new `scripts/mythify_eval_scenarios.py` and is fail-closed on bad names,
  unsafe file paths, unknown keys, and collisions with built-in scenarios.
  The auto profile stays pinned to built-in scenarios, an external scenario is
  scored and prompted with its own verifier rather than a hardcoded one, and
  the harness parser sets `allow_abbrev=False` so an abbreviated
  `--scenario-fil` cannot slip past the pre-argparse scan.

## [5.2.0] - 2026-08-04

Minor release: graph-engineering hardening. The exit-code anchor stays the
ground truth; this release pairs it with watchers for the cheap ways a green
exit code detaches from the work it stands for, freezes the rules the
optimizer could previously thaw silently, and gives loop collisions a
vocabulary. Every behavior ships in both runtimes.

### Added

- Added advisory evidence-quality guards (`mythify_evidence_guard.py`,
  `evidence-guard.js`). `plan create`, `plan add-step`, and `map ticket` warn
  when a stored verify command is a no-op (`true`, `:`, `exit 0`, a bare
  `echo`), and the evidence harness flags recent trivial passes: a green run
  whose command can never fail or whose output reports zero tests
  (`Ran 0 tests`, `collected 0 items`, `no test files`, `0 passing`).
- Added legacy opt-out visibility. The harness names every active gate opt-out
  (`MYTHIFY_REQUIRE_VERIFIED_STEP=0`, `MYTHIFY_REQUIRE_HUMAN_INPUT=0`,
  `MYTHIFY_DISABLE_RUN=1`); a completion recorded under the disabled strict
  gate stamps `strict_gate_waived` on the step, and a HITL ticket resolved
  under the disabled human gate stamps `human_input_waived` on the ticket.
  Both waivers surface as attention items. The knobs keep working; they no
  longer work silently.
- Added provenance movement to the step gate. Completing a step compares the
  passing run's recorded commit and worktree state against the present:
  visible movement (commit changed, or a clean-at-run tree now dirty) warns by
  default and refuses under `strict_context`. The dirty-at-run, dirty-now dev
  loop stays silent.
- Added outcome loop hardening: `--metric-floor N` makes the metric a real
  counter-watcher (a green verifier with a score below the floor does not
  succeed, and regressions against `best_metric_score` are stamped on the
  iteration); `--frozen-paths` is an enforced deny-list in every mode, the
  held-out set the loop must never touch; a first-iteration success carries a
  vacuity caution to confirm the verifier can fail; and starting a second
  outcome while one is active is refused unless `--supersede REASON` retires
  the old loop with durable lineage (`supersedes` / `superseded_by`).
- Added `outcome check --audit`: re-run a finished outcome's verifier without
  mutating its history. A red audit stamps `evidence_stale` on the goal and
  surfaces in status, progress, and the harness; a green audit clears it.
- Added a verifier-drift watcher: when an outcome's recorded iterations ran
  different verify commands (or the stored command changed after the fact),
  background and harness views flag that the sensor may have been tuned.
- Added loop-collision vocabulary: `route` names every active loop family
  (campaign, outcome, map, research, plan) and which one steers under the
  documented priority order whenever more than one is live.
- Added a question-the-reference line to the failure prompt packet: after two
  or more consecutive failures of the same verifier, the packet asks whether
  the success criterion itself is right and routes that doubt to a grilling
  ticket instead of another blind attempt.
- Added ledger chaining: every verification record carries `prev_sha256`, the
  hash of the raw line before it, in both runtimes. The harness flags chain
  breaks as tamper evidence, and `logs compact` preserves raw line bytes so
  retained links survive compaction.
- Added a frozen-node pin for the release gate manifest: `protocol check` now
  verifies `protocol/release-gates.json` and its packaged mirror against a
  digest embedded in the CLI, the same pattern as `PROTOCOL_SOURCE_SHA256`.

### Changed

- `map resolve --out-of-scope` no longer bypasses the human-input gate:
  ruling a human's question out of scope is itself the human's call, so a
  HITL ticket requires `--human-input` on every resolution path.
- Protocol handshake checking moved from `scripts/mythify.py` into
  `scripts/mythify_protocol.py`; `scripts/build_variants.py` now rewrites the
  hash constant there.

## [5.1.0] - 2026-07-31

Minor release: a wayfinding decision map for work that is too big for one
session, with Mythify's evidence discipline applied to decisions.

### Added

- Added the `map` command family and six `map_*` MCP tools: a durable decision
  map with a destination, decision tickets on a blocking frontier, a
  `Not yet specified` fog register, and an `Out of scope` register. Tickets
  resolve questions rather than build slices.
- Added human-in-the-loop enforcement to resolutions. A `grilling` or
  `prototype` ticket cannot be resolved without `--human-input`, so an agent
  cannot answer its own question and call it settled. `MYTHIFY_REQUIRE_HUMAN_INPUT=0`
  is the explicit legacy opt-out, mirroring `MYTHIFY_REQUIRE_VERIFIED_STEP`.
- Added `map verify`, which runs a task ticket's own verify command and records
  the executed evidence stamped with `map`, `ticket_id`, `ticket_title`, and
  `ticket_type`. A ticket that stores a verify command cannot be resolved
  without a passing exit-0 run recorded since the claim.
- Added claim discipline: a ticket must be claimed before any work, blocked
  tickets cannot be claimed, and one claimant holds one decision ticket at a
  time. Research tickets are exempt and run in parallel.
- Added `map promote`, which hands a map with no open tickets and no
  ungraduated fog to a plan whose goal is the destination and whose `source`
  block carries every decision and scope boundary that was settled.
- Added a `map` workflow route and a `map` prompt packet to both runtimes, so
  a foggy prompt routes to charting instead of premature planning.

### Changed

- The MCP surface is now 47 tools: 44 core plus 3 fanout.
- `plan show` renders a map-sourced plan's decisions and out-of-scope register
  instead of the godfiles import line.
- Split `mythify_plan_import.py`, `mythify_map_parser.py`,
  `mcp-server/src/map-tools.js`, and `mcp-server/src/prompt-packets.js` out of
  their parent modules to keep every runtime source file under the size guard.

### Compatibility

- All existing commands, tools, state formats, and verification rules are
  unchanged. Projects that never chart a map see no behavior difference; the
  `maps/` state directory is created on `init` and stays empty.

## [5.0.0] - 2026-07-14

Major release: provider-neutral model routing and native Claude UltraCode
workflows, while preserving host-owned permissions and deterministic evidence.

### Added

- Added provider-neutral `utility`, `balanced`, `strong`, and explicit-only
  `max` model routing with bounded verifier-failure escalation and runtime
  Cursor model discovery.
- Added a native `claude-ultracode` MCP fanout engine. Router-selected dynamic
  workflow candidates can launch one Claude workflow, monitor it through
  `fanout_status`, and ingest its final material through `fanout_results`.
  The adapter requires Claude Code 2.1.203 or newer and fails closed before job
  creation when UltraCode is unavailable.

### Changed

- Separated autonomy, execution topology, capability profile, reasoning effort,
  independent review, and verification into explicit model-router axes shared
  by the CLI and MCP runtime.
- Replaced fixed Cursor model assumptions with live catalog discovery and
  provider-local matching. OpenAI and Claude mappings now come from the shared
  model capability manifest.
- Extended workflow routing to return a native UltraCode lifecycle contract
  without adding public tools or recreating Claude's workflow runtime.

### Compatibility

- The MCP surface remains 41 tools. Existing commands, state formats, and
  deterministic verification rules remain available.
- Legacy `fast`, `standard`, and `frontier` profile inputs remain aliases for
  `utility`, `balanced`, and `strong`.

## [4.3.0] - 2026-07-13

### Added

- Added provenance freshness, exact-command release gates, deterministic flat
  release checksums, standalone CLI packaging, efficacy evidence, and runtime
  modularity guards.
- Added fail-closed scoped self-driving baselines and verifier-command binding
  for plan completion evidence.

### Changed

- Aligned CLI and MCP shared state contracts, launcher-first guidance,
  distribution documentation, and release assets for the 4.3.0 release.

## [4.2.0] - 2026-07-04

### Added

- Added `docs/tool-use-contract.md`: a deferred-tool discovery-discipline
  guardrail (never invoke a tool from a guessed schema; load its real schema
  first), linked from `docs/README.md`.
- Freshness routing: the `research` task type gains interrogative-anchored
  terms ("what is the current pricing", "check the live status", "how much
  does it cost") in both mirrored `classification-rules.json` copies, so clean
  freshness questions route to research. The terms only tip classification
  scoring; they are deliberately kept out of the route-forcing term list so
  ordinary coding tasks are not pulled into research.
- Research provenance advisory: `research summary` and `research add-claim` now
  flag a claim with no cited source, or a cited source with no URL, as
  "material, not verification". No rejecting validator is added; empty-URL
  sources are still accepted.
- High-stakes prompt guidance: the failure and review prompt packets gain one
  self-gating line asking for 2-3 labeled approaches with tradeoffs when a fix
  is hard to reverse. No new packet kind; route, kind, and next command are
  unchanged.
- Evidence-harness reminders: two attention items computed from existing
  durable state, a windowed verification-drift signal and a self-resetting
  long-run-without-executed-verify signal. Both stay silent on small or
  executed-evidence sessions, and the CLI and MCP runtimes emit identical text.

### Changed

- Memory guidance (`skills/mythify/references/memory-system.md`): recall memory
  silently when relevant; never surprise the user with unrelated memory or
  narrate the memory mechanics.

## [4.1.0] - 2026-07-04

### Added

- Added the read-only `loop-fit TASK [--json]` advisory. It assesses a task
  against ordered loop-worthiness gates (is there a machine-checkable
  done-condition, does the work recur, is there a reproduction environment,
  does it need human judgment) and recommends a bounded self-driving loop
  (`outcome run`), a supervised loop or verifier-gated plan, or doing the task
  directly, with the criteria, matched signals, and a suggested next command.
  It runs nothing, records no evidence, and needs no `.mythify` workspace.
  Registered in the surface manifest (29 CLI commands). The staged-gate
  structure draws on general decision-checklist design guidance (evaluate fit
  in ordered steps, fail the cheapest disqualifier first) and the loop
  engineering four-condition test.

## [4.0.0] - 2026-07-04

Major release: one unified evidence spine, bounded autonomy, and honest
hardening. No new runtime dependencies; the CLI stays zero-dependency Python.

### Added

- Unified evidence spine: plan steps carry a first-class `verify_command`
  across `plan create --steps`, `plan add-step --verify`, `plan import`,
  outcomes, and campaigns (CLI and MCP schema). New `plan verify ID` runs a
  step's own verify command and records the evidence scoped to that step, so
  the strict-evidence gate is satisfied and `step ID completed` passes.
- Bounded self-driving loop: `outcome start --agent CMD` marks a loop
  self-driving, and `outcome run` fires the agent, runs the verifier, records
  evidence, and repeats until success, the iteration budget, the cost budget,
  a scope violation, or a consecutive-failure escalation. Stays evidence-first
  (the verifier decides success) and bounded at all times.
- Cost budget ledger: `outcome start --max-cost N`. Each iteration costs what
  the agent reports via a `MYTHIFY_COST=<n>` line, else one unit; the loop
  fails when the cumulative cost reaches the ceiling.
- Escalation: `outcome start --escalate-after N` stops and hands back to a
  human after N consecutive failed verifications.
- Git-worktree isolation for fanout: a task with `isolation: "worktree"` runs
  in its own git worktree on a fresh branch so parallel writers cannot collide.
  A worker that changed files leaves its branch to merge; one that changed
  nothing is cleaned up. Falls back to the shared root off git.
- New tests: `tests/test_evidence_spine.py`, `tests/test_autonomy.py`,
  `tests/test_routes.py` (all-route matrix), a worktree isolation test, and
  CLI/MCP route parity across all route types in `tests/test_interop.py`.

### Changed

- `--allowed-paths` is now a real control: the CLI outcome loop enforces it
  post-hoc via git and blocks success when files change outside the declared
  scope, instead of being a purely advisory label. Labels updated in CLI and
  MCP so the control is no longer misleading.
- Secret redaction is unified into a single choke point
  (`mcp-server/src/redact.js`) imported by every surface that captures output.

### Fixed

- Security: fanout worker output was written to disk and returned in the clear
  while the audit stamped `output_redacted: true`. Worker output is now
  redacted before persist and return, so the flag is honest and secrets a
  worker echoes no longer land in plaintext `.mythify/` files. The
  execution-adapter and host-cli output tails now redact as well.

## [3.6.57] - 2026-07-03

### Added

- Added godplans and godaudits artifact awareness. Mythify now reads
  `.godplans/PLAN.mdx` and `.godaudits/AUDIT.mdx` (with `.md` fallbacks) as
  read-only project state through the shared parsers `scripts/mythify_godfiles.py`
  and `mcp-server/src/godfiles-core.js`. Mythify never edits those artifacts;
  checkbox flips stay with the executing agent.
- Added the CLI `plan import [PATH] [--source godplans|godaudits] [--name NAME]`
  command that converts an artifact's checkbox tasks into a Mythify plan. Each
  step keeps the task's exact verify command, wave, phase, and source id, and
  imported plans enforce a strict step-context evidence gate so a step completes
  only when its own verification passed while it was in progress.
- Made the workflow router, classifier, `readiness`, `harness`, and `phase`
  views godplans and godaudits aware, all artifact-gated so output is unchanged
  when no artifact is present. The read-only `route` command now runs without a
  `.mythify` workspace so a fresh godplans project can be routed before `init`.
- Added a new `skills/mythify/references/godplans-godaudits.mdx` bridge contract
  and shipped it in the packaged skill.

### Changed

- The campaign verifier now executes: `campaign advance` runs a campaign's
  `--verify` command at the `verify` phase, records an executed verification,
  and refuses to advance past a red check.
- Automated the protocol hash bump: `scripts/build_variants.py` rewrites the
  `PROTOCOL_SOURCE_SHA256` constant in `scripts/mythify.py`, so a protocol edit
  can no longer leave the handshake stale.

### Fixed

- Fixed a cross-runtime divergence where the Node roadmap `## Active Now`
  parser disagreed with the Python CLI when a non-checkbox line preceded the
  first checkbox.
- Fixed campaign hygiene: skipping the final task now releases the active
  pointer, failed tasks render explicit recovery guidance instead of the first
  phase, and emitted campaign prompts use the canonical
  `python3 scripts/mythify.py` command form.
- Added the `workflow-router.json` package mirror to the manifest drift check,
  and validated the outcome active pointer against its goal record.

## [3.6.56] - 2026-06-19

### Added

- Added the CLI `harness` command and MCP `evidence_harness` tool as a
  read-only control view for autonomous agent work, summarizing active steering
  state, evidence mix, attention items, delegated work counts, release
  readiness, and the next control action.
- Added CLI and MCP coverage for the evidence harness, including read-only
  empty-state coverage and view registrar coverage.

## [3.6.55] - 2026-06-18

### Added

- Made the Mythify chat skills dual-runtime invocable: each `SKILL.md` now
  documents both the Claude Code `/name` and Codex `$name` invocation, and
  `mythify-route`, `mythify-verify`, and `mythify-work` gained an
  `agents/openai.yaml` interface manifest to match `mythify`.
- `scripts/install_user.sh` now installs the chat skills into both the Codex
  skills root (`$CODEX_HOME/skills`) and the Claude Code skills root
  (`$CLAUDE_HOME/skills`), with `--claude-skills-root` and
  `--skip-claude-skills` to control the Claude copy.
- Added a skill invocation parity test asserting every Mythify chat skill
  advertises both the `/name` and `$name` forms.

## [3.6.54] - 2026-06-18

### Changed

- Added default planning horizon support so Mythify Work creates 20 lookahead
  steps by default when a plan is requested without explicit steps.
- Made Codex the default spawned worker engine when `codex-cli` is available,
  regardless of the initiating host, while preserving explicit worker engine
  overrides.
- Added Claude CLI worker cost warnings when `claude-cli` is selected, noting
  that it invokes Claude Code through `claude -p` and may use paid usage
  credits or standard API pricing after included plan limits.

## [3.6.53] - 2026-06-17

### Changed

- Added an explicit dual-runtime parity CI gate for CLI and MCP interop plus
  shared manifest checks.
- Documented the parity discipline for future shared CLI and MCP behavior
  changes across the design spec, contributor guide, release gate, and pull
  request checklist.

## [3.6.52] - 2026-06-16

### Changed

- Extracted Python CLI parser construction, model triage execution, and
  read-only status views into direct-import helper modules.
- Extracted MCP workflow tools, read-only view builders, status views, fanout
  policy, and fanout tool registration into focused modules.
- Reduced all runtime source files under `scripts/*.py` and
  `mcp-server/src/*.js` to 1,500 lines or fewer, closing the remaining
  code-audit modularity item.

## [3.6.51] - 2026-06-16

### Changed

- Extracted MCP verification and reflection tool registrations into the
  direct-import `mcp-server/src/verification-tools.js` module.
- Added direct module coverage for `verify_run`, `verify_claim`, and `reflect`,
  including the `MYTHIFY_DISABLE_RUN` refusal path.

## [3.6.50] - 2026-06-16

### Changed

- Extracted MCP plan tool registrations into the direct-import
  `mcp-server/src/plan-tools.js` module.
- Added direct module coverage for the plan tool registrar, including strict
  step evidence enforcement.

## [3.6.49] - 2026-06-16

### Changed

- Extracted MCP outcome loop tool registrations into the direct-import
  `mcp-server/src/outcome-tools.js` module.
- Added direct module coverage for the outcome tool registrar, including
  outcome iteration recording and the `MYTHIFY_DISABLE_RUN` refusal path.

## [3.6.48] - 2026-06-16

### Changed

- Extracted MCP memory and lesson tool registrations into the direct-import
  `mcp-server/src/memory-tools.js` module.
- Added direct module coverage for the memory and lesson tool registrar.

## [3.6.47] - 2026-06-16

### Changed

- Extracted MCP read-only view tool registrations into the direct-import
  `mcp-server/src/view-tools.js` module.
- Added direct module coverage for the view tool registrar while keeping the
  surface manifest guard aware of extracted registration modules.

## [3.6.46] - 2026-06-16

### Changed

- Extracted MCP adapter and host integration tool registrations into the
  direct-import `mcp-server/src/adapter-tools.js` module.
- Added direct module coverage for the adapter tool registrar and host-model
  switch wiring.
- Updated the surface manifest guard to include extracted MCP registration
  helper modules.

## [3.6.45] - 2026-06-16

### Changed

- Moved Python host-model state helpers and CLI command handlers into the
  direct-import `mythify_host_model.py` helper module.
- Added direct module coverage for the moved host-model switch command wrapper.

## [3.6.44] - 2026-06-16

### Changed

- Extracted Python memory and lesson stores plus their CLI command handlers into
  a direct-import `mythify_memory.py` helper module.
- Added direct module coverage for memory and lesson helpers while keeping
  copied drop-in, status, summary, and local eval coverage.

## [3.6.43] - 2026-06-16

### Changed

- Moved Python trace CLI command handlers into the existing direct-import
  `mythify_trace.py` helper module.
- Added direct module coverage for the moved trace analyze command wrapper while
  keeping copied drop-in and local eval install coverage.

## [3.6.42] - 2026-06-16

### Changed

- Extracted Python read-only dashboard, history, report, background, progress,
  readiness, timeline, and phase views into a direct-import
  `mythify_views.py` module.
- Added direct module coverage for dashboard, phase, and report behavior while
  keeping copied drop-in and local eval install coverage.

## [3.6.41] - 2026-06-16

### Changed

- Extracted Python outcome loop store and command handlers into a direct-import
  `mythify_outcomes.py` module.
- Added direct module coverage for outcome helpers while keeping CLI outcome,
  view, prompt, route, copied drop-in, and local eval coverage.

## [3.6.40] - 2026-06-16

### Changed

- Extracted Python prompt packet and workflow route helpers into a direct-import
  `mythify_router.py` module.
- Added direct module coverage for analysis prompt packet rendering and route
  selection while keeping CLI prompt, route, copied drop-in, and local eval
  coverage.

## [3.6.39] - 2026-06-16

### Changed

- Extracted Python research and campaign workflow stores into a direct-import
  `mythify_workflows.py` module.
- Added direct module coverage for research and campaign helpers while keeping
  CLI workflow, prompt packet, router, copied drop-in, and local eval coverage.

## [3.6.38] - 2026-06-16

### Changed

- Extracted Python durable IO helpers into a direct-import `mythify_io.py`
  module, covering atomic writes, JSONL locks, tolerant JSONL reads, and
  bounded JSONL tail reads.
- Updated copied drop-in and local eval install paths to include the new IO
  helper module.

## [3.6.37] - 2026-06-16

### Changed

- Extracted Python model policy construction, provider-default metadata, and
  model triage runner helpers into a direct-import `mythify_model_policy.py`
  module.
- Added direct module coverage for host-aware Python model policy and command
  triage execution while keeping CLI classify coverage.

## [3.6.36] - 2026-06-16

### Changed

- Extracted MCP model policy construction and model triage runner helpers into
  a direct-import `src/model-policy.js` module.
- Added direct module coverage for host-aware model policy and command triage
  parsing while keeping existing classification and workflow smoke coverage.

## [3.6.35] - 2026-06-16

### Changed

- Extracted MCP provider defaults, adapter contracts, and role assignment
  metadata into a direct-import `src/provider-defaults.js` module.
- Added direct module coverage for provider defaults and API provider guardrail
  contracts while keeping existing smoke coverage.

## [3.6.34] - 2026-06-16

### Changed

- Extracted MCP lifecycle probe helpers into a direct-import
  `src/lifecycle-adapter.js` module.
- Added direct module coverage for lifecycle adapter guard behavior while
  keeping existing lifecycle_probe MCP tests.

## [3.6.33] - 2026-06-16

### Changed

- Extracted MCP execution_probe and execution_run helpers into a direct-import
  `src/execution-adapter.js` module.
- Added direct module coverage for execution adapter guard behavior while
  keeping existing execution_probe and execution_run MCP tests.

## [3.6.32] - 2026-06-16

### Changed

- Extracted MCP host CLI probe and worker helpers into a direct-import
  `src/host-cli.js` module.
- Added direct module coverage for host CLI guard behavior while keeping
  existing host_cli_probe and host_cli_run MCP tests.

## [3.6.31] - 2026-06-16

### Changed

- Extracted MCP provider probing and local model role-runner helpers into a
  direct-import `src/model-provider.js` module.
- Added direct module coverage for model-provider guard behavior while keeping
  existing provider and local-model MCP tests.

## [3.6.30] - 2026-06-16

### Changed

- Extracted trace analysis and trace playbook Markdown formatting into a
  direct-import Python helper module, leaving the CLI wrapper responsible for
  file writes and command exit behavior.
- Added direct module coverage for the extracted trace helper.

## [3.6.29] - 2026-06-16

### Changed

- Extracted host model switch record construction, capability enrichment, and
  text formatting into direct-import Python and MCP modules.
- Added direct module tests for the extracted host model helpers and updated
  temporary/drop-in CLI copy paths to include the new Python helper.

## [3.6.28] - 2026-06-16

### Changed

- Extracted deterministic classification into direct-import Python and MCP
  modules, reducing the main CLI and MCP entrypoints while preserving the
  shared manifest-backed behavior.
- Added direct module tests for the extracted Python and MCP classification
  modules.

## [3.6.27] - 2026-06-16

### Changed

- Classification policy facts now live in the shared
  `protocol/classification-rules.json` manifest, including thresholds, risk and
  ceremony buckets, fanout policy, execution profiles, model triage, next
  actions, and verification hints. The CLI and MCP server load the same policy
  data, and the manifest checker now validates those shared sections.

## [3.6.26] - 2026-06-16

### Fixed

- Strict step gates and `report --since last` now use timestamp-bounded JSONL
  tail reads for verification and reflection logs, reducing repeated full-ledger
  scans on the hot path while preserving full scans for history and release
  readiness views.

## [3.6.25] - 2026-06-16

### Fixed

- Fanout command and local CLI workers now run in a fresh POSIX process group and
  kill that group on timeout or output-cap failure, preventing shell-engine
  grandchildren from surviving a timed-out worker.

## [3.6.24] - 2026-06-16

### Fixed

- Atomic state-file writes now flush and fsync the temp file before rename, then
  best-effort fsync the parent directory after rename, reducing the hard-crash
  durability window for CLI and MCP state updates.

## [3.6.23] - 2026-06-16

### Fixed

- Explicit `host_cli_probe` and `host_cli_run` `bin` paths now must use a
  basename that matches the selected host CLI family, so a remote tool caller
  cannot point the host-CLI adapter at an arbitrary executable name.

## [3.6.22] - 2026-06-16

### Fixed

- Fanout `context_paths` now must resolve inside the project root, including
  absolute paths and symlink targets, preventing delegated worker prompts from
  inlining out-of-project files by accident.

## [3.6.21] - 2026-06-16

### Fixed

- CLI and MCP verifier capture now redacts obvious secret patterns before
  storing or printing stdout and stderr tails for `verify_run` and
  `outcome_check` evidence.

## [3.6.20] - 2026-06-16

### Fixed

- JSONL appends and log compaction now coordinate through a shared lock
  directory, preventing compaction from dropping concurrent verification or
  reflection appends across the CLI and MCP server.

## [3.6.19] - 2026-06-16

### Fixed

- CLI and MCP `verify_run` now share the same verifier output cap and
  no-exit evidence semantics for timeouts, output overflow, and signal-killed
  commands.

## [3.6.18] - 2026-06-16

### Added

- Cross-runtime interop tests now assert that the CLI accepts MCP `verify_run`
  evidence for strict step completion and the MCP server accepts CLI
  `verify_run` evidence for the same gate.

## [3.6.17] - 2026-06-16

### Fixed

- JSONL evidence readers now warn with file and line number when a malformed
  record is skipped, making torn trailing records visible instead of silent.

## [3.6.16] - 2026-06-16

### Fixed

- Outcome `allowed_paths` are now labeled as advisory host-edit hints in CLI
  and MCP status/help surfaces, making clear they are not an enforced sandbox.

## [3.6.15] - 2026-06-16

### Fixed

- Explicit plan, research, campaign, and outcome lookup names are now slugified
  before filesystem lookup, preventing traversal-like names from resolving
  outside their state subdirectories.

## [3.6.14] - 2026-06-16

### Added

- Read-only CLI view tests now assert stable empty-state text and JSON shapes
  for dashboard, history, background, progress, readiness, timeline, and phase
  views.

## [3.6.13] - 2026-06-16

### Fixed

- README architecture wording now states which contract pieces are actually
  shared today and which runtime behavior remains duplicated.

## [3.6.12] - 2026-06-15

### Fixed

- `roadmap.md` now reflects the current shipped release instead of the stale
  `v3.0.0` target.

## [3.6.11] - 2026-06-15

### Added

- CLI now supports `--version` from a single Python version constant.

### Changed

- MCP server startup now reads its reported version from `package.json` instead
  of a separate hardcoded JavaScript constant.

## [3.6.10] - 2026-06-15

### Fixed

- MCP tool failure results now set `isError: true` while preserving the
  `[FAIL]` text response for chat and CLI-style clients.

## [3.6.9] - 2026-06-15

### Added

- CI now runs `npm audit --audit-level=moderate` in the MCP server Node
  matrix.

## [3.6.8] - 2026-06-15

### Fixed

- CLI `init` now adds `.mythify/` to the project `.gitignore` for the default
  in-repo state directory, reducing accidental commits of captured evidence
  logs and local state.

## [3.6.7] - 2026-06-15

### Fixed

- Fanout local CLI and command workers now cap captured stdout plus stderr with
  `MYTHIFY_FANOUT_OUTPUT_BYTES`, failing overproducing workers instead of
  accumulating unbounded subprocess output in memory.

## [3.6.6] - 2026-06-15

### Added

- Cross-runtime interop tests now assert CLI and MCP classification parity and
  executed verification record-shape parity across the shared `.mythify` state
  directory.

## [3.6.5] - 2026-06-15

### Fixed

- Strict step evidence now compares parsed timestamps instead of raw strings,
  preserving CLI and MCP interop when one runtime records second-precision UTC
  offsets and the other records millisecond `Z` timestamps.
- CLI `outcome check` now honors `MYTHIFY_DISABLE_RUN=1`, matching the MCP
  `outcome_check` and `verify run` execution kill-switch behavior.

## [3.6.4] - 2026-06-15

### Fixed

- Strict step evidence now rejects explicit null-context verification records,
  preventing pre-step global `verify run` records from completing a plan step.
- CLI and MCP regression coverage now preserves legacy compatibility for older
  executed verification records that do not have plan or step context keys.

## [3.6.3] - 2026-06-15

### Added

- Codex-style `mythify-work`, `mythify-route`, and `mythify-verify` skills now
  provide Godpowers-style in-chat front doors with visible report cadence.
- `scripts/install_user.sh` now installs Mythify chat skills by default and can
  install an optional `mythify-chat-report-hook.sh` helper for host hook
  systems.

## [3.6.2] - 2026-06-15

### Changed

- Strict step evidence is now the default for CLI `step completed` and MCP
  `plan_update_step`: a completed step requires both a RESULT and a passing
  executed `verify run` since the step started. Set
  `MYTHIFY_REQUIRE_VERIFIED_STEP=0` for legacy prose-only completion.
- Public guidance now separates the surface into core front door, workflow
  primitives, advanced surfaces, and labs surfaces so host/runtime experiments
  are not presented as the default Mythify path.
- Surface tier membership now lives in the checked surface manifest, so the
  reduced front door and labs demotion cannot drift from runtime/package
  metadata.

## [3.6.1] - 2026-06-15

### Changed

- CLI help, docs, protocol guidance, and skill instructions now present
  `route`, `report`, `verify run`, and `status` as the default front door while
  keeping workflow primitives and advanced/admin commands available.
- MCP tool descriptions now steer broad or ambiguous prompts to
  `workflow_route` before lower-level primitives such as plans, outcome loops,
  prompt packets, campaign prompts, or fanout jobs.

## [3.6.0] - 2026-06-15

### Added

- CLI `prompt` now renders read-only workflow prompt packets for research to
  implementation, analysis to plan, failure recovery, handoff, review,
  campaign, and next-prompt routing.
- MCP `prompt_packet` exposes the same material-only packet contract for
  chat-native hosts without mutating state or recording verification evidence.
- CLI `route` and MCP `workflow_route` now choose the next workflow path from
  task text, durable state, and the latest executed verification, returning
  direct, plan, research, review, outcome, campaign, failure recovery, handoff,
  or prompt-packet routing without mutating state.
- Shared `protocol/workflow-router.json` records route metadata, prompt-packet
  mapping, and output fields for CLI and MCP parity.

## [3.5.0] - 2026-06-15

### Added

- CLI `research` now records source-backed inquiry state with sources, claims,
  confidence, open questions, and final decisions under `.mythify/research/`.
- CLI `campaign` now manages long-running task campaigns under
  `.mythify/campaigns/`, including generated task lists, per-task
  understand/design/build/judge/verify/reflect phases, direct task status
  updates, and learnings that carry into later tasks.
- CLI `campaign prompt` and `campaign watch` now render read-only host prompts
  for the current campaign task and phase, giving chat hosts a safe reprompt
  surface for one-shot and continuous runs.
- MCP `campaign_next_prompt` now exposes the same read-only campaign reprompt
  contract for chat-native hosts.
- Packaged Mythify skill now treats chat phrases like "one shot", "in one go",
  "address all", "continuous run", and "yolo" as triggers for the durable
  Mythify work loop, with campaigns recommended for long-running goals.

## [3.4.0] - 2026-06-15

### Added

- CLI `trace analyze` now summarizes exported Fable-style session traces,
  model action rows, and scenario prompt rows so Mythify can turn real agent
  traces into classifier, evidence, visual verification, monitoring, and
  recovery signals.
- CLI `trace distill`, `trace compare`, `trace playbook`, and
  `trace install-playbook` now turn model-specific trace slices into Markdown
  behavior profiles, target-versus-baseline comparisons, session-start
  playbooks, and local Code or Codex skills.

### Changed

- Mythify now prefers the initiating host's local CLI for automatic triage and
  fanout defaults when `MYTHIFY_HOST_PLATFORM` or host detection identifies
  Codex, Cursor, or Claude; explicit engine env vars still override this.

### Fixed

- User-local installer now builds the MCP npm tarball in temporary storage
  instead of leaving `mythify-mcp-*.tgz` artifacts in `mcp-server/`.

## [3.3.0] - 2026-06-15

### Added

- Packaged Mythify skill now includes chat-facing UI metadata and a
  `chat-experience` reference that instructs agents to surface progress,
  findings, and evidence inside the conversation.

### Changed

- CLI `report` and MCP `work_report` now include an `Attention` section for
  failed checks, failed steps, failure reflections, and attested warnings so
  issue summaries are visible in chat-ready reports.
- Start-here and README quick starts now teach chat cursor setup before work
  begins and explain how `Attention` supports audit and review reporting.

## [3.2.3] - 2026-06-14

### Fixed

- Design documentation no longer includes the literal pending-work marker text
  that the repository hygiene scan is meant to catch.

## [3.2.2] - 2026-06-14

### Changed

- CLI `report --mark --since ...` and MCP `work_report` with `mark` plus
  `since` now fail clearly instead of silently marking the cursor without
  showing events.

## [3.2.1] - 2026-06-14

### Changed

- CLI `report --mark` and MCP `work_report` mark mode now confirm the cursor is
  ready for future updates instead of using absence-focused no-event wording.

## [3.2.0] - 2026-06-14

### Added

- CLI `report --mark` and MCP `work_report` `mark` mode to start a fresh chat
  cursor at the latest event without replaying old project history.

## [3.1.0] - 2026-06-14

### Added

- Start-here guide focused on Mythify's shortest useful loop, three concrete
  workflows, and which advanced surfaces new users can ignore at first.
- User-local installer script for CLI and MCP launchers from a checkout.
- Chat-ready live work reports through the CLI `report` command and MCP
  `work_report` tool, with cursors that suppress repeated progress updates.

### Changed

- README positioning now leads with Mythify as an evidence protocol for AI
  coding agents and places the minimal plan, verify, step, summary loop before
  the full component surface.
- Distribution docs now name the supported checkout-plus-installer path and
  keep npm registry publishing as an explicit future package-identity decision.

## [3.0.1] - 2026-06-14

### Fixed

- The MCP npm tarball now starts from an unpacked install by loading the
  operation registry, classification rules, and surface manifest from
  package-local `mcp-server/protocol/` mirrors.
- Release checks now compare package-local runtime manifests against the root
  manifests before packaging.

## [3.0.0] - 2026-06-14

### Fixed

- CLI and MCP deterministic classification now load task keyword rules from
  `protocol/classification-rules.json`, removing the duplicated review keyword
  table that caused audit follow-up drift.
- CLI and MCP task classification now treat `evaluate` and `assess`
  codebase/product prompts as review work instead of trivial direct work.
- Security guidance now names verification logs and outcome iterations as
  plain-text evidence surfaces that can include command strings plus output
  tails.
- Audit and readiness docs now distinguish historical snapshots from current
  release signals.
- Completed audit, roadmap, and superseded v3 release-decision notes are now
  archived under `docs/archive/`, with current status preserved in root stubs
  and `docs/release.md`.

### Added

- v3.0.0 final release gate report.
  `docs/archive/release/v3-final-release-gate-2026-06-14.md` records that the
  metadata-aligned final gate passed and that creating a `v3.0.0` tag still
  required explicit approval at that time.
- v3.0.0 release metadata alignment.
  `docs/archive/release/v3-release-metadata-alignment-2026-06-14.md` records
  package metadata, lockfile, changelog anchors, and release-facing docs aligned
  to `3.0.0` before any release-candidate tag or publish action.
- Release version alignment decision record.
  `docs/archive/release/release-version-alignment-decision-2026-06-14.md`
  records `3.0.0` as the intended next release version before any
  release-candidate tag.
- v3.0 release-candidate decision record.
  `docs/archive/release/v3-release-candidate-decision-2026-06-14.md` records
  why the v3.0 release-candidate tag waited until metadata, changelog anchors,
  release docs, and final release gates aligned.
- v3.0 release readiness sweep report.
  `docs/archive/release/v3-release-readiness-sweep-2026-06-14.md` records the
  read-only readiness result, executed gates, remaining external-proof waiting
  items, and the next safe release-candidate decision step without tagging or
  publishing.
- Release process guide. `docs/release.md` documents the current `v3.0.0`
  release gate, build artifacts, GitHub release process, and GitHub package
  artifact posture.
- Host apply and confirm proof watchlist.
  `docs/host-apply-confirm-proof-watchlist.md` now defines proof gates for
  current-chat model apply, current-chat model confirm, worker model override,
  and thinking override before host mutation can become actionable.
- CLI-only to model-runtime migration guide. `docs/cli-to-model-runtime-migration.md`
  now documents the opt-in path from the CLI baseline to MCP, host model
  policy, local models, host CLI workers, hosted provider fanout, remote
  execution substrates, and agent lifecycle lanes while preserving explicit
  user control and executable verification.
- Agent lifecycle lane contract. MCP `lifecycle_probe` now returns
  `lifecycle_lane_contract` with allowed probe commands, disabled lifecycle
  actions, future guarded actions, eval and deployment prerequisites, mutation
  policy, write-state posture, and material-only evidence status. Google
  Agents CLI and ADK registry entries now carry the same probe-only guardrails
  into generated adapter docs.
- Stable cross-platform role assignment metadata. CLI and MCP
  `model_policy.provider_defaults` now expose `role_assignment_contract`,
  mapping session, triage, reader, fanout worker, reviewer, verifier, remote
  execution, and agent lifecycle roles to adapter-interface lanes, provider
  posture, evidence boundaries, state-write posture, and no-hidden-fallback
  guardrails without changing runtime routing.
- Stable adapter interface metadata. CLI and MCP `model_policy.provider_defaults`
  now expose `adapter_interface_contract`, and generated adapter candidate docs
  normalize every registry lane to shared interface, locality, execution,
  state-write, evidence, role, and guardrail fields without changing runtime
  routing.
- Host adapter proof scans. CLI and MCP host-model status now include
  `adapter_proof_scan`, and MCP `host_cli_probe` reports current-chat apply,
  current-chat confirm, worker model override, and thinking override proof
  statuses without mutating host state or recording verification evidence.
- Host-confirmed model fields. CLI and MCP host-model records now include
  `host_confirmation`, separating requested model, user-reported current model,
  confirmation status, confirmation source, timestamps, and unsupported
  reasons without claiming the host current chat changed.
- Hosted provider fanout guardrails. The `anthropic` and `openai` fanout
  engines now require explicit billing, data-transmission, and material-only
  acknowledgements before a job starts; refusal happens before job or audit
  state is written. CLI and MCP `model_policy.provider_defaults` now expose the
  guarded fanout API contract, required acknowledgement fields, audit log path,
  and material-only output status.
- Fanout provider worker audit logs. Each spawned fanout task now appends
  redacted start and finish rows to `.mythify/provider-audit.jsonl`, recording
  provider class, engine, model, role, billing posture, cost metadata fields,
  prompt hash and byte count, output byte count, and the material-only
  verification boundary without storing raw prompts or worker output.
- `scripts/local_model_eval.py` now emits a `fanout_value` report block. It
  records helpful and waste-prone task shapes, per-scenario fanout-fit
  metadata, verifier-backed single-worker sufficiency signals, and a caveat
  that proving real fanout value requires independent worker outputs, a merged
  artifact, and a verifier run after the merge.
- `scripts/local_model_eval.py` now emits a `role_strength` report block. It
  records required stronger roles, scoped reviewer opt-in roles, broader
  stronger-worker opt-in roles, per-role policy rows, observed harness rates,
  and a caveat that stronger-model benefit requires a paired role-isolated run.
- `scripts/local_model_eval.py` now emits a `local_model_benefit` report
  block. It adds scenario task categories, local reader and triage candidate
  roles, fit reasons, observed verifier-backed outcomes, category summaries,
  and a caveat that provider-specific benefit requires a local-model-backed
  run or provider check.
- `scripts/local_model_eval.py` now emits a `profile_overhead` report block.
  It compares measured Mythify profile `model_duration_seconds` against bare
  runs, reporting average duration delta, ratio, lower-duration winner,
  per-profile rows, speed fields, and a local wall-clock smoke-test caveat.
- `scripts/local_model_eval.py` now emits a `false_completion_claims` report
  block. It compares the bounded completion signal of model process exit code
  0 with per-workspace `python3 -m unittest` exit codes, reporting
  verifier-backed claims, false completion claims, rate delta, lower-rate
  winner, conclusion, and a no-tone-scoring caveat.
- `scripts/local_model_eval.py` now emits a `verified_task_success` report
  block. It answers the bare-vs-Mythify verified success question from
  per-workspace `python3 -m unittest` exit codes, including rate delta, winner,
  conclusion, Mythify evidence rate, duration delta, and a local smoke-test
  caveat.
- CLI `readiness` and MCP `release_readiness` read-only release readiness
  views. The view summarizes recorded verification gates, project git state,
  and roadmap state without rerunning gates, mutating state, or declaring the
  release safe.
- CLI `progress` and MCP `outcome_progress` read-only outcome progress views.
  The view shows active and recent outcome loops, iteration budget, verifier
  exit details, metric score when present, and next action without running
  checks, making attempts, stopping loops, or treating notes as verification.
- CLI `history` and MCP `verification_history` read-only verification history
  views. The view shows executed and attested records, verdicts, exit codes,
  duration, and plan or step context without rerunning checks or upgrading
  attested claims.
- CLI `timeline` and MCP `fanout_timeline` read-only fanout worker timeline
  views. The view shows durable job creation, task starts, task finishes,
  duration, status, errors, and output metadata without mutating state or
  treating worker output as verification evidence.
- CLI `phase` and MCP `phase_status` read-only phase views. The view groups
  active plan steps into Understand, Design, Build, Judge, and Verify, adds
  durable evidence counts from memory, lessons, verifications, reflections,
  outcomes, and fanout jobs, and does not mutate state or treat model
  confidence as progress.
- CLI `background` and MCP `background_status` read-only background task
  views. The view summarizes durable outcome loops and fanout jobs with
  statuses, task counts, recent jobs, and next actions without mutating state
  or treating model confidence as progress.
- `protocol/surface-manifest.json` plus `scripts/check_surface_manifest.mjs`
  for duplicated public surface metadata. The manifest owns top-level CLI
  command names and MCP tool names/counts, and CI hygiene now checks it
  against runtime registrations, public docs, and CLI help output.
- CLI `dashboard` and MCP `workflow_status` read-only workflow view. The view
  shows active plan, current and next step, active outcome, evidence counts,
  recent verification records, and recent reflections without mutating state
  or reporting model confidence as evidence.
- Custom adapter contract in CLI and MCP `model_policy.provider_defaults`.
  The contract marks `custom-command` as the bounded user-defined adapter path
  through `MYTHIFY_TRIAGE_COMMAND` and `MYTHIFY_FANOUT_COMMAND`, and records
  `custom-http` as metadata-only with execution disabled until its HTTP
  method, auth, timeout, request, response, cost, and evidence boundaries are
  explicit.
- Cost and timeout metadata for role policy and fanout workers. CLI and MCP
  `model_policy` roles now expose `timeout` and `cost` objects, and fanout
  job and task records store billing, timeout source, pricing reference, and
  explicit `not_estimated` cost status without computing dollar estimates.
- MCP `execution_probe` for Google Colab CLI availability checks. The probe
  runs only version and help commands, returns explicit non-billable and
  no-remote-execution guard fields, and records no verification evidence.
- MCP `execution_run` for guarded Google Colab CLI ephemeral jobs. The tool
  runs `colab run` only after explicit billing, data movement, and cleanup
  acknowledgements, never passes `--keep`, writes no Mythify state, and treats
  remote output as material rather than verification evidence.
- `docs/colab-cli-spike-plan.md` to document the safe Colab CLI spike scope
  and the remote execution guard fields required before billable Colab work.
- MCP `lifecycle_probe` for Google Agents CLI and ADK CLI availability checks.
  The probe runs only version, help, and eval-help commands, returns explicit
  no-eval and no-deploy guard fields, and records no verification evidence.
- `docs/agents-cli-adk-spike-plan.md` to document the safe lifecycle probe
  scope and the future evidence fields required before eval or deployment
  execution.
- MCP `local_model_run` for role-limited localhost OpenAI-compatible reader and
  triage runs. The output is marked as material, not verification evidence,
  and the tool writes no Mythify state.
- MCP `host_cli_run` for bounded Kimi Code, OpenCode, and Antigravity
  non-interactive worker runs. The output is marked as material, not
  verification evidence, and the tool writes no Mythify state. Antigravity
  requires explicit `cwd` and does not pass permission-bypass flags.
- Step-bound verification record fields. CLI and MCP verification entries now
  include active plan and in-progress step context when available, while older
  logs and null-context records remain compatible.
- Expanded CLI/MCP interop coverage for shared mutating state: host-model
  records, memory, lessons, plans and steps, outcomes, verification records,
  and reflections.
- Whole-state no-mutation tests for representative CLI and MCP refusal paths,
  comparing every file under `.mythify` before and after guarded failures.
- `protocol/operation-registry.json` as the first operation registry prototype.
  The Python CLI and MCP server now load the shared memory categories, default
  category, state filename, and no-target `memory_clear` refusal contracts.
- CLI `protocol check` plus generated protocol hash headers, allowing copied
  protocol files to prove they came from the same source protocol as the CLI.
- Host model switch capability status. CLI and MCP host-model records now
  include `host_capability` and `switch_result`, keeping requested model state
  separate from host-confirmed current-chat changes.
- CLI `logs compact` maintenance command for top-level verification and
  reflection logs. It archives raw originals, keeps recent valid active
  records, supports dry runs, and records no verification evidence.
- Generated `docs/adapter-candidates.md`, built from the capability registry
  by `node scripts/build_registry_docs.mjs` and protected by Node and CI drift
  checks.
- Per-role provider defaults in CLI and MCP `model_policy`, covering session,
  triage, reader, fanout worker, reviewer, and verifier roles with explicit
  no-implicit-fallback metadata.
- Stronger reviewer opt-in policy. CLI and MCP classification now expose
  reviewer strength defaults, and `fanout_start` allows stronger reviewer
  models only when the task is marked `role: "reviewer"` and the job sets
  `reviewer_allow_stronger: true`, unless the broader spawn ceiling opt-in is
  used.
- Ollama local setup profile. `provider_probe` and `local_model_run` now accept
  `provider: "ollama"`, default to the local Ollama OpenAI-compatible `/v1`
  endpoint, use `MYTHIFY_OLLAMA_MODEL`, send no auth header by default, and keep
  output marked as material rather than verification evidence.
- LM Studio local setup profile. `provider_probe` and `local_model_run` now
  accept `provider: "lm-studio"`, default to the local LM Studio
  OpenAI-compatible `/v1` endpoint, use `MYTHIFY_LM_STUDIO_MODEL`, send no auth
  header by default, and keep output marked as material rather than
  verification evidence.
- llama.cpp local setup profile. `provider_probe` and `local_model_run` now
  accept `provider: "llama-cpp"`, default to `http://localhost:8080/v1`, use
  `MYTHIFY_LLAMA_CPP_MODEL`, send no auth header by default, and keep output
  marked as material rather than verification evidence.
- vLLM local setup profile. `provider_probe` and `local_model_run` now accept
  `provider: "vllm"`, default to `http://localhost:8000/v1`, use
  `MYTHIFY_VLLM_MODEL`, send no auth header by default, and keep output marked
  as material rather than verification evidence.
- API provider adapter metadata path. CLI and MCP `model_policy` now expose
  hosted provider metadata for OpenAI, Anthropic, and hosted
  OpenAI-compatible endpoints, including auth env names, timeout defaults, cost
  metadata fields, pricing references, explicit billing posture, and
  `execution_enabled: false`.
- Role defaults per provider. CLI and MCP `model_policy.provider_defaults` now
  include a provider catalog for `host`, `host_cli`, `local_openai_compatible`,
  `api_provider`, `command`, and `local_command`, plus each resolved role's
  selected provider profile.
- Kimi Work desktop metadata. The capability registry now tracks Kimi Work as
  a metadata-only `desktop_agent` candidate with manual model-switching and
  spawning posture until a documented or locally probeable automation contract
  exists.
- OpenCode Desktop metadata. The capability registry now tracks OpenCode
  Desktop as a metadata-only `desktop_agent` candidate and points automation
  toward the existing OpenCode CLI worker plus future server or SDK slices
  instead of driving the desktop app directly.

### Changed

- One-core architecture direction is now explicit: keep the Python CLI and
  Node MCP server as native adapters while moving duplicated facts into checked
  protocol files, registries, generated docs, schemas, or manifests one surface
  at a time.

## [2.5.0] - 2026-06-12

### Added

- Opt-in `MYTHIFY_REQUIRE_VERIFIED_STEP` gate. When set to `1`, marking a step
  `completed` requires a recorded passing executed verification (a `verify run`
  with exit 0) since the step started, not just a non-empty RESULT string. The
  gate applies to both the CLI `step` command and the MCP `plan_update_step`
  tool. Default off preserves the existing behavior exactly.

### Fixed

- CLI `verify run` now honors `MYTHIFY_DISABLE_RUN` for parity with the MCP
  server. Previously the CLI ignored it and executed the command regardless;
  it now executes nothing, records nothing, prints the disabled message, and
  exits 2.
- `docs/design.md` tool-count self-contradiction: the fanout tools subsection
  said "total 17" while the rest of the document said 22. It now reads
  "total 22".

## [2.4.0] - 2026-06-12

### Added

- Optional fast model triage after classification. `classify --triage auto`
  and MCP `classify_task` with `triage: "auto"` run one local fast model only
  when the deterministic gate recommends it, returning a JSON problem frame
  without treating model output as verification.
- Local fast triage engine configuration:
  `MYTHIFY_TRIAGE_ENGINE`, `MYTHIFY_TRIAGE_MODEL`,
  `MYTHIFY_TRIAGE_COMMAND`, `MYTHIFY_TRIAGE_CLAUDE_BIN`,
  `MYTHIFY_TRIAGE_CODEX_BIN`, and `MYTHIFY_TRIAGE_CURSOR_BIN`.
- Platform-aware model policy from CLI `classify` and MCP `classify_task`,
  separating host-selected session model, spawned triage worker, fanout
  worker, reviewer, verifier, spawned model policy, and effort.
- Task-based host chat recommendations in `model_policy.session.recommendation`,
  including keep, downgrade, upgrade, or set actions plus target profile,
  target model, thinking, and speed.
- Fanout visibility modes for spawned workers: summary by default, with quiet,
  verbose, threaded, and auto prompt inference through `fanout_start`.
- Host chat model switch state through CLI `host-model` and MCP
  `host_model_switch`, recording `.mythify/host-model.json` for later
  `classify_task` and `fanout_start` session model defaults while returning
  host-specific switch guidance.
- Initiating-model awareness through `session_model`,
  `MYTHIFY_SESSION_MODEL`, `spawn_ceiling`, and `MYTHIFY_SPAWN_CEILING`, with
  same-or-lower spawning by default and explicit opt-in for stronger workers.
- Fanout effort selection through job-level and per-task `effort`, plus
  `MYTHIFY_FANOUT_EFFORT`, with resolved effort recorded in `job.json` and
  inserted into worker prompts.
- Fanout speed selection through job-level and per-task `speed`, plus
  `MYTHIFY_FANOUT_SPEED`, with Codex `fast` and `standard` mapped to Codex
  fast-mode config overrides.
- Platform-specific fanout mapping for Claude and Cursor: Claude receives
  resolved effort through `--effort`, and Cursor resolves `model`, `effort`,
  and `speed` to encoded model ids from `cursor-agent models` when available.
- Execution profiles from CLI `classify` and MCP `classify_task`, including a
  fast profile for focused low-risk work that skips plan state but still
  requires executed `verify run` evidence.
- `scripts/local_model_eval.py --mythify-profile` with `auto`, `fast`, and
  `standard` modes, so local benchmarks can measure fast Mythify runs against
  the older plan-plus-verify behavior.

### Changed

- Fanout job metadata now records model, effort, and speed sources for both
  the job and each task.
- Fanout job metadata now records session model, session tier, spawn ceiling,
  model tier, and ceiling status for jobs and tasks.
- MCP package metadata now reports version 2.4.0.

## [2.3.0] - 2026-06-12

### Added

- Supervised outcome loops through CLI `outcome` and MCP outcome tools, with a
  verifier command, optional metric command, iteration budget, durable
  `.mythify/outcomes` state, and explicit success, retry, stop decisions.
- Problem classification through the CLI (`classify`) and MCP
  (`classify_task`) so agents can identify task type, risk, ceremony level,
  verification strategy, and fanout fit before planning.
- Codex integration guide covering Codex Desktop, Codex MCP registration,
  local Codex fanout workers, and the local benchmark workflow.
- Cross-desktop MCP tool-call guide and example configs for Codex Desktop,
  Claude Desktop, and Cursor Desktop.

## [2.2.0] - 2026-06-12

### Added

- Local subscription-backed fanout engines for `codex-cli` and
  `cursor-agent`, so users can run parallel workers through existing Codex or
  Cursor CLI logins without configuring API keys.
- Configuration for local worker binaries and safety defaults:
  `MYTHIFY_FANOUT_CODEX_BIN`, `MYTHIFY_FANOUT_CODEX_SANDBOX`,
  `MYTHIFY_FANOUT_CODEX_ARGS`, `MYTHIFY_FANOUT_CURSOR_BIN`,
  `MYTHIFY_FANOUT_CURSOR_MODE`, `MYTHIFY_FANOUT_CURSOR_FORCE`, and
  `MYTHIFY_FANOUT_CURSOR_ARGS`.
- Local bare-vs-Mythify comparison harness (`scripts/local_model_eval.py`)
  with an offline unit test and opt-in real local CLI runs for Claude, Codex,
  Cursor, or a generic command worker.
- Built-in local benchmark scenarios for the comparison harness, with JSON
  summary metrics for verified success rate, Mythify evidence rate, and
  average model duration.

### Changed

- Fanout auto-detection now prefers local subscription CLIs before API
  engines: `claude-cli`, `codex-cli`, `cursor-agent`, then API or command
  fallbacks.

## [2.1.0] - 2026-06-12

### Added

- Fanout parallel delegation (MCP only): the orchestrating model declares a
  one-shot task list and the server spawns, sequences, and collects parallel
  sub-workers through `fanout_start`, `fanout_status`, and `fanout_results`.
- Four worker engines: subscription-billed `claude-cli` workers (no API key
  needed), the `anthropic` and `openai` HTTP APIs, and a generic `command`
  engine that runs any local CLI agent through a shell template.
- Model selection at three levels, most specific wins: per-task `model`
  overrides per-job `model` overrides `MYTHIFY_FANOUT_MODEL`. The same
  precedence applies to engines, so one job can mix models and engines
  across tasks.

## [2.0.0] - 2026-06-12

First published release. Mythify 1.x was an unreleased prototype; 2.0.0 is a
ground-up rebuild around the contracts in `docs/design.md`.

### Added

- Executed verification: `verify run` (CLI) and `verify_run` (MCP) execute a
  command and record the real exit code, duration, and output tails. An exit
  code is evidence; self-report is not.
- Per-project state: each project owns a `.mythify/` directory with named
  plans, key-value memory, lessons, and append-only verification and
  reflection logs. Discovery walks upward from the working directory;
  `MYTHIFY_DIR` overrides.
- Node MCP server (`mcp-server/`) exposing the contract as 12 tools for
  clients without shell access (Claude Desktop and any MCP client).
- Generated protocol variants: `protocol/PROTOCOL.md` is the single source;
  `CLAUDE.md`, `AGENTS.md`, and `.cursorrules` are built by
  `scripts/build_variants.py`, and CI fails on drift.
- Manus-style skill package (`skills/mythify/`), built into
  `dist/mythify.skill` by `scripts/package_skill.py`.
- Test suites: 47 Python tests (including a CLI-to-MCP interop test against
  one shared state directory) and an MCP smoke test that asserts the on-disk
  formats field by field.
- Durability: atomic writes, corrupt-state quarantine
  (`<file>.corrupt-<timestamp>`), and graceful behavior on missing state.
- Claude Desktop and Claude Code integration guide
  (`docs/claude-integrations.md`), including
  running Mythify on smaller models.

### Changed

- State moved from a single shared `~/.mythify/` to per-project `.mythify/`
  directories; only cross-project lessons remain global (`~/.mythify/lessons`).
- Self-attested claims (`verify claim` / `verify_claim`) are now recorded with
  `verified: null` and never count as verified; completion and failure step
  updates require evidence.
- Protocol ceremony is proportional to task size; trivial tasks pay zero
  protocol overhead.

### Removed

- The legacy prototype files (Manus research dumps, the old single-file
  orchestrator, and prebuilt `.skill` archives). The source research report is
  preserved verbatim at `docs/research-report.md`.

[Unreleased]: https://github.com/hannsxpeter/mythify/compare/v7.4.2...HEAD
[7.4.2]: https://github.com/hannsxpeter/mythify/compare/v7.4.1...v7.4.2
[7.4.1]: https://github.com/hannsxpeter/mythify/compare/v7.4.0...v7.4.1
[7.4.0]: https://github.com/hannsxpeter/mythify/compare/v7.3.8...v7.4.0
[7.3.8]: https://github.com/hannsxpeter/mythify/compare/v7.3.7...v7.3.8
[7.3.7]: https://github.com/hannsxpeter/mythify/compare/v7.3.6...v7.3.7
[7.3.6]: https://github.com/hannsxpeter/mythify/compare/v7.3.5...v7.3.6
[7.3.5]: https://github.com/hannsxpeter/mythify/compare/v7.3.4...v7.3.5
[7.3.4]: https://github.com/hannsxpeter/mythify/compare/v7.3.3...v7.3.4
[7.3.3]: https://github.com/hannsxpeter/mythify/compare/v7.3.2...v7.3.3
[7.3.2]: https://github.com/hannsxpeter/mythify/compare/v7.3.1...v7.3.2
[7.3.1]: https://github.com/hannsxpeter/mythify/compare/v7.3.0...v7.3.1
[7.3.0]: https://github.com/hannsxpeter/mythify/compare/v7.2.1...v7.3.0
[7.2.1]: https://github.com/hannsxpeter/mythify/compare/v7.2.0...v7.2.1
[7.2.0]: https://github.com/hannsxpeter/mythify/compare/v7.1.0...v7.2.0
[7.1.0]: https://github.com/hannsxpeter/mythify/compare/v7.0.0...v7.1.0
[7.0.0]: https://github.com/hannsxpeter/mythify/compare/v6.2.0...v7.0.0
[6.2.0]: https://github.com/hannsxpeter/mythify/compare/ecc9da4b7b3c579e4edf3db74646f46f78ef69b1...v6.2.0
[6.1.0]: https://github.com/hannsxpeter/mythify/compare/v6.0.0...ecc9da4b7b3c579e4edf3db74646f46f78ef69b1
[6.0.0]: https://github.com/hannsxpeter/mythify/compare/v5.8.0...v6.0.0
[5.8.0]: https://github.com/hannsxpeter/mythify/compare/v5.7.0...v5.8.0
[5.7.0]: https://github.com/hannsxpeter/mythify/compare/v5.6.0...v5.7.0
[5.6.0]: https://github.com/hannsxpeter/mythify/compare/v5.5.0...v5.6.0
[5.5.0]: https://github.com/hannsxpeter/mythify/compare/v5.4.0...v5.5.0
[5.4.0]: https://github.com/hannsxpeter/mythify/compare/v5.3.0...v5.4.0
[5.3.0]: https://github.com/hannsxpeter/mythify/compare/v5.2.0...v5.3.0
[5.2.0]: https://github.com/hannsxpeter/mythify/compare/v5.1.0...v5.2.0
[5.1.0]: https://github.com/hannsxpeter/mythify/compare/v5.0.0...v5.1.0
[5.0.0]: https://github.com/hannsxpeter/mythify/compare/v4.3.0...v5.0.0
[4.3.0]: https://github.com/hannsxpeter/mythify/compare/v4.2.0...v4.3.0
[4.2.0]: https://github.com/hannsxpeter/mythify/compare/v4.1.0...v4.2.0
[4.1.0]: https://github.com/hannsxpeter/mythify/compare/v4.0.0...v4.1.0
[4.0.0]: https://github.com/hannsxpeter/mythify/compare/v3.6.57...v4.0.0
[3.6.57]: https://github.com/hannsxpeter/mythify/compare/v3.6.56...v3.6.57
[3.6.56]: https://github.com/hannsxpeter/mythify/compare/v3.6.55...v3.6.56
[3.6.55]: https://github.com/hannsxpeter/mythify/compare/v3.6.54...v3.6.55
[3.6.54]: https://github.com/hannsxpeter/mythify/compare/v3.6.53...v3.6.54
[3.6.53]: https://github.com/hannsxpeter/mythify/compare/v3.6.52...v3.6.53
[3.6.52]: https://github.com/hannsxpeter/mythify/compare/v3.6.51...v3.6.52
[3.6.51]: https://github.com/hannsxpeter/mythify/compare/v3.6.50...v3.6.51
[3.6.50]: https://github.com/hannsxpeter/mythify/compare/v3.6.49...v3.6.50
[3.6.49]: https://github.com/hannsxpeter/mythify/compare/v3.6.48...v3.6.49
[3.6.48]: https://github.com/hannsxpeter/mythify/compare/v3.6.47...v3.6.48
[3.6.47]: https://github.com/hannsxpeter/mythify/compare/v3.6.46...v3.6.47
[3.6.46]: https://github.com/hannsxpeter/mythify/compare/v3.6.45...v3.6.46
[3.6.45]: https://github.com/hannsxpeter/mythify/compare/v3.6.44...v3.6.45
[3.6.44]: https://github.com/hannsxpeter/mythify/compare/v3.6.43...v3.6.44
[3.6.43]: https://github.com/hannsxpeter/mythify/compare/v3.6.42...v3.6.43
[3.6.42]: https://github.com/hannsxpeter/mythify/compare/v3.6.41...v3.6.42
[3.6.41]: https://github.com/hannsxpeter/mythify/compare/v3.6.40...v3.6.41
[3.6.40]: https://github.com/hannsxpeter/mythify/compare/v3.6.39...v3.6.40
[3.6.39]: https://github.com/hannsxpeter/mythify/compare/v3.6.38...v3.6.39
[3.6.38]: https://github.com/hannsxpeter/mythify/compare/v3.6.37...v3.6.38
[3.6.37]: https://github.com/hannsxpeter/mythify/compare/v3.6.36...v3.6.37
[3.6.36]: https://github.com/hannsxpeter/mythify/compare/v3.6.35...v3.6.36
[3.6.35]: https://github.com/hannsxpeter/mythify/compare/v3.6.34...v3.6.35
[3.6.34]: https://github.com/hannsxpeter/mythify/compare/v3.6.33...v3.6.34
[3.6.33]: https://github.com/hannsxpeter/mythify/compare/v3.6.32...v3.6.33
[3.6.32]: https://github.com/hannsxpeter/mythify/compare/v3.6.31...v3.6.32
[3.6.31]: https://github.com/hannsxpeter/mythify/compare/v3.6.30...v3.6.31
[3.6.30]: https://github.com/hannsxpeter/mythify/compare/v3.6.29...v3.6.30
[3.6.29]: https://github.com/hannsxpeter/mythify/compare/v3.6.28...v3.6.29
[3.6.28]: https://github.com/hannsxpeter/mythify/compare/v3.6.27...v3.6.28
[3.6.27]: https://github.com/hannsxpeter/mythify/compare/v3.6.26...v3.6.27
[3.6.26]: https://github.com/hannsxpeter/mythify/compare/v3.6.25...v3.6.26
[3.6.25]: https://github.com/hannsxpeter/mythify/compare/v3.6.24...v3.6.25
[3.6.24]: https://github.com/hannsxpeter/mythify/compare/v3.6.23...v3.6.24
[3.6.23]: https://github.com/hannsxpeter/mythify/compare/v3.6.22...v3.6.23
[3.6.22]: https://github.com/hannsxpeter/mythify/compare/v3.6.21...v3.6.22
[3.6.21]: https://github.com/hannsxpeter/mythify/compare/v3.6.20...v3.6.21
[3.6.20]: https://github.com/hannsxpeter/mythify/compare/v3.6.19...v3.6.20
[3.6.19]: https://github.com/hannsxpeter/mythify/compare/v3.6.18...v3.6.19
[3.6.18]: https://github.com/hannsxpeter/mythify/compare/v3.6.17...v3.6.18
[3.6.17]: https://github.com/hannsxpeter/mythify/compare/v3.6.16...v3.6.17
[3.6.16]: https://github.com/hannsxpeter/mythify/compare/v3.6.15...v3.6.16
[3.6.15]: https://github.com/hannsxpeter/mythify/compare/v3.6.14...v3.6.15
[3.6.14]: https://github.com/hannsxpeter/mythify/compare/v3.6.13...v3.6.14
[3.6.13]: https://github.com/hannsxpeter/mythify/compare/v3.6.12...v3.6.13
[3.6.12]: https://github.com/hannsxpeter/mythify/compare/v3.6.11...v3.6.12
[3.6.11]: https://github.com/hannsxpeter/mythify/compare/v3.6.10...v3.6.11
[3.6.10]: https://github.com/hannsxpeter/mythify/compare/v3.6.9...v3.6.10
[3.6.9]: https://github.com/hannsxpeter/mythify/compare/v3.6.8...v3.6.9
[3.6.8]: https://github.com/hannsxpeter/mythify/compare/v3.6.7...v3.6.8
[3.6.7]: https://github.com/hannsxpeter/mythify/compare/v3.6.6...v3.6.7
[3.6.6]: https://github.com/hannsxpeter/mythify/compare/v3.6.5...v3.6.6
[3.6.5]: https://github.com/hannsxpeter/mythify/compare/v3.6.4...v3.6.5
[3.6.4]: https://github.com/hannsxpeter/mythify/compare/v3.6.3...v3.6.4
[3.6.3]: https://github.com/hannsxpeter/mythify/compare/v3.6.2...v3.6.3
[3.6.2]: https://github.com/hannsxpeter/mythify/compare/v3.6.1...v3.6.2
[3.6.1]: https://github.com/hannsxpeter/mythify/compare/v3.6.0...v3.6.1
[3.6.0]: https://github.com/hannsxpeter/mythify/compare/v3.5.0...v3.6.0
[3.5.0]: https://github.com/hannsxpeter/mythify/compare/v3.4.0...v3.5.0
[3.4.0]: https://github.com/hannsxpeter/mythify/compare/v3.3.0...v3.4.0
[3.3.0]: https://github.com/hannsxpeter/mythify/compare/v3.2.3...v3.3.0
[3.2.3]: https://github.com/hannsxpeter/mythify/compare/v3.2.2...v3.2.3
[3.2.2]: https://github.com/hannsxpeter/mythify/compare/v3.2.1...v3.2.2
[3.2.1]: https://github.com/hannsxpeter/mythify/compare/v3.2.0...v3.2.1
[3.2.0]: https://github.com/hannsxpeter/mythify/compare/v3.1.0...v3.2.0
[3.1.0]: https://github.com/hannsxpeter/mythify/compare/v3.0.1...v3.1.0
[3.0.1]: https://github.com/hannsxpeter/mythify/compare/v3.0.0...v3.0.1
[3.0.0]: https://github.com/hannsxpeter/mythify/compare/v2.5.0...v3.0.0
[2.5.0]: https://github.com/hannsxpeter/mythify/compare/v2.4.0...v2.5.0
[2.4.0]: https://github.com/hannsxpeter/mythify/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/hannsxpeter/mythify/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/hannsxpeter/mythify/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/hannsxpeter/mythify/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/hannsxpeter/mythify/releases/tag/v2.0.0
