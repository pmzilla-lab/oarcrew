"""Requirement "Unittest suites are measured per file", for another launcher: `record --file-times` reads the recorder's result.

    python3.15 -I -B -m unittest discover -s tests/test_runs -p test_file_time_argument.py -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_case import RecordCase  # noqa: E402


class FileTimeArgument(RecordCase):
    def test_the_result_of_the_recorder_is_read_by_record(self):
        times = self.output("test_a.py\t2\t0.5\tok\nnot a line\ntest_b.py\t3\t1.25\tfail\n")
        self.record("p1", "--suite", "unit", "--result", "green", "--seconds", "2", "--file-times", times)
        run = self.only_run("unit")
        self.assertEqual(run["measured"], "file")
        found = self.rows("SELECT file, tests, seconds, result FROM file_time WHERE suite_run_id = ? ORDER BY file", run["id"])
        self.assertEqual([tuple(row.values()) for row in found],
                         [("test_a.py", 2, 0.5, "ok"), ("test_b.py", 3, 1.25, "fail")])

    def test_a_result_that_is_absent_leaves_the_suite_measured_per_suite(self):
        self.record("p1", "--suite", "unit", "--result", "green", "--seconds", "2",
                    "--file-times", str(self.tmp / "absent"))
        run = self.only_run("unit")
        self.assertEqual(run["measured"], "suite")


if __name__ == "__main__":
    unittest.main()
