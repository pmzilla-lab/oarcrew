"""Requirement "The summary says where the minutes are lost".

    python3.15 -I -B -m unittest discover -s tests/test_runs -q

One test per scenario.
"""
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_case import FAILS, RecordCase, case  # noqa: E402

FIGURES = ("lost: 20.0 minutes, 3 red suite runs",
           "unknown cause: 10.0 minutes (50 %)",
           "by cause: unknown 10.0, timeout 8.0, second_attempt 2.0",
           "by suite: a 10.0, b 8.0, c 2.0",
           "timeout: b, limit 480 s, silent 300 s, test in progress unknown")


class Summary(RecordCase):
    def assert_lines(self, lines, *expected):
        for line in expected:
            self.assertIn(line, lines)

    def figures(self):
        """Green runs, and red runs of 600 s (a, unknown), 480 s (b, timeout) and 120 s (c, second attempt)."""
        self.record("p1", "--suite", "g", "--result", "green", "--seconds", "900")
        self.red("p1", "a", "it broke\n", seconds="600")
        self.record("p1", "--suite", "b", "--result", "timeout", "--seconds", "480", "--limit", "480", "--silent", "300")
        self.red("p1", "c", self.unittest_output({"test_a.py": case(("test_x", FAILS))}), seconds="120")
        self.record("p2", "--suite", "c", "--result", "green", "--seconds", "100")

    def test_exact_figures(self):
        self.figures()
        lines = self.summary()
        self.assert_lines(lines, *FIGURES)
        self.assertNotIn("it broke", "\n".join(lines))

    def test_second_attempts_refused_starts_lost_rows(self):
        self.figures()
        self.record("r1", "--result", "refused", "--seconds", "0")
        self.record("r2", "--result", "refused", "--seconds", "0")
        self.record("p3", "--result", "green", "--seconds", "1", "--not-recorded", "3")
        self.assert_lines(self.summary(), "passed on a second attempt: c 2.0", "refused starts: 2", "rows not recorded: 3")

    def test_launch_checks_of_another_launcher(self):
        """Scenario "summary and another launcher" of "A missing launch check refuses the full pass before any suite"."""
        self.record("r1", "--result", "refused", "--seconds", "0")   # refused by the lock: no name
        self.record("r2", "--result", "refused", "--seconds", "0",
                    "--refused-by", "masking-review", "--refused-by", "security-review")
        self.assert_lines(self.summary(), "refused starts: 2",
                          "refused by a launch check: masking-review 1, security-review 1")

    def test_unknown_without_any_test_seen(self):
        self.red("p1", "a", "it broke\n", seconds="600")
        self.red("p1", "d", "Ran 12 tests in 0.001s\n\nOK\n", seconds="60")
        self.assertEqual(self.only_run("d")["tests"], 12)
        self.assert_lines(self.summary(), "unknown without a test summary: a 10.0")

    def test_duration_unknown(self):
        self.red("p1", "a", "it broke\n", seconds="600")
        dead = subprocess.Popen(["/usr/bin/true"])
        dead.wait()
        self.record("p2", "--suite", "b", "--open", "--pid", str(dead.pid))
        self.assertEqual(self.summary()[0], "lost: 10.0 minutes, 2 red suite runs, 1 of unknown duration")

    def test_nothing_yet(self):
        self.assertEqual(self.summary(), ["no run recorded"])
        self.record("p1", "--suite", "g", "--result", "green", "--seconds", "1")
        self.assertEqual(self.summary("--project", "another"), ["no run recorded"])
        self.assertEqual(self.summary("--since", "2999-01-01"), ["no run recorded"])
        for path in self.records.glob("runs.sqlite3*"):
            path.unlink()
        (self.records / "runs.sqlite3").write_bytes(b"this is not a database, " * 64)
        result = self.tool("summary", "--records", str(self.records))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("record unreadable", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
