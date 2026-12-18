![Mythify. A work log for coding agents. A lighthouse shines across a dark coast.](assets/hero.svg)

# Mythify

Mythify is a local command-line tool that helps you and your AI coding agent
track a task, run the checks you choose, and pick up the work in a new chat.

Suppose your agent says it fixed a bug. **Which test did it run? Did it pass?
What still needs work?** Mythify saves the plan, commands, exit codes and
results in your project's `.mythify/` directory. By default, it keeps a step
open until the matching check passes and someone records the result.

You can use Mythify from a terminal, through [agent skills](skills/mythify/SKILL.md),
or as [MCP tools](docs/mcp.md). It works with any model. The Python runtime
uses only the standard library and makes no model calls.

[![CI](https://github.com/hannsxpeter/mythify/actions/workflows/ci.yml/badge.svg)](https://github.com/hannsxpeter/mythify/actions/workflows/ci.yml)
[![npm](https://img.shields.io/npm/v/@hxp-tools/mythify.svg)](https://www.npmjs.com/package/@hxp-tools/mythify)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

## Install

From the project you want to work on, run this with Python 3.9+ and Node.js 18+.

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
`~/.local/bin`, installs skills for the agent hosts it detects, and initializes
the project. Add `~/.local/bin` to your `PATH` if needed.

Open a new chat in the project and give your agent a task like this.

> Use Mythify to fix the failing parser test. Save the test command in the
> plan, run it after the fix, and show me the result.

For hosts that read project instructions, see [how to add the protocol](docs/start-here.md)
without overwriting your existing rules.

## See what counts as done

![A failed check leaves the step open. A passing check lets you record the result and close it.](assets/battle.svg)

Try it in a temporary directory. The goal is to write a nonempty release note.
The first check **should fail** because the file does not exist yet.

```bash
cd "$(mktemp -d)"
mythify init
mythify plan create "Write a release note" \
  --steps '[{"title":"Add the note","verify_command":"test -s release.txt"}]'
mythify step 1 in_progress
mythify plan verify 1
```

The file check exits 1. Mythify reports `UNVERIFIED` and returns 2. The step
stays open. Now write the note, run the same check and record what passed.

```bash
printf '%s\n' 'Fixed the parser for empty input.' > release.txt
mythify plan verify 1
mythify step 1 completed "The release note exists and contains text."
mythify plan show
```

This check only proves that the file has content. It says nothing about
whether the parser works. For the bug itself, use the regression test.
Review saved commands before running them, especially in imported plans.

## Resume in a new chat

![Where did we stop? A sailboat follows a route between two headlands.](assets/bestiary.svg)

Return to the same project and ask your agent to **catch me up**. In 7.3,
a catch-up stops after the summary. When you ask to continue, the agent
can check whether the task or its required test has changed before acting.

| I want to... | Run |
| --- | --- |
| Read a short summary without changing the plan | `mythify status --brief` |
| See the current step, its evidence and what needs attention | `mythify attention` |
| Prepare instructions for the next session | `mythify prompt handoff` |
| See the checks and corrections since work began | `mythify report --since start` |
| Recall lessons from earlier work | `mythify lesson list` |

## Go further

- [Start here](docs/start-here.md) walks through setup and a first real task.
- [The guide](docs/guide.md) covers planning, checks, decisions, reviews and memory.
- [Campaigns](docs/campaigns.md) keep longer projects moving across sessions.
- [Trials](docs/trials.md) compare an instruction change with a baseline.
- [Command reference](docs/commands.md) and [architecture](docs/architecture.md) explain the CLI and local files.

[Changelog](CHANGELOG.md) / [Contributing](CONTRIBUTING.md) / [MIT license](LICENSE)
