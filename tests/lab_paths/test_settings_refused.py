"""A missing or wrong settings file stops the two modules: code 78, one line, no folder, in Python, bash and zsh."""
import os
import unittest

from lab_case import LabCase, SETTINGS, SHELLS, folder, inserted, install, load, local, replaced, settings_text

MISSING = "lab paths: lab_paths.tsv missing"


def unreadable(line):
    return f"lab paths: lab_paths.tsv unreadable, line {line}"


class Refusals(LabCase):
    def setUp(self):
        super().setUp()
        self.root = self.lab.main
        self.settings = self.root / "tools" / "hooks" / "lab_paths.tsv"

    def assert_refused(self, message, **extra):
        results = {"python": self.lab.python(self.root, **extra)}
        results.update({shell: self.lab.shell(shell, self.root, **extra) for shell in SHELLS})
        for language, result in results.items():
            with self.subTest(language=language, message=message):
                self.assertEqual((result.returncode, result.stdout, result.stderr.splitlines()), (78, "", [message]))

    def assert_line_refused(self, lines, number):
        install(self.root, settings_text(lines))
        self.assert_refused(unreadable(number))

    def test_reference_settings_are_accepted(self):
        for result in [self.lab.python(self.root), *(self.lab.shell(s, self.root) for s in SHELLS)]:
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_settings_file_missing(self):
        self.settings.unlink()
        self.assert_refused(MISSING)

    def test_missing_file_worktrees_function_only(self):
        self.settings.unlink()
        for shell in SHELLS:
            with self.subTest(shell):
                result = self.lab.shell(shell, self.root, f'lab_paths_worktrees_folder "{self.root}"')
                self.assertEqual((result.returncode, result.stdout, result.stderr.splitlines()), (78, "", [MISSING]))

    def test_missing_file_every_shell_entry(self):
        self.settings.unlink()
        for shell in SHELLS:
            for call in ("lab_paths_init", "lab_paths_local_file price_list", "lab_paths_print"):
                with self.subTest(shell=shell, call=call):
                    result = self.lab.shell(shell, self.root, call + '; code=$?; set | grep "^LAB_"; exit $code')
                    self.assertEqual((result.returncode, result.stdout, result.stderr.splitlines()), (78, "", [MISSING]))

    def test_missing_file_python_functions_stop_with_system_exit(self):
        self.settings.unlink()
        module = load(self.root)
        calls = {
            "resolve": lambda: module.resolve({"BIKE_WORKSPACE": str(self.root)}, self.root / "tools" / "lab_paths.py"),
            "local_file": lambda: module.local_file("price_list", self.root),
            "context_folder": lambda: module.context_folder(self.root, {}),
            "worktrees_folder": lambda: module.worktrees_folder(self.root, {}),
            "pinned_tree": lambda: module.pinned_tree(self.root, {}),
        }
        for name, call in calls.items():
            with self.subTest(name):
                with self.assertRaises(SystemExit) as raised:
                    call()
                self.assertEqual(raised.exception.code, 78)

    def test_french_messages(self):
        for expected, prepare in (("chemins du lab : lab_paths.tsv absent", self.settings.unlink),
                                  ("chemins du lab : lab_paths.tsv illisible, ligne 4",
                                   lambda: install(self.root, settings_text(replaced(4, "folders"))))):
            prepare()
            result = self.lab.python(self.root, "--lang", "fr")
            self.assertEqual((result.returncode, result.stdout, result.stderr.splitlines()), (78, "", [expected]))

    def test_empty_field(self):
        self.assert_line_refused(replaced(4, "folder\trun\t\trun"), 4)

    def test_wrong_number_of_fields(self):
        for line in ("folder\trun\tBIKE_RUN", folder("run", "BIKE_RUN", "run") + "\textra",
                     local("price_list", "private/prices.txt") + "\textra"):
            with self.subTest(line):
                self.assert_line_refused(replaced(5, line), 5)

    def test_unknown_kind(self):
        self.assert_line_refused(replaced(6, "folders\tcontext\tBIKE_CONTEXT\tcontext"), 6)

    def test_carriage_return(self):
        self.assert_line_refused(replaced(2, SETTINGS[1] + "\r"), 2)

    def test_name_of_a_variable_refused(self):
        for value in ("2BIKES", "bike_run", "BIKE;ls"):
            with self.subTest(value):
                self.assert_line_refused(replaced(7, folder("worktrees", value, "worktrees")), 7)

    def test_value_of_a_variable_name_is_not_executed(self):
        marker = self.lab.tmp / "executed"
        for value in (f"BIKE;touch {marker}", f"BIKE_$(touch {marker})", f"A[$(touch {marker})]"):
            with self.subTest(value):
                self.assert_line_refused(replaced(7, folder("worktrees", value, "worktrees")), 7)
                self.assertFalse(marker.exists())

    def test_unknown_folder(self):
        self.assert_line_refused(inserted(8, folder("archive", "BIKE_ARCHIVE", "archive")), 8)

    def test_dash_where_a_value_is_required(self):
        cases = {
            "name": folder("-", "BIKE_RUN", "run"),
            "variable of a folder": folder("run", "-", "run"),
            "default of run": folder("run", "BIKE_RUN", "-"),
            "place of a local file": local("price_list", "-"),
        }
        for name, line in cases.items():
            with self.subTest(name):
                self.assert_line_refused(replaced(5, line), 5)

    def test_tab_at_the_start_or_the_end(self):
        for line in ("\t" + SETTINGS[4], SETTINGS[4] + "\t"):
            with self.subTest(repr(line)):
                self.assert_line_refused(replaced(5, line), 5)

    def test_wrong_list_of_variables(self):
        for value in ("BIKE_A,,BIKE_B", "BIKE_A,", ",BIKE_A", "BIKE_A, BIKE_B", "BIKE_A,-"):
            with self.subTest(value):
                self.assert_line_refused(replaced(9, local("price_list", "private/prices.txt", value)), 9)

    def test_several_wrong_lines_and_a_missing_folder(self):
        lines = replaced(6, "folders")
        lines[8] = "files"
        lines[1] = "# the folder data is not declared"
        self.assert_line_refused(lines, 6)

    def test_folder_not_declared(self):
        self.assert_line_refused(replaced(2, "# the folder data is not declared"), 0)

    def test_settings_file_that_cannot_be_read(self):
        os.chmod(self.settings, 0)
        self.addCleanup(os.chmod, self.settings, 0o644)
        self.assert_refused(unreadable(0))

    def test_character_refused_under_both_locales(self):
        for name, byte in (("accent", "é".encode("utf-8")), ("null byte", bytes([0]))):
            text = settings_text(replaced(3, "# mark")).encode("ascii").replace(b"# mark", b"# mark " + byte)
            install(self.root, text)
            for locale in ("en_US.UTF-8", "C"):
                with self.subTest(name=name, locale=locale):
                    self.assert_refused(unreadable(3), LC_ALL=locale)

    def test_name_declared_twice(self):
        self.assert_line_refused(inserted(11, local("price_list", "private/other.txt")), 11)

    def test_place_that_leaves_the_content_folder(self):
        for place in ("../prices.txt", "/tmp/prices.txt"):
            with self.subTest(place):
                self.assert_line_refused(replaced(9, local("price_list", place)), 9)

    def test_default_that_leaves_its_folder(self):
        for default in ("../run", "/tmp/run"):
            with self.subTest(default):
                self.assert_line_refused(replaced(5, folder("run", "BIKE_RUN", default)), 5)

    def test_folder_declared_twice(self):
        self.assert_line_refused(inserted(8, folder("run", "BIKE_RUN", "run")), 8)


if __name__ == "__main__":
    unittest.main()
