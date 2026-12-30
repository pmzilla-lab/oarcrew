"""The two Python functions that serve the controls: a refused settings file is never taken for an absent local file."""
import contextlib
import io
import unittest

from lab_case import LabCase, load


class LocalFileForControls(LabCase):
    def setUp(self):
        super().setUp()
        self.settings = self.lab.main / "tools" / "hooks" / "lab_paths.tsv"

    def calls(self, module, root, env):
        return {
            "local_file_for": lambda: module.local_file_for("price_list", root, env),
            "local_file_or_exit": lambda: module.local_file_or_exit("price_list", env, root / "tools" / "lab_paths.py"),
        }

    def assert_stops(self, name, call):
        with self.subTest(name):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                call()
            self.assertEqual(raised.exception.code, 78)

    def test_settings_missing(self):
        self.settings.unlink()
        for env in ({}, {"BIKE_PRICES": "/tmp/prices.txt"}):
            for name, call in self.calls(load(self.lab.main), self.lab.main, env).items():
                self.assert_stops(name, call)

    def test_settings_wrong(self):
        self.settings.write_text("folders\n", encoding="utf-8")
        for name, call in self.calls(load(self.lab.main), self.lab.main, {}).items():
            self.assert_stops(name, call)

    def test_outside_git(self):
        calls = self.calls(load(self.lab.copy), self.lab.copy, {})
        self.assertIsNone(calls["local_file_for"]())
        self.assert_stops("local_file_or_exit", calls["local_file_or_exit"])

    def test_variable_of_the_content_folder_on_a_missing_folder(self):
        env = {"BIKE_WORKSPACE": str(self.lab.tmp / "no-such-folder")}
        for name, call in self.calls(load(self.lab.main), self.lab.main, env).items():
            self.assert_stops(name, call)

    def test_variable_of_the_file_outside_git(self):
        wanted = self.lab.tmp / "prices.txt"
        for name, call in self.calls(load(self.lab.copy), self.lab.copy, {"BIKE_PRICES": str(wanted)}).items():
            with self.subTest(name):
                self.assertEqual(call(), wanted)

    def test_content_folder_found(self):
        for name, call in self.calls(load(self.lab.main), self.lab.main, {}).items():
            with self.subTest(name):
                self.assertEqual(call(), self.lab.main / "private" / "prices.txt")

    def test_other_functions_stop_when_the_settings_are_missing(self):
        self.settings.unlink()
        module = load(self.lab.main)
        for name, call in {
            "run_tree": lambda: module.run_tree(self.lab.main, {}),
            "data_folder": lambda: module.data_folder({}),
            "backups_folder": lambda: module.backups_folder({}),
            "code_root": lambda: module.code_root(),
            "lab_folder": lambda: module.lab_folder(self.lab.main),
        }.items():
            self.assert_stops(name, call)


if __name__ == "__main__":
    unittest.main()
