"""Requirement "The running suite is shown with its usual duration".

    python3 -I -B -m unittest discover -s tests/run_suites -p test_running_suite.py -q

One test per scenario; the median itself is in tests/test_runs/test_usual.py.
"""
import os
import re
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lock_case import LockCase  # noqa: E402

OVER = "run_suites: over its usual duration: "


class RunningSuite(LockCase):
    def green_runs(self, project, suite, *seconds, result="green"):
        for number, value in enumerate(seconds):
            done = subprocess.run(
                [sys.executable, "-I", "-B", str(self.tools / "test_runs.py"), "record", "--records", str(self.records),
                 "--root", str(project), "--project", "demo", "--launcher", "other", "--pass", f"{suite}-{result}-{number}",
                 "--suite", suite, "--result", result, "--seconds", str(value)],
                env=self.environment, capture_output=True, encoding="utf-8", timeout=30)
            self.assertIn("recorded: ", done.stdout, done.stderr)

    def watched(self, project):
        """Starts a full pass whose output goes to a file, so that it can be read while the suites run."""
        self.log = self.tmp / "output"
        with self.log.open("wb") as handle:
            process = subprocess.Popen(
                ["/bin/bash", str(self.tools / "run_suites.sh")], cwd=project, env=self.environment,
                stdin=subprocess.DEVNULL, stdout=handle, stderr=subprocess.STDOUT, start_new_session=True)
        self.processes.append(process)
        return process

    def lines(self):
        return self.log.read_text(encoding="utf-8", errors="replace").splitlines()

    def found(self, start):
        return [line for line in self.lines() if line.startswith(start)]

    def whole_pass(self, project):
        process = self.watched(project)
        process.wait(timeout=60)
        return process.returncode, self.lines()

    def test_usual_duration_known(self):
        project = self.make_project("demo", {"first": "echo ok", "long": self.waiting_command(), "last": "echo ok"})
        self.green_runs(project, "long", 1700, 1750, 1800)
        self.green_runs(project, "long", 60, result="red")
        before = time.strftime("%H:%M:%S")
        process = self.watched(project)
        self.wait_for((self.tmp / "long.started").exists, "the suite long")
        self.wait_for(lambda: self.found("run_suites: running 2/3: "), "the line of the start of long", 5)
        line = self.found("run_suites: running 2/3: ")[0]
        match = re.fullmatch(r"run_suites: running 2/3: long, since (\d\d:\d\d:\d\d), usual duration 29 min 10 s", line)
        self.assertIsNotNone(match, line)
        after = time.strftime("%H:%M:%S")
        if before <= after:   # not across midnight
            self.assertTrue(before <= match.group(1) <= after, line)
        self.release.touch()
        self.assertEqual(process.wait(timeout=60), 0, self.lines())

    def waiting_command(self):
        return (f"touch '{self.tmp / 'long.started'}'; i=0; while [ ! -f '{self.release}' ] && [ $i -lt 300 ]; "
                "do sleep 0.1; i=$((i+1)); done; echo ok")

    def slow(self, usual, lasts, **launcher):
        project = self.make_project("demo", {"slow": f"sleep {lasts}"}, **launcher)
        if not (self.records / "runs.sqlite3").exists():
            self.green_runs(project, "slow", usual, usual, usual)
        return project

    def assert_start_said(self, lines, usual):
        started = [line for line in lines if line.startswith("run_suites: running 1/1: slow, since ")]
        self.assertEqual(len(started), 1, lines)
        self.assertTrue(started[0].endswith(f", usual duration {usual}"), started[0])

    def test_overrun(self):
        # A suite that prints nothing is red for the launcher: one line at the end makes it green.
        project = self.slow(2, "12; echo ok")
        process = self.watched(project)
        self.wait_for(lambda: self.found("run_suites: running 1/1: slow"), "the line of the start", 10)
        began = time.monotonic()
        self.wait_for(lambda: self.found(OVER), "the line of the overrun", 11)
        said = time.monotonic() - began
        self.assertTrue(6.5 <= said <= 9.5, said)
        self.assertEqual(process.wait(timeout=60), 0, self.lines())
        over = self.found(OVER)
        self.assertEqual(len(over), 1, over)
        self.assertRegex(over[0], "^" + OVER + r"slow, .*\d+ s")
        self.assertIn("usual 2 s", over[0])
        self.assertIn("limit 60 s", over[0])
        self.assertRegex(over[0], "output")

    def test_within_the_usual_duration(self):
        code, lines = self.whole_pass(self.slow(2, "4; echo ok"))
        self.assertEqual(code, 0, lines)
        self.assert_start_said(lines, "2 s")
        self.assertNotIn("over its usual duration", "\n".join(lines))

    def test_overrun_factor_set(self):
        code, lines = self.whole_pass(self.slow(4, "11; echo ok", overrun_factor=3))
        self.assertEqual(code, 0, lines)
        self.assert_start_said(lines, "4 s")
        self.assertNotIn("over its usual duration", "\n".join(lines))
        (self.records / "runs.sqlite3").unlink()   # the same three runs again, without the longer one just made
        code, lines = self.whole_pass(self.slow(4, "11; echo ok"))
        self.assertEqual(code, 0, lines)
        self.assertEqual(len([line for line in lines if line.startswith(OVER)]), 1, lines)

    def test_wrong_overrun_factor(self):
        marker = self.tmp / "ran"
        for value in (1, "1.5", True):
            with self.subTest(value=value):
                project = self.make_project("demo", {"unit": f"touch '{marker}'; echo ok"}, overrun_factor=value)
                code, lines = self.whole_pass(project)
                self.assertEqual(code, 2, lines)
                self.assertIn("launcher.overrun_factor", "\n".join(lines))
                self.assertFalse(marker.exists(), "a suite started")

    def test_usual_duration_unknown(self):
        for label in ("no green run", "no record", "damaged file"):
            with self.subTest(label):
                options = {"records": "none"} if label == "no record" else {}
                # 6 s: over 5 s, so that a launcher that flagged without a usual duration would show it.
                project = self.make_project("demo", {"slow": "sleep 6; echo ok"}, **options)
                if label == "damaged file":
                    self.records.mkdir(mode=0o700, exist_ok=True)
                    (self.records / "runs.sqlite3").write_bytes(b"not a database\n" * 100)
                code, lines = self.whole_pass(project)
                self.assertEqual(code, 0, lines)
                self.assert_start_said(lines, "unknown")
                self.assertTrue(any(line.endswith("usual duration unknown") for line in lines), lines)
                self.assertNotIn("over its usual duration", "\n".join(lines))

    def alive(self, session):
        found = []
        for line in subprocess.run(["/bin/ps", "-axo", "pid=,stat="], capture_output=True, encoding="utf-8",
                                   timeout=30).stdout.splitlines():
            pid, state = line.split()[:2]
            try:
                if not state.startswith("Z") and os.getsid(int(pid)) == session:
                    found.append(int(pid))
            except (ProcessLookupError, PermissionError):
                pass
        return found

    def test_launcher_interrupted(self):
        project = self.make_project("demo", {"slow": self.waiting_command()})
        self.green_runs(project, "slow", 2)
        process = self.watched(project)
        self.wait_for((self.tmp / "long.started").exists, "the suite slow")
        self.wait_for(lambda: self.found("run_suites: running 1/1: slow"), "the line of the start", 5)
        process.send_signal(signal.SIGTERM)
        time.sleep(5)   # the delay of the scenario
        process.poll()
        self.assertEqual(self.alive(process.pid), [])
        printed = self.lines()
        time.sleep(3)
        self.assertEqual(self.lines(), printed)


if __name__ == "__main__":
    unittest.main()
