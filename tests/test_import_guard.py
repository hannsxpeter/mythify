"""An imported task's current definition controls execution and completion."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import warm_cli


class TestImportGuard(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name) / "project"
        self.root.mkdir()
        self.state = self.root / ".mythify"
        self.plan_path = self.state / "plans" / "imported.json"
        self.ledger = self.state / "verifications.jsonl"
        self.old_command = "printf old >> executions && test -s old"
        self.new_command = "printf new >> executions && test -s new"
        self.criteria = "The expected file is nonempty."
        self.artifact = self.root.parent / "requirements.md"
        home = self.root.parent / "home"
        home.mkdir()
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(HOME=str(home), MYTHIFY_DIR=str(self.state),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        for key in ("MYTHIFY_DISABLE_RUN", "MYTHIFY_REQUIRE_VERIFIED_STEP"):
            self.env.pop(key, None)
        for name in ("old", "new"):
            (self.root / name).write_text(name, encoding="utf-8")

    def cli(self, *args, status=0, cwd=None, **environ):
        result = warm_cli.run(list(args), cwd=str(cwd or self.root),
                              env={**self.env, **environ}, timeout=30)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True)

    def artifact_task(self, source_id="GP-101", *, command=None, acceptance=None, prefix=""):
        return (
            f"{prefix}- [x] {source_id} Check fixture{'~~' if prefix else ''}\n"
            f"  - Acceptance: {self.criteria if acceptance is None else acceptance}\n"
            f"  - Verify: `{self.old_command if command is None else command}`\n"
        )

    def seed(self, kind="godplans", text=None):
        self.artifact.write_text(text or self.artifact_task(), encoding="utf-8")
        self.cli("plan", "import", str(self.artifact), "--source", kind, "--name", "imported")

    def plan(self):
        return json.loads(self.plan_path.read_text(encoding="utf-8"))

    def test_checked_task_blocks_old_green_path_and_refreshes_without_execution(self):
        self.seed()
        self.cli("plan", "verify", "1")
        self.cli("plan", "create", "Another plan", "--name", "other")
        self.artifact.write_text(self.artifact_task(command=self.new_command), encoding="utf-8")
        before = self.plan_path.read_bytes()
        check = self.cli("verify", "gate", "--plan", "imported", "--json", status=2)
        self.assertIn("verify_command", check.stderr)
        self.cli("plan", "verify", "1", "--plan", "imported", "--reuse", status=1)
        self.cli("step", "1", "completed", "old green", "--plan", "imported", status=1,
                 MYTHIFY_REQUIRE_VERIFIED_STEP="0")
        self.assertEqual(self.plan_path.read_bytes(), before)
        self.assertEqual((self.root / "executions").read_text(encoding="utf-8"), "old")

        ledger = self.ledger.read_bytes()
        upstream = self.artifact.read_bytes()
        self.cli("plan", "import", "--refresh", "--plan", "imported")
        self.assertEqual(self.artifact.read_bytes(), upstream)
        self.assertEqual(self.ledger.read_bytes(), ledger)
        self.assertEqual({p.stem for p in self.plan_path.parent.glob("*.json")}, {"imported", "other"})
        self.assertEqual((self.plan_path.parent / "active").read_text().strip(), "other")
        step = self.plan()["steps"][0]
        self.assertEqual((step["id"], step["source_id"], step["status"], step["verify_command"]),
                         (1, "GP-101", "in_progress", self.new_command))
        self.cli("step", "1", "completed", "old green", "--plan", "imported", status=1,
                 MYTHIFY_REQUIRE_VERIFIED_STEP="0")
        self.cli("plan", "verify", "1", "--plan", "imported")
        self.cli("step", "1", "completed", "current evidence", "--plan", "imported")
        self.assertEqual((self.root / "executions").read_text(encoding="utf-8"), "oldnew")

    def test_lesson_requires_live_task_even_before_refresh(self):
        self.seed()
        self.cli("plan", "verify", "1")
        run = json.loads(self.ledger.read_text().splitlines()[-1])
        self.assertEqual(run["import_revision"], self.plan()["steps"][0]["import_revision"])
        add = ("lesson", "add", "Old task", "Check old output", "--status", "accepted",
               "--plan", "imported", "--step", "1", "--evidence", run["id"])
        self.cli(*add)
        updates = ("prompt", "next", "--delta", "--cursor", "test", "--json")
        lesson, = json.loads(self.cli(*updates).stdout)["lessons"]
        self.artifact.write_text(self.artifact_task(acceptance="different"), encoding="utf-8")
        self.assertIn(lesson["id"], json.loads(self.cli(*updates).stdout)["removed_lessons"])
        self.cli(*add, status=1)
        self.cli("plan", "import", "--refresh")
        self.cli(*add, status=1)

    def test_pending_gate_and_ignored_waiver_explain_the_block(self):
        self.seed()
        self.artifact.write_text(self.artifact_task(command=self.new_command), encoding="utf-8")
        gate = self.cli("verify", "gate", status=2)
        self.assertIn("Imported requirement", gate.stderr)
        self.assertNotIn("work in flight", gate.stderr)
        self.cli("plan", "import", "--refresh")
        refused = self.cli("step", "1", "completed", "unchanged", status=1,
                           MYTHIFY_REQUIRE_VERIFIED_STEP="0")
        self.assertIn("Imported steps require executed evidence", refused.stderr)
        self.assertEqual(self.plan()["steps"][0]["status"], "pending")

    def test_criteria_edit_requires_new_execution_even_for_identical_reuse_key(self):
        self.git("init", "-q")
        for name in ("old", "new", "executions", ".mythify"):
            with (self.root / ".git" / "info" / "exclude").open("a") as handle:
                handle.write(name + "\n")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "--allow-empty", "-qm", "baseline")
        self.seed()
        self.cli("plan", "verify", "1")
        self.artifact.write_text(self.artifact_task(acceptance="New definition."), encoding="utf-8")
        self.cli("step", "1", "completed", "old evidence", status=1)
        self.cli("plan", "import", "--refresh")
        self.cli("step", "1", "completed", "old evidence", status=1)
        self.cli("plan", "verify", "1", "--reuse")
        runs = [json.loads(line) for line in self.ledger.read_text().splitlines()]
        self.assertEqual(runs[0]["provenance"], runs[-1]["provenance"])
        self.assertNotIn("reused_from", runs[-1])
        self.assertEqual((self.root / "executions").read_text(encoding="utf-8"), "oldold")
        self.cli("step", "1", "completed", "current evidence")

    def test_checked_audit_task_and_unrelated_edits(self):
        source_id = "GA-101"
        self.seed("godaudits", self.artifact_task(source_id) + self.artifact_task("GA-102"))
        self.cli("plan", "verify", "1")
        self.artifact.write_text(
            self.artifact_task(source_id).replace("[x]", "[ ]")
            + self.artifact_task("GA-102", command=self.new_command), encoding="utf-8")
        self.cli("verify", "gate")
        self.cli("step", "1", "completed", "current evidence")
        self.cli("campaign", "start", "Continue audit", "--plan", "imported")
        self.cli("plan", "verify", "2", status=1)
        self.cli("plan", "import", "--refresh")
        self.cli("plan", "verify", "2")
        self.artifact.write_text(
            self.artifact_task(source_id) + self.artifact_task("GA-102"), encoding="utf-8")
        self.cli("campaign", "advance", "--result", "superseded evidence", status=1)

    def test_completed_nonordered_step_can_be_refreshed_without_duplicate_progress(self):
        self.seed()
        self.cli("plan", "verify", "1")
        self.cli("step", "1", "completed", "original result")
        self.artifact.write_text(self.artifact_task(command=self.new_command), encoding="utf-8")
        self.cli("verify", "gate", status=2)
        self.cli("plan", "import", "--refresh", "--step", "1")
        step = self.plan()["steps"][0]
        self.assertEqual(step["status"], "pending")
        self.assertEqual(step["previous_import_completions"][0]["result"], "original result")
        self.cli("step", "1", "completed", "outdated", status=1)
        self.cli("plan", "verify", "1")
        self.cli("step", "1", "completed", "new result")
        self.cli("verify", "gate")

    def test_completed_ordered_step_keeps_checkpoint_and_reports_drift(self):
        self.seed()
        self.cli("campaign", "start", "Start ordered", "--plan", "imported", "--ordered")
        self.cli("plan", "verify", "1")
        self.cli("campaign", "advance", "--result", "original result")
        initial = self.plan_path.read_bytes()
        self.artifact.write_text(self.artifact_task(command=self.new_command), encoding="utf-8")
        result = self.cli("verify", "gate", status=2)
        self.assertIn("--human-input", result.stderr)
        self.cli("plan", "import", "--refresh", "--step", "1", status=1)
        self.assertEqual(self.plan_path.read_bytes(), initial)

    def test_ordered_recovery_reopens_affected_suffix_after_scoped_human_authorization(self):
        self.git("init", "-q")
        (self.root / ".git" / "info" / "exclude").write_text(".mythify\n", encoding="utf-8")
        (self.root / "allowed").mkdir()
        (self.root / "allowed" / "fixture").write_text("baseline", encoding="utf-8")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "baseline")
        command = "test -s allowed/fixture"
        tasks = "".join(self.artifact_task(f"GP-{i}", command=command) for i in range(101, 104))
        self.seed(text=tasks)
        self.cli("plan", "add-step", "Manually verify final scope", "--verify", command)
        self.cli("campaign", "start", "Start ordered", "--plan", "imported", "--allowed-paths", "allowed")
        for number in range(1, 4):
            approval = []
            if number == 2:
                self.cli("step", "2", "in_progress")
                (self.root / "allowed" / "auth.py").write_text("credential policy", encoding="utf-8")
                self.cli("review", "round", "initial-risk", "--clean")
                approval = ["--human-input", "Approve the original auth change"]
            self.cli("plan", "verify", str(number))
            self.cli("campaign", "advance", "--result", f"original result {number}", *approval)
        self.cli("plan", "verify", "4")
        original = self.plan()
        checkpoint = original["campaign"]["scope"]["checkpoint"]
        self.artifact.write_text(tasks.replace(
            self.artifact_task("GP-102", command=command),
            self.artifact_task("GP-102", command="test -r allowed/fixture"),
        ), encoding="utf-8")
        args = ("plan", "import", "--refresh", "--step", "2")
        self.cli(*args, status=1)
        self.cli(*args, "--human-input", " ", status=1)
        self.cli("plan", "import", "--refresh", "--human-input", "Confirm", status=1)
        for path in (self.root / "outside", self.root / "allowed" / "uncheckpointed"):
            path.write_text("current edits", encoding="utf-8")
            self.cli(*args, "--human-input", "Reopen tasks 2 through 4", status=1)
            self.assertEqual(self.plan(), original)
            path.unlink()
        ledger = self.ledger.read_bytes()
        artifact = self.artifact.read_bytes()
        self.cli(*args, "--human-input", "Reopen tasks 2 through 4")
        self.assertEqual(self.ledger.read_bytes(), ledger)
        self.assertEqual(self.artifact.read_bytes(), artifact)
        renewed = self.plan()
        self.assertEqual(renewed["steps"][0], original["steps"][0])
        self.assertEqual([step["status"] for step in renewed["steps"]],
                         ["completed", "pending", "pending", "pending"])
        self.assertEqual(renewed["campaign"]["scope"]["checkpoint"], checkpoint)
        self.assertEqual(renewed["campaign"]["import_recoveries"][-1]["human_input"],
                         "Reopen tasks 2 through 4")
        self.assertEqual(renewed["steps"][1]["previous_import_completions"][-1]["result"],
                         "original result 2")
        self.assertEqual(renewed["steps"][3]["previous_import_attempts"][-1]["status"], "in_progress")
        self.assertNotIn("verification_attempt", renewed["steps"][3])
        self.assertNotIn("human_input", renewed["steps"][1])
        self.assertEqual(renewed["steps"][1]["recovery_risk_paths"], ["allowed/auth.py"])
        self.cli("plan", "verify", "3", status=1)
        for number in range(2, 5):
            self.cli("step", str(number), "in_progress")
            self.cli("campaign", "advance", "--result", "obsolete evidence", status=1)
            self.cli("plan", "verify", str(number), "--reuse")
            self.assertNotIn("reused_from", json.loads(self.ledger.read_text().splitlines()[-1]))
            approval = []
            if number == 2:
                refused = self.cli("campaign", "advance", "--result", "prior approval", status=1,
                                   MYTHIFY_RISK_GATE="0")
                self.assertIn("--human-input", refused.stderr)
                approval = ["--human-input", "Approve auth after re-verification"]
            self.cli("campaign", "advance", "--result", f"current result {number}", *approval)
        self.assertNotIn("recovery_risk_paths", self.plan()["steps"][1])
        self.cli("verify", "gate")

    def test_nonordered_retired_completion_requires_explicit_skip_or_upstream_resolution(self):
        for replacement in (self.artifact_task("GP-1010"), self.artifact_task(prefix="~~"),
                            self.artifact_task(command="")):
            with self.subTest(replacement=replacement):
                self.seed()
                slug = (self.state / "plans" / "active").read_text().strip()
                self.cli("plan", "verify", "1")
                self.cli("step", "1", "completed", "original result")
                self.artifact.write_text(replacement, encoding="utf-8")
                blocked = self.cli("verify", "gate", status=2)
                self.assertIn(f"mythify step 1 skipped --plan {slug}", blocked.stderr)
                self.assertIn("owner", blocked.stderr)
                self.cli("plan", "import", "--refresh", "--step", "1", status=1)
                self.cli("step", "1", "skipped", "Owner retired the source task")
                self.cli("verify", "gate")

    def test_source_paths_are_relative_to_project_when_run_from_subdirectory(self):
        subdir = self.root / "src"
        subdir.mkdir()
        self.artifact = self.root / ".godplans" / "PLAN.mdx"
        self.artifact.parent.mkdir()
        command = "test -s ../old"
        self.seed(text=self.artifact_task(command=command))
        self.assertEqual(self.plan()["source"]["path"], ".godplans/PLAN.mdx")
        self.cli("plan", "import", "--source", "godplans", cwd=subdir, status=1)
        self.cli("plan", "verify", "1", cwd=subdir)
        self.cli("step", "1", "completed", "current evidence", cwd=subdir)
        self.artifact.write_text(self.artifact_task(command=command, acceptance="Edited"),
                                 encoding="utf-8")
        self.cli("plan", "import", "--refresh", "--step", "1", cwd=subdir)
        self.assertEqual(self.plan()["steps"][0]["success_criteria"], "Edited")

    def test_custom_state_directory_source_is_stable_from_subdirectory(self):
        state = self.root.parent / "custom-state"
        subdir = self.root / "src"
        subdir.mkdir()
        self.artifact = self.root / "PLAN.mdx"
        self.artifact.write_text(self.artifact_task(), encoding="utf-8")
        self.cli("plan", "import", "PLAN.mdx", "--name", "imported", MYTHIFY_DIR=str(state))
        self.cli("verify", "gate", cwd=subdir, MYTHIFY_DIR=str(state))
        plan = json.loads((state / "plans" / "imported.json").read_text(encoding="utf-8"))
        source = Path(plan["source"]["path"])
        self.assertTrue(source.is_absolute())
        self.assertTrue(source.samefile(self.artifact))

    def test_ambiguous_refresh_requires_step_selection(self):
        self.seed(text=self.artifact_task() + self.artifact_task("GP-102"))
        self.cli("step", "1", "in_progress")
        self.cli("step", "2", "in_progress")
        self.artifact.write_text(self.artifact_task(command=self.new_command)
                                 + self.artifact_task("GP-102", command=self.new_command),
                                 encoding="utf-8")
        original = self.plan()
        self.cli("plan", "import", "--refresh", status=1)
        self.assertEqual(self.plan(), original)
        self.cli("plan", "import", "--refresh", "--step", "1")
        self.assertEqual(self.plan()["steps"][0]["verify_command"], self.new_command)
        self.assertEqual(self.plan()["steps"][1], original["steps"][1])

    def test_named_verifier_and_disabled_runner_keep_existing_behavior(self):
        self.seed(text=self.artifact_task(command="@fixture"))
        self.cli("verify", "check", "fixture", "--set", self.old_command)
        self.cli("plan", "verify", "1", status=2, MYTHIFY_DISABLE_RUN="1")
        self.assertEqual(self.plan()["steps"][0]["status"], "pending")
        self.cli("plan", "verify", "1")
        self.cli("verify", "check", "fixture", "--set", self.new_command)
        self.cli("step", "1", "completed", "obsolete named check", status=1)
        self.cli("plan", "verify", "1")
        self.cli("step", "1", "completed", "new named check")

    def test_successive_changes_to_same_field_have_distinct_digests(self):
        self.seed()
        digests = []
        for command in (self.new_command, "test -s third"):
            self.artifact.write_text(self.artifact_task(command=command), encoding="utf-8")
            result = self.cli("verify", "gate", "--json", status=2)
            issue = json.loads(result.stdout)["steps"][0]["import_issue"]
            self.assertEqual(issue["changed_fields"], ["verify_command"])
            self.assertNotIn(command, result.stdout)
            digests.append(issue["definition_digest"])
        self.assertNotEqual(*digests)

    def test_earlier_import_drift_blocks_gate_and_later_completion_until_corrected(self):
        self.seed(text=self.artifact_task() + self.artifact_task("GP-102"))
        self.cli("campaign", "start", "Continue project", "--plan", "imported")
        self.cli("plan", "verify", "1")
        self.cli("campaign", "advance", "--result", "initial result")
        turn = ("attention", "--changes", "--cursor", "host")
        self.assertEqual(self.cli(*turn).stdout, "")
        self.artifact.write_text(
            self.artifact_task(command=self.new_command) + self.artifact_task("GP-102"),
            encoding="utf-8",
        )
        self.cli("verify", "gate", status=2)
        self.assertIn("GP-101", self.cli(*turn).stdout)
        self.assertEqual(self.cli(*turn).stdout, "")
        self.cli("plan", "verify", "2")
        original = self.plan_path.read_bytes()
        gate = self.cli("verify", "gate", "--json", status=2)
        self.assertEqual(json.loads(gate.stdout)["steps"][0]["import_issue"]["source_id"], "GP-101")
        for terminal in (
            ("step", "2", "completed", "later result"),
            ("campaign", "advance", "--result", "later result"),
        ):
            refusal = self.cli(*terminal, status=1)
            self.assertIn("GP-101", refusal.stderr)
        self.assertEqual(self.plan_path.read_bytes(), original)
        self.cli("plan", "import", "--refresh", "--step", "1")
        self.cli("plan", "verify", "1")
        self.cli("step", "1", "completed", "corrected result")
        self.cli("verify", "gate")
        self.cli("campaign", "advance", "--result", "later result")

    def test_resume_targets_only_the_reviewed_task_among_active_steps(self):
        import shlex

        self.seed(text=self.artifact_task() + self.artifact_task("GP-102"))
        self.cli("step", "1", "in_progress")
        self.cli("step", "2", "in_progress")
        previous = self.plan()["steps"][1]
        self.artifact.write_text(
            self.artifact_task(command=self.new_command) + self.artifact_task("GP-102", command="test -f other"),
            encoding="utf-8",
        )
        route = json.loads(self.cli("route", "Keep going", "--json").stdout)
        self.assertEqual(route["task_attention"]["source_id"], "GP-101")
        self.assertEqual(shlex.split(route["next_command"]), [
            "mythify", "plan", "import", "--refresh", "--plan", "imported", "--step", "1",
        ])
        self.cli("plan", "import", "--refresh", "--plan", "imported", "--step", "1")
        self.assertEqual(self.plan()["steps"][1], previous)

    def test_legacy_relative_artifact_alias_does_not_duplicate_plan(self):
        self.seed()
        plan = self.plan()
        plan["source"]["path"] = "../requirements.md"
        self.plan_path.write_text(json.dumps(plan), encoding="utf-8")
        alias = self.root / "requirements-alias.md"
        alias.symlink_to(self.artifact)
        duplicate = self.cli("plan", "import", str(alias), "--source", "godplans", status=1)
        self.assertIn("already imported as plan imported", duplicate.stderr)
        self.cli("plan", "import", "--refresh", "--step", "1")
        self.assertEqual(list(self.plan_path.parent.glob("*.json")), [self.plan_path])

    def test_fresh_import_needs_its_own_executed_evidence(self):
        self.git("init", "-q")
        (self.root / ".git" / "info" / "exclude").write_text(
            "old\nnew\nexecutions\n.mythify\n", encoding="utf-8")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "--allow-empty", "-qm", "baseline")
        self.seed()
        self.cli("plan", "verify", "1")
        self.artifact.write_text(self.artifact_task(acceptance="New definition."), encoding="utf-8")
        self.cli("plan", "import", str(self.artifact), "--source", "godplans", "--name", "new-plan")
        self.cli("plan", "verify", "1", "--reuse")
        runs = [json.loads(line) for line in self.ledger.read_text().splitlines()]
        self.assertEqual(runs[0]["provenance"], runs[-1]["provenance"])
        self.assertNotIn("reused_from", runs[-1])
        self.assertEqual((self.root / "executions").read_text(encoding="utf-8"), "oldold")

    def test_literal_verification_is_authorized_but_stale_import_scope_cannot_prove_it(self):
        self.seed()
        self.cli("step", "1", "in_progress")
        self.artifact.write_text(self.artifact_task(command=self.new_command), encoding="utf-8")
        self.cli("verify", "run", self.old_command, "--claim", "explicit literal verification")
        run = json.loads(self.ledger.read_text().splitlines()[-1])
        self.assertEqual((self.root / "executions").read_text(encoding="utf-8"), "old")
        self.assertIsNone(run["step_id"])
        self.artifact.write_text(self.artifact_task(), encoding="utf-8")
        self.cli("step", "1", "completed", "unscoped literal evidence", status=1)
        self.cli("verify", "run", self.old_command, "--claim", "current literal verification")
        self.cli("step", "1", "completed", "current literal evidence")

    def test_missing_superseded_duplicate_and_unverifiable_task_refuse(self):
        self.seed()
        self.cli("plan", "verify", "1")
        original = self.plan_path.read_bytes()
        for text, hint in (
            (self.artifact_task("GP-1010"), "missing"),
            (self.artifact_task(prefix="~~"), "superseded"),
            (self.artifact_task() + self.artifact_task(command=self.new_command), "duplicate"),
            (self.artifact_task(command=""), "Verify"),
            (self.artifact_task() + "  - Verify: `test -s new`\n", "Verify"),
        ):
            with self.subTest(hint=hint):
                self.artifact.write_text(text, encoding="utf-8")
                refusal = self.cli("plan", "verify", "1", status=1)
                self.assertIn(hint, refusal.stderr)
                self.cli("plan", "import", "--refresh", status=1)
                self.assertEqual(self.plan_path.read_bytes(), original)
        self.artifact.unlink()
        self.cli("step", "1", "completed", "old green", status=1)
        self.cli("verify", "gate", status=2)


if __name__ == "__main__":
    unittest.main()
