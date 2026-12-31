"""tools/install_sheets.py renders and lays with Python 3.15 only.

    python3.15 -I -m unittest discover -s tests/install_sheets -q
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
SCRIPT = WORKSHOP / "tools" / "install_sheets.py"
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


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() if p.is_file() else None for p in sorted(root.rglob("*"))}


class PythonRequired(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()

    def new_project(self, name, with_settings):
        """A project whose settings are the model of the version, with each document it cites, or an empty one."""
        project = self.tmp / name
        project.mkdir()
        if with_settings:
            settings = json.loads((WORKSHOP / "models" / "workshop.json").read_text(encoding="utf-8"))
            (project / "workshop.json").write_text(json.dumps(settings), encoding="utf-8")
            documents = [settings["process"]["rules"]] + [
                value for key, value in settings["documents"].items()
                if key not in ("common_block", "consumer_section") and isinstance(value, str)]
            for document in documents:
                (project / document).parent.mkdir(parents=True, exist_ok=True)
                (project / document).write_text("invented\n", encoding="utf-8")
        return project

    def run_as(self, command, project, *args):
        return subprocess.run([*command, str(SCRIPT), str(project), *args],
                              cwd=self.tmp, capture_output=True, text=True, timeout=30)

    def writing_modes(self, label):
        """(name, project, arguments) of the two modes that write."""
        return (
            ("--into", self.new_project(f"render-{label}", True), ["--into", str(self.tmp / f"out-{label}")]),
            ("--lay", self.new_project(f"lay-{label}", False), ["--lay", "settings"]),
        )

    def assert_refused(self, result, found):
        said = result.stdout + result.stderr
        self.assertEqual(result.returncode, 78, said)
        self.assertNotIn("Traceback", said)
        self.assertIn(found.rsplit(".", 1)[0], result.stderr, "the version found is not named on stderr")
        self.assertIn("3.15", result.stderr, "the version required is not named on stderr")

    def assert_refused_without_writing(self, command, version, label):
        for mode, project, args in self.writing_modes(label):
            with self.subTest(version=version, mode=mode):
                before = snapshot(self.tmp)
                result = self.run_as(command, project, *args)
                self.assert_refused(result, version)
                self.assertEqual(snapshot(self.tmp), before, "something was written")

    def test_another_version_is_refused_and_nothing_is_written(self):
        for version in OTHER_VERSIONS:
            self.assert_refused_without_writing([sys.executable, "-I", "-B", "-c", SIMULATE, version], version, version)

    def test_a_real_old_interpreter_gets_the_refusal_not_a_syntax_error(self):
        version = old_version()
        if version is None:
            self.skipTest("no interpreter older than 3.15 at " + OLD_PYTHON)
        self.assert_refused_without_writing([OLD_PYTHON, "-I", "-B"], version, "old")

    def test_python_3_15_renders_and_lays(self):
        for mode, project, args in self.writing_modes("supported"):
            with self.subTest(mode=mode):
                result = self.run_as([sys.executable, "-I", "-B", "-c", SIMULATE, "3.15.0"], project, *args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.tmp / "out-supported").is_dir())
        self.assertTrue((self.tmp / "lay-supported" / "workshop.json").is_file())


if __name__ == "__main__":
    unittest.main()
