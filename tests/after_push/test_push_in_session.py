"""`after_push.py push` refuses inside a session: no session pushes (docs/process/orchestration.md, rule B1 of docs/process/rules.md).

    python3 -I -B -m unittest discover -s tests/after_push -p test_push_in_session.py -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_after_push as after_push_tests  # noqa: E402


class PushInSession(after_push_tests.Case):
    def remote_tip(self):
        return self.git(self.base, "-C", str(self.base / "remote.git"), "rev-parse", "main").strip()

    def push(self):
        tip = self.git(self.repo, "rev-parse", "one").strip()
        return tip, self.run_tool("push", "--branch", "one", "--tip", tip)

    def test_a_session_pushes_nothing(self):
        self.worktree("one")
        before = self.remote_tip()
        for value in ("1", ""):
            with self.subTest(CLAUDECODE=value):
                self.env["CLAUDECODE"] = value
                _, run = self.push()
                self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
                self.assertIn("no session pushes", run.stdout)
                self.assertEqual(self.remote_tip(), before)

    def test_outside_a_session_the_same_push_is_made(self):
        self.worktree("one")
        tip, run = self.push()
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(self.remote_tip(), tip)


if __name__ == "__main__":
    unittest.main()
