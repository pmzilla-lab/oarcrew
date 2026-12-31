"""The settings of the user's language and rhythm (R-1188): a wrong value or an unknown key is refused, on invented settings.

    python3 -I -m unittest discover -s tests/install_sheets -p 'test_user_settings.py' -q
"""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_install_sheets as base  # noqa: E402

RIGHT = {
    "user": {"language": "fr"},
    "rhythm": {"slot_end": "12:00", "last_push": "18:30", "quiet_hours": "22:00-07:00", "heavy_computations": 2},
}
WRONG = {
    "user": {"language": ""},
    "rhythm": {"last_push": "25:00", "quiet_hours": "22:00", "heavy_computations": 0},
}
WRONG_KEYS = ("user.language", "rhythm.last_push", "rhythm.quiet_hours", "rhythm.heavy_computations")


class UserSettings(unittest.TestCase):
    setUp = base.InstallSheets.setUp
    write = base.InstallSheets.write
    write_settings = base.InstallSheets.write_settings
    run_tool = base.InstallSheets.run_tool

    def with_settings(self, sections):
        self.settings = copy.deepcopy(base.SETTINGS)
        self.settings.update(copy.deepcopy(sections))
        self.write_settings()

    def refused_in_every_mode(self, sections):
        """{mode: lines of the refusal}: code 78 and nothing written in `--into`, `--check` and `--unset`."""
        self.with_settings(sections)
        out = Path(tempfile.mkdtemp(dir=self.tmp)) / "rendered"
        lines = {}
        for arguments in (("--into", str(out)), ("--check",), ("--unset",)):
            with self.subTest(mode=arguments[0]):
                before = base.snapshot(self.tmp)
                result = self.run_tool(*arguments)
                self.assertEqual(result.returncode, 78, result.stdout + result.stderr)
                self.assertEqual(base.snapshot(self.tmp), before)
                lines[arguments[0]] = (result.stdout + result.stderr).splitlines()
        return lines

    def assert_one_line_per_key(self, sections, keys):
        for mode, lines in self.refused_in_every_mode(sections).items():
            with self.subTest(mode=mode):
                self.assertEqual(len(lines), len(keys), lines)
                for key in keys:
                    self.assertEqual(len([line for line in lines if key in line]), 1, f"{key}: {lines}")

    def test_four_wrong_values_give_four_lines_that_name_the_keys(self):
        self.assert_one_line_per_key(WRONG, WRONG_KEYS)

    def test_a_value_of_another_form_or_type_is_refused(self):
        cases = (
            ("rhythm", "slot_end", "noonish"), ("rhythm", "slot_end", 12), ("rhythm", "last_push", "18:60"),
            ("rhythm", "quiet_hours", "22:00-24:00"), ("rhythm", "heavy_computations", "2"),
            ("rhythm", "heavy_computations", True), ("user", "language", 3),
        )
        for section, key, value in cases:
            with self.subTest(key=key, value=value):
                self.assert_one_line_per_key({section: {key: value}}, (f"{section}.{key}",))

    def test_an_unknown_key_is_refused_and_named(self):
        for section, key in (("rhythm", "last_psuh"), ("user", "langage")):
            with self.subTest(key=key):
                self.assert_one_line_per_key({section: {key: "18:00"}}, (f"{section}.{key}",))

    def test_right_values_are_accepted_and_unset_never_lists_them(self):
        without = self.run_tool("--unset")
        self.assertEqual(without.returncode, 0, without.stdout + without.stderr)
        self.assertNotRegex(without.stdout, r"\b(?:user|rhythm)\.")
        self.with_settings(RIGHT)
        filled = self.run_tool("--unset")
        self.assertEqual(filled.returncode, 0, filled.stdout + filled.stderr)
        self.assertEqual(filled.stdout, without.stdout)
        result = self.run_tool("--into", str(self.out))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
