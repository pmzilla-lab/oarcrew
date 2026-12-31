"""Temporary project with a local bare remote, the fake tracker, and the calls of tools/ticket_life.py.

A ticket is `R-<n>`: its number in the tracker is <n> and its title starts with the key. Commits carry fixed dates.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
TRACKER = Path(__file__).resolve().with_name("fake_tracker.py")
MAIN_REF = "refs/remotes/origin/main"
COPIED = ("ticket_life.py", "workshop_settings.py", "after_push.py")
# The hidden mark that starts a comment.
MARK = re.compile(r"^\s*<!--.*?-->\s*", re.S)


def number(key):
    return int(key.split("-")[1])


class Project(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.base), "LANG": "C.UTF-8", "TMPDIR": str(self.base),
                    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "A",
                    "GIT_AUTHOR_EMAIL": "a@example.invalid", "GIT_COMMITTER_NAME": "A", "GIT_COMMITTER_EMAIL": "a@example.invalid"}
        self.tracker = self.base / "tracker"
        self.tracker.mkdir()
        self.save({"date": "2026-03-01", "issues": [], "releases": []})
        self.commits = 0
        self.repo = self.base / "project"
        self.git(self.base, "init", "--quiet", "--bare", "remote.git")
        self.git(self.base, "init", "--quiet", "-b", "main", "project")
        (self.repo / "tools").mkdir()
        for name in COPIED:
            if (WORKSHOP / "tools" / name).exists():
                shutil.copy(WORKSHOP / "tools" / name, self.repo / "tools" / name)
        command = [sys.executable, str(TRACKER), str(self.tracker)]
        self.settings({"after_push": {"main_ref": MAIN_REF},
                       "ticket_life": {"read_command": [*command, "read"], "write_command": [*command, "write"],
                                       "text_check": "none"}})
        (self.repo / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
        self.commit(self.repo, "start", files={"app.txt": "start\n"})
        self.git(self.repo, "remote", "add", "origin", str(self.base / "remote.git"))
        self.git(self.repo, "push", "--quiet", "origin", "main")

    # Settings

    def read_settings(self):
        return json.loads((self.repo / "workshop.json").read_text(encoding="utf-8"))

    def settings(self, content):
        (self.repo / "workshop.json").write_text(json.dumps(content), encoding="utf-8")

    def ticket_setting(self, **values):
        """Set keys of the section ticket_life; None removes one."""
        content = self.read_settings()
        for name, value in values.items():
            if value is None:
                content["ticket_life"].pop(name, None)
            else:
                content["ticket_life"][name] = value
        self.settings(content)

    # Tracker

    def save(self, data):
        (self.tracker / "tickets.json").write_text(json.dumps(data), encoding="utf-8")

    def data(self):
        return json.loads((self.tracker / "tickets.json").read_text(encoding="utf-8"))

    def ticket(self, key, status="To do", state="open", release=None, parent=None, rank=None, reopened_at=None):
        data = self.data()
        data["issues"].append({"number": number(key), "title": f"{key} invented subject", "state": state, "status": status,
                               "milestone": {"title": release} if release else None,
                               "parent": number(parent) if parent else None, "blocked_by": [], "rank": rank, "expected": None,
                               "comments": [], "reopened_at": reopened_at, "status_changed_at": None})
        self.save(data)

    def releases(self, current=None, published=(), names=("Alpha", "Beta")):
        data = self.data()
        data["releases"] = [{"title": name, "current": name == current, "published": name in published} for name in names]
        self.save(data)

    def of(self, key):
        return next(item for item in self.data()["issues"] if item["number"] == number(key))

    def status(self, key):
        return self.of(key)["status"]

    def release(self, key):
        milestone = self.of(key)["milestone"]
        return milestone["title"] if milestone else None

    def comments(self, key):
        """The comments of a ticket, without their hidden mark."""
        return [MARK.sub("", text).strip() for text in self.of(key)["comments"]]

    def writes(self, key=None):
        path = self.tracker / "writes.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [item for item in map(json.loads, lines) if key is None or item["number"] == number(key)]

    def assert_delivered(self, key):
        self.assertEqual((self.status(key), self.of(key)["state"]), ("Delivered", "closed"))

    def assert_open(self, key, status):
        self.assertEqual((self.status(key), self.of(key)["state"]), (status, "open"))

    def down(self, *actions):
        for action in actions or ("read", "write"):
            (self.tracker / f"{action}-down").touch()

    def up(self):
        for path in self.tracker.glob("*-down"):
            path.unlink()

    # Git

    def git(self, folder, *args, env=None):
        return subprocess.run(["git", "-C", str(folder), *args], env=env or self.env, check=True, capture_output=True, text=True,
                              timeout=30).stdout.strip()

    def commit(self, folder, message, files=None, day="2026-03-01"):
        self.commits += 1
        for name, text in (files or {f"code-{self.commits}.txt": message}).items():
            path = Path(folder) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        date = f"{day}T08:{self.commits:02d}:00Z"
        self.git(folder, "add", "-A")
        self.git(folder, "commit", "--quiet", "-m", message, env={**self.env, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
        return self.git(folder, "rev-parse", "HEAD")

    def path(self, branch):
        return self.base / f"wt {branch.replace('/', '-')}"

    def worktree(self, branch, message=None, files=None, start=MAIN_REF):
        """A new worktree on a new branch, with one commit when a message is given."""
        path = self.path(branch)
        self.git(self.repo, "worktree", "add", "--quiet", "--no-track", "-b", branch, str(path), start)
        if message:
            self.commit(path, message, files)
        return path

    def change(self, name, tickets, archived=False):
        """The files of an OpenSpec change that names `tickets`."""
        folder = f"openspec/changes/{'archive/' if archived else ''}{name}"
        return {f"{folder}/proposal.md": f"# Proposal\n\nTickets: {tickets}\n"}

    def on_main(self, message, files=None, day="2026-03-01"):
        """A commit made straight on main and pushed, no event."""
        self.git(self.repo, "fetch", "--quiet", "origin")
        self.git(self.repo, "merge", "--quiet", "--ff-only", "origin/main")   # the local main lags behind the branches pushed
        sha = self.commit(self.repo, message, files or {f"main-{self.commits}.txt": message}, day)
        self.git(self.repo, "push", "--quiet", "origin", "main")
        return sha

    def head_of_main(self):
        return self.git(self.repo, "rev-parse", MAIN_REF)

    def remove_worktree(self, branch):
        self.git(self.repo, "worktree", "remove", str(self.path(branch)))

    def tag(self, name):
        """The commit of a tag, empty when the tag does not exist."""
        return self.git(self.repo, "for-each-ref", "--format=%(objectname)", f"refs/tags/{name}")

    def branch_exists(self, branch):
        return bool(self.git(self.repo, "for-each-ref", f"refs/heads/{branch}"))

    # The tool

    def tool(self, *args):
        tool = self.repo / "tools" / "ticket_life.py"
        self.assertTrue(tool.exists(), "missing behaviour: there is no tools/ticket_life.py")
        return subprocess.run([sys.executable, "-I", "-B", str(tool), *args], env=self.env, cwd=self.base, capture_output=True,
                              text=True, stdin=subprocess.DEVNULL, timeout=90)

    def event(self, *args, code=0):
        run = self.tool(*args)
        self.assertEqual(run.returncode, code, run.stdout + run.stderr)
        return run.stdout + run.stderr

    def text(self, content):
        self.commits += 1
        path = self.base / f"text-{self.commits}.txt"
        path.write_text(content, encoding="utf-8")
        return str(path)

    def opened(self, branch, key=None):
        return self.event("opened", "--branch", branch, *(["--ticket", key] if key else []))

    def ask(self, key, question, code=0):
        return self.event("ask", "--ticket", key, "--text-file", self.text(question), code=code)

    def answered(self, key, code=0):
        return self.event("answered", "--ticket", key, code=code)

    def withdraw(self, key, reason, question=None, code=0):
        extra = ["--text-file", self.text(question)] if question else []
        return self.event("withdraw", "--ticket", key, "--reason-file", self.text(reason), *extra, code=code)

    def validate(self, key, code=0):
        return self.event("spec-validated", "--ticket", key, code=code)

    def passed(self, commit=None):
        return self.event("passed", "--commit", commit or self.head_of_main())

    def deliver(self, branch):
        """Push the branch to the main branch of the remote, then the event of the end of the push."""
        before = self.head_of_main()
        self.git(self.repo, "push", "--quiet", "origin", f"{branch}:main")
        return self.event("pushed", "--branch", branch, "--from", before, "--to", self.git(self.repo, "rev-parse", branch))

    def push_and_close_worktree(self, branch, message, files=None):
        """A branch with one commit, pushed (event included), its worktree then removed."""
        self.worktree(branch, message, files)
        self.deliver(branch)
        self.remove_worktree(branch)
        return self.head_of_main()

    def revert(self, commit, reason=None, subject=None):
        """Revert `commit` on its own branch and push it; returns the short name of the revert commit."""
        branch = f"chore/undo-{self.commits}"
        path = self.worktree(branch)
        original = self.git(path, "log", "-1", "--format=%s", commit)
        self.git(path, "revert", "--no-commit", commit)
        message = f"{subject or f'Revert \"{original}\"'}\n\nThis reverts commit {commit}."
        if reason:
            message += f"\n\n{reason}"
        self.commits += 1
        date = f"2026-03-02T08:{self.commits:02d}:00Z"
        self.git(path, "commit", "--quiet", "-m", message, env={**self.env, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
        sha = self.git(path, "rev-parse", "HEAD")
        self.deliver(branch)
        self.remove_worktree(branch)
        return sha[:7]

    def log_lines(self):
        """(key, fact, text) of each line of the default log, in the common Git folder."""
        path = self.repo / ".git" / "ticket-life.log"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [tuple(part.strip() for part in line.split("|", 3)[1:]) for line in lines]
