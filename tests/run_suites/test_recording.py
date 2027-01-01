"""Requirement "Recording never changes a run": the record of tools/test_runs.py and the simple launcher.

    python3 -I -B -m unittest discover -s tests/run_suites -p test_recording.py -q

One test per scenario. Without a record, the output is the one of version 2.1.0, written here as literals. With a
record set, a suite without a result of the recorder of test files also says "measured per suite" at the end of its line.
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_case import WORKSHOP, ProjectCase  # noqa: E402

LOST = "run_suites: 3 rows not recorded"
SUMMARY = "run_suites: 2 asked of 2 declared, 2 shown, 1 red: ROUGE"
# The line that shows a running suite, left out of the comparisons of whole outputs (requirement "Recording never changes a run").
RUNNING = re.compile(r"run_suites: running [12]/2: (good|bad), since \d\d:\d\d:\d\d, usual duration .+")
AS_IN_2_1_0 = [
    "good (shell)               1 tests · OK · <d> s",
    "ok",
    "",
    "1 green, 0 red",
    "bad (shell)                1 tests · ÉCHEC (code 1, 1 failure(s)) · <d> s",
    "    broke",
    "    ",
    "    0 green, 1 red",
    SUMMARY,
]
# Requirement "Unittest suites are measured per file": two shell suites, neither gives a result of the recorder.
WITH_A_RECORD = [line + " · measured per suite" if " tests · " in line else line for line in AS_IN_2_1_0]


def without_durations(text):
    return [re.sub(r"\b\d+,\d s\b", "<d> s", line) for line in text.splitlines()]


class Recording(ProjectCase):
    def declare(self, **launcher):
        suites = []
        for name, command in (("good", "echo ok"), ("bad", "echo broke; exit 1")):
            self.add(f"tests/{name}/present.txt", "x\n")
            suites.append({"name": name, "folder": f"tests/{name}", "command": command})
        self.add("workshop.json", json.dumps({"launcher": {"timeout": 60, "suites": suites, **launcher}}) + "\n")

    def lines(self):
        result = self.launch()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        lines = without_durations(result.stdout)
        kept = [line for line in lines if not RUNNING.fullmatch(line)]
        self.assertEqual(len(lines) - len(kept), 2, result.stdout)
        return kept

    def test_record_that_cannot_be_written(self):
        writable = self.tmp / "writable"
        self.declare(records=str(writable))
        reference = self.lines()
        database = writable / "runs.sqlite3"
        self.assertTrue(database.is_file(), "nothing is recorded in a writable folder")
        self.assertNotIn(LOST, reference)

        unwritable = self.tmp / "unwritable"
        unwritable.mkdir(mode=0o500)
        self.addCleanup(unwritable.chmod, 0o700)
        damaged = self.tmp / "damaged"
        damaged.mkdir(mode=0o700)
        (damaged / "runs.sqlite3").write_bytes(b"this is not a database, " * 64)
        tree = self.tmp / "other-tree"
        tree.mkdir()
        subprocess.run(["git", "init", "--quiet", str(tree)], check=True, capture_output=True, timeout=30)
        cases = {"unwritable": unwritable, "damaged": damaged, "locked": writable, "inside a Git tree": tree / "records"}
        for label, records in cases.items():
            with self.subTest(label):
                self.declare(records=str(records))
                lock = None
                if label == "locked":
                    lock = sqlite3.connect(database, isolation_level=None)
                    lock.execute("BEGIN EXCLUSIVE")
                try:
                    lines = self.lines()
                finally:
                    if lock:
                        lock.close()
                self.assertEqual(lines[-2:], [LOST, SUMMARY])
                self.assertEqual(lines[:-2] + lines[-1:], reference)
        self.assertFalse((tree / "records").exists())

    def files(self):
        return sorted(str(path.relative_to(self.tmp)) for path in self.tmp.rglob("*"))

    def test_no_place_set(self):
        for label, launcher in {"neither key": {}, "none": {"records": "none"}}.items():
            with self.subTest(label):
                self.declare(**launcher)
                before = self.files()
                self.assertEqual(self.lines(), AS_IN_2_1_0)
                self.assertEqual(self.files(), before)

    def path_without_git(self):
        """A folder with every program of the usual PATH but git."""
        folder = self.tmp / "no-git"
        folder.mkdir()
        (folder / "python3").symlink_to(sys.executable)
        for place in ("/usr/bin", "/bin", "/usr/sbin", "/sbin"):
            for program in Path(place).iterdir():
                link = folder / program.name
                if not program.name.startswith("git") and not link.is_symlink():
                    link.symlink_to(program)
        return str(folder)

    def test_no_git_program(self):
        """A record is set but Git cannot be called: same suites, same lines, same exit code."""
        self.environment["PATH"] = self.path_without_git()
        self.assertIsNone(shutil.which("git", path=self.environment["PATH"]))
        lab = self.tmp / "lab"
        cases = {"folders.workshop alone": ({"folders": {"workshop": str(lab)}}, {}),
                 "records without a project": ({}, {"records": str(self.tmp / "records")})}
        for label, (sections, launcher) in cases.items():
            with self.subTest(label):
                self.declare(**launcher)
                settings = json.loads((self.project / "workshop.json").read_text(encoding="utf-8"))
                self.add("workshop.json", json.dumps({**settings, **sections}) + "\n")
                self.assertEqual(self.lines(), WITH_A_RECORD)

    def test_engine_loaded_by_another_launcher(self):
        for name in ("good", "bad"):
            body = 'echo "1 passed, 0 failed"\n' if name == "good" else 'echo "0 passed, 1 failed"\nexit 1\n'
            self.add(f"tests/{name}.sh", body)
        durations = self.tmp / "durations.tsv"
        launcher = WORKSHOP / "tests" / "suite_engine" / "fictitious_launcher.sh"
        self.environment["MINI_DURATIONS"] = str(durations)
        before = self.files()
        result = subprocess.run(["/bin/bash", str(launcher), "good:shell", "bad:shell"], cwd=self.project,
                                env=self.environment, capture_output=True, encoding="utf-8", timeout=90)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(without_durations(result.stdout), [
            "good (shell)               1 tests · OK · <d> s",
            "bad (shell)                1 tests · ÉCHEC (code 1, 1 failure(s)) · <d> s",
            "    0 passed, 1 failed",
            "TOTAL suites=2 red=1",
        ])
        self.assertEqual(sorted(set(self.files()) - set(before)), ["durations.tsv"])
        columns = [line.split("\t")[2:6] + [line.split("\t")[8]] for line in durations.read_text().splitlines()[1:]]
        self.assertEqual(columns, [["filtré", "mini", "good", "shell", "ok"], ["filtré", "mini", "bad", "shell", "échec"]])


if __name__ == "__main__":
    unittest.main()
