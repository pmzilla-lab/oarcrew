"""Ticket life (R-1064): the keys of the work, the end of a push and the green pass.

One test per scenario of the spec; the name of the test is the name of the scenario. "Red pass" needs the suites of a push:
it is in tests/after_push/test_ticket_life_push.py.

    python3 -I -B -m unittest discover -s tests/ticket_life -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402

CODE_BRANCH = "feat/r12-export"


class Keys(harness.Project):
    """Requirement: The work of a ticket is found by its key."""

    def test_longer_number_is_not_the_key(self):
        self.ticket("R-12", "Code")
        self.ticket("R-120", "Code")
        self.worktree("feat/r120-export", "R-120 export")
        self.deliver("feat/r120-export")
        self.assertEqual(self.comments("R-120"), [f"On main: {self.head_of_main()[:7]}"])
        self.assertEqual(self.writes("R-12"), [])

    def test_keys_on_a_line_of_the_message(self):
        self.ticket("R-12", "Code")
        self.ticket("R-15", "Code")
        self.worktree("feat/export", "export of the rentals\n\nTickets: R-12, R-15")
        self.deliver("feat/export")
        expected = [f"On main: {self.head_of_main()[:7]}"]
        self.assertEqual((self.comments("R-12"), self.comments("R-15")), (expected, expected))

    def test_key_in_the_free_text_of_a_message(self):
        self.ticket("R-12", "Code")
        self.ticket("R-15", "Code")
        self.worktree("feat/r15-export", "R-15 export\n\nsame cause as R-12")
        self.deliver("feat/r15-export")
        self.assertEqual(self.comments("R-15"), [f"On main: {self.head_of_main()[:7]}"])
        self.assertEqual(self.writes("R-12"), [])

    def test_two_branches_for_one_ticket(self):
        self.ticket("R-12", "Review")
        self.worktree(CODE_BRANCH, "R-12 export")
        second = self.worktree("feat/r12-second")
        self.deliver(CODE_BRANCH)
        self.assertEqual(self.status("R-12"), "Code")
        self.assertEqual(self.comments("R-12"), [])
        self.git(second, "reset", "--quiet", "--hard", "origin/main")
        self.commit(second, "R-12 second part")
        self.remove_worktree(CODE_BRANCH)
        self.deliver("feat/r12-second")
        self.assertEqual(self.comments("R-12"), [f"On main: {self.head_of_main()[:7]}"])


class Push(harness.Project):
    """Requirement: A push tells the ticket what reached main."""

    def test_everything_pushed(self):
        self.ticket("R-12", "Review")
        self.worktree(CODE_BRANCH, "R-12 export")
        self.deliver(CODE_BRANCH)
        self.assert_open("R-12", "Review")
        self.assertEqual(self.comments("R-12"), [f"On main: {self.head_of_main()[:7]}"])

    def test_a_part_pushed(self):
        self.ticket("R-12", "Review")
        self.on_main("R-12 export spec", self.change("csv-export", "R-12"))
        self.validate("R-12")
        self.worktree(CODE_BRANCH, "R-12 first part")
        self.deliver(CODE_BRANCH)
        self.assertEqual(self.status("R-12"), "Code")
        self.assertEqual(self.comments("R-12"), [])

    def test_specification_alone_pushed(self):
        self.ticket("R-12", "Review")
        self.worktree("spec/r12-export", "R-12 export spec", self.change("csv-export", "R-12"))
        self.deliver("spec/r12-export")
        self.assertEqual(self.status("R-12"), "Spec")
        self.assertEqual(self.comments("R-12"), [])

    def test_two_tickets_on_one_branch(self):
        self.ticket("R-12", "Code")
        self.ticket("R-15", "Code")
        path = self.worktree("feat/export", "R-12 export", self.change("csv-export", "R-12", archived=True))
        self.commit(path, "R-15 import", self.change("csv-import", "R-15"))
        self.commit(path, "R-15 import code")
        self.deliver("feat/export")
        self.assertEqual(self.comments("R-12"), [f"On main: {self.head_of_main()[:7]}"])
        self.assertEqual(self.comments("R-15"), [])

    def test_only_the_local_main_moved(self):
        self.ticket("R-12", "Review")
        hook = self.base / "remote.git" / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        before = self.head_of_main()
        sha = self.commit(self.repo, "R-12 export")
        with self.assertRaises(harness.subprocess.CalledProcessError):
            self.git(self.repo, "push", "--quiet", "origin", "main")
        self.event("pushed", "--branch", "main", "--from", before, "--to", sha)
        self.assertEqual(self.writes(), [])
        # Control: once the remote takes the push, the same event writes the ticket.
        hook.unlink()
        self.git(self.repo, "push", "--quiet", "origin", "main")
        self.event("pushed", "--branch", "main", "--from", before, "--to", sha)
        self.assertEqual(self.comments("R-12"), [f"On main: {sha[:7]}"])

    def test_commit_without_a_key(self):
        self.ticket("R-12", "Code")
        self.worktree("feat/export", "export of the rentals")
        output = self.deliver("feat/export")
        self.assertIn("no key in the pushed commits", output)
        self.assertEqual(self.writes(), [])


class GreenPass(harness.Project):
    """Requirement: The green pass delivers the ticket."""

    def delivered(self, key="R-12", branch=CODE_BRANCH):
        self.push_and_close_worktree(branch, f"{key} export")
        self.passed()
        self.assert_delivered(key)

    def test_ticket_in_the_tested_commit(self):
        self.ticket("R-12", "Code")
        self.delivered()

    def test_pushed_after_the_tested_commit(self):
        self.ticket("R-12", "Code")
        self.ticket("R-13", "Code")
        tested = self.push_and_close_worktree("feat/r13-other", "R-13 other")
        self.push_and_close_worktree(CODE_BRANCH, "R-12 export")
        self.passed(tested)
        self.assert_delivered("R-13")
        self.assert_open("R-12", "Code")
        self.passed()
        self.assert_delivered("R-12")

    def test_reopened_ticket(self):
        self.ticket("R-12", "Code")
        self.delivered()
        self.event("reopen", "--ticket", "R-12", "--reason-file", self.text("wrong format"))
        self.on_main("unrelated work")
        self.passed()
        self.assert_open("R-12", "Backlog")

    def test_taken_up_again_after_a_revert(self):
        self.ticket("R-12", "Code")
        self.delivered()
        self.revert(self.head_of_main(), "wrong format")
        self.worktree("feat/r12-again")
        self.opened("feat/r12-again", "R-12")
        self.passed()
        self.assert_open("R-12", "Code")

    def test_reworked_without_a_worktree(self):
        self.ticket("R-12", "Backlog", reopened_at="2026-03-10T09:00:00Z")
        self.on_main("R-12 export again", day="2026-03-11")
        self.passed()
        self.assert_delivered("R-12")

    def test_worktree_still_there(self):
        self.ticket("R-12", "Code")
        self.ticket("R-13", "Code")
        path = self.worktree(CODE_BRANCH, "R-12 export")
        self.deliver(CODE_BRANCH)
        (path / "app.txt").write_text("modified\n", encoding="utf-8")
        self.push_and_close_worktree("feat/r13-other", "R-13 other")
        self.passed()
        self.assert_delivered("R-13")
        self.assert_open("R-12", "Code")

    def test_sub_ticket_still_open(self):
        self.ticket("R-20", "Code")
        self.ticket("R-21", "Code", parent="R-20")
        self.ticket("R-13", "Code")
        self.push_and_close_worktree("feat/r20-parent", "R-20 parent part")
        self.push_and_close_worktree("feat/r13-other", "R-13 other")
        self.worktree("feat/r21-child", "R-21 child")
        self.passed()
        self.assert_delivered("R-13")
        self.assert_open("R-20", "Code")

    def test_last_sub_ticket_delivered(self):
        self.ticket("R-20", "Code")
        self.ticket("R-21", "Code", parent="R-20")
        self.push_and_close_worktree("feat/r21-child", "R-21 child")
        self.passed()
        self.assert_delivered("R-21")
        self.assert_delivered("R-20")
        closed = [item["number"] for item in self.writes() if item.get("state") == "closed"]
        self.assertEqual(closed, [21, 20])

    def test_every_sub_ticket_dropped(self):
        self.ticket("R-20", "Code")
        self.ticket("R-21", "Dropped", state="closed", parent="R-20")
        self.ticket("R-13", "Code")
        self.push_and_close_worktree("feat/r20-parent", "R-20 parent part")
        self.push_and_close_worktree("feat/r13-other", "R-13 other")
        self.passed()
        self.assert_delivered("R-13")
        self.assert_open("R-20", "Code")


if __name__ == "__main__":
    unittest.main()
