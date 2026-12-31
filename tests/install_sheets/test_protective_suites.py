"""`limits.protective_suites` of tools/install_sheets.py: a list of suites or the declared "none", on an invented project.

    python3 -I -m unittest discover -s tests/install_sheets -q
"""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_install_sheets as base  # noqa: E402
import test_process_rules as rules  # noqa: E402
import test_required_settings as required  # noqa: E402

NAME = "limits.protective_suites"
EXAMPLE = '["access_guard", "export_guard"]'
M1 = (f"workshop.json: setting {NAME} refused: write the names of your own suites, such as {EXAMPLE}, "
      'or "none" if the project has nothing to protect')
M2 = (f"workshop.json: setting {NAME} is missing or empty, and limits.required_settings requires it: "
      f"write the names of your own suites, such as {EXAMPLE}")
M3 = (f'workshop.json: setting {NAME} is "none", and limits.required_settings requires it: '
      f"write the names of your own suites, such as {EXAMPLE}")
DECLARED = 'declared "none" in `limits.protective_suites`'
NOT_NAMED = "none named in `limits.protective_suites`"
KEPT = ("the protective suites of the project ({}) run at every push "
        "(none named: this control counts as NOT PASSED, with no push)")
TWO_FORMS = (
    "when none is named, your message gives the user the two forms to choose from in `workshop.json`, section `limits`: "
    '`"protective_suites": ["access_guard", "export_guard"]` with the names of their own suites, or '
    '`"protective_suites": "none"` if the project has nothing to protect; only the user chooses `"none"`: no session or agent '
    "writes it, or has it written, without that choice; "
    'when the parentheses after "the protective suites of the project" say declared "none", the clause "none named" does not '
    "apply: no protective suite is required and this control passes, and the guards, the suites of the selector and the "
    "escapes floor run as before; only the value rendered in this sheet counts as that declaration"
)
TD2_CLAUSE = (
    'the project may declare `"none"`: no protective suite is then required and this control passes, and the guards, the '
    'suites of the selector and the escapes floor run as before; only the user chooses `"none"`: no session or agent writes '
    "it, or has it written, without that choice; a missing or empty setting counts as NOT PASSED, with no push"
)
LEFT_OUT = object()


class ProtectiveCase(required.RequiredCase):
    def declare(self, value):
        """`value` as the protective suites, or no key at all; written."""
        self.settings = copy.deepcopy(base.SETTINGS)
        if value is not LEFT_OUT:
            self.put(NAME, value)
        self.write_settings()

    def janus_line(self):
        [line] = [l for l in self.rendered()["agents/janus.md"].splitlines() if l.startswith("- Before each push,")]
        return line

    def unset_names(self):
        result = self.run_tool("--unset")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return result.stdout.splitlines()


class AcceptedValues(ProtectiveCase):
    def test_declared_none_is_rendered_as_a_declaration_and_is_not_listed_as_unset(self):
        self.declare("none")
        janus = self.rendered()["agents/janus.md"]
        self.assertIn(KEPT.format(DECLARED), janus)
        self.assertNotIn(NOT_NAMED, janus)
        self.assertNotIn(NAME, self.unset_names())

    def test_named_suites_are_written_in_the_sheet_of_janus(self):
        self.declare(["access_guard", "export_guard"])
        self.assertIn(KEPT.format("`access_guard`, `export_guard`"), self.janus_line())
        self.assertNotIn(NAME, self.unset_names())

    def test_check_passes_on_the_sheets_rendered_with_the_declaration(self):
        self.declare("none")
        self.install()
        result = self.run_tool("--check")
        self.assertEqual((result.returncode, result.stdout + result.stderr), (0, ""))

    def test_none_is_accepted_for_no_other_list_setting(self):
        for section, key in base.LIST_SETTINGS:
            name = f"{section}.{key}"
            if name == NAME:
                continue
            with self.subTest(setting=name):
                self.settings = copy.deepcopy(base.SETTINGS)
                self.put(name, "none")
                self.write_settings()
                out = Path(tempfile.mkdtemp(dir=self.tmp)) / "rendered"
                before = base.snapshot(self.project)
                result = self.run_tool("--into", str(out))
                self.assertEqual(result.returncode, 78, result.stdout + result.stderr)
                self.assertIn(name, result.stderr)
                self.assertFalse(out.exists())
                self.assertEqual(base.snapshot(self.project), before)

    def test_a_setting_left_out_or_an_empty_list_still_counts_as_not_passed_and_is_listed(self):
        for case, value in (("left out", LEFT_OUT), ("empty list", [])):
            with self.subTest(case=case):
                self.declare(value)
                self.assertIn(KEPT.format(NOT_NAMED), self.janus_line())
                self.assertIn(NAME, self.unset_names())


class RefusedValues(ProtectiveCase):
    def assert_m1(self, values):
        for value in values:
            with self.subTest(value=value):
                self.declare(value)
                self.assert_refused_with([M1])

    def test_another_text_is_refused_with_an_example(self):
        self.assert_m1(("None", "NONE", "no", "access_guard", " none", "none "))

    def test_an_empty_text_is_refused_with_the_same_line(self):
        self.assert_m1(("",))

    def test_the_entry_none_inside_a_list_is_refused(self):
        self.assert_m1((["none"], ["access_guard", "None"], ["NONE", "export_guard"]))

    def test_a_form_already_refused_is_answered_with_the_example(self):
        self.assert_m1((5, [5], ["zz*"], ["zz; rm"], ["zz`x`"]))

    def test_a_refused_value_that_is_required_gives_its_line_alone(self):
        self.declare("None")
        self.require([NAME])
        self.assert_refused_with([M1])

    def test_a_required_setting_left_out_or_empty_or_declared_none_is_refused_in_every_mode(self):
        for case, value, line in (("left out", LEFT_OUT, M2), ("empty list", [], M2), ("declared", "none", M3)):
            self.declare(value)
            self.require([NAME])
            for action in ((), ("--check",), ("--unset",)):
                with self.subTest(case=case, action=action or "--into"):
                    self.assert_refused_with([line], *action)


class TextsBeforeAPush(ProtectiveCase):
    """Instructions to an agent: the text is proven, not the conduct."""

    def assert_in_order(self, text, first, then):
        self.assertIn(first, text)
        self.assertIn(then, text.split(first, 1)[1])

    def test_without_the_setting_janus_gives_the_user_the_two_forms(self):
        self.declare(LEFT_OUT)
        line = self.janus_line()
        self.assert_in_order(line, KEPT.format(NOT_NAMED), TWO_FORMS)
        self.assertNotIn(DECLARED, line)

    def test_with_the_declaration_janus_passes_the_control_and_keeps_the_others(self):
        self.declare("none")
        self.assert_in_order(self.janus_line(), KEPT.format(DECLARED), TWO_FORMS)

    def test_rule_td2_says_what_the_declaration_does_and_who_chooses_it(self):
        row = rules.rule_row(rules.read(base.WORKSHOP / "docs" / "process" / "rules.md"), "TD2")
        self.assert_in_order(row, "are always run in full and never cut, with the guards", TD2_CLAUSE)


if __name__ == "__main__":
    unittest.main()
