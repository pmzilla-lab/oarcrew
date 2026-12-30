"""The context folder in the two path modules.

Same rule in the two languages (BIKE_CONTEXT when set and not empty, tilde expanded, else "context" of the lab folder), seventh
printed line "context_folder=<path>", nothing opened, listed or tested inside the folder.
"""
import builtins
import os
import unittest
from pathlib import Path
from unittest import mock

from lab_case import LabCase, SHELLS, load, read_output, real


class ContextFolder(LabCase):
    def test_default_under_the_lab_folder_in_both_languages(self):
        expected = os.path.join(real(self.lab.lab), "context")
        python = self.lab.python(self.lab.main)
        self.assertEqual(python.returncode, 0, python.stderr)
        self.assertEqual(real(read_output(python.stdout)["context_folder"]), expected)
        for shell in SHELLS:
            with self.subTest(shell):
                result = self.lab.shell(shell, self.lab.main)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(read_output(result.stdout), read_output(python.stdout))

    def test_seventh_printed_line(self):
        lines = self.lab.python(self.lab.main).stdout.strip().splitlines()
        self.assertEqual(len(lines), 8)
        self.assertTrue(lines[6].startswith("context_folder="))
        for shell in SHELLS:
            printed = self.lab.shell(shell, self.lab.main).stdout.strip().splitlines()
            self.assertEqual(len(printed), 8)
            self.assertTrue(printed[6].startswith("context_folder="))

    def test_variable_with_tilde_and_git_not_asked(self):
        extra = {"BIKE_CONTEXT": "~/elsewhere/context", "BIKE_WORKSPACE": str(self.lab.main)}
        expected = str(self.lab.home / "elsewhere" / "context")
        python = self.lab.python(self.lab.copy, **extra)
        self.assertEqual(python.returncode, 0, python.stderr)
        self.assertEqual(read_output(python.stdout)["context_folder"], expected)
        for shell in SHELLS:
            with self.subTest(shell):
                self.assertEqual(read_output(self.lab.shell(shell, self.lab.copy, **extra).stdout)["context_folder"], expected)

    def test_empty_variable_is_not_set(self):
        python = self.lab.python(self.lab.main, BIKE_CONTEXT="")
        self.assertEqual(real(read_output(python.stdout)["context_folder"]), os.path.join(real(self.lab.lab), "context"))
        for shell in SHELLS:
            result = self.lab.shell(shell, self.lab.main, BIKE_CONTEXT="")
            self.assertEqual(read_output(result.stdout), read_output(python.stdout))

    def test_exported_shell_variable(self):
        for shell in SHELLS:
            result = self.lab.shell(shell, self.lab.main, "lab_paths_init && printenv LAB_CONTEXT_FOLDER")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(real(result.stdout.strip()), os.path.join(real(self.lab.lab), "context"))

    def test_folder_is_not_created(self):
        extra = {"BIKE_CONTEXT": str(self.lab.tmp / "context-never-created")}
        self.assertEqual(self.lab.python(self.lab.main, **extra).returncode, 0)
        for shell in SHELLS:
            self.assertEqual(self.lab.shell(shell, self.lab.main, **extra).returncode, 0)
        self.assertFalse((self.lab.tmp / "context-never-created").exists())

    def test_nothing_is_touched_in_the_folder(self):
        context = self.lab.tmp / "watched-context"
        (context / "originals").mkdir(parents=True)
        (context / "originals" / "trap.txt").write_text("SENTINEL", encoding="utf-8")
        env = {"BIKE_CONTEXT": str(context), "BIKE_WORKSPACE": str(self.lab.main)}
        seen = []
        prefix = str(context)
        module = load(self.lab.main)

        def watch(original):
            def wrapper(path, *args, **kwargs):
                if isinstance(path, (str, bytes, os.PathLike)) and os.fsdecode(path).startswith(prefix):
                    seen.append(os.fsdecode(path))
                return original(path, *args, **kwargs)
            return wrapper

        with mock.patch.object(os, "stat", watch(os.stat)), mock.patch.object(os, "scandir", watch(os.scandir)), \
                mock.patch.object(os, "listdir", watch(os.listdir)), mock.patch.object(os, "open", watch(os.open)), \
                mock.patch.object(builtins, "open", watch(builtins.open)):
            resolved = module.resolve(env, self.lab.main / "tools" / "lab_paths.py")
        self.assertEqual(resolved["context_folder"], context)
        self.assertEqual(seen, [])
        for shell in SHELLS:
            result = self.lab.shell(shell, self.lab.main, **env)
            self.assertNotIn("SENTINEL", result.stdout + result.stderr)

    def test_context_folder_function(self):
        module = load(self.lab.main)
        content = Path("/x/lab/bikes")
        self.assertEqual(module.context_folder(content, {}), Path("/x/lab/context"))
        self.assertEqual(module.context_folder(content, {module.VAR_CONTEXT: "/a/b"}), Path("/a/b"))
        self.assertEqual(module.context_folder(content, {module.VAR_CONTEXT: ""}), Path("/x/lab/context"))
        self.assertEqual(module.VAR_CONTEXT, "BIKE_CONTEXT")

    def test_seventh_key_of_resolve(self):
        module = load(self.lab.main)
        keys = list(module.resolve({"BIKE_WORKSPACE": str(self.lab.main)}, self.lab.main / "tools" / "lab_paths.py"))
        self.assertEqual(keys[6], "context_folder")
        self.assertEqual(keys[-1], "worktrees_folder")


if __name__ == "__main__":
    unittest.main()
