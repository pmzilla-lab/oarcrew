"""Synthetic records and a reader of the page. Each test runs tools/test_dashboard.py as a program."""
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from html.parser import HTMLParser
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(TOOLS))
import test_runs  # noqa: E402  (the schema of the record and the start time of a process)

DAY = 86400
RECENT, EARLIER = 1, 20
HEADINGS = ["How many reds, and is it getting better?", "What caused them?", "Which needs are candidates?",
            "What ran again on the same code?", "What takes the most time?"]
REDS, CAUSES, NEEDS, AGAIN, SLOW = HEADINGS


class Section:
    def __init__(self, heading):
        self.heading, self.paragraphs, self.tables = heading, [], []

    @property
    def answer(self):
        return self.paragraphs[0]

    def rows(self, table=0):
        """The lines of a table, without its header line."""
        return [row for row, header in self.tables[table] if not header]

    def columns(self, table=0):
        return [row for row, header in self.tables[table] if header][0]


class Page(HTMLParser):
    """Title, header line, sections by heading, and the visible blocks in order."""

    def __init__(self, source):
        super().__init__()
        self.source, self.sections, self.blocks, self.headings, self.policies = source, {}, [], [], []
        self.captions = 0
        self._text, self._row, self._section, self._hidden = None, None, None, 0
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and (attrs.get("http-equiv") or "").lower() == "content-security-policy":
            self.policies.append(attrs.get("content") or "")
        if tag in ("style", "title"):
            self._hidden += 1
        elif tag == "table" and self._section:
            self._section.tables.append([])
        elif tag == "tr":
            self._row = []
        elif re.fullmatch(r"h[1-6]|p|td|th|caption", tag):
            self._text = []

    def handle_data(self, data):
        if self._hidden:
            return
        if self._text is not None:
            self._text.append(data)
        elif data.strip():
            self.blocks.append(" ".join(data.split()))

    def handle_endtag(self, tag):
        if tag in ("style", "title"):
            self._hidden -= 1
            return
        if tag == "tr" and self._row is not None:
            if self._section and self._section.tables:
                header = bool(self._row) and all(head for _, head in self._row)
                self._section.tables[-1].append(([cell for cell, _ in self._row], header))
            self._row = None
            return
        if self._text is None or not re.fullmatch(r"h[1-6]|p|td|th|caption", tag):
            return
        text, self._text = " ".join("".join(self._text).split()), None
        self.blocks.append(text)
        if tag[0] == "h":
            self.headings.append(text)
            self._section = self.sections.setdefault(text, Section(text)) if text in HEADINGS else None
        elif tag == "p" and self._section:
            self._section.paragraphs.append(text)
        elif tag == "caption":
            self.captions += 1
        elif tag in ("td", "th") and self._row is not None:
            # A body line may start with a header cell: a header line is a line of header cells only.
            self._row.append((text, tag == "th"))

    @property
    def text(self):
        return "\n".join(self.blocks)


class DashboardCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.records = Path(temporary.name).resolve()
        self.now = time.time()
        self._passes = 0
        self.files_table = True

    # The record

    def connect(self):
        database = self.records / test_runs.DATABASE
        new = not database.exists()
        connection = sqlite3.connect(database, isolation_level=None)
        if new:
            for statement in test_runs.SCHEMA:
                connection.execute(statement)
            if self.files_table:
                connection.execute(test_runs.FILE_TIME)
            connection.execute(f"PRAGMA user_version = {test_runs.FORMAT}")
        return connection

    def run_of(self, suite="a", result="green", days=RECENT, seconds=60.0, cause=None, branch="main", ticket=None,
               commit=None, changes="none", failed=(), files=(), project="demo", pid=None, pid_started=None,
               not_recorded=None, output_file=None):
        """One pass holding one suite run; "commit" left out is a commit of its own."""
        connection = self.connect()
        self._passes += 1
        name = f"p{self._passes}"
        # The runs of one day keep the order in which they are written.
        started = int(self.now - days * DAY + self._passes)
        test_runs.insert(connection, "pass", {
            "id": name, "project": project, "launcher": "synthetic", "branch": branch, "ticket": ticket,
            "commit_id": commit or f"commit-{self._passes}", "changes": changes, "started": started,
            "not_recorded": not_recorded})
        number = test_runs.insert(connection, "suite_run", {
            "pass_id": name, "suite": suite, "started": started, "seconds": seconds, "result": result, "cause": cause,
            "pid": pid, "pid_started": pid_started, "output_file": output_file})
        for test in failed:
            test_runs.insert(connection, "failing_test", {"suite_run_id": number, "test": test, "exception": "AssertionError"})
        for file, duration in files:
            test_runs.insert(connection, "file_time", {
                "suite_run_id": number, "file": file, "tests": 1, "seconds": duration, "result": "ok"})
        connection.close()

    def red(self, suite="a", seconds=600.0, cause="assertion", **more):
        self.run_of(suite, "red", seconds=seconds, cause=cause, **more)

    def old_run(self, suite="old"):
        """The first run of the project, 40 days old, so that the record covers both periods."""
        self.run_of(suite, days=40)

    # The command

    def command(self, *args, project="demo"):
        line = [sys.executable, "-I", "-B", str(TOOLS / "test_dashboard.py"), "--records", str(self.records)]
        if project is not None:
            line += ["--project", project]
        return subprocess.run(line + list(args), capture_output=True, text=True, timeout=30)

    @property
    def path(self):
        return self.records / "dashboard-demo.html"

    def page(self, *args):
        result = self.command(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, f"dashboard: {self.path}\n")
        return Page(self.path.read_text(encoding="utf-8"))
