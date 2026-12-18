import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import mythify_doctor_runtime as doctor


class RuntimeDoctorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mythify-doctor-runtime-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "home"
        self.home.mkdir()
        self.prefix = self.base / "custom prefix's bin owner"
        self.data = self.base / "data"
        self.skills = [self.base / "host one" / "skills", self.base / "host two" / "skills"]
        self.env = {
            "HOME": str(self.home),
            "XDG_DATA_HOME": str(self.data),
            "PATH": str(self.prefix / "bin") + os.pathsep + os.environ["PATH"],
            "PYTHONDONTWRITEBYTECODE": "1",
            "MYTHIFY_DIR": "",
        }
        self.version = re.search(
            r'^VERSION = "([0-9.]+)"$', (ROOT / "scripts" / "mythify.py").read_text(), re.MULTILINE
        )[1]
        self.install_root = self.data / "mythify" / self.version
        self.manifest_path = self.install_root / doctor.MANIFEST

    def install(self, skip_skills=False, source=ROOT):
        args = ["sh", str(source / "scripts" / "install_user.sh"), "--prefix", str(self.prefix)]
        if skip_skills:
            args.append("--skip-skills")
        else:
            for skill_root in self.skills:
                args.extend(["--skills-root", str(skill_root)])
        result = subprocess.run(
            args, cwd=str(self.base), env={**os.environ, **self.env}, timeout=60,
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(self.manifest_path.read_text())

    def inspect(self, installed=False, cwd=None, **env):
        findings = []

        def add(code, status, subject, message, remedy="", **kwargs):
            findings.append((code, status, subject, message, remedy))

        location = self.install_root / "cli" / "scripts" / "mythify_doctor_runtime.py"
        with patch.dict(os.environ, {**self.env, **env}), patch.object(
            doctor, "__file__", str(location) if installed else doctor.__file__
        ), patch.object(doctor.Path, "cwd", return_value=cwd or Path.cwd()):
            context = doctor.runtime_checks(self.version, add)
        return findings, context

    def test_clean_install_uses_manifest_prefix_and_running_location(self):
        manifest = self.install()
        findings, context = self.inspect(installed=True, XDG_DATA_HOME=str(self.base / "other-data"))
        self.assertEqual(context["prefix"], self.prefix)
        self.assertEqual(context["skills_roots"], self.skills)
        self.assertEqual(context["version"], self.version)
        self.assertEqual(context["project"], Path.cwd())
        self.assertFalse([row for row in findings if row[1] != "ok"], findings)
        self.assertEqual(len([row for row in findings if row[0] == "launcher"]), 3)
        self.assertIn("scripts/mythify_doctor_runtime.py", manifest["runtime_files"])
        self.assertIn("scripts/host_paths.json", manifest["runtime_files"])
        self.assertIn("mythify/references/chat-experience.md", context["skill_hashes"])
        for relative, digest in context["skill_hashes"].items():
            self.assertEqual(hashlib.sha256((self.skills[1] / relative).read_bytes()).hexdigest(), digest)
        self.assertNotIn(manifest["token"], repr(findings))

    def test_skill_reference_inventory_excludes_editor_backups_and_unsupported_names(self):
        source = self.base / "checkout"
        source.mkdir()
        for name in ("scripts", "protocol", "skills"):
            shutil.copytree(ROOT / name, source / name, ignore=shutil.ignore_patterns("__pycache__"))
        references = Path("mythify") / "references"
        extra = (".work.md.swp", "draft.md~", "UPPER.md")
        for name in extra:
            (source / "skills" / references / name).write_text("local file")

        manifest = self.install(source=source)
        for name in extra:
            relative = references / name
            self.assertNotIn(relative.as_posix(), manifest["skill_files"])
            self.assertEqual((self.skills[0] / relative).read_text(), "local file")
        self.assertIn("mythify/references/chat-experience.md", manifest["skill_files"])
        self.assertIn("mythify/references/godplans-godaudits.mdx", manifest["skill_files"])
        findings, _ = self.inspect()
        self.assertNotIn(("install_inventory", "error"), [row[:2] for row in findings])

    def test_skip_skills_returns_no_owned_roots_or_hashes(self):
        manifest = self.install(skip_skills=True)
        findings, context = self.inspect()
        self.assertEqual(manifest["skill_files"], {})
        self.assertEqual(context["skills_roots"], [])
        self.assertEqual(context["skill_hashes"], {})
        self.assertFalse([row for row in findings if row[1] != "ok"], findings)

    def test_checkout_without_current_install_reports_older_versions_only(self):
        legacy = self.data / "mythify" / "3.9.8"
        (legacy / "mcp-server").mkdir(parents=True)
        (legacy.parent / "99.0.0").mkdir()
        (legacy.parent / "unrelated").mkdir()
        findings, context = self.inspect()
        self.assertEqual(
            [(row[0], row[1]) for row in findings],
            [("older_install", "warn"), ("install_missing", "warn")],
        )
        self.assertEqual(findings[0][2], str(legacy))
        self.assertIn("legacy MCP runtime", findings[0][3])
        self.assertIn("unverified ownership", findings[0][3])
        self.assertEqual(context["prefix"], self.home / ".local")

    def test_project_lookup_uses_workspace_or_explicit_override(self):
        project = self.base / "project"
        nested = project / "nested"
        nested.mkdir(parents=True)
        (project / ".mythify").mkdir()
        findings, context = self.inspect(cwd=nested)
        self.assertEqual(context["project"], project)
        self.assertNotIn("project_path", [row[0] for row in findings])

        other_state = self.base / "other project" / "custom-state"
        findings, context = self.inspect(cwd=nested, MYTHIFY_DIR=str(other_state))
        self.assertEqual(context["project"], other_state.parent)
        self.assertNotIn("project_path", [row[0] for row in findings])

    def test_invalid_project_override_falls_back_without_echoing_value(self):
        override = self.base / "secret-workspace"
        override.symlink_to(override.name)
        for cyclic in (True, False):
            with self.subTest(cyclic=cyclic):
                if not cyclic:
                    override.unlink()
                    override.write_text("not a workspace")
                findings, context = self.inspect(cwd=self.base, MYTHIFY_DIR=str(override))
                self.assertEqual(context["project"], self.base)
                self.assertIn(("project_path", "warn", "MYTHIFY_DIR"), [row[:3] for row in findings])
                self.assertNotIn(str(override), repr(findings))

    def test_old_manifest_falls_back_to_available_skill_sources(self):
        manifest = self.install()
        del manifest["runtime_files"]
        del manifest["skill_files"]
        (self.install_root / "cli" / "scripts" / "host_paths.json").unlink()
        self.manifest_path.write_text(json.dumps(manifest))
        findings, context = self.inspect()
        self.assertFalse([row for row in findings if row[1] != "ok"], findings)
        self.assertIn("mythify/references/chat-experience.md", context["skill_hashes"])
        self.assertEqual(self.inspect(installed=True)[1]["skill_hashes"], {})

    def test_drift_checks_do_not_run_launchers_and_redact_token(self):
        manifest = self.install()
        cli = self.install_root / "cli"
        source = cli / "scripts" / "mythify.py"
        source.write_text('VERSION = "99.0.0"\n')
        (cli / doctor.MARKER).write_text("different-marker")
        (self.prefix / "bin" / "mythify-mcp").chmod(0o644)
        shadow = self.base / "shadow"
        shadow.mkdir()
        sentinel = self.base / "executed"
        (shadow / "mythify").write_text("#!/bin/sh\ntouch " + shlex.quote(str(sentinel)))
        (shadow / "mythify").chmod(0o755)
        default_launcher = self.prefix / "bin" / "mythify"
        default_launcher.write_text("#!/bin/sh\ntouch " + shlex.quote(str(sentinel)))
        findings, _ = self.inspect(PATH=str(shadow) + os.pathsep + self.env["PATH"])
        codes = {row[0] for row in findings if row[1] in ("warn", "error")}
        self.assertTrue({
            "runtime_version", "runtime_hash", "runtime_ownership", "launcher_mode",
            "launcher_hash", "path_shadowed",
        }.issubset(codes), findings)
        self.assertFalse(sentinel.exists())
        self.assertNotIn(manifest["token"], repr(findings))

    def test_missing_python_detected_without_executing_a_launcher(self):
        manifest = self.install(skip_skills=True)
        path = self.prefix / "bin" / "mythify"
        missing_python = self.base / "missing python dir" / "python3"
        cli = self.install_root / "cli" / "scripts" / "mythify.py"
        path.write_text(
            '#!/usr/bin/env sh\nset -eu\nexec {} {} "$@"\n'.format(
                shlex.quote(str(missing_python)), shlex.quote(str(cli))
            )
        )
        manifest["files"][str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.manifest_path.write_text(json.dumps(manifest))
        findings, _ = self.inspect()
        self.assertIn(
            ("launcher_target", "error", str(path), "Launcher interpreter is missing or lacks execute permission."),
            [row[:4] for row in findings],
        )

    def test_manifest_rejects_nonregular_oversized_and_invalid_inputs(self):
        self.install(skip_skills=True)
        for broken in ([], {"schema": True}, {"schema": 2, "config": {"prefix": "relative"}}):
            with self.subTest(broken=broken):
                self.manifest_path.write_text(json.dumps(broken))
                findings, context = self.inspect()
                self.assertIn(("install_manifest", "error"), [row[:2] for row in findings])
                self.assertEqual(context["skills_roots"], [])
        with self.manifest_path.open("wb") as handle:
            handle.truncate(doctor.MAX_MANIFEST + 1)
        self.assertIn(("install_manifest", "error"), [row[:2] for row in self.inspect()[0]])
        self.manifest_path.unlink()
        os.mkfifo(self.manifest_path)
        self.assertIn(("install_manifest", "error"), [row[:2] for row in self.inspect()[0]])
        self.manifest_path.unlink()
        self.manifest_path.symlink_to(self.manifest_path.name)
        self.assertIn(("install_manifest", "error"), [row[:2] for row in self.inspect()[0]])

    def test_present_file_inventories_require_essential_entries(self):
        manifest = self.install()
        for inventory in ("runtime_files", "skill_files"):
            with self.subTest(missing_inventory=inventory):
                self.manifest_path.write_text(json.dumps({name: value for name, value in manifest.items()
                                                         if name != inventory}))
                findings, _ = self.inspect()
                self.assertIn(("install_inventory", "error"), [row[:2] for row in findings])
        for inventory, required in (
            ("runtime_files", "scripts/host_paths.json"),
            ("runtime_files", "scripts/mythify.py"),
            ("skill_files", "mythify/SKILL.md"),
        ):
            for remaining in ({}, {name: digest for name, digest in manifest[inventory].items() if name != required}):
                with self.subTest(inventory=inventory, required=required, empty=not remaining):
                    self.manifest_path.write_text(json.dumps({**manifest, inventory: remaining}))
                    findings, _ = self.inspect()
                    self.assertIn(("install_inventory", "error"), [row[:2] for row in findings])
                    if inventory == "runtime_files":
                        self.assertNotIn(("runtime_payload", "ok"), [row[:2] for row in findings])

    def test_manifest_cannot_add_runtime_files_outside_payload(self):
        manifest = self.install(skip_skills=True)
        manifest["runtime_files"]["scripts/../../outside.md"] = "a" * 64
        self.manifest_path.write_text(json.dumps(manifest))
        findings, _ = self.inspect()
        self.assertIn(("install_inventory", "error"), [row[:2] for row in findings])
        self.assertNotIn("outside.md", repr(findings))


if __name__ == "__main__":
    unittest.main()
