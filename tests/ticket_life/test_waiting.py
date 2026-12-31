"""Ticket life (R-1064): questions, gestures of the user, their answer or withdrawal.

One test per scenario of the spec; the name of the test is the name of the scenario. The three scenarios of a gesture left or
reserved at a push are in tests/after_push/test_ticket_life_push.py.

    python3 -I -B -m unittest discover -s tests/ticket_life -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402

import os  # noqa: E402

CODE_BRANCH = "feat/r12-export"
SPEC_BRANCH = "spec/r12-export"


class Question(harness.Project):
    """Requirement: A question or a gesture of the user puts the ticket in Waiting."""

    def waiting(self, status="Code"):
        self.ticket("R-12", status)
        self.ask("R-12", "Which format?")
        self.assertEqual(self.status("R-12"), "Waiting")

    def test_question_asked(self):
        self.ticket("R-12", "Code")
        self.ask("R-12", "Which format?")
        self.assertEqual(self.status("R-12"), "Waiting")
        self.assertEqual(self.of("R-12")["expected"], "Which format?")

    def test_no_answer_yet(self):
        self.waiting()
        self.push_and_close_worktree(CODE_BRANCH, "R-12 export")
        self.passed()
        self.assertEqual(self.comments("R-12"), [f"On main: {self.head_of_main()[:7]}"])
        self.assert_open("R-12", "Waiting")

    def test_answer_with_a_code_branch_open(self):
        self.waiting()
        self.worktree(CODE_BRANCH, "R-12 export")
        self.answered("R-12")
        self.assertEqual(self.status("R-12"), "Code")
        self.assertFalse(self.of("R-12")["expected"])

    def test_answer_before_the_validation(self):
        self.waiting("Spec")
        self.worktree(SPEC_BRANCH, "R-12 export code")
        self.answered("R-12")
        self.assertEqual(self.status("R-12"), "Spec")

    def test_answer_between_the_push_and_the_green_pass(self):
        self.waiting()
        self.push_and_close_worktree(CODE_BRANCH, "R-12 export")
        self.answered("R-12")
        self.assert_open("R-12", "Code")
        self.passed()
        self.assert_delivered("R-12")

    def test_answer_without_branch_or_commit(self):
        self.waiting("To do")
        self.answered("R-12")
        self.assertEqual(self.status("R-12"), "To do")

    def test_answer_after_a_green_pass(self):
        self.waiting()
        self.push_and_close_worktree(CODE_BRANCH, "R-12 export")
        self.passed()
        self.assert_open("R-12", "Waiting")
        self.answered("R-12")
        self.assert_delivered("R-12")

    def test_second_question(self):
        self.waiting()
        self.ask("R-12", "Which columns?")
        self.assertIn("Which format?", self.of("R-12")["expected"])
        self.assertIn("Which columns?", self.of("R-12")["expected"])
        self.answered("R-12")
        self.assertEqual(self.status("R-12"), "To do")

    def test_tracker_down_at_a_question(self):
        self.ticket("R-12", "Code")
        self.down()
        output = self.ask("R-12", "Which format?")
        self.assertIn("R-12: not updated", output)
        self.assertIn(("R-12", "question", "Which format?"), self.log_lines())

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes every file")
    def test_log_not_writable(self):
        log = self.base / "ticket-life.log"
        self.ticket_setting(log_file=str(log))
        self.ticket("R-12", "Code")
        self.ticket("R-15", "Spec")
        self.ask("R-12", "Which format?")
        self.assertTrue(log.exists(), "the question is not in the log of the settings")
        log.chmod(0o444)
        written = len(self.writes())
        calls = {"question": lambda: self.ask("R-12", "Which columns?", code=1),
                 "answer": lambda: self.answered("R-12", code=1),
                 "withdrawal": lambda: self.withdraw("R-12", "useless", code=1),
                 "validation": lambda: self.validate("R-15", code=1)}
        for name, call in calls.items():
            with self.subTest(name):
                self.assertIn("log not writable", call())
                self.assertEqual(len(self.writes()), written)
                self.assertEqual((self.status("R-12"), self.status("R-15")), ("Waiting", "Spec"))

    def test_log_that_a_commit_could_take(self):
        log = self.repo / "notes.log"
        self.ticket_setting(log_file=str(log))
        self.ticket("R-12", "Code")
        output = self.ask("R-12", "Which format?", code=78)
        self.assertIn("log_file", output)
        self.assertFalse(log.exists())
        self.assertEqual(self.writes(), [])


class Withdrawal(harness.Project):
    """Requirement: A useless question or gesture is withdrawn, never answered by the session."""

    def test_question_withdrawn(self):
        self.ticket("R-12", "Code")
        self.worktree(CODE_BRANCH, "R-12 export")
        self.ask("R-12", "Which format?")
        self.withdraw("R-12", "the export was removed")
        self.assertEqual(self.status("R-12"), "Code")
        self.assertFalse(self.of("R-12")["expected"])
        self.assertEqual(self.comments("R-12"), ["Withdrawn: the export was removed"])
        facts = [line[1] for line in self.log_lines()]
        self.assertIn("withdrawn", facts)
        self.assertNotIn("answered", facts)

    def test_gesture_withdrawn(self):
        self.ticket("R-12", "Code")
        self.ask("R-12", "apply the data migration")
        self.push_and_close_worktree(CODE_BRANCH, "R-12 export")
        self.passed()
        self.assert_open("R-12", "Waiting")
        self.withdraw("R-12", "no migration left")
        self.assert_delivered("R-12")
        self.assertIn("Withdrawn: no migration left", self.comments("R-12"))

    def test_one_of_two_questions_withdrawn(self):
        self.ticket("R-12", "Code")
        self.ask("R-12", "Which format?")
        self.ask("R-12", "Which columns?")
        self.withdraw("R-12", "one format left", question="Which format?")
        self.assertEqual(self.status("R-12"), "Waiting")
        self.assertEqual(self.of("R-12")["expected"], "Which columns?")


if __name__ == "__main__":
    unittest.main()
