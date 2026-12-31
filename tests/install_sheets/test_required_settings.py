"""The settings a project requires: `limits.required_settings` of tools/install_sheets.py, on an invented project.

    python3 -I -m unittest discover -s tests/install_sheets -q
"""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_install_sheets as base  # noqa: E402
import test_optional_settings as optional  # noqa: E402

LIST = "limits.required_settings"
ALL_NAMES = tuple(f"{section}.{key}" for section, key in base.OPTIONAL_NAMES)
LIST_NAMES = tuple(f"{section}.{key}" for section, key in base.LIST_SETTINGS)
AUDIT = "documents.audit_checks"
AUDIT_FILE = base.OPTIONAL["documents"]["audit_checks"]


def missing(name):
    line = f"workshop.json: setting {name} is missing or empty, and {LIST} requires it"
    if name == "limits.protective_suites":
        line += ': write the names of your own suites, such as ["access_guard", "export_guard"]'
    return line


def no_file(name, path):
    return f"setting {name}: file missing, a link or outside the project: {path}"


class RequiredCase(optional.OptionalCase):
    def require(self, names):
        """`names` as the list of required settings; written."""
        self.settings.setdefault("limits", {})["required_settings"] = names
        self.write_settings()

    def leave_out(self, name):
        section, key = name.split(".")
        del self.settings[section][key]

    def put(self, name, value):
        section, key = name.split(".")
        self.settings.setdefault(section, {})[key] = value

    def assert_refused_with(self, lines, *action):
        """Code 78, exactly these lines, nothing written. Without an action: `--into` a new folder."""
        out = Path(tempfile.mkdtemp(dir=self.tmp)) / "rendered"
        before = base.snapshot(self.project)
        result = self.run_tool(*(action or ("--into", str(out))))
        self.assertEqual(result.returncode, 78, result.stdout + result.stderr)
        self.assertEqual(sorted(result.stderr.splitlines()), sorted(lines), result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertFalse(out.exists())
        self.assertEqual(base.snapshot(self.project), before)

    def files_rendered(self):
        """{path under the output folder: bytes} of a render into a new folder."""
        out = Path(tempfile.mkdtemp(dir=self.tmp)) / "rendered"
        result = self.run_tool("--into", str(out))
        self.assertEqual((result.returncode, result.stdout + result.stderr), (0, ""))
        return {path.relative_to(out).as_posix(): path.read_bytes() for path in out.rglob("*") if path.is_file()}


class RequiredAndNotFilled(RequiredCase):
    def test_each_optional_setting_required_and_left_out_is_refused_and_named(self):
        self.fill_every_optional_setting()
        filled = copy.deepcopy(self.settings)
        for name in ALL_NAMES:
            with self.subTest(setting=name):
                self.settings = copy.deepcopy(filled)
                self.leave_out(name)
                self.require([name])
                self.assert_refused_with([missing(name)])

    def test_each_list_setting_required_and_empty_is_refused_and_named(self):
        self.fill_every_optional_setting()
        filled = copy.deepcopy(self.settings)
        for name in LIST_NAMES:
            with self.subTest(setting=name):
                self.settings = copy.deepcopy(filled)
                self.put(name, [])
                self.require([name])
                self.assert_refused_with([missing(name)])

    def test_a_required_setting_whose_section_is_absent_is_refused_and_named(self):
        self.require(["tools.tracker"])
        self.assertNotIn("tools", self.settings)
        self.assert_refused_with([missing("tools.tracker")])

    def test_a_required_setting_whose_file_is_absent_gives_the_file_line_alone(self):
        for name in (AUDIT, "tools.tracker"):
            with self.subTest(setting=name):
                self.settings = copy.deepcopy(base.SETTINGS)
                section, key = name.split(".")
                self.put(name, base.OPTIONAL[section][key])
                self.require([name])
                self.assert_refused_with([no_file(name, base.OPTIONAL[section][key])])

    def test_a_required_value_already_refused_is_not_also_reported_missing(self):
        for case, value, line in (
            ("empty text", "", f"workshop.json: setting {AUDIT} refused (value of a form not admitted)"),
            ("number", 3, f"workshop.json: setting {AUDIT} has an unexpected type"),
        ):
            with self.subTest(case=case):
                self.settings = copy.deepcopy(base.SETTINGS)
                self.put(AUDIT, value)
                self.require([AUDIT])
                self.assert_refused_with([line])

    def test_two_required_settings_missing_and_another_fault_are_said_at_once(self):
        self.put("tools.doctor", "tools/zz_absent.py")
        self.require([AUDIT, "limits.closed_paths"])
        self.assert_refused_with(
            [missing(AUDIT), missing("limits.closed_paths"), no_file("tools.doctor", "tools/zz_absent.py")])


class CheckAndUnset(RequiredCase):
    def installed(self):
        """A project with every setting filled and required, its sheets copied in; `--check` passes."""
        self.fill_every_optional_setting()
        self.require(list(ALL_NAMES))
        out = self.tmp / "installed"
        result = self.run_tool("--into", str(out))
        self.assertEqual((result.returncode, result.stdout + result.stderr), (0, ""))
        base.shutil.copytree(out, self.project, dirs_exist_ok=True)
        result = self.run_tool("--check")
        self.assertEqual((result.returncode, result.stdout + result.stderr), (0, ""))

    def test_check_and_unset_refuse_a_required_setting_emptied_or_removed_after_the_install(self):
        self.installed()
        filled = copy.deepcopy(self.settings)
        for action in ("--check", "--unset"):
            with self.subTest(action=action, case="list setting emptied"):
                self.settings = copy.deepcopy(filled)
                self.put("limits.closed_paths", [])
                self.write_settings()
                self.assert_refused_with([missing("limits.closed_paths")], action)
            with self.subTest(action=action, case="document left out"):
                self.settings = copy.deepcopy(filled)
                self.leave_out(AUDIT)
                self.write_settings()
                self.assert_refused_with([missing(AUDIT)], action)

    def test_check_and_unset_refuse_a_required_file_removed_after_the_install(self):
        self.installed()
        (self.project / AUDIT_FILE).unlink()
        for action in ("--check", "--unset"):
            with self.subTest(action=action):
                self.assert_refused_with([no_file(AUDIT, AUDIT_FILE)], action)

    def test_check_and_unset_refuse_an_emptied_list_of_required_settings(self):
        self.installed()
        self.require([])
        for action in ("--check", "--unset"):
            with self.subTest(action=action):
                self.assert_refused_with([f"workshop.json: setting {LIST} is empty"], action)

    def test_unset_never_lists_the_list_of_required_settings(self):
        self.put("limits.masking_threshold", ["7"])
        self.require(["limits.masking_threshold"])
        result = self.run_tool("--unset")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(len(result.stdout.splitlines()), len(ALL_NAMES) - 1, result.stdout)
        self.assertNotIn("required_settings", result.stdout)


class FormOfTheList(RequiredCase):
    def test_a_wrong_list_of_required_settings_is_refused(self):
        not_optional = f"workshop.json: {LIST}: not an optional setting: "
        wrong_type = f"workshop.json: setting {LIST} has an unexpected type"
        cases = [
            ("empty", [], [f"workshop.json: setting {LIST} is empty"]),
            ("a text", AUDIT, [wrong_type]),
            ("a number in it", [3], [wrong_type]),
            ("unknown name", ["documents.audit_check"], [not_optional + "documents.audit_check"]),
            ("mandatory setting", ["process.rules"], [not_optional + "process.rules"]),
            ("itself", [LIST], [not_optional + LIST]),
        ]
        for case, value, lines in cases:
            with self.subTest(case=case):
                self.settings = copy.deepcopy(base.SETTINGS)
                self.require(value)
                self.assert_refused_with(lines)

    def test_a_misspelt_list_of_required_settings_is_refused(self):
        self.put("limits.required_setting", [AUDIT])
        self.write_settings()
        self.assert_refused_with(["workshop.json: unknown setting limits.required_setting"])


class NothingMoreThanBefore(RequiredCase):
    def test_with_every_required_setting_filled_the_render_is_the_one_made_without_the_list(self):
        self.fill_every_optional_setting()
        without = self.files_rendered()
        self.assertTrue(without)
        self.require(list(ALL_NAMES))
        self.assertEqual(self.files_rendered(), without)

    def test_without_the_list_an_empty_project_installs_and_its_sheets_name_what_is_missing(self):
        files = self.files_rendered()
        everything = b"".join(files.values()).decode("utf-8")
        self.assertIn("NOT-SET-audit_checks", everything)
        self.assertIn(base.none_named("limits", "closed_paths"), everything)


if __name__ == "__main__":
    unittest.main()
