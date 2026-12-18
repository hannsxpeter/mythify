"""Exercise current evidence and read-only continuation in a disposable project."""

import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import warm_cli  # noqa: E402


class AttentionCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "project"
        self.root.mkdir()
        self.home = Path(tmp.name) / "home"
        self.home.mkdir()
        self.state = self.root / ".mythify"
        self.env = dict(os.environ)
        for key in ("MYTHIFY_DIR", "MYTHIFY_REQUIRE_VERIFIED_STEP", "MYTHIFY_RISK_GATE"):
            self.env.pop(key, None)
        self.env.update(HOME=str(self.home), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.run_cli("init")
        self.verifier = shlex.quote(sys.executable) + " check.py"

    def run_cli(self, *args, code=0):
        result = warm_cli.run(list(args), cwd=str(self.root), env=self.env, timeout=120)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def view(self, *args):
        return json.loads(self.run_cli(*args, "--json"))

    def snapshot(self):
        return {path: path.read_bytes() for path in self.state.rglob("*") if path.is_file()}

    def set_check(self, code):
        (self.root / "check.py").write_text("raise SystemExit({0})\n".format(code))

    def start(self, campaign=False):
        step = {"title": "Prove repair", "success_criteria": "repair check passes",
                "verify_command": self.verifier}
        if campaign:
            self.run_cli("campaign", "start", "Deliver", "--tasks", json.dumps([step]))
        else:
            self.run_cli("plan", "create", "Deliver", "--steps", json.dumps([step]))
        self.run_cli("step", "1", "in_progress")

    def test_status_and_next_use_the_relevant_failure_until_fixed(self):
        self.start()
        self.set_check(7)
        self.run_cli("plan", "verify", "1", code=2)
        failed = json.loads((self.state / "verifications.jsonl").read_text().splitlines()[-1])
        self.run_cli("verify", "run", shlex.quote(sys.executable) + ' -c "print(6)"')
        before = self.snapshot()

        status = self.view("status")["task_attention"]
        self.assertEqual(status["evidence_ids"], [failed["id"]])
        self.assertEqual(status["criteria"], "repair check passes")
        self.assertEqual(status["plan"], "deliver")
        self.assertEqual(status["step"], 1)
        self.assertEqual(status["action"], "recover")
        next_packet = self.view("prompt", "next")
        self.assertEqual(next_packet["selected_kind"], "failure")
        self.assertEqual(next_packet["task_attention"], status)
        self.assertEqual(self.view("route", "Where did we stop?")["task_attention"], status)
        self.assertEqual(self.view("route", "Keep going")["task_attention"], status)
        self.assertEqual(self.snapshot(), before)

        self.set_check(0)
        self.run_cli("plan", "verify", "1")
        current = self.view("prompt", "next")
        self.assertNotEqual(current["selected_kind"], "failure")
        self.assertEqual(current["task_attention"]["action"], "complete")
        self.assertNotEqual(current["task_attention"]["fingerprint"], status["fingerprint"])
        self.assertNotIn(failed["id"], current["task_attention"]["evidence_ids"])

    def start_other_step(self):
        steps = json.dumps([{"title": "Use the same check", "verify_command": self.verifier}])
        self.run_cli("plan", "create", "Other", "--steps", steps)
        self.run_cli("step", "1", "in_progress", "--plan", "other")

    def test_strict_step_keeps_its_own_evidence_and_source_revision(self):
        self.set_check(0)
        (self.root / ".gitignore").write_text(".mythify/\n")
        for args in (
            ("init", "-q"),
            ("add", ".gitignore", "check.py"),
            ("-c", "user.email=tests@example.test", "-c", "user.name=Tests", "commit", "-qm", "initial"),
        ):
            subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True, capture_output=True)
        self.start(campaign=True)
        self.run_cli("plan", "verify", "1", "--plan", "deliver")
        first = self.view("status")["task_attention"]
        self.assertEqual(first["action"], "complete")

        (self.root / "check.py").write_text("# source changed after the pass\nraise SystemExit(0)\n")
        self.start_other_step()
        self.run_cli("plan", "verify", "1", "--plan", "other")
        self.run_cli("plan", "switch", "deliver")
        before = self.snapshot()

        current = self.view("status")["task_attention"]
        self.assertEqual(current["reason"], "evidence_stale")
        self.assertEqual(current["evidence_ids"], first["evidence_ids"])
        self.run_cli("campaign", "advance", "--result", "another step passed", code=1)
        self.assertEqual(self.snapshot(), before)

    def test_strict_step_needs_its_own_green_after_a_later_cross_step_red(self):
        self.set_check(0)
        self.start(campaign=True)
        self.run_cli("plan", "verify", "1", "--plan", "deliver")
        self.start_other_step()
        self.set_check(7)
        self.run_cli("plan", "verify", "1", "--plan", "other", code=2)
        ledger = self.state / "verifications.jsonl"
        red = json.loads(ledger.read_text().splitlines()[-1])
        self.set_check(0)
        self.run_cli("plan", "verify", "1", "--plan", "other")
        self.run_cli("plan", "switch", "deliver")
        before = self.snapshot()

        current = self.view("status")["task_attention"]
        self.assertEqual(current["reason"], "verifier_failed")
        self.assertEqual(current["evidence_ids"], [red["id"]])
        self.run_cli("campaign", "advance", "--result", "another step passed", code=1)
        self.assertEqual(self.snapshot(), before)

        self.run_cli("plan", "verify", "1", "--plan", "deliver")
        green = json.loads(ledger.read_text().splitlines()[-1])
        self.assertEqual(self.view("status")["task_attention"]["evidence_ids"], [green["id"]])
        self.run_cli("campaign", "advance", "--result", "current step passed")

    def test_unrelated_question_stays_direct_during_an_active_failure(self):
        self.start()
        self.set_check(7)
        self.run_cli("plan", "verify", "1", code=2)
        before = self.snapshot()

        route = self.view("route", "What is the next prime after 17?")
        self.assertEqual(route["route"], "direct")
        self.assertIsNone(route.get("task_attention"))
        self.assertEqual(self.snapshot(), before)

    def test_project_catch_up_is_read_only_and_narrowly_routed(self):
        self.start()
        before = self.snapshot()
        for prompt in ("Catch up", "Catch me up", "Catch us up on this project",
                       "Where did we stop?", "Where did we leave off?"):
            with self.subTest(prompt=prompt):
                route = self.view("route", prompt)
                self.assertEqual(route["route"], "handoff")
                self.assertEqual(route["next_command"], "mythify status --brief")
                self.assertEqual(route["state_writes"], [])
                self.assertEqual(route["task_attention"]["plan"], "deliver")
        route = self.view("route", "Project status")
        self.assertEqual(route["next_command"], "mythify status")
        self.assertEqual(route["state_writes"], [])
        for unrelated in ("Can you catch me up on astronomy?", "How can I catch up with friends?"):
            self.assertIsNone(self.view("route", unrelated)["task_attention"])
        self.assertEqual(self.snapshot(), before)

    def test_campaign_attention_changes_with_evidence_only(self):
        self.start(campaign=True)
        self.set_check(7)
        initial = self.view("campaign", "prompt")["task_attention"]
        self.assertEqual(initial["action"], "verify")
        self.run_cli("plan", "verify", "1", code=2)
        failed = self.view("campaign", "prompt")["task_attention"]
        self.assertEqual(failed["action"], "recover")
        self.assertNotEqual(failed["fingerprint"], initial["fingerprint"])
        self.run_cli("verify", "run", shlex.quote(sys.executable) + ' -c "print(6)"')
        self.assertEqual(self.view("campaign", "prompt")["task_attention"], failed)
        status = self.view("campaign", "status")
        self.assertEqual(status["task_attention"], failed)

    def test_watch_emits_evidence_changes_only_when_they_affect_the_step(self):
        self.start(campaign=True)
        self.set_check(7)
        cli = Path(__file__).resolve().parents[1] / "scripts" / "mythify.py"
        process = subprocess.Popen(
            [sys.executable, str(cli), "campaign", "watch", "--interval", "0.05",
             "--max-iterations", "40"], cwd=self.root, env=self.env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            first = []
            for line in process.stdout:
                first.append(line)
                if line.startswith("Guardrail:"):
                    break
            self.assertIn("Action: verify.", "".join(first))
            self.run_cli("plan", "verify", "1", code=2)
            self.run_cli("verify", "run", shlex.quote(sys.executable) + ' -c "print(6)"')
            before = self.snapshot()
            output, errors = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, errors)
            self.assertEqual(output.count("Campaign: deliver"), 1)
            self.assertIn("Action: recover.", output)
            self.assertEqual(self.snapshot(), before)
        finally:
            if process.poll() is None:
                process.kill()
            process.communicate()

    def test_resume_respects_unresolved_human_map_ticket(self):
        self.start()
        self.set_check(7)
        self.run_cli("plan", "verify", "1", code=2)
        self.run_cli("map", "create", "Decide repair boundary")
        self.run_cli("map", "ticket", "Approve repair boundary", "--type", "grilling")
        before = self.snapshot()

        route = self.view("route", "Keep going")
        self.assertEqual(route["route"], "map")
        self.assertIn("human decision", route["reason"])
        self.assertIsNone(route["task_attention"])
        packet = self.view("prompt", "next")
        self.assertEqual(packet["selected_kind"], "map")
        self.assertIsNone(packet["task_attention"])
        self.assertEqual(self.snapshot(), before)

    def test_repeated_step_failures_keep_the_recovery_guard(self):
        self.start()
        self.set_check(7)
        self.run_cli("plan", "verify", "1", code=2)
        self.run_cli("plan", "verify", "1", code=2)
        packet = self.view("prompt", "next")
        self.assertEqual(packet["selected_kind"], "failure")
        self.assertEqual(packet["context"]["failed_command_streak"], 2)
        self.assertIn("2 consecutive", packet["next_prompt"])
        self.assertIn("success criterion", packet["next_prompt"])
        self.assertNotIn("Verifier to rerun", packet["next_prompt"])

    def test_resume_language_targets_this_plan_only(self):
        self.start()
        before = self.snapshot()
        for prompt in ("I want you to keep going on this plan", "Could you continue with this project?"):
            route = self.view("route", prompt)
            self.assertEqual(route["route"], "handoff")
            self.assertEqual(route["task_attention"]["plan"], "deliver")
            self.assertNotIn("plan create", route["next_command"])
        for prompt in ("Continue the story about space", "Can you keep going on your cycling route?"):
            self.assertIsNone(self.view("route", prompt)["task_attention"])
        self.assertEqual(self.snapshot(), before)

    def test_resume_scopes_standalone_failure_and_stopped_outcome_separately(self):
        self.run_cli("verify", "run", shlex.quote(sys.executable) + ' -c "raise SystemExit(7)"', code=2)
        standalone = self.view("route", "Keep going")
        self.assertEqual(standalone["route"], "failure_recovery")

        self.set_check(7)
        self.run_cli("outcome", "start", "Bounded attempt", "--success", "check passes",
                     "--verify", self.verifier, "--max-iterations", "1")
        self.run_cli("outcome", "check", code=2)
        route = self.view("route", "Keep going")
        self.assertEqual(route["next_command"], "mythify outcome status bounded-attempt")
        self.assertEqual(route["state_writes"], [])
        packet = self.view("prompt", "failure")
        self.assertNotIn("Verifier to rerun", packet["next_prompt"])
        self.assertIn("outcome status bounded-attempt", packet["next_prompt"])
        packet = self.view("prompt", "next")
        self.assertEqual(packet["selected_kind"], "handoff")
        self.assertIn("iteration budget exhausted", packet["next_prompt"])

    def test_investigation_and_optimization_suggest_different_evidence(self):
        investigation = self.view("route", "Investigate why the report is slow")
        optimization = self.view("route", "Optimize report latency")
        self.assertEqual(investigation["route"], "direct")
        self.assertEqual(investigation["state_writes"], [])
        self.assertIn("citing", investigation["next_command"])
        self.assertIn("suspected cause", investigation["verification_strategy"])
        repair = self.view("route", "Investigate and fix why the report is slow")
        self.assertEqual(repair["route"], "plan")
        self.assertIn("plan create", repair["next_command"])
        self.assertIn("same workload", optimization["verification_strategy"])


if __name__ == "__main__":
    unittest.main()
