"""Requirement: A branch to replay is refused before the push.

    python3 -I -B -m unittest discover -s tests/after_push -q

One test per scenario of the spec; the name of the test is the name of the scenario.
"""
import unittest

from check_case import CheckCase

REPLAY = "Replay the branch: git rebase refs/remotes/origin/main, then review and test the new tip"


def commit(sha):
    """A commit as a message may name it: its full identifier or its first 7 characters."""
    return f"(?:{sha}|{sha[:7]})(?![0-9a-f])"


class LinearMain(CheckCase):
    def setUp(self):
        super().setUp()
        self.set("after_push", linear_main=True)
        self.a = self.push("R-12")
        self.ticket("R-20", "Code")
        self.tree = self.worktree("feature-c", "R-20 zzsubject")
        self.c = self.git(self.tree, "rev-parse", "HEAD")
        # A simulation that only notes that it was started, and says green.
        self.started = self.base / "simulated"
        (self.repo / "tools" / "simulation_geste.py").write_text(
            f"open({str(self.started)!r}, 'w').close()\n", encoding="utf-8")

    def ready(self, tip, code=1):
        step = self.base / "step.zsh"
        step.write_text(f"BR=feature-c\nTIP={tip}\nTICKET=R-20\n", encoding="utf-8")
        return self.run_code(code, "ready", "--ticket", "R-20", "--step", str(step))

    def push_tip(self, tip, code=1):
        return self.run_code(code, "push", "--branch", "feature-c", "--tip", tip)

    def remote_main(self):
        return self.git(self.base / "remote.git", "rev-parse", "main")

    def assert_nothing_done(self, main, tip):
        self.assertFalse(self.started.exists(), "the simulation was started")
        self.assert_open("R-20", "Code")
        self.assertEqual(self.writes("R-20"), [])
        self.assertEqual(self.remote_main(), main)
        self.assertEqual(self.ref("refs/heads/feature-c"), tip)

    def merge_main(self):
        self.git(self.tree, "merge", "--quiet", "--no-ff", "-m", "merge main", "refs/remotes/origin/main")
        return self.git(self.tree, "rev-parse", "HEAD")

    def test_main_has_moved(self):
        b = self.push("R-15")
        expected = f"refused, main has moved: {commit(self.c)} is not on top of {commit(b)}\\. {REPLAY}"
        for output in (self.ready(self.c), self.push_tip(self.c)):
            self.assertRegex(output, expected)
        self.assert_nothing_done(b, self.c)

    def test_merge_commit(self):
        b = self.push("R-15")
        m = self.merge_main()
        expected = f"refused, main is linear: merge commit {commit(m)}.*{REPLAY}"
        for output in (self.ready(m), self.push_tip(m)):
            self.assertRegex(output, expected)
        self.assert_nothing_done(b, m)
        # A merge commit below the tip is brought to main all the same.
        n = self.commit(self.tree, "R-20 after the merge")
        self.assertRegex(self.ready(n), expected)
        self.assert_nothing_done(b, n)

    def test_branch_replayed(self):
        b = self.push("R-15")
        self.assertIn("refused, main has moved", self.push_tip(self.c))
        self.git(self.tree, "rebase", "--quiet", "refs/remotes/origin/main")
        replayed = self.git(self.tree, "rev-parse", "HEAD")
        self.ready(replayed, code=0)
        self.assertTrue(self.started.exists(), "the simulation was not started")
        self.push_tip(replayed, code=0)
        self.run_code(0, "done", "--branch", "feature-c", "--ticket", "R-20", "--from", b, "--to", replayed)
        self.assertEqual(self.remote_main(), replayed)
        self.assertEqual(self.git(self.repo, "rev-list", "--parents", f"{b}..{replayed}").split(), [replayed, b])
        self.assertIn(f"On main: {replayed[:7]}", self.comments("R-20"))
        self.assertFalse(self.tree.exists())
        self.assertFalse(self.branch_exists("feature-c"))
        self.assertEqual(self.tag("archive/feature-c"), replayed)

    def test_setting_absent_and_wrong_setting(self):
        self.set("after_push", linear_main=None)
        self.push("R-15")
        m = self.merge_main()
        self.push_tip(m, code=0)
        self.assertEqual(self.remote_main(), m)
        # The merge commit is now on main: it refuses nothing that comes on top of it.
        self.set("after_push", linear_main=True)
        n = self.commit(self.tree, "R-20 on top of main")
        self.push_tip(n, code=0)
        self.assertEqual(self.remote_main(), n)
        self.set("after_push", linear_main="true")
        p = self.commit(self.tree, "R-20 one more")
        self.assertIn("after_push.linear_main", self.push_tip(p))
        self.assertEqual(self.remote_main(), n)


if __name__ == "__main__":
    unittest.main()
