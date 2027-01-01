"""Requirement "Red outputs stay on the machine for a set time".

    python3.15 -I -B -m unittest discover -s tests/test_runs -q

One test per scenario.
"""
import json
import os
import stat
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_case import RecordCase  # noqa: E402

DAY = 86400


class Outputs(RecordCase):
    def kept(self):
        folder = self.records / "outputs"
        return sorted(folder.iterdir()) if folder.is_dir() else []

    def aged(self, pass_id, suite, days):
        """A red run of `days` days ago and its kept output, of the same age."""
        started = int(time.time() - days * DAY)
        before = set(self.kept())
        self.record(pass_id, "--suite", suite, "--result", "red", "--seconds", "1", "--started", str(started),
                    output=f"output of {suite}\n")
        new = set(self.kept()) - before
        self.assertEqual(len(new), 1, "the output of a red run is kept")
        path = new.pop()
        os.utime(path, (started, started))
        return path

    def test_what_is_kept(self):
        self.declare(("good", "echo green-words"), ("bad", "seq 1 500; exit 1"))
        self.launch(code=1)
        files = self.kept()
        self.assertEqual(len(files), 1, files)
        self.assertEqual(files[0].read_text(encoding="utf-8").splitlines()[:500], [str(n) for n in range(1, 501)])
        self.assertEqual(stat.S_IMODE(files[0].stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(files[0].parent.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.records.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.records / "runs.sqlite3").stat().st_mode), 0o600)
        self.assertEqual(Path(self.only_run("bad")["output_file"]).name, files[0].name)

    def test_age(self):
        recent = self.aged("old", "a", 29)
        older = self.aged("old", "b", 31)
        self.declare(("good", "echo ok"))
        self.launch(code=0)
        self.assertEqual((recent.exists(), older.exists()), (True, False))
        self.declare(("good", "echo ok"), red_output_days=7)
        self.launch(code=0)
        self.assertEqual((recent.exists(), older.exists()), (False, False))
        self.assertEqual(len(self.suite_runs("a") + self.suite_runs("b")), 2)

    def test_only_another_launcher_records(self):
        old = self.aged("old", "a", 31)
        self.record("new", "--suite", "b", "--result", "green", "--seconds", "1")
        self.assertFalse(old.exists())
        self.assertEqual(len(self.suite_runs("a")), 1)
        again = self.aged("new", "c", 31)
        self.record("new", "--suite", "d", "--result", "green", "--seconds", "1")
        self.assertTrue(again.exists(), "a second call of the same pass deletes nothing")

    def test_an_entry_that_cannot_be_deleted_does_not_keep_the_others(self):
        old = [self.aged("old", f"s{number}", 29) for number in range(12)]
        past = time.time() - 31 * DAY
        for name in ("0-folder", "5-folder", "~-folder"):
            (self.records / "outputs" / name / "inside").mkdir(parents=True)
            os.utime(self.records / "outputs" / name, (past, past))
        for path in old:
            os.utime(path, (past, past))
        self.record("new", "--suite", "b", "--result", "green", "--seconds", "1")
        self.assertEqual([path.name for path in old if path.exists()], [])

    def test_age_removes_only_the_copies_the_tool_wrote(self):
        copy = self.aged("old", "a", 31)
        outputs = self.records / "outputs"
        for name in ("report.pdf", "to-show.txt", "1-2.txt.bak"):
            (outputs / name).write_text("put here by hand\n", encoding="utf-8")
        target = self.tmp / "target.txt"   # outside the record; the link to it carries the name form of a copy
        target.write_text("a file of the user\n", encoding="utf-8")
        (outputs / "1-2.txt").symlink_to(target)
        foreign = ("1-2.txt", "1-2.txt.bak", "report.pdf", "to-show.txt")
        past = time.time() - 31 * DAY
        for name in foreign:
            os.utime(outputs / name, (past, past))
        self.record("new", "--suite", "b", "--result", "green", "--seconds", "1")
        self.assertFalse(copy.exists(), "the old copy of the tool is removed")
        self.assertEqual(sorted(path.name for path in outputs.iterdir()), sorted(foreign))

    def test_wrong_setting(self):
        for value in (0, "30", True):
            with self.subTest(value=value):
                self.declare(("unit", f"touch '{self.tmp}/launched'; echo ok"), red_output_days=value)
                result = self.launch(code=2)
                self.assertIn("launcher.red_output_days", result.stdout + result.stderr)
                self.assertFalse((self.tmp / "launched").exists())


if __name__ == "__main__":
    unittest.main()
