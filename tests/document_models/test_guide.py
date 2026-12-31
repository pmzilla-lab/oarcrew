"""The guide's block of commands, run line by line on an empty Git repository with a copy of this version.

    python3 -I -B -m unittest discover -s tests/document_models -q
"""
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_case import COMMIT, WORKSHOP, Case  # noqa: E402

GUIDE = WORKSHOP / "docs" / "setup.md"
HEADING = "The documents the settings name"


class Guide(Case):
    def guide_section(self):
        lines = GUIDE.read_text(encoding="utf-8").splitlines()
        for index, line in enumerate(lines):
            heading = re.match(r"(#+) (.*)", line)
            if heading and heading.group(2).strip() == HEADING:
                level, body, fenced = len(heading.group(1)), [], False
                for following in lines[index + 1:]:
                    fenced ^= following.lstrip().startswith("```")
                    other = re.match(r"(#+) ", following)
                    if other and not fenced and len(other.group(1)) <= level:
                        break
                    body.append(following)
                return "\n".join(body)
        self.fail(f"the guide has no section {HEADING}")

    def commands(self):
        """The one block of the section, indented or fenced, that lays the settings."""
        text = self.guide_section()
        fenced = [m.group(2) for m in re.finditer(r"^([ \t]*)```\w*\n(.*?)^\1```", text, re.M | re.S)]
        indented = [m.group(0) for m in re.finditer(r"(?:^ {4}.*\n?)+", text, re.M)]
        found = [b for b in (fenced or indented) if "--lay settings" in b]
        self.assertEqual(len(found), 1, "one block of commands in the section")
        lines = [l.strip() for l in found[0].splitlines() if l.strip()]
        # The test stands in the project itself: the move into it is the one line it does not run.
        lines = [l for l in lines if l != "cd <project>"]
        self.assertTrue(lines[-1].endswith("--lay instructions"), lines[-1])
        commands = [l.replace("<version>", str(self.version)) for l in lines]
        self.assertEqual([l for l in commands if re.search(r"<\w[^>]*>", l)], [], "only <version> is to be replaced")
        return commands

    def follow(self, last_code=0):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True, env=self.environment, timeout=30)
        commands = self.commands()
        outputs = []
        for index, command in enumerate(commands):
            result = subprocess.run(["/bin/bash", "-c", command], cwd=self.project, env=self.environment,
                                    capture_output=True, text=True, timeout=60)
            expected = last_code if index == len(commands) - 1 else 0
            self.assertEqual(result.returncode, expected, f"{command}\n{result.stdout}{result.stderr}")
            outputs.append((command, result.stdout))
        checks = [output for command, output in outputs if command.endswith("--check")]
        self.assertEqual(checks, [f"install_sheets : version {COMMIT}\n"])

    def test_followed_to_the_letter_in_a_terminal(self):
        self.follow()
        self.assertTrue((self.project / "CLAUDE.md").is_file())
        lines = self.run_tool("--models", code=0).stdout.splitlines()
        self.assertEqual([l for l in lines if l.startswith(("missing: ", "sections missing: "))], [])

    def test_followed_in_a_session_only_the_instructions_are_missing(self):
        self.environment["CLAUDECODE"] = "1"
        self.follow(last_code=4)
        lines = self.run_tool("--models", code=1).stdout.splitlines()
        self.assertEqual([l for l in lines if l.startswith(("missing: ", "sections missing: "))],
                         ["missing: CLAUDE.md (instructions)"])

    def test_the_section_says_what_stays_to_adapt(self):
        text = " ".join(self.guide_section().split()).casefold()
        for words in ("adapt", "optional", "tools."):
            with self.subTest(words):
                self.assertIn(words, text)
        self.assertRegex(text, r"without (them|a script|these scripts)")

    def test_the_section_states_the_limit_on_the_openspec_configuration(self):
        text = " ".join(self.guide_section().split()).casefold()
        for words in ("openspec/config.yaml", "no model", "ada", "penelope", "spec-assembly", "spec-critique"):
            with self.subTest(words):
                self.assertRegex(text, rf"(?<![\w-]){re.escape(words)}")
        self.assertRegex(text, r"(none|no one|not one)\b.{0,80}\bstops?\b")


if __name__ == "__main__":
    unittest.main()
