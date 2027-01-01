"""The announcement left open (#447): row QUEUE-11 of the morning report and the sheet of Iris.

    python3 -I -m unittest discover -s tests/install_sheets -q
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_install_sheets as base  # noqa: E402

SKILL = Path(".claude", "skills", "morning-report", "SKILL.md")
IRIS = Path(".claude", "agents", "iris.md")


class OpenAnnouncementMeasure(unittest.TestCase):
    setUp = base.InstallSheets.setUp
    write = base.InstallSheets.write
    write_settings = base.InstallSheets.write_settings
    run_tool = base.InstallSheets.run_tool
    render = base.InstallSheets.render

    def lines(self, name, start):
        self.render()
        return [line for line in (self.out / name).read_text(encoding="utf-8").splitlines() if line.startswith(start)]

    def test_row_of_the_measure(self):
        rows = self.lines(SKILL, "| QUEUE-11 |")
        self.assertEqual(len(rows), 1, "row QUEUE-11")
        cells = [cell.strip() for cell in rows[0].strip("|").split("|")]
        self.assertEqual(len(cells), 6, rows[0])
        self.assertIn("open_announcement.py", rows[0])
        self.assertEqual((cells[3], cells[5]), ("no line", "read by hand"))
        self.assertIn("section 3", cells[4])
        self.assertIn("section 2", cells[4])
        self.assertRegex(cells[4], r"other than 0 (and|or) 1")

    def test_step_4_of_iris_names_the_command(self):
        steps = self.lines(SKILL, "4. ")
        self.assertEqual(len(steps), 1)
        self.assertIn("open_announcement.py", steps[0])

    def test_the_command_list_of_iris_names_the_command(self):
        commands = self.lines(IRIS, "- Bash only for")
        self.assertEqual(len(commands), 1)
        self.assertIn("open_announcement.py", commands[0])

    def test_the_command_list_of_iris_admits_the_dashboard_command_and_nothing_wider(self):
        commands = self.lines(IRIS, "- Bash only for")
        self.assertEqual(len(commands), 1)
        spans = re.findall(r"`([^`]*)`", commands[0])
        doctor = [span for span in spans if span.startswith("uv run ")]
        self.assertEqual(len(doctor), 1, spans)
        self.assertTrue(doctor[0].endswith(" --language <fr|en>"), doctor[0])
        self.assertEqual([span for span in spans if span not in doctor], [
            "ls", "wc", "grep", "git log", "git branch", "git worktree list", "<tool> --version", "/audit", "--record",
            "python3 -I <installed version>/tools/open_announcement.py <project>",
            "python3.15 -I -B <installed version>/tools/test_dashboard.py --records <records folder> --project <name>",
            "dashboard-<name>.html", ".claude/"])


if __name__ == "__main__":
    unittest.main()
