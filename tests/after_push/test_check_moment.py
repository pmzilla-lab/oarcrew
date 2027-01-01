"""Requirement: The project chooses when the check runs.

    python3 -I -B -m unittest discover -s tests/after_push -q

One test per scenario of the spec; the name of the test is the name of the scenario.
"""
import unittest

from check_case import CheckCase


class CheckMoment(CheckCase):
    def test_after_each_push(self):
        for case, value in (("absent", None), ("each", "each")):
            with self.subTest(case):
                if value:
                    self.doCleanups()
                    self.setUp()
                self.set("after_push", check=value)
                a = self.push("R-12")
                self.done("R-12", a)
                self.assertEqual(self.commits_run(), [a])
                self.assertNotIn("feat/r-12", self.calls()[0]["worktrees"])
                self.assertIn("On main", self.calls()[0]["writes"])

    def test_one_grouped_run(self):
        self.set("after_push", check="grouped")
        commits = []
        for key in ("R-12", "R-15"):
            commits.append(self.push(key))
            output = self.done(key, commits[-1])
            self.assertEqual(self.calls(), [])
            self.assertIn(f"after push: main {commits[-1][:7]} not checked, start it with: after_push.py check --wait <minutes>",
                          output.splitlines())
        self.check()
        self.assertEqual(self.commits_run(), [commits[-1]])
        self.assert_delivered("R-12")
        self.assert_delivered("R-15")

    def test_left_to_the_night(self):
        self.set("after_push", check="grouped")
        self.done("R-12", self.push("R-12"))
        b = self.push("R-15")
        self.done("R-15", b)
        self.check(env={"RUN_SUITES_TRIGGER": "night"})
        self.assertEqual([(call["commit"], call["trigger"]) for call in self.calls()], [(b, "night")])

    def test_a_red_main_delays_no_push(self):
        self.push("R-12")
        self.plan({"code": 1})
        self.check(code=1)
        branch, b = self.prepare("R-15")
        (self.repo / "tools" / "simulation_geste.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        step = self.base / "step.zsh"
        step.write_text(f"BR={branch}\nTIP={b}\nTICKET=R-15\n", encoding="utf-8")
        self.run_code(0, "ready", "--ticket", "R-15", "--step", str(step))
        self.run_code(0, "push", "--branch", branch, "--tip", b)
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.git(self.base / "remote.git", "rev-parse", "main"), b)

    def test_wrong_setting(self):
        self.set("after_push", check="nightly")
        a = self.push("R-12")
        path = self.path("feat/r-12")
        output = self.done("R-12", a)
        self.assertTrue(any(line.startswith("after push: warning:") and "after_push.check" in line for line in output.splitlines()), output)
        self.assertEqual(self.calls(), [])
        self.assertFalse(path.exists())
        self.assertEqual(self.comments("R-12"), [f"On main: {a[:7]}"])


if __name__ == "__main__":
    unittest.main()
