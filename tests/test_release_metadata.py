import os
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VERSION = "7.4.0"


class ReleaseMetadataTests(unittest.TestCase):
    def text(self, relative):
        return (ROOT / relative).read_text(encoding="utf-8")

    def test_runtime_versions_and_release_target_agree(self):
        cli = re.search(r'^VERSION = "([^"]+)"$', self.text("scripts/mythify.py"), re.MULTILINE)
        self.assertEqual(cli.group(1), VERSION)
        self.assertIn("## [{0}] - 2026-12-23".format(VERSION), self.text("CHANGELOG.md"))

    def test_roadmap_is_a_static_file_of_outcomes_non_goals_and_bets(self):
        # Exact-case listing: a case-insensitive filesystem would let a stale
        # roadmap.md satisfy a plain exists() check.
        names = os.listdir(ROOT / "docs" / "maintainers")
        self.assertIn("ROADMAP.md", names)
        self.assertNotIn("roadmap.md", names)
        roadmap = self.text("docs/maintainers/ROADMAP.md")
        for item in ("O1", "O2", "O3", "O4", "O5", "N1", "N2", "N3", "N4", "B2"):
            self.assertIn("- **{0}** ".format(item), roadmap)
        active, dropped = roadmap.split("\n## Dropped bets\n")
        self.assertNotIn("- **B1** ", active)
        self.assertIn("- **B1** ", dropped)
        self.assertNotIn("- **B3** ", roadmap)
        self.assertNotIn("product show", roadmap)

    def test_release_gate_manifest_and_pin_are_gone(self):
        self.assertFalse((ROOT / "protocol" / "release-gates.json").exists())
        self.assertNotIn("RELEASE_GATES_SHA256", self.text("scripts/mythify_protocol.py"))

    def test_architecture_lists_current_runtime_modules(self):
        layout = self.text("docs/architecture.md").split("## Runtime layout", 1)[1].split("\n## ", 1)[0]
        documented = set(re.findall(r"`(mythify_\w+\.py)`", layout))
        runtime = {path.name for path in (ROOT / "scripts").glob("mythify_*.py")}
        self.assertEqual(documented, runtime)

    def test_release_docs_name_current_assets(self):
        release = self.text("docs/maintainers/RELEASE-CHECKLIST.md")
        self.assertIn("mythify-cli-{0}.tar.gz".format(VERSION), release)
        self.assertNotIn("docs/humanlayer-integration-research.md", self.text("scripts/package_cli.py"))
        self.assertIn("assets/hero.svg", self.text("README.md"))
        self.assertIn("assets/hero.svg", self.text("scripts/package_cli.py"))
        for asset in ("assets/battle.svg", "assets/bestiary.svg"):
            self.assertIn(asset, self.text("README.md"))
            self.assertIn(asset, self.text("scripts/package_cli.py"))
        self.assertIn('"name": "@hxp-tools/mythify"', self.text("package.json"))
        self.assertIn('"version": "{0}"'.format(VERSION), self.text("package.json"))


if __name__ == "__main__":
    unittest.main()
