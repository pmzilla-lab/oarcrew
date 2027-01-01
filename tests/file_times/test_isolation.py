"""The recorder stays apart from the suite it measures: the suite's patches, and the failures outside a test.

    python3.15 -I -B -m unittest discover -s tests/file_times -q

Synthetic project in a temporary folder, no network, no container.
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recorder_case import RECORDER, module  # noqa: E402


def patched(patch, check):
    """A module whose class holds a patch from setUpClass to tearDownClass, and two tests that look at it."""
    return f"""import builtins
import time
import unittest
from unittest import mock


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.patcher = {patch}
        cls.double = cls.patcher.start()

    @classmethod
    def tearDownClass(cls):
        cls.patcher.stop()

    def test_1(self):
        {check}

    def test_2(self):
        {check.replace("1.0", "2.0")}
"""


PASSING = module(("test_one", "pass"))
BROKEN_AFTER = PASSING + """
    @classmethod
    def tearDownClass(cls):
        raise RuntimeError("tearDownClass broke")
"""
BROKEN_BEFORE = PASSING + """

def setUpModule():
    raise RuntimeError("setUpModule broke")
"""


class Isolated(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name).resolve()

    def run_suite(self, files):
        """The same files under plain unittest and under the recorder: both results, and the lines of the record."""
        suite = self.folder / "suite"
        suite.mkdir(exist_ok=True)
        for old in suite.glob("test_*.py"):
            old.unlink()
        for name, text in files.items():
            (suite / name).write_text(text, encoding="utf-8")
        out = self.folder / "times.tsv"
        out.unlink(missing_ok=True)
        environment = {**os.environ, "TEST_RECORDER_OUT": str(out)}
        bare, recorded = [subprocess.run([sys.executable, "-I", "-B", *head, "discover", "-s", "suite", "-v"],
                                         cwd=self.folder, env=environment, capture_output=True, encoding="utf-8",
                                         timeout=60)
                          for head in (["-m", "unittest"], [str(RECORDER)])]
        lines = [line.split("\t") for line in out.read_text(encoding="utf-8").splitlines()] if out.exists() else []
        return bare, recorded, lines

    def assert_same_run(self, bare, recorded):
        def plain(text):
            return re.sub(r"\b\d+\.\d+s\b", "<d>", text)

        self.assertEqual((recorded.returncode, plain(recorded.stdout), plain(recorded.stderr)),
                         (bare.returncode, plain(bare.stdout), plain(bare.stderr)))

    def results(self, lines):
        """{test file: (tests, ok|fail)} from the lines of the files that ended."""
        return {Path(line[0]).name: (line[1], line[3]) for line in lines if len(line) == 4 and line[0].endswith(".py")}

    def test_a_suite_that_patches_what_the_recorder_uses(self):
        cases = {
            "time.time as a MagicMock": patched(
                'mock.patch("time.time")', "self.assertEqual(self.double.call_count, 0)"),
            "time.time with a list of values": patched(
                'mock.patch("time.time", side_effect=[1.0, 2.0])', "self.assertEqual(time.time(), 1.0)"),
            "builtins.open": patched(
                'mock.patch("builtins.open", mock.mock_open())', "self.assertEqual(self.double.mock_calls, [])"),
        }
        for label, text in cases.items():
            with self.subTest(label):
                bare, recorded, lines = self.run_suite({"test_a.py": text})
                self.assertEqual(bare.returncode, 0, bare.stderr)
                self.assert_same_run(bare, recorded)
                self.assertEqual(self.results(lines), {"test_a.py": ("2", "ok")})

    def test_a_file_whose_tear_down_class_fails_is_recorded_fail(self):
        bare, recorded, lines = self.run_suite({"test_a.py": BROKEN_AFTER, "test_b.py": PASSING})
        self.assertEqual(bare.returncode, 1, bare.stderr)
        self.assert_same_run(bare, recorded)
        self.assertEqual(self.results(lines), {"test_a.py": ("1", "fail"), "test_b.py": ("1", "ok")})

    def test_a_last_file_whose_tear_down_class_fails_is_recorded_fail(self):
        bare, recorded, lines = self.run_suite({"test_a.py": PASSING, "test_b.py": BROKEN_AFTER})
        self.assert_same_run(bare, recorded)
        self.assertEqual(self.results(lines), {"test_a.py": ("1", "ok"), "test_b.py": ("1", "fail")})

    def test_a_file_whose_set_up_module_fails_is_recorded_fail(self):
        bare, recorded, lines = self.run_suite({"test_a.py": PASSING, "test_b.py": BROKEN_BEFORE})
        self.assertEqual(bare.returncode, 1, bare.stderr)
        self.assert_same_run(bare, recorded)
        self.assertEqual(self.results(lines), {"test_a.py": ("1", "ok"), "test_b.py": ("0", "fail")})


if __name__ == "__main__":
    unittest.main()
