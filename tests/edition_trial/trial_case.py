"""The throwaway world of the edition trial tests: an invented edition, an invented project and invented commands."""
import fcntl
import hashlib
import importlib.util
import json
import os
import pty
import signal
import subprocess
import sys
import tempfile
import termios
import time
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "tools"
TOOL = TOOLS / "edition_trial.py"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
DONE = "demo: 3 steps played"
EDITION = {"README.md": "Kites\n", "install.sh": "#!/bin/sh\necho installed kites\n"}
GREEN = "edition_trial: green: install green, demo green"

# The invented command: `step <name>` does what world.json says for this name and keeps what it saw.
STEP = '''import json, os, signal, subprocess, sys, time
from pathlib import Path
root = Path(sys.argv[0]).resolve().parent.parent
world = json.loads((root / "world.json").read_text(encoding="utf-8"))
name = sys.argv[1]
do = world.get(name, {})
seen = {"cwd": os.getcwd(), "home": os.environ.get("HOME"), "stdin": sys.stdin.read(),
        "result_present": (root / "result.json").exists()}
if (root / "server.pid").exists():
    try:
        os.kill(int((root / "server.pid").read_text()), 0)
        seen["server_alive"] = True
    except ProcessLookupError:
        seen["server_alive"] = False
with open(root / (name + ".seen"), "a", encoding="utf-8") as sink:
    sink.write(json.dumps(seen) + "\\n")
print("output of " + name, flush=True)
print("warning of " + name, file=sys.stderr, flush=True)
if do.get("server"):
    server = subprocess.Popen([sys.executable, "-c",
                               "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(120)"])
    (root / "server.pid").write_text(str(server.pid))
    time.sleep(0.5)
if do.get("tty"):
    try:
        with open("/dev/tty", "r+b", buffering=0) as terminal:
            terminal.write(b"password: ")
            terminal.readline()
    except OSError:
        sys.exit(1)
if do.get("change_copy"):
    Path("README.md").write_text("changed by the install\\n")
    Path("left.txt").write_text("left\\n")
if do.get("read_only"):
    Path("sealed/deeper").mkdir(parents=True)
    Path("sealed/deeper/kite").write_text("kite\\n")
    for folder in ("sealed/deeper", "sealed"):
        os.chmod(folder, 0o500)
if do.get("link_out"):
    os.symlink(root / "outside", "way-out")
if do.get("lock_scratch"):   # the parent of the trial folder: the folder can no longer be removed from it
    os.chmod(root / "caller-tmp", 0o500)
if do.get("hang"):
    (root / (name + ".hanging")).write_text(str(os.getpid()))
    time.sleep(120)
for line in do.get("say", []):
    print(line, flush=True)
sys.exit(do.get("code", 0))
'''


def publication():
    """The real publish_release.py: the spec takes its definition of the fingerprint."""
    spec = importlib.util.spec_from_file_location("publish_release_for_trial", TOOLS / "publish_release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class TrialCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.world = Path(folder.name).resolve()
        self.project, self.edition = self.world / "project", self.world / "edition"
        self.bin, self.scratch = self.world / "bin", self.world / "caller-tmp"
        self.result = self.world / "result.json"
        for path in (self.project, self.edition, self.bin, self.scratch, self.world / "caller-home"):
            path.mkdir()
        for name, content in EDITION.items():
            (self.edition / name).write_text(content, encoding="utf-8")
        (self.edition / "install.sh").chmod(0o755)
        step = self.bin / "step"
        step.write_text(f"#!{sys.executable} -B\n" + STEP, encoding="utf-8")
        step.chmod(0o755)
        self.addCleanup(self.kill_leftovers)
        self.behave()
        self.configure()

    # --- Fixtures ---

    def behave(self, **steps):
        """What each invented command does; the demo prints its last line unless said otherwise."""
        steps.setdefault("demo", {"say": [DONE]})
        (self.world / "world.json").write_text(json.dumps(steps), encoding="utf-8")

    def settings(self, **changes):
        """The section edition_trial; a key given None is left out."""
        step = str(self.bin / "step")
        section = {"install": [step, "install"], "demo": [step, "demo"], "demo_done": DONE,
                   "path": f"{self.bin}:/usr/bin:/bin", "time_limit": 20, **changes}
        return {key: value for key, value in section.items() if value is not None}

    def configure(self, **changes):
        (self.project / "workshop.json").write_text(json.dumps({"edition_trial": self.settings(**changes)}), encoding="utf-8")

    def with_clean(self, **changes):
        self.configure(clean=[str(self.bin / "step"), "clean"], **changes)

    def former_result(self):
        self.result.write_text(json.dumps({"commit": COMMIT, "edition": "former", "verdict": "green"}), encoding="utf-8")

    # --- The command under test ---

    def arguments(self, **changes):
        options = {"root": self.project, "commit": COMMIT, "edition": self.edition, "result": self.result, **changes}
        return [part for key, value in options.items() if value is not None for part in (f"--{key}", str(value))]

    def command(self, *args):
        if not TOOL.is_file():
            self.fail("not written yet: tools/edition_trial.py")
        return [sys.executable, "-I", "-B", str(TOOL), *args]

    def environment(self):
        return {"PATH": "/usr/bin:/bin", "HOME": str(self.world / "caller-home"), "TMPDIR": str(self.scratch),
                "SECRET_SAMPLE": "1"}

    def trial(self, *args, **options):
        done = subprocess.run(self.command(*(args or self.arguments())), env=self.environment(), capture_output=True,
                              encoding="utf-8", timeout=90, **options)
        done.all = done.stdout + done.stderr
        return done

    def trial_from_a_terminal(self):
        """The caller holds a controlling terminal, so that only the tool can take it away from the commands."""
        command = self.command(*self.arguments())
        master, slave = pty.openpty()
        try:
            done = subprocess.run(command, env=self.environment(), stdin=slave, capture_output=True, encoding="utf-8",
                                  timeout=90, start_new_session=True,
                                  preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        finally:
            os.close(master)
            os.close(slave)
        done.all = done.stdout + done.stderr
        return done

    def interrupted(self, number):
        """Start a trial, send the signal once the demo hangs, and return the finished process."""
        process = subprocess.Popen(self.command(*self.arguments()), env=self.environment(), stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                                   start_new_session=True)
        self.addCleanup(self.kill_group, process)
        end = time.monotonic() + 30
        while not (self.world / "demo.hanging").exists():
            if process.poll() is not None or time.monotonic() > end:
                self.kill_group(process)
                self.fail("the demo was never reached: " + process.communicate()[0])
            time.sleep(0.05)
        process.send_signal(number)
        process.communicate(timeout=30)
        return process

    # --- Clean-up of a faulty tool ---

    @staticmethod
    def kill_group(process):
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)

    def kill_leftovers(self):
        for name in ("server.pid", "demo.hanging", "clean.hanging"):
            path = self.world / name
            if path.exists() and alive(int(path.read_text())):
                os.kill(int(path.read_text()), signal.SIGKILL)

    # --- What is seen ---

    def seen(self, name):
        path = self.world / (name + ".seen")
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def snapshot(self):
        return {str(p.relative_to(self.edition)): (hashlib.sha256(p.read_bytes()).hexdigest(), os.access(p, os.X_OK))
                for p in self.edition.rglob("*") if p.is_file()}

    def written(self):
        return json.loads(self.result.read_text(encoding="utf-8"))

    def fingerprint(self):
        module = publication()
        return module.fingerprint(module.edition_files(self.edition))

    def expect(self, done, code, last, verdict):
        """Code, last line and result file of a trial that was played."""
        self.assertEqual(done.returncode, code, done.all)
        self.assertEqual(done.stdout.strip().splitlines()[-1], last, done.all)
        self.assertEqual(self.written(), {"commit": COMMIT, "edition": self.fingerprint(), "verdict": verdict})
        self.assertEqual(list(self.scratch.iterdir()), [], "the folder of the trial remains")
