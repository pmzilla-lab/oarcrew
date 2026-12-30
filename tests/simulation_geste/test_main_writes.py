"""A gesture that writes main takes the finish lock first and pushes a named commit. Pure functions and the tool on a temporary tree; invented values.

    python3 -I -B -m unittest discover -s tests/simulation_geste -p test_main_writes.py -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import simulation_geste  # noqa: E402
import test_step_settings as settings_tests  # noqa: E402

TOOL_PATH = "tools/finish_lock.sh"
SHA = settings_tests.SHA
SOURCE = """faire emulate sh -c '. "$PIN/tools/finish_lock.sh"' || sortir 97"""
ACQUIRE = 'faire finish_lock_acquire "$REPO/.git" gesture || sortir 95'
LOCK = [SOURCE, ACQUIRE, "avant_fin() { faire finish_lock_release; }"]
PUSH = 'faire git -C "$REPO" push origin "${TIP}:refs/heads/main" || sortir 94'
GOOD = ['BR="feat/example"', f'TIP="{SHA}"', 'REPO="$ETAPE_DIR/repo"', *LOCK, PUSH]


def check(lines, lock_tool=TOOL_PATH):
    found = simulation_geste.check_main_writes(lines, 1, lock_tool)
    return found and found[0]


class Writes(unittest.TestCase):
    def test_documented_form_is_admitted(self):
        self.assertIsNone(check(GOOD))
        self.assertIsNone(check([*LOCK, f"faire git push origin {SHA}:main"]))
        self.assertIsNone(check([*LOCK, "faire git merge --ff-only topic"]))

    def test_write_without_the_lock_is_refused(self):
        push = f"faire git push origin {SHA}:main"
        for lines in ([push], ["faire git merge topic"], ["faire git -C x pull"], [ACQUIRE, push], [SOURCE, push],
                      [push, *LOCK], [SOURCE, 'faire finish_lock_acquire "$REPO/.git" gesture', push],
                      [SOURCE, 'faire finish_lock_acquire "$REPO/.git" gesture || sortir 0', push],
                      [SOURCE, 'faire finish_lock_acquire "$REPO/.git" gesture # || sortir 1', push],
                      ["if false; then", SOURCE, ACQUIRE, "fi", push],
                      [*LOCK, "faire finish_lock_release", push],
                      ["faire emulate sh -c '. /x/other.sh'", ACQUIRE, push],
                      [f"faire sh -c 'git push origin {SHA}:main'"], [f"x=$(faire git push origin {SHA}:main)"]):
            with self.subTest(lines=lines):
                self.assertEqual(check(lines), "lock")

    def test_push_without_a_named_commit_is_refused(self):
        for push in ("faire git push", "faire git push origin", "faire git push origin main", "faire git push origin HEAD:main",
                     "faire git push origin topic:main", "faire git push --all origin", 'faire git push origin "$BRANCH"',
                     'faire git push origin "${TIP}:main"'):
            with self.subTest(push=push):
                self.assertEqual(check([*LOCK, push]), "commit")
        for before in (["TIP=$(git rev-parse HEAD)"], [f'TIP="{SHA}"', "TIP=$(git rev-parse HEAD)"], [f'TIP="{SHA}"', "printf -v TIP x"]):
            with self.subTest(before=before):
                self.assertEqual(check([*before, *LOCK, PUSH]), "commit")

    def test_other_git_commands_need_no_lock(self):
        for line in ("faire git push origin topic", f"faire git push origin {SHA}:refs/heads/topic", "faire git push origin --tags",
                     "faire git fetch origin", "faire git merge --abort", "git merge-base a b", "# faire git push origin main"):
            with self.subTest(line=line):
                self.assertIsNone(check([line], None))

    def test_setting_and_literal_subcommand_are_required(self):
        self.assertEqual(check(GOOD, None), "setting")
        self.assertEqual(check(['wrapper() { faire git -C x "$@"; }']), "subcommand")


class StepList(unittest.TestCase):
    """The loop of the block, `play_steps`, writes main and releases the lock as the steps of the list do."""
    PUBLISH = f"push() {{ faire git push origin {SHA}:main; }}"
    UNLOCK = "release() { avant_fin; }"

    def body(self, steps, *lines):
        return [f"STEPS=({steps})", *lines, "play_steps"]

    def test_step_pushing_a_named_commit_under_the_lock_is_admitted(self):
        self.assertIsNone(check(self.body("push", *LOCK, self.PUBLISH)))
        self.assertIsNone(check(self.body("push release", *LOCK, self.PUBLISH, self.UNLOCK)))

    def test_lock_released_before_the_loop_is_refused(self):
        self.assertEqual(check(self.body("push", *LOCK, self.PUBLISH, "faire finish_lock_release")), "lock")

    def test_step_releasing_before_a_writing_step_is_refused(self):
        self.assertEqual(check(self.body("release push", *LOCK, self.PUBLISH, self.UNLOCK)), "lock")

    def test_loop_without_the_lock_is_refused(self):
        # The lock is taken after the loop and the step is defined under it: only the loop, line 2, writes without the lock.
        lines = ["STEPS=(push)", "play_steps", *LOCK, self.PUBLISH]
        self.assertEqual(simulation_geste.check_main_writes(lines, 1, TOOL_PATH), ("lock", 2))


class Bypasses(unittest.TestCase):
    PUSH_MAIN = "git push origin main"

    def test_grouped_options_of_an_interpreter_are_read(self):
        for shell in ("bash -lc", "sh -ec", "sh -euc", "zsh -fc"):
            with self.subTest(shell=shell):
                self.assertEqual(check([f"faire {shell} '{self.PUSH_MAIN}'"]), "lock")

    def test_body_function_relaying_its_arguments_is_read(self):
        define = 'act() { faire "$@"; }'
        for call in (f"act {self.PUSH_MAIN}", f"if true; then act {self.PUSH_MAIN}; fi"):
            with self.subTest(call=call):
                self.assertEqual(check([define, call]), "lock")
        self.assertIsNone(check([define, "act git fetch origin"], None))

    def test_release_is_read_wherever_it_happens(self):
        release = "faire finish_lock_release"
        for lines in ([*LOCK, "avant_fin", PUSH], [*LOCK, "faire avant_fin", PUSH], [SOURCE, ACQUIRE, "avant_fin() { faire finish_lock_release; }; avant_fin", PUSH],
                      [*LOCK, f"{release}; {PUSH}"], [*LOCK, f"avant_fin && {PUSH}"]):
            with self.subTest(lines=lines):
                self.assertEqual(check([f'TIP="{SHA}"', *lines]), "lock")
        for definition in (["avant_fin() {", f"  {release}", "}"], ["avant_fin()", "{", f"  {release}", "}"], ["function avant_fin {", f"  {release}", "}"],
                           [f"avant_fin () {{ {release}; }}"], [f"avant_fin() {release}"]):
            with self.subTest(definition=definition):
                self.assertIsNone(check([f'TIP="{SHA}"', SOURCE, ACQUIRE, *definition, PUSH]))
                self.assertEqual(check([f'TIP="{SHA}"', SOURCE, ACQUIRE, *definition, release, PUSH]), "lock")
        self.assertIsNone(check([f'TIP="{SHA}"', *LOCK, f"{PUSH} && {release}"]))


class Destinations(unittest.TestCase):
    PUSHES = ('faire git push origin "${TIP}:refs/heads/${BR}"', 'faire git push origin "${TIP}:$BR"')

    def test_variable_set_once_to_a_literal_is_resolved(self):
        for push in (*self.PUSHES, 'faire git push origin "$BR"'):
            with self.subTest(push=push):
                self.assertIsNone(check(['BR="feat/x"', f'TIP="{SHA}"', push], None))
                self.assertEqual(check(['BR="main"', f'TIP="{SHA}"', push]), "lock")

    def test_unresolved_destination_needs_the_lock_and_keeps_the_source(self):
        for before in (["BR=$(git rev-parse --abbrev-ref HEAD)"], ['BR="feat/x"', 'BR="main"'], ['BR="main" # note'], ['BR="feat/x"', ': ${BR::=main}'], []):
            with self.subTest(before=before):
                lines = [*before, f'TIP="{SHA}"']
                self.assertEqual(check([*lines, self.PUSHES[0]]), "lock")
                self.assertIsNone(check([*lines, *LOCK, self.PUSHES[0]]))
        self.assertEqual(check(["BR=$(date)", *LOCK, 'faire git push origin "$BR"']), "commit")

    def test_fetch_into_main_needs_the_lock(self):
        for line in ("faire git fetch origin main:main", "faire git fetch origin +refs/heads/main:refs/heads/main", "faire git fetch origin 'refs/heads/*:refs/heads/*'"):
            with self.subTest(line=line):
                self.assertEqual(check([line]), "lock")
                self.assertIsNone(check([*LOCK, line]))
        for line in ("faire git fetch origin main", "faire git fetch origin 'refs/heads/*:refs/remotes/origin/*'", "faire git fetch origin topic:topic"):
            with self.subTest(line=line):
                self.assertIsNone(check([line], None))

    def test_colon_inside_an_expansion_does_not_cut_a_push_destination(self):
        for push in ('faire git push origin "${BR:-main}"', 'faire git push origin "${TIP}:refs/heads/${BR:-main}"',
                     'faire git push origin "${TIP}:${BR:-${OTHER:-main}}"', 'faire git push origin "${TIP}:refs/heads/$(echo a:b)"',
                     'faire git push origin "${TIP}:refs/heads/`echo a:b`"'):
            with self.subTest(push=push):
                self.assertEqual(check([f'TIP="{SHA}"', push]), "lock")

    def test_colon_inside_an_expansion_does_not_cut_a_fetch_destination(self):
        for line in ('faire git fetch origin "${BR:-main}"', 'faire git fetch origin "main:${BR:-main}"',
                     'faire git fetch origin "main:refs/heads/$(echo a:b)"'):
            with self.subTest(line=line):
                self.assertEqual(check([line]), "lock")
                self.assertIsNone(check([*LOCK, line]))

    def test_ansi_quoted_inline_script_is_read(self):
        for line in ("faire bash -c $'git push origin main'", "faire sh -c $'true\\ngit push origin main'"):
            with self.subTest(line=line):
                self.assertEqual(check([line]), "lock")

    def test_releasing_function_defined_before_the_lock_counts_when_called(self):
        for definition, call in (("close() { faire finish_lock_release; }", "close"), ("function close { faire finish_lock_release; }", "faire close"),
                                 ("close() { avant_fin; }", "close")):
            with self.subTest(definition=definition, call=call):
                lines = [f'TIP="{SHA}"', definition, *LOCK]
                self.assertIsNone(check([*lines, PUSH]))
                self.assertEqual(check([*lines, call, PUSH]), "lock")

    def test_push_after_the_release_inside_the_exit_function_is_refused(self):
        release = "faire finish_lock_release"
        for definition in ([f"avant_fin() {{ {release}; {PUSH}; }}"], ["avant_fin() {", f"  {release}", f"  {PUSH}", "}"]):
            with self.subTest(definition=definition):
                self.assertEqual(check([f'TIP="{SHA}"', SOURCE, ACQUIRE, *definition]), "lock")

    def test_git_as_the_argument_of_a_file_command_is_not_a_call(self):
        self.assertIsNone(check(['faire cp "$X/git" "$Y"', 'faire ls /usr/bin/git /tmp'], None))
        for line in ("faire env A=1 git push origin main", "faire command git push origin main", "faire xargs git push origin main"):
            with self.subTest(line=line):
                self.assertEqual(check([line]), "lock")

    def test_non_literal_argument_needs_the_lock(self):
        for before, line in (('REF="main:main"', 'faire git fetch origin "$REF"'), ("REF=$(date)", 'faire git fetch origin "$REF"'),
                             ("", 'faire git fetch "$REMOTE" topic'), ("", 'faire git push "$REMOTE" topic'),
                             ("", f'faire git push origin "${{SOURCE}}:refs/heads/topic"'), ("", "faire git merge --abort $REF"),
                             ("", f"faire git push origin {SHA}:{{main,topic}}")):
            with self.subTest(before=before, line=line):
                self.assertIn(check([before, line]), ("lock",))
        self.assertIsNone(check([*LOCK, 'REF="main:main"', 'faire git fetch origin "$REF"']))
        self.assertEqual(check([*LOCK, "faire git push origin {main,topic}"]), "commit")

    def test_escaped_text_of_an_inline_script_is_read(self):
        repo = r'\"$REPO\"'
        for shell in ("sh -c", "bash -c"):
            for push, locked in ((f"git -C {repo} push origin main", "commit"), (f"git -C {repo} push origin main | tee log", "commit"),
                                 (f"git -C {repo} push origin {SHA}:main", None), (r'git -C \"my dir\" push origin main', "commit"),
                                 (r"git -C \$REPO push origin main", "commit")):
                line = f'faire {shell} "{push}"'
                with self.subTest(line=line):
                    self.assertEqual(check([line]), "lock")
                    self.assertEqual(check([*LOCK, line]), locked)

    def assert_refused_after_the_commit(self, script):
        line = "faire sh -c " + script
        self.assertEqual(check([line]), "lock")
        self.assertEqual(check([*LOCK, line]), "commit")

    def test_apostrophe_escaped_between_two_single_quoted_pieces(self):
        self.assert_refused_after_the_commit(r"""'git commit -m '\''note'\'' && git push origin main'""")

    def test_apostrophe_double_quoted_between_two_single_quoted_pieces(self):
        self.assert_refused_after_the_commit(""" 'git commit -m "it'"'"'s" && git push origin main' """.strip())

    def test_option_held_in_a_variable_is_not_a_reference_name(self):
        lines = ['OPT="--all"', 'faire git push "$OPT" origin']
        self.assertEqual(check(lines), "lock")
        self.assertIsNone(check([*LOCK, *lines]))

    def test_function_writing_main_is_called_only_under_the_lock(self):
        release = "faire finish_lock_release"
        publish = f"publish() {{ faire git push origin {SHA}:main; }}"
        self.assertIsNone(check([*LOCK, publish, "publish", release]))
        for lines in ([publish, release, "publish"], [publish, release, "faire publish"], [publish, release, "x=$(publish)"],
                      [publish, release, "eval 'publish'"], [publish, "relay() { publish; }", release, "relay"],
                      [publish, f"avant_fin() {{ {release}; publish; }}"], [publish, "avant_fin() { publish; }", release],
                      [f"avant_fin() {{ faire git push origin {SHA}:main; }}", release]):
            with self.subTest(lines=lines):
                self.assertEqual(check([SOURCE, ACQUIRE, *lines]), "lock")


class Tool(settings_tests.SettingsTree):
    def run_body(self, lines, lock_tool=TOOL_PATH):
        values = dict(settings_tests.VALUES)
        if lock_tool:
            values["lock_tool"] = lock_tool
        self.settings(values)
        return self.run_tool(self.step("\n".join([*lines, "sortir 0"])))

    def test_documented_form_runs_dry(self):
        result = self.run_body(GOOD)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("finish_lock_acquire", result.stdout)

    def test_refusals(self):
        for lines, lock_tool, code, message in (
                (["faire git merge topic"], TOOL_PATH, 3, "simulation: write to main without a lock, line "),
                ([*LOCK, "faire git push origin main"], TOOL_PATH, 3, "simulation: push without a named commit, line "),
                (GOOD, None, 2, "simulation: setting absent or unreadable: lock_tool")):
            with self.subTest(message=message):
                result = self.run_body(lines, lock_tool)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertTrue(result.stdout.startswith(message), result.stdout)

    def test_wrong_lock_tool_is_refused(self):
        for value in ("/abs/lock.sh", "../lock.sh", "", 1):
            with self.subTest(value=value):
                self.settings({**settings_tests.VALUES, "lock_tool": value})
                self.assert_setting_refused("lock_tool")


if __name__ == "__main__":
    unittest.main()
