"""The value of a variable, and a variable name the module writes itself: the same answer in Python, bash and zsh."""
import os
import unittest

from lab_case import LabCase, SHELLS, folder, install, replaced, settings_text

VALUES = ("prices.txt", "~no-such-bike-account/x")


class ValueOfAVariable(LabCase):
    def assert_absolute_or_refused(self, results, line=None):
        python = results["python"]
        for language, result in results.items():
            with self.subTest(language=language):
                self.assertIn(result.returncode, (0, 78), result.stderr)
                self.assertEqual((result.returncode, result.stdout), (python.returncode, python.stdout), result.stderr)
                if result.returncode == 0:
                    text = result.stdout.strip()
                    if line:
                        text = dict(row.split("=", 1) for row in text.splitlines())[line]
                    self.assertTrue(os.path.isabs(text), text)

    def test_of_a_local_file(self):
        for value in VALUES:
            with self.subTest(value=value):
                self.assert_absolute_or_refused(self.lab.ask("price_list", self.lab.main, BIKE_PRICES=value))

    def test_of_a_folder(self):
        for value in VALUES:
            with self.subTest(value=value):
                results = {"python": self.lab.python(self.lab.main, BIKE_RUN=value)}
                results.update({shell: self.lab.shell(shell, self.lab.main, BIKE_RUN=value) for shell in SHELLS})
                self.assert_absolute_or_refused(results, line="run_tree")


class NameTheModuleWritesItself(LabCase):
    NAMES = ("LAB_CODE_ROOT", "LAB_CONTENT_ROOT", "LAB_FOLDER", "LAB_RUN_TREE", "LAB_DATA_FOLDER", "LAB_BACKUPS_FOLDER",
             "LAB_CONTEXT_FOLDER", "LAB_WORKTREES_FOLDER", "LAB_PINNED_TREE")

    def test_refused_as_the_variable_of_a_folder(self):
        for name in self.NAMES:
            install(self.lab.main, settings_text(replaced(5, folder("run", name, "run"))))
            results = {"python": self.lab.python(self.lab.main)}
            results.update({shell: self.lab.shell(shell, self.lab.main) for shell in SHELLS})
            for language, result in results.items():
                with self.subTest(name=name, language=language):
                    self.assertEqual((result.returncode, result.stdout), (78, ""), result.stderr)


if __name__ == "__main__":
    unittest.main()
