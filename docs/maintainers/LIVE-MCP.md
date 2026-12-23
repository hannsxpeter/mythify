# Live MCP release check

Run this check from the Mythify checkout on the machine with the configured
hosts and existing subscriptions. The checker uses Python's standard library.
The required hosts come from the `mythify doctor` catalog. The check uses
the published tag, verifies the installed version, and checks the receipts.
Start it on demand after installing a release. The CLI runner uses your
existing plans and configured model selections. The desktop app needs a
separate fresh tool card and usage observation.

## Remove a previously installed macOS job

If you installed the scheduled release check in an older version, disable
and unload that job once. Its local copy runs independently of this checkout.

```sh
job="gui/$(id -u)/dev.hxp-tools.mythify-live-mcp"
launchctl disable "$job"
if launchctl print "$job" >/dev/null 2>&1; then
  launchctl bootout "$job"
fi
```

After the job unloads, remove
`~/Library/LaunchAgents/dev.hxp-tools.mythify-live-mcp.plist`. In
`~/.local/share/mythify-live-mcp/`, remove `watch.log` and the copied
`live_mcp.py`, `live_mcp_hosts.py`, and `live_mcp_release.py` files. Keep
`config.json` for on-demand checks.

## Prepare the machine

Install the verified release artifact with the usual local installation
options. Check the [MCP configuration for each host](../mcp.md#where-hosts-keep-mcp-config)
if the launcher or project location changed. Reconnect the Mythify server or
restart a client that still holds the previous release's MCP process.

Run the following from the checkout root. Substitute the tag you published.

```sh
python3 docs/maintainers/live_mcp.py prepare vX.Y.Z
```

Preparation stops unless the installed release matches the tag, strict doctor
passes with zero warnings, errors or skips, and every supported host has a
passing MCP configuration check. The script writes `run.json` and `prompt.txt`
under `.mythify/live-mcp/vX.Y.Z/` and prints the receipt filename for each host.
Keep the existing directory to resume a partial run. For a separate run of the
same tag, pass `--run-dir` with the same new local directory to the commands
that prepare, record billing, run, or report on the check.

## Start the CLI checks

Use the checkout as the trusted project for the existing signed-in CLI
hosts. Save your approved model selections and effort in the private JSON
file `~/.config/mythify/live-mcp.json`. If `XDG_CONFIG_HOME` is set, use
`mythify/live-mcp.json` inside that directory. Use `--config PATH` to select
another settings file. With no explicit path or new file, the runner reads
existing settings from `~/.local/share/mythify-live-mcp/config.json`.

| Config key | Settings |
| :--- | :--- |
| `claude`, `codex`, `opencode` | `model` and optional `effort`. Use the bare model ID for the coding-plan client. |
| `agy` | `model` and `brain`, the CLI's absolute local conversation storage path. |
| `cursor` | The CLI always uses Auto. |
| `t3` | `model` and optional `effort` for the existing personal subscription instance. |

Any key accepts an optional `executable` path for binaries outside your
shell's PATH. The thread adapter prefers an already installed CLI that
matches the running local server. Config values are options for the
built-in adapters. There are no account keys or shell commands in the config.

Check CLI prerequisites without sending a model turn. The runner looks up
only the tag you supply on GitHub and npm.

```sh
python3 docs/maintainers/live_mcp_release.py run vX.Y.Z --preflight
```

Read each host's line: preflight exits 0 even when a host is blocked. The two
hosts that need a billing observation stay blocked in preflight until you record
it with `confirm-billing`.

Open the thread host's desktop app before its check and leave it running. The
adapter needs the app's local server. With the app closed, the host reports
`FileNotFoundError` before any model turn, so you can open the app and run the
same command again. Preflight checks that host's billing observation first, so
it does not reveal a closed app until the observation is recorded.

The terminal checks use existing logins and suppress environment overrides.
If a host reports paid fallback, unavailable quota, or an unrecognized
account or session, it stays blocked. For the terminal host whose subscription
controls are visible only in the account UI and the thread host using that
same subscription, verify that paid fallback is unavailable before allowing
their CLI checks. Record the fresh observation after preparing the release
run, then start the CLI sessions.

```sh
python3 docs/maintainers/live_mcp_release.py confirm-billing vX.Y.Z \
  --host claude --paid-disabled --source 'Reference to the account usage observation'
python3 docs/maintainers/live_mcp_release.py confirm-billing vX.Y.Z \
  --host t3 --paid-disabled --source 'Reference to the thread provider usage observation'
python3 docs/maintainers/live_mcp_release.py run vX.Y.Z
```

Each observation is valid for twenty minutes and only for that release run
and account. The adapter for `codex` requires the provider to confirm ordinary
included usage for the signed-in account and report less than 50 percent
used in all visible quota windows. It runs one short, standard-speed turn
and compares the paid credit balance immediately afterwards and again after
30 seconds when credits are available. When an account request times out,
closes, or returns an RPC error, the runner retries that read up to twice.
It retains the original balance for comparison and uses the same model turn
and MCP result. If the reads still fail, the runner records a blocked host
and keeps the attempt for inspection. Invalid billing evidence, missing
preflight quota, a changed account, or a changed balance blocks verification
as soon as it is observed.

Each host needs its own native receipt. The runner preserves passing
receipts and stops retries once a model turn starts, including after a
timeout. Inspect the original session before retrying. If a new attempt
is needed, move the host's whole `NN-native` directory aside to retain its
logs and run again. The release's `results.json` records the matrix verdict.

## Verify the desktop app or run a host manually

1. Open the usage and sign-in controls for the host's selected provider.
   Confirm included quota can cover the short probe. Leave API key overrides,
   paid credits, overage, auto-reload and on-demand billing out of the run.
   If the host or provider cannot establish that the turn will use included
   usage, record it as blocked and move to the next host.
2. Start a fresh session in the Mythify checkout. Use the configured MCP
   registration and paste the full `prompt.txt` so the native transcript
   carries the run marker. For the thread-based host, open a new Mythify
   project thread in that host, even if its provider already passed elsewhere.
3. Open the native tool event and confirm one call to Mythify's `doctor`
   with the exact prompt arguments. In a terminal client, use its structured
   event log or session export to capture the original tool result. In a
   desktop client, inspect the tool's request and response panel. Save the
   tool evidence and session ID locally. If the client exposes an error or
   the call cannot be identified, record the blocker.
4. Verify the provider's existing-plan usage after the turn. Use the provider's
   no-overage event, saved session cost, or before and after usage view as
   available. Record what you actually observed and where. When the call
   succeeded and billing evidence is missing, keep the original session and
   check its usage first. A new model turn is only needed to retry a failed
   or missing call. Check quota and billing again before any retry.

## Save receipts

Use the printed filename for each host. Copy `id` from `run.json` into `run`
and use the exact host label in the printed list. Use the native event or
tool output for `response`, including the final `exit_code: 0` line. Some
clients export the MCP result object with `content` and `isError`; that
object also works as `response`. Copy only the tool output and record
references to access-controlled logs and usage evidence. Keep receipts local,
and leave credentials, full account exports and unrelated transcripts out.

```json
{
  "run": "<id from run.json>",
  "host": "<host label>",
  "session": "<native session ID or link>",
  "source": "<native tool event or response reference>",
  "plan": "<existing subscription or included quota>",
  "usage": {
    "before": "<included-quota and billing evidence reference>",
    "after": "<no-extra-spend evidence reference>",
    "no_extra_spend": true
  },
  "tool": {
    "server": "mythify",
    "name": "doctor",
    "arguments": {"probe": true, "strict": true, "json": true},
    "response": "<original MCP text including the exit_code line>"
  }
}
```

If a desktop host displays a truncated tool response, retain its source and
use `card_excerpt` in place of `response`. Copy the original response card
from `Version:` through the complete `Status:` and `Summary:` block,
including the four counts. Confirm the request arguments and successful
native tool call in the session. The checker labels that pass
`observed native card`, because the full result and exit line were unavailable.
Use the actual tool panel. A chat answer or a standalone CLI probe provides
no live host receipt.

For a blocked host, save the same `run` and `host` with a `blocked` field
containing the reason. Replace that receipt if a later included-plan session
passes. The operator's source references and usage observations provide the
session and billing provenance. The checker validates the supplied evidence
and does not query accounts.

## Verify the matrix

```sh
mythify verify run "python3 docs/maintainers/live_mcp.py report vX.Y.Z" \
  --claim "Every supported host called doctor through live MCP on included usage"
```

The checker reruns installed strict doctor and reports every host. Full
responses must show the same probed file as the installed baseline. A wrong
version, missing or blocked host, repeated session, unsuccessful probe, or
missing usage evidence exits 1. All hosts must pass for exit 0. Use
`report vX.Y.Z --json` for a machine-readable matrix. Keep the run directory
and verification ID in the release evidence. Publishing and package tests
use their own checks. This live check runs locally with the signed-in hosts.
