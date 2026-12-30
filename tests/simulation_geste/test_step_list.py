"""The single list of steps of a step file: `STEPS=(...)`, `play_steps`, and the fingerprint recording kept last. Invented values, temporary tree, fake pgrep and docker.

    python3 -I -m unittest discover -s tests/simulation_geste -p test_step_list.py -v
"""
import importlib.util
import os
import re
import subprocess
import unittest

import test_step_settings as base

TOOL = base.Path(__file__).resolve().parents[2] / "tools" / "simulation_geste.py"
_SPEC = importlib.util.spec_from_file_location("simulation_geste_tool", TOOL)
tool = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tool)

RECORD = "tools/envelope.sh record"
THREE = """STEPS=(prepare apply record)
prepare() {
  faire echo prepare
}
apply() {
  faire echo apply
}
record() {
  faire bash tools/envelope.sh record
}
play_steps
sortir 0
"""


def played(output):
    return re.findall(r"^étape (\S+) : début \d\d:\d\d:\d\d$", output, re.M)


class StepListTree(base.SettingsTree):
    command = RECORD

    def setUp(self):
        super().setUp()
        self.settings(dict(base.VALUES, fingerprint_command=self.command))

    def simulate(self, body):
        return self.run_tool(self.step(body))

    def assert_refused(self, body, reason):
        result = self.simulate(body)
        self.assertEqual((result.returncode, result.stdout), (3, f"simulation: step list refused: {reason}\n"), result.stderr)

    def assert_red_on_steps(self, body, got, expected):
        result = self.simulate(body)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout.rstrip("\n").split("\n")[-1], f"simulation : rouge (étapes jouées : {got} ; liste : {expected})")


class Played(StepListTree):
    def test_every_step_is_played_in_order(self):
        result = self.simulate(THREE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(played(result.stdout), ["prepare", "apply", "record"])
        self.assertEqual(len(re.findall(r"^étape \S+ : fin \d\d:\d\d:\d\d, code 0$", result.stdout, re.M)), 3, result.stdout)
        self.assertIn("\nlist: 3 step(s) played in order\n", result.stdout)

    def test_step_skipped_in_the_trial_is_red(self):
        body = THREE.replace("play_steps\n", '[ "$A_BLANC" = "1" ] && sortir 0\nplay_steps\n')
        self.assert_red_on_steps(body, "aucune", "prepare, apply, record")

    def test_step_that_leaves_early_is_red(self):
        body = THREE.replace("faire echo apply", "sortir 0")
        self.assert_red_on_steps(body, "prepare, apply", "prepare, apply, record")

    def test_list_never_played_is_red(self):
        self.assert_red_on_steps(THREE.replace("play_steps\n", ""), "aucune", "prepare, apply, record")

    def test_body_cannot_redefine_the_loop(self):
        body = THREE.replace("play_steps\n", "play_steps() { :; }\nplay_steps\n")
        result = self.simulate(body)   # the loop belongs to the block: the body cannot redefine it
        self.assertEqual(result.returncode, 3, result.stdout)

    def test_failing_step_stops_the_list(self):
        result = self.simulate(THREE.replace("faire echo apply", "return 4"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(played(result.stdout), ["prepare", "apply"])
        self.assertRegex(result.stdout, r"étape apply : fin \d\d:\d\d:\d\d, code 4\n")

    def test_step_that_exits_has_its_end_line(self):
        result = self.simulate(THREE.replace("faire echo apply", "sortir 5"))
        self.assertRegex(result.stdout, r"étape apply : fin \d\d:\d\d:\d\d, code 5\n")

    def test_file_without_list_only_says_so(self):
        result = self.simulate("faire echo a\nsortir 0")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("\nlist: absent\n", result.stdout)
        self.assertEqual(played(result.stdout), [])

    def test_file_without_list_needs_no_new_setting(self):
        self.settings(base.VALUES)
        result = self.simulate("faire echo a\nsortir 0")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class Declarations(StepListTree):
    def test_empty_list(self):
        self.assert_refused("STEPS=()\nplay_steps\nsortir 0", "empty list")

    def test_name_twice(self):
        self.assert_refused("STEPS=(a a)\na() {\n  faire true\n}\nplay_steps", "duplicate name: a")

    def test_name_without_function(self):
        self.assert_refused("STEPS=(a b)\na() {\n  faire true\n}\nplay_steps", "step without a function: b")

    def test_function_defined_twice(self):
        self.assert_refused("STEPS=(a)\na() { faire true; }\na() { faire true; }\nplay_steps", "step function defined twice: a")

    def test_second_assignment_or_indented_list(self):
        for body in ("STEPS=(a)\nSTEPS+=(b)\n", "if true; then\n  STEPS=(a)\nfi\n", "STEPS=(a\n  b)\n"):
            with self.subTest(body=body):
                self.assert_refused(body + "a() { faire true; }\nplay_steps", "unreadable list")

    def test_dry_run_branch_inside_a_step(self):
        for line in ('[ "$A_BLANC" = "1" ] || faire true', '[ -n "$ETAPE_A_BLANC" ] || faire true', 'if [[ "$A_BLANC" != 1 ]]; then faire true; fi'):
            with self.subTest(line=line):
                self.assert_refused("STEPS=(a)\na() {\n  " + line + "\n}\nplay_steps", "dry run tested inside the step a")

    def test_dry_run_branch_outside_the_steps_is_admitted(self):
        body = 'STEPS=(a)\nvalue=real\n[ "$A_BLANC" != "1" ] || value=example   # A_BLANC\na() {\n  faire echo "$value"   # A_BLANC\n}\nplay_steps\nsortir 0'
        result = self.simulate(body)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("à blanc : echo example\n", result.stdout)

    def test_the_loop_refuses_at_run_time(self):
        for body in ("play_steps\nsortir 0", "STEPS=(missing)\nplay_steps\nsortir 0"):
            with self.subTest(body=body):
                path = self.step(body)
                env = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.work), "LANG": "C.UTF-8", "ETAPE_A_BLANC": "1", "ETAPE_DIR": str(self.work)}
                result = subprocess.run(["zsh", "-f", path], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("liste d'étapes refusée : aucune étape n'est lancée", result.stdout)


class Fingerprints(StepListTree):
    def test_setting_required_by_a_file_with_a_list(self):
        self.settings(base.VALUES)
        self.assert_setting_refused("fingerprint_command", self.step(THREE))

    def test_wrong_setting(self):
        for value in ("  ", "-x", 1, ["x"]):
            with self.subTest(value=value):
                self.settings(dict(base.VALUES, fingerprint_command=value))
                self.assert_setting_refused("fingerprint_command", self.step(THREE))

    def test_empty_command_means_the_project_has_none(self):
        self.settings(dict(base.VALUES, fingerprint_command=""))
        result = self.simulate(THREE.replace("play_steps\n", "play_steps\nfaire echo after\n"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_step_after_the_fingerprints(self):
        self.assert_refused(THREE.replace("(prepare apply record)", "(prepare record apply)"), "fingerprints outside the last step")

    def test_called_twice(self):
        self.assert_refused(THREE.replace("faire echo apply", "faire bash tools/envelope.sh record"), "fingerprints called 2 times")

    def test_not_alone_in_the_last_step(self):
        for extra in ("  faire echo more\n", ""):
            line = "  faire bash tools/envelope.sh record\n"
            body = THREE.replace(line, line + extra) if extra else THREE.replace(line, line.rstrip() + " && faire echo more\n")
            with self.subTest(extra=extra):
                self.assert_refused(body, "fingerprints not alone in the last step")

    def test_in_the_end_hook(self):
        body = THREE.replace("play_steps\n", "avant_fin() {\n  faire bash tools/envelope.sh record\n}\nplay_steps\n")
        self.assert_refused(body, "fingerprints in avant_fin")

    def test_command_after_the_loop(self):
        body = THREE.replace("play_steps\n", "play_steps\nfaire echo after\n")
        result = self.simulate(body)
        self.assertEqual(result.returncode, 3, result.stdout)
        self.assertRegex(result.stdout, r"^simulation: step list refused: command after the loop, line \d+\n$")

    def test_end_hook_that_releases_a_lock_is_admitted(self):
        body = THREE.replace("play_steps\n", "avant_fin() {\n  faire echo release\n}\nplay_steps\n")
        result = self.simulate(body)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

class CalledOnlyByTheLoop(StepListTree):
    def test_record_called_by_another_step(self):
        body = THREE.replace("(prepare apply record)", "(apply record)").replace("faire echo apply", "record; faire echo next")
        self.assert_refused(body, "step called outside the loop: record")

    def test_record_called_before_the_loop(self):
        self.assert_refused(THREE.replace("play_steps\n", "record\nplay_steps\n"), "step called outside the loop: record")

    def test_record_called_by_the_end_hook(self):
        body = THREE.replace("play_steps\n", "avant_fin() {\n  record\n}\nplay_steps\n")
        self.assert_refused(body, "step called outside the loop: record")

    def test_other_ways_to_call_a_step(self):
        for line in ("faire record", "( record )", "echo $(record)", 'case "$x" in x) record ;; esac', "if record; then :; fi", "helper() { record; }",
                     'if [[ "$x" = "1" ]] { record }', 'if [[ -n "$x" && -n "$y" ]] { record }', "for n (1) record",
                     "for n (1 2) { record }", 'record "()"'):
            with self.subTest(line=line):
                self.assert_refused(THREE.replace("play_steps\n", line + "\nplay_steps\n"), "step called outside the loop: record")


class LoopAlone(StepListTree):
    REASON = "play_steps is not alone at the start of a line, once, outside a condition, loop, function or pipe"

    def test_loop_that_may_not_be_played_as_in_the_trial(self):
        for loop in ('[ "$A_BLANC" = "1" ] && play_steps', "play_steps | true", "play_steps &", 'if [ "$A_BLANC" = "1" ]; then\n  play_steps\nfi',
                     'if [ "$A_BLANC" = "1" ]; then\nplay_steps\nfi', '[ "$A_BLANC" = "1" ] &&\nplay_steps', "go() {\nplay_steps\n}\ngo",
                     "{\nplay_steps\n} | true", "(\nplay_steps\n)", "for n in 1; do\nplay_steps\ndone", "play_steps\nplay_steps", "faire play_steps",
                     'if [[ "$A_BLANC" = "1" ]] { play_steps }', "for n (1) play_steps", 'while [[ -n "" ]] { play_steps }',
                     'play_steps\necho "then play_steps"'):
            for command in (RECORD, ""):
                with self.subTest(loop=loop, command=command):
                    self.settings(dict(base.VALUES, fingerprint_command=command))
                    self.assert_refused(THREE.replace("play_steps\n", loop + "\n"), self.REASON)

    def test_loop_called_from_a_step(self):
        self.assert_refused(THREE.replace("faire echo apply", "play_steps"), self.REASON)

    def test_loop_named_in_a_comment_is_admitted(self):
        result = self.simulate(THREE.replace("faire echo apply", "faire echo apply   # run by play_steps"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_loop_after_closed_blocks_is_admitted(self):
        head = 'if true; then :; fi\nfor n in 1; do :; done\ncase "$n" in\n  a) : ;;\n  *) : ;;\nesac\nhelper() {\n  faire true\n}\n'
        result = self.simulate(THREE.replace("play_steps\n", head + "play_steps   # the single loop\n"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_command_outside_a_step_is_named(self):
        body = THREE.replace("play_steps\n", '[ "$A_BLANC" = "1" ] || faire echo real\nplay_steps\n')
        result = self.simulate(body)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        number = next(i for i, line in enumerate(base.Path(self.step(body)).read_text(encoding="utf-8").split("\n"), 1) if "faire echo real" in line)
        self.assertIn(f"\nfaire outside a step: line(s) {number}\n", result.stdout)

    def test_nothing_is_named_when_every_command_is_in_a_step(self):
        self.assertNotIn("faire outside a step", self.simulate(THREE).stdout)


class RealRun(StepListTree):
    def run_real(self, body, fakes=()):
        for name, text in (("osascript", "exit 0\n"), *fakes):
            path = self.work / "fakebin" / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("#!/bin/sh\n" + text, encoding="utf-8")
            path.chmod(0o755)
        stage = self.work / "stage"
        stage.mkdir()
        env = {"PATH": f"{self.work / 'fakebin'}{os.pathsep}{os.environ.get('PATH', '')}", "HOME": str(self.work), "LANG": "C.UTF-8",
               "ETAPE_A_BLANC": "0", "ETAPE_DIR": str(stage)}
        result = subprocess.run(["zsh", "-f", self.step(body)], env=env, cwd=stage, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        [journal] = [p for p in stage.glob("*.log") if not p.is_symlink()] or [None]
        return result, stage, journal.read_text(encoding="utf-8") if journal else ""

    def test_steps_are_played_in_order_and_a_failure_stops_the_list(self):
        body = ('STEPS=(one two three)\none() {\n  faire touch one\n}\ntwo() {\n  faire sh -c "exit 6"\n}\n'
                "three() {\n  faire touch three\n}\nplay_steps\nsortir 0")
        result, stage, _ = self.run_real(body)
        self.assertEqual(result.returncode, 6, result.stdout + result.stderr)
        self.assertEqual(played(result.stdout), ["one", "two"])
        self.assertTrue((stage / "one").exists())
        self.assertFalse((stage / "three").exists())

    def test_end_line_of_a_leaving_step_follows_its_output(self):
        body = 'STEPS=(one)\none() {\n  echo "output of the step"\n  sortir 0\n}\nplay_steps'
        result, _, journal = self.run_real(body, fakes=(("tee", 'sleep 1\nexec /usr/bin/tee "$@"\n'),))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertLess(journal.index("output of the step"), journal.index("étape one : fin"), journal)

    def test_journal_lost_by_a_leaving_step_gives_code_9(self):
        for damage in ('rm "$JOURNAL"', ': > "$JOURNAL"', 'chmod 400 "$JOURNAL"'):
            with self.subTest(damage=damage):
                body = f"STEPS=(one)\none() {{\n  sleep 0.3\n  {damage}\n  sortir 0\n}}\nplay_steps"
                result, stage, _ = self.run_real(body)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, 9, output)
                self.assertNotIn("(OK)", output)
                for path in stage.iterdir():
                    path.unlink()
                stage.rmdir()


class Order(unittest.TestCase):
    def test_two_steps_played_the_other_way_round_are_red(self):
        output = "étape b : début 10:00:00\nétape a : début 10:00:01\n"
        self.assertEqual(tool.steps_verdict(["a", "b"], output, 0), (None, "simulation : rouge (étapes jouées : b, a ; liste : a, b)"))


class OneLineFunction(unittest.TestCase):
    def test_command_of_a_function_written_on_one_line_is_checked(self):
        for body in ("a() { rm x; }", "a () { rm x; }", "function a { rm x; }", "function a() { rm x; }", "function a () { rm x }",
                     "a() rm x", "a () rm x", "() { rm x; }", "function { rm x; }", "echo a() { rm x; }", "true; a() { rm x; }", "rm x ( )(N) echo y"):
            with self.subTest(body=body):
                refused = tool.verifier_corps([body])
                self.assertIsNotNone(refused)
                self.assertEqual((refused[0], refused[2]), ("commande", "rm"))

    def test_redirection_of_a_one_line_function_is_checked(self):
        self.assertEqual(tool.verifier_corps(["a() { echo x > /tmp/x; }"]), ("redirection", 1, "/tmp/x"))

    def test_harmless_one_line_functions_are_admitted(self):
        for body in ("a() { faire rm x; }", "a () { faire rm x; }", "function a { echo x; }", "function a {", "a () {", "local x=()", 'echo "()"'):
            with self.subTest(body=body):
                self.assertIsNone(tool.verifier_corps([body]))

    def test_trial_refuses_before_running_it(self):
        self.assertIsNotNone(tool.verifier_corps(['a() { touch "$HOME/witness"; }', "a"]))


if __name__ == "__main__":
    unittest.main()
