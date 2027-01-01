"""The folder of kept red outputs has a limit on its total size, beside the limit in days (setting launcher.red_outputs_total_kb,
given to `record` as --red-outputs-total-kb): the oldest kept outputs are removed first, the newest never.

    python3.15 -I -B -m unittest discover -s tests/test_runs -p test_output_total.py -q
"""
import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_case import RecordCase  # noqa: E402

SIZE = 10_000   # bytes of one output: two of them fit in 25 KiB, three do not


def output(letter):
    return (letter.encode() * 99 + b"\n") * (SIZE // 100)


class OutputTotal(RecordCase):
    def kept(self):
        """The first letter of each kept output."""
        return sorted(path.read_bytes()[:1].decode() for path in (self.records / "outputs").iterdir())

    def red(self, launch, letter, *extra):
        self.record(launch, "--suite", letter, "--result", "red", "--code", "1", "--seconds", "1", *extra, output=output(letter))

    def red_suites(self, *letters, **launcher):
        """One full pass of red suites, each printing SIZE bytes of its own letter."""
        files = {letter: self.tmp / f"{letter}.txt" for letter in letters}
        for letter, path in files.items():
            path.write_bytes(output(letter))
        self.declare(*((letter, f"cat '{path}'; exit 1") for letter, path in files.items()), **launcher)
        self.launch(code=1)

    def test_the_oldest_output_of_an_earlier_launch_is_removed_first(self):
        for launch, letter in (("p1", "a"), ("p2", "b"), ("p3", "c")):
            self.red(launch, letter, "--red-outputs-total-kb", "25")
        self.assertEqual(self.kept(), ["b", "c"])

    def test_one_launch_of_the_launcher_ends_within_the_total_it_declares(self):
        self.red_suites("a", "b", "c", red_outputs_total_kb=25)
        self.assertEqual(self.kept(), ["b", "c"])

    def test_the_newest_output_stays_even_alone_above_the_total(self):
        self.red("p1", "a", "--red-outputs-total-kb", "1")
        self.assertEqual(self.kept(), ["a"])
        self.red("p2", "b", "--red-outputs-total-kb", "1")
        self.assertEqual(self.kept(), ["b"])

    def test_without_the_setting_no_output_is_removed(self):
        self.red_suites("a", "b", "c")
        self.assertEqual(self.kept(), ["a", "b", "c"])

    def copies(self, *foreign):
        """The first letter of each kept output, the files the tool did not write set aside."""
        return sorted(path.read_bytes()[:1].decode() for path in (self.records / "outputs").iterdir() if path.name not in foreign)

    def test_a_file_the_tool_did_not_name_is_neither_removed_nor_counted(self):
        self.red("p1", "a", "--red-outputs-total-kb", "25")
        outputs = self.records / "outputs"
        foreign = ("to-show.txt", "kept-by-hand")
        (outputs / "to-show.txt").write_bytes(output("z") * 2)   # 20 KiB: counted, it would push a copy out
        (outputs / "kept-by-hand").mkdir()
        yesterday = time.time() - 86400
        for name in foreign:
            os.utime(outputs / name, (yesterday, yesterday))
        self.red("p2", "b", "--red-outputs-total-kb", "25")
        self.assertEqual([name for name in foreign if (outputs / name).exists()], list(foreign))
        self.assertEqual(self.copies(*foreign), ["a", "b"])

    def test_a_broken_link_in_the_folder_does_not_switch_the_limit_off(self):
        self.red("p1", "a", "--red-outputs-total-kb", "25")
        link = self.records / "outputs" / "broken"
        link.symlink_to(self.tmp / "absent")
        for launch, letter in (("p2", "b"), ("p3", "c")):
            self.red(launch, letter, "--red-outputs-total-kb", "25")
        self.assertTrue(link.is_symlink(), "a file the tool did not write was removed")
        self.assertEqual(self.copies("broken"), ["b", "c"])

    def test_a_wrong_total_is_refused_before_anything_runs(self):
        for value in (0, -1, 1.5, "1024", True):
            with self.subTest(value=value):
                self.declare(("unit", f"touch '{self.tmp}/launched'; echo ok"), red_outputs_total_kb=value)
                result = self.launch(code=2)
                self.assertIn("launcher.red_outputs_total_kb", result.stdout + result.stderr)
                self.assertFalse((self.tmp / "launched").exists())


if __name__ == "__main__":
    unittest.main()
