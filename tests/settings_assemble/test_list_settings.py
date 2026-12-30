"""Marks of `settings_assemble.py --list` read from `workshop.json` (A1 to A7). Temporary trees only, invented values.

    python3 -I -m unittest discover -s tests/settings_assemble -p test_list_settings.py -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "settings_assemble.py"
READER = ROOT / "tools" / "workshop_settings.py"
ABSENT = "settings_assemble : refused: workshop.json is missing\n"
UNREADABLE = "settings_assemble : refused: workshop.json is unreadable\n"
NO_READER = "settings_assemble : refused: tools/workshop_settings.py is missing\n"


def table(*entries):
    return json.dumps({"settings_assemble": {"guard_marks": list(entries)}})


class ListTree(unittest.TestCase):
    with_reader = True

    @classmethod
    def setUpClass(cls):
        cls._tool_tree = tempfile.TemporaryDirectory()
        tools = Path(cls._tool_tree.name) / "tools"
        tools.mkdir()
        shutil.copy(TOOL, tools / TOOL.name)
        if cls.with_reader:
            shutil.copy(READER, tools / READER.name)
        cls.tool = tools / TOOL.name

    @classmethod
    def tearDownClass(cls):
        cls._tool_tree.cleanup()

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(os.path.realpath(directory.name))
        (self.root / ".claude" / "deny").mkdir(parents=True)
        self.fragments({"08-a.txt": ["Read(./a)"]})

    def fragments(self, content):
        deny = self.root / ".claude" / "deny"
        for name, rules in content.items():
            (deny / name).write_text("".join(f"{r}\n" for r in rules), encoding="utf-8")
        (deny / "ORDRE").write_text("".join(f"{n}\n" for n in content), encoding="utf-8")

    def settings(self, text):
        (self.root / "workshop.json").write_text(text, encoding="utf-8")

    def run_list(self, *extra):
        return subprocess.run([sys.executable, "-I", str(self.tool), "--list", *extra, "--root", str(self.root)],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

    def assert_refused(self, expected, *extra):
        result = self.run_list(*extra)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, "", expected))

    def marks(self):
        result = self.run_list("--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return {entry["regle"]: entry["marques"] for entry in json.loads(result.stdout)}


class Marks(ListTree):
    def test_list_without_settings_file(self):
        for extra in ((), ("--json",)):
            with self.subTest(extra=extra):
                self.assert_refused(ABSENT, *extra)

    def test_list_with_unreadable_settings(self):
        cases = {"bad JSON": "{not json",
                 "key twice": '{"settings_assemble": {"guard_marks": ["08"], "guard_marks": ["08"]}}',
                 "section absent": "{}",
                 "key absent": '{"settings_assemble": {}}',
                 "text instead of a list": '{"settings_assemble": {"guard_marks": "08"}}',
                 "empty list": table()}
        for name, text in cases.items():
            with self.subTest(case=name):
                self.settings(text)
                self.assert_refused(UNREADABLE)
        with self.subTest(case="link"):
            (self.root / "workshop.json").unlink()
            (self.root / "elsewhere.json").write_text(table("08"), encoding="utf-8")
            (self.root / "workshop.json").symlink_to(self.root / "elsewhere.json")
            self.assert_refused(UNREADABLE)

    def test_list_with_malformed_entry(self):
        for entries in (("8",), ("08 ",), ("12 except",), ("12 sauf x",), ("08", "08"), ("12", "12 except x")):
            with self.subTest(entries=entries):
                self.settings(table(*entries))
                self.assert_refused(UNREADABLE)

    def test_list_with_blank_or_control_character(self):
        for entry in (" 12 except x", "12 except x ", "\t12", "12\n", "12 except x\ty", "12 only x\ty", "12 except x\ny", "12 only x\r"):
            with self.subTest(entry=entry):
                self.settings(table("08", entry))
                self.assert_refused(UNREADABLE)

    def test_whole_except_and_only_marks(self):
        (self.root / ".claude" / "deny" / "08-a.txt").unlink()
        self.fragments({"07-a.txt": ["Read(./whole)"],
                        "12-b.txt": ["Bash(tool keep-real x)", "Bash(tool push)"],
                        "22-c.txt": ["Bash(rm example-lock)", "Read(./closed)"]})
        self.settings(table("07", "12 except keep-real", "22 only example-lock"))
        guard, real = ["gardes"], ["donnees-reelles"]
        self.assertEqual(self.marks(), {"Read(./whole)": guard, "Bash(tool keep-real x)": real, "Bash(tool push)": guard,
                                        "Bash(rm example-lock)": guard, "Read(./closed)": real})

    def test_unlisted_fragment_is_real_data(self):
        self.settings(table("16"))
        self.assertEqual(self.marks(), {"Read(./a)": ["donnees-reelles"]})

    def test_no_product_fragment_in_code(self):
        source = TOOL.read_text(encoding="utf-8")
        for word in ("FRAGMENTS_", "gh auth token", "fin-en-cours"):
            with self.subTest(word=word):
                self.assertNotIn(word, source)


class MissingReader(ListTree):
    with_reader = False

    def test_list_without_reader(self):
        self.settings(table("08"))
        self.assert_refused(NO_READER)


if __name__ == "__main__":
    unittest.main()
