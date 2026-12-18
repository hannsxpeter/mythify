"""Host doctor checks use synthetic homes and never launch a configured program."""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import mythify_doctor_hosts as doctor


class HostDoctorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / "home"
        self.project = self.root / "project"
        self.prefix = self.root / "prefix"
        self.bin = self.prefix / "bin"
        self.state = self.project / ".mythify"
        self.state.mkdir(parents=True)
        self.home.mkdir()
        self.bin.mkdir(parents=True)
        env = patch.dict(os.environ, {"HOME": str(self.home), "PATH": str(self.bin)}, clear=True)
        env.start()
        self.addCleanup(env.stop)

        original_file_kind = doctor.file_kind
        file_kind = patch.object(
            doctor, "file_kind",
            side_effect=lambda path: "missing" if Path("/Applications") in path.parents else original_file_kind(path),
        )
        file_kind.start()
        self.addCleanup(file_kind.stop)
        self.context = {
            "prefix": self.prefix,
            "project": self.project,
            "skills_roots": [],
            "skill_names": ["mythify", "mythify-route", "mythify-verify", "mythify-work"],
            "skill_hashes": {},
            "token": "ownership-token",
            "version": "7.3.1",
        }

    def run_doctor(self):
        self.findings = []

        def add(code, status, subject, message, remedy="", *, host=None):
            self.findings.append((code, status, subject, message, remedy, host))

        doctor.host_checks(self.context, add)
        return [(code, status, host) for code, status, _, _, _, host in self.findings]

    def write(self, path, text, mode=0o600):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(mode)
        return path

    def write_json(self, path, value):
        return self.write(path, json.dumps(value))

    def mcp(self, command, **fields):
        return {"mcpServers": {"mythify": {"command": str(command), **fields}}}

    def skills(self, location):
        for name in self.context["skill_names"]:
            text = "name: {}\n".format(name)
            self.write(location / name / "SKILL.md", text)
            self.write(location / name / ".mythify-owned", self.context["token"])
            self.context["skill_hashes"][name + "/SKILL.md"] = hashlib.sha256(text.encode()).hexdigest()

    def test_shared_roots_and_reference_file_integrity(self):
        managed = self.root / "custom-root"
        self.context["skills_roots"] = [managed]
        self.skills(managed)
        shared = self.home / ".agents" / "skills"
        shared.parent.mkdir()
        shared.symlink_to(managed, target_is_directory=True)
        readme = managed / "mythify/references/example.md"
        self.write(readme, "verified")
        self.context["skill_hashes"]["mythify/references/example.md"] = hashlib.sha256(b"verified").hexdigest()

        facts = self.run_doctor()
        self.assertEqual(facts.count(("skill_contents", "ok", None)), 4)
        self.assertEqual(facts.count(("skill_shared", "ok", None)), 4)
        self.assertFalse(any(status in ("warn", "error") for _, status, _ in facts))

        self.write(readme, "changed")
        self.write(managed / "mythify/references/old.md", "obsolete")
        (managed / "mythify-route" / "SKILL.md").unlink()
        (managed / "mythify-verify" / ".mythify-owned").unlink()
        (managed / "mythify-work").rename(self.root / "previous-work-skill")
        (managed / "mythify-work").symlink_to(self.root / "absent")
        facts = self.run_doctor()
        for code in ("skill_drift", "skill_extra_files", "skill_file_unavailable", "skill_ownership", "skill_unavailable"):
            self.assertIn((code, "warn", None), facts)
        self.assertNotIn("ownership-token", repr(self.findings))

    def test_skipped_skill_install_still_reports_stray_broken_root_link(self):
        bad_root = self.home / ".agents" / "skills"
        bad_root.parent.mkdir()
        bad_root.symlink_to(self.root / "absent")
        facts = self.run_doctor()
        self.assertIn(("skills_skipped", "skip", None), facts)
        self.assertIn(("skill_root_unavailable", "warn", None), facts)
        self.assertIn(("host_absent", "skip", "OpenCode"), facts)

    def test_custom_settings_and_direct_python_command_send_no_secrets(self):
        claude_dir = self.root / "custom-claude"
        codex_dir = self.root / "custom-codex"
        os.environ.update(CLAUDE_CONFIG_DIR=str(claude_dir), CODEX_HOME=str(codex_dir))
        flag = self.root / "executed"
        launcher = self.write(self.bin / "python3", f"#!/bin/sh\n: > '{flag}'\n", 0o700)
        script = self.write(self.root / "checkout" / "scripts" / "mythify.py", 'VERSION = "7.3.1"\n')
        mine = self.mcp(launcher, args=[str(script), "mcp"], env={"MYTHIFY_DIR": str(self.state)})
        unrelated = self.mcp(self.root / "private-missing-launcher-token")
        self.write_json(claude_dir / ".claude.json", {
            "projects": {
                str(self.project): mine,
                str(self.root / "somewhere-else"): unrelated,
            }
        })
        self.write(codex_dir / "config.toml", "[mcp_servers.mythify]\nenabled = false\n")

        facts = self.run_doctor()
        self.assertIn(("mcp_stdio", "ok", "Claude Code"), facts)
        if doctor.tomllib is None:
            self.assertIn(("mcp_toml_unavailable", "warn", "Codex"), facts)
        else:
            self.assertIn(("mcp_disabled", "warn", "Codex"), facts)
        self.assertFalse(flag.exists())
        self.assertNotIn("private-missing-launcher-token", repr(self.findings))
        self.assertNotIn("mcp_executable_missing", repr(self.findings))

    def test_jsonc_and_nested_transport_tie_override_to_current_project(self):
        launcher = self.write(self.bin / "mythify-mcp", "#!/bin/sh\nexit 0\n", 0o700)
        data = {"mcp": {"servers": {"mythify": {
            "type": "local",
            "command": [str(launcher)],
            "environment": {"MYTHIFY_DIR": str(self.state), "PRIVATE": "https://private.example/#example"},
        }}}}
        jsonc = "// sample\n" + json.dumps(data)[:-1] + ", /* trailing comment */ }"
        self.write(self.project / ".opencode" / "opencode.jsonc", jsonc)
        (self.home / "work").symlink_to(self.project, target_is_directory=True)
        self.write_json(self.home / ".t3" / "userdata" / "settings.json", {
            "projectSettingsOverrides": {
                "current-id": {"mcpServers": {"mythify": {"transport": {
                    "type": "stdio",
                    "command": str(launcher),
                    "env": [{"name": "MYTHIFY_DIR", "value": "~/work/.mythify"}],
                }}}},
                "other-id": self.mcp(
                    self.root / "unrelated-secret-command",
                    env={"MYTHIFY_DIR": str(self.root / "unrelated-project" / ".mythify")},
                ),
            },
        })

        facts = self.run_doctor()
        self.assertIn(("mcp_stdio", "ok", "OpenCode"), facts)
        self.assertIn(("mcp_stdio", "ok", "T3 Code"), facts)
        self.assertFalse(any(status in ("warn", "error") for _, status, _ in facts))
        for private in ("current-id", "other-id", "unrelated-secret-command", "private.example"):
            self.assertNotIn(private, repr(self.findings))

    def test_stale_missing_and_invalid_entries(self):
        launcher = self.write(
            self.home / ".local/share/mythify/5.3.1/cli/bin/mythify-mcp",
            "#!/bin/sh\nexit 0\n", 0o700,
        )
        self.write_json(self.project / ".mcp.json", self.mcp(launcher, env={"MYTHIFY_DIR": "/nonexistent"}))
        self.write_json(self.home / ".config/opencode/opencode.json", {
            "mcp": {"mythify": {"type": "local", "command": ["/nonexistent/private-path"]}},
        })
        python = self.write(self.bin / "python3", "#!/bin/sh\nexit 0\n", 0o700)
        self.write_json(
            self.project / ".agents" / "mcp_config.json",
            self.mcp(python, args=["/nonexistent/mythify.py", "mcp"]),
        )
        facts = self.run_doctor()
        self.assertIn(("mcp_stale_version", "warn", "Claude Code"), facts)
        self.assertIn(("mcp_state_invalid", "error", "Claude Code"), facts)
        self.assertIn(("mcp_executable_missing", "error", "OpenCode"), facts)
        self.assertIn(("mcp_script_missing", "error", "Antigravity"), facts)
        self.assertNotIn("private-path", repr(self.findings))

    def test_retired_kimi_code_profile_ignores_command_and_both_config_scopes(self):
        baseline = self.run_doctor()
        self.write(self.bin / "kimi", "#!/bin/sh\nexit 0\n", 0o700)
        for scope in (self.home, self.project):
            self.write_json(scope / ".kimi-code" / "mcp.json", self.mcp("/nonexistent/retired-launcher"))

        facts = self.run_doctor()
        self.assertEqual(facts, baseline)
        self.assertFalse(any(host == "Kimi Code" for _, _, host in facts))

    def test_toml_fallback_only_warns_for_the_mythify_table(self):
        self.assertFalse(doctor.indicates_mythify(b"[\nmcp_servers.mythify]", ".toml"))
        self.assertTrue(doctor.indicates_mythify(b" [\tmcp_servers . mythify ]", ".toml"))
        path = self.home / ".codex" / "config.toml"
        with patch.object(doctor, "tomllib", None):
            self.write(path, "[mcp_servers.unrelated]\ncommand = 'something'\n")
            self.assertIn(("mcp_unconfigured", "skip", "Codex"), self.run_doctor())
            self.write(path, "[mcp_servers.'mythify']\ncommand = 'something'\n")
            self.assertIn(("mcp_toml_unavailable", "warn", "Codex"), self.run_doctor())

    def test_wrapper_wrong_cli_arguments_and_mismatched_project_state(self):
        project_config = self.project / ".mcp.json"
        self.write_json(project_config, self.mcp("/bin/echo", args=["private-value"]))
        self.assertIn(("mcp_command_unverified", "skip", "Claude Code"), self.run_doctor())
        self.assertNotIn("private-value", repr(self.findings))

        launcher = self.write(self.bin / "mythify", "#!/bin/sh\nexit 0\n", 0o700)
        for args in (["status"], ["mcp", "--help"]):
            self.write_json(project_config, self.mcp(launcher, args=args))
            self.assertIn(("mcp_command_invalid", "error", "Claude Code"), self.run_doctor())

        other_state = self.root / "other" / ".mythify"
        other_state.mkdir(parents=True)
        self.write_json(project_config, self.mcp(launcher, args=["mcp"], env={"MYTHIFY_DIR": str(other_state)}))
        self.assertIn(("mcp_state_invalid", "error", "Claude Code"), self.run_doctor())
        self.assertNotIn(str(other_state), repr(self.findings))

    def test_empty_optional_config_and_incomplete_catalog(self):
        path = self.project / ".mcp.json"
        self.write(path, "\n  \t")
        self.assertIn(("mcp_unconfigured", "skip", "Claude Code"), self.run_doctor())
        for unrelated in ("[malformed", '{"tools": {"mythify": {}, "mcp": {'):
            self.write(path, unrelated)
            self.assertIn(("mcp_config_unreadable", "skip", "Claude Code"), self.run_doctor())
        self.write(path, '{"mcpServers": {"other": {}, "mythify": {')
        self.assertIn(("mcp_config_unreadable", "warn", "Claude Code"), self.run_doctor())
        self.write(path, '{"mcpServers": {"mythify": {}}, /* strict JSON */ }')
        self.assertIn(("mcp_config_unreadable", "warn", "Claude Code"), self.run_doctor())
        with patch.object(doctor, "read_config", return_value={}):
            self.assertEqual(self.run_doctor(), [("host_catalog_unavailable", "error", None)])

    def test_fifo_symlink_and_large_configs_are_not_read(self):
        fifo = self.project / ".mcp.json"
        os.mkfifo(fifo)
        auth = self.write(self.root / "auth.json", "private contents")
        link = self.home / ".claude.json"
        link.symlink_to(auth)
        large = self.write(self.home / ".config/opencode/opencode.json", "x" * 128)
        indicated = self.write(self.project / "opencode.json", '{"mcp": {"servers": {"mythify": {"command": "' + "x" * 128)
        catalog = doctor.read_config(SCRIPTS / "host_paths.json")
        with patch.object(doctor, "MAX_CONFIG_BYTES", 96), patch.object(doctor, "read_config", return_value=catalog):
            with patch.object(doctor, "read_regular", wraps=doctor.read_regular) as reader:
                facts = self.run_doctor()
        reader.assert_any_call(large, 96)
        reader.assert_any_call(indicated, 96)
        read_paths = [call.args[0] for call in reader.call_args_list]
        for path in (fifo, auth, link):
            self.assertNotIn(path, read_paths)
        self.assertEqual(facts.count(("mcp_config_unreadable", "skip", "Claude Code")), 2)
        self.assertIn(("mcp_config_unreadable", "skip", "OpenCode"), facts)
        self.assertIn(("mcp_config_unreadable", "warn", "OpenCode"), facts)
        self.assertNotIn("private contents", repr(self.findings))

    def test_unterminated_jsonc_tokens_hide_the_remaining_prefix(self):
        comment = "/*x" * 64 + '{"mcpServers": {"mythify": {}}}'
        self.assertFalse(doctor.indicates_mythify(comment.encode(), ".jsonc"))
        unclosed_string = '"' + r'\"' * 4_096
        for text in (comment, unclosed_string):
            with self.subTest(opening=text[:2]):
                self.assertEqual(list(doctor.json_tokens(text)), [("unfinished", 0, len(text))])
                with self.assertRaises(ValueError):
                    doctor.parse_config(text.encode(), ".jsonc")
        with self.assertRaises(ValueError):
            doctor.parse_config(b'{"mcp": {,}}', ".jsonc")

        path = self.write(self.project / "opencode.jsonc", comment + "/*x" * 4_096)
        catalog = doctor.read_config(SCRIPTS / "host_paths.json")
        with patch.object(doctor, "MAX_CONFIG_BYTES", 4_096), patch.object(doctor, "read_config", return_value=catalog):
            with patch.object(doctor, "read_regular", wraps=doctor.read_regular) as reader:
                facts = self.run_doctor()
        reader.assert_any_call(path, 4_096)
        self.assertIn(("mcp_config_unreadable", "skip", "OpenCode"), facts)
        self.assertNotIn(("mcp_config_unreadable", "warn", "OpenCode"), facts)

    def test_state_path_aliases_and_global_store_are_resolved(self):
        launcher = self.write(self.bin / "mythify-mcp", "#!/bin/sh\nexit 0\n", 0o700)
        config = self.project / ".mcp.json"
        alias = self.home / "work"
        alias.symlink_to(self.project, target_is_directory=True)
        for state in ("~/work/.mythify", str(alias / ".mythify")):
            with self.subTest(state=state):
                self.write_json(config, self.mcp(launcher, env={"MYTHIFY_DIR": state}))
                self.assertIn(("mcp_stdio", "ok", "Claude Code"), self.run_doctor())

        global_state = self.home / ".mythify"
        global_state.mkdir()
        link = self.home / "global-alias"
        link.symlink_to(global_state, target_is_directory=True)
        self.write_json(self.home / ".claude.json", self.mcp(launcher, env={"MYTHIFY_DIR": str(link)}))
        self.assertIn(("mcp_state_invalid", "error", "Claude Code"), self.run_doctor())

        cycle = self.project / "cycle"
        cycle.symlink_to(cycle)
        self.write_json(config, self.mcp(launcher, env={"MYTHIFY_DIR": str(cycle)}))
        self.assertIn(("mcp_state_invalid", "error", "Claude Code"), self.run_doctor())

    def test_stale_direct_script_version_and_mcp_check_skips(self):
        config = self.project / ".mcp.json"
        python = self.write(self.bin / "python3", "#!/bin/sh\nexit 0\n", 0o700)
        script = self.write(self.root / "checkout" / "scripts" / "mythify.py", 'VERSION = "7.0.0"\n')
        self.write_json(config, self.mcp(python, args=[str(script), "mcp"], env={"MYTHIFY_DIR": str(self.state)}))
        self.assertIn(("mcp_stale_version", "warn", "Claude Code"), self.run_doctor())

        launcher = self.write(self.bin / "mythify-mcp", "#!/bin/sh\nexit 0\n", 0o700)
        entries = (
            ("mcp_dynamic_command", self.mcp("${HOME}/bin/mythify-mcp")),
            ("mcp_dynamic_command", self.mcp("~/bin/mythify-mcp")),
            ("mcp_state_dynamic", self.mcp(launcher, env={"MYTHIFY_DIR": "${PRIVATE}/.mythify"})),
            ("mcp_state_dynamic", self.mcp(launcher, env={"MYTHIFY_DIR": "~private/.mythify"})),
            ("mcp_state_implicit", self.mcp(launcher)),
            ("mcp_non_stdio", {"mcpServers": {"mythify": {"type": "http", "url": "https://private.example/"}}}),
        )
        for code, entry in entries:
            with self.subTest(code=code):
                self.write_json(config, entry)
                facts = self.run_doctor()
                self.assertIn((code, "skip", "Claude Code"), facts)
                self.assertFalse(any(status in ("warn", "error") for _, status, _ in facts))
                self.assertNotIn("private", repr(self.findings).replace(str(self.root), ""))

    def test_unidentified_t3_override_and_skill_without_baseline(self):
        self.write(self.home / ".agents" / "skills" / "mythify" / "SKILL.md", "Manually installed")
        self.write_json(self.home / ".t3" / "userdata" / "settings.json", {
            "projectSettingsOverrides": {"opaque-id": self.mcp(self.root / "private-unrelated-command")},
        })
        facts = self.run_doctor()
        self.assertIn(("skill_baseline_missing", "skip", None), facts)
        self.assertIn(("mcp_project_unidentified", "skip", "T3 Code"), facts)
        self.assertFalse(any(status in ("warn", "error") for _, status, _ in facts))
        self.assertNotIn("private-unrelated-command", repr(self.findings))

    def test_agy_detection_and_project_mcp_settings(self):
        self.assertIn(("host_absent", "skip", "Antigravity"), self.run_doctor())
        self.write(self.bin / "agy", "#!/bin/sh\nexit 1\n", 0o700)
        self.assertIn(("host_present", "ok", "Antigravity"), self.run_doctor())
        launcher = self.write(self.bin / "mythify-mcp", "#!/bin/sh\nexit 0\n", 0o700)
        self.write_json(
            self.project / ".agents" / "mcp_config.json",
            self.mcp(launcher, env={"MYTHIFY_DIR": str(self.state)}),
        )
        self.assertIn(("mcp_stdio", "ok", "Antigravity"), self.run_doctor())

    def test_allow_and_exclude_lists_apply_to_mythify_only(self):
        config = self.project / "settings.json"
        host = ("Example", [], [], [(config, {"path": "{project}/settings.json"})])
        launcher = self.write(self.bin / "mythify-mcp", "#!/bin/sh\nexit 0\n", 0o700)
        for policy, code, status in (
            ({"allowed": ["other"]}, "mcp_disabled", "warn"),
            ({"excluded": ["mythify"]}, "mcp_disabled", "warn"),
            ({"allowed": ["mythify"], "excluded": ["other"]}, "mcp_stdio", "ok"),
        ):
            with self.subTest(policy=policy):
                self.write_json(config, {**self.mcp(launcher, env={"MYTHIFY_DIR": str(self.state)}), "mcp": policy})
                findings = []

                def add(code, status, *args, **kwargs):
                    findings.append((code, status))

                doctor.check_host(host, self.project, self.context, add)
                self.assertEqual(findings, [("host_present", "ok"), (code, status)])


if __name__ == "__main__":
    unittest.main()
