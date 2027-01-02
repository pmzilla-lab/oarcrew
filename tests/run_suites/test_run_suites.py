"""The simple launcher, tools/run_suites.sh: the suites a project declares in workshop.json, run in series.

    python3 -I -B -m unittest discover -s tests/run_suites -q

Standard library, bash, sh and the standard Unix commands only.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracked_copy import copy_tracked  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_case import WORKSHOP, ProjectCase  # noqa: E402

GREEN = "echo ok"


def suite(name, command=GREEN, folder=None):
    return {"name": name, "folder": folder or f"tests/{name}", "command": command}


class LauncherCase(ProjectCase):
    def declare(self, *suites, timeout=60):
        for each in suites:
            self.add(f"{each['folder']}/present.txt", "x\n")
        self.settings({"launcher": {"timeout": timeout, "suites": list(suites)}})

    def settings(self, content):
        self.add("workshop.json", json.dumps(content, ensure_ascii=False) + "\n")

    def check(self, result, code):
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        return result.stdout.splitlines()

    def line_of(self, name, lines):
        found = [line for line in lines if line.startswith(f"{name} (shell)")]
        self.assertEqual(len(found), 1, "\n".join(lines))
        return found[0]

    def summary(self, lines, asked, declared, shown, red, verdict):
        self.assertRegex(
            lines[-1],
            rf"^run_suites: {asked} asked of {declared} declared, {shown} shown, {red} red: {verdict}$",
        )

    def refused(self, result):
        """Code 2, nothing launched: each declared command of these tests would create the file "launched"."""
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, output)
        self.assertNotIn("VERT", output)
        self.assertNotEqual(output.strip(), "", "a refusal says why")
        self.assertFalse((self.project / "launched").exists(), output)


class Settings(LauncherCase):
    def marked(self, **changes):
        entry = suite("unit", "touch launched; echo ok")
        entry.update(changes)
        return entry

    def test_refused_settings_launch_nothing(self):
        good = self.marked()
        self.add("tests/unit/present.txt", "x\n")

        def launcher(suites=None, **changes):
            content = {"timeout": 60, "suites": [good] if suites is None else suites}
            content.update(changes)
            return {"launcher": content}

        def without(key):
            return {name: value for name, value in good.items() if name != key}

        cases = {
            "no launcher section": {},
            "suites absent": {"launcher": {"timeout": 60}},
            "suites empty": launcher([]),
            "suites not a list": launcher(good),
            "suites of texts": launcher(["unit"]),
            "name absent": launcher([without("name")]),
            "folder absent": launcher([without("folder")]),
            "command absent": launcher([without("command")]),
            "unknown field": launcher([self.marked(count="x")]),
            "name empty": launcher([self.marked(name="")]),
            "folder empty": launcher([self.marked(folder="")]),
            "command empty": launcher([self.marked(command="")]),
            "name not a text": launcher([self.marked(name=1)]),
            "folder not a text": launcher([self.marked(folder=["tests"])]),
            "command not a text": launcher([self.marked(command=["true"])]),
            "name with a space": launcher([self.marked(name="a b")]),
            "name with an accent": launcher([self.marked(name="été")]),
            "name starting with a dash": launcher([self.marked(name="-unit")]),
            "name twice": launcher([good, good]),
            "folder absolute": launcher([self.marked(folder=str(self.project / "tests/unit"))]),
            "folder going up": launcher([self.marked(folder="tests/../tests/unit")]),
            "command on two lines": launcher([self.marked(command="touch launched\necho ok")]),
            "timeout absent": {"launcher": {"suites": [good]}},
            "timeout zero": launcher(timeout=0),
            "timeout negative": launcher(timeout=-1),
            "timeout true": launcher(timeout=True),
            "timeout a text": launcher(timeout="60"),
        }
        for label, content in cases.items():
            with self.subTest(label):
                self.settings(content)
                self.refused(self.launch())

    def test_refused_files_launch_nothing(self):
        entry = json.dumps(self.marked())
        good = '{"launcher": {"timeout": 60, "suites": [%s]}}' % entry
        self.add("tests/unit/present.txt", "x\n")
        with self.subTest("absent"):
            self.refused(self.launch())
        for label, content in {
            "not JSON": good[:-1],
            "key twice": '{"launcher": {"timeout": 60, "timeout": 60, "suites": [%s]}}' % entry,
        }.items():
            with self.subTest(label):
                self.add("workshop.json", content)
                self.refused(self.launch())
        with self.subTest("a link"):
            (self.project / "workshop.json").unlink()
            self.add("other.json", good)
            (self.project / "workshop.json").symlink_to("other.json")
            self.refused(self.launch())
        with self.subTest("unreadable"):
            (self.project / "workshop.json").unlink()
            self.add("workshop.json", good).chmod(0)
            self.refused(self.launch())

    def test_reader_returns_the_declared_list(self):
        declared = [suite("unit", "true"), suite("web", "cd web && npm test", "web")]
        self.settings({"launcher": {"timeout": 60, "suites": declared}})
        code = "import json, sys; sys.path.insert(0, sys.argv[1]); import workshop_settings as w; print(json.dumps(w.suites('.')))"
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c", code, str(self.tools)],
            cwd=self.project, env=self.environment, capture_output=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), declared)


class Calls(LauncherCase):
    def three(self):
        self.declare(*[suite(name, f"echo {name} >> order; echo ok") for name in ("first", "second", "third")])

    def order(self):
        path = self.project / "order"
        return path.read_text(encoding="utf-8").split() if path.exists() else []

    def test_without_a_name_all_suites_run_in_declared_order(self):
        self.three()
        lines = self.check(self.launch(), 0)
        self.assertEqual(self.order(), ["first", "second", "third"])
        for name in ("first", "second", "third"):
            self.assertIn("1 tests · OK", self.line_of(name, lines))
        self.summary(lines, 3, 3, 3, 0, "VERT")
        self.assertEqual(list(self.run_folder.iterdir()), [])

    def test_one_name_runs_that_suite_only(self):
        self.three()
        lines = self.check(self.launch("second"), 0)
        self.assertEqual(self.order(), ["second"])
        self.summary(lines, 1, 3, 1, 0, "VERT")

    def test_unknown_repeated_or_option_launch_nothing(self):
        self.three()
        for label, names in {"unknown": ("first", "fourth"), "repeated": ("first", "first"), "option": ("--all",)}.items():
            with self.subTest(label):
                result = self.launch(*names)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertNotIn("VERT", result.stdout)
                self.assertEqual(self.order(), [])

    def copied_tools(self):
        copy = self.tmp / "tools"
        copy_tracked(WORKSHOP / "tools", copy)
        self.tools = copy
        return copy

    def test_without_the_engine_nothing_runs(self):
        self.three()
        (self.copied_tools() / "suite_engine.sh").unlink()
        result = self.launch()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("VERT", result.stdout)
        self.assertEqual(self.order(), [])

    def test_an_engine_that_stops_after_the_first_suite_is_never_green(self):
        engine = self.copied_tools() / "suite_engine.sh"
        with engine.open("a", encoding="utf-8") as handle:
            handle.write('\nboucle_des_suites() { start_suite 0; wait "${WRAP[0]}"; show_suite 0; }\n')
        for label, first in {"first green": GREEN, "first red": "echo bad; exit 1"}.items():
            with self.subTest(label):
                self.declare(suite("first", first), suite("second"))
                result = self.launch()
                lines = self.check(result, 2)
                self.assertNotIn("VERT", result.stdout)
                self.assertRegex(lines[-1], r"^run_suites: .*: INCOMPLET$")


class Verdict(LauncherCase):
    def red_between_two_green(self, command, folder=None, timeout=60):
        self.declare(suite("before"), suite("middle", command, folder), suite("after"), timeout=timeout)
        lines = self.check(self.launch(), 1)
        self.assertIn("OK", self.line_of("before", lines))
        self.assertIn("OK", self.line_of("after", lines))
        self.summary(lines, 3, 3, 3, 1, "ROUGE")
        line = self.line_of("middle", lines)
        self.assertIn("ÉCHEC", line)
        return line, lines

    def test_red_between_two_green(self):
        self.red_between_two_green("echo bad; exit 1")

    def test_return_code_is_shown_as_it_is(self):
        line, _ = self.red_between_two_green("echo bad; exit 3")
        self.assertIn("code 3", line)

    def test_command_not_found_is_red(self):
        line, _ = self.red_between_two_green("no-such-command-here")
        self.assertIn("code 127", line)

    def test_timeout_is_red_and_the_next_suite_runs(self):
        line, _ = self.red_between_two_green("echo start; sleep 30", timeout=2)
        self.assertIn("timeout exceeded", line)

    def test_absent_folder_is_red_and_the_others_run(self):
        self.declare(suite("before"), suite("middle", "touch launched; echo ok"), suite("after"))
        shutil.rmtree(self.project / "tests/middle")
        lines = self.check(self.launch(), 1)
        self.assertIn("missing", self.line_of("middle", lines))
        self.assertIn("OK", self.line_of("after", lines))
        self.assertFalse((self.project / "launched").exists())
        self.summary(lines, 3, 3, 3, 1, "ROUGE")

    def test_folder_without_a_file_is_red_and_its_command_is_not_run(self):
        self.declare(suite("unit", "touch launched; echo ok"))
        (self.project / "tests/unit/present.txt").unlink()
        (self.project / "tests/unit/empty").mkdir()
        lines = self.check(self.launch(), 1)
        self.assertIn("no test ran", self.line_of("unit", lines))
        self.assertFalse((self.project / "launched").exists())

    def test_code_zero_without_any_output_is_red(self):
        self.declare(suite("unit", "true"))
        lines = self.check(self.launch(), 1)
        self.assertIn("no test ran", self.line_of("unit", lines))

    def test_known_limit_code_zero_with_text_and_no_test_is_green(self):
        # Accepted limit: the launcher believes the return code; counting belongs to the script of the project.
        self.declare(suite("unit", "echo 'Ran 0 tests'"))
        lines = self.check(self.launch(), 0)
        self.summary(lines, 1, 1, 1, 0, "VERT")

    def test_green_output_is_shown_and_red_output_is_cut_to_its_end(self):
        numbered = "for i in $(seq 100 140); do echo row-$i; done"
        self.declare(suite("unit", numbered))
        self.assertIn("row-100", self.check(self.launch(), 0))
        self.declare(suite("unit", numbered + "; exit 1"))
        lines = [line.strip() for line in self.check(self.launch(), 1)]
        self.assertIn("row-140", lines)
        self.assertNotIn("row-100", lines)


class Traps(LauncherCase):
    def green(self, command, folder=None):
        self.declare(suite("unit", command, folder))
        lines = self.check(self.launch(typed="typed-by-the-caller\n"), 0)
        self.assertIn("1 tests · OK", self.line_of("unit", lines))
        return lines

    def test_command_runs_from_the_root_of_the_project(self):
        self.green("test -f workshop.json && echo ok")

    def test_quotes_dollar_accents_and_spaces_reach_the_shell_unchanged(self):
        lines = self.green("""V=deux; printf '%s\\n' "été $V 'simple' \\$V" """.strip(), folder="tests/mon dossier é")
        self.assertIn("été deux 'simple' $V", lines)

    def test_output_without_a_final_newline(self):
        self.green("printf ok")

    def test_a_suite_cannot_read_the_keyboard(self):
        lines = self.green("cat; echo ok")
        self.assertNotIn("typed-by-the-caller", "\n".join(lines))

    def test_a_false_green_count_printed_by_a_red_suite(self):
        self.declare(suite("unit", "echo '1 green, 0 red'; exit 1"))
        lines = self.check(self.launch(), 1)
        self.assertIn("ÉCHEC", self.line_of("unit", lines))

    def test_a_false_red_count_printed_by_a_green_suite(self):
        self.green("echo '0 green, 1 red'")

    def test_interruption_stops_the_suite_and_removes_the_run_folder(self):
        self.declare(suite("unit", "echo $$ > pid.tmp; mv pid.tmp pid; sleep 30; touch finished"))
        process = subprocess.Popen(
            ["/bin/bash", str(self.tools / "run_suites.sh")],
            cwd=self.project, env=self.environment, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.addCleanup(lambda: process.poll() is None and process.kill())
        pid_file = self.project / "pid"
        self.wait_until(lambda: pid_file.exists() or process.poll() is not None, "the suite did not start")
        self.assertTrue(pid_file.exists(), "the launcher ended before the suite started")
        process.send_signal(signal.SIGTERM)
        self.assertNotEqual(process.wait(timeout=20), 0)
        pid = int(pid_file.read_text())

        def gone():
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            return False

        self.wait_until(gone, "the suite is still running")
        self.assertFalse((self.project / "finished").exists())
        self.assertEqual(list(self.run_folder.iterdir()), [])

    def wait_until(self, condition, message):
        end = time.monotonic() + 20
        while not condition():
            self.assertLess(time.monotonic(), end, message)
            time.sleep(0.05)


if __name__ == "__main__":
    unittest.main()
