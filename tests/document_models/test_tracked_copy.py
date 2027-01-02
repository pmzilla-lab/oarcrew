"""The helper by which the suites copy a folder of the workshop: what Git tracks, as it is in the working folder."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracked_copy import copy_tracked  # noqa: E402


def files(folder):
    return {path.relative_to(folder).as_posix(): path.read_text() for path in folder.rglob("*") if path.is_file()}


class CopyCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name).resolve()
        self.workshop = self.tmp / "workshop"
        self.copy = self.tmp / "copy"
        self.write("tools/tool.py", "committed\n")
        self.write("tools/sub/other.py", "other\n")
        self.write("outside.txt", "outside the folder\n")

    def write(self, name, text):
        path = self.workshop / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def git(self, *arguments):
        environment = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            environment.pop(name, None)
        subprocess.run(["git", "-C", str(self.workshop), *arguments], check=True, capture_output=True, env=environment)

    def commit(self):
        self.git("init", "--quiet")
        self.git("add", "--all")
        self.git("-c", "user.name=Invented", "-c", "user.email=invented@example.invalid", "commit", "--quiet", "-m", "workshop")

    def run_copy(self, **options):
        copy_tracked(self.workshop / "tools", self.copy, workshop=self.workshop, **options)
        return files(self.copy)


class Tracked(CopyCase):
    @unittest.skipIf(os.geteuid() == 0, "root reads anything")
    def test_a_locked_untracked_file_is_not_copied(self):
        self.commit()
        locked = self.write("tools/hooks/pre-push", "local\n")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o600)
        self.assertEqual(self.run_copy(), {"tool.py": "committed\n", "sub/other.py": "other\n"})

    def test_an_ignored_file_is_not_copied(self):
        self.write(".gitignore", "*.log\n")
        self.commit()
        self.write("tools/run.log", "local\n")
        self.assertEqual(sorted(self.run_copy()), ["sub/other.py", "tool.py"])

    def test_a_change_not_committed_is_copied_as_it_stands(self):
        self.commit()
        self.write("tools/tool.py", "changed\n")
        self.assertEqual(self.run_copy()["tool.py"], "changed\n")

    def test_a_tracked_file_deleted_and_not_committed_is_not_copied(self):
        self.commit()
        (self.workshop / "tools" / "tool.py").unlink()
        self.assertEqual(sorted(self.run_copy()), ["sub/other.py"])

    def test_a_git_folder_set_by_a_hook_does_not_change_what_is_copied(self):
        self.commit()
        self.write("tools/local.txt", "local\n")
        with mock.patch.dict(os.environ, GIT_DIR=str(self.tmp / "elsewhere"), GIT_INDEX_FILE=str(self.tmp / "index")):
            self.assertEqual(sorted(self.run_copy()), ["sub/other.py", "tool.py"])

    def test_a_name_left_out_by_the_suite_is_not_copied(self):
        self.commit()
        self.assertEqual(sorted(self.run_copy(without=("other.py",))), ["tool.py"])

    def test_a_folder_with_nothing_tracked_is_refused(self):
        self.commit()
        self.write("local/file.txt", "local\n")
        with self.assertRaises(FileNotFoundError):
            copy_tracked(self.workshop / "local", self.copy, workshop=self.workshop)


class Extracted(CopyCase):
    def test_without_git_every_file_but_the_caches_is_copied(self):
        self.write("tools/local.txt", "local\n")
        self.write("tools/__pycache__/tool.pyc", "cache\n")
        self.assertEqual(sorted(self.run_copy()), ["local.txt", "sub/other.py", "tool.py"])

    def test_without_git_inside_another_repository_every_file_is_copied(self):
        subprocess.run(["git", "-C", str(self.tmp), "init", "--quiet"], check=True, capture_output=True)
        self.assertEqual(sorted(self.run_copy()), ["sub/other.py", "tool.py"])


if __name__ == "__main__":
    unittest.main()
