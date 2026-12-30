"""The tool launched as a process: it reads the tree of the current folder.

    python3 -I -m unittest discover -s tests/spec_drift -q
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "tools" / "spec_drift.py"
IMPOSSIBLE = "spec_drift: cannot compute (openspec/changes is missing)"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def make_tree(root, change, drifted):
    """An openspec tree with one change, drifted or stamped on its current baseline."""
    write(root / "openspec/specs/cap/spec.md", "## Requirements\n\n### Requirement: View\nBaseline.\n")
    write(
        root / "openspec/changes" / change / "specs/cap/spec.md",
        "## MODIFIED Requirements\n\n### Requirement: View\nChanged.\n",
    )
    if drifted:
        write(root / "openspec/changes" / change / "bases.txt", "#\ncap\tView\t" + "0" * 64 + "\n")
    return root


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class LaunchedAsProcess(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        # An installed version with its own openspec/ tree, which the tool must never read.
        self.version = make_tree(self.tmp / "version", "version-change", drifted=False)
        self.tool = self.version / "tools" / "spec_drift.py"
        self.tool.parent.mkdir(parents=True)
        shutil.copyfile(TOOL, self.tool)
        self.product = make_tree(self.tmp / "product", "chg", drifted=True)

    def start(self, cwd, *args):
        return subprocess.Popen(
            [sys.executable, "-I", "-B", str(self.tool), *args],
            cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
        )

    def finish(self, process):
        out, err = process.communicate(timeout=60)
        self.assertEqual(err, "")
        return process.returncode, out.splitlines()

    def run_tool(self, cwd, *args):
        return self.finish(self.start(cwd, *args))

    def test_launched_from_the_product(self):
        code, lines = self.run_tool(self.product, "check")
        self.assertEqual(code, 1)
        self.assertIn("spec_drift: drift: chg: cap: \"View\": the requirement of main has changed since the recorded base", lines)
        self.assertNotIn("version-change", "\n".join(lines))

    def test_stamp_from_the_product(self):
        before = snapshot(self.version)
        code, _ = self.run_tool(self.product, "stamp", "chg")
        self.assertEqual(code, 0)
        bases = (self.product / "openspec/changes/chg/bases.txt").read_text(encoding="utf-8")
        self.assertNotIn("0" * 64, bases)
        self.assertEqual(snapshot(self.version), before)

    def test_launched_from_a_subfolder(self):
        (self.product / "docs").mkdir()
        self.assertEqual(self.run_tool(self.product / "docs", "check"), (3, [IMPOSSIBLE]))

    def test_launched_outside_a_tree(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        self.assertEqual(self.run_tool(empty, "check"), (3, [IMPOSSIBLE]))

    def test_two_trees_at_once(self):
        clean = make_tree(self.tmp / "clean", "other", drifted=False)
        first = self.start(self.product, "check")
        second = self.start(clean, "check")
        first_code, first_lines = self.finish(first)
        second_code, second_lines = self.finish(second)
        self.assertEqual((first_code, second_code), (1, 0))
        self.assertNotIn("other", "\n".join(first_lines))
        self.assertNotIn("chg", "\n".join(second_lines))


if __name__ == "__main__":
    unittest.main()
