"""Requirement: A red names candidates and reverts nothing.

    python3 -I -B -m unittest discover -s tests/after_push -q

One test per scenario of the spec; the name of the test is the name of the scenario.
"""
import subprocess
import sys
import unittest

from check_case import GREEN_REF, LIMIT, CheckCase


class RedCandidates(CheckCase):
    def setUp(self):
        super().setUp()
        self.recorded(self.g, "unit", "green", "onG")
        self.recorded(self.g, "web", "green", "onG")

    def red_check(self, *record):
        self.plan({"code": 1, "record": record})
        return self.check(code=1).splitlines()

    def red_lines(self, lines):
        return [line for line in lines if line.startswith("after push: red")]

    def test_one_change_since_the_last_green(self):
        a = self.push("R-12")
        writes = self.writes()
        lines = self.red_check(["unit", "green"], ["web", "assertion"])
        self.assertTrue(any("suites red (code 1), no ticket delivered" in line for line in lines), lines)
        self.assertEqual(self.red_lines(lines),
                         [f"after push: red: web (assertion), first run on this commit, candidates since its last green at "
                          f"{self.g[:7]}: {a[:7]} R-12"])
        self.assertEqual(self.head_of_main(), a)
        self.assertEqual(self.writes(), writes)

    def test_several_changes_narrowed_by_a_run_before_the_push(self):
        a = self.push("R-12")
        self.recorded(a, "unit", "green", "onA")
        b = self.push("R-15")
        lines = self.red_lines(self.red_check(["unit", "assertion"], ["web", "assertion"]))
        unit = next((line for line in lines if " unit (assertion)" in line), "")
        web = next((line for line in lines if " web (assertion)" in line), "")
        self.assertTrue(unit.endswith(f"candidates since its last green at {a[:7]}: {b[:7]} R-15"), lines)
        self.assertTrue(web.endswith(f"candidates since its last green at {self.g[:7]}: {b[:7]} R-15, {a[:7]} R-12"), lines)

    def test_green_on_a_modified_tree(self):
        a = self.push("R-12")
        self.recorded(a, "web", "green", "onA", modified=True)
        lines = self.red_lines(self.red_check(["web", "assertion"]))
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].endswith(f"candidates since its last green at {self.g[:7]}: {a[:7]} R-12"), lines)

    def test_green_and_red_on_the_same_commit(self):
        a = self.push("R-12")
        self.recorded(a, "unit", "green", "onA")
        self.assertEqual(self.red_lines(self.red_check(["unit", "timeout"])),
                         ["after push: red: unit (timeout), also green on this commit: no candidate"])

    def test_suite_never_green(self):
        a = self.push("R-12")
        expected = "after push: red: new (error), first run on this commit, never green"
        self.assertEqual(self.red_lines(self.red_check(["new", "error"])),
                         [f"{expected}, candidates since the last green commit {self.g[:7]}: {a[:7]} R-12"])

    def test_suite_never_green_without_a_last_green_commit(self):
        self.push("R-12")
        self.git(self.repo, "update-ref", "-d", GREEN_REF)
        self.assertEqual(self.red_lines(self.red_check(["new", "error"])),
                         ["after push: red: new (error), first run on this commit, never green: no candidate"])

    def test_keys_and_long_lists(self):
        commits = [self.on_main(f"R-{number} zzsubject") for number in range(100, 111)]
        commits.append(self.on_main("zzsubject trailer\n\nTickets: R-12, R-15"))
        commits.append(self.on_main("zzsubject without key"))
        output = self.red_check(["web", "assertion"])
        line = next((line for line in output if line.startswith("after push: red: web ")), "")
        listed = line.partition(f"its last green at {self.g[:7]}: ")[2]
        self.assertTrue(listed.startswith(f"{commits[-1][:7]} no ticket, {commits[-2][:7]} R-12+R-15, "), output)
        self.assertTrue(listed.endswith("and 3 more"), output)
        self.assertEqual([sha[:7] in listed for sha in commits], [False] * 3 + [True] * 10)
        for word in ("zzsubject", "Zed Invented", "culprit", "guilty", "fault"):
            self.assertNotIn(word, "\n".join(output).lower() if word.islower() else "\n".join(output))

    def test_no_record(self):
        for case in ("records none", "damaged record", "tool absent"):
            with self.subTest(case):
                if case != "records none":
                    self.doCleanups()
                    self.setUp()
                a = self.push("R-12")
                if case == "records none":
                    self.set("launcher", records="none")
                elif case == "damaged record":
                    (self.base / "records" / "runs.sqlite3").write_bytes(b"not a database" * 100)
                else:
                    (self.repo / "tools" / "test_runs.py").unlink()
                self.assertEqual(self.red_lines(self.red_check()),
                                 [f"after push: red suites not known (no record), candidates since the last green commit "
                                  f"{self.g[:7]}: {a[:7]} R-12"])

    def test_done_run_from_the_worktree_it_removes(self):
        a = self.push("R-12")
        worktree = self.path("feat/r-12")
        self.plan({"code": 1, "record": [["unit", "green"], ["web", "assertion"]]})
        run = subprocess.run([sys.executable, "-I", "-B", str(worktree / "tools" / "after_push.py"), "done", "--branch",
                              "feat/r-12", "--ticket", "R-12", "--from", self.g, "--to", a],
                             env=self.env, cwd=self.base, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=LIMIT)
        output = run.stdout + run.stderr
        self.assertEqual(run.returncode, 0, output)
        self.assertFalse(worktree.exists(), output)
        self.assertEqual(self.commits_run(), [a], output)
        self.assertEqual(self.red_lines(output.splitlines()),
                         [f"after push: red: web (assertion), first run on this commit, candidates since its last green at "
                          f"{self.g[:7]}: {a[:7]} R-12"], output)
        self.assertNotIn("candidates of the red not read", output)

    def test_corrected_forward(self):
        a = self.push("R-12")
        self.remove_worktree("feat/r-12")
        self.red_check(["web", "assertion"])
        b = self.push("R-15")
        self.done("R-15", b)
        self.assertEqual(self.ref(GREEN_REF), b)
        self.assert_delivered("R-12")
        self.assert_delivered("R-15")
        self.assertNotIn(a[:7], "\n".join(self.state()))


if __name__ == "__main__":
    unittest.main()
