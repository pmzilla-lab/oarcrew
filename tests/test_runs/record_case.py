"""What the test files of tools/test_runs.py share: a fictitious project in Git, a record folder outside it, and the calls.

Every call of the tool goes through a small patch of the load and of the number of cores, so that a busy test machine
never changes the cause of a red. Synthetic data, temporary folders, no network.
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
TOOL = WORKSHOP / "tools" / "test_runs.py"
# The tool reads the load with os.getloadavg and the cores with os.cpu_count or os.process_cpu_count.
CALM_MACHINE = (
    "import os, runpy, sys\n"
    "load = float(sys.argv.pop(1))\n"
    "os.getloadavg = lambda: (load, load, load)\n"
    "os.cpu_count = os.process_cpu_count = lambda: 8\n"
    "sys.argv.pop(0)\n"
    "runpy.run_path(sys.argv[0], run_name='__main__')\n"
)


class RecordCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.project = self.tmp / "project"
        self.records = self.tmp / "records"
        self.scratch = self.tmp / "scratch"
        self.bin = self.tmp / "bin"
        for path in (self.project, self.scratch, self.bin, self.tmp / "home"):
            path.mkdir()
        (self.bin / "python3.15").symlink_to(sys.executable)
        (self.bin / "python3").symlink_to(sys.executable)
        self.env = {"PATH": os.pathsep.join([str(self.bin), "/usr/bin", "/bin", "/usr/sbin", "/sbin"]),
                    "HOME": str(self.tmp / "home"), "TMPDIR": str(self.scratch), "LANG": "en_US.UTF-8",
                    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "A",
                    "GIT_AUTHOR_EMAIL": "a@example.invalid", "GIT_COMMITTER_NAME": "A",
                    "GIT_COMMITTER_EMAIL": "a@example.invalid"}
        self.outputs = 0
        self.git("init", "--quiet", "-b", "feature-a")
        self.add("app.txt", "A\n")
        self.commit("A")

    # Project

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.project), *args], env=self.env, check=True, capture_output=True,
                              text=True, timeout=30).stdout.strip()

    def add(self, name, content):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "--quiet", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    # The launcher of Oarcrew

    def declare(self, *suites, timeout=60, **launcher):
        """`suites`: (name, command). Each gets a folder with one file; the settings are committed."""
        declared = []
        for name, command in suites:
            self.add(f"tests/{name}/present.txt", "x\n")
            declared.append({"name": name, "folder": f"tests/{name}", "command": command})
        content = {"timeout": timeout, "records": str(self.records), "project": "demo", "suites": declared, **launcher}
        self.add("workshop.json", json.dumps({"launcher": content}) + "\n")
        return self.commit("settings")

    def launcher_args(self, *names):
        return ["/bin/bash", str(WORKSHOP / "tools" / "run_suites.sh"), *names]

    def launch(self, *names, code=None, root=None):
        result = subprocess.run(self.launcher_args(*names), cwd=root or self.project, env=self.env, capture_output=True,
                                encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=120)
        if code is not None:
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    # The tool

    def tool(self, *args, load=1.0, timeout=60, before=""):
        """`before`: code run in the process of the tool, ahead of it."""
        return subprocess.run([sys.executable, "-I", "-B", "-c", before + CALM_MACHINE, str(load), str(TOOL), *args], cwd=self.tmp,
                              env=self.env, capture_output=True, encoding="utf-8", errors="replace",
                              stdin=subprocess.DEVNULL, timeout=timeout)

    def base_args(self, pass_id, records=None, launcher="other"):
        return ["record", "--records", str(records or self.records), "--root", str(self.project), "--project", "demo",
                "--launcher", launcher, "--pass", pass_id]

    def output(self, content):
        self.outputs += 1
        path = self.tmp / f"output-{self.outputs}.txt"
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return str(path)

    def record(self, pass_id, *args, load=1.0, output=None, launcher="other"):
        """A call that must be recorded; returns the number it prints."""
        extra = [] if output is None else ["--output", self.output(output)]
        result = self.tool(*self.base_args(pass_id, launcher=launcher), *args, *extra, load=load)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout.strip(), r"^recorded: \d+$", result.stderr)
        return int(result.stdout.split()[1])

    def red(self, pass_id, suite, output=None, seconds="1.0", load=1.0, code="1"):
        extra = () if code is None else ("--code", code)
        return self.record(pass_id, "--suite", suite, "--result", "red", "--seconds", seconds, *extra, output=output,
                           load=load)

    def summary(self, *args, code=0):
        result = self.tool("summary", "--records", str(self.records), *args)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout.splitlines()

    # The record

    def rows(self, sql, *values):
        database = self.records / "runs.sqlite3"
        self.assertTrue(database.is_file(), f"no record: {database} was not written")
        connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True, timeout=10)
        try:
            connection.row_factory = sqlite3.Row
            return [dict(row) for row in connection.execute(sql, values)]
        finally:
            connection.close()

    def suite_runs(self, name=None):
        found = self.rows("SELECT * FROM suite_run ORDER BY id")
        return [row for row in found if name is None or row["suite"] == name]

    def only_run(self, name):
        found = self.suite_runs(name)
        self.assertEqual(len(found), 1, found)
        return found[0]

    def passes(self):
        return self.rows('SELECT * FROM "pass" ORDER BY rowid')

    def failing(self, run):
        return [(row["test"], row["exception"])
                for row in self.rows("SELECT * FROM failing_test WHERE suite_run_id = ?", run["id"])]

    def assert_unknown(self, value):
        self.assertIn(value, (None, "", "unknown"))

    # Real unittest output

    def unittest_output(self, files, *options):
        """The text of `python -m unittest discover` on these files, and its code."""
        folder = Path(tempfile.mkdtemp(dir=self.tmp))
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8")
        result = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", str(folder), *options],
                                cwd=folder, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                timeout=60)
        return result.stdout


def case(*methods):
    """A unittest module with one class `Case`; each method is (name, body)."""
    body = "".join(f"    def {name}(self):\n        {line}\n" for name, line in methods)
    return "import unittest\n\n\nclass Case(unittest.TestCase):\n" + body


FAILS = 'self.fail("no")'
ERRORS = 'raise KeyError("k")'
PASSES = "pass"
