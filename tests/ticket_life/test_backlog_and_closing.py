"""Ticket life (R-1064): work undone or set aside, and the explicit commands that drop or close.

One test per scenario of the spec; the name of the test is the name of the scenario.

    python3 -I -B -m unittest discover -s tests/ticket_life -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402

CODE_BRANCH = "feat/r12-export"


class Backlog(harness.Project):
    """Requirement: Work undone or set aside returns to Backlog."""

    def on_main_in_code(self, release=None, message="R-12 export", rank=3):
        self.releases(current="Alpha")
        self.ticket("R-12", "Code", release=release, rank=rank)
        return self.push_and_close_worktree(CODE_BRANCH, message)

    def delivered(self):
        sha = self.on_main_in_code("Alpha")
        self.passed()
        self.assert_delivered("R-12")
        return sha

    def test_set_aside(self):
        self.ticket("R-12", "Code", rank=3)
        path = self.worktree(CODE_BRANCH, "R-12 export")
        tip = self.git(path, "rev-parse", "HEAD")
        self.event("set-aside", "--ticket", "R-12")
        self.assert_open("R-12", "Backlog")
        self.assertIsNone(self.of("R-12")["rank"])
        self.assertFalse(path.exists())
        self.assertEqual(self.tag(f"archive/{CODE_BRANCH}"), tip)

    def test_reopened_by_command(self):
        self.ticket("R-12", "Delivered", state="closed", release="Alpha", rank=3)
        self.event("reopen", "--ticket", "R-12", "--reason-file", self.text("wrong format"))
        self.assert_open("R-12", "Backlog")
        self.assertIsNone(self.of("R-12")["rank"])
        self.assertEqual(self.release("R-12"), "Alpha")
        self.assertEqual(len(self.comments("R-12")), 1)
        self.assertIn("wrong format", self.comments("R-12")[0])

    def test_reverted_before_the_green_pass(self):
        sha = self.on_main_in_code("Alpha")
        undone = self.revert(sha, "wrong format")
        self.assert_open("R-12", "Backlog")
        self.assertEqual(self.release("R-12"), "Alpha")
        self.assertIsNone(self.of("R-12")["rank"])
        self.assertEqual(self.comments("R-12")[-1], f"Reverted by {undone}: wrong format")

    def test_reverted_after_delivery(self):
        sha = self.delivered()
        undone = self.revert(sha, "wrong format")
        self.assert_open("R-12", "Backlog")
        self.assertIn(undone, self.comments("R-12")[-1])
        self.assertIn("wrong format", self.comments("R-12")[-1])

    def test_revert_without_a_reason(self):
        sha = self.delivered()
        undone = self.revert(sha)
        self.assertEqual(self.comments("R-12")[-1], f"Reverted by {undone}: no reason given")

    def test_revert_of_a_commit_that_names_two_tickets(self):
        self.ticket("R-12", "Code")
        self.ticket("R-15", "Code")
        sha = self.push_and_close_worktree("feat/export", "export of the rentals\n\nTickets: R-12, R-15")
        self.revert(sha, subject="Revert the export of the rentals")
        self.assert_open("R-12", "Backlog")
        self.assert_open("R-15", "Backlog")

    def test_reverted_while_waiting(self):
        sha = self.on_main_in_code()
        self.ask("R-12", "Which format?")
        undone = self.revert(sha, "wrong format")
        self.assertEqual(self.status("R-12"), "Waiting")
        self.assertEqual(self.comments("R-12")[-1], f"Reverted by {undone}: wrong format")

    def test_taken_up_again(self):
        sha = self.on_main_in_code()
        self.revert(sha, "wrong format")
        self.assert_open("R-12", "Backlog")
        self.worktree("feat/r12-again")
        self.opened("feat/r12-again", "R-12")
        self.assertEqual(self.status("R-12"), "Code")


class ByHand(harness.Project):
    """Requirement: Dropping and closing by hand are explicit commands."""

    REASON = "replaced by a setting"

    def with_worktree(self, key="R-12", branch=CODE_BRANCH):
        self.ticket(key, "Code")
        path = self.worktree(branch, f"{key} export")
        return path, self.git(path, "rev-parse", "HEAD")

    def drop(self, key="R-12", code=0):
        return self.event("drop", "--ticket", key, "--reason-file", self.text(self.REASON), code=code)

    def assert_dropped(self):
        self.assertEqual((self.status("R-12"), self.of("R-12")["state"]), ("Dropped", "closed"))
        self.assertEqual(len(self.comments("R-12")), 1)
        self.assertIn(self.REASON, self.comments("R-12")[0])

    def assert_removed_and_tagged(self, path, tip):
        self.assertFalse(path.exists())
        self.assertFalse(self.branch_exists(CODE_BRANCH))
        self.assertEqual(self.tag(f"archive/{CODE_BRANCH}"), tip)

    def test_dropped(self):
        path, tip = self.with_worktree()
        self.drop()
        self.assert_dropped()
        self.assert_removed_and_tagged(path, tip)

    def test_no_worktree_to_remove(self):
        marker = self.base / "removal-tried"
        self.ticket_setting(remove_command=["touch", str(marker)])
        self.ticket("R-12", "Code")
        self.drop()
        self.assert_dropped()
        self.assertFalse(marker.exists())

    def test_reason_missing(self):
        path, _ = self.with_worktree()
        output = self.event("drop", "--ticket", "R-12", code=2)
        self.assertIn("--reason-file", output)
        self.assertTrue(path.exists())
        self.assertEqual(self.writes(), [])

    def test_parent_with_an_open_sub_ticket(self):
        path, _ = self.with_worktree("R-20", "feat/r20-parent")
        self.ticket("R-21", "Code", parent="R-20")
        output = self.drop("R-20", code=1)
        self.assertIn("R-21", output)
        self.assertTrue(path.exists())
        self.assertEqual(self.tag("archive/feat/r20-parent"), "")
        self.assertEqual(self.writes(), [])

    def test_ticket_not_written_after_a_drop(self):
        path, tip = self.with_worktree()
        self.down("write")
        output = self.drop()
        self.assertIn("R-12: not updated (worktree removed, ticket still to close)", output)
        self.assert_removed_and_tagged(path, tip)
        self.assert_open("R-12", "Code")

    def test_tickets_unreadable_at_a_drop(self):
        path, tip = self.with_worktree()
        self.down("read")
        output = self.drop()
        self.assertIn("R-12: not updated (worktree removed, sub-tickets not checked, ticket still to close)", output)
        self.assert_removed_and_tagged(path, tip)
        self.assertEqual(self.writes(), [])

    def test_drop_run_again(self):
        self.with_worktree()
        self.down("read")
        self.drop()
        self.up()
        self.drop()
        self.assert_dropped()

    def test_tracker_down_at_a_closing(self):
        self.ticket("R-12", "Code")
        self.ticket("R-15", "Delivered", state="closed")
        self.down()
        calls = {"R-12": ("close", "--proof-file", "setting changed on 2027-03-10"),
                 "R-15": ("reopen", "--reason-file", "wrong format")}
        for key, (command, option, content) in calls.items():
            with self.subTest(command):
                output = self.event(command, "--ticket", key, option, self.text(content), code=3)
                self.assertIn(f"{key}: not updated, run the same command again", output)

    def test_work_without_a_commit(self):
        self.ticket("R-12", "To do")
        self.event("close", "--ticket", "R-12", "--proof-file", self.text("setting changed on 2027-03-10"))
        self.assert_delivered("R-12")
        self.assertEqual(len(self.comments("R-12")), 1)
        self.assertIn("setting changed on 2027-03-10", self.comments("R-12")[0])


if __name__ == "__main__":
    unittest.main()
