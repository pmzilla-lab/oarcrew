"""What the tests of the check of main share: a fictitious project whose main is at G, a green commit, and a fake suites command.

The fake suites command notes each call, then does what the next entry of a plan says: runs commands, writes rows in the record of
test runs with tools/test_runs.py, and returns a code or ends on a signal. No network, no real wait.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ticket_life"))
import harness  # noqa: E402

LIMIT = 30
RED_REF = "refs/after-push/last-red"
GREEN_REF = "refs/ticket-life/last-green-pass"

SUITES = r'''import json, os, signal, subprocess, sys, tempfile
from pathlib import Path
base, repo, recorder = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
calls, plan = base / "calls.jsonl", base / "plan.json"
done = len(calls.read_text().splitlines()) if calls.exists() else 0
steps = json.loads(plan.read_text()) if plan.exists() else []
step = steps[done] if done < len(steps) else {}
git = lambda *args: subprocess.run(["git", "-C", *args], check=True, capture_output=True, text=True, timeout=20).stdout.strip()
writes = base / "tracker" / "writes.jsonl"
with calls.open("a") as stream:
    stream.write(json.dumps({"commit": git(".", "rev-parse", "HEAD"), "trigger": os.environ.get("RUN_SUITES_TRIGGER"),
                             "worktrees": git(repo, "worktree", "list", "--porcelain"),
                             "writes": writes.read_text() if writes.exists() else ""}) + "\n")
for command in step.get("run", []):
    subprocess.run(command, check=True, capture_output=True, timeout=20)
for index, (suite, result) in enumerate(step.get("record", [])):
    subprocess.run([sys.executable, "-I", "-B", recorder, str(base), os.getcwd(), f"call{done}", suite, result], check=True, timeout=20)
if step.get("signal"):
    os.kill(os.getpid(), getattr(signal, step["signal"]))
sys.exit(step.get("code", 0))
'''

# One row of the record, written by the real tool: result is green, assertion, error or timeout.
RECORDER = r'''import subprocess, sys
from pathlib import Path
base, root, launch, suite, result = sys.argv[1:]
base = Path(base)
args = [sys.executable, "-I", "-B", str(base / "test_runs.py"), "record", "--records", str(base / "records"), "--root", root,
        "--project", "demo", "--launcher", "fake", "--pass", launch, "--kind", "full", "--suite", suite, "--seconds", "1"]
if result == "green":
    args += ["--result", "green", "--code", "0"]
else:
    output = base / "output.txt"
    kind = {"assertion": "FAIL", "error": "ERROR"}.get(result, "FAIL")
    output.write_text("=" * 70 + f"\n{kind}: test_a (m.Case.test_a)\n" + "-" * 70 + "\nAssertionError: no\n\nRan 1 test in 0.1s\n")
    args += ["--result", "timeout" if result == "timeout" else "red", "--code", "1", "--output", str(output)]
printed = subprocess.run(args, check=True, capture_output=True, text=True, timeout=20).stdout
sys.exit(0 if printed.startswith("recorded: ") else printed)
'''

# The tool with a clock that only a wait moves: a wait of a second or more is noted and takes no time.
FAKE_CLOCK = r'''import runpy, subprocess, sys, time
from pathlib import Path
waits, now, sleep, monotonic, wall = Path(sys.argv.pop(1)), [0.0], time.sleep, time.monotonic, time.time
def fake(seconds):
    if seconds < 1:
        return sleep(seconds)
    with waits.open("a") as stream:
        stream.write(f"{seconds}\n")
    now[0] += seconds
    if now[0] > 3600:
        sys.exit("the wait never ends")
time.sleep, time.monotonic, time.time = fake, lambda: monotonic() + now[0], lambda: wall() + now[0]
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name="__main__")
'''


class CheckCase(harness.Project):
    def setUp(self):
        super().setUp()
        self.env.update(TZ="UTC", GIT_AUTHOR_NAME="Zed Invented")
        shutil.copy(harness.WORKSHOP / "tools" / "test_runs.py", self.repo / "tools" / "test_runs.py")
        # A copy kept outside the project, for the fake suites: a test may remove or damage what the project holds.
        shutil.copy(harness.WORKSHOP / "tools" / "test_runs.py", self.base / "test_runs.py")
        (self.base / "suites.py").write_text(SUITES, encoding="utf-8")
        (self.base / "recorder.py").write_text(RECORDER, encoding="utf-8")
        content = self.read_settings()
        content["ticket_life"]["suites_command"] = [sys.executable, str(self.base / "suites.py"), str(self.base), str(self.repo),
                                                    str(self.base / "recorder.py")]
        content["launcher"] = {"records": str(self.base / "records"), "project": "demo"}
        self.settings(content)
        self.g = self.commit(self.repo, "settings")
        self.git(self.repo, "push", "--quiet", "origin", "main")
        self.passed(self.g)

    # Settings and plan

    def set(self, section, **values):
        content = self.read_settings()
        for name, value in values.items():
            if value is None:
                content[section].pop(name, None)
            else:
                content[section][name] = value
        self.settings(content)

    def plan(self, *steps):
        """What the next calls of the fake suites do, counted from now."""
        (self.base / "plan.json").write_text(json.dumps([{}] * len(self.calls()) + list(steps)), encoding="utf-8")

    def calls(self):
        path = self.base / "calls.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def commits_run(self):
        return [call["commit"] for call in self.calls()]

    # Git

    def ref(self, name):
        return self.git(self.repo, "for-each-ref", "--format=%(objectname)", name)

    def dated(self, day_time):
        return {**self.env, "GIT_COMMITTER_DATE": day_time}

    def prepare(self, key, message=None):
        """A ticket in Code and a branch with its one commit; returns (branch, commit)."""
        self.ticket(key, "Code")
        branch = f"feat/{key.lower()}"
        path = self.worktree(branch, message or f"{key} zzsubject", start=self.git(self.repo, "for-each-ref", "--format=%(refname)", harness.MAIN_REF))
        return branch, self.git(path, "rev-parse", "HEAD")

    def push_of(self, branch, when=None):
        self.git(self.repo, "push", "--quiet", "origin", f"{branch}:main", env=self.dated(when) if when else None)

    def push(self, key, when=None):
        """The work of `key` pushed to main, the end of the push not run; returns the commit."""
        branch, tip = self.prepare(key)
        self.push_of(branch, when)
        return tip

    def pushed_command(self, branch):
        """The command that tells the tickets of a push, to run from the fake suites."""
        return [sys.executable, "-I", "-B", str(self.repo / "tools" / "ticket_life.py"), "pushed", "--branch", branch,
                "--from", self.head_of_main(), "--to", self.git(self.repo, "rev-parse", branch)]

    # The record of test runs

    def recorded(self, commit, suite, result, launch, modified=False):
        """A run of `suite` on `commit`, made before the check, in a tree of that commit."""
        tree = self.base / "recorded"
        self.git(self.repo, "worktree", "add", "--quiet", "--detach", str(tree), commit)
        if modified:
            (tree / "app.txt").write_text("changed, not committed\n", encoding="utf-8")
        subprocess.run([sys.executable, "-I", "-B", str(self.base / "recorder.py"), str(self.base), str(tree), launch, suite, result],
                       env=self.env, check=True, capture_output=True, timeout=LIMIT)
        self.git(self.repo, "worktree", "remove", "--force", str(tree))

    # The tool

    def after_push(self, *args, env=None, clock=False):
        head = [sys.executable, "-I", "-B"]
        if clock:
            head += ["-c", FAKE_CLOCK, str(self.base / "waits.txt")]
        return subprocess.run([*head, str(self.repo / "tools" / "after_push.py"), *args], env={**self.env, **(env or {})},
                              cwd=self.base, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=LIMIT)

    def run_code(self, code, *args, **options):
        run = self.after_push(*args, **options)
        self.assertEqual(run.returncode, code, run.stdout + run.stderr)
        return run.stdout + run.stderr

    def check(self, *args, code=0, **options):
        return self.run_code(code, "check", *args, **options)

    def state(self, code=0):
        return self.run_code(code, "state").splitlines()

    def done(self, key, tip):
        """The end of the push of the branch of `key`, already pushed; `start` is the parent of its commit."""
        start = self.git(self.repo, "rev-parse", f"{tip}^")
        return self.run_code(0, "done", "--branch", f"feat/{key.lower()}", "--ticket", key, "--from", start, "--to", tip)

    def waits(self):
        path = self.base / "waits.txt"
        return [float(line) for line in path.read_text().split()] if path.exists() else []
