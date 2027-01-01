"""What the tests of the lock share: fictitious projects with one heavy lock, launches kept running, and the record."""
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_case import ProjectCase  # noqa: E402

HELD = "run_suites: another full pass holds the place: "
# A suite that says it started, then waits until the test releases it (30 s at most, so that nothing is left behind).
WAIT = "echo started > '{started}'; i=0; while [ ! -f '{release}' ] && [ $i -lt 300 ]; do sleep 0.1; i=$((i+1)); done; echo ok"


class LockCase(ProjectCase):
    def setUp(self):
        super().setUp()
        # The lock of every project here is in this temporary folder, never the one of the machine.
        self.lock = self.tmp / "lock"
        self.lock.mkdir(mode=0o700)
        self.records = self.tmp / "records"
        self.release = self.tmp / "release"
        self.processes = []
        self.addCleanup(self.stop_all)

    def stop_all(self):
        self.release.touch()
        # The engine gives each suite its own process group: everything left in the session of a launch is stopped.
        sessions = {process.pid for process in self.processes}
        for line in subprocess.run(["/bin/ps", "-axo", "pid="], capture_output=True, encoding="utf-8").stdout.split():
            try:
                if os.getsid(int(line)) in sessions:
                    os.kill(int(line), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        for process in self.processes:
            process.communicate()

    def make_project(self, name, commands, rhythm=None, **launcher):
        """A project whose suites are `commands` (name: command), with the lock and the record unless said otherwise."""
        project = self.tmp / name
        suites = []
        for suite, command in commands.items():
            (project / "tests" / suite).mkdir(parents=True, exist_ok=True)
            (project / "tests" / suite / "present.txt").write_text("x\n", encoding="utf-8")
            suites.append({"name": suite, "folder": f"tests/{suite}", "command": command})
        content = {"timeout": 60, "heavy_lock": str(self.lock), "records": str(self.records), "project": name,
                   "suites": suites, **launcher}
        content = {"launcher": {key: value for key, value in content.items() if value is not None}}
        if rhythm is not None:
            content["rhythm"] = rhythm
        (project / "workshop.json").write_text(json.dumps(content) + "\n", encoding="utf-8")
        return project

    def waiting_project(self, name, **options):
        return self.make_project(name, {"unit": WAIT.format(started=self.tmp / f"{name}.started", release=self.release)}, **options)

    def start(self, project, *names, **environment):
        process = subprocess.Popen(
            ["/bin/bash", str(self.tools / "run_suites.sh"), *names], cwd=project,
            env={**self.environment, **environment}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", start_new_session=True)
        self.processes.append(process)
        return process

    def finish(self, process):
        output = process.communicate(timeout=60)[0]
        return process.returncode, output

    def run_pass(self, project, *names, **environment):
        return self.finish(self.start(project, *names, **environment))

    def wait_for(self, condition, what, seconds=30):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if condition():
                return
            time.sleep(0.05)
        self.fail(f"not seen in {seconds} s: {what}")

    def held_by(self, project, *names, **environment):
        """Starts a pass of a waiting project and returns once its suite runs."""
        process = self.start(project, *names, **environment)
        started = self.tmp / f"{project.name}.started"
        self.wait_for(started.exists, f"the suite of {project.name}")
        return process

    def passes(self, columns, where="1"):
        connection = sqlite3.connect(self.records / "runs.sqlite3", timeout=10)
        try:
            return connection.execute(f'SELECT {columns} FROM "pass" WHERE {where} ORDER BY rowid').fetchall()
        finally:
            connection.close()
