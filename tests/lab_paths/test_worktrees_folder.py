"""The worktrees folder in the two path modules.

Same rule in the two languages (BIKE_WORKTREES when set and not empty, tilde expanded, else "worktrees" of the lab folder), last
printed line "worktrees_folder=<path>" (eighth: "context_folder" stays seventh), never created, listed or opened, and the shell
function "lab_paths_worktrees_folder <content root>" that answers for a given root without asking Git.
"""
import os
import unittest
from pathlib import Path

from lab_case import LabCase, SHELLS, load, read_output, real


class WorktreesFolder(LabCase):
    def test_default_under_the_lab_folder_in_both_languages(self):
        expected = os.path.join(real(self.lab.lab), "worktrees")
        python = self.lab.python(self.lab.main)
        self.assertEqual(python.returncode, 0, python.stderr)
        self.assertEqual(real(read_output(python.stdout)["worktrees_folder"]), expected)
        for shell in SHELLS:
            with self.subTest(shell):
                result = self.lab.shell(shell, self.lab.main)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(read_output(result.stdout), read_output(python.stdout))

    def test_last_printed_line_and_context_seventh(self):
        lines = self.lab.python(self.lab.main).stdout.strip().splitlines()
        self.assertEqual(len(lines), 8)
        self.assertTrue(lines[-1].startswith("worktrees_folder="))
        self.assertTrue(lines[6].startswith("context_folder="))
        for shell in SHELLS:
            printed = self.lab.shell(shell, self.lab.main).stdout.strip().splitlines()
            self.assertEqual(len(printed), 8)
            self.assertTrue(printed[-1].startswith("worktrees_folder="))
            self.assertTrue(printed[6].startswith("context_folder="))

    def test_variable_with_tilde_and_missing_folder_accepted(self):
        extra = {"BIKE_WORKTREES": "~/elsewhere/trees", "BIKE_WORKSPACE": str(self.lab.main)}
        expected = str(self.lab.home / "elsewhere" / "trees")
        python = self.lab.python(self.lab.copy, **extra)
        self.assertEqual(python.returncode, 0, python.stderr)
        self.assertEqual(read_output(python.stdout)["worktrees_folder"], expected)
        for shell in SHELLS:
            with self.subTest(shell):
                result = self.lab.shell(shell, self.lab.copy, **extra)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(read_output(result.stdout)["worktrees_folder"], expected)
        self.assertFalse((self.lab.home / "elsewhere").exists())

    def test_empty_variable_is_not_set(self):
        python = self.lab.python(self.lab.main, BIKE_WORKTREES="")
        self.assertEqual(real(read_output(python.stdout)["worktrees_folder"]), os.path.join(real(self.lab.lab), "worktrees"))
        for shell in SHELLS:
            result = self.lab.shell(shell, self.lab.main, BIKE_WORKTREES="")
            self.assertEqual(read_output(result.stdout), read_output(python.stdout))

    def test_exported_shell_variable(self):
        for shell in SHELLS:
            result = self.lab.shell(shell, self.lab.main, "lab_paths_init && printenv LAB_WORKTREES_FOLDER")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(real(result.stdout.strip()), os.path.join(real(self.lab.lab), "worktrees"))

    def test_missing_folder_is_no_error_and_is_not_created(self):
        extra = {"BIKE_WORKTREES": str(self.lab.tmp / "trees-never-created")}
        python = self.lab.python(self.lab.main, **extra)
        self.assertEqual(python.returncode, 0, python.stderr)
        for shell in SHELLS:
            self.assertEqual(self.lab.shell(shell, self.lab.main, **extra).returncode, 0)
        self.assertFalse((self.lab.tmp / "trees-never-created").exists())
        self.assertEqual(self.lab.python(self.lab.main).returncode, 0)
        self.assertFalse((self.lab.lab / "worktrees").exists())

    def test_python_function(self):
        module = load(self.lab.main)
        content = Path("/x/lab/bikes")
        self.assertEqual(module.worktrees_folder(content, {}), Path("/x/lab/worktrees"))
        self.assertEqual(module.worktrees_folder(content, {module.VAR_WORKTREES: "/a/b"}), Path("/a/b"))
        self.assertEqual(module.worktrees_folder(content, {module.VAR_WORKTREES: ""}), Path("/x/lab/worktrees"))
        self.assertEqual(module.VAR_WORKTREES, "BIKE_WORKTREES")

    def test_key_of_resolve(self):
        module = load(self.lab.main)
        keys = list(module.resolve({"BIKE_WORKSPACE": str(self.lab.main)}, self.lab.main / "tools" / "lab_paths.py"))
        self.assertEqual(keys[-1], "worktrees_folder")

    def test_shell_function_for_a_given_root_without_git(self):
        outside = self.lab.tmp / "outside-git" / "space"
        outside.mkdir(parents=True)
        for shell in SHELLS:
            with self.subTest(shell):
                result = self.lab.shell(shell, self.lab.copy, f'lab_paths_worktrees_folder "{outside}"')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), str(outside.parent / "worktrees"))
        for shell in SHELLS:
            result = self.lab.shell(shell, self.lab.copy, f'lab_paths_worktrees_folder "{outside}"', BIKE_WORKTREES="~/trees")
            self.assertEqual(result.stdout.strip(), str(self.lab.home / "trees"))


if __name__ == "__main__":
    unittest.main()
