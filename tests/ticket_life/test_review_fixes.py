"""Ticket life (R-1064): the scenarios added after the code review.

One test per scenario of the spec; the name of the test is the name of the scenario. The scenarios of the end of a push are in
tests/after_push/test_ticket_life_push.py.

    python3 -I -B -m unittest discover -s tests/ticket_life -q
"""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402

CODE_BRANCH = "feat/r12-export"
WAITS = "the ticket waits for the user"
AFTER_REOPENING = "2026-03-11"   # later than the date the fake tracker gives to a reopening


class Case(harness.Project):
    def work(self, key="R-12", branch=None):
        """A worktree with one commit of the ticket; (its folder, the commit)."""
        path = self.worktree(branch or CODE_BRANCH, f"{key} export")
        return path, self.git(path, "rev-parse", "HEAD")

    def pushed_work(self, key="R-12", branch=CODE_BRANCH, day="2026-03-01"):
        """A branch with one commit of that day, pushed (event included), its worktree then removed."""
        self.commit(self.worktree(branch), f"{key} export", day=day)
        self.deliver(branch)
        self.remove_worktree(branch)
        return self.head_of_main()

    def revert_range(self, commit):
        """(the two ends of the push of the revert of `commit`, the short name of the revert)."""
        before = self.head_of_main()
        sha = self.revert(commit, "wrong format")
        return before, self.head_of_main(), sha

    def replay(self, before, after):
        return self.event("pushed", "--branch", "main", "--from", before, "--to", after)

    def on_main_comments(self, key):
        return [text for text in self.comments(key) if text.startswith("On main")]

    def revert_comments(self, key):
        return [text for text in self.comments(key) if text.startswith("Reverted by")]

    def set_status(self, key, status):
        data = self.data()
        next(item for item in data["issues"] if item["number"] == harness.number(key))["status"] = status
        self.save(data)

    def close(self, key, proof):
        return self.event("close", "--ticket", key, "--proof-file", self.text(proof))

    def reopen(self, key, reason, code=0):
        return self.event("reopen", "--ticket", key, "--reason-file", self.text(reason), code=code)


class TrackerAndOpening(Case):
    def test_no_direct_call_to_the_ticket_service(self):
        fakes, called = self.base / "fakes", self.base / "called"
        fakes.mkdir()
        for name in ("gh", "curl"):
            (fakes / name).write_text(f'#!/bin/sh\necho {name} >> "{called}"\n', encoding="utf-8")
            (fakes / name).chmod(0o755)
        self.env["PATH"] = f"{fakes}:{self.env['PATH']}"
        for number in (12, 13, 14, 15):
            self.ticket(f"R-{number}", "To do")
        self.worktree("spec/r12-export")
        self.opened("spec/r12-export", "R-12")
        self.validate("R-12")
        self.event("review-opened", "--ticket", "R-12")
        self.event("review-closed", "--ticket", "R-12", "--result", "passed")
        self.ask("R-12", "Which format?")
        self.answered("R-12")
        self.ask("R-12", "Which columns?")
        self.withdraw("R-12", "one format left")
        self.remove_worktree("spec/r12-export")
        self.pushed_work()
        self.passed()
        self.event("set-aside", "--ticket", "R-13")
        self.event("drop", "--ticket", "R-14", "--reason-file", self.text("not needed"))
        self.close("R-15", "setting changed")
        self.reopen("R-15", "setting lost")
        self.assertFalse(called.exists(), called.read_text(encoding="utf-8") if called.exists() else "")
        self.assertEqual(sorted({item["number"] for item in self.writes()}), [12, 13, 14, 15])

    def test_unknown_status_name(self):
        self.ticket("R-12", "Code")
        cases = (("statuses", {"wating": "On hold"}), ("comments", {"merged": "Merged"}), ("statuses", {"waiting": ""}),
                 ("comments", {"on_main": ""}))
        for setting, value in cases:
            with self.subTest(setting=setting, value=value):
                self.settings({**self.read_settings(), "ticket_life": {**self.read_settings()["ticket_life"], setting: value}})
                output = self.ask("R-12", "Which format?", code=78)
                self.assertIn(setting, output)
                self.assertEqual(self.writes(), [])
                self.ticket_setting(**{setting: None})

    def test_status_outside_the_settings(self):
        self.ticket("R-12", "Triage")
        self.worktree(CODE_BRANCH)
        output = self.opened(CODE_BRANCH, "R-12")
        self.assertIn("R-12: status not known to the settings, not moved", output)
        self.assertEqual(self.status("R-12"), "Triage")
        self.assertEqual(self.writes(), [])


class WaitingCommands(Case):
    """Requirement: A ticket that waits for the user is not set aside, dropped, reopened or closed."""

    COMMANDS = (("set-aside", None), ("drop", "--reason-file"), ("reopen", "--reason-file"), ("close", "--proof-file"))

    def command(self, key, name, option, code):
        extra = [option, self.text("not needed")] if option else []
        return self.event(name, "--ticket", key, *extra, code=code)

    def test_command_on_a_waiting_ticket(self):
        self.ticket("R-12", "Code")
        path, _ = self.work()
        self.ask("R-12", "Which format?")
        before, lines = self.of("R-12"), self.log_lines()
        for name, option in self.COMMANDS:
            with self.subTest(name):
                self.assertIn(WAITS, self.command("R-12", name, option, code=1))
                self.assertTrue(path.exists())
                self.assertEqual(self.tag(f"archive/{CODE_BRANCH}"), "")
                self.assertEqual(self.of("R-12"), before)
                self.assertEqual(self.log_lines(), lines)

    def test_question_only_in_the_log(self):
        self.ticket("R-12", "Code")
        path, _ = self.work()
        self.down()
        self.ask("R-12", "Which format?")
        for name, option in self.COMMANDS[:2]:
            with self.subTest(name):
                self.command("R-12", name, option, code=1)
                self.assertTrue(path.exists())
                self.assertEqual(self.tag(f"archive/{CODE_BRANCH}"), "")

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root reads every file")
    def test_log_not_readable_at_a_command(self):
        log = self.base / "ticket-life.log"
        log.write_text("", encoding="utf-8")
        log.chmod(0)
        self.ticket_setting(log_file=str(log))
        self.ticket("R-12", "Code")
        self.ticket("R-15", "Delivered", state="closed")
        path, _ = self.work()
        before = [self.of("R-12"), self.of("R-15")]
        for name, option in self.COMMANDS:
            key = "R-15" if name == "reopen" else "R-12"   # a reopening is for a closed ticket
            with self.subTest(name):
                self.command(key, name, option, code=1)
                self.assertTrue(path.exists())
                self.assertEqual([self.of("R-12"), self.of("R-15")], before)

    def test_set_aside_after_a_withdrawal(self):
        self.ticket("R-12", "Code", rank=3)
        self.work()
        self.ask("R-12", "Which format?")
        self.withdraw("R-12", "the export was removed")
        self.event("set-aside", "--ticket", "R-12")
        self.assert_open("R-12", "Backlog")
        self.assertIsNone(self.of("R-12")["rank"])


class GreenPass(Case):
    def test_question_not_yet_on_the_ticket(self):
        self.ticket("R-12", "Code")
        self.down()
        self.ask("R-12", "Which format?")
        self.up()
        self.pushed_work()
        output = self.passed()
        self.assertIn("R-12: not delivered, a question is open", output)
        self.assert_open("R-12", "Code")
        self.answered("R-12")
        self.passed()
        self.assert_delivered("R-12")

    def test_pass_on_an_older_commit(self):
        self.ticket("R-12", "Code")
        self.ask("R-12", "Which format?")
        older = self.head_of_main()
        self.pushed_work()
        self.passed()
        self.passed(older)
        self.assert_open("R-12", "Waiting")
        self.answered("R-12")
        self.assert_delivered("R-12")

    def test_revert_of_a_revert(self):
        self.ticket("R-12", "Code")
        self.revert(self.pushed_work(), "wrong format")
        self.revert(self.head_of_main(), "the format was right")
        self.set_status("R-12", "Code")
        self.passed()
        self.assert_delivered("R-12")


class Parents(Case):
    """Requirement: A parent follows its sub-tickets."""

    def test_parent_not_written_by_the_pass(self):
        self.ticket("R-20", "Code")
        self.ticket("R-21", "Code", parent="R-20")
        self.pushed_work("R-21", "feat/r21-child")
        (self.tracker / "write-down-20").touch()
        self.passed()
        self.assert_delivered("R-21")
        self.assert_open("R-20", "Code")
        (self.tracker / "write-down-20").unlink()
        self.passed()
        self.assert_delivered("R-20")

    def test_last_sub_ticket_delivered_by_an_answer(self):
        self.ticket("R-20", "Code")
        self.ticket("R-21", "Code", parent="R-20")
        self.ask("R-21", "Which format?")
        self.pushed_work("R-21", "feat/r21-child")
        self.passed()
        self.assert_open("R-21", "Waiting")
        self.answered("R-21")
        self.assert_delivered("R-21")
        self.passed()
        self.assert_delivered("R-20")

    def test_one_sub_ticket_dropped_one_delivered(self):
        self.ticket("R-20", "Code")
        self.ticket("R-21", "Dropped", state="closed", parent="R-20")
        self.ticket("R-22", "Delivered", state="closed", parent="R-20")
        self.passed()
        self.assert_delivered("R-20")

    def test_parent_reopened_by_hand(self):
        self.ticket("R-20", "Delivered", state="closed")
        self.ticket("R-21", "Delivered", state="closed", parent="R-20")
        self.reopen("R-20", "a case is missing")
        self.passed()
        self.assert_open("R-20", "Backlog")


class LateRevert(Case):
    """Requirement: A revert judged late does not undo the rework."""

    def test_revert_played_again_after_the_rework(self):
        self.releases(current="Beta", published=("Alpha",))
        self.ticket("R-12", "Code", release="Alpha")
        sha = self.pushed_work()
        self.passed()
        before, after, _ = self.revert_range(sha)
        self.pushed_work(branch="feat/r12-rework", day=AFTER_REOPENING)
        self.passed()
        self.assert_delivered("R-12")
        release, written = self.release("R-12"), self.writes()
        self.replay(before, after)
        self.assert_delivered("R-12")
        self.assertEqual(self.release("R-12"), release)
        self.assertEqual(len(self.revert_comments("R-12")), 1)
        self.assertEqual(self.writes(), written)

    def test_revert_judged_after_the_rework(self):
        self.releases(current="Beta", published=("Alpha",))
        self.ticket("R-12", "Code", release="Alpha")
        sha = self.pushed_work()
        self.down()
        before, after, undone = self.revert_range(sha)
        self.up()
        self.pushed_work(branch="feat/r12-rework", day=AFTER_REOPENING)
        told = self.on_main_comments("R-12")
        self.replay(before, after)
        self.assert_open("R-12", "Code")
        self.assertEqual(self.release("R-12"), "Alpha")
        self.assertEqual(self.revert_comments("R-12"), [f"Reverted by {undone}: wrong format"])
        self.assertEqual(self.on_main_comments("R-12"), told)

    def test_second_revert_after_a_rework(self):
        self.ticket("R-12", "Code", rank=3)
        sha = self.pushed_work()
        self.down()
        before, after, _ = self.revert_range(sha)
        rework = self.pushed_work(branch="feat/r12-rework", day=AFTER_REOPENING)
        self.revert(rework, "still wrong")
        self.up()
        self.replay(before, after)
        self.assert_open("R-12", "Backlog")
        self.assertIsNone(self.of("R-12")["rank"])

    def one_push(self):
        """A delivered R-12, then one push that holds the revert of its work and its rework; the two ends of that push."""
        self.ticket("R-12", "Code")
        sha = self.pushed_work()
        self.passed()
        self.assert_delivered("R-12")
        branch = "fix/r12-again"
        path = self.worktree(branch)
        self.git(path, "revert", "--no-commit", sha)
        self.commit(path, f'Revert "R-12 export"\n\nThis reverts commit {sha}.\n\nwrong format', {"undo.txt": "undo"})
        self.commit(path, "R-12 export again")
        before = self.head_of_main()
        self.deliver(branch)
        self.remove_worktree(branch)
        return before, self.head_of_main()

    def test_revert_and_rework_in_one_push(self):
        self.one_push()
        self.assert_open("R-12", "Backlog")
        self.passed()
        self.assert_open("R-12", "Backlog")
        self.close("R-12", "the revert and the rework are both on main")
        self.assert_delivered("R-12")

    def test_that_push_played_again(self):
        before, after = self.one_push()
        self.close("R-12", "the revert and the rework are both on main")
        self.replay(before, after)
        self.assert_delivered("R-12")
        self.assertEqual(len(self.revert_comments("R-12")), 1)


class Reopening(Case):
    """Requirement: Only a closed ticket is reopened."""

    def reasons(self, key):
        return [text for text in self.comments(key) if "wrong format" in text]

    def test_reopening_of_an_open_ticket(self):
        self.ticket("R-12", "Code")
        self.pushed_work()
        written = self.writes()
        output = self.reopen("R-12", "wrong format", code=1)
        self.assertIn("set-aside", output)
        self.assertEqual(self.writes(), written)
        self.assert_open("R-12", "Code")

    def test_set_aside_instead_of_reopened(self):
        self.ticket("R-12", "Code")
        self.pushed_work()
        self.event("set-aside", "--ticket", "R-12")
        self.passed()
        self.assert_open("R-12", "Backlog")

    def test_same_reopening_twice(self):
        self.ticket("R-12", "Delivered", state="closed")
        self.reopen("R-12", "wrong format")
        self.reopen("R-12", "wrong format")
        self.assertEqual(len(self.reasons("R-12")), 1)

    def test_interrupted_reopening(self):
        self.ticket("R-12", "Delivered", state="closed", rank=3)
        self.reopen("R-12", "wrong format")
        self.set_status("R-12", "Delivered")   # the tracker took the reopening and its comment, not the status
        self.reopen("R-12", "wrong format")
        self.assert_open("R-12", "Backlog")
        self.assertIsNone(self.of("R-12")["rank"])
        self.assertEqual(len(self.reasons("R-12")), 1)


if __name__ == "__main__":
    unittest.main()
