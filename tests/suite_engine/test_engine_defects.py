"""
Defects of the engine (tools/suite_engine.sh) to correct before it is connected to a project: a count with a leading zero,
a suite that ran no test, the code written for a red suite, the database variables of an npm suite, and a text that reaches
a bash computation. Same fictitious launcher as the other tests; two cases need a changed copy of it.

    python3 -m unittest discover -s tests/suite_engine -v

Standard library only, temporary folders: no network, no container, no database, no home.
"""
import shutil
import sys
import unittest

import test_engine_settings as base

ZERO_TESTS = """import atexit, os, unittest
atexit.register(os._exit, 0)   # exit code 0 with "Ran 0 tests", as a Python older than 3.12 gives it
def load_tests(loader, tests, pattern):
    return unittest.TestSuite()
"""
# Any text in the two groups: the engine, not the pattern of the launcher, has to keep a non-number out of a computation.
WIDE_COUNT_LINE = r"ENGINE_COUNT_LINE='^\(.*\) passed, \(.*\) failed$'"


class Defects(base.Mini):
    def copied_launcher(self, old, new):
        """A copy of the fictitious launcher with one passage replaced, next to a copy of the engine."""
        copy = self.base / "copy"
        for source in (base.ENGINE, base.LAUNCHER):
            target = copy / source.relative_to(base.WORKSHOP)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, target)
        launcher = copy / base.LAUNCHER.relative_to(base.WORKSHOP)
        text = launcher.read_text(encoding="utf-8")
        self.assertEqual(text.count(old), 1, "the passage to replace in the fictitious launcher")
        launcher.write_text(text.replace(old, new), encoding="utf-8")
        return launcher

    def red(self, result, suites=1, red=1):
        lines = self.lines(result, 1)
        self.assertIn(f"TOTAL suites={suites} red={red}", lines, result.stdout + result.stderr)
        return lines


class CountWithALeadingZero(Defects):
    def test_a_count_with_a_leading_zero_is_read_in_base_ten(self):
        for written, read in (("08", 8), ("09", 9), ("010", 10)):
            with self.subTest(written=written):
                self.shell_suite("gamma", f'echo "{written} passed, 0 failed"\n')
                result = self.run_mini("gamma:shell")
                lines = self.lines(result, 0)
                self.assertIn(base.row("gamma (shell)", read, "OK · <d> s"), lines, result.stderr)

    def test_a_leading_zero_never_turns_a_red_launch_green(self):
        self.shell_suite("gamma", 'echo "08 passed, 1 failed"\nexit 1\n')
        self.shell_suite("delta", 'echo "1 passed, 1 failed"\nexit 1\n')
        self.red(self.run_mini("gamma:shell", "delta:shell"), suites=2, red=2)


class NoTestRan(Defects):
    def test_a_shell_suite_that_ran_no_test_is_red(self):
        self.shell_suite("gamma", 'echo "0 passed, 0 failed"\n')
        lines = self.red(self.run_mini("gamma:shell"))
        self.assertIn(base.row("gamma (shell)", 0, "ÉCHEC (code 0, 0 failure(s), no test ran) · <d> s"), lines)

    def test_an_npm_suite_that_ran_no_test_is_red(self):
        self.shell_suite("delta", 'echo "0 passed, 0 failed"\n')
        lines = self.red(self.run_mini("delta:npm"))
        self.assertIn(base.row("delta (npm)", 0, "ÉCHEC (code 0, 0 failure(s), no test ran) · <d> s"), lines)

    def test_a_python_suite_that_ran_no_test_is_red(self):
        self.write("tests/alpha/test_x.py", ZERO_TESTS)
        lines = self.red(self.run_mini("alpha:python"))
        # The last line of unittest depends on the version of Python: "NO TESTS RAN" from 3.12, "OK" before.
        expected = [base.row("alpha", 0, f"ÉCHEC (code 0): no test ran, {end} · <d> s") for end in ("NO TESTS RAN", "OK")]
        self.assertEqual(len([line for line in lines if line in expected]), 1, "\n".join(lines))


class CodeWrittenForASuite(Defects):
    """The file of the suite durations: one line per suite, its last field is the code."""

    def written_code(self, entry, launch_code):
        launcher = self.copied_launcher('DUREES_SUITES_FICHIER="";', 'DUREES_SUITES_FICHIER=${MINI_SUITE_LOG:-};')
        log = self.base / "suite_log.tsv"
        result = self.run_mini(entry, launcher=launcher, MINI_SUITE_LOG=log)
        self.lines(result, launch_code)
        rows = [line.split("\t") for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([row[0] for row in rows], [entry.split(":")[0]], result.stdout)
        return rows[0][-1]

    def test_witness_a_green_suite_is_written_with_zero(self):
        self.shell_suite("gamma")
        self.assertEqual(self.written_code("gamma:shell", 0), "0")

    def test_an_unreadable_count_with_exit_zero_is_not_written_zero(self):
        self.shell_suite("gamma", 'echo "3 réussis, 0 échec(s)"\n')
        self.assertNotEqual(self.written_code("gamma:shell", 1), "0")

    def test_a_counted_failure_with_exit_zero_is_not_written_zero(self):
        self.shell_suite("gamma", 'echo "1 passed, 1 failed"\n')
        self.assertNotEqual(self.written_code("gamma:shell", 1), "0")

    def test_a_named_refusal_with_exit_zero_is_not_written_zero(self):
        self.shell_suite("delta", 'echo "refused: no test ran"\n')
        self.assertNotEqual(self.written_code("delta:npm", 1), "0")


class DatabaseVariablesOfAnNpmSuite(Defects):
    """The body of the launcher drops nothing here: the engine has to drop the names of RETRAIT itself."""

    def ports_seen(self, **variables):
        launcher = self.copied_launcher('do [ "$word" = -u ] || unset "$word"; done', "do :; done")
        self.shell_suite("delta")
        self.lines(self.run_mini("delta:npm", launcher=launcher, MINI_DB_PORT=1, **variables), 0)
        return self.witnessed()

    def test_the_engine_drops_them_before_the_npm_body(self):
        self.assertEqual(self.ports_seen(), ["delta port=- path=-"])

    def test_witness_with_the_throwaway_database_they_stay(self):
        self.assertEqual(self.ports_seen(MINI_DB=1), ["delta port=1 path=-"])


class TextInABashComputation(Defects):
    """Bash runs a command written in the index of an array when the text is computed: SU_NOM is an array of the launcher."""

    def setUp(self):
        super().setUp()
        self.executed = self.base / "executed"
        self.payload = f'SU_NOM[$(touch "{self.executed}")0]'

    def assert_tasks_refused(self, value):
        self.shell_suite("gamma")
        result = self.run_mini("gamma:shell", MINI_TASKS=value)
        self.assertFalse(self.executed.exists(), "a text of the setting was run")
        self.lines(result, 2)
        self.assertEqual(self.witnessed(), [], "no suite starts")

    def test_a_command_in_the_number_of_tasks_is_not_run(self):
        self.assert_tasks_refused(self.payload)

    def test_a_number_of_tasks_that_is_not_a_number_stops_with_code_two(self):
        self.assert_tasks_refused("many")

    def test_a_command_in_a_count_of_a_suite_is_not_run(self):
        for group, line in (("passed", f"{self.payload} passed, 0 failed"), ("failed", f"1 passed, {self.payload} failed")):
            with self.subTest(group=group):
                self.executed.unlink(missing_ok=True)
                self.shell_suite("gamma", f"echo '{line}'\n")
                result = self.run_mini("gamma:shell", patch=WIDE_COUNT_LINE)
                self.assertFalse(self.executed.exists(), "a text of the suite output was run")
                self.red(result)

    def test_a_count_that_is_not_a_number_makes_the_suite_red_and_the_next_one_runs(self):
        self.shell_suite("gamma", 'echo "many passed, 0 failed"\n')
        self.shell_suite("delta")
        self.red(self.run_mini("gamma:shell", "delta:shell", patch=WIDE_COUNT_LINE), suites=2, red=1)


class NumberOfTasksAbsentOrOutOfRange(Defects):
    """The two existing cases of TACHES check the code only; "engine not found" gives the same one."""

    def refused(self, sentence, launcher=base.LAUNCHER, **variables):
        self.shell_suite("gamma")
        result = self.run_mini("gamma:shell", launcher=launcher, **variables)
        self.assertEqual(self.lines(result, 2), [f"suite_engine: setting {sentence}: TACHES"], result.stderr)
        self.assertEqual(self.witnessed(), [], "no suite starts")

    def test_an_absent_number_of_tasks_is_refused(self):
        self.refused("absent", launcher=self.copied_launcher("TACHES=${MINI_TASKS:-1}\n", "\n"))

    def test_zero_tasks_is_refused(self):
        self.refused("invalid", MINI_TASKS="0")

    def test_a_text_as_number_of_tasks_is_refused_by_name(self):
        for value in ("many", f'SU_NOM[$(touch "{self.base / "executed"}")0]'):
            with self.subTest(value=value):
                self.refused("invalid", MINI_TASKS=value)

    def test_a_number_of_tasks_with_a_leading_zero_launches(self):
        self.shell_suite("gamma")
        lines = self.lines(self.run_mini("gamma:shell", MINI_TASKS="08"), 0)
        self.assertIn("mini: 8 suites at once, then in series: none", lines)
        self.assertEqual(lines[-1], "TOTAL suites=1 red=0")


class DatabaseVariableThatCannotBeDropped(Defects):
    def test_an_npm_suite_does_not_run_and_is_red(self):
        self.shell_suite("delta")
        self.red(self.run_mini("delta:npm", patch="readonly MINI_DB_PORT", MINI_DB_PORT=1))
        self.assertEqual(self.witnessed(), [], "the script of the suite does not run")


class ProcessArgumentsAtTheTimeLimit(Defects):
    """At the time limit the engine names the processes still alive: the program, never its arguments (they may carry a
    secret), in every output and every file of the launch."""

    MARKER = "fake-argument-" + "confidential"   # built at run time

    def launch_over_the_limit(self, suite_text, **variables):
        launcher = self.copied_launcher('ROUGES_DIR=""; ', 'ROUGES_DIR=$MINI_RED_DIR; ')
        text = launcher.read_text(encoding="utf-8")
        self.assertEqual(text.count("boucle_des_suites\necho"), 1, "the passage to replace in the fictitious launcher")
        launcher.write_text(text.replace("boucle_des_suites\necho",
                                         'boucle_des_suites\nprintf "%s" "$ROUGES_TEXTE" > "$MINI_RED_DIR/red.txt"\necho'),
                            encoding="utf-8")
        red_dir = self.base / "red"
        red_dir.mkdir()
        self.shell_suite("gamma", suite_text)
        result = self.run_mini("gamma:shell", launcher=launcher, MINI_TIMEOUT=2, MINI_PHASE="deep", MINI_RED_DIR=red_dir,
                               MINI_DURATIONS=self.durations, **variables)
        lines = self.lines(result, 1)
        self.assertTrue([l for l in lines if l.startswith("    mini: alive at the timeout: ")], result.stdout)   # the diagnostic stays
        self.assertNotIn(self.MARKER, result.stdout)
        self.assertNotIn(self.MARKER, result.stderr)
        written = [red_dir / "red.txt", self.report_log, self.durations]
        for path in written:
            self.assertTrue(path.stat().st_size, f"{path.name} is written")
            self.assertNotIn(self.MARKER, path.read_text(encoding="utf-8"), path.name)

    def test_the_arguments_of_a_live_process_are_never_written(self):
        self.launch_over_the_limit(f'"{sys.executable}" -c "import time; time.sleep(60)" "$HIDDEN"\n', HIDDEN=self.MARKER)

    def test_the_arguments_are_not_even_asked_for(self):
        # A fake ps, which gives the arguments only when asked for them: the same check where the real ps cannot run.
        fake = self.base / "bin" / "ps"
        fake.write_text('#!/bin/sh\ncase "$*" in\n  *command*|*args*) echo "123 1 S 00:05 python -c x fake-argument-""confidential" ;;\n'
                        '  *) echo "123 1 S 00:05 python" ;;\nesac\n')
        fake.chmod(0o755)
        self.launch_over_the_limit("sleep 60\n")


if __name__ == "__main__":
    unittest.main()
