"""Local CLI adapters for the maintainer's live MCP check."""

from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
from queue import Empty, Queue
import shlex
import sqlite3
import subprocess
from threading import Thread
from time import monotonic, sleep
from uuid import UUID

from live_mcp import ARGS, EvidenceError, need, read_json


HOME = Path.home()
PROBE_TOOL = "mcp__mythify__doctor"
CODING_PROVIDER = "zai-coding-plan"
CODING_ENDPOINT = "https://api.z.ai/api/coding/paas/v4"
CLAUDE_INSTANCE = "claudeAgent"
CODEX_SIGN_IN = "chatgpt"
CODEX_ACCOUNT_URL = "https://chatgpt.com/backend-api"
CODEX_ACCOUNT_ARGS = (
    "-c", 'model_provider="openai"', "-c", "forced_login_method=" + json.dumps(CODEX_SIGN_IN),
)
CLAUDE_OVERRIDES = (
    "ANTHROPIC_", "CLAUDE_CODE_USE_", "CLAUDE_CONFIG_DIR",
    "AWS_", "GOOGLE_APPLICATION_CREDENTIALS",
)
# Start with the local sign-in and executable search paths, without inheriting
# environment keys, provider overrides, injected settings or proxy variables.
ENV_KEYS = ("HOME", "PATH", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TERM", "USER")


class Host:
    def __init__(self, project, proof, executable, settings, prompt, mark_attempt):
        self.project = project
        self.proof = proof
        self.exe = executable
        self.settings = settings
        self.prompt = prompt
        self.mark_attempt = mark_attempt

    def call(self, *args, timeout=30, transcript=None):
        env = {k: os.environ[k] for k in ENV_KEYS if k in os.environ}
        try:
            result = subprocess.run(
                args, cwd=self.project, env=env, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            if transcript and exc.stdout:
                transcript.write_bytes(exc.stdout)
            raise
        if transcript:
            transcript.write_text(result.stdout, encoding="utf-8")
        need(result.returncode == 0, f"{Path(args[0]).name} exited {result.returncode}")
        return result.stdout

    def json(self, *args):
        return json.loads(self.call(*args))

    def run(self, *flags, lines=True):
        self.mark_attempt()
        raw = self.call(self.exe, *flags, self.prompt, timeout=120, transcript=self.proof / "session.jsonl")
        return [json.loads(line) for line in raw.splitlines() if line.strip()] if lines else json.loads(raw)

    def save(self, name, value):
        (self.proof / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
        return str(self.proof / name)

    def selected(self):
        value = self.settings.get("model")
        need(isinstance(value, str) and value and value[0].isalnum()
             and not any(c.isspace() for c in value), "set a locally approved model in the host settings")
        return value

    def receipt(self, session, response, plan, before, after):
        return {
            "session": session, "source": self.save("tool.json", response),
            "plan": plan, "usage": {"before": before, "after": after, "no_extra_spend": True},
            "tool": {"server": "mythify", "name": "doctor", "arguments": ARGS, "response": response},
        }


def one(values, message):
    items = list(values)
    need(len(items) == 1, message)
    return items[0]


def selected_effort(host):
    effort = host.settings.get("effort", "low")
    need(effort in ("low", "medium", "high", "xhigh"), "invalid local effort")
    return effort


def claude_plan(host, executable):
    auth = host.json(executable, "auth", "status", "--json")
    plan = auth.get("subscriptionType")
    need(auth.get("loggedIn") is True and auth.get("authMethod") == "claude.ai"
         and auth.get("apiProvider") == "firstParty" and plan in ("pro", "max", "ultra"),
         "a first-party personal subscription is required")
    return "Claude " + plan.capitalize(), auth.get("storedLoginOrganizationUuid", auth.get("orgId"))


def no_overage(events):
    limits = [e["rate_limit_info"] for e in events if e.get("type") == "rate_limit_event"]
    need(limits and all(e["status"] == "allowed" and e.get("isUsingOverage") is False for e in limits),
         "provider did not confirm included usage without overage")
    return limits


def claude(host, confirmed):
    plan, account = claude_plan(host, host.exe)
    before = confirmed(account)
    events = host.run(
        "-p", "--model", host.selected(), "--effort", selected_effort(host),
        "--settings", '{"env":{"ENABLE_TOOL_SEARCH":"false"}}',
        "--disable-slash-commands", "--permission-mode", "dontAsk",
        "--tools", "", "--allowedTools", PROBE_TOOL, "--max-turns", "4",
        "--output-format", "stream-json", "--verbose",
    )
    return claude_evidence(host, events, plan, before)


def claude_evidence(host, events, plan, before):
    init = one((e for e in events if e.get("subtype") == "init"), "expected one native initialization")
    need(init.get("apiKeySource") == "none" and init["model"] == host.selected()
         and any(s["name"] == "mythify" and s["status"] == "connected" for s in init["mcp_servers"])
         and events[-1].get("subtype") == "success" and events[-1].get("is_error") is False,
         "native session failed or used unexpected settings")
    parts = [p for e in events if e["type"] in ("assistant", "user") for p in e["message"]["content"]
             if isinstance(p, dict)]
    successful = []
    for call in (p for p in parts if p["type"] == "tool_use" and p["name"] == PROBE_TOOL):
        reply = one((p for p in parts if p.get("tool_use_id") == call["id"]), "missing native doctor response")
        if (reply.get("is_error") is True
                and call["input"].keys() == {*ARGS, "user_intent"}
                and all(call["input"][name] is value for name, value in ARGS.items())
                and reply["content"] == "[FAIL] Unknown argument 'user_intent' for tool doctor. Allowed: json, probe, strict."):
            # The client attached an intent field that the server rejected before dispatch.
            continue
        need(not reply.get("is_error") and call["input"] == ARGS, "native doctor failed or used the wrong arguments")
        successful.append(reply["content"][0]["text"])
    response = one(successful, "expected one successful native doctor call")
    after = host.save("usage-after.json", no_overage(events))
    return host.receipt(init["session_id"], response, plan, before, after)


def cursor_usage(host, name):
    data = host.json(host.exe, "usage", "--json")
    usage = data.get("usedPercent")
    need(data.get("status") == "ok" and data.get("plan") in ("Pro", "Pro+", "Ultra")
         and data.get("payAsYouGo", {}).get("mode") == "disabled"
         and data.get("partialFailure") is None and type(usage) in (int, float) and 0 <= usage < 85,
         "included quota or disabled pay-as-you-go could not be confirmed")
    return host.save(name, data), data["plan"]


def cursor(host, confirmed):
    before, plan = cursor_usage(host, "usage-before.json")
    events = host.run(
        "--cwd", str(host.project), "-m", "auto", "--no-memory", "--no-subagents",
        "--disable-web-search", "--max-turns", "4", "--permission-mode", "plan",
        "--allow", PROBE_TOOL, "--output-format", "stream-json", "-p",
    )
    init = one((e for e in events if e.get("subtype") == "init"), "expected one native initialization")
    need(init.get("apiKeySource") == "login" and init["model"] == "auto"
         and events[-1].get("subtype") == "success" and events[-1].get("is_error") is False,
         "native session failed or used unexpected settings")
    calls = [e["tool_call"]["function"] for e in events if e.get("type") == "tool_call"
             and e.get("subtype") == "completed"]
    call = one((f for f in calls if f["name"] == "use_tool"), "expected one native tool call")
    need(json.loads(call["arguments"]) == {"tool_name": "mythify__doctor", "tool_input": ARGS},
         "native doctor used the wrong arguments")
    result = call["result"]["success"]
    need((result["type"], result["server_name"], result["tool_name"]) == ("MCP", "mythify", "doctor"),
         "result did not come from native MCP")
    after, after_plan = cursor_usage(host, "usage-after.json")
    need(after_plan == plan, "plan changed during the call")
    return host.receipt(init["session_id"], result["output"]["OkayOutput"], plan, before, after)


class CodexReadError(EvidenceError):
    """A read-only account request did not return a result."""


def codex_limits(host):
    # Use the documented app-server account RPCs without refreshing tokens or
    # starting a model turn. The reader queue bounds time even on silent hosts.
    env = {k: os.environ[k] for k in ENV_KEYS if k in os.environ}
    with subprocess.Popen(
        [host.exe, *CODEX_ACCOUNT_ARGS, "app-server"], cwd=host.project, env=env,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    ) as proc:
        messages = Queue()
        def read():
            for line in proc.stdout:
                messages.put(line)
            messages.put(None)

        Thread(target=read, daemon=True).start()

        def send(method, params, request_id=None):
            payload = {"method": method, "params": params}
            if request_id is not None:
                payload["id"] = request_id
            print(json.dumps(payload), file=proc.stdin, flush=True)
            if request_id is None:
                return None
            deadline = monotonic() + 8
            while monotonic() < deadline:
                line = messages.get(timeout=max(0, deadline - monotonic()))
                if not line:
                    raise CodexReadError("account API closed before replying")
                event = json.loads(line)
                if event.get("id") == request_id and "method" not in event:
                    if "error" in event:
                        raise CodexReadError(f"account API rejected {method}")
                    need("result" in event, f"account API returned no result for {method}")
                    return event["result"]
            raise CodexReadError(f"account API did not answer {method}")

        try:
            send("initialize", {"clientInfo": {"name": "mythify-live-mcp", "version": "1"}}, 1)
            send("initialized", {})
            config = send("config/read", {"cwd": str(host.project)}, 2)["config"]
            need(config.get("model_provider") == "openai" and config.get("forced_login_method") == CODEX_SIGN_IN
                 and not any(config.get(key) for key in ("profile", "openai_base_url", "gateway"))
                 and (config.get("chatgpt_base_url") or "").rstrip("/") == CODEX_ACCOUNT_URL,
                 "effective CLI config does not select the first-party account route")
            providers = send("modelProvider/list", {}, 3)
            route = one((r for r in providers["data"] if r["id"] == "openai"), "missing first-party route")
            need(providers["defaultProviderId"] == "openai" and route["settings"]["type"] == "openai"
                 and route.get("baseUrl") is None, "effective provider is overridden")
            account = send("account/read", {"refreshToken": False}, 4)["account"]
            need(account and account["type"] == CODEX_SIGN_IN and account["planType"] in ("plus", "pro"),
                 "a first-party personal subscription is required")
            return account["planType"], send("account/rateLimits/read", {}, 5)
        except Empty as exc:
            raise CodexReadError("account API timed out") from exc
        except BrokenPipeError as exc:
            raise CodexReadError("account API closed before accepting a request") from exc
        finally:
            proc.kill()
            proc.wait(timeout=8)


def codex_credit_balance(credits):
    need(isinstance(credits, dict) and type(credits.get("hasCredits")) is bool
         and credits.get("unlimited") is False, "paid credit status is unknown")
    raw = credits.get("balance")
    if raw is None and not credits["hasCredits"]:
        return Decimal(0)
    need(isinstance(raw, str), "paid credit balance is unknown")
    try:
        amount = Decimal(raw)
    except InvalidOperation as exc:
        raise EvidenceError("paid credit balance is not numeric") from exc
    need(amount.is_finite() and amount >= 0 and (amount > 0) == credits["hasCredits"],
         "paid credit balance conflicts with provider status")
    return amount


def read_codex_limits(host):
    # Retry the read in place so the original balance and model attempt stay intact.
    for delay in (1, 2):
        try:
            return codex_limits(host)
        except CodexReadError:
            sleep(delay)
    return codex_limits(host)


def codex_account(host):
    plan, data = read_codex_limits(host)
    account = data.get("accountId")
    need(isinstance(account, str) and account.strip(), "provider did not identify the signed-in account")
    ordinary = data["rateLimits"]
    need(ordinary.get("limitId") == "codex" and ordinary.get("planType") == plan,
         "provider did not identify the account's ordinary quota")
    balance = codex_credit_balance(ordinary.get("credits"))
    pools = [ordinary, *(data.get("rateLimitsByLimitId") or {}).values()]
    for pool in pools:
        credits = pool.get("credits")
        need(credits is None or codex_credit_balance(credits) == balance,
             "provider returned inconsistent paid credit balances")
    return (account, plan, balance), data.get("ordinaryUsageAllowed"), pools


def codex_usage(host):
    account, allowed, pools = codex_account(host)
    need(allowed is True, "provider did not confirm ordinary included usage for the active account")
    windows = []
    for pool in pools:
        need(not pool.get("limitReachedType") and not pool.get("rateLimitReachedType")
             and pool.get("spendControlReached") is not True, "provider reported a usage limit")
        for key in ("primary", "secondary"):
            window = pool.get(key)
            if window:
                used = window["usedPercent"]
                need(type(used) is int and 0 <= used < 50, "included quota headroom is too low")
                windows.append({"pool": pool.get("limitId"), "window": key, "used_percent": used})
    need(pools[0].get("primary"), "no primary included quota window was returned")
    proof = {"plan": account[1], "ordinary_usage_allowed": True, "windows": windows}
    return account, proof


def codex_postflight(host, account, native_error=None):
    proof = {"observed": False, "paid_credit_balance_unchanged": False}
    try:
        observed, _, _ = codex_account(host)
        proof["observed"] = True
        proof["immediate_balance_unchanged"] = observed == account
        if observed == account and account[2] > 0:
            sleep(30)
            observed, _, _ = codex_account(host)
            proof["delayed_balance_unchanged"] = observed == account
        proof["paid_credit_balance_unchanged"] = observed == account
    except Exception as exc:
        proof["observation_error"] = type(exc).__name__
    after = host.save("usage-after.json", proof)
    if "observation_error" in proof:
        need(native_error is not None, "paid credit balance could not be confirmed after the probe")
    elif not proof["paid_credit_balance_unchanged"]:
        raise EvidenceError("account, plan or paid credit balance changed during the probe") from native_error
    return after


def codex(host, confirmed):
    account, baseline = codex_usage(host)
    before = host.save("usage-before.json", baseline)
    native_error = None
    try:
        events = host.run(
            *CODEX_ACCOUNT_ARGS, "-a", "never", "exec", "--ephemeral", "--json",
            "-s", "read-only", "-m", host.selected(), "--no-subagents",
            "--disable", "fast_mode", "--disable", "ultrafast_mode",
            "--disable", "shell_tool", "--disable", "unified_exec", "--disable", "multi_agent_v2",
            "-c", 'model_reasoning_effort=' + json.dumps(selected_effort(host)),
            "-c", 'web_search="disabled"',
            "-c", 'mcp_servers.mythify.enabled_tools=["doctor"]',
            "-c", 'mcp_servers.mythify.tools.doctor.approval_mode="approve"',
        )
    except Exception as exc:
        native_error = exc
        raise
    finally:
        after = codex_postflight(host, account, native_error)
    session = one((e["thread_id"] for e in events if e["type"] == "thread.started"), "no fresh native thread")
    need(events[-1]["type"] == "turn.completed", "native turn did not complete")
    call = one((e["item"] for e in events if e["type"] == "item.completed" and e["item"]["type"] == "mcp_tool_call"),
               "expected one native MCP call")
    need((call["server"], call["tool"], call["status"], call["arguments"])
         == ("mythify", "doctor", "completed", ARGS), "wrong native doctor call")
    return host.receipt(session, call["result"], "OpenAI " + baseline["plan"].capitalize(), before, after)


def antigravity_usage(host, name):
    report = host.json(host.exe, "usage", "--json")
    need(report["status"] == "SUCCESS" and report.get("num_turns") == 0, "included quota API unavailable")
    groups = report["command"]["data"]["groups"]
    buckets = [b for group in groups for b in group["buckets"]]
    need(buckets and all(type(b["remaining_fraction"]) in (float, int)
         and 0.25 < b["remaining_fraction"] <= 1 for b in buckets), "included quota headroom is too low")
    return host.save(name, [{"window": b["id"], "remaining": b["remaining_fraction"]} for b in buckets])


def antigravity(host, confirmed):
    before = antigravity_usage(host, "usage-before.json")
    events = host.run("--model", host.selected(), "--mode", "plan", "--print-timeout", "100s",
                      "--settings", '{"useG1Credits":false}', "--disable-slash-commands",
                      "--output-format", "stream-json", "-p")
    call = one((e["step_update"] for e in events if e.get("step_update", {}).get("tool_name") == "call_mcp_tool"
                and e["step_update"]["state"] == "DONE"), "expected one native MCP call")
    need(call["tool_info"]["parameters"] == {"ServerName": "mythify", "ToolName": "doctor", "Arguments": ARGS},
         "wrong native doctor call")
    result = events[-1]["result"]
    session = str(UUID(result["conversation_id"]))
    index = call["step_index"]
    need(result["status"] == "SUCCESS" and call["conversation_id"] == session and type(index) is int and index >= 0,
         "native result disagrees with its session")
    brain = Path(host.settings["brain"]).expanduser()
    raw = (brain / session / ".system_generated/steps" / str(index) / "output.txt").read_text(encoding="utf-8")
    after = antigravity_usage(host, "usage-after.json")
    return host.receipt(session, raw, "Antigravity included quota", before, after)


def opencode(host, confirmed):
    def api(name):
        response = host.json(host.exe, "api", name, "-H", "x-opencode-directory:" + str(host.project))
        need(Path(response["location"]["directory"]).resolve() == host.project, "CLI selected a different project")
        return response["data"]

    model = host.selected()
    provider = one(api("provider.list"), "expected only the existing coding plan provider")
    models = [s for s in api("model.list") if s["id"] == model and s["providerID"] == CODING_PROVIDER]
    selected = one(models, "the selected model is missing from the coding plan")
    need(provider["id"] == CODING_PROVIDER and provider["settings"]["baseURL"] == CODING_ENDPOINT
         and selected["settings"]["baseURL"] == CODING_ENDPOINT and selected["enabled"] is True
         and selected["status"] == "active", "the provider is not using the included coding endpoint")
    server = one((s for s in api("mcp.list") if s["name"] == "mythify"), "missing native MCP registration")
    need(server["status"]["status"] == "connected", "native MCP connection needs reconnecting")
    before = host.save("usage-before.json", {"provider": CODING_PROVIDER, "endpoint": CODING_ENDPOINT})
    selection = f"{CODING_PROVIDER}/{model}#{selected_effort(host)}"
    events = host.run("run", "--model", selection, "--agent", "plan", "--format", "json")
    return opencode_evidence(host, events, model, before)


def opencode_evidence(host, events, model, before):
    session = one({e["sessionID"] for e in events}, "expected one native session")
    need(isinstance(session, str) and session.startswith("ses_") and session[4:].isalnum(),
         "invalid native session ID")
    saved = host.json(host.exe, "session", "export", session)
    info = saved["info"]
    need(info["outcome"] == "succeeded" and info["cost"] == 0
         and info["model"]["providerID"] == CODING_PROVIDER and info["model"]["id"] == model,
         "native session failed or did not use the included coding plan at zero cost")
    call = {"tool": "mythify.doctor", "input": ARGS, "status": "completed"}
    recorded = [p["state"] for m in saved["messages"] if m["type"] == "assistant"
                for p in m["content"] if p["type"] == "tool"]
    reply = one((s for s in recorded if s.get("metadata", {}).get("toolCalls") == [call]),
                "expected one native doctor result in the saved session")
    need(not reply["metadata"].get("error"), "native doctor failed")
    streamed = one((e["part"]["state"] for e in events if e["type"] == "tool_use"
                    and e["part"]["state"].get("metadata", {}).get("metadata", {}).get("toolCalls") == [call]),
                   "native doctor event missing from the stream")
    raw = reply["content"][0]["text"]
    need(streamed["output"] == raw, "native doctor event differs from the saved session")
    after = host.save("usage-after.json", {"provider": CODING_PROVIDER, "cost": info["cost"]})
    return host.receipt(session, raw, "Z.ai Coding Lite", before, after)


def t3(host, confirmed):
    data = HOME / ".t3/userdata"
    plan, account = claude_plan(host, "claude")
    before = confirmed(account)
    instance = read_json(data / "settings.json")["providerInstances"][CLAUDE_INSTANCE]
    launch = shlex.split(instance["config"].get("launchArgs", ""))
    need(instance["driver"] == CLAUDE_INSTANCE and instance.get("enabled", True) is True
         and instance["config"].keys() <= {"launchArgs"}
         and (not launch or (len(launch) == 2 and launch[0] == "--append-system-prompt")),
         "T3 provider has a different executable, account or environment")
    saved_env = read_json(data / "shell-environment-cache.json")["environment"]
    need(isinstance(saved_env, dict) and not any(key.startswith(CLAUDE_OVERRIDES) for key in saved_env),
         "T3's provider environment has billing or account overrides")
    runtime = read_json(data / "server-runtime.json")
    need(runtime["host"] in ("127.0.0.1", "::1") and
         host.call(host.exe, "--version").strip().endswith("v" + runtime["serverVersion"]),
         "T3 needs a CLI that matches the local server version")
    host.json(host.exe, "thread", "list", "--project", str(host.project), "--json")
    reply = host.run("thread", "start", "--provider", CLAUDE_INSTANCE, "--model", host.selected(),
                     "--option", "effort=" + selected_effort(host), "--title", "Mythify live MCP release check",
                     "--wait", "--json", str(host.project), lines=False)
    return t3_evidence(host, data, reply, plan, before)


def t3_evidence(host, data, reply, plan, before):
    session = reply["threadId"]
    bare = session.removeprefix("mcp:")
    need(str(UUID(bare)) == bare and reply["status"] == "completed", "invalid or incomplete native thread")
    with sqlite3.connect((data / "statev2.sqlite").as_uri() + "?mode=ro", uri=True) as db:
        row = one(db.execute(
            "SELECT run_id, status FROM orchestration_v2_projection_runs "
            "WHERE thread_id=? AND provider_instance_id=?",
            (session, CLAUDE_INSTANCE),
        ), "expected one fresh run on the selected provider")
        need(row == (reply["runId"], "completed"), "native thread run did not complete")
        items = [json.loads(r[0]) for r in db.execute(
            "SELECT payload_json FROM orchestration_v2_projection_turn_items "
            "WHERE thread_id=? AND run_id=? AND type='dynamic_tool'", (session, row[0]),
        )]
    call = one((e for e in items if e.get("toolName") == PROBE_TOOL), "expected one native doctor result")
    need(call["toolSource"]["key"] == "mcp:mythify" and call["input"] == ARGS, "wrong native doctor call")
    log = data / "logs/provider" / f"events.{session.replace(':', '-')}.log"
    events = [json.loads(line.split("NTIVE: ", 1)[1]).get("event", {}).get("payload", {})
              for line in log.read_text(encoding="utf-8").splitlines() if "NTIVE: {" in line]
    after = host.save("usage-after.json", no_overage(events))
    return host.receipt(session, call["output"], plan + " via T3", before, after)


ADAPTERS = {
    "claude": claude, "codex": codex, "cursor": cursor,
    "agy": antigravity, "opencode": opencode, "t3": t3,
}
