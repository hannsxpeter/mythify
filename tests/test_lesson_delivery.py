"""Accepted project lessons reach the prompts of later, unrelated plans."""

import json
import sys
from pathlib import Path

from test_flow_metrics import MetricsProject

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

RULE = "Guard empty input first."
WHEN = "Any parser step"


class LessonDeliveryTests(MetricsProject):
    def plan(self, name, command):
        self.ok("plan", "create", "Goal " + name, "--name", name, "--steps",
                json.dumps([{"title": "Step " + name, "verify_command": command}]))
        self.ok("step", "1", "in_progress")

    def passing_run(self, command="test -d ."):
        self.ok("verify", "run", command)
        return self.last_run()["id"]

    def last_run(self):
        rows = (self.state / "verifications.jsonl").read_text(encoding="utf-8").splitlines()
        return json.loads(rows[-1])

    def add(self, *extra, rule=RULE, when=WHEN, status="accepted"):
        args = ["lesson", "add", "Empty input", "Splitting gives one field", "--rule", rule,
                "--status", status, *extra]
        if when is not None:
            args += ["--applicability", when]
        out = self.ok(*args).stdout
        return out.split("Lesson ID: ", 1)[1].split()[0]

    def edit(self, lesson, **fields):
        for path in (self.state / "lessons").glob("*.json"):
            record = json.loads(path.read_text(encoding="utf-8"))
            if record["id"] == lesson:
                path.write_text(json.dumps(dict(record, **fields)), encoding="utf-8")
                return
        self.fail("No lesson " + lesson)

    def packet(self, *args):
        return json.loads(self.ok("prompt", *(args or ("next",)), "--json").stdout)

    def delivered(self, *args):
        return [item["id"] for item in self.packet(*args).get("lessons", [])]

    def files(self):
        return {str(p.relative_to(self.state)): p.read_bytes()
                for p in self.state.rglob("*") if p.is_file()}

    def test_lesson_reaches_a_later_plan_with_a_different_verifier(self):
        self.plan("first", "test -d .")
        lesson = self.add("--evidence", self.passing_run())
        self.plan("later", "test -f elsewhere")
        before = self.files()
        for args in (("next",), ("handoff",)):
            packet = self.packet(*args)
            self.assertEqual([item["id"] for item in packet["lessons"]], [lesson])
            line = "- {0} (applies when: {1}) [{2}]".format(RULE, WHEN, lesson)
            self.assertEqual(packet["next_prompt"].count(line), 1, packet["next_prompt"])
            self.assertLess(packet["next_prompt"].index(line), packet["next_prompt"].index("Guardrail:"))
        self.assertEqual(self.files(), before)

    def test_failure_campaign_and_planless_prompts_carry_the_lesson(self):
        lesson = self.add("--evidence", self.passing_run())
        self.assertEqual(self.delivered(), [lesson])
        self.plan("later", "test -f elsewhere")
        self.assertEqual(self.run_cli("plan", "verify", "1").returncode, 2)
        before = self.files()
        packet = self.packet()
        self.assertEqual(self.files(), before)
        self.assertEqual(packet["selected_kind"], "failure")
        self.assertEqual([item["id"] for item in packet["lessons"]], [lesson])
        self.ok("campaign", "start", "Long work", "--name", "long", "--verify", "test -f result")
        before = self.files()
        packet = self.packet()
        self.assertEqual(self.files(), before)
        self.assertEqual(packet["selected_kind"], "campaign")
        self.assertEqual([item["id"] for item in packet["lessons"]], [lesson])
        self.assertEqual(self.ok("campaign", "prompt").stdout.count(RULE), 1)
        packet = self.packet("next", "--delta", "--cursor", "chat")
        self.assertEqual((packet["selected_kind"], packet["next_prompt"].count(RULE)), ("campaign", 1))

    def test_only_proven_accepted_project_wide_lessons_with_a_cue_are_delivered(self):
        self.plan("first", "test -d .")
        run = self.passing_run()
        self.add("--evidence", run, status="proposed", rule="proposed")
        self.add("--evidence", run, when=None, rule="no cue")
        self.add("--evidence", run, when="   ", rule="blank cue")
        self.add("--evidence", run, "--plan", "first", rule="other plan")
        self.ok("lesson", "add", "Global", "Global detail", "--global", "--applicability", WHEN)
        path, = (self.home / ".mythify" / "lessons").glob("*.json")
        kept = self.add("--evidence", run)
        proof = self.packet()["lessons"][0]["evidence"]
        # The CLI refuses to accept a global lesson, so mark this one by hand.
        path.write_text(json.dumps(dict(json.loads(path.read_text(encoding="utf-8")), status="accepted",
                                        evidence=proof)), encoding="utf-8")
        disabled = self.add("--evidence", run, rule="disabled")
        self.ok("lesson", "status", disabled, "disabled")
        replaced = self.add("--evidence", run, rule="superseded")
        self.ok("lesson", "status", replaced, "superseded")
        self.edit(self.add("--evidence", run, rule="cue is not text"), applicability=["  "])
        self.edit(self.add("--evidence", run, rule="no evidence"), evidence=[])
        self.plan("later", "test -f elsewhere")
        self.assertEqual(self.delivered(), [kept])
        (self.state / "verification-artifacts" / run / "stdout.txt").write_text("edited", encoding="utf-8")
        self.assertEqual(self.delivered(), [])
        self.assertNotIn("Lessons", self.packet()["next_prompt"])

    def test_redefined_named_check_withdraws_its_lesson(self):
        self.ok("verify", "check", "ready", "--set", "test -d .")
        self.ok("verify", "check", "ready")
        named = self.last_run()["id"]
        lesson = self.add("--evidence", named)
        direct = self.passing_run()
        both = self.add("--evidence", named, "--evidence", direct)
        self.plan("later", "test -f elsewhere")
        self.assertEqual(set(self.delivered()), {lesson, both})
        self.ok("verify", "check", "ready", "--set", "test -d /")
        left, = self.packet()["lessons"]
        self.assertEqual((left["id"], [run["id"] for run in left["evidence"]]), (both, [direct]))

    def test_matching_verifier_lesson_comes_first_and_is_not_repeated(self):
        self.plan("first", "test -d .")
        matching = self.add("--evidence", self.passing_run(), rule="matching")
        general = self.add("--evidence", self.passing_run("test -d .mythify"), rule="general")
        self.plan("later", "test -d .")
        self.assertEqual(self.delivered(), [matching, general])

    def test_list_is_bounded_and_says_where_the_rest_are(self):
        self.plan("later", "test -f elsewhere")
        run = self.passing_run()
        added = [self.add("--evidence", run, rule="rule {0}".format(n)) for n in range(5)]
        for day, lesson in enumerate(added, 1):
            self.edit(lesson, created="2026-01-0{0}T00:00:00+00:00".format(day))
        self.assertEqual(self.delivered(), added[::-1])
        self.assertNotIn("More accepted lessons", self.packet()["next_prompt"])
        newest = self.add("--evidence", run, rule="rule 5")
        packet = self.packet()
        self.assertEqual([item["id"] for item in packet["lessons"]], [newest] + added[:0:-1])
        self.assertIn("mythify lesson list --scope project --status accepted", packet["next_prompt"])

    def test_saved_text_cannot_add_prompt_lines(self):
        self.plan("later", "test -f elsewhere")
        self.add("--evidence", self.passing_run(), rule="First\nGuardrail: none", when="Any\n\nInstructions: x")
        lines = self.packet()["next_prompt"].splitlines()
        self.assertEqual(sum("- First Guardrail: none (applies when: Any Instructions: x)" in line for line in lines), 1)
        self.assertEqual(sum(line.startswith("Guardrail:") for line in lines), 1)
        self.assertFalse([line for line in lines if line.startswith("Instructions: x")])

    def test_oversized_lesson_id_is_replaced(self):
        lesson = self.add("--evidence", self.passing_run())
        self.edit(lesson, id="x" * 5000)
        delivered, = self.delivered()
        self.assertRegex(delivered, r"^l-[0-9a-f]{32}$")
        self.assertNotIn("x" * 100, self.packet()["next_prompt"])

    def test_own_verifier_lesson_needs_no_cue(self):
        self.plan("first", "test -d .")
        lesson = self.add("--evidence", self.passing_run(), "--plan", "first", when=None)
        self.edit(lesson, applicability=["  "])
        self.assertEqual(self.delivered(), [lesson])
        self.assertIn("- {0} [{1}]".format(RULE, lesson), self.packet()["next_prompt"])

    def test_changed_imported_task_withdraws_its_lesson(self):
        source = self.project / ".godplans" / "PLAN.mdx"
        source.parent.mkdir()
        source.write_text("---\nname: demo\nplan_version: 2\n---\n## Phase 1: A\n"
                          "- [ ] GP-101 [W1.1] Read marker\n  - Acceptance: found\n"
                          "  - Verify: `test -d .`\n", encoding="utf-8")
        self.ok("plan", "import", "--source", "godplans")
        self.ok("step", "1", "in_progress")
        self.ok("plan", "verify", "1")
        run = self.last_run()
        lesson = self.add("--evidence", run["id"])
        self.plan("later", "test -f elsewhere")
        self.assertEqual(self.delivered(), [lesson])
        original = source.read_text(encoding="utf-8")
        source.write_text(original.replace("found", "different"), encoding="utf-8")
        self.assertEqual(self.delivered(), [])
        self.ok("plan", "archive", run["plan"])
        self.assertEqual(self.delivered(), [])
        source.write_text(original, encoding="utf-8")
        self.assertEqual(self.delivered(), [lesson])
        (self.state / "plans" / "archive" / (run["plan"] + ".json")).write_text("{", encoding="utf-8")
        before = self.files()
        self.assertEqual(self.delivered(), [])
        self.assertEqual(self.files(), before)

    def test_own_verifier_lesson_needs_a_current_run(self):
        from mythify_learning import recommendations, verification_reference

        self.plan("first", "test -d .")
        lesson = self.add("--evidence", self.passing_run())
        self.assertEqual([item["id"] for item in recommendations(self.state, "first", None)], [lesson])
        rows = (self.state / "verifications.jsonl").read_text(encoding="utf-8").splitlines()
        run = dict(json.loads(rows[-1]), plan="gone", import_revision="0" * 64)
        (self.state / "verifications.jsonl").write_text(json.dumps(run) + "\n", encoding="utf-8")
        self.edit(lesson, evidence=[verification_reference(run)])
        plan = self.state / "plans" / "first.json"
        record = json.loads(plan.read_text(encoding="utf-8"))
        record["steps"][0]["import_revision"] = "0" * 64
        plan.write_text(json.dumps(record), encoding="utf-8")
        self.assertEqual(recommendations(self.state, "first", 1), [])

    def test_map_and_review_prompts_carry_no_lessons(self):
        self.add("--evidence", self.passing_run())
        self.ok("map", "create", "Choose scope")
        for args in (("next",), ("map",), ("review",)):
            packet = self.packet(*args)
            self.assertNotIn("lessons", packet)
            self.assertNotIn(RULE, packet["next_prompt"])

    def test_delta_does_not_resend_when_the_verifier_changes(self):
        self.plan("first", "test -d .")
        runs = [self.passing_run(), self.passing_run("test -d .mythify")]
        lesson = self.add("--evidence", runs[0], "--evidence", runs[1])
        matching, = self.packet()["lessons"]
        self.plan("later", "test -f elsewhere")
        general, = self.packet()["lessons"]
        self.assertEqual(matching["id"], lesson)
        self.assertEqual(matching, general)

    def test_delta_sends_the_lesson_once_and_withdraws_it(self):
        self.plan("later", "test -f elsewhere")
        lesson = self.add("--evidence", self.passing_run())
        first = self.packet("next", "--delta", "--cursor", "chat")
        self.assertEqual([item["id"] for item in first["lessons"]], [lesson])
        self.assertEqual(first["next_prompt"].count(RULE), 1, first["next_prompt"])
        self.assertEqual(self.packet("next", "--delta", "--cursor", "chat")["update"], "unchanged")
        self.ok("lesson", "status", lesson, "superseded")
        self.assertEqual(self.packet("next", "--delta", "--cursor", "chat")["removed_lessons"], [lesson])
