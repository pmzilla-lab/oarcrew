"""Requirement "The cause of a red comes from a closed list".

    python3.15 -I -B -m unittest discover -s tests/test_runs -q

One test per scenario. The outputs of unittest are produced by a real unittest run on synthetic tests.
"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_case import ERRORS, FAILS, PASSES, RecordCase, case  # noqa: E402

LOG_LINES = 'ERROR:  relation "x" does not exist\nFAIL: step 2\n'


class Causes(RecordCase):
    def test_read_from_the_output(self):
        two_fails = self.unittest_output({"test_a.py": case(("test_x", FAILS), ("test_y", FAILS))})
        fail_and_error = self.unittest_output({"test_a.py": case(("test_x", FAILS), ("test_y", ERRORS))})
        error_only = self.unittest_output({"test_a.py": case(("test_y", ERRORS))})
        one_fail = self.unittest_output({"test_a.py": case(("test_x", FAILS))})
        cases = (("two_fails", two_fails, "assertion"), ("fail_and_error", fail_and_error, "error"),
                 ("error_only", error_only, "error"), ("only_text", "it broke\n", "unknown"), ("empty", "", "unknown"),
                 ("not_utf8", b"\xff\xfe\x80\n" + one_fail.encode(), "assertion"))
        for name, text, _ in cases:
            self.red("p1", name, text)
        for name, _, cause in cases:
            with self.subTest(name):
                self.assertEqual(self.only_run(name)["cause"], cause)
        # A missing folder is seen by the launcher itself.
        self.declare(("gone", "echo never"))
        (self.project / "tests" / "gone" / "present.txt").unlink()
        (self.project / "tests" / "gone").rmdir()
        self.commit("folder removed")
        self.launch("gone", code=1)
        self.assertEqual(self.only_run("gone")["cause"], "error")

    def test_a_log_line_is_not_a_failed_test(self):
        summary = self.unittest_output({"test_a.py": case(("test_1", PASSES), ("test_2", PASSES), ("test_3", PASSES))})
        self.red("p1", "logs", LOG_LINES)
        self.red("p1", "logs_then_summary", LOG_LINES + summary)
        for name, tests in (("logs", None), ("logs_then_summary", 3)):
            with self.subTest(name):
                run = self.only_run(name)
                self.assertEqual((run["cause"], self.failing(run)), ("unknown", []))
                if tests is None:
                    self.assert_unknown(run["tests"])
                else:
                    self.assertEqual(run["tests"], tests)

    def test_unittest_behind_a_wrapper(self):
        first = self.unittest_output({"test_b.py": case(("test_1", PASSES), ("test_2", PASSES), ("test_3", PASSES),
                                                        ("test_4", 'self.skipTest("later")'))})
        second = self.unittest_output({"test_a.py": case(("test_w", PASSES), ("test_x", FAILS), ("test_y", PASSES))})
        self.red("p1", "wrapped", "service ready\n" + first + second)
        run = self.only_run("wrapped")
        self.assertEqual((run["cause"], run["tests"], run["skipped"]), ("assertion", 7, 1))
        self.assertEqual(self.failing(run), [("test_a.Case.test_x", "AssertionError")])

    def test_wrapper_that_fails_before_the_first_test(self):
        self.red("p1", "wrapped", "service not started\n")
        run = self.only_run("wrapped")
        self.assertEqual(run["cause"], "unknown")
        self.assert_unknown(run["tests"])

    def test_timeout_with_a_verbose_output(self):
        verbose = "test_first (test_b.Case.test_first) ... ok\ntest_hangs (test_b.Case.test_hangs) ... "
        self.record("p1", "--suite", "verbose", "--result", "timeout", "--seconds", "4", "--limit", "4", output=verbose)
        self.record("p1", "--suite", "quiet", "--result", "timeout", "--seconds", "4", "--limit", "4", output=".")
        verbose_run, quiet_run = self.only_run("verbose"), self.only_run("quiet")
        self.assertEqual((verbose_run["result"], verbose_run["cause"], verbose_run["test_in_progress"]),
                         ("red", "timeout", "test_b.Case.test_hangs"))
        self.assertEqual(quiet_run["cause"], "timeout")
        self.assert_unknown(quiet_run["test_in_progress"])

    def test_timeout_of_a_verbose_suite_cut_by_the_launcher(self):
        """Through the engine, which adds its own lines to the unfinished one before it stops the suite."""
        self.add("tests/unit/test_b.py", "import time\n" + case(("test_first", PASSES), ("test_hangs", "time.sleep(60)")))
        self.declare(("unit", f"'{sys.executable}' -B -m unittest discover -s tests/unit -v"), timeout=8)
        result = self.launch("unit", code=1)
        self.assertIn("alive at the timeout: ", result.stdout)
        run = self.only_run("unit")
        self.assertEqual((run["cause"], run["test_in_progress"]), ("timeout", "test_b.Case.test_hangs"))

    def test_no_message_in_a_row(self):
        text = self.unittest_output({"test_a.py": (
            "import unittest\n\n\nclass Case(unittest.TestCase):\n"
            "    def test_x(self):\n"
            "        with self.subTest(name='Zorblat'):\n"
            "            raise AssertionError('Quibbles != 3')\n")})
        self.assertIn("Zorblat", text)
        self.red("p1", "unit", text)
        self.assertEqual(self.failing(self.only_run("unit")), [("test_a.Case.test_x", "AssertionError")])
        stored = b"".join(path.read_bytes() for path in self.records.glob("runs.sqlite3*"))
        self.assertNotIn(b"Zorblat", stored)
        self.assertNotIn(b"Quibbles", stored)

    def test_green_on_the_second_attempt(self):
        text = self.unittest_output({"test_a.py": case(("test_x", FAILS))})
        for other_commit, expected in ((False, ("second_attempt", "assertion")), (True, ("assertion", None))):
            with self.subTest(other_commit=other_commit):
                suite = f"unit{int(other_commit)}"
                self.red(f"red-{suite}", suite, text)
                if other_commit:
                    self.commit("B")
                self.record(f"green-{suite}", "--suite", suite, "--result", "green", "--seconds", "1")
                first = self.suite_runs(suite)[0]
                self.assertEqual(first["cause"], expected[0])
                if expected[1]:
                    self.assertEqual(first["cause_before"], expected[1])
                else:
                    self.assert_unknown(first["cause_before"])

    def loaded_red(self, suite, load, text="it broke\n"):
        """Opened under `load`, closed on a calm machine: the load at the start decides."""
        number = self.record(f"p-{suite}", "--suite", suite, "--open", "--pid", str(os.getpid()), load=load)
        self.record(f"p-{suite}", "--suite", suite, "--run", str(number), "--result", "red", "--seconds", "1",
                    output=text, load=1.0)
        return self.only_run(suite)

    def close_pass(self, suite):
        self.record(f"p-{suite}", "--result", "red", "--seconds", "1")

    def test_machine(self):
        high = self.loaded_red("high", 17)
        self.close_pass("high")
        below = self.loaded_red("below", 15)
        self.close_pass("below")
        other = subprocess.Popen(["/bin/sleep", "60"])
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        self.record("p-alive", "--open", "--pid", str(other.pid))
        shared = self.loaded_red("shared", 1)
        self.assertEqual([r["cause"] for r in (high, below, shared)], ["machine", "unknown", "machine"])
        self.assertEqual([(r["load_start"], r["cores"], r["other_passes"]) for r in (high, below, shared)],
                         [(17, 8, 0), (15, 8, 0), (1, 8, 1)])
        failed = self.loaded_red("failed", 17, self.unittest_output({"test_a.py": case(("test_x", FAILS))}))
        self.assertEqual(failed["cause"], "assertion")


if __name__ == "__main__":
    unittest.main()
