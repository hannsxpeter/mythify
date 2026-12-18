"""Evidence-backed lessons and intervention history in disposable workspaces."""

import json
import sys
from datetime import datetime
from pathlib import Path

from test_flow_metrics import MetricsProject

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

CHECK = "test -f ready"


class LearningTests(MetricsProject):
    def make_check_plan(self, name="p", command=CHECK):
        self.ok("plan", "create", "Repair the check", "--name", name, "--steps",
                json.dumps([{"title": "Check prerequisites", "verify_command": command}]))
        self.ok("step", "1", "in_progress")

    def records(self, name):
        path = self.state / (name + ".jsonl")
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def amend_last_run(self, **fields):
        rows = self.records("verifications")
        rows[-1].update(fields)
        (self.state / "verifications.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def import_revision(self, value):
        path = self.state / "plans" / "p.json"
        plan = json.loads(path.read_text(encoding="utf-8"))
        plan["steps"][0]["import_revision"] = value
        path.write_text(json.dumps(plan), encoding="utf-8")

    def check(self, command=CHECK, ready=False):
        flag = self.project / "ready"
        if ready:
            flag.touch()
        elif flag.exists():
            flag.unlink()
        rc = self.run_cli("verify", "run", command)
        self.assertEqual(rc.returncode, 0 if ready else 2, rc.stdout + rc.stderr)
        return self.records("verifications")[-1]["id"]

    def reflect(self, failed, *extra):
        return self.run_cli(
            "reflect", "--action", "Check prerequisites", "--outcome", "failure",
            "--observation", "Missing file", "--next", "Run the verifier again",
            "--failed-check", failed, "--intervention", "Create the prerequisite file", *extra,
        )

    def lessons(self, *extra):
        return json.loads(self.ok("lesson", "list", "--json", *extra).stdout)

    def test_proposed_lesson_round_trip_and_explicit_acceptance(self):
        from mythify_learning import recommendations

        self.make_check_plan()
        failure = self.check()
        passing = self.check(ready=True)
        args = ("lesson", "add", "Persist prerequisites", "Check the fixture",
                "--original-words", "I forgot the fixture.", "--rule", "Create the fixture first.",
                "--applicability", "File prerequisite check", "--plan", "p", "--step", "1",
                "--evidence", failure, "--evidence", passing)
        self.ok(*args)
        record, = self.lessons()
        self.assertEqual((record["status"], record["scope"]), ("proposed", "project"))
        self.assertEqual(record["original_words"], "I forgot the fixture.")
        self.assertEqual([item["id"] for item in record["evidence"]], [failure, passing])
        self.assertTrue(all(len(item["revision"]) == 64 for item in record["evidence"]))
        self.assertEqual(recommendations(self.state, "p", 1), [])

        self.ok("lesson", "status", record["id"], "accepted")
        selected, = recommendations(self.state, "p", 1)
        self.assertEqual(selected["id"], record["id"])
        self.assertEqual(selected["rule"], "Create the fixture first.")
        self.assertNotIn("original_words", selected)
        self.assertNotIn("detail", selected)
        self.assertEqual(recommendations(self.state, "p", 2), [])
        self.assertEqual(recommendations(self.state, None, None), [])
        self.ok("lesson", "status", record["id"], "disabled")
        self.assertEqual(recommendations(self.state, "p", 1), [])
        self.assertEqual(self.lessons("--status", "disabled")[0]["id"], record["id"])

    def test_reject_unknown_mismatched_global_and_trivial_evidence(self):
        self.make_check_plan()
        failure = self.check()
        wrong = self.check("test -f ready && test -d .", ready=True)
        self.make_check_plan("q")
        self.assertEqual(self.run_cli("lesson", "add", "a", "b", "--plan", "q",
                         "--evidence", failure).returncode, 1)
        self.assertEqual(self.run_cli("lesson", "add", "a", "b", "--global",
                         "--evidence", failure).returncode, 1)
        self.assertEqual(self.run_cli("lesson", "add", "a", "b",
                         "--evidence", "nonexistent").returncode, 1)
        self.assertEqual(self.run_cli("lesson", "add", "a", "b", "--plan", "p", "--step", "1",
                         "--evidence", wrong).returncode, 1)
        self.ok("verify", "run", "true")
        trivial = self.records("verifications")[-1]["id"]
        self.assertEqual(self.run_cli("lesson", "add", "a", "b", "--evidence", trivial).returncode, 1)
        self.assertEqual(self.run_cli("lesson", "add", "a", "b",
                         "--status", "accepted", "--evidence", failure).returncode, 1)
        self.assertEqual(self.lessons(), [])

    def test_retained_verification_bytes_are_checked_and_archive_preserves_references(self):
        from mythify_learning import recommendations

        self.make_check_plan()
        passing = self.check(ready=True)
        self.ok("lesson", "add", "Persist fixture", "Create file",
                "--plan", "p", "--step", "1", "--status", "accepted", "--evidence", passing)
        self.check()
        self.ok("logs", "compact", "--keep", "1")
        self.assertEqual(len(recommendations(self.state, "p", 1)), 1)
        (self.state / "verification-artifacts" / passing / "stdout.txt").write_text(
            "Changed captured output", encoding="utf-8")
        self.assertEqual(recommendations(self.state, "p", 1), [])

    def test_intervention_and_recurrence_use_matching_fresh_runs(self):
        self.make_check_plan()
        first = self.check()
        failed_at = "2026-01-01T00:00:00+00:00"
        self.amend_last_run(timestamp=failed_at)
        self.assertEqual(self.reflect(first, "--lesson", "Check the fixture").returncode, 0)
        reflection = self.records("reflections")[-1]
        self.assertEqual(reflection["failed_check"]["id"], first)
        self.assertEqual(self.lessons()[0]["status"], "proposed")

        self.check("test -f ready && test -d .", ready=True)
        self.make_check_plan("q")
        self.check(ready=True)
        history, = self.metrics("--plan", "p")["learning"]["interventions"]
        self.assertIsNone(history["passing_check"])
        self.ok("plan", "switch", "p")
        failed_again = self.check()
        passed = self.check(ready=True)
        passed_at = self.records("verifications")[-1]["timestamp"]
        elapsed = (datetime.fromisoformat(passed_at) - datetime.fromisoformat(failed_at)).total_seconds()
        latest_failed = self.check()
        tree_before = {p: p.read_bytes() for p in self.state.rglob("*") if p.is_file()}
        view = self.metrics("--plan", "p")["learning"]
        history, = view["interventions"]
        self.assertEqual(history["first_followup"]["id"], failed_again)
        self.assertEqual(history["passing_check"]["id"], passed)
        self.assertEqual(history["seconds_failure_to_pass"], elapsed)
        recurrence, = view["recurring_failures"]
        self.assertEqual(recurrence["failure_ids"], [first, failed_again, latest_failed])
        suggestion, = view["suggestions"]
        self.assertEqual(suggestion["latest_failed_check"], latest_failed)
        self.assertEqual(suggestion["action"], "Create the prerequisite file")
        self.assertEqual(suggestion["failed_check"], first)
        self.assertEqual(suggestion["passing_check"], passed)
        self.assertIn("trial compare", suggestion["trial_hint"])
        self.assertEqual(view["totals"]["interventions_followed_by_pass"], 1)
        self.assertEqual(view["totals"]["followup_rate"], {"numerator": 1, "denominator": 1})
        self.assertEqual(view["totals"]["recorded_failures"], 3)
        self.assertEqual(view["totals"]["repeated_failures"], 2)
        self.assertIn("1/1", self.ok("report", "--metrics", "--plan", "p").stdout)
        self.assertEqual(view["lessons"]["proposed"], 1)
        self.assertEqual({p: p.read_bytes() for p in self.state.rglob("*") if p.is_file()}, tree_before)

    def test_reflect_refuses_old_failure_after_matching_pass(self):
        self.make_check_plan()
        failure = self.check()
        self.check(ready=True)
        result = self.reflect(failure)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(self.records("reflections"), [])

    def test_import_revision_separates_identical_verifiers(self):
        from mythify_learning import recommendations

        self.make_check_plan()
        self.import_revision("old")
        passing = self.check(ready=True)
        self.amend_last_run(import_revision="old")
        self.ok("lesson", "add", "Old criteria", "Prepare the fixture",
                "--plan", "p", "--step", "1", "--status", "accepted", "--evidence", passing)
        failure = self.check()
        self.amend_last_run(import_revision="old")
        self.assertEqual(self.reflect(failure).returncode, 0)
        self.assertEqual(len(recommendations(self.state, "p", 1)), 1)

        self.import_revision("new")
        self.check(ready=True)
        self.amend_last_run(import_revision="new")
        self.assertEqual(recommendations(self.state, "p", 1), [])
        self.assertEqual(recommendations(self.state, "p", None), [])
        history, = self.metrics()["learning"]["interventions"]
        self.assertIsNone(history["passing_check"])
        self.assertIsNone(history["seconds_failure_to_pass"])

    def test_new_named_check_definition_invalidates_old_lesson(self):
        from mythify_learning import recommendations

        self.ok("verify", "check", "ready", "--set", CHECK)
        self.make_check_plan(command="@ready")
        (self.project / "ready").touch()
        run = json.loads(self.ok("verify", "check", "ready", "--json").stdout)
        self.ok("lesson", "add", "Old definition", "Prepare the fixture",
                "--plan", "p", "--step", "1", "--status", "accepted", "--evidence", run["record_id"])
        self.assertEqual(len(recommendations(self.state, "p", 1)), 1)
        self.ok("verify", "check", "ready", "--set", "test -d ready")
        self.assertEqual(recommendations(self.state, "p", 1), [])
        self.assertEqual(recommendations(self.state, "p", None), [])

    def test_later_zero_test_and_malformed_results_do_not_expose_stale_failure(self):
        self.make_check_plan()
        self.check()
        latest_failure = self.check()
        self.check(ready=True)
        self.amend_last_run(test_count=0)
        result = self.reflect(latest_failure)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        with (self.state / "verifications.jsonl").open("a", encoding="utf-8") as handle:
            handle.write("[]\n")
        view = self.metrics()["learning"]
        self.assertEqual(view["totals"]["repeated_failures"], 1)
        self.assertEqual(view["suggestions"], [])

    def test_legacy_lessons_keep_scope_and_stable_ids_without_writes(self):
        legacy = self.state / "lessons" / "old.json"
        legacy.write_text(json.dumps({"title": "Old lesson", "detail": "Unqualified", "tags": []}),
                          encoding="utf-8")
        original = legacy.read_bytes()
        first, = self.lessons("--scope", "project")
        second, = self.lessons("--scope", "project")
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(first["status"], "proposed")
        self.assertEqual(legacy.read_bytes(), original)
