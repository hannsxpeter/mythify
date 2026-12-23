"""Keep lists in the docs equal to the commands the code defines."""

from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import mythify_mcp  # noqa: E402


def text(path):
    return (ROOT / path).read_text(encoding="utf-8")


def commands_in(passage):
    return {" ".join(item.split()) for item in re.findall(r"`([^`]+)`", passage)}


def between(source, start, end):
    """The passage between two phrases, wherever its lines wrap."""
    source = re.sub(r"(?<!\n)\n[ ]*(?!\n)", " ", source)
    begin = source.index(start) + len(start)
    return source[begin:source.index(end, begin)]


class DocumentedCommandListTests(unittest.TestCase):
    def leaves(self):
        paths = [tuple(name.split()) for name in
                 re.findall(r"^#{2,3} ([a-z][a-z -]*)$", text("docs/commands.md"), re.MULTILINE)]
        groups = {path[0] for path in paths if len(path) > 1}
        return {" ".join(path) for path in paths if len(path) > 1 or path[0] not in groups}

    def runners(self):
        rows = re.findall(r"^\| `([a-z ]+)[^`]*` \|", text("SECURITY.md"), re.MULTILINE)
        return {row.strip() for row in rows}

    def test_mcp_guide_lists_every_command_without_a_typed_tool(self):
        typed = {" ".join(path) for path in mythify_mcp.TOOL_ALLOWLIST}
        listed = commands_in(between(text("docs/mcp.md"), "These commands have no typed tool:", "\n\n"))
        self.assertEqual(listed, self.leaves() - typed - {"mcp"})

    def test_docs_list_every_command_that_disable_run_blocks(self):
        runners = self.runners()
        self.assertEqual(len(runners), 8, runners)
        self.assertLessEqual(runners, self.leaves())
        guide = between(text("docs/mcp.md"), "that executes a shell command:", "They print")
        self.assertEqual(commands_in(guide), runners)
        rule = between(text("docs/architecture.md"), "With `MYTHIFY_DISABLE_RUN=1`,", "execute nothing")
        self.assertEqual({item.replace(" NAME", "") for item in commands_in(rule)}, runners)


if __name__ == "__main__":
    unittest.main()
