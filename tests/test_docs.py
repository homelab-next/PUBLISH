"""Every command the README shows runs, and says what it says it does; the README names no path of a machine."""
import re
import shlex
import unittest

from .support import REPO, run


def commands():
    text = (REPO / "README.md").read_text(encoding="utf-8")
    for block in re.findall(r"```sh\n(.*?)```", text, re.S):
        for line in block.splitlines():
            if line.startswith("python3 -m publishlib "):
                said, _, comment = line.partition("#")
                want = re.search(r"exit (\d)", comment)
                yield shlex.split(said)[3:], int(want.group(1)) if want else 0


class Readme(unittest.TestCase):
    def test_no_command_is_shown_by_a_bare_name_that_does_not_exist(self):
        """There is no installed script (no pyproject): a fenced command is run as `python3 -m publishlib`, never as `publish ...`."""
        text = (REPO / "README.md").read_text(encoding="utf-8")
        for block in re.findall(r"```sh\n(.*?)```", text, re.S):
            for line in block.splitlines():
                self.assertFalse(line.startswith("publish "), line)
        self.assertIn("python3 -m publishlib", text)

    def test_every_command_runs_with_the_exit_it_says(self):
        found = list(commands())
        self.assertGreaterEqual(len(found), 15)
        for argv, want in found:
            with self.subTest(argv=argv):
                code, out, err = run(argv)
                self.assertEqual(code, want, err)
                self.assertNotIn("Traceback", out + err)

    def test_the_readme_holds_no_machine_path_or_address(self):
        text = (REPO / "README.md").read_text(encoding="utf-8")
        for pattern in ("/" + "home" + "/", "/" + "Users" + "/", "/dev" + "/shm", r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"):
            self.assertIsNone(re.search(pattern, text), pattern)

    def test_it_says_what_is_built_and_what_is_not(self):
        text = (REPO / "README.md").read_text(encoding="utf-8")
        for word in ("Built:", "Not built:", "MCP server", "danger screen", "NOT RELEASABLE"):
            self.assertIn(word, text)

    def test_the_first_screen_says_what_it_is_and_is_not(self):
        first = " ".join(" ".join((REPO / "README.md").read_text(encoding="utf-8").splitlines()[:20]).split())
        for words in ("PUBLISH sends nothing and releases nothing", "contacts no system", "check of form and of a stated approval",
                      "not a check of truth", "`approved-stated` is a claim written in a file", "the host (CASE, a person) keeps the release gate",
                      "Usable for exercises only", "has not been reviewed by a person", "Built:", "Not built:"):
            self.assertIn(words, first)

    def test_every_command_the_library_has_is_in_the_readme(self):
        from publishlib import describe
        text = (REPO / "README.md").read_text(encoding="utf-8")
        for command in describe.COMMANDS:
            self.assertIn(f"publishlib {command['name']}", text, command["name"])

    def test_every_tool_of_the_server_is_in_the_readme(self):
        from publishlib import mcp
        text = (REPO / "README.md").read_text(encoding="utf-8")
        for tool in mcp.TOOL_LIST:
            self.assertIn(tool["name"], text)

    def test_the_design_points_are_one_table_in_the_design_and_the_docs_exist(self):
        self.assertIn("Who was wrong", (REPO / "docs" / "notes.md").read_text(encoding="utf-8"))
        design = (REPO / "docs" / "design.md").read_text(encoding="utf-8")
        self.assertIn("## Reconciliation", design)
        self.assertEqual(len(re.findall(r"^\| \d+ \| ", design[design.index("## Reconciliation"):], re.M)) >= 40, True)
        decisions = (REPO / "docs" / "decisions.md").read_text(encoding="utf-8")
        for n in range(1, 17):
            self.assertIn(f"- C{n}. ", decisions)
        for name in ("testing.md", "context.md", "contract.md", "design.md", "decisions.md"):
            self.assertTrue((REPO / "docs" / name).is_file(), name)

    def test_the_shared_contract_is_the_familys_unchanged(self):
        text = (REPO / "docs" / "contract.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# The library contract"))
        original = (REPO.parent / "LOADOUT" / "docs" / "contract.md")
        if original.is_file():
            self.assertEqual(text, original.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
