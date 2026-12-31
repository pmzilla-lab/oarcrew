"""Ticket life (R-1064): a free text passes the check of names and secrets of the project before it reaches a ticket.

One test per scenario of the spec; the name of the test is the name of the scenario. The names and secrets are invented.

    python3 -I -B -m unittest discover -s tests/ticket_life -q
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402

FAKE_CHECK = Path(__file__).resolve().with_name("fake_check.py")
CODE_BRANCH = "feat/r12-export"
NAME = "Zorblax Quillfeather"
SECRET = "tok-INVENTED-0001"
NOT_ACCEPTED = "not updated (text not accepted by the check of names and secrets)"


class TextCheck(harness.Project):
    """Requirement: A free text passes the project's check before it reaches a ticket."""

    def check(self, mode="accept", command=None):
        """Name the fake check in the settings."""
        folder = self.base / "check"
        folder.mkdir(exist_ok=True)
        (folder / "mode").write_text(mode, encoding="utf-8")
        self.ticket_setting(text_check=command or [sys.executable, str(FAKE_CHECK), str(folder), str(self.tracker)])

    def checked(self):
        path = self.base / "check" / "checked.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def questions(self):
        return [line for line in self.log_lines() if line[1] == "question"]

    def waiting(self):
        self.ticket("R-12", "Code")
        self.ask("R-12", "Which format?")
        self.assertEqual(self.status("R-12"), "Waiting")

    def test_text_accepted(self):
        self.check()
        self.ticket("R-12", "Code")
        self.ask("R-12", "Which format?")
        self.assertTrue(self.checked(), "the check was not called")
        self.assertIn("Which format?", self.checked()[0]["text"])
        self.assertEqual(self.checked()[0]["writes_before"], 0)
        self.assertEqual(self.status("R-12"), "Waiting")

    def test_name_refused_in_a_question(self):
        self.check()
        self.ticket("R-12", "Code")
        self.push_and_close_worktree(CODE_BRANCH, "R-12 export")
        written = self.writes()
        output = self.ask("R-12", f"Does {NAME} agree?")
        self.assertEqual(self.writes(), written)
        self.assertEqual(self.questions(), [("R-12", "question", f"Does {NAME} agree?")])
        self.assertIn(f"R-12: {NOT_ACCEPTED}", output)
        self.assertNotIn(NAME, output)
        self.passed()
        self.assert_open("R-12", "Code")

    def test_secret_refused_in_the_reason_of_a_withdrawal(self):
        self.check()
        self.waiting()
        written, lines = self.writes(), self.log_lines()
        output = self.withdraw("R-12", f"the key {SECRET} was rotated", code=1)
        self.assertNotIn(SECRET, output)
        self.assertEqual(self.writes(), written)
        self.assertEqual(self.log_lines(), lines)
        self.assert_open("R-12", "Waiting")

    def test_check_not_named(self):
        self.ticket_setting(text_check=None)
        self.ticket("R-12", "Code")
        output = self.ask("R-12", "Which format?")
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.questions(), [("R-12", "question", "Which format?")])
        self.assertIn("setting ticket_life.text_check missing", output)

    def test_check_that_gives_no_verdict(self):
        cases = {"command not found": ("accept", [str(self.base / "absent-check")]), "another code": ("error", None),
                 "no answer": ("hang", None)}
        for name, (mode, command) in cases.items():
            with self.subTest(name):
                self.setUp()
                self.check(mode, command)
                if mode == "hang":   # the limit of 120 seconds, shortened in the copy of the tool that the test runs
                    tool = self.repo / "tools" / "ticket_life.py"
                    source = tool.read_text(encoding="utf-8")
                    self.assertIn("\nTIMEOUT = 120\n", source)
                    tool.write_text(source.replace("\nTIMEOUT = 120\n", "\nTIMEOUT = 3\n"), encoding="utf-8")
                self.ticket("R-12", "Code")
                output = self.ask("R-12", "Which format?")
                self.assertEqual(self.writes(), [])
                self.assertEqual(self.questions(), [("R-12", "question", "Which format?")])
                self.assertIn("R-12: not updated (check of names and secrets not available)", output)

    def test_question_asked_again_once_the_check_answers(self):
        self.check("error")
        self.ticket("R-12", "Code")
        self.ask("R-12", "Which format?")
        self.assert_open("R-12", "Code")
        self.check()
        self.ask("R-12", "Which format?")
        self.assert_open("R-12", "Waiting")
        self.assertEqual(self.questions(), [("R-12", "question", "Which format?")])

    def test_project_that_declares_no_check(self):
        self.ticket_setting(text_check="none")
        self.ticket("R-12", "Code")
        self.ask("R-12", f"Does {NAME} agree?")
        self.assertEqual(self.of("R-12")["expected"], f"Does {NAME} agree?")

    def test_wrong_value_of_the_check(self):
        self.ticket("R-12", "Code")
        for value in ([], "no"):
            with self.subTest(value=value):
                self.ticket_setting(text_check=value)
                output = self.ask("R-12", "Which format?", code=78)
                self.assertIn("text_check", output)
                self.assertEqual(self.writes(), [])

    def test_write_without_a_free_text(self):
        self.ticket_setting(text_check=None)
        self.ticket("R-12", "To do")
        self.worktree(CODE_BRANCH)
        output = self.opened(CODE_BRANCH, "R-12")
        self.assertEqual(self.status("R-12"), "Code")
        self.assertNotIn("text_check", output)

    def test_reason_of_a_drop_not_accepted(self):
        self.check()
        self.ticket("R-12", "Code")
        path = self.worktree(CODE_BRANCH, "R-12 export")
        tip = self.git(path, "rev-parse", "HEAD")
        output = self.event("drop", "--ticket", "R-12", "--reason-file", self.text(f"asked by {NAME}"))
        self.assertEqual(self.tag(f"archive/{CODE_BRANCH}"), tip)
        self.assertFalse(path.exists())
        self.assertIn("ticket still to close", output)
        self.assertNotIn(NAME, output)
        self.assertEqual(self.writes(), [])
        self.event("drop", "--ticket", "R-12", "--reason-file", self.text("replaced by a setting"))
        self.assertEqual((self.status("R-12"), self.of("R-12")["state"]), ("Dropped", "closed"))

    def test_reason_or_proof_not_accepted_at_a_reopening_or_a_closing(self):
        self.check()
        self.ticket("R-12", "Delivered", state="closed")
        self.ticket("R-15", "Code")
        calls = {"R-12": ("reopen", "--reason-file"), "R-15": ("close", "--proof-file")}
        before = [self.of("R-12"), self.of("R-15")]
        for key, (command, option) in calls.items():
            with self.subTest(command):
                output = self.event(command, "--ticket", key, option, self.text(f"seen by {NAME}"), code=3)
                self.assertIn("text not accepted", output)
                self.assertNotIn(NAME, output)
        self.assertEqual([self.of("R-12"), self.of("R-15")], before)

    def test_reason_of_a_revert_not_accepted(self):
        self.check()
        self.ticket("R-12", "Code")
        self.push_and_close_worktree(CODE_BRANCH, "R-12 export")
        written, outputs = self.writes(), []
        deliver = self.deliver
        self.deliver = lambda branch: outputs.append(deliver(branch))   # the line of the push of the revert
        self.revert(self.head_of_main(), f"asked by {NAME}")
        self.assertEqual(self.writes(), written)
        self.assertIn("not accepted", outputs[0])
        self.assertNotIn(NAME, outputs[0])


if __name__ == "__main__":
    unittest.main()
