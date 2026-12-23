# MCP setup

Mythify ships an MCP server written in standard-library Python. It speaks
newline-delimited JSON-RPC 2.0 over stdio and has no dependencies. Every tool
call runs one Mythify CLI command in your project and returns that command's
output and exit code, so the evidence rules over MCP are the CLI's rules.

Campaigns have typed tools `campaign_start`, `campaign_status`,
`campaign_prompt`, `campaign_advance`, `campaign_learn`, and
`prompt_campaign`. They use the same plan as the CLI. `campaign_advance`
requires passing executed evidence for the current in-progress step.
`campaign_start` accepts `ordered` as a boolean and `allowed_paths` and
`frozen_paths` as comma-separated strings. For example, pass
`{"goal":"Update the parser","allowed_paths":"src,tests","frozen_paths":"tests"}`
from a clean, committed worktree. See [campaign scope](campaigns.md#require-step-order-or-restrict-file-changes).

You do not need MCP if your agent can run shell commands: it can call
`mythify` directly. Add MCP when your host calls tools instead of a shell, or
when you want typed tool schemas in front of the agent.

## The launcher

Use one of these as the server command:

| How Mythify is installed | Server command |
| :--- | :--- |
| `scripts/install_user.sh` | `PREFIX/bin/mythify-mcp` (default `~/.local/bin/mythify-mcp`) |
| A clone or unpacked archive, no install | `python3 /absolute/path/to/mythify/scripts/mythify.py` with the argument `mcp` |

The installer prints the exact command and `MYTHIFY_DIR` value when it
finishes:

```text
[OK] MCP setup: register this stdio server in your host's MCP configuration:
  command: /home/you/.local/bin/mythify-mcp
  env: MYTHIFY_DIR=/path/to/your/project/.mythify
```

## MYTHIFY_DIR

Set `MYTHIFY_DIR` to the absolute path of the project's `.mythify` directory.
The server runs every command with the parent of that directory as its working
directory, so `verify run` commands execute in your project root.

Without `MYTHIFY_DIR`, the server walks up from its own working directory to
the first `.mythify` folder it finds, skipping the global lessons store in
`~/.mythify`, and falls back to its working directory when it finds none.
Desktop hosts often start MCP servers with a minimal working directory and a
minimal `PATH`, so set the variable and use absolute paths for both the command
and `MYTHIFY_DIR`.

Run `mythify init` in the project first.

## Config example

Most hosts read a JSON file with an `mcpServers` object:

```json
{
  "mcpServers": {
    "mythify": {
      "command": "/home/you/.local/bin/mythify-mcp",
      "env": { "MYTHIFY_DIR": "/path/to/your/project/.mythify" }
    }
  }
}
```

Without an install, set `"command"` to the absolute path of your `python3`
(`command -v python3` prints it) and
`"args": ["/absolute/path/to/mythify/scripts/mythify.py", "mcp"]`.

## Where hosts keep MCP config

Hosts move these files between releases; if a path does not exist, check the
host's own documentation.

| Host | Config location | Format |
| :--- | :--- | :--- |
| Claude Code | `.mcp.json` in the project root (project scope); `claude mcp add` writes it | JSON, `mcpServers` |
| Claude Desktop | macOS `~/Library/Application Support/Claude/claude_desktop_config.json`; Windows `%APPDATA%\Claude\claude_desktop_config.json`; read at startup, so restart after editing | JSON, `mcpServers` |
| Codex CLI and Codex Desktop | `~/.codex/config.toml` (user) or `.codex/config.toml` (trusted project); `codex mcp add` writes it | TOML |
| Grok Build (Cursor) | Desktop uses `.cursor/mcp.json` (project) or `~/.cursor/mcp.json` (user). Terminal uses `.grok/config.toml` (project) or `~/.grok/config.toml` (user). | [Desktop JSON and terminal TOML](#agents-window-and-terminal-ui) |
| T3 Code | **Settings > Tools** with the project selected, or `projectSettingsOverrides` in the environment settings file | [Project-scoped JSON](#t3-code-project-setup) |
| Antigravity (`agy`) | `.agents/mcp_config.json` (project), `~/.gemini/config/mcp_config.json`, or `~/.gemini/antigravity-cli/mcp_config.json` | JSON, `mcpServers` |
| OpenCode | `opencode.json` or `opencode.jsonc` in the project root, its `.opencode` directory, or `$XDG_CONFIG_HOME/opencode/` (defaults to `~/.config/opencode/`) | JSON or JSONC, `mcp` |

Two of these hosts have a registration command that writes the file for you:

```bash
claude mcp add --scope project --transport stdio mythify -- /home/you/.local/bin/mythify-mcp
codex mcp add mythify \
  --env MYTHIFY_DIR=/path/to/your/project/.mythify \
  -- /home/you/.local/bin/mythify-mcp
```

The first command records no environment; add the `env` block from the config
example to the generated `.mcp.json`. Do not commit an MCP config that points
at paths other machines do not have.

### Antigravity CLI

Mythify's Antigravity support focuses on `agy`. For a single project, add
the `mythify` entry from the [JSON example](#config-example) to
`.agents/mcp_config.json` in the project root. Start `agy` there and ask
it to call the `doctor` tool on the `mythify` server with `probe=true`.
Check that the response reports `mcp.probe` as `ok` and exit code 0.

### Agents Window and Terminal UI

For the desktop Agents Window, put the [JSON example](#config-example) in the
project's desktop config from the table and add `"type": "stdio"` to the
`mythify` entry. The Terminal UI also reads that desktop file for compatibility.
If you configure the terminal directly, add the following table to the terminal
config in the project root.

```toml
[mcp_servers.mythify]
command = "/home/you/.local/bin/mythify-mcp"
env = { MYTHIFY_DIR = "/path/to/your/project/.mythify" }
```

For an unpacked checkout, set `command` to the absolute path of `python3`
and add `args = ["/absolute/path/to/mythify/scripts/mythify.py", "mcp"]`.
Use the project file when `MYTHIFY_DIR` points to a single project.

The terminal discovers Mythify skills in `~/.agents/skills`. The desktop reads
that directory and `~/.cursor/skills`. If automatic setup omits the shared
directory, add `--skills-root "$HOME/.agents/skills"` to
`./scripts/install_user.sh`. Explicit skill roots replace automatic detection,
so repeat `--skills-root PATH` for each other skill directory you want.

### T3 Code project setup

In a project thread, ask the agent to add a command server named `mythify`
for that project only, using the launcher and `MYTHIFY_DIR` from the
[JSON example](#config-example). Select the project in **Settings > Tools**
to see the entry. To set it up by hand, merge the example below into the
environment's settings file (`~/.t3/userdata/settings.json` by default).
Replace `PROJECT_ID` with the project's ID and both paths with your own.

```json
{
  "projectSettingsOverrides": {
    "PROJECT_ID": {
      "mcpServers": {
        "mythify": {
          "command": "/home/you/.local/bin/mythify-mcp",
          "env": { "MYTHIFY_DIR": "/path/to/your/project/.mythify" }
        }
      }
    }
  }
}
```

Keep this entry under the project override. A top-level `mcpServers` entry
would pass the same fixed path to supported agents in every project on the
environment. Start a new agent session in the project, ask it to call
Mythify's `status` tool with `brief` omitted, and check that the output shows
the expected full `.mythify` path. See the [T3 Code project setup reference](https://t3.codes/docs/tools#per-project).

The agent you select for the thread loads existing Mythify skills from its
usual skill directories on the environment where it runs. If your version
has no **Settings > Tools**, register MCP in the thread agent's own config
using the table above. You can also run `mythify status` in the project's
terminal or ask the thread's agent to run it from that checkout.

## Check it from a terminal

Run [`mythify doctor --probe`](guide.md#check-an-installation) to check
local host settings and test the current server in a temporary workspace.
For T3 Code, the scan matches overrides by project path or an explicit
`MYTHIFY_DIR` and skips unrelated overrides. To test the installed launcher
with your actual project, use the command below.

The server answers each request line and exits when stdin closes:

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"smoke","version":"0"}}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"status","arguments":{"recent":1}}}' \
  | MYTHIFY_DIR=/path/to/your/project/.mythify mythify-mcp
```

Two JSON lines come back: the `initialize` result with `serverInfo`, then the
`status` output ending in `exit_code: 0`.

## Tools

`tools/list` returns the typed tools below plus one escape-hatch tool. The list is
built from the CLI's argument parser at startup, so `tools/list` is
authoritative and these tables are a snapshot that can lag behind it.

A typed tool's name is the command path joined with `_`, with `-` turned into
`_`:

| Group | Typed tools |
| :--- | :--- |
| Orient | `init`, `status`, `doctor`, `attention`, `prompt_next`, `report`, `route` |
| Plans | `plan_import`, `plan_create`, `plan_add_step`, `plan_verify`, `plan_show`, `step` |
| Campaigns | `campaign_start`, `campaign_status`, `campaign_prompt`, `campaign_advance`, `campaign_learn`, `prompt_campaign` |
| Evidence | `verify_gate`, `verify_run`, `verify_claim`, `reflect` |
| Memory | `memory_set`, `memory_get`, `lesson_add`, `lesson_list` |
| Outcome loops | `outcome_start`, `outcome_check`, `outcome_status`, `outcome_stop` |
| Maps | `map_create`, `map_ticket`, `map_claim`, `map_resolve`, `map_show`, `map_promote` |

Argument keys are the CLI's long option names with `-` turned into `_`
(`--human-input` becomes `human_input`, `--max-iterations` becomes
`max_iterations`), and positionals use their CLI names (`goal`, `id`, `status`,
`command`). Each property description ends with the CLI flag it maps to.
Required CLI arguments are required in the schema, unknown keys are rejected,
and booleans stand for flags such as `json`.

The escape-hatch tool `mythify` takes `{"args": [...]}`, the argument list you
would type after `mythify`. It runs any command without a typed tool, for
example `{"args": ["outcome", "run"]}` or `{"args": ["summary", "--json"]}`. It
refuses `mcp`. These commands have no typed tool: `protocol check`, `history`,
`summary`, `loop-fit`, `campaign watch`, `prompt handoff`, `prompt failure`,
`prompt review`, `prompt map`, `lesson status`, `plan list`, `plan switch`,
`plan archive`, `verify check`, `map list`, `map verify`, `map fog`,
`map scope-out`, `outcome run`, `outcome results`, `review round`,
`review finding`, `review resolve`, `review blast-radius`, `review prove`,
`review show`, `trial compare`, `lineage attach`, `lineage status`,
`memory clear`, and `logs compact`.

For catch-up, call `status` with `{"brief":true,"json":true}`. On continuation,
call `attention` with `{"json":true}`. Both read the same plan and evidence.
After reviewing a changed imported task, `plan_import` with
`{"refresh":true,"step":1}` updates its local definition without executing it.
Reopening a completed ordered import also needs the person's own approval in
`human_input`. The host confirms the decision and checks authorization before
running a command. `verify_gate` reports stale or
missing evidence with exit 2. For incremental updates, `prompt_next` accepts
`{"delta":true,"cursor":"session1","json":true}`. Use `reset:true` after
losing context. See [continuation](guide.md#catch-up-and-continuation).

### Load the schema before you call

Treat a tool as unavailable until its schema is loaded from `tools/list` or
your host's tool search. Never call a Mythify tool from a guessed or
remembered schema: argument names changed in 6.0.0 (for example
`workflow_route` is now `route` and `memory_store` is now `memory_set`), and a
call with plausible but wrong arguments either fails validation or does
something you did not intend. If a tool does not resolve, say so and use the
`mythify` tool or the CLI instead. A loaded schema is input to your next call,
not evidence that anything worked.

## Results and errors

Every tool result is one text block: the command's stdout, then its stderr
when non-empty, then a final line `exit_code: N`. `isError` follows the exit
code:

| Exit code | Meaning | `isError` |
| :--- | :--- | :--- |
| 0 | Success. | false |
| 2 | A verification failed, an outcome is not met, `verify_gate` found missing evidence, a scope violation or a changed import, `trial compare` rejected the candidate or its evaluator failed, `MYTHIFY_DISABLE_RUN` blocked execution, or `doctor` reported errors or strict warnings. | false |
| 1 | Refusal or failure, for example `step` completed without a passing `verify run`, or `map_resolve` on a human-in-the-loop ticket without `human_input`. | true |
| 64 | Usage error from the CLI's argument parser. | true |
| 124 | The call hit `MYTHIFY_MCP_CALL_TIMEOUT` and was stopped. | true |

Arguments the server rejects before running anything (an unknown key, a missing
required key, a non-boolean value for a flag, or an escape-hatch `args` value
that is not an array of strings) return `isError: true` with a `[FAIL]` line and
no `exit_code`, because no command ran. Repeatable options such as `evidence`
are passed as `--flag=value`, so an item that starts with `-` is never read as
an option. The `files` argument of `plan_verify` cannot use that form, so the
server rejects items that start with `-`. A value of the wrong type for an
integer, number, or enum argument reaches the CLI, which rejects it as a usage
error: `isError: true` and `exit_code: 64`. An unknown tool name is a JSON-RPC
error (`-32602`).

`MYTHIFY_DISABLE_RUN=1` in the server's environment turns off every command that
executes a shell command: `verify run`, `verify check`, `plan verify`,
`map verify`, `outcome check`, `outcome run`, `review prove`, and
`trial compare`. They print `[FAIL] ... is disabled`, run nothing, and exit 2.

## Human gates still need the human

MCP changes how the agent calls Mythify, not who may decide. `map_resolve` on a
`grilling` or `prototype` ticket, or a task ticket added with mode `hitl`, is
refused without `human_input`. The server checks only that the value is not
empty: it records the words but cannot verify who supplied them.
`MYTHIFY_REQUIRE_HUMAN_INPUT=0` waives this for map tickets, with a warning and
a mark on the decision. Use it only when the person asks. The value must be the
person's actual words. An agent that writes its own approval has recorded
nothing a reviewer can trust. Ask, wait for the answer, then pass it through.

Keep `map_resolve` on per-call user confirmation in your host's tool
permissions, never auto-approved, so the host puts a person in front of every
call that records a human decision.

## Protocol versions

The server supports two eras of the MCP lifecycle:

- `initialize` era. Supported versions: `2026-07-28`, `2025-11-25`,
  `2025-06-18`, `2025-03-26`, and `2024-11-05`. `initialize` echoes the
  client's `protocolVersion` when it is in that list and answers `2025-11-25`
  otherwise. `notifications/initialized` is accepted and ignored.
- Stateless era. Requests may arrive without `initialize`. `server/discover`
  advertises supported versions, capabilities, and the server name and
  version. Requests with protocol version metadata also receive the server
  name and version. Discovery and `2026-07-28` responses include
  `resultType: "complete"`. Discovery and stateless `tools/list` mark their
  responses as private and immediately stale.

Other methods: `ping`, `tools/list`, `tools/call`, and
`notifications/cancelled`. Unknown methods get `-32601`, malformed JSON gets
`-32700`, and batch requests get `-32600`. Notifications get no reply.

## Timeouts and cancellation

Tool calls run one at a time, in arrival order, so writes to `.mythify/` stay
ordered. `ping` and `tools/list` are still answered while a long call runs.

`MYTHIFY_MCP_CALL_TIMEOUT` sets the per-call limit in seconds (default 900).
When a call exceeds it, the server stops the CLI process and the command it
was running, and returns `exit_code: 124`. A stopped `verify_run` records
nothing. To have a slow check recorded as a failed verification instead, pass
the tool's own `timeout` argument with a value below the call limit; the CLI
default for `verify run` is 300 seconds.

`notifications/cancelled` with the request's id stops a queued or running
call the same way, and that request gets no response.
