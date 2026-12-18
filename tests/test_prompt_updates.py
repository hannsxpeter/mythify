"""Black-box checks for named attention and prompt cursors."""

import json
import os
import tempfile
import unittest
from pathlib import Path

import warm_cli


class TestPromptUpdates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.state = self.root / ".mythify"
        self.run_cli("init")
        self.run_cli("campaign", "start", "Check output", "--name", "demo",
                     "--verify", "test -s result")
        self.run_cli("step", "1", "in_progress")

    def run_cli(self, *args, code=0):
        env = dict(os.environ, MYTHIFY_DIR=str(self.state), HOME=str(self.root))
        result = warm_cli.run(list(args), cwd=str(self.root), env=env, timeout=20)
        self.assertEqual(result.returncode, code, (args, result.stdout, result.stderr))
        return result.stdout

    def snapshot(self):
        return {p.relative_to(self.root): (p.stat().st_mtime_ns, p.read_bytes())
                for p in self.state.rglob("*") if p.is_file()}

    def updates(self, *args, cursor="chat"):
        return json.loads(self.run_cli("prompt", "next", "--delta", "--cursor", cursor, "--json", *args))

    def test_baseline_then_quiet_then_only_relevant_changes(self):
        original = self.snapshot()
        self.run_cli("prompt", "next")
        self.run_cli("attention")
        self.assertEqual(self.snapshot(), original)
        self.run_cli("report", "--cursor", "chat", "--mark")
        report = self.state / "reports" / "chat.json"
        saved = report.read_bytes()
        baseline = self.updates()
        self.assertEqual(baseline["update"], "baseline")
        self.assertIn("Check output", baseline["next_prompt"])
        prev = self.snapshot()
        (self.root / "unrelated").write_text("unrelated")
        self.assertEqual(self.updates()["update"], "unchanged")
        self.assertEqual(self.run_cli("prompt", "next", "--delta", "--cursor", "chat"), "")
        self.assertEqual(self.snapshot(), prev)
        self.assertEqual(self.updates(cursor="phone")["update"], "baseline")
        self.run_cli("plan", "verify", "1", code=2)
        update = self.updates()
        self.assertEqual(update["update"], "delta")
        self.assertEqual(update["task_attention"]["action"], "recover")
        self.assertTrue(update["task_attention"]["evidence_ids"])
        self.assertNotIn("context", update)
        self.assertEqual(self.updates()["update"], "unchanged")
        self.run_cli("verify", "run", "test -d .mythify")
        self.assertEqual(self.updates()["update"], "unchanged")
        (self.root / "result").write_text("ok")
        self.run_cli("plan", "verify", "1")
        self.assertEqual(self.updates()["update"], "delta")
        self.assertEqual(report.read_bytes(), saved)
        self.assertEqual(self.updates("--reset")["update"], "baseline")

    def test_only_new_lessons_and_removals(self):
        self.run_cli("campaign", "learn", "Earlier instruction")
        self.updates()
        self.run_cli("campaign", "learn", "New instruction")
        packet = self.updates()
        self.assertEqual(packet["update"], "delta")
        self.assertIn("New instruction", packet["next_prompt"])
        self.assertNotIn("Earlier instruction", json.dumps(packet))
        (self.root / "result").write_text("ok")
        self.run_cli("plan", "verify", "1")
        run_id = json.loads((self.state / "verifications.jsonl").read_text().splitlines()[-1])["id"]
        self.run_cli("lesson", "add", "Check", "Inspect failure", "--plan", "demo",
                     "--step", "1", "--rule", "Test the output first", "--evidence", run_id,
                     "--status", "accepted")
        lesson = self.updates()
        self.assertIn("Test the output first", lesson["next_prompt"])
        lesson_id = lesson["lessons"][0]["id"]
        self.run_cli("lesson", "status", lesson_id, "disabled")
        self.assertIn(lesson_id, self.updates()["removed_lessons"])
        self.assertEqual(self.updates()["update"], "unchanged")

    def test_read_is_not_acknowledgement_and_stale_ack_is_refused(self):
        def inspect(*args, code=0):
            return self.run_cli("attention", "--cursor", "operator", "--json", *args, code=code)
        old = json.loads(inspect())
        self.assertFalse(old["acknowledged"])
        self.assertEqual(json.loads(inspect()), old)
        self.run_cli("plan", "verify", "1", code=2)
        inspect("--ack", old["fingerprint"], "--reason", "handled", code=1)
        issue = json.loads(inspect())
        inspect("--ack", issue["fingerprint"], "--reason", "reviewing this failure")
        self.assertTrue(json.loads(inspect())["acknowledged"])
        self.assertEqual(self.run_cli("attention", "--cursor", "operator"), "")
        self.assertNotEqual(self.run_cli("attention"), "")
        self.run_cli("verify", "gate", code=2)
        (self.root / "result").write_text("ok")
        self.run_cli("plan", "verify", "1")
        self.assertFalse(json.loads(inspect())["acknowledged"])

    def test_bad_options_and_untrusted_cursor(self):
        for args in [("--cursor", "unrequested"), ("--delta",), ("--reset",),
                     ("--delta", "--cursor", "../escape")]:
            self.run_cli("prompt", "next", *args, code=1)
        self.run_cli("attention", "--ack", "a", code=1)
        self.run_cli("attention", "--reason", "ignored", code=1)
        self.run_cli("attention", "--cursor", "../escape", code=1)
        outside = self.root / "elsewhere"
        outside.mkdir()
        path = self.state / "reports"
        if path.exists():
            path.rmdir()
        path.symlink_to(outside, target_is_directory=True)
        self.run_cli("prompt", "next", "--delta", "--cursor", "chat", code=1)
        self.assertEqual(list(outside.iterdir()), [])

    def test_turn_check_only_inspects_current_inputs_once(self):
        path = self.root / ".godplans" / "PLAN.mdx"
        path.parent.mkdir()
        path.write_text("---\nname: demo\nplan_version: 2\n---\n## Phase 1: A\n"
                        "- [x] GP-101 [W1.1] Read marker\n  - Acceptance: found\n"
                        "  - Verify: `test -s old`\n")
        self.run_cli("plan", "import", "--source", "godplans")
        self.run_cli("step", "1", "in_progress")
        args = ("attention", "--changes", "--cursor", "thread")
        self.assertEqual(self.run_cli(*args), "")
        initial = self.snapshot()
        path.write_text(path.read_text() + "\nAn unrelated note.\n")
        self.assertEqual(self.run_cli(*args), "")
        self.assertEqual(initial, self.snapshot())
        path.write_text(path.read_text().replace("-s old", "-s new"))
        issue = self.run_cli(*args)
        self.assertIn("GP-101", issue)
        self.assertIn("--refresh", issue)
        self.assertEqual(self.run_cli(*args), "")
        self.assertIn("GP-101", self.run_cli("attention"))
        path.write_text(path.read_text().replace("-s new", "-s latest"))
        self.assertIn("GP-101", self.run_cli(*args))
        self.assertEqual(self.run_cli(*args), "")

    def test_read_only_summary_preserves_damaged_state(self):
        (self.state / "memory.json").write_text("{broken")
        maps = self.state / "maps"
        maps.mkdir(exist_ok=True)
        (maps / "active").write_text("damaged")
        (maps / "damaged.json").write_text("{")
        before = self.snapshot()
        self.run_cli("route", "Where did we stop?")
        self.run_cli("status")
        self.assertEqual(self.snapshot(), before)

    def test_map_keeps_priority_for_delta_and_catch_up(self):
        self.run_cli("map", "create", "Choose scope")
        self.run_cli("map", "ticket", "Approve scope", "--type", "grilling")
        packet = self.updates()
        self.assertEqual(packet["selected_kind"], "map")
        self.assertIsNone(packet["task_attention"])
        self.assertTrue(json.loads(self.run_cli("status", "--brief", "--json"))["map"]["pending_human"])
        self.assertNotIn("plan verify", self.run_cli("status", "--brief"))
        self.run_cli("plan", "verify", "1", code=2)
        self.assertEqual(self.updates()["update"], "unchanged")

    def test_standalone_failure_and_recovery_change_the_prompt(self):
        (self.state / "plans" / "active").unlink()
        self.assertEqual(self.updates()["selected_kind"], "handoff")
        self.run_cli("verify", "run", "test -s other", code=2)
        self.assertEqual(self.updates()["selected_kind"], "failure")
        self.assertEqual(self.updates()["update"], "unchanged")
        (self.root / "other").write_text("ok")
        self.run_cli("verify", "run", "test -s other")
        self.assertEqual(self.updates()["selected_kind"], "handoff")

    def test_catch_up_shares_live_evidence_without_writes(self):
        self.run_cli("plan", "verify", "1", code=2)
        before = self.snapshot()
        route = json.loads(self.run_cli("route", "Catch me up", "--json"))
        self.assertEqual(route["next_command"], "mythify status --brief")
        self.assertEqual(route["state_writes"], [])
        brief = json.loads(self.run_cli("status", "--brief", "--json"))
        self.assertTrue(brief["read_only"])
        self.assertEqual(brief["task_attention"], json.loads(self.run_cli("attention", "--json")))
        self.assertIn("Read-only", self.run_cli("status", "--brief"))
        self.assertEqual(brief["task_attention"]["reason"], "verifier_failed")
        self.assertEqual(self.snapshot(), before)
