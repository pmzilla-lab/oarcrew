"""tools/install_version.py installs with Python 3.15 only.

    python3.15 -I -m unittest discover -s tests/install_version -q
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
# Runs a tool as another interpreter version would see itself: only sys.version and sys.version_info are replaced.
SIMULATE = """
import collections, runpy, sys
V = collections.namedtuple("version_info", "major minor micro releaselevel serial")
sys.version_info = V(*[int(n) for n in sys.argv[1].split(".")], "final", 0)
sys.version = sys.argv[1] + " (simulated)"
sys.argv = sys.argv[2:]
sys.path.insert(0, sys.argv[0].rsplit("/", 1)[0])
runpy.run_path(sys.argv[0], run_name="__main__")
"""
OTHER_VERSIONS = ("3.9.6", "3.14.11", "3.16.0")
OLD_PYTHON = "/usr/bin/python3"


def old_version():
    """The version of the system interpreter when it is older than 3.15, else None."""
    if not os.path.exists(OLD_PYTHON):
        return None
    found = subprocess.run([OLD_PYTHON, "-I", "-c", "import platform; print(platform.python_version())"],
                           capture_output=True, text=True, timeout=30).stdout.strip()
    return found if found and tuple(map(int, found.split(".")[:2])) < (3, 15) else None


class PythonRequired(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.addCleanup(self.make_writable)
        self.repo = self.tmp / "repo"
        self.into = self.tmp / "versions"
        (self.repo / "tools").mkdir(parents=True)
        shutil.copyfile(WORKSHOP / "tools" / "install_version.py", self.repo / "tools" / "install_version.py")
        self.git("init", "--quiet")
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "state")
        self.commit = self.git("rev-parse", "HEAD")

    def make_writable(self):
        for folder, _, files in os.walk(self.tmp):
            for path in [folder] + [os.path.join(folder, name) for name in files]:
                os.chmod(path, os.stat(path).st_mode | 0o200)

    def git(self, *args):
        env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        return subprocess.run(
            ["git", "-C", str(self.repo), "-c", "user.name=test", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", *args],
            check=True, capture_output=True, encoding="utf-8",
            env=dict(env, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1"),
        ).stdout.strip()

    def run_as(self, command):
        script = str(self.repo / "tools" / "install_version.py")
        return subprocess.run([*command, script, self.commit, "--into", str(self.into)],
                              cwd=self.tmp, capture_output=True, text=True, timeout=60)

    def assert_refused(self, result, found):
        said = result.stdout + result.stderr
        self.assertEqual(result.returncode, 3, said)
        self.assertNotIn("Traceback", said)
        self.assertIn(found.rsplit(".", 1)[0], said, "the version found is not named")
        self.assertIn("3.15", said, "the version required is not named")

    def test_another_version_is_refused_and_nothing_is_written(self):
        for version in OTHER_VERSIONS:
            with self.subTest(version=version):
                result = self.run_as([sys.executable, "-I", "-B", "-c", SIMULATE, version])
                self.assert_refused(result, version)
                self.assertFalse(self.into.exists(), "the versions folder was written")

    def test_a_real_old_interpreter_gets_the_refusal_not_a_syntax_error(self):
        version = old_version()
        if version is None:
            self.skipTest("no interpreter older than 3.15 at " + OLD_PYTHON)
        result = self.run_as([OLD_PYTHON, "-I", "-B"])
        self.assert_refused(result, version)
        self.assertFalse(self.into.exists(), "the versions folder was written")

    def test_python_3_15_installs(self):
        result = self.run_as([sys.executable, "-I", "-B", "-c", SIMULATE, "3.15.0"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.into / self.commit / "tools" / "install_version.py").is_file())


class DocumentsSayPythonRequired(unittest.TestCase):
    def test_readme_and_guide_say_3_15_required_and_no_longer_name_3_14(self):
        for name in ("README.md", "docs/setup.md"):
            with self.subTest(file=name):
                text = (WORKSHOP / name).read_text(encoding="utf-8")
                self.assertIn("Python 3.15 required", text)
                self.assertNotIn("3.14", text)

    def test_the_notes_of_2_1_0_say_3_15_required(self):
        text = (WORKSHOP / "docs" / "versions.md").read_text(encoding="utf-8")
        notes = text.split("## Version 2.1.0", 1)[1].split("## Version ", 1)[0]
        self.assertIn("Python 3.15 required", notes)
        self.assertNotIn("3.14", notes)


if __name__ == "__main__":
    unittest.main()
