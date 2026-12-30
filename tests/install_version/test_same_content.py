"""tools/install_version.py: the same commit gives the same content whatever the git settings of the account and of the clone, or is refused.

    python3 -I -m unittest discover -s tests/install_version -q
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "install_version.py"
TEXT = b"first\nsecond\n"
PROGRAM = b"#!/bin/sh\nexit 0\n"


class SameContent(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        # Cleanups run last in, first out: the installed version becomes writable before removal.
        self.addCleanup(self.make_writable)
        self.repo, self.into, self.home = self.tmp / "repo", self.tmp / "versions", self.tmp / "home"
        (self.repo / "tools").mkdir(parents=True)
        self.home.mkdir()
        shutil.copyfile(SCRIPT, self.repo / "tools" / "install_version.py")
        (self.repo / "notes.txt").write_bytes(TEXT)
        (self.repo / "run.sh").write_bytes(PROGRAM)
        (self.repo / "run.sh").chmod(0o755)
        self.git("init", "--quiet")
        self.commit = self.commit_all()

    def make_writable(self):
        for folder, _, files in os.walk(self.into):
            for path in [folder] + [os.path.join(folder, name) for name in files]:
                os.chmod(path, os.stat(path).st_mode | 0o200)

    def environment(self):
        """An account of its own: its git configuration is the one these tests write, never that of the user."""
        env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        return dict(env, HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / ".config"))

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.repo), "-c", "user.name=test", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", *args],
            check=True, capture_output=True, encoding="utf-8",
            env=dict(self.environment(), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1"),
        ).stdout.strip()

    def commit_all(self):
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "state")
        return self.git("rev-parse", "HEAD")

    def account_settings(self, text):
        (self.home / ".gitconfig").write_text(text, encoding="utf-8")

    def clone_attributes(self, text):
        info = self.repo / ".git" / "info"
        info.mkdir(exist_ok=True)
        (info / "attributes").write_text(text, encoding="utf-8")

    def install(self):
        run = subprocess.run(
            [sys.executable, "-I", "-B", str(self.repo / "tools" / "install_version.py"), self.commit, "--into", str(self.into)],
            capture_output=True, encoding="utf-8", env=self.environment(), timeout=60,
        )
        self.assertEqual(run.stderr, "")
        return run.returncode, run.stdout.splitlines()

    def assert_exact_version(self):
        self.assertEqual(self.install(), (0, [f"install_version : version installée : {self.commit}"]))
        version = self.into / self.commit
        found = {str(path.relative_to(version)): path.read_bytes() for path in version.rglob("*") if path.is_file()}
        expected = {"notes.txt": TEXT, "run.sh": PROGRAM, "tools/install_version.py": SCRIPT.read_bytes()}
        self.assertEqual(found, expected)
        self.assertTrue((version / "run.sh").stat().st_mode & 0o100)
        self.assertFalse((version / "notes.txt").stat().st_mode & 0o100)

    def assert_refused(self, name):
        line = f"install_version: installation impossible (content differs from the commit: {name})"
        self.assertEqual(self.install(), (3, [line]))
        self.assertEqual(list(self.into.iterdir()), [])

    def test_without_any_setting(self):
        self.assert_exact_version()

    def test_line_endings_of_the_account(self):
        self.account_settings("[core]\n\tautocrlf = true\n")
        self.assert_exact_version()

    def test_line_endings_of_the_clone(self):
        self.git("config", "core.autocrlf", "true")
        self.assert_exact_version()

    def test_attributes_of_the_account(self):
        attributes = self.home / "attributes"
        attributes.write_text("notes.txt export-ignore\n", encoding="utf-8")
        self.account_settings(f'[core]\n\tattributesFile = "{attributes}"\n')
        self.assert_exact_version()

    def test_default_attributes_file_of_the_account(self):
        folder = self.home / ".config" / "git"
        folder.mkdir(parents=True)
        (folder / "attributes").write_text("notes.txt export-ignore\n", encoding="utf-8")
        self.assert_exact_version()

    def test_archive_rights_of_the_account(self):
        self.account_settings("[tar]\n\tumask = 0111\n")
        self.assert_exact_version()

    def test_file_removed_by_the_attributes_of_the_clone(self):
        self.clone_attributes("notes.txt export-ignore\n")
        self.assert_refused("notes.txt")

    def test_file_rewritten_by_the_attributes_of_the_clone(self):
        self.clone_attributes("notes.txt text eol=crlf\n")
        self.assert_refused("notes.txt")

    def test_file_rewritten_by_a_filter_of_the_account(self):
        self.account_settings('[filter "upper"]\n\tsmudge = tr a-z A-Z\n')
        self.clone_attributes("notes.txt filter=upper\n")
        self.assert_refused("notes.txt")

    def test_submodule_in_the_commit_is_refused(self):
        # A gitlink written straight into the index: no other repository is needed.
        (self.repo / "sub").mkdir()
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.commit},sub")
        self.git("commit", "--quiet", "-m", "submodule")
        self.commit = self.git("rev-parse", "HEAD")
        self.assert_refused("sub")

    def test_file_removed_by_the_attributes_of_the_commit(self):
        (self.repo / ".gitattributes").write_text("notes.txt export-ignore\n", encoding="utf-8")
        self.commit = self.commit_all()
        self.assert_refused("notes.txt")


if __name__ == "__main__":
    unittest.main()
