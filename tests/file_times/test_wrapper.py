"""Requirement "Unittest suites are measured per file": a wrapper that starts unittest itself.

    python3.15 -I -B -m unittest discover -s tests/file_times -q

The wrapper is a small shell script: no container.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recorder_case import RecorderCase, module  # noqa: E402

# The lines of the guide.
CHOOSE = 'if [ -r "${TEST_RECORDER:-}" ]; then set -- "$TEST_RECORDER"; else set -- -m unittest; fi\n'
UNSEEN = "self.assertEqual([n for n in ('TEST_RECORDER', 'TEST_RECORDER_OUT') if n in os.environ], [])"
RUN = 'open(os.environ["RAN"], "a").write("x")\n'


class Wrapper(RecorderCase):
    def test_wrapper_that_loads_the_recorder(self):
        self.add("tests/a/test_a.py", module(("test_one", UNSEEN)))
        self.add("tests/a/test_b.py", module(("test_two", UNSEEN)))
        self.add("tests/b/test_c.py", module(("test_three", "self.fail('no')")))
        self.add("ci/with_service.sh", CHOOSE + 'python3 "$@" discover -s tests/a\npython3 "$@" discover -s tests/b\n')
        self.declare("sh ci/with_service.sh")
        result = self.launch()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAILED (failures=1)", result.stdout)
        run = self.last_run()
        self.assertEqual((run["code"], run["measured"]), (1, "file"), result.stdout)
        self.assertEqual(self.file_names(run), ["test_a.py", "test_b.py", "test_c.py"])
        self.assertNotIn("measured per suite", self.suite_line(result))

    def test_wrapper_that_cannot_use_it(self):
        ran = self.tmp / "ran"
        self.environment["RAN"] = str(ran)
        self.add("tests/a/test_a.py", module(("test_one", RUN + "self.fail('no')")))
        run = "python3 \"$@\" discover -s tests/a\n"
        cases = {
            "does not read TEST_RECORDER": "python3 -m unittest discover -s tests/a\n",
            "no file at that path": "TEST_RECORDER=/nonexistent/file_times.py\n" + CHOOSE + run,
            "result file that cannot be written": "export TEST_RECORDER_OUT=/nonexistent/times\n" + CHOOSE + run,
        }
        for label, script in cases.items():
            with self.subTest(label):
                ran.unlink(missing_ok=True)
                # The wrapper says whether the launcher offered the recorder, so that the case is the one named.
                self.add("ci/with_service.sh", 'echo "offered=${TEST_RECORDER:+yes}"\n' + script)
                self.declare("sh ci/with_service.sh")
                result = self.launch()
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("offered=yes", result.stdout)
                self.assertEqual(ran.read_text(), "x", "the tests run once")
                self.assertIn("FAILED (failures=1)", result.stdout)
                self.assertTrue(self.suite_line(result).endswith("measured per suite"), result.stdout)


if __name__ == "__main__":
    unittest.main()
