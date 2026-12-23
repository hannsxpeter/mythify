![Mythify. Plan the work. Check each step.](assets/hero.svg)

# Mythify

Mythify is a local command-line tool for working with AI coding agents.
It helps you turn a request into a plan, check the work against that plan,
and keep a record of what passed, what failed and why you changed course.

Say you ask an agent to fix a parser. You can agree on the test up front,
see the failure it reproduced, and check the result after the fix. If a
different agent takes over tomorrow, it can read the same plan and test
history from `.mythify/` in your project.

**You choose the goal and the checks. Your agent does the work. Mythify
runs the checks and records the evidence.** It works with any model and
makes no model calls. The Python runtime uses only the standard library.

[![CI](https://github.com/hannsxpeter/mythify/actions/workflows/ci.yml/badge.svg)](https://github.com/hannsxpeter/mythify/actions/workflows/ci.yml)
[![npm](https://img.shields.io/npm/v/@hxp-tools/mythify.svg)](https://www.npmjs.com/package/@hxp-tools/mythify)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

## How the workflow fits together

![Plan, act, verify and reflect. Correct the work and retry, or advance to the next step.](assets/bestiary.svg)

1. **Choose the approach.** Ask `mythify route` for a recommendation.
   For a small fix, one check may be enough. If a decision is still open,
   use a map to record the options and get the person's answer.
2. **Plan the work.** Create a plan or import one. Give each step a success
   criterion and the command that will check it.
3. **Act and verify.** Start a step, make the change and run the saved
   command. Mythify records its output and exit code against that step.
4. **Reflect and correct.** If the check fails, record what went wrong,
   fix the cause and run it again. If the requirements changed, revisit
   the plan before trusting the old result.
5. **Review and advance.** Resolve findings and get any required human
   approval. By default, you can close a step only with a result and matching
   passing evidence. Then move to the next step.
6. **Keep what you learned.** Save a decision or lesson, share the report,
   or hand off unfinished work. The next session can start from the record.

## Install

From your project directory on a POSIX system, run this with Python 3.9+
and Node.js 18+.

```bash
npx @hxp-tools/mythify@latest --project .
```

<details>
<summary>Install from source without Node.js</summary>

```bash
git clone https://github.com/hannsxpeter/mythify.git
cd mythify
./scripts/install_user.sh --project /path/to/your/project
```

</details>

The installer adds `mythify`, `mythify-mcp` and `mythify-uninstall` to
`~/.local/bin`, installs skills into the
[agent folders it checks](docs/guide.md#standalone-archive-uninstalling-and-skills),
and initializes the project. Add `~/.local/bin` to your `PATH` if needed.

Run `mythify doctor` to [check your installation](docs/guide.md#check-an-installation)
for old versions, changed skills, broken launchers and host configuration
problems. Add `--probe` to test the local MCP server in a temporary project.
If your launcher is missing or outdated, run
`npx @hxp-tools/mythify@latest doctor` from your project directory.

You can work directly in the terminal, use [agent skills](skills/mythify/SKILL.md)
or [set up MCP in your host](docs/mcp.md). In a new chat, try a request like this.

> Use Mythify to fix the failing parser test. Save the test command in the
> plan, run it after the fix, and show me the result.

For hosts that read project instructions, see [how to add the protocol](docs/start-here.md)
without overwriting your existing rules.

## Try a complete fix

In this example a parser returns one empty field for an empty string.
We want it to return an empty list and still handle ordinary input.
Run the blocks in order in a POSIX shell. They work in a temporary directory.

### 1. Set up the bug and the plan

```bash
cd "$(mktemp -d)"
mythify init
cat > fields.py <<'PY'
def parse(text):
    return text.split(",")
PY
cat > test_fields.py <<'PY'
import unittest
from fields import parse

class FieldsTest(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(parse(""), [])

    def test_pair(self):
        self.assertEqual(parse("a,b"), ["a", "b"])
PY
mythify plan create "Fix empty input" \
  --steps '[{"title":"Handle empty input","success_criteria":"Both parser tests pass","verify_command":"python3 -m unittest test_fields"}]'
mythify step 1 in_progress
mythify plan verify 1
```

The first check **should fail**. The test runner exits 1 because the parser
returns `[""]`. Mythify reports `UNVERIFIED`, returns 2 and keeps the step open.

![A failed check leaves the step open. A passing check lets you record the result and close it.](assets/battle.svg)

### 2. Record the cause, fix the parser and verify again

```bash
mythify reflect --action "Ran both parser tests" --outcome failure \
  --observation "Empty input produced one field" \
  --root-cause "Splitting an empty string returns a list with one empty string" \
  --next "Handle empty input before splitting"
cat > fields.py <<'PY'
def parse(text):
    return text.split(",") if text else []
PY
mythify plan verify 1
```

### 3. Review the result and finish

Both tests should pass. They cover empty input and a pair of fields.
If you also need quoted commas or escaped characters, add tests for those
cases before claiming support.

```bash
mythify step 1 completed "Both parser tests passed for empty input and a pair."
mythify lesson add "Keep the empty-input test" "Splitting an empty string produces one field."
mythify report --since start
```

## Choose the tools for your task

| When you need to... | Use |
| --- | --- |
| Check a small change without a plan | `mythify verify run "python3 -m unittest"` |
| Settle open questions before coding | `map create`, `map resolve`, then `map promote` |
| Bring in existing tasks and their checks | `plan import` and [the planning guide](docs/guide.md) |
| Retry a check with a time or attempt limit | `outcome start` and `outcome check` |
| Track findings and resolutions | `review round`, `review finding` and `review resolve` |
| Check for missing evidence from a hook | `verify gate` |
| Remember a decision or a recurring mistake | `memory set` and `lesson add` |
| Resume a plan across sessions | [Campaigns](docs/campaigns.md) and `prompt handoff` |

For a read-only catch-up, run `mythify status --brief`. When you're ready
to continue, `mythify attention` shows the current task, evidence, blockers
and recommended next action. Review saved commands before running them,
especially when another person or tool supplied the plan.

## Go further

- [Start here](docs/start-here.md) walks through setup and a first real task.
- [The guide](docs/guide.md) covers planning, checks, decisions, reviews and memory.
- [Campaigns](docs/campaigns.md) keep longer projects moving across sessions.
- [Trials](docs/trials.md) compare an instruction change with a baseline.
- [Command reference](docs/commands.md) and [architecture](docs/architecture.md) explain the CLI and local files.

[Changelog](CHANGELOG.md) / [Contributing](CONTRIBUTING.md) / [MIT license](LICENSE)
