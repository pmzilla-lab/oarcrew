"""
What the engine does for a launcher that loads it (fictitious launcher):

- SU_KEEP_OUTPUT[i]=0, set by the launcher for suite i: no text of its output on the screen nor in any file, only the result and counts;
  unset or 1: as before;
- an interrupted pass keeps the verdict of a suite already finished and still waiting for its turn to be shown;
- the time per test file of a Python suite reaches the record;
- a value of SU_KEEP_OUTPUT other than unset, 0 or 1 is refused like any other wrong setting, and never leads to a shown or kept output;
- a hidden Python suite still says how many tests it skipped;
- a suite is recorded once, whatever the moment of an interruption.

    python3 -m unittest discover -s tests/suite_engine -p test_engine_keep_output.py -q

Markers are joined by the suite at run time, so that no file of the project holds one before the run.
"""
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
import unittest

import test_engine_settings as base
import test_file_times as file_times

RECORDING_TOOL = base.WORKSHOP / "tools" / "test_runs.py"
PRINT = "printf 'MARK-%s\\n' {word}\n"
RED_SHELL = ("printf 'BAD MARK-%s\\n' {word}\n"          # a failure line of this launcher
             "printf 'MARK-%s\\n' {word}\n"
             'echo "0 passed, 1 failed"\nexit 1\n')
GREEN_SHELL = PRINT + 'echo "1 passed, 0 failed"\n'
# The marker is in the message of the failure and is also the last line of the output, which the result line quotes today.
PYTHON_AT_EXIT = """import atexit, os, sys, unittest
atexit.register(lambda: sys.__stderr__.write("MARK-" + "ATEXIT\\n"))
class C(unittest.TestCase):
    def test_a(self):
        VERDICT
"""
# The record tool, followed by one TERM to the launcher as soon as the end of suite "alpha" is written: the launcher gets the
# signal while it is still waiting for that call. The process number comes from the call that opened the suite.
TERM_ON_CLOSE = """import os, signal, subprocess, sys
TOOL, PID, SENT = {tool!r}, {pid!r}, {sent!r}
args = sys.argv[1:]
code = subprocess.run([sys.executable, "-I", "-B", TOOL, *args]).returncode
if "--suite=alpha" in args:
    if "--open" in args:
        with open(PID, "w") as f:
            f.write([a for a in args if a.startswith("--pid=")][0][len("--pid="):])
    elif not os.path.exists(SENT):
        open(SENT, "w").close()
        with open(PID) as f:
            os.kill(int(f.read()), signal.SIGTERM)
sys.exit(code)
"""
SKIPS = """
    def test_c(self):
        self.skipTest("first")
    def test_d(self):
        self.skipTest("second")
"""


class Engine(base.Mini):
    def setUp(self):
        super().setUp()
        self.records = self.base / "records"

    def recording(self):
        return (f'ENGINE_RECORD=(python3 -I -B "{RECORDING_TOOL}" record --records="{self.records}" --root="$PWD" '
                '--project=demo --launcher=mini --pass=p1)')

    def rows(self, query):
        connection = sqlite3.connect(self.records / "runs.sqlite3", timeout=10)
        try:
            return connection.execute(query).fetchall()
        finally:
            connection.close()

    def files_holding(self, marker):
        """Every file the run left or wrote: records, temporary folder, results of the launcher. The suites themselves aside."""
        return sorted(str(path.relative_to(self.base)) for path in self.base.rglob("*")
                      if path.is_file() and self.root not in path.parents and path.name != "patch.sh"
                      and marker.encode() in path.read_bytes())


class KeepOutput(Engine):
    def setUp(self):
        super().setUp()
        # A copy of the fictitious launcher that, like a real one, prints green outputs in full on request and keeps the failed
        # tests and the red outputs in files: the fictitious launcher itself stays as the other test files read it.
        copy = self.base / "copy"
        for source in (base.ENGINE, base.LAUNCHER):
            target = copy / source.relative_to(base.WORKSHOP)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, target)
        self.launcher = copy / base.LAUNCHER.relative_to(base.WORKSHOP)
        text = self.launcher.read_text(encoding="utf-8")
        for old, new in (("BAVARD=0;", "BAVARD=${MINI_VERBOSE:-0};"),
                         ('ECHECS_FICHIER=""; ROUGES_DIR=""; ', "ECHECS_FICHIER=${MINI_FAILURES:-}; ROUGES_DIR=${MINI_RED_DIR:-}; "),
                         ("boucle_des_suites\necho", 'boucle_des_suites\n[ -z "$ROUGES_DIR" ] || printf "%s" "$ROUGES_TEXTE" '
                                                     '> "$ROUGES_DIR/red.txt"\necho')):
            self.assertEqual(text.count(old), 1, "the passage to replace in the fictitious launcher")
            text = text.replace(old, new)
        self.launcher.write_text(text, encoding="utf-8")

    def run_mini(self, *entries, **options):
        return super().run_mini(*entries, launcher=self.launcher, **options)

    def assert_hidden(self, result, marker="MARK-HIDDEN"):
        self.assertNotIn(marker, result.stdout + result.stderr)
        self.assertEqual(self.files_holding(marker), [])

    def test_a_red_shell_suite_shows_its_result_and_counts_and_nothing_of_its_output(self):
        self.shell_suite("secret", RED_SHELL.format(word="HIDDEN"))
        self.shell_suite("plain", RED_SHELL.format(word="SEEN"))
        red_dir = self.base / "red"
        red_dir.mkdir()
        failures = self.base / "failures.tsv"
        result = self.run_mini("secret:shell", "plain:shell", patch="SU_KEEP_OUTPUT=(0)\n" + self.recording(),
                               MINI_RED_DIR=red_dir, MINI_FAILURES=failures)
        lines = self.lines(result, 1)
        self.assertIn(base.row("secret (shell)", "1", "ÉCHEC (code 1, 1 failure(s)) · <d> s"), lines, result.stderr)
        self.assert_hidden(result)
        # Control: the suite beside it, not marked, keeps its output on the screen and in the red outputs.
        self.assertIn("MARK-SEEN", result.stdout)
        self.assertIn("MARK-SEEN", (red_dir / "red.txt").read_text(encoding="utf-8"))
        self.assertEqual(self.rows("SELECT suite, result, output_file IS NULL FROM suite_run ORDER BY suite"),
                         [("plain", "red", 0), ("secret", "red", 1)])

    def test_a_green_suite_prints_nothing_of_its_output_in_verbose_mode(self):
        self.shell_suite("secret", GREEN_SHELL.format(word="HIDDEN"))
        self.shell_suite("plain", GREEN_SHELL.format(word="SEEN"))
        result = self.run_mini("secret:shell", "plain:shell", patch="SU_KEEP_OUTPUT=(0 1)", MINI_VERBOSE=1)
        lines = self.lines(result, 0)
        self.assertIn(base.row("secret (shell)", "1", "OK · <d> s"), lines, result.stderr)
        self.assert_hidden(result)
        self.assertIn("MARK-SEEN", lines)

    def test_a_python_suite_shows_no_message_and_no_last_line_of_its_output(self):
        for label, verdict, code in (("green", "pass", 0), ("red", 'self.fail("MARK-" + "HIDDEN")', 1)):
            with self.subTest(label):
                self.write("tests/alpha/test_x.py", PYTHON_AT_EXIT.replace("VERDICT", verdict))
                failures = self.base / f"failures-{label}.tsv"
                result = self.run_mini("alpha:python", patch="SU_KEEP_OUTPUT=(0)", MINI_VERBOSE=1, MINI_FAILURES=failures)
                lines = self.lines(result, code)
                self.assertTrue(any(line.startswith("alpha ") and " 1 tests · " in line for line in lines), result.stdout)
                self.assert_hidden(result, "MARK-ATEXIT")
                self.assert_hidden(result)

    def test_a_refusal_named_by_an_npm_suite_is_not_repeated(self):
        self.shell_suite("web", "printf 'refused: MARK-%s\\n' HIDDEN\nexit 1\n")
        result = self.run_mini("web:npm", patch="SU_KEEP_OUTPUT=(0)")
        lines = self.lines(result, 1)
        self.assertTrue(any(line.startswith("web (npm)") and "ÉCHEC" in line for line in lines), result.stdout)
        self.assert_hidden(result)

    def test_the_skip_report_of_the_launcher_receives_nothing_of_the_output(self):
        self.shell_suite("secret", GREEN_SHELL.format(word="HIDDEN"))
        result = self.run_mini("secret:shell", patch="SU_KEEP_OUTPUT=(0)", MINI_PHASE="deep")
        self.lines(result, 0)
        self.assert_hidden(result)

    def test_a_suite_past_its_time_limit_shows_nothing_of_its_output(self):
        self.shell_suite("secret", PRINT.format(word="HIDDEN") + "sleep 30\n")
        result = self.run_mini("secret:shell", patch="SU_KEEP_OUTPUT=(0)\n" + self.recording(), MINI_TIMEOUT=1)
        self.lines(result, 1)
        self.assertIn("timeout exceeded (1 s)", result.stdout)
        self.assert_hidden(result)
        self.assertEqual(self.rows("SELECT result, cause, output_file FROM suite_run"), [("red", "timeout", None)])


    def test_a_hidden_python_suite_still_says_how_many_tests_it_skipped(self):
        for label, more, code in (("green", SKIPS, 0), ("red", SKIPS + base.RED_TEST, 1)):
            with self.subTest(label):
                self.python_suite("alpha", more)
                result = self.run_mini("alpha:python", patch="SU_KEEP_OUTPUT=(0)")
                lines = self.lines(result, code)
                self.assertTrue(any(line.startswith("alpha ") and "skipped=2" in line for line in lines), result.stdout)

    def test_a_value_other_than_0_or_1_is_refused_before_any_suite_starts(self):
        self.shell_suite("secret", PRINT.format(word="HIDDEN") + 'echo "0 passed, 1 failed"\nexit 1\n')
        for value in ("(false)", "(no)", "(00)", "(1 false)"):
            with self.subTest(value=value):
                result = self.run_mini("secret:shell", patch=f"SU_KEEP_OUTPUT={value}\n" + self.recording())
                self.assert_hidden(result)
                self.assertEqual(self.lines(result, 2), ["suite_engine: setting invalid: SU_KEEP_OUTPUT"], result.stderr)

    def test_a_plain_variable_in_place_of_the_list_shows_and_keeps_no_output(self):
        # A plain variable is element 0 only: the second suite must not be shown nor kept for that.
        for name in ("first", "second"):
            self.shell_suite(name, RED_SHELL.format(word="HIDDEN"))
        result = self.run_mini("first:shell", "second:shell", patch="SU_KEEP_OUTPUT=0\n" + self.recording())
        self.assertIn(result.returncode, (1, 2), result.stdout + result.stderr)
        self.assert_hidden(result)


class Interrupted(Engine):
    def interrupt(self, entries, ready, patch, **variables):
        """Starts the launcher, waits for the file `ready`, sends TERM to the launcher alone and waits for its end."""
        (self.base / "patch.sh").write_text(patch + "\n", encoding="utf-8")
        env = {"PATH": f"{self.base / 'bin'}{os.pathsep}{os.environ['PATH']}", "TMPDIR": str(self.scratch),
               "PYTHONDONTWRITEBYTECODE": "1", "WITNESS": str(self.witness), "MINI_PATCH": str(self.base / "patch.sh")}
        env.update({k: str(v) for k, v in variables.items()})
        process = subprocess.Popen(["/bin/bash", str(base.LAUNCHER), *entries], cwd=self.root, env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            deadline = time.monotonic() + 30
            while not ready.exists():
                self.assertIsNone(process.poll(), "the launcher ended before the expected suite started")
                self.assertLess(time.monotonic(), deadline, "the expected suite did not start")
                time.sleep(0.02)
            process.send_signal(signal.SIGTERM)
            process.wait(timeout=30)
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()

    def test_an_interrupted_suite_marked_without_output_leaves_none(self):
        started = self.base / "started"
        self.shell_suite("secret", PRINT.format(word="HIDDEN") + f"touch '{started}'\nsleep 30\n")
        self.interrupt(["secret:shell"], started, "SU_KEEP_OUTPUT=(0)\n" + self.recording())
        self.assertEqual(self.files_holding("MARK-HIDDEN"), [])
        self.assertEqual(self.rows("SELECT result, cause, output_file FROM suite_run"), [("red", "interrupted", None)])

    def test_a_suite_finished_but_not_yet_shown_keeps_its_green_result(self):
        # Two at once: "last" starts only once the engine has seen "quick" finish; "quick" waits for "slow" to be shown.
        started = self.base / "started"
        self.shell_suite("slow", "sleep 30\n")
        self.shell_suite("quick", 'echo "1 passed, 0 failed"\n')
        self.shell_suite("last", f"touch '{started}'\nsleep 30\n")
        self.interrupt(["slow:shell", "quick:shell", "last:shell"], started, self.recording(), MINI_TASKS=2)
        self.assertEqual(self.rows("SELECT suite, result, cause, code FROM suite_run ORDER BY suite"),
                         [("last", "red", "interrupted", None), ("quick", "green", None, 0), ("slow", "red", "interrupted", None)])


    def test_term_while_a_shown_suite_is_being_recorded_records_it_once(self):
        self.python_suite("alpha", base.RED_TEST)
        head = (f"LOG, HELP_CODE, SLEEP, LINES = {str(self.base / 'recorder.log')!r}, 0, 0, {file_times.LINES!r}\n")
        self.write("tools/file_times.py", head + file_times.RECORDER)
        sent = self.base / "sent"
        wrapper = self.base / "term_on_close.py"
        wrapper.write_text(TERM_ON_CLOSE.format(tool=str(RECORDING_TOOL), pid=str(self.base / "launcher.pid"), sent=str(sent)),
                           encoding="utf-8")
        patch = self.recording().replace(f'-I -B "{RECORDING_TOOL}"', f'-I -B "{wrapper}"')
        self.assertIn(str(wrapper), patch)
        result = self.run_mini("alpha:python", patch=patch)
        self.assertTrue(sent.exists(), "the signal was not sent")
        self.assertEqual(result.returncode, -signal.SIGTERM, result.stdout + result.stderr)
        rows = self.rows("SELECT suite, result, output_file FROM suite_run")
        self.assertEqual([row[:2] for row in rows], [("alpha", "red")])
        self.assertEqual(self.rows("SELECT test FROM failing_test"), [("test_x.C.test_b",)])
        self.assertEqual(self.rows("SELECT file FROM file_time ORDER BY file"), [("test_x.py",), ("test_y.py",)])
        self.assertEqual([f"outputs/{path.name}" for path in (self.records / "outputs").iterdir()], [rows[0][2]])


class FileTimesInTheRecord(Engine):
    def test_the_time_per_test_file_of_a_python_suite_reaches_the_record(self):
        self.python_suite("alpha")
        head = (f"LOG, HELP_CODE, SLEEP, LINES = {str(self.base / 'recorder.log')!r}, 0, 0, {file_times.LINES!r}\n")
        self.write("tools/file_times.py", head + file_times.RECORDER)
        result = self.run_mini("alpha:python", patch=self.recording())
        self.lines(result, 0)
        self.assertTrue((self.base / "recorder.log").exists(), "the recorder of the project was not run")
        self.assertEqual(self.rows("SELECT file, tests, seconds, result FROM file_time ORDER BY file"),
                         [("test_x.py", 3, 0.5, "ok"), ("test_y.py", 1, 2.25, "fail")])


if __name__ == "__main__":
    unittest.main()
