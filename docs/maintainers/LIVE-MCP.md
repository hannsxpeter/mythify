# Live MCP release check

Run this check from the Mythify checkout on the machine with the configured
hosts and existing subscriptions. The checker uses Python's standard library.
It gets the required hosts from the same catalog as `mythify doctor`. It runs
the local doctor command, prepares a prompt, and checks the resulting
receipts. The operator starts the host sessions and verifies plan usage.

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
same tag, pass `--run-dir` with a new local directory to both commands.

## Run one session per host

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
