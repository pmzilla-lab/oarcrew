"""Requirement: One command says what can be published.

    python3 -I -B -m unittest discover -s tests/after_push -q

One test per scenario of the spec; the name of the test is the name of the scenario.
"""
import unittest

from check_case import GREEN_REF, CheckCase, harness

FIRST = "2026-12-30T18:10:00Z"
SECOND = "2026-12-31T09:20:00Z"


class MainState(CheckCase):
    def setUp(self):
        super().setUp()
        self.forget_moves()

    def forget_moves(self):
        (self.repo / ".git" / "logs" / harness.MAIN_REF).unlink(missing_ok=True)

    def green_line(self):
        return f"after push: last green commit: {self.g}"

    def not_checked(self, commit, since, count):
        return f"after push: main {commit[:7]}: not checked since {since}, commits since the last green commit: {count}"

    def test_green(self):
        b = self.push("R-15")
        self.check()
        refs, writes = self.git(self.repo, "for-each-ref"), self.writes()
        self.git(self.repo, "remote", "set-url", "origin", str(self.base / "absent.git"))
        self.assertEqual(self.state(), [f"after push: main {b[:7]}: green", f"after push: last green commit: {b}"])
        self.assertEqual((self.git(self.repo, "for-each-ref"), self.writes(), len(self.calls())), (refs, writes, 1))

    def test_not_checked(self):
        self.push("R-12", FIRST)
        b = self.push("R-15", SECOND)
        self.assertEqual(self.state(), [self.not_checked(b, "2026-12-30 18:10", 2), self.green_line()])
        self.forget_moves()
        self.assertEqual(self.state(), [self.not_checked(b, "an unknown time", 2), self.green_line()])
        self.assertEqual(self.calls(), [])

    def test_red_then_a_commit_not_checked(self):
        self.recorded(self.g, "web", "green", "onG")
        a = self.push("R-12", FIRST)
        self.plan({"code": 1, "record": [["web", "assertion"]]})
        self.check(code=1)
        self.assertEqual(self.state(), [
            f"after push: main {a[:7]}: red",
            f"after push: red: web (assertion), first run on this commit, candidates since its last green at {self.g[:7]}: {a[:7]} R-12",
            self.green_line()])
        b = self.push("R-15", SECOND)
        self.assertEqual(self.state(), [self.not_checked(b, "2026-12-31 09:20", 2), self.green_line(),
                                        f"after push: last check red at {a[:7]}"])

    def test_green_found_by_another_pass(self):
        b = self.push("R-15")
        self.plan({"code": 1})
        self.check(code=1)
        self.passed(b)
        self.assertEqual(self.state()[0], f"after push: main {b[:7]}: green")

    def test_no_green_commit(self):
        self.git(self.repo, "update-ref", "-d", GREEN_REF)
        b = self.push("R-15", FIRST)
        expected = [f"after push: main {b[:7]}: not checked since 2026-12-30 18:10, no green commit known",
                    "after push: last green commit: none"]
        self.assertEqual(self.state(), expected)
        branch = self.worktree("side", "R-12 aside", start=self.g)
        self.passed(self.git(branch, "rev-parse", "HEAD"))
        self.assertEqual(self.state(), expected)

    def test_main_cannot_be_read(self):
        absent = "refs/remotes/origin/absent"
        self.set("after_push", main_ref=absent)
        self.assertIn(absent, "\n".join(self.state(code=1)))


if __name__ == "__main__":
    unittest.main()
