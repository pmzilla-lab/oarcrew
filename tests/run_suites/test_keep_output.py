"""Suite field "keep_output": false, for a suite whose output may hold sensitive values: no output text is written to disk.

    python3 -I -B -m unittest discover -s tests/run_suites -p test_keep_output.py -q

Markers are joined by the suite at run time, so that no file of the project holds one before the run.
"""
import json
import signal
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lock_case import LockCase  # noqa: E402

PRINT = "printf 'MARK-%s\\n' {word}"
RED = PRINT + "; exit 1"
FAILING_TEST = """import unittest


class Sensitive(unittest.TestCase):
    def test_value(self):
        raise ValueError("MARK-" + "HIDDEN")
"""


class KeepOutput(LockCase):
    def declare(self, commands, **fields):
        """`fields`: suite name -> fields added to that suite."""
        project = self.make_project("demo", commands)
        content = json.loads((project / "workshop.json").read_text(encoding="utf-8"))
        for suite in content["launcher"]["suites"]:
            suite.update(fields.get(suite["name"], {}))
        (project / "workshop.json").write_text(json.dumps(content) + "\n", encoding="utf-8")
        return project

    def files_holding(self, marker):
        """Every file of the temporary tree (records, temporary folder, home, project, lock) that holds `marker`."""
        return sorted(str(path.relative_to(self.tmp)) for path in self.tmp.rglob("*")
                      if path.is_file() and marker.encode() in path.read_bytes())

    def rows(self, query):
        connection = sqlite3.connect(self.records / "runs.sqlite3", timeout=10)
        try:
            return connection.execute(query).fetchall()
        finally:
            connection.close()

    def test_a_red_suite_shows_its_result_and_none_of_its_output_on_screen_or_disk(self):
        project = self.declare({"secret": RED.format(word="HIDDEN"), "plain": RED.format(word="SEEN")},
                               secret={"keep_output": False})
        code, output = self.run_pass(project)
        self.assertEqual(code, 1, output)
        self.assertNotIn("MARK-HIDDEN", output)
        self.assertRegex(output, r"(?m)^secret.*ÉCHEC \(code 1")
        self.assertIn("MARK-SEEN", output)
        self.assertEqual(self.files_holding("MARK-HIDDEN"), [])
        # Control: the suite beside it, without the field, keeps its red output.
        self.assertEqual(len(self.files_holding("MARK-SEEN")), 1)
        self.assertEqual(self.rows("SELECT suite, result, code, output_file IS NULL FROM suite_run ORDER BY suite"),
                         [("plain", "red", 1, 0), ("secret", "red", 1, 1)])

    def test_keep_output_true_keeps_the_red_output(self):
        project = self.declare({"unit": RED.format(word="SEEN")}, unit={"keep_output": True})
        code, output = self.run_pass(project)
        self.assertEqual(code, 1, output)
        self.assertEqual(len(self.files_holding("MARK-SEEN")), 1)

    def test_the_record_holds_only_the_result_the_times_and_the_counts(self):
        project = self.declare({"unit": "python3 -I -B -m unittest discover -s tests/unit"}, unit={"keep_output": False})
        (project / "tests" / "unit" / "test_sensitive.py").write_text(FAILING_TEST, encoding="utf-8")
        code, output = self.run_pass(project)
        self.assertEqual(code, 1, output)
        self.assertNotIn("MARK-HIDDEN", output)
        self.assertEqual(self.files_holding("MARK-HIDDEN"), [])
        self.assertEqual(self.rows("SELECT result, tests, output_file, test_in_progress FROM suite_run"),
                         [("red", 1, None, None)])
        self.assertEqual(self.rows("SELECT * FROM failing_test"), [])

    def test_a_suite_past_its_time_limit_writes_no_output(self):
        project = self.declare({"unit": PRINT.format(word="HIDDEN") + "; sleep 30"},
                               unit={"keep_output": False, "timeout": 1})
        code, output = self.run_pass(project)
        self.assertEqual(code, 1, output)
        self.assertNotIn("MARK-HIDDEN", output)
        self.assertEqual(self.files_holding("MARK-HIDDEN"), [])
        self.assertEqual(self.rows("SELECT result, cause, output_file FROM suite_run"), [("red", "timeout", None)])

    def test_an_interrupted_suite_writes_no_output(self):
        started = self.tmp / "started"
        project = self.declare({"unit": PRINT.format(word="HIDDEN") + f"; touch '{started}'; sleep 30"},
                               unit={"keep_output": False})
        process = self.start(project)
        self.wait_for(lambda: started.exists() or process.poll() is not None, "the suite did not start")
        self.assertTrue(started.exists(), "the launcher ended before the suite started")
        process.send_signal(signal.SIGTERM)
        self.finish(process)
        self.assertEqual(self.files_holding("MARK-HIDDEN"), [])
        self.assertEqual(self.rows("SELECT result, cause, output_file FROM suite_run"), [("red", "interrupted", None)])

    def test_a_green_suite_writes_no_output(self):
        project = self.declare({"unit": PRINT.format(word="HIDDEN")}, unit={"keep_output": False})
        code, output = self.run_pass(project)
        self.assertEqual(code, 0, output)
        self.assertNotIn("MARK-HIDDEN", output)
        self.assertEqual(self.files_holding("MARK-HIDDEN"), [])

    def test_keep_output_that_is_not_true_or_false_is_refused(self):
        ran = self.tmp / "ran"
        for value in ("false", 0, 1, None, []):
            with self.subTest(value=value):
                project = self.declare({"unit": f"touch '{ran}'; echo ok"}, unit={"keep_output": value})
                code, output = self.run_pass(project)
                self.assertEqual(code, 2, output)
                self.assertIn("keep_output", output)
                self.assertFalse(ran.exists(), "a suite started")


if __name__ == "__main__":
    unittest.main()
