"""Requirement "Unittest suites are measured per file": the plain command and the recorder tools/file_times.py.

    python3.15 -I -B -m unittest discover -s tests/file_times -q

Synthetic project in a temporary folder, no network: `uv` is a fake that logs its arguments.
"""
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracked_copy import copy_tracked  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from recorder_case import RECORDER, WORKSHOP, RecorderCase, module  # noqa: E402

PLAIN = "python3 -I -B -m unittest discover -s tests/unit -v"
# The line that shows a running suite, left out of the comparisons of whole outputs (requirement "Recording never changes a run").
RUNNING = re.compile(r"run_suites: running 1/1: unit, since \d\d:\d\d:\d\d, usual duration .+")


def without_durations(text):
    text = re.sub(r"\b\d+[.,]\d+ ?s\b", "<d> s", text)
    return [line.replace(" · measured per suite", "") for line in text.splitlines()]


def listed_tests(text):
    return sorted(re.findall(r"^ *(test\w* \([^)]*\))", text, re.MULTILINE))


class PlainCommand(RecorderCase):
    def two_files(self):
        self.add("tests/unit/test_a.py", module(("test_one", "pass"), ("test_two", "pass"), ("test_three", "pass")))
        self.add("tests/unit/test_b.py", module(("test_fails", "self.fail('no')"),
                                                ("test_left_out", "self.skipTest('not here')")))

    def test_same_result_with_and_without_the_recorder(self):
        self.two_files()
        self.declare(PLAIN)
        without = self.tmp / "tools-without-recorder"
        copy_tracked(WORKSHOP / "tools", without, without=("file_times.py",))
        with_it = self.launch()
        run = self.last_run()
        self.tools = without
        bare = self.launch()
        self.assertEqual((with_it.returncode, bare.returncode), (1, 1), with_it.stdout + with_it.stderr)
        compared = []
        for result in (with_it, bare):
            lines = without_durations(result.stdout)
            compared.append([line for line in lines if not RUNNING.fullmatch(line)])
            self.assertEqual(len(lines) - len(compared[-1]), 1, result.stdout)
        self.assertEqual(*compared)
        self.assertEqual(len(listed_tests(with_it.stdout)), 5, with_it.stdout)
        self.assertEqual(listed_tests(with_it.stdout), listed_tests(bare.stdout))
        self.assertEqual(run["measured"], "file")
        self.assertEqual(self.file_names(run), ["test_a.py", "test_b.py"])
        self.assertTrue(run["interpreter"])
        self.assertNotIn("measured per suite", with_it.stdout)
        self.assertIn("test_left_out", with_it.stdout)

    def test_the_recorder_keeps_the_tests_of_a_suite_of_oarcrew(self):
        """Stands for "Oarcrew's own suites" on one quick suite; every suite is compared once by hand (task 4.4)."""
        self.assertTrue(RECORDER.is_file(), "tools/file_times.py is not delivered")
        out = self.tmp / "times.tsv"
        arguments = ["discover", "-s", "tests/version_line", "-v"]
        results = [subprocess.run([sys.executable, "-I", "-B", *head, *arguments], cwd=WORKSHOP,
                                  env={**self.environment, "TEST_RECORDER_OUT": str(out)}, capture_output=True,
                                  encoding="utf-8", timeout=120)
                   for head in (["-m", "unittest"], [str(RECORDER)])]
        bare, recorded = results
        self.assertEqual(recorded.returncode, bare.returncode, recorded.stderr)
        self.assertTrue(listed_tests(bare.stderr))
        self.assertEqual(listed_tests(recorded.stderr), listed_tests(bare.stderr))
        self.assertTrue(out.read_text(encoding="utf-8").strip(), "no file time was written")

    def test_plain_command_through_uv(self):
        self.add("tests/unit/test_a.py", module(("test_one", "pass")))
        self.shim("uv", before='shift; shift; shift; exec "$@"')
        declared = "uv run --with pyyaml==6.0.5 python3 -I -B -m unittest discover -s tests/unit -q"
        self.declare(declared)
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.calls("discover")
        through_uv = [call for call in calls if call[0] == "uv"]
        self.assertEqual(len(through_uv), 1, calls)
        self.assertEqual(through_uv[0][1:7], ["run", "--with", "pyyaml==6.0.5", "python3", "-I", "-B"])
        self.assertEqual(through_uv[0][7:], [str(RECORDER), "discover", "-s", "tests/unit", "-q"])
        self.assertEqual(self.last_run()["measured"], "file")

    def test_not_a_plain_command(self):
        self.add("t/test_a.py", module(("test_one", "pass")))
        self.add("ci/count_unittest.sh", '"$@"\n')
        self.shim("node", before="echo ok", target="/usr/bin/true")
        base = ["python3", "-m", "unittest", "discover", "-s", "t"]
        cases = {
            "sh ci/count_unittest.sh python3 -m unittest discover -s t": base,
            "node --test": ["node", "--test"],
            "python3 -m unittest discover -s t | tee log": base,
            "python3 -m unittest discover -s t ; true": base,
            "python3 -m unittest discover -s t && true": base,
            'python3 -m unittest discover -s t -p "test*.py"': [*base, "-p", "test*.py"],
            "python3 -m unittest discover -s $PWD/t": [*base[:-1], str(self.project / "t")],
        }
        for command, call in cases.items():
            with self.subTest(command):
                self.calls_log.unlink(missing_ok=True)
                self.declare(command)
                result = self.launch()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.calls("unittest", "--test", "file_times"), [call])
                self.assertTrue(self.suite_line(result).endswith("measured per suite"), result.stdout)

    def test_recorder_that_cannot_start(self):
        self.add("tests/unit/test_a.py", module(("test_one", "pass")))
        for label, answer in {"exits 1": "exit 1", "no answer in 10 s": "exec /bin/sleep 60"}.items():
            with self.subTest(label):
                self.calls_log.unlink(missing_ok=True)
                self.shim("python3", before=f'case "$*" in *file_times.py*--help*) {answer} ;; esac')
                self.declare(PLAIN)
                result = self.launch()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(len(self.calls("--help")), 1, "the recorder is asked first")
                self.assertEqual(self.calls("discover"), [["python3", *PLAIN.split()[1:]]])
                self.assertTrue(self.suite_line(result).endswith("measured per suite"), result.stdout)

    def test_test_in_progress(self):
        self.add("tests/unit/test_a.py", module(("test_slow_a", "time.sleep(1)")))
        self.add("tests/unit/test_b.py", module(("test_hangs", "time.sleep(60)")))
        self.declare("python3 -I -B -m unittest discover -s tests/unit", timeout=4)
        result = self.launch()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        run = self.last_run()
        self.assertEqual(run["test_in_progress"], "test_b.Case.test_hangs")
        self.assertGreaterEqual(run["test_seconds"], 2)
        self.assertLessEqual(run["test_seconds"], 4)
        self.assertEqual(self.file_names(run), ["test_a.py"])


if __name__ == "__main__":
    unittest.main()
