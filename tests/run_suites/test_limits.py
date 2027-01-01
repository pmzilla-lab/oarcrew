"""Requirement "A suite can have its own time limit".

    python3 -I -B -m unittest discover -s tests/run_suites -p test_limits.py -q
"""
import json
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_case import WORKSHOP, ProjectCase  # noqa: E402


class Limits(ProjectCase):
    def setUp(self):
        super().setUp()
        self.records = self.tmp / "records"

    def declare(self, timeout, *suites):
        """`suites`: (name, command, extra fields)."""
        declared = []
        for name, command, extra in suites:
            self.add(f"tests/{name}/present.txt", "x\n")
            declared.append({"name": name, "folder": f"tests/{name}", "command": command, **extra})
        content = {"timeout": timeout, "records": str(self.records), "project": "demo", "suites": declared}
        self.add("workshop.json", json.dumps({"launcher": content}) + "\n")

    def limits(self):
        connection = sqlite3.connect(f"file:{self.records / 'runs.sqlite3'}?mode=ro", uri=True, timeout=10)
        try:
            return dict(connection.execute("SELECT suite, time_limit FROM suite_run"))
        finally:
            connection.close()

    def test_limit_of_the_suite(self):
        self.declare(600, ("slow", "sleep 60", {"timeout": 2}), ("other", "echo ok", {}))
        result = self.launch()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("timeout exceeded (2 s)", result.stdout)
        self.assertEqual(self.limits(), {"slow": 2, "other": 600})

    def test_wrong_limit(self):
        for value in (0, "60", True):
            with self.subTest(value=value):
                marker = self.tmp / "started"
                self.declare(600, ("other", f"touch {marker}", {}), ("slow", f"touch {marker}", {"timeout": value}))
                result = self.launch()
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertRegex(result.stderr, r"\bslow\b")
                self.assertRegex(result.stderr, r"\btimeout\b")
                self.assertFalse(marker.exists(), "a suite started")

    def green(self, suite, seconds, pass_id):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(WORKSHOP / "tools" / "test_runs.py"), "record", "--records", str(self.records),
             "--root", str(self.project), "--project", "demo", "--launcher", "other", "--pass", pass_id, "--suite", suite,
             "--result", "green", "--seconds", str(seconds), "--limit", "600"],
            env=self.environment, capture_output=True, encoding="utf-8", timeout=60)
        self.assertTrue(result.stdout.startswith("recorded: "), result.stdout + result.stderr)

    def test_proposed_value(self):
        self.declare(600, ("first", "true", {}), ("second", "true", {}))
        settings = self.project / "workshop.json"
        before = settings.read_bytes()
        for number in range(10):
            self.green("first", 45 if number == 3 else 20, f"p{number}")
            self.green("quick", 5, f"p{number}")
        for number in range(9):
            self.green("second", 45, f"p{number}")
        result = subprocess.run([sys.executable, "-I", "-B", str(WORKSHOP / "tools" / "test_runs.py"), "summary",
                                 "--records", str(self.records)], env=self.environment, capture_output=True,
                                encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        proposed = sorted(line for line in result.stdout.splitlines() if line.startswith("limit proposed:"))
        self.assertEqual(proposed, ["limit proposed: first 90 s (now 600 s)", "limit proposed: quick 60 s (now 600 s)"])
        self.assertEqual(settings.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
