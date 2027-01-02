"""Requirement: A push leads to a check of the tip of main.

    python3 -I -B -m unittest discover -s tests/after_push -q

One test per scenario of the spec; the name of the test is the name of the scenario.
"""
import unittest

from check_case import GREEN_REF, RED_REF, CheckCase


class MainCheck(CheckCase):
    def test_a_push_alone(self):
        a = self.push("R-12")
        self.done("R-12", a)
        b = self.push("R-15")
        self.done("R-15", b)
        self.assertEqual(self.commits_run(), [a, b])
        self.assertEqual(self.calls()[-1]["trigger"], "push")
        self.assertEqual(self.ref(GREEN_REF), b)

    def test_the_place_is_taken(self):
        a = self.push("R-12")
        self.plan({"code": 75})
        output = self.done("R-12", a)
        self.assertIn("suites not started (another run is going on)", output)
        self.assertIn(f"after push: main {a[:7]} not checked, start it again with: after_push.py check --wait <minutes>",
                      output.splitlines())
        self.assertEqual(self.ref(GREEN_REF), self.g)
        self.assert_open("R-12", "Code")

    def test_several_pushes_one_check(self):
        a = self.push("R-12")
        self.plan({"code": 75})
        self.done("R-12", a)
        b = self.push("R-15")
        self.done("R-15", b)
        self.assertEqual(self.commits_run(), [a, b])
        self.assert_delivered("R-12")
        self.assert_delivered("R-15")

    def test_waiting_for_the_place(self):
        a = self.push("R-12")
        branch, b = self.prepare("R-15")
        push_b = ["git", "-C", str(self.repo), "push", "--quiet", "origin", f"{branch}:main"]
        self.plan({"code": 75}, {"code": 75, "run": [push_b]}, {"code": 0})
        self.check("--wait", "5", clock=True)
        self.assertEqual(self.commits_run(), [a, a, b])
        self.assertEqual(self.waits(), [60, 60])
        self.assertEqual(self.ref(GREEN_REF), b)

    def test_place_never_free(self):
        self.push("R-12")
        self.plan(*[{"code": 75}] * 5)
        self.check(code=75, clock=True)
        self.assertEqual((len(self.calls()), self.waits()), (1, []))
        self.check("--wait", "2", code=75, clock=True)
        self.assertEqual((len(self.calls()), self.waits()), (4, [60, 60]))

    def test_already_green(self):
        b = self.push("R-15")
        self.remove_worktree("feat/r-15")
        self.down("read")
        self.check()
        self.up()
        self.assert_open("R-15", "Code")
        output = self.check()
        self.assertIn(f"after push: main {b[:7]}: green", output.splitlines())
        self.assertEqual(self.commits_run(), [b])
        self.assert_delivered("R-15")

    def test_already_red(self):
        b = self.push("R-15")
        self.plan({"code": 1})
        self.check(code=1)
        self.assertEqual(self.ref(RED_REF), b)
        self.git(self.repo, "reflog", "exists", RED_REF)
        self.check(code=1)
        self.assertEqual(len(self.calls()), 1)
        self.check("--again")
        self.assertEqual(self.commits_run(), [b, b])
        self.assertEqual(self.ref(GREEN_REF), b)

    def test_a_red_run_again_on_the_green_commit_is_red_until_a_later_green(self):
        b = self.push("R-15")
        self.check()
        self.assertEqual(self.ref(GREEN_REF), b)
        self.plan({"code": 1})
        self.check("--again", code=1)
        self.assertEqual((self.ref(GREEN_REF), self.ref(RED_REF)), ("", b))
        self.check(code=1)   # no suite: the red verdict of this commit holds
        self.assertEqual(self.state()[0], f"after push: main {b[:7]}: red")
        self.check("--again")
        self.assertEqual(self.ref(GREEN_REF), b)
        self.assertEqual(self.state()[0], f"after push: main {b[:7]}: green")

    def test_main_moves_during_the_check(self):
        a = self.push("R-12")
        branch, b = self.prepare("R-15")
        self.plan({"run": [["git", "-C", str(self.repo), "push", "--quiet", "origin", f"{branch}:main"]]})
        self.check()
        self.assertEqual(self.ref(GREEN_REF), a)
        self.assertTrue(self.state()[0].startswith(f"after push: main {b[:7]}: not checked since "))

    def test_nothing_proven(self):
        self.push("R-12")
        self.plan({"code": 2}, {"signal": "SIGTERM"})
        for expected in ("suites incomplete (code 2), no ticket delivered", "suites interrupted, no ticket delivered"):
            self.assertIn(expected, self.check(code=2))
            self.assertEqual((self.ref(GREEN_REF), self.ref(RED_REF)), (self.g, ""))

    def test_the_green_cannot_be_recorded(self):
        self.push("R-12")
        common = self.git(self.repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
        with open(f"{common}/{GREEN_REF}.lock", "x"):
            pass
        run = self.after_push("check")
        output = run.stdout + run.stderr
        self.assertEqual(self.ref(GREEN_REF), self.g, output)
        self.assertNotEqual(run.returncode, 0, output)
        self.assertTrue(any("warning" in line and "not recorded" in line for line in output.splitlines()), output)

    def test_nothing_to_run_and_wrong_argument(self):
        self.push("R-12")
        command = self.read_settings()["ticket_life"]["suites_command"]
        self.set("ticket_life", suites_command=None)
        self.assertIn("ticket_life.suites_command", self.check(code=2))
        self.set("ticket_life", suites_command=command)
        for wrong in ("0", "1.5", "-3"):
            with self.subTest(wait=wrong):
                output = self.check("--wait", wrong, code=2)
                self.assertIn("--wait", output)
                self.assertNotIn("invalid choice", output)
        self.assertEqual(self.calls(), [])

    def test_done_without_a_suites_command_says_what_version_2_1_0_said(self):
        """Holds before the code: it pins the output that must not change."""
        self.set("ticket_life", suites_command=None)
        a = self.push("R-12")
        path = self.path("feat/r-12")
        output = self.done("R-12", a)
        self.assertEqual([line for line in output.splitlines() if line.startswith("after push:")],
                         [f"after push: worktree removed: {path}"])


if __name__ == "__main__":
    unittest.main()
