"""
Per test file durations (R-879): the engine runs a discovery suite through the project's tools/file_times.py and appends what it wrote
to the run's per-file duration file. The recorder here is a fake written by the test, with fixed lines.

    python3 -m unittest discover -s tests/suite_engine -v

Standard library only, temporary folders: no network, no container, no database, no home.
"""
import json
import os
import re
import signal
import subprocess
import time
import unittest

import test_engine_settings as base

LINES = ("test_x.py\t3\t0.5\tok", "test_y.py\t1\t2.25\tfail")

RECORDER = """import json, os, sys, time, unittest
if sys.argv[1:] == ["--help"]:
    sys.exit(HELP_CODE)
out = os.environ.get("RUN_ALL_FILE_TIMES_OUT", "")
with open(LOG, "a") as log:
    log.write(json.dumps({"argv": sys.argv[1:], "out": out,
                          "variables": sorted(k for k in os.environ if k.startswith("RUN_ALL_FILE"))}) + "\\n")
os.environ.pop("RUN_ALL_FILE_TIMES_OUT", None)
if out:
    with open(out, "a") as f:
        f.write("".join(line + "\\n" for line in LINES))
time.sleep(SLEEP)
unittest.main(module=None, argv=["python -m unittest"] + sys.argv[1:])
"""

SEES_VARIABLES = """
    def test_z(self):
        self.assertEqual([k for k in os.environ if k.startswith("RUN_ALL_FILE")], [])
"""


# A recorder whose probe never returns; it has a child of its own, and both write their process number.
HANGING = """import os, subprocess, sys, time
if sys.argv[1:] == ["--help"]:
    child = subprocess.Popen(["/bin/sleep", "60"])
    with open(PIDS + ".part", "w") as f:
        f.write("%d %d" % (os.getpid(), child.pid))
    os.replace(PIDS + ".part", PIDS)
    time.sleep(60)
"""


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class FileTimes(base.Mini):
    def setUp(self):
        super().setUp()
        self.python_suite("alpha")
        self.recorder_log = self.base / "recorder.log"
        self.results = self.base / "results"
        self.results.mkdir()
        self.durations = self.results / "durations.tsv"
        self.per_file = self.base / "per_file.tsv"

    def recorder(self, help_code=0, sleep=0):
        head = f"LOG, HELP_CODE, SLEEP, LINES = {str(self.recorder_log)!r}, {help_code}, {sleep}, {LINES!r}\n"
        self.write("tools/file_times.py", head + RECORDER)

    def launch(self, *entries, code=0, **variables):
        variables.setdefault("MINI_DURATIONS", self.durations)
        variables.setdefault("RUN_ALL_FILE_DURATIONS", self.per_file)
        result = self.run_mini(*(entries or ("alpha:python",)), **variables)
        self.lines(result, code)
        return result

    def calls(self):
        if not self.recorder_log.exists():
            return []
        return [json.loads(line) for line in self.recorder_log.read_text().splitlines()]

    def run_identifier(self):
        return self.durations.read_text().splitlines()[1].split("\t")[1]

    def assert_entries(self, path, suite="alpha"):
        self.assertTrue(path.is_file(), "no per-file duration file")
        rows = [line.split("\t") for line in path.read_text().splitlines() if ".py\t" in line]
        self.assertEqual(len(rows), len(LINES), rows)
        for row, line in zip(rows, LINES):
            for field in line.split("\t") + [suite, self.run_identifier()]:
                self.assertIn(field, row)

    def plain_discovery(self):
        self.assertIn("-m unittest discover -s tests/alpha/", self.uv_calls.read_text())
        self.assertEqual(self.calls(), [])
        self.assertEqual(len(self.witnessed()), 1, "the tests of the suite run once")

    def test_a_discovery_suite_is_run_through_the_recorder_of_the_project(self):
        self.recorder()
        self.launch()
        self.assertEqual([call["argv"] for call in self.calls()], [["discover", "-s", "tests/alpha/"]])
        self.assertTrue(self.calls()[0]["out"].startswith(str(self.scratch)), "the file of the suite is in the run folder")
        self.assertIn("-m tools.file_times discover -s tests/alpha/", self.uv_calls.read_text(), "same python as before")
        self.assertEqual(len(self.witnessed()), 1)

    def test_the_verbose_flag_is_handed_to_the_recorder(self):
        self.recorder()
        self.launch(MINI_PHASE="deep")
        self.assertEqual([call["argv"] for call in self.calls()], [["discover", "-v", "-s", "tests/alpha/"]])

    def test_each_suite_has_its_own_file_and_its_lines_carry_run_and_suite(self):
        self.python_suite("beta")
        self.recorder()
        self.launch("alpha:python", "beta:python", MINI_TASKS=2)
        self.assertEqual(len({call["out"] for call in self.calls()}), 2)
        rows = [line.split("\t") for line in self.per_file.read_text().splitlines() if ".py\t" in line]
        for suite in ("alpha", "beta"):
            mine = [row for row in rows if suite in row]
            self.assertEqual(len(mine), 2, rows)
            self.assertTrue(all(self.run_identifier() in row for row in mine), rows)

    def test_the_lines_are_appended_to_the_named_file_run_after_run(self):
        self.recorder()
        self.launch()
        self.assert_entries(self.per_file)
        self.launch()
        self.assertEqual(len([l for l in self.per_file.read_text().splitlines() if ".py\t" in l]), 2 * len(LINES))

    def test_without_the_variable_the_file_is_beside_the_durations_file(self):
        self.recorder()
        self.launch(RUN_ALL_FILE_DURATIONS="")
        others = [p for p in self.results.iterdir() if p != self.durations]
        self.assertEqual(len(others), 1, others)
        self.assert_entries(others[0])

    def files_of_the_project(self):
        return sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*") if p.is_file())

    def test_without_a_durations_file_nothing_is_written(self):
        self.recorder()
        before = self.files_of_the_project()
        self.launch(MINI_DURATIONS="", RUN_ALL_FILE_DURATIONS="")
        self.assertEqual(len(self.calls()), 1, "the recorder ran")
        self.assertEqual(self.files_of_the_project(), before)
        self.assertEqual(list(self.results.iterdir()), [])

    def test_without_a_durations_file_the_named_per_file_path_is_not_written(self):
        self.recorder()
        before = self.files_of_the_project()
        self.launch(MINI_DURATIONS="")
        self.assertEqual(len(self.calls()), 1, "the recorder ran")
        self.assertFalse(self.per_file.exists(), "nothing is written without a durations file")
        self.assertEqual(self.files_of_the_project(), before)

    def test_a_recorder_that_imports_a_module_of_the_root_is_used(self):
        self.write("rootonly.py", "")
        self.recorder()
        path = self.root / "tools" / "file_times.py"
        path.write_text("import rootonly\n" + path.read_text())
        self.launch()
        self.assertEqual(len(self.calls()), 1, "probe and run import from the project root")

    def verdict_without_and_with_the_recorder(self, code):
        self.launch(code=code)
        self.assertEqual(self.calls(), [])
        self.recorder()
        self.launch(code=code)
        self.assertEqual(len(self.calls()), 1, "the recorder ran")

    def test_a_suite_that_imports_a_module_of_the_root_stays_green_with_the_recorder(self):
        self.write("rootonly.py", "")
        self.python_suite("alpha", "\nimport rootonly\n")
        self.verdict_without_and_with_the_recorder(0)

    def test_a_suite_that_imports_a_module_found_only_in_tools_stays_red_with_the_recorder(self):
        self.write("tools/toolsonly.py", "")
        self.python_suite("alpha", "\nimport toolsonly\n")
        self.verdict_without_and_with_the_recorder(1)

    def hanging_recorder(self):
        pids = self.base / "probe_pids"
        self.write("tools/file_times.py", f"PIDS = {str(pids)!r}\n" + HANGING)

        def kill_leftovers():
            for pid in (pids.read_text().split() if pids.exists() else []):
                if alive(int(pid)):
                    os.kill(int(pid), signal.SIGKILL)

        self.addCleanup(kill_leftovers)
        return pids

    def assert_gone(self, pids, within):
        numbers = [int(p) for p in pids.read_text().split()]
        end = time.monotonic() + within
        while any(alive(p) for p in numbers) and time.monotonic() < end:
            time.sleep(0.1)
        self.assertEqual([p for p in numbers if alive(p)], [], "a process of the probe remains")

    def test_a_probe_that_hangs_is_cut_and_plain_unittest_runs(self):
        pids = self.hanging_recorder()
        start = time.monotonic()
        self.launch()
        self.assertLess(time.monotonic() - start, 25, "the probe is bounded to about 10 s")
        self.assertTrue(pids.exists(), "the probe ran")
        self.plain_discovery()
        self.assert_gone(pids, 3)

    def test_an_interrupted_probe_leaves_no_process(self):
        pids = self.hanging_recorder()
        env = {"PATH": f"{self.base / 'bin'}{os.pathsep}{os.environ['PATH']}", "TMPDIR": str(self.scratch),
               "PYTHONDONTWRITEBYTECODE": "1", "WITNESS": str(self.witness), "MINI_REPORT_LOG": str(self.report_log)}
        process = subprocess.Popen(["/bin/bash", str(base.LAUNCHER), "alpha:python"], cwd=self.root, env=env,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   start_new_session=True)

        def stop_launch():
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()

        self.addCleanup(stop_launch)
        end = time.monotonic() + 8
        while not pids.exists() and time.monotonic() < end:
            time.sleep(0.05)
        self.assertTrue(pids.exists(), "the probe did not start")
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=8)
        self.assert_gone(pids, 3)
        self.assertEqual(self.witnessed(), [], "no suite runs after the interruption")

    def test_the_lines_of_a_suite_cut_at_its_time_limit_are_kept(self):
        self.recorder(sleep=30)
        result = self.launch(code=1, MINI_TIMEOUT=3)
        self.assertIn("timeout exceeded", result.stdout)
        self.assert_entries(self.per_file)

    def test_only_the_file_of_the_suite_reaches_the_recorder_and_nothing_reaches_the_tests(self):
        self.python_suite("alpha", SEES_VARIABLES)
        self.recorder()
        self.launch(RUN_ALL_FILE_TIMES_OUT=self.base / "of_the_caller")
        self.assertEqual([call["variables"] for call in self.calls()], [["RUN_ALL_FILE_TIMES_OUT"]])
        self.assertNotEqual(self.calls()[0]["out"], str(self.base / "of_the_caller"))

    def test_no_variable_of_the_measure_reaches_a_suite_run_without_recorder(self):
        self.python_suite("alpha", SEES_VARIABLES)
        self.launch(RUN_ALL_FILE_TIMES_OUT=self.base / "of_the_caller")

    def test_neither_output_nor_exit_code_changes_with_the_recorder(self):
        self.python_suite("alpha", base.RED_TEST)

        def said():
            result = self.launch(code=1)
            return re.sub(r"in \d+\.\d+s", "in <t>s", result.stdout)

        without = said()
        self.recorder()
        self.assertEqual(said(), without)
        self.assertEqual(len(self.calls()), 1, "the recorder ran")

    def test_an_unwritable_per_file_path_is_ignored(self):
        self.recorder()
        result = self.launch(RUN_ALL_FILE_DURATIONS=self.results)
        self.assertEqual(result.stderr, "")
        self.assertEqual(len(self.calls()), 1, "the recorder ran")

    def test_without_a_recorder_plain_unittest_runs(self):
        self.launch()
        self.plain_discovery()

    def test_a_recorder_whose_help_fails_is_not_used(self):
        self.recorder(help_code=1)
        self.launch()
        self.plain_discovery()

    def test_a_recorder_that_does_not_compile_is_not_used(self):
        self.write("tools/file_times.py", "def (:\n")
        result = self.launch()
        self.assertEqual(result.stderr, "")
        self.plain_discovery()

    def test_a_named_test_run_keeps_plain_unittest(self):
        self.recorder()
        self.launch("alpha--test_x--C--test_a:python")
        self.assertEqual(self.calls(), [])
        self.assertIn("-m unittest test_x.C.test_a", self.uv_calls.read_text())


if __name__ == "__main__":
    unittest.main()
