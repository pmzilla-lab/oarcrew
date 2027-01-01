"""Requirement "A pass that could not prove everything is incomplete".

    python3 -I -B -m unittest discover -s tests/run_suites -p test_needs.py -q
"""
import json
import sqlite3
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_case import ProjectCase  # noqa: E402

NOT_PROVEN = "run_suites: not proven: web (test_database), api (test_database)"


class Needs(ProjectCase):
    def setUp(self):
        super().setUp()
        self.records = self.tmp / "records"
        self.probes = self.tmp / "probes"

    def declare(self, needs, *suites):
        """`suites`: (name, command, needs or None)."""
        declared = []
        for name, command, wanted in suites:
            self.add(f"tests/{name}/present.txt", "x\n")
            extra = {} if wanted is None else {"needs": wanted}
            declared.append({"name": name, "folder": f"tests/{name}", "command": command, **extra})
        launcher = {"timeout": 60, "records": str(self.records), "project": "demo", "needs": needs, "suites": declared}
        self.add("workshop.json", json.dumps({"launcher": launcher}) + "\n")

    def marker(self, name):
        return self.tmp / f"{name}.ran"

    def three_suites(self, probe, unit_code=0):
        unit = f"test -f '{self.probes}' || echo 'unit ran before the probe'; touch '{self.marker('unit')}'; echo ok; exit {unit_code}"
        self.declare({"test_database": probe},
                     ("unit", unit, None),
                     ("web", f"touch '{self.marker('web')}'; echo ok", ["test_database"]),
                     ("api", f"touch '{self.marker('api')}'; echo ok", ["test_database"]))

    def rows(self, query):
        connection = sqlite3.connect(self.records / "runs.sqlite3", timeout=10)
        try:
            return connection.execute(query).fetchall()
        finally:
            connection.close()

    def assert_not_proven(self):
        self.assertTrue(self.marker("unit").exists())
        self.assertFalse(self.marker("web").exists(), "web was started")
        self.assertFalse(self.marker("api").exists(), "api was started")
        self.assertEqual(self.probes.read_text(), "probed\n")
        self.assertEqual(sorted(self.rows("SELECT suite, result, cause FROM suite_run WHERE suite != 'unit'")),
                         [("api", "not-proven", "prerequisite"), ("web", "not-proven", "prerequisite")])

    def test_a_need_is_absent(self):
        for label, end in {"exit 1": "exit 1", "too long": "sleep 11"}.items():
            with self.subTest(label):
                for path in (self.probes, self.marker("unit"), self.records / "runs.sqlite3"):
                    path.unlink(missing_ok=True)
                self.three_suites(f"echo probed >> '{self.probes}'; {end}")
                began = time.monotonic()
                result = self.launch()
                elapsed = time.monotonic() - began
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                lines = result.stdout.splitlines()
                self.assertIn(NOT_PROVEN, lines)
                self.assertTrue(lines[-1].endswith("0 red, 2 not proven: INCOMPLET"), result.stdout)
                self.assertNotIn("unit ran before the probe", result.stdout)
                self.assert_not_proven()
                if label == "too long":
                    self.assertTrue(10 <= elapsed < 25, elapsed)

    def test_a_red_beside_it(self):
        self.three_suites(f"echo probed >> '{self.probes}'; exit 1", unit_code=1)
        result = self.launch()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(NOT_PROVEN, result.stdout.splitlines())
        self.assert_not_proven()

    def test_a_need_that_is_present(self):
        self.three_suites(f"echo probed >> '{self.probes}'")
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.probes.read_text(), "probed\n")
        self.assertTrue(self.marker("web").exists() and self.marker("api").exists())
        self.assertNotIn("not proven", result.stdout)

    def test_a_need_nobody_declared(self):
        self.declare({"test_database": "true"},
                     ("unit", f"touch '{self.marker('unit')}'", None), ("web", "echo ok", ["databse"]))
        result = self.launch()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"\bweb\b")
        self.assertRegex(result.stderr, r"\bdatabse\b")
        self.assertFalse(self.marker("unit").exists(), "a suite started")

    def test_skipped_tests(self):
        self.declare({}, ("unit", "python3 -I -B -m unittest discover -s tests/unit", None))
        self.add("tests/unit/test_a.py",
                 "import unittest\n\n\nclass Case(unittest.TestCase):\n    def test_ok(self):\n        pass\n\n"
                 "    @unittest.skip('not here')\n    def test_one(self):\n        pass\n\n"
                 "    @unittest.skip('not here')\n    def test_two(self):\n        pass\n")
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lines = result.stdout.splitlines()
        self.assertIn("run_suites: 2 tests skipped: unit 2", lines[:-1])
        self.assertEqual(self.rows("SELECT skipped FROM suite_run"), [(2,)])


if __name__ == "__main__":
    unittest.main()
