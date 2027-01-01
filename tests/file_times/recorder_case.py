"""What the two test files of tools/file_times.py share: a fictitious project, a record, and a python3 that logs its arguments."""
import json
import os
import shlex
import sqlite3
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "run_suites"))
from project_case import WORKSHOP, ProjectCase  # noqa: E402

RECORDER = WORKSHOP / "tools" / "file_times.py"


def module(*methods, imports=""):
    """A unittest module with one class `Case`; each method is (name, body)."""
    body = "".join(f"    def {name}(self):\n" + textwrap.indent(text, " " * 8) + "\n" for name, text in methods)
    return f"import os\nimport time\nimport unittest\n{imports}\n\nclass Case(unittest.TestCase):\n" + body


class RecorderCase(ProjectCase):
    def setUp(self):
        super().setUp()
        self.records = self.tmp / "records"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.calls_log = self.tmp / "calls.log"
        self.shim("python3")
        (self.bin / "python3.15").symlink_to(sys.executable)
        self.environment["PATH"] = os.pathsep.join([str(self.bin), "/usr/bin", "/bin", "/usr/sbin", "/sbin"])

    def shim(self, name, before="", target=sys.executable):
        """A program `name` on the PATH that writes one line of its arguments, then runs `target` with them."""
        path = self.bin / name
        path.write_text("#!/bin/sh\n"
                        f"{{ printf '{name}'; printf '\\037%s' \"$@\"; printf '\\n'; }} >> {shlex.quote(str(self.calls_log))}\n"
                        f"{before}\nexec {shlex.quote(str(target))} \"$@\"\n", encoding="utf-8")
        path.chmod(0o755)

    def calls(self, *words):
        """The logged calls that hold one of these words in an argument, each as [program, argument, ...]."""
        if not self.calls_log.exists():
            return []
        found = [line.split("\x1f") for line in self.calls_log.read_text(encoding="utf-8").splitlines()]
        return [call for call in found if any(word in argument for word in words for argument in call)]

    def declare(self, command, name="unit", timeout=60):
        self.add(f"tests/{name}/present.txt", "x\n")
        suite = {"name": name, "folder": f"tests/{name}", "command": command}
        content = {"launcher": {"timeout": timeout, "records": str(self.records), "project": "demo", "suites": [suite]}}
        self.add("workshop.json", json.dumps(content) + "\n")

    def rows(self, sql, *values):
        database = self.records / "runs.sqlite3"
        self.assertTrue(database.is_file(), "no record")
        connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True, timeout=10)
        try:
            connection.row_factory = sqlite3.Row
            return [dict(row) for row in connection.execute(sql, values)]
        finally:
            connection.close()

    def last_run(self):
        return self.rows("SELECT * FROM suite_run ORDER BY id DESC LIMIT 1")[0]

    def file_names(self, run):
        """The names of the test files timed for this run."""
        found = self.rows("SELECT file FROM file_time WHERE suite_run_id = ?", run["id"])
        return sorted(os.path.basename(row["file"]) for row in found)

    def suite_line(self, result, name="unit"):
        found = [line for line in result.stdout.splitlines() if line.startswith(f"{name} (shell)")]
        self.assertEqual(len(found), 1, result.stdout + result.stderr)
        return found[0]
