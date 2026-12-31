"""Ticket life (R-1064): the commands write a ticket only through a closed list of events, read in the delivered files.

One test per scenario of the spec; the name of the test is the name of the scenario.

    python3 -I -B -m unittest discover -s tests/install_sheets -q
"""
import re
import subprocess
import sys
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
COMMANDS = ("start", "batch", "close")
EVENTS = ("opened", "spec-validated", "review-opened", "review-closed", "ask", "answered", "withdraw")
BAN = ("- Read or write GitHub other than through `{{tools.tracker}}`, or through the events of `tools/ticket_life.py` "
       "that rule W34 of `{{process.rules}}` lists")


def command(name):
    return (WORKSHOP / "commands" / f"{name}.md").read_text(encoding="utf-8")


class TicketWriteBan(unittest.TestCase):
    """Requirement: The commands write a ticket only through a closed list of events."""

    def test_exception_of_the_ban(self):
        for name in COMMANDS:
            with self.subTest(name):
                never = command(name).split("\n## Never\n", 1)[1].splitlines()
                lines = [line for line in never if line.startswith("- Read or write GitHub")]
                self.assertEqual(len(lines), 1)
                self.assertTrue(lines[0].startswith(BAN), lines[0])
                self.assertIn("`gh` command", lines[0])
                self.assertIn("pre-approve either in a header", lines[0])

    def test_closed_list(self):
        rules = (WORKSHOP / "docs" / "process" / "rules.md").read_text(encoding="utf-8")
        rows = [line for line in rules.splitlines() if line.startswith("| W34 |")]
        self.assertEqual(len(rows), 1, "rule W34 is missing")
        found = re.search(r"Closed list for `/start`, `/batch` and `/close`: (.*?); any other write stays refused there\.", rows[0])
        self.assertIsNotNone(found, rows[0])
        self.assertEqual(re.findall(r"`([^`]+)`", found.group(1)), list(EVENTS))
        for event in EVENTS:
            with self.subTest(event):
                run = subprocess.run([sys.executable, "-I", "-B", str(WORKSHOP / "tools" / "ticket_life.py"), event, "--help"],
                                     capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
                self.assertEqual(run.returncode, 0, run.stderr)

    def test_nothing_before_the_yes_of_a_batch(self):
        self.assertIn("Nothing is written, no worktree, before the yes; after it, the only ticket write is the one that the opening "
                      "of a worktree makes.", command("batch"))

    def test_no_approval_in_advance(self):
        for name in COMMANDS:
            with self.subTest(name):
                header = command(name).split("---\n")[1]
                allowed = [line for line in header.splitlines() if line.startswith("allowed-tools:")]
                self.assertEqual(len(allowed), 1)
                self.assertNotIn("ticket_life", allowed[0])
                self.assertIsNone(re.search(r"\bgh\b", allowed[0]))


if __name__ == "__main__":
    unittest.main()
