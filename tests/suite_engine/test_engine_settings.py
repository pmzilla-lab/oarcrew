"""
The engine (tools/suite_engine.sh) with a fictitious launcher whose values are its own (tests/suite_engine/fictitious_launcher.sh):
what the launcher gives the engine, the refusal of a setting absent or unusable, and the behaviour of the engine with other values.

    python3 -m unittest discover -s tests/suite_engine -v

Standard library only, temporary folders. A fake uv starts this Python: no network, no container, no database, no home.
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
ENGINE = WORKSHOP / "tools" / "suite_engine.sh"
LAUNCHER = Path(__file__).resolve().parent / "fictitious_launcher.sh"

SETTINGS = ("ENGINE_LABEL", "ENGINE_OVERLAP_VARIABLE", "ENGINE_ORDER_TOOL", "ENGINE_PYTHON_PATH", "ENGINE_SKIP_PHASE",
            "ENGINE_SKIP_REPORT", "ENGINE_COUNT_LINE", "ENGINE_FAILURE_LINE", "ENGINE_SKIP_LINE", "ENGINE_NAMED_FAILURE")
MAY_BE_EMPTY = ("ENGINE_ORDER_TOOL", "ENGINE_PYTHON_PATH")

PASSING = """import os, unittest
class C(unittest.TestCase):
    def test_a(self):
        with open(os.environ["WITNESS"], "a") as f:
            f.write("%s port=%s path=%s\\n" % (__file__.split(os.sep)[-2], os.environ.get("MINI_DB_PORT", "-"),
                                               os.environ.get("PYTHONPATH", "-")))
"""
RED_TEST = """
    def test_b(self):
        self.assertEqual(1, 2)
"""
SKIPPED_TEST = """
    def test_c(self):
        self.skipTest("no database")
"""
WITNESS_SHELL = 'echo "%s port=${MINI_DB_PORT:--} path=-" >> "$WITNESS"\necho "1 passed, 0 failed"\n'
ORDER_TOOL = 'print("alpha:python\\t5")\nprint("beta:python\\t9")\n'


def row(label, count, rest):
    return f"{label:<22} {count:>5} tests · {rest}"


class Mini(unittest.TestCase):
    """A temporary root with its suites, a fake uv and a clean environment."""

    def setUp(self):
        self.base = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.base, True)
        self.root = self.base / "root"
        self.scratch = self.base / "tmp"
        self.helpers = self.base / "helpers"
        for folder in (self.root, self.scratch, self.helpers, self.base / "bin"):
            folder.mkdir()
        self.uv_calls = self.base / "uv_calls"
        fake_uv = self.base / "bin" / "uv"
        fake_uv.write_text('#!/bin/sh\nprintf \'%%s\\n\' "$*" >> "%s"\n[ "$1" = run ] || exit 0\nshift 2\nexec "%s" "$@"\n'
                           % (self.uv_calls, sys.executable))
        fake_uv.chmod(0o755)
        self.order_tool = self.base / "order_tool.py"
        self.order_tool.write_text(ORDER_TOOL)
        self.witness = self.base / "witness"
        self.durations = self.base / "durations.tsv"
        self.report_log = self.base / "report_log"

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def python_suite(self, name, more=""):
        self.write(f"tests/{name}/test_x.py", PASSING + more)

    def shell_suite(self, name, text=None):
        self.write(f"tests/{name}.sh", WITNESS_SHELL % name if text is None else text)

    def run_mini(self, *entries, patch=None, launcher=LAUNCHER, **variables):
        env = {"PATH": f"{self.base / 'bin'}{os.pathsep}{os.environ['PATH']}", "TMPDIR": str(self.scratch),
               "PYTHONDONTWRITEBYTECODE": "1", "WITNESS": str(self.witness), "MINI_REPORT_LOG": str(self.report_log)}
        if patch is not None:
            (self.base / "patch.sh").write_text(patch + "\n", encoding="utf-8")
            env["MINI_PATCH"] = str(self.base / "patch.sh")
        env.update({k: str(v) for k, v in variables.items()})
        process = subprocess.Popen(["/bin/bash", str(launcher), *entries], cwd=self.root, env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            out, err = process.communicate(timeout=40)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            self.fail("the launch did not end")
        out = re.sub(r"\b\d+,\d s\b", "<d> s", out)
        return subprocess.CompletedProcess(process.args, process.returncode, out, err)

    def lines(self, result, code):
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout.splitlines()

    def witnessed(self):
        return sorted(self.witness.read_text().splitlines()) if self.witness.exists() else []


class SettingAbsentOrUnusable(Mini):
    def setUp(self):
        super().setUp()
        self.python_suite("alpha")

    def refused(self, patch, sentence, name, **variables):
        result = self.run_mini("alpha:python", patch=patch, MINI_DURATIONS=self.durations, **variables)
        self.assertEqual(self.lines(result, 2), [f"suite_engine: setting {sentence}: {name}"], result.stderr)
        self.assertEqual(self.witnessed(), [], "no suite starts")
        self.assertFalse(self.uv_calls.exists(), "no suite starts")
        self.assertFalse(self.durations.exists(), "no durations line")
        self.assertEqual(list(self.scratch.iterdir()), [], "no temporary folder")

    def test_setting_absent(self):
        for name in SETTINGS:
            with self.subTest(name=name):
                self.refused(f"unset {name}", "absent", name)

    def test_list_of_database_variables_absent(self):
        """RETRAIT is a list: absent stops the engine, with or without the throwaway database."""
        for database in ("", "1"):
            with self.subTest(database=database):
                self.refused(None, "absent", "RETRAIT", MINI_NO_STRIP_LIST=1, MINI_DB=database)

    def test_text_left_in_the_caller_environment_is_not_a_list(self):
        self.refused(None, "absent", "RETRAIT", MINI_NO_STRIP_LIST=1, RETRAIT="texte")

    def test_a_setting_and_the_list_both_absent(self):
        self.refused("unset ENGINE_NAMED_FAILURE", "absent", "ENGINE_NAMED_FAILURE", MINI_NO_STRIP_LIST=1)

    def test_setting_empty(self):
        for name in SETTINGS:
            if name not in MAY_BE_EMPTY:
                with self.subTest(name=name):
                    self.refused(f"{name}=''", "invalid", name)

    def test_setting_unusable(self):
        cases = (
            ("ENGINE_LABEL", "a/b"),
            ("ENGINE_OVERLAP_VARIABLE", "a[0]"),
            ("ENGINE_SKIP_REPORT", "no_such_function"),
            ("ENGINE_COUNT_LINE", r"^\([0-9]*\) passed"),
            ("ENGINE_COUNT_LINE", r"^\([0-9]*\)/\([0-9]*\)"),
            ("ENGINE_FAILURE_LINE", "("),
        )
        for name, value in cases:
            with self.subTest(name=name, value=value):
                self.refused(f"{name}='{value}'", "invalid", name)

    def test_the_other_unusable_forms_are_refused(self):
        cases = (("ENGINE_SKIP_PHASE", "$'a\\nb'"), ("ENGINE_SKIP_LINE", "'\\('"), ("ENGINE_NAMED_FAILURE", "'a/b'"))
        for name, value in cases:
            with self.subTest(name=name):
                self.refused(f"{name}={value}", "invalid", name)

    def test_the_first_fault_in_the_order_of_the_settings_stops(self):
        self.refused("unset ENGINE_NAMED_FAILURE\nENGINE_LABEL=''", "invalid", "ENGINE_LABEL")


class WhatTheLauncherGives(Mini):
    def test_empty_values_that_are_allowed(self):
        self.python_suite("alpha")
        self.python_suite("beta")
        self.durations.write_text("")
        result = self.run_mini("alpha--test_x--C--test_a:python", MINI_TASKS=2, MINI_DURATIONS=self.durations)
        lines = self.lines(result, 0)
        self.assertIn("mini: declared start order (durations unavailable)", lines, result.stderr)
        self.assertEqual(self.witnessed(), ["alpha port=- path=tests/alpha/"])

    def test_the_python_path_of_the_launcher_is_added_for_a_named_test_only(self):
        self.python_suite("alpha")
        self.python_suite("beta")
        result = self.run_mini("alpha--test_x--C--test_a:python", "beta:python", MINI_HELPERS=self.helpers)
        self.lines(result, 0)
        self.assertEqual(self.witnessed(), [f"alpha port=- path=tests/alpha/:{self.helpers}", "beta port=- path=-"])

    def test_the_order_tool_of_the_launcher_is_used(self):
        self.python_suite("alpha")
        self.python_suite("beta")
        result = self.run_mini("alpha:python", "beta:python", MINI_TASKS=2, MINI_DURATIONS=self.durations,
                               MINI_ORDER_TOOL=self.order_tool)
        self.assertIn("mini: start order by measured durations (2 suites measured, 0 without a measure)",
                      self.lines(result, 0), result.stderr)

    def test_loading_still_runs_nothing(self):
        empty = self.base / "empty"
        empty.mkdir()
        result = subprocess.run(["/bin/bash", "--noprofile", "--norc", "-c", 'set -u; . "$1"', "bash", str(ENGINE)], cwd=empty,
                                env={"PATH": str(self.base / "no-tool")}, capture_output=True, text=True, timeout=30,
                                stdin=subprocess.DEVNULL)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(list(empty.iterdir()), [])

    def test_the_touched_functions_have_their_new_names_only(self):
        script = '. "$1" || exit 9; compgen -A function'
        result = subprocess.run(["/bin/bash", "--noprofile", "--norc", "-c", script, "bash", str(ENGINE)], capture_output=True,
                                text=True, timeout=30, stdin=subprocess.DEVNULL)
        defined = set(result.stdout.split())
        new = {"prepare_overlap", "order_starts", "start_suite", "list_failures", "failed_tests_line", "show_suite",
               "prepare_uv_environments", "engine_check_settings"}
        old = {"preparer_chevauchement", "ordonner_departs", "demarrer_suite", "liste_echecs", "ligne_tests_en_echec",
               "afficher_suite", "preparer_environnements_uv"}
        self.assertEqual((new - defined, old & defined), (set(), set()))


class EngineWithItsOwnLauncher(Mini):
    def test_the_engine_runs_with_no_other_file_of_the_workshop(self):
        copy = self.base / "copy"
        for source in (ENGINE, LAUNCHER):
            target = copy / source.relative_to(WORKSHOP)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, target)
        self.shell_suite("gamma")
        lines = self.lines(self.run_mini("gamma:shell", launcher=copy / LAUNCHER.relative_to(WORKSHOP)), 0)
        self.assertIn(row("gamma (shell)", 1, "OK · <d> s"), lines)

    def four_suites(self):
        self.python_suite("alpha")
        self.python_suite("beta")
        self.shell_suite("gamma")
        self.shell_suite("delta")
        return ("alpha:python", "beta--test_x--C--test_a:python", "gamma:shell", "delta:npm")

    def ports(self):
        return [" ".join(line.split()[:2]) for line in self.witnessed()]

    def test_suite_without_the_throwaway_database(self):
        entries = self.four_suites()
        self.lines(self.run_mini(*entries, MINI_DB_PORT=1), 0)
        self.assertEqual(self.ports(), ["alpha port=-", "beta port=-", "delta port=-", "gamma port=-"])

    def test_suite_with_the_throwaway_database(self):
        entries = self.four_suites()
        self.lines(self.run_mini(*entries, MINI_DB=1, MINI_DB_PORT=1), 0)
        self.assertEqual(self.ports(), ["alpha port=1", "beta port=1", "delta port=1", "gamma port=1"])

    def launch_with_the_list(self, **variables):
        lines = self.lines(self.run_mini(*self.four_suites(), MINI_DB_PORT=1, **variables), 0)
        self.assertEqual([l for l in lines if l.startswith("suite_engine:")], [])
        self.assertEqual(lines[-1], "TOTAL suites=4 red=0")
        return self.ports()

    def test_list_set_and_empty_is_not_absent(self):
        self.assertEqual(self.launch_with_the_list(MINI_DB=1), ["alpha port=1", "beta port=1", "delta port=1", "gamma port=1"])

    def test_list_set_with_a_name_is_applied(self):
        self.assertEqual(self.launch_with_the_list(), ["alpha port=-", "beta port=-", "delta port=-", "gamma port=-"])

    def test_list_set_over_a_text_exported_by_the_caller(self):
        """The launcher assigns the list over an exported RETRAIT (declare -ax): accepted, and the output does not change."""
        entries = self.four_suites()
        for database in ("", "1"):   # list filled, then empty
            with self.subTest(database=database):
                seen = []
                for exported in ({}, {"RETRAIT": "texte"}):
                    self.witness.unlink(missing_ok=True)
                    result = self.run_mini(*entries, MINI_DB_PORT=1, MINI_DB=database, **exported)
                    seen.append((self.lines(result, 0), self.ports()))
                self.assertEqual(seen[1], seen[0])
                self.assertEqual(seen[1][0][-1], "TOTAL suites=4 red=0")
                port = "1" if database else "-"
                self.assertEqual(seen[1][1], [f"{n} port={port}" for n in ("alpha", "beta", "delta", "gamma")])

    def test_red_python_suite(self):
        self.python_suite("alpha", RED_TEST)
        result = self.run_mini("alpha:python")
        lines = self.lines(result, 1)
        start = lines.index(row("alpha", 2, "ÉCHEC (code 1): FAILED (failures=1) · <d> s"))
        self.assertEqual(lines[start + 1:start + 5], [
            "    All the failures of the suite:", "    FAIL: test_b (test_x.C.test_b)", "        AssertionError: 1 != 2",
            "mini: failed tests: alpha: test_x.C.test_b"], result.stdout)
        self.assertIn("TOTAL suites=1 red=1", lines)

    def test_red_shell_suite(self):
        self.shell_suite("gamma", 'echo "BAD one"\necho "1 passed, 1 failed"\nexit 1\n')
        lines = self.lines(self.run_mini("gamma:shell"), 1)
        start = lines.index(row("gamma (shell)", 2, "ÉCHEC (code 1, 1 failure(s)) · <d> s"))
        self.assertEqual(lines[start + 1:start + 3], ["    All the failures of the suite:", "    BAD one"])

    def test_count_unreadable(self):
        self.shell_suite("gamma", 'echo "3 réussis, 0 échec(s)"\n')
        lines = self.lines(self.run_mini("gamma:shell"), 1)
        self.assertIn(row("gamma (shell)", 0, "ÉCHEC (code 0, ? failure(s)) · <d> s"), lines)
        self.assertIn("TOTAL suites=1 red=1", lines)

    def test_named_failure_read_with_the_sentence_of_the_launcher(self):
        self.shell_suite("delta", 'echo "refused: no test ran"\nexit 1\n')
        lines = self.lines(self.run_mini("delta:npm"), 1)
        self.assertIn(row("delta (npm)", "?", "ÉCHEC: no test ran · <d> s"), lines)

    def test_time_limit(self):
        pid_file = self.base / "sleeper"
        self.shell_suite("gamma", f'sleep 60 &\necho $! > "{pid_file}"\nwait\n')
        lines = self.lines(self.run_mini("gamma:shell", MINI_TIMEOUT=1), 1)
        self.assertIn(row("gamma (shell)", "?", "ÉCHEC: timeout exceeded (1 s) · <d> s"), lines)
        self.assertTrue([l for l in lines if l.startswith("    mini: alive at the timeout: ")], lines)
        pid = int(pid_file.read_text())
        for _ in range(30):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.1)
        os.kill(pid, signal.SIGKILL)
        self.fail("a process of the suite remains")

    def test_skip(self):
        self.shell_suite("gamma", 'echo "skip: x"\necho "3 passed, 0 failed"\n')
        lines = self.lines(self.run_mini("gamma:shell"), 0)
        self.assertIn(row("gamma (shell)", 3, "OK (skipped=1) · <d> s"), lines)

    def overlap(self, **variables):
        """Two tasks: alpha in parallel, beta in series. True when beta started before alpha ended."""
        done = self.base / "alpha_done"
        seen = self.base / "beta_saw"
        for path in (done, seen):
            path.unlink(missing_ok=True)
        self.shell_suite("alpha", f'sleep 2\n: > "{done}"\necho "1 passed, 0 failed"\n')
        self.shell_suite("beta", f'[ -e "{done}" ] && echo after > "{seen}" || echo during > "{seen}"\necho "1 passed, 0 failed"\n')
        result = self.run_mini("alpha:shell", "beta:shell", MINI_TASKS=2, MINI_SERIAL="beta", **variables)
        return self.lines(result, 0), seen.read_text().strip()

    def test_overlap_cut(self):
        lines, beta = self.overlap(MINI_OVERLAP=0)
        self.assertIn("mini: overlap off (MINI_OVERLAP=0)", lines)
        self.assertEqual(beta, "after")

    def test_overlap_allowed_without_the_variable(self):
        """The witness of the previous case: the same suites do overlap when nothing cuts it."""
        lines, beta = self.overlap()
        self.assertIn("mini: overlap of the serial phase: beta; never with: none", lines)
        self.assertEqual(beta, "during")
        self.assertIn("mini: 2 suites at once, then in series: beta", lines)

    def test_skip_phase(self):
        self.python_suite("alpha", SKIPPED_TEST)
        self.shell_suite("gamma")
        self.lines(self.run_mini("alpha:python", "gamma:shell", MINI_PHASE="deep"), 0)
        report = self.report_log.read_text()
        self.assertEqual(re.findall(r"^called (.*)$", report, re.M), ["alpha python", "gamma shell"])
        self.assertIn("no database", report, "the output of the suite is given to the report")
        self.assertIn(" -v ", self.uv_calls.read_text())
        self.report_log.unlink()
        self.uv_calls.unlink()
        self.lines(self.run_mini("alpha:python", "gamma:shell", MINI_PHASE="shallow"), 0)
        self.assertFalse(self.report_log.exists())
        self.assertNotIn(" -v ", self.uv_calls.read_text())


if __name__ == "__main__":
    unittest.main()
