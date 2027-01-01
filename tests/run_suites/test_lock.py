"""Requirement "One full pass at a time".

    python3 -I -B -m unittest discover -s tests/run_suites -p test_lock.py -q

One test per scenario. Every lock is a folder of the test: the lock of the machine is never touched.
"""
import fcntl
import os
import signal
import sqlite3
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lock_case import HELD, LockCase  # noqa: E402

CANNOT = "run_suites: the place cannot be checked"


class Lock(LockCase):
    def git(self, project, *args):
        subprocess.run(["git", "-C", str(project), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       env=self.environment, check=True, capture_output=True, timeout=30)

    def repository(self, project):
        self.git(project, "init", "--quiet", "--initial-branch=feature-a")
        self.git(project, "add", "-A")
        self.git(project, "commit", "--quiet", "-m", "one")

    def test_two_passes_started_together(self):
        first = self.waiting_project("first")
        self.repository(first)
        second = self.make_project("second", {"unit": f"touch '{self.tmp / 'second.ran'}'; echo ok"})
        before = time.strftime("%H:%M")
        holder = self.held_by(first, CLAUDECODE="1", RUN_SUITES_TICKET="T-12")
        after = time.strftime("%H:%M")
        code, output = self.run_pass(second)
        self.assertEqual(code, 75, output)
        self.assertIn(output.strip(), [f"{HELD}trigger session, branch feature-a, ticket T-12, since {clock}"
                                       for clock in (before, after)])
        self.assertFalse((self.tmp / "second.ran").exists(), "a suite of the refused pass started")
        self.assertEqual(self.passes("result", "project = 'second'"), [("refused",)])
        self.release.touch()
        code, output = self.finish(holder)
        self.assertEqual(code, 0, output)

    def test_same_instant(self):
        projects = [self.waiting_project(name) for name in ("first", "second")]
        for turn in range(20):   # no subTest: the first failure stops, a turn that fails lasts long
            self.release.unlink(missing_ok=True)
            both = [self.start(project) for project in projects]
            # The one that holds the place waits for the release: the other one ends first.
            self.wait_for(lambda: any(process.poll() is not None for process in both),
                          f"turn {turn}: one of the two passes ending", seconds=10)
            self.release.touch()
            results = [self.finish(process) for process in both]
            self.assertEqual(sorted(code for code, _ in results), [0, 75], f"turn {turn}: {results}")

    def test_holder_not_yet_written(self):
        project = self.make_project("first", {"unit": "echo ok"})
        code, output = self.run_pass(project)
        self.assertEqual(code, 0, output)
        places = [path for path in self.lock.rglob("*") if path.is_file()]
        self.assertTrue(places, "the pass made no file in the folder of the lock")
        for path in places:   # hold every place as a process that has not written anything yet
            handle = os.open(path, os.O_RDWR)
            self.addCleanup(os.close, handle)
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.ftruncate(handle, 0)
        code, output = self.run_pass(project)
        self.assertEqual(code, 75, output)
        self.assertEqual(output.strip(), HELD + "holder not known yet")

    def test_two_places(self):
        rhythm = {"heavy_computations": 2}
        holders = [self.held_by(self.waiting_project(name, rhythm=rhythm)) for name in ("first", "second")]
        third = self.waiting_project("third", rhythm=rhythm)
        code, output = self.run_pass(third)
        self.assertEqual(code, 75, output)
        lines = output.splitlines()
        self.assertEqual(len(lines), 2, output)
        for line in lines:
            self.assertTrue(line.startswith(HELD), output)
        self.assertFalse((self.tmp / "third.started").exists(), "a suite of the third pass started")
        self.release.touch()
        for holder in holders:
            code, output = self.finish(holder)
            self.assertEqual(code, 0, output)

    def test_waiting_time(self):
        other = self.waiting_project("other")
        project = self.make_project("demo", {"unit": "echo ok"})
        self.repository(project)
        holder = self.held_by(other)
        for _ in range(2):
            code, output = self.run_pass(project)
            self.assertEqual(code, 75, output)
        self.release.touch()
        self.finish(holder)
        # The two refusals are moved back in time: 150 s and 90 s before now.
        connection = sqlite3.connect(self.records / "runs.sqlite3", timeout=10)
        refused = [row[0] for row in connection.execute(
            "SELECT id FROM \"pass\" WHERE project = 'demo' AND result = 'refused' ORDER BY rowid")]
        self.assertEqual(len(refused), 2)
        now = int(time.time())
        for identifier, age in zip(refused, (150, 90)):
            connection.execute('UPDATE "pass" SET started = ? WHERE id = ?', (now - age, identifier))
        connection.commit()
        connection.close()
        for _ in range(2):
            code, output = self.run_pass(project)
            self.assertEqual(code, 0, output)
        waited = [row[0] for row in self.passes("waited_seconds", "project = 'demo' AND result = 'green'")]
        self.assertIsNotNone(waited[0], "no waiting time given")
        self.assertTrue(150 <= waited[0] <= 165, waited)
        self.assertEqual(waited[1], 0)

    def test_waiting_time_unknown_without_a_lock(self):
        project = self.make_project("free", {"unit": "echo ok"}, heavy_lock=None)
        code, output = self.run_pass(project)
        self.assertEqual(code, 0, output)
        self.assertEqual(self.passes("waited_seconds"), [(None,)])

    def test_holder_killed(self):
        pid_file, quick = self.tmp / "suite.pid", self.tmp / "quick"
        project = self.make_project("demo", {
            "unit": f"if [ -f '{quick}' ]; then echo ok; else echo $$ > '{pid_file}'; exec sleep 30; fi"})
        holder = self.start(project)
        self.wait_for(lambda: pid_file.exists() and pid_file.read_text().strip(), "the suite of the holder")
        code, output = self.run_pass(self.make_project("witness", {"unit": "echo ok"}))
        self.assertEqual(code, 75, "the place was not held before the kill: " + output)
        os.kill(holder.pid, signal.SIGKILL)
        holder.wait(timeout=10)
        quick.touch()
        time.sleep(1)
        os.kill(int(pid_file.read_text()), 0)   # the suite of the killed launcher is still alive
        code, output = self.run_pass(project)
        self.assertEqual(code, 0, output)

    def test_named_suites_and_no_lock(self):
        holder = self.held_by(self.waiting_project("first"))
        named = self.make_project("second", {"unit": "echo ok"})
        code, output = self.run_pass(named)
        self.assertEqual(code, 75, "the place is not held: " + output)
        code, output = self.run_pass(named, "unit")
        self.assertEqual(code, 0, output)
        code, output = self.run_pass(self.make_project("third", {"unit": "echo ok"}, heavy_lock=None))
        self.assertEqual(code, 0, output)
        self.release.touch()
        self.finish(holder)

    def test_place_that_cannot_be_checked(self):
        closed = self.tmp / "closed"
        closed.mkdir(mode=0o500)
        self.addCleanup(closed.chmod, 0o700)
        marker = self.tmp / "ran"
        for label, folder in {"not writable": closed, "under a folder not writable": closed / "lock"}.items():
            with self.subTest(label):
                project = self.make_project("demo", {"unit": f"touch '{marker}'; echo ok"}, heavy_lock=str(folder))
                code, output = self.run_pass(project)
                self.assertEqual(code, 2, output)
                self.assertIn(CANNOT, output.splitlines())
                self.assertFalse(marker.exists(), "a suite started")

    def test_wrong_lock_settings(self):
        marker = self.tmp / "ran"
        cases = {"relative lock": ({"heavy_lock": "locks"}, None, "launcher.heavy_lock")}
        for value in (0, "2", True):
            cases[f"places {value!r}"] = ({}, {"heavy_computations": value}, "rhythm.heavy_computations")
        for label, (launcher, rhythm, key) in cases.items():
            with self.subTest(label):
                project = self.make_project("demo", {"unit": f"touch '{marker}'; echo ok"}, rhythm=rhythm, **launcher)
                code, output = self.run_pass(project)
                self.assertEqual(code, 2, output)
                self.assertIn(key, output)
                self.assertFalse(marker.exists(), "a suite started")


if __name__ == "__main__":
    unittest.main()
