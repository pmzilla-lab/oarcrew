"""tools/install_version.py --from: an installed version, which holds no .git, installs another version from a named repository.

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
UNREADABLE = "install_version: installation impossible (unreadable git repository)"


def make_writable(root):
    for folder, _, files in os.walk(root):
        for path in [folder, *(os.path.join(folder, name) for name in files)]:
            if not os.path.islink(path):
                os.chmod(path, os.stat(path).st_mode | 0o200)


class FromRepository(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.addCleanup(make_writable, self.tmp)
        self.repo = self.tmp / "repo"
        self.into = self.tmp / "versions"
        (self.repo / "tools").mkdir(parents=True)
        shutil.copyfile(SCRIPT, self.repo / "tools" / "install_version.py")
        self.git("init", "--quiet")
        first = self.commit_all()
        self.assertEqual(self.run_tool(self.repo, first, "--into", self.into)[0], 0)
        self.installed = self.into / first
        (self.repo / "notes.txt").write_text("second\n", encoding="utf-8")
        self.commit = self.commit_all()

    def git(self, *args):
        env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        return subprocess.run(
            ["git", "-C", str(self.repo), "-c", "user.name=test", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", *args],
            check=True, capture_output=True, encoding="utf-8", env=env,
        ).stdout.strip()

    def commit_all(self):
        self.git("add", "-A")
        self.git("commit", "--quiet", "--allow-empty", "-m", "state")
        return self.git("rev-parse", "HEAD")

    def run_tool(self, version, *args):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(version / "tools" / "install_version.py"), *map(str, args)],
            cwd=self.tmp, capture_output=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(result.stderr, "")
        return result.returncode, result.stdout.splitlines()

    def test_an_installed_version_without_from_is_refused(self):
        self.assertEqual(self.run_tool(self.installed, self.commit, "--into", self.into), (3, [UNREADABLE]))
        self.assertFalse((self.into / self.commit).exists())

    def test_an_installed_version_installs_from_the_named_repository(self):
        self.assertEqual(self.run_tool(self.installed, self.commit, "--into", self.into, "--from", self.repo),
                         (0, [f"install_version : version installée : {self.commit}"]))
        self.assertEqual((self.into / self.commit / "notes.txt").read_text(encoding="utf-8"), "second\n")

    def test_from_outside_a_repository_is_refused(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        for source in (empty, self.tmp / "absent", self.installed):
            with self.subTest(source=source.name):
                self.assertEqual(self.run_tool(self.repo, self.commit, "--into", self.into, "--from", source), (3, [UNREADABLE]))
                self.assertFalse((self.into / self.commit).exists())

    def test_incomplete_or_unknown_option_is_a_usage_error(self):
        for extra in (("--from",), ("--from", ""), ("--depuis", self.repo), ("--from", self.repo, "more")):
            with self.subTest(extra=extra):
                self.assertEqual(self.run_tool(self.repo, self.commit, "--into", self.into, *extra)[0], 2)


if __name__ == "__main__":
    unittest.main()
