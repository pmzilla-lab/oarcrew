"""Ticket life (R-1064): the tracker of the project, the opening of a worktree, the validation, the review and the release.

One test per scenario of the spec; the name of the test is the name of the scenario.

    python3 -I -B -m unittest discover -s tests/ticket_life -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402

import json  # noqa: E402
import os  # noqa: E402

SPEC_PREFIX_BRANCH = "spec/r12-export"
CODE_BRANCH = "feat/r12-export"


class Tracker(harness.Project):
    """Requirement: The project gives its tracker, which never stops the work."""

    def test_status_name_of_the_project(self):
        self.ticket_setting(statuses={"waiting": "On hold"})
        self.ticket("R-12", "Code")
        self.ask("R-12", "Which format?")
        self.assertEqual(self.status("R-12"), "On hold")

    def test_status_name_not_given(self):
        self.ticket("R-12", "Code")
        self.event("review-opened", "--ticket", "R-12")
        self.assertEqual(self.status("R-12"), "Review")

    def test_comment_text_of_the_project(self):
        self.ticket_setting(comments={"on_main": "Merged"})
        self.ticket("R-12", "Code")
        self.worktree(CODE_BRANCH, "R-12 export")
        before = self.head_of_main()
        self.deliver(CODE_BRANCH)
        sha = self.head_of_main()
        self.assertEqual(self.comments("R-12"), [f"Merged: {sha[:7]}"])
        self.event("pushed", "--branch", CODE_BRANCH, "--from", before, "--to", sha)
        self.assertEqual(self.comments("R-12"), [f"Merged: {sha[:7]}"])

    def test_write_command_missing(self):
        self.ticket_setting(write_command=None)
        self.ticket("R-12", "Code")
        path = self.worktree(CODE_BRANCH, "R-12 export")
        head, question = self.head_of_main(), self.text("Which format?")
        events = (("ask", "--ticket", "R-12", "--text-file", question), ("opened", "--branch", CODE_BRANCH, "--ticket", "R-12"),
                  ("review-opened", "--ticket", "R-12"), ("spec-validated", "--ticket", "R-12"), ("passed", "--commit", head),
                  ("pushed", "--branch", CODE_BRANCH, "--from", head, "--to", head), ("set-aside", "--ticket", "R-12"),
                  ("close", "--ticket", "R-12", "--proof-file", question), ("answered", "--ticket", "R-12"),
                  ("withdraw", "--ticket", "R-12", "--reason-file", question),
                  ("review-closed", "--ticket", "R-12", "--result", "passed"), ("drop", "--ticket", "R-12", "--reason-file", question),
                  ("reopen", "--ticket", "R-12", "--reason-file", question))
        for args in events:
            with self.subTest(args[0]):
                self.assertIn("ticket_life.write_command", self.event(*args, code=78))
                self.assertEqual(self.writes(), [])
                self.assertTrue(path.exists())

    def test_project_without_releases(self):
        self.ticket("R-12", "Code")
        self.push_and_close_worktree(CODE_BRANCH, "R-12 export")
        self.passed()
        self.assert_delivered("R-12")
        self.revert(self.head_of_main(), "wrong format")
        self.assert_open("R-12", "Backlog")
        self.assertEqual([item for item in self.writes("R-12") if "release" in item], [])
        self.assertIsNone(self.release("R-12"))

    def test_tracker_down(self):
        self.ticket("R-12", "To do")
        path = self.worktree(CODE_BRANCH)
        self.down("write")
        output = self.opened(CODE_BRANCH, "R-12")
        self.assertIn("R-12: not updated", output)
        self.assertTrue(path.exists())
        self.assertEqual(self.status("R-12"), "To do")

    def test_green_pass_with_the_tracker_down(self):
        self.ticket("R-12", "Code")
        self.push_and_close_worktree(CODE_BRANCH, "R-12 export")
        self.down()
        output = self.passed()
        self.assertIn("R-12: not updated", output)
        self.assert_open("R-12", "Code")

    def test_same_event_twice(self):
        self.ticket("R-12", "Code")
        self.worktree(CODE_BRANCH, "R-12 export")
        before = self.head_of_main()
        self.deliver(CODE_BRANCH)
        sha = self.head_of_main()
        self.event("pushed", "--branch", CODE_BRANCH, "--from", before, "--to", sha)
        self.assertEqual(self.comments("R-12"), [f"On main: {sha[:7]}"])


class Opening(harness.Project):
    """Requirement: An opened worktree or a validated specification starts the ticket."""

    def test_specification_branch(self):
        self.ticket("R-12", "To do")
        self.worktree(SPEC_PREFIX_BRANCH)
        self.opened(SPEC_PREFIX_BRANCH, "R-12")
        self.assertEqual(self.status("R-12"), "Spec")

    def test_one_branch_for_the_specification_and_the_code(self):
        self.ticket("R-12", "Spec")
        path = self.worktree(SPEC_PREFIX_BRANCH, "R-12 export spec", self.change("csv-export", "R-12"))
        self.commit(path, "R-12 export code")
        self.opened(SPEC_PREFIX_BRANCH, "R-12")
        self.assertEqual(self.status("R-12"), "Spec")
        self.validate("R-12")
        self.assertEqual(self.status("R-12"), "Code")

    def test_second_branch_before_the_validation(self):
        self.ticket("R-12", "Spec")
        self.worktree(SPEC_PREFIX_BRANCH)
        self.worktree(CODE_BRANCH)
        self.opened(CODE_BRANCH, "R-12")
        self.assertEqual(self.status("R-12"), "Spec")
        # Control: the same event does move a ticket that has no specification.
        self.ticket("R-13", "To do")
        self.worktree("feat/r13-other")
        self.opened("feat/r13-other", "R-13")
        self.assertEqual((self.status("R-13"), self.status("R-12")), ("Code", "Spec"))

    def test_specification_on_main_not_validated(self):
        self.ticket("R-12", "To do")
        self.on_main("export spec", self.change("csv-export", "R-12"))
        self.worktree(CODE_BRANCH)
        self.opened(CODE_BRANCH, "R-12")
        self.assertEqual(self.status("R-12"), "Spec")

    def test_ticket_without_a_specification(self):
        self.ticket("R-12", "To do")
        self.worktree(CODE_BRANCH)
        output = self.opened(CODE_BRANCH, "R-12")
        self.assertEqual(self.status("R-12"), "Code")
        self.assertIn("R-12: To do -> Code", output)

    def test_ticket_already_in_code(self):
        self.ticket("R-12", "Code")
        self.worktree(CODE_BRANCH)
        self.worktree("feat/r12-second")
        self.opened("feat/r12-second", "R-12")
        self.assertEqual(self.status("R-12"), "Code")
        self.assertEqual(self.writes(), [])
        # Control: the same event does write a ticket that is not yet in Code.
        self.ticket("R-13", "To do")
        self.worktree("feat/r13-other")
        self.opened("feat/r13-other", "R-13")
        self.assertEqual(self.status("R-13"), "Code")
        self.assertEqual(self.writes("R-12"), [])

    def test_unanswered_question(self):
        self.ticket("R-12", "Code")
        self.ask("R-12", "Which format?")
        self.worktree(CODE_BRANCH)
        self.opened(CODE_BRANCH, "R-12")
        self.assertEqual(self.status("R-12"), "Waiting")

    def test_no_ticket_named(self):
        self.ticket("R-12", "To do")
        self.worktree("feat/export")
        output = self.opened("feat/export")
        self.assertIn("branch feat/export has no ticket", output)
        self.assertEqual(self.writes(), [])

    def test_specification_validated(self):
        self.ticket("R-12", "Spec")
        self.validate("R-12")
        self.assertEqual(self.status("R-12"), "Code")
        self.assertIn(("R-12", "spec-validated"), [line[:2] for line in self.log_lines()])

    def test_specification_validated_while_waiting(self):
        self.ticket("R-12", "Spec")
        self.worktree(SPEC_PREFIX_BRANCH, "R-12 export spec", self.change("csv-export", "R-12"))
        self.ask("R-12", "Which format?")
        self.validate("R-12")
        self.assertEqual(self.status("R-12"), "Waiting")
        self.answered("R-12")
        self.assertEqual(self.status("R-12"), "Code")


class Review(harness.Project):
    """Requirement: Only the independent review sets Review."""

    def test_review_opened(self):
        self.ticket("R-12", "Code")
        self.event("review-opened", "--ticket", "R-12")
        self.assertEqual(self.status("R-12"), "Review")

    def test_fixes_asked(self):
        self.ticket("R-12", "Code")
        self.event("review-opened", "--ticket", "R-12")
        self.assertEqual(self.status("R-12"), "Review")
        self.event("review-closed", "--ticket", "R-12", "--result", "fixes")
        self.assertEqual(self.status("R-12"), "Code")

    def test_no_review(self):
        self.ticket("R-12", "Code")
        self.worktree(CODE_BRANCH, "R-12 export")
        self.deliver(CODE_BRANCH)
        self.assertEqual(self.status("R-12"), "Code")
        self.assertEqual(self.comments("R-12"), [f"On main: {self.head_of_main()[:7]}"])
        self.assertNotIn("Review", [item.get("status") for item in self.writes()])

    def test_tracker_down_at_the_opening(self):
        self.ticket("R-12", "Code")
        self.down()
        output = self.event("review-opened", "--ticket", "R-12")
        self.assertIn("R-12: not updated", output)
        self.assertIn(("R-12", "review-opened"), [line[:2] for line in self.log_lines()])


class Release(harness.Project):
    """Requirement: No event changes the release."""

    def delivered_then_reverted(self, release, published=(), current=None):
        self.releases(current=current, published=published)
        self.ticket("R-12", "Code", release=release)
        self.push_and_close_worktree(CODE_BRANCH, "R-12 export")
        self.passed()
        self.assert_delivered("R-12")
        self.revert(self.head_of_main(), "wrong format")

    def test_delivered_in_another_release(self):
        self.releases(current="Alpha")
        self.ticket("R-12", "Code", release="Beta")
        self.push_and_close_worktree(CODE_BRANCH, "R-12 export")
        self.passed()
        self.assert_delivered("R-12")
        self.assertEqual(self.release("R-12"), "Beta")
        self.assertEqual([item for item in self.writes() if "release" in item], [])

    def test_reverted_release_not_published(self):
        self.delivered_then_reverted("Alpha", current="Beta")
        self.assert_open("R-12", "Backlog")
        self.assertEqual(self.release("R-12"), "Alpha")

    def test_reverted_release_published(self):
        self.delivered_then_reverted("Alpha", published=("Alpha",), current="Beta")
        self.assert_open("R-12", "Backlog")
        self.assertEqual(self.release("R-12"), "Beta")

    def test_reverted_no_current_release(self):
        self.delivered_then_reverted("Alpha", published=("Alpha",))
        self.assert_open("R-12", "Backlog")
        self.assertEqual(self.release("R-12"), "Alpha")

    def test_ticket_without_a_release(self):
        self.releases(current="Alpha")
        self.ticket("R-12", "To do")
        self.worktree(CODE_BRANCH)
        self.opened(CODE_BRANCH, "R-12")
        self.assertEqual(self.status("R-12"), "Code")
        self.assertIsNone(self.release("R-12"))


if __name__ == "__main__":
    unittest.main()
