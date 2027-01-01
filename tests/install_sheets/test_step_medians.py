"""The medians belong to the project: the optional setting documents.step_medians, on an invented project.

    python3.15 -I -B -m unittest discover -s tests/install_sheets -p test_step_medians.py
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_install_sheets as base  # noqa: E402

SETTING = "documents.step_medians"
NOT_SET = "NOT-SET-step_medians"
DOCUMENT = "docs/step-medians.md"


class StepMedians(unittest.TestCase):
    setUp = base.InstallSheets.setUp
    write = base.InstallSheets.write
    write_settings = base.InstallSheets.write_settings
    run_tool = base.InstallSheets.run_tool
    render = base.InstallSheets.render

    def fill(self):
        self.settings["documents"]["step_medians"] = DOCUMENT
        self.write_settings()

    def skill(self):
        self.render()
        path = self.out / ".claude" / "skills" / "estimation" / "SKILL.md"
        self.assertTrue(path.is_file(), "the skill of estimation is not rendered")
        return " ".join(path.read_text(encoding="utf-8").split())

    def test_the_rendered_skill_names_the_document_of_the_setting(self):
        self.write(self.project / DOCUMENT, "invented measures\n")
        self.fill()
        text = self.skill()
        self.assertIn(DOCUMENT, text)
        self.assertNotIn(NOT_SET, text)

    def test_without_the_setting_the_skill_says_that_everything_is_unknown(self):
        text = self.skill()
        self.assertIn(NOT_SET, text)
        self.assertIn("every computing time and the capacity are then `unknown`", text)

    def test_unset_lists_the_setting_left_out(self):
        result = self.run_tool("--unset")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lines = [line for line in result.stdout.splitlines() if re.search(rf"\b{re.escape(SETTING)}\b", line)]
        self.assertEqual(len(lines), 1, result.stdout)

    def test_a_setting_that_names_a_missing_document_is_refused(self):
        self.fill()
        result = self.run_tool("--into", str(self.out))
        self.assertEqual(result.returncode, 78, result.stdout + result.stderr)
        self.assertIn(SETTING, result.stderr)
        self.assertFalse(self.out.exists())

    def test_the_skill_holds_no_measure_of_its_own(self):
        text = self.skill()
        self.assertEqual(re.findall(r"\b\d+ ?min\b|\b\d{4}-\d{2}-\d{2}\b", text), [])


if __name__ == "__main__":
    unittest.main()
