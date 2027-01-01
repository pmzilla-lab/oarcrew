#!/usr/bin/env python3
"""The life of a ticket, moved by the scripts: each event of the work gives the ticket its status, its comment, its closing.

    python3 -I tools/ticket_life.py opened --branch <branch> [--ticket <key> ...]
    python3 -I tools/ticket_life.py spec-validated | review-opened | answered | set-aside --ticket <key>
    python3 -I tools/ticket_life.py review-closed --ticket <key> --result passed|fixes
    python3 -I tools/ticket_life.py ask --ticket <key> --text-file <file>
    python3 -I tools/ticket_life.py withdraw --ticket <key> --reason-file <file> [--text-file <question as asked>]
    python3 -I tools/ticket_life.py pushed --branch <branch> --from <commit> --to <commit>
    python3 -I tools/ticket_life.py passed --commit <commit>
    python3 -I tools/ticket_life.py drop | reopen --ticket <key> --reason-file <file>
    python3 -I tools/ticket_life.py close --ticket <key> --proof-file <file>

Settings: section "ticket_life" of the workshop.json of the tree that holds the tool, and "after_push.main_ref". The project gives two commands
(lists of words, no shell, run from its main folder): "read_command" prints the tickets as JSON (docs/queue.md, plus rank, expected, comments,
reopened_at, status_changed_at, and the releases with title, current, published); "write_command" receives one JSON object, the
ticket number and only the fields to set. This tool knows no ticket service and fills no other field.
A free text (question, gesture, reason, proof, reason read in a revert) passes "text_check" before the write: the project's check of names and
secrets, which reads the text on its input (0 accepted, 1 refused, any other code or no answer: no verdict), or "none" for a project that
declares it has no check. Without a verdict of acceptance, or without the setting, nothing is written on the ticket and one line says why.

What Git does not know (questions, answers, validations, reviews) goes to one local log, append only, written before the ticket. Git is
read without fetch. A comment starts with a hidden mark, so an event played again completes what is missing and writes nothing twice.
Beside this file: after_push.py (Git, removal of a worktree) and workshop_settings.py.
Exit codes: 0 done, "not updated" included; 1 refused; 2 usage; 3 ticket not read or not written ("reopen" and "close" only); 78 settings
refused. No line prints a title, a description or an author. Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import cached_property
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECTION = "ticket_life"
TIMEOUT = 120
STATUSES = {"backlog": "Backlog", "todo": "To do", "spec": "Spec", "code": "Code", "review": "Review", "waiting": "Waiting",
            "delivered": "Delivered", "dropped": "Dropped"}
COMMENTS = {"on_main": "On main", "reverted": "Reverted by", "no_reason": "no reason given", "withdrawn": "Withdrawn"}
LAST_PASS = "refs/ticket-life/last-green-pass"
TIED = "ticketLife"   # key of the Git configuration of a branch: the tickets tied to it
MARK = "<!-- ticket-life: {} -->"
SET_ASIDE_MARK = re.compile(r"<!-- ticket-life: set-aside (\S+) -->")
REVERTS = re.compile(r"This reverts commit ([0-9a-f]{7,40})(?:,\s+reversing\s+changes\s+made\s+to\s+[0-9a-f]{7,40})?\.?")
TRAILER = re.compile(r"(?:Tickets|[A-Za-z-]+-by):", re.I)
TRACKER_DOWN = "tracker not reachable"


class Stop(Exception):
    """The event ends here: the text is the line to print, the code is the one of the tool."""

    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


class SettingMissing(Stop):
    """The project has not filled the settings: no ticket is written, and what does not depend on tickets goes on."""

    def __init__(self, key):
        super().__init__(78, f"setting {key} missing, no ticket written")


class NotRead(Exception):
    """Git or the tracker did not answer; the text is the reason."""


def say(text):
    print(f"ticket: {text}", flush=True)


def load(name):
    """A module of the same folder: python3 -I does not add that folder to the path."""
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module   # a dataclass looks its module up there
    spec.loader.exec_module(module)
    return module


def one_line(text):
    return " ".join(text.split())


def moment(text):
    """A date of Git, of the tracker or of the log; None when empty."""
    if not text:
        return None
    try:
        value = datetime.fromisoformat(re.sub(r"[Zz]$", "+00:00", text))
    except (TypeError, ValueError):
        raise NotRead("unreadable date") from None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- Decision: no reading, no writing, no printing ---------------------------------------------------------------------------------------

@dataclass
class Ticket:
    number: int
    key: str | None
    status: str | None   # a name of STATUSES; None when the project's status is another one, or none
    open: bool
    parent: int | None = None
    rank: object = None
    expected: str | None = None
    release: str | None = None
    comments: list = field(default_factory=list)
    reopened_at: str | None = None

    @property
    def waiting(self):
        return self.open and self.status == "waiting"


@dataclass
class Facts:
    """What Git and the log say of a ticket."""
    all_on_main: bool = False
    in_green_pass: bool = False      # all on main, and in the tested commit
    spec_to_validate: bool = False   # it has a specification, not validated since its return point
    validated: bool = False
    started: bool = False            # an open branch, or a commit on main since its return point


def decide(event, ticket, facts=None, published=(), current=None):
    """The fields that the event gives to the ticket, status by its name in STATUSES; empty when nothing moves."""
    facts = facts or Facts()
    backlog = {"status": "backlog", "rank": None}
    if event in ("answered", "withdraw"):
        if not ticket.waiting:
            return {}
        if facts.in_green_pass:
            return {"status": "delivered", "state": "closed", "expected": None}
        status = "spec" if facts.spec_to_validate else "code" if facts.validated or facts.started else "todo"
        return {"status": status, "expected": None}
    if ticket.waiting:   # only an answer or a withdrawal takes a ticket out
        return {}
    if event == "set-aside":
        return backlog
    if event == "drop":
        return {"status": "dropped", "state": "closed"}
    if event == "reverted":
        fields = {**backlog, "state": "open"}
        if ticket.status == "delivered" and ticket.release in published and current:
            fields["release"] = current
        return fields
    if event == "reopen":
        return {**backlog, "state": "open"}
    if event in ("close", "passed"):
        return {"status": "delivered", "state": "closed"}
    if not ticket.open:
        return {}
    unfinished = "spec" if facts.spec_to_validate else "code"
    moves = {"ask": (tuple(STATUSES) + (None,), "waiting"),
             "opened": (("backlog", "todo"), unfinished),
             "spec-validated": (("backlog", "todo", "spec"), "code"),
             "review-opened": (("code",), "review"),
             "review-fixes": (("review",), "code"),
             "part-left": (("review",), unfinished)}
    before, after = moves.get(event, ((), None))
    return {"status": after} if ticket.status in before else {}


# --- Git ---------------------------------------------------------------------------------------------------------------------------------

@dataclass
class Commit:
    sha: str
    date: datetime
    message: str
    keys: set
    revert: bool | None = None   # None until resolved


@dataclass
class Branch:
    name: str | None   # None for a detached worktree
    keys: set          # by its name, by the tie of "opened" or "pushed", by its own commits
    missing: bool      # it has commits that main lacks
    worktree: bool

    @property
    def open(self):
        return self.worktree or self.missing


class Repo:
    """The facts of Git, read once, from the main folder: it outlives the removal of a worktree."""

    def __init__(self, helper, folder, main_ref, key_prefix, changes_folder):
        self.helper, self.folder, self.main_ref, self.changes_folder = helper, folder, main_ref, changes_folder
        self.key_prefix = key_prefix
        # A key that goes on with "-" and digits is another key: it does not match.
        self.key_pattern = re.compile(rf"(?<![\w-]){re.escape(key_prefix)}\d+(?!\w|-\d)")
        letters = re.escape(re.sub(r"[^a-z0-9]", "", key_prefix.lower()))
        self.branch_pattern = re.compile(rf"(?<![a-z0-9]){letters}[-_]?(\d+)(?![a-z0-9])")

    def git(self, *args):
        code, output = self.helper.git(self.folder, *args)
        if code != 0:
            raise NotRead("Git not readable")
        return output

    def commit_id(self, text):
        code, output = self.helper.git(self.folder, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{text}^{'{commit}'}")
        return output.strip() if code == 0 else None

    def on_main(self, commit):
        return self.helper.contains(self.folder, self.main_ref, commit)

    def is_main(self, branch):
        return self.main_ref.endswith("/" + branch)

    def written_keys(self, message):
        """The keys of a message: its subject and its lines "Tickets:", nowhere else."""
        lines = message.splitlines() or [""]
        return {key for line in [lines[0], *(line for line in lines[1:] if line.startswith("Tickets:"))]
                for key in self.key_pattern.findall(line)}

    def log(self, *revisions):
        output = self.git("log", "--topo-order", "--format=%H%x1f%cI%x1f%B%x1e", *revisions, "--")
        found = []
        for record in output.split("\x1e"):
            parts = record.strip("\n").split("\x1f")
            if len(parts) == 3:
                found.append(Commit(parts[0], moment(parts[1]), parts[2], self.written_keys(parts[2])))
        return found

    @cached_property
    def main(self):
        """The commits of main, the newest first, each with its keys and whether it undoes work."""
        commits = self.log(self.main_ref)
        known = {commit.sha: commit for commit in commits}

        def resolve(commit):
            if commit.revert is not None:
                return commit
            commit.revert = False
            undone = []
            for sha in REVERTS.findall(commit.message):
                target = known.get(sha) or next((item for item in commits if item.sha.startswith(sha)), None)
                if target:
                    commit.keys = commit.keys | target.keys
                undone.append(target is None or not target.revert)   # the revert of a revert is ordinary work
            commit.revert = any(undone)
            return commit

        for commit in reversed(commits):   # the oldest first: what a commit reverts is already resolved
            resolve(commit)
        return commits

    def between(self, start, end):
        wanted = set(self.git("rev-list", end, f"^{start}", "--").split())
        return [commit for commit in self.main if commit.sha in wanted]

    def ancestors(self, commit):
        return set(self.git("rev-list", commit, "--").split())

    @cached_property
    def branches(self):
        try:
            entries = self.helper.worktrees(self.folder)
        except self.helper.Failed:
            raise NotRead("Git not readable") from None
        names = self.git("for-each-ref", "--format=%(refname)", "refs/heads").splitlines()
        tied = {}
        code, output = self.helper.git(self.folder, "config", "-z", "--get-regexp", rf"^branch\..*\.{TIED.lower()}$")
        for item in output.split("\0") if code == 0 else []:
            name, _, key = item.partition("\n")
            tied.setdefault(name[len("branch."):-len(TIED) - 1], set()).add(key)
        found = []
        for name in (name[len("refs/heads/"):] for name in names):
            own = self.log(f"refs/heads/{name}", f"^{self.main_ref}")
            keys = {key for commit in own for key in commit.keys}
            if self.is_main(name):   # the local main counts by its own commits only
                found.append(Branch(name, keys, bool(own), False))
                continue
            keys |= tied.get(name, set()) | self.name_keys(name)
            found.append(Branch(name, keys, bool(own), any(entry["branch"] == name for entry in entries)))
        for entry in entries:
            if entry["branch"] is None and entry.get("head"):
                own = self.log(entry["head"], f"^{self.main_ref}")
                found.append(Branch(None, {key for commit in own for key in commit.keys}, bool(own), True))
        return found

    def name_keys(self, branch):
        return {f"{self.key_prefix}{digits}" for digits in self.branch_pattern.findall(branch.lower())}

    def tie(self, branch, key):
        code, output = self.helper.git(self.folder, "config", "--get-all", f"branch.{branch}.{TIED}")
        if code == 0 and key in output.split():
            return
        self.git("config", "--add", f"branch.{branch}.{TIED}", key)
        self.__dict__.pop("branches", None)

    @cached_property
    def open_changes(self):
        """The keys that each open change names, on main."""
        code, output = self.helper.git(self.folder, "ls-tree", "-d", "-z", "--name-only", self.main_ref, f"{self.changes_folder}/")
        if code != 0:
            raise NotRead("Git not readable")
        keys = set()
        for path in filter(None, output.split("\0")):
            if path.rsplit("/", 1)[-1] == "archive":
                continue
            code, proposal = self.helper.git(self.folder, "show", f"{self.main_ref}:{path}/proposal.md")
            for line in proposal.splitlines() if code == 0 else []:
                if line.startswith("Tickets:"):
                    keys.update(self.key_pattern.findall(line))
        return keys

    def only_changes(self, commit):
        """True when the commit touches the folder of the changes and nothing else."""
        paths = [path for path in self.git("diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "-m", "-z", commit).split("\0") if path]
        return bool(paths) and all(path.startswith(self.changes_folder + "/") for path in paths)

    def last_pass(self):
        return self.commit_id(LAST_PASS)

    def keep_pass(self, commit):
        """Keep the tested commit, with its date; a run that ends late never moves the reference back."""
        last = self.last_pass()
        if last is None or not self.helper.contains(self.folder, last, commit):
            self.git("update-ref", "--create-reflog", "-m", "green pass", LAST_PASS, commit)


# --- The local log ------------------------------------------------------------------------------------------------------------------------

class Log:
    def __init__(self, path):
        self.path = path

    def facts(self, key):
        """[(date, fact, text, question)] of the ticket, in the order of the log."""
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []
        except (OSError, UnicodeError):
            raise NotRead("log not readable") from None
        found = []
        for line in lines:
            parts = [part.strip() for part in f"{line} ".split(" | ", 3)]
            if len(parts) < 3 or parts[1] != key:
                continue
            fact = re.sub(r"\s*\|$", "", parts[2])
            text, question = parts[3] if len(parts) == 4 else "", ""
            if fact == "withdrawn":
                text, _, question = text.partition(" | ")
            found.append((parts[0], fact, text, question))
        return found

    def add(self, key, fact, *texts):
        line = " | ".join([now(), key, fact, *(texts or ("",))]).rstrip()
        try:
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(line + "\n")
        except (OSError, UnicodeError):
            raise NotRead("log not writable") from None

    def open_questions(self, key):
        """[(date, text)] of the questions that no answer and no withdrawal follows."""
        questions = []
        for date, fact, text, question in self.facts(key):
            if fact == "question":
                questions.append((date, text))
            elif fact == "answered":
                questions = []
            elif fact == "withdrawn":
                match = next((item for item in questions if item[1] == question), None)
                if match:
                    questions.remove(match)
        return questions


# --- The tool ----------------------------------------------------------------------------------------------------------------------------

class Life:
    """The settings, the tracker, the log and Git of one project. Everything the tree of the tool holds is read here, once."""

    def __init__(self):
        self.reader, self.helper = load("workshop_settings"), load("after_push")
        try:
            if not self.reader.keys(ROOT, SECTION):
                raise SettingMissing(SECTION)
            self.read_command, self.write_command = self.command("read_command", True), self.command("write_command", True)
            self.remove_command, self.suites_command = self.command("remove_command"), self.command("suites_command")
            self.text_check = self.check_setting()
            self.statuses = self.reader.read_texts(ROOT, SECTION, "statuses", STATUSES)
            self.texts = self.reader.read_texts(ROOT, SECTION, "comments", COMMENTS)
            self.spec_branches = tuple(self.reader.read_optional(ROOT, SECTION, "spec_branches", list, ["spec/", "chore/spec-"]))
            self.tag_prefix = self.text("archive_tag_prefix", "archive/")
            main_ref = self.reader.read(ROOT, "after_push", "main_ref", str)
            key_prefix, changes = self.text("key_prefix", "R-"), self.text("changes_folder", "openspec/changes").strip("/")
            log_file = self.reader.read_optional(ROOT, SECTION, "log_file", str, None)
        except self.reader.SettingsError as error:
            raise Stop(78, f"setting refused: {error}") from None
        if "" in self.spec_branches:
            raise Stop(78, f"setting {SECTION}.spec_branches holds an empty prefix")
        try:
            self.folder = self.helper.worktrees()[0]["path"]
        except self.helper.Failed as error:
            raise Stop(78, str(error)) from None
        self.repo = Repo(self.helper, self.folder, main_ref, key_prefix, changes)
        if self.repo.commit_id(main_ref) is None:
            raise Stop(78, f"setting after_push.main_ref: reference {main_ref} not found")
        self.log = Log(self.log_path(log_file))
        self.tickets, self.published, self.current = None, set(), None
        self.accepted = set()   # the free texts that the check accepted in this run

    def text(self, key, default):
        value = self.reader.read_optional(ROOT, SECTION, key, str, default)
        if not value.strip():
            raise Stop(78, f"setting {SECTION}.{key} is empty")
        return value

    def command(self, key, needed=False):
        value = self.reader.read_optional(ROOT, SECTION, key, list, None)
        if value is None and needed:
            raise SettingMissing(f"{SECTION}.{key}")
        if value is not None and not (value and value[0]):
            raise Stop(78, f"setting {SECTION}.{key} is empty")
        return value

    def check_setting(self):
        """The command that checks the free texts, "none" when the project declares it has no check, None when the setting is absent."""
        try:
            return self.command("text_check")
        except self.reader.SettingsError:
            value = self.reader.read_optional(ROOT, SECTION, "text_check", str, None)
        if value != "none":
            raise Stop(78, f'setting {SECTION}.text_check: a command or "none" is expected')
        return value

    def log_path(self, text):
        code, output = self.helper.git(self.folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if code != 0:
            raise Stop(78, "common Git folder not found")
        common = Path(output.rstrip("\n")).resolve()
        if text is None:
            return common / "ticket-life.log"
        path = Path(text)
        if not path.is_absolute():
            raise Stop(78, f"setting {SECTION}.log_file: an absolute path is expected")
        path = path.resolve()
        if common in path.parents:
            return path
        for entry in self.entries():
            tree = Path(entry["path"]).resolve()
            # A question may hold a name: a file that a commit could take is refused.
            if tree in path.parents and self.helper.git(tree, "check-ignore", "--quiet", str(path))[0] != 0:
                raise Stop(78, f"setting {SECTION}.log_file: the log is in the repository and not ignored by Git")
        return path

    def entries(self):
        try:
            return self.helper.worktrees(self.folder)
        except self.helper.Failed:
            raise NotRead("Git not readable") from None

    def forget(self):
        """Read the tickets and Git again at the next event: the suites of a push can last, and a question can come meanwhile."""
        self.tickets = None
        for name in ("main", "branches", "open_changes"):
            self.repo.__dict__.pop(name, None)

    # The tracker

    def read(self):
        """The tickets by number, read once; NotRead when the tracker does not answer."""
        if self.tickets is not None:
            return self.tickets
        names = {name: status for status, name in self.statuses.items()}
        try:
            run = subprocess.run(self.read_command, cwd=self.folder, capture_output=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
            if run.returncode != 0:
                raise NotRead(TRACKER_DOWN)
            data = json.loads(run.stdout.decode("utf-8"))
            titles = {item["number"]: self.title_key(item["title"]) for item in data["issues"]}
            tickets = {}
            for item in data["issues"]:
                parent, milestone = item.get("parent"), item.get("milestone")
                key = titles[item["number"]]
                if parent is not None and key == titles.get(parent):
                    key = None   # a sub-ticket named after its parent: only the parent carries the key (docs/queue.md)
                tickets[item["number"]] = Ticket(
                    item["number"], key, names.get(item.get("status")), item["state"] == "open", parent, item.get("rank"),
                    item.get("expected") or None, milestone["title"] if milestone else None,
                    [text for text in item.get("comments") or [] if isinstance(text, str)], item.get("reopened_at"))
            releases = data.get("releases") or []
            self.published = {release["title"] for release in releases if release.get("published")}
            self.current = next((release["title"] for release in releases if release.get("current")), None)
        except (OSError, subprocess.SubprocessError):
            raise NotRead(TRACKER_DOWN) from None
        except (ValueError, KeyError, TypeError, AttributeError):
            raise NotRead("tickets not readable") from None
        self.tickets = tickets
        return tickets

    def title_key(self, title):
        found = re.match(rf"{re.escape(self.repo.key_prefix)}\d+(?![\w/-])", title)
        return found.group() if found else None

    def ticket(self, key):
        found = [ticket for ticket in self.read().values() if ticket.key == key]
        if len(found) != 1:
            raise NotRead("ticket not found" if not found else "several tickets have this key")
        return found[0]

    def children(self, ticket):
        return [child for child in self.read().values() if child.parent == ticket.number]

    def refused_text(self, text):
        """Why this free text cannot be sent to the ticket, or None. The text itself is never printed."""
        if self.text_check == "none" or text in self.accepted:
            return None
        if self.text_check is None:
            return f"setting {SECTION}.text_check missing"
        try:
            code = subprocess.run(self.text_check, cwd=self.folder, input=text.encode("utf-8", "surrogateescape"), stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=TIMEOUT).returncode
        except (OSError, subprocess.SubprocessError):
            code = None
        if code == 0:
            self.accepted.add(text)
            return None
        return "text not accepted by the check of names and secrets" if code == 1 else "check of names and secrets not available"

    def write(self, ticket, fields, mark=None, text=None, free=False, failure=None, still=""):
        """Send only what changes; True when the ticket holds it all. A comment is found again by its hidden mark, never by its text.

        `free`: the comment holds a free text, as the expected field always does. `failure` replaces the reason when the tracker does not
        take the write; `still` completes the line when a text is not accepted.
        """
        current = {"status": ticket.status, "state": "open" if ticket.open else "closed", "rank": ticket.rank,
                   "expected": ticket.expected, "release": ticket.release}
        change = {name: value for name, value in fields.items() if current[name] != value}
        content = {name: self.statuses[value] if name == "status" else value for name, value in change.items()}
        if mark and not self.marked(ticket, mark):
            content["comment"] = f"{MARK.format(mark)}\n{text}"
        if not content:
            return True
        name = ticket.key or f"#{ticket.number}"
        for sent in (content.get("expected"), text if free and "comment" in content else None):
            refusal = self.refused_text(sent) if sent else None
            if refusal:
                say(f"{name}: not updated ({refusal}{still})")
                return False
        try:
            code = subprocess.run(self.write_command, cwd=self.folder, input=json.dumps({"number": ticket.number, **content}).encode(),
                                  capture_output=True, timeout=TIMEOUT).returncode
        except (OSError, subprocess.SubprocessError):
            code = 1
        if code != 0:
            say(f"{name}: not updated{failure or f' ({TRACKER_DOWN})'}")
            return False
        if "status" in change:
            say(f"{name}: {self.statuses.get(ticket.status, 'no known status')} -> {content['status']}")
        else:
            say(f"{name}: {text if mark and mark.startswith('on-main') else 'updated'}")
        for changed, value in change.items():
            setattr(ticket, "open" if changed == "state" else changed, value == "open" if changed == "state" else value)
        if "comment" in content:
            ticket.comments.append(content["comment"])
        return True

    @staticmethod
    def marked(ticket, mark):
        return any(MARK.format(mark) in comment for comment in ticket.comments)

    # Facts of one ticket

    def returned_at(self, ticket):
        """The last reopening or setting aside, by the dates that the ticket holds."""
        if ticket is None:
            return None
        dates = [moment(ticket.reopened_at), *(moment(date) for comment in ticket.comments for date in SET_ASIDE_MARK.findall(comment))]
        return max((date for date in dates if date), default=None)

    def commits(self, key, ticket):
        """(the commits of main since the return point of the ticket, the revert that ends the list or None)."""
        since, found = self.returned_at(ticket), []
        for commit in self.repo.main:
            if key not in commit.keys:
                continue
            if commit.revert:
                return found, commit
            if since is None or commit.date > since:
                found.append(commit)
        return found, None

    def open_branches(self, key, pushed=None):
        """The open branches of the ticket; the one just pushed counts only by the commits that main lacks."""
        return [branch for branch in self.repo.branches
                if key in branch.keys and (branch.missing if pushed is not None and branch.name == pushed else branch.open)]

    def validated(self, key, ticket):
        _, revert = self.commits(key, ticket)
        since = max((date for date in (self.returned_at(ticket), revert.date if revert else None) if date), default=None)
        return any(fact == "spec-validated" and (since is None or moment(date) > since) for date, fact, _, _ in self.log.facts(key))

    def facts(self, key, ticket, tested=None, pushed=None):
        commits, _ = self.commits(key, ticket)
        branches, change = self.open_branches(key), key in self.repo.open_changes
        validated = self.validated(key, ticket)
        on_main = bool(commits) and not change and not self.open_branches(key, pushed)
        spec = change or any(branch.name and branch.name.startswith(self.spec_branches) for branch in branches)
        return Facts(all_on_main=on_main, in_green_pass=on_main and tested is not None and all(commit.sha in tested for commit in commits),
                     spec_to_validate=spec and not validated, validated=validated, started=bool(branches or commits))

    def held_by_children(self, ticket):
        """A parent waits for its sub-tickets, and stays open when every one was dropped."""
        children = self.children(ticket)
        return any(child.open for child in children) or (bool(children) and all(child.status == "dropped" for child in children))

    # Events

    def key(self, text):
        if not re.fullmatch(rf"{re.escape(self.repo.key_prefix)}\d+", text):
            raise Stop(2, f"key refused, {self.repo.key_prefix}<number> expected")
        return text

    def record(self, key, fact, *texts):
        try:
            self.log.add(key, fact, *texts)
        except NotRead as error:
            raise Stop(1, f"{key}: {error}, nothing changed") from None

    def questions(self, key):
        try:
            return self.log.open_questions(key), self.log.facts(key)
        except NotRead as error:
            raise Stop(1, f"{key}: {error}, nothing changed") from None

    def refuse_waiting(self, key, ticket=None):
        """Only an answer or a withdrawal ends a question. The log counts too: with the tracker down, it is the only proof of the question."""
        questions, _ = self.questions(key)
        if questions or (ticket and ticket.waiting):
            raise Stop(1, f"{key}: refused, the ticket waits for the user (record the answer or withdraw the question first)")

    def opened(self, branch, keys=()):
        keys = [self.key(key) for key in keys]
        if self.repo.commit_id(f"refs/heads/{branch}") is None:
            raise Stop(2, f"branch {branch} not found")
        for key in keys:
            if key not in self.repo.name_keys(branch):
                self.repo.tie(branch, key)
        keys = keys or sorted(next((item.keys for item in self.repo.branches if item.name == branch), ()))
        if not keys:
            say(f"branch {branch} has no ticket")

        def start(ticket):
            if ticket.open and ticket.status is None:
                say(f"{ticket.key}: status not known to the settings, not moved")
            else:
                self.write(ticket, decide("opened", ticket, self.facts(ticket.key, ticket)))
        for key in keys:
            self.each(key, start)

    def each(self, key, action):
        """Run the action on the ticket; when it cannot be read, one line, and the calling script goes on."""
        try:
            action(self.ticket(key))
        except NotRead as error:
            say(f"{key}: not updated ({error})")

    def spec_validated(self, key):
        try:
            known = self.validated(key, self.ticket(key))
        except NotRead:
            known = False   # the validation is kept even when the tracker is down
        if not known:
            self.record(key, "spec-validated")
        self.each(key, lambda ticket: self.write(ticket, decide("spec-validated", ticket)))

    def review(self, key, result=None):
        """The opening of the review, or its end when a result is given."""
        fact = ("review-closed", result) if result else ("review-opened",)
        try:
            last = next((item[1:3] for item in reversed(self.log.facts(key)) if item[1].startswith("review-")), None)
            if last != (fact[0], result or ""):
                self.log.add(key, *fact)
        except NotRead:
            say(f"{key}: log not writable, review not recorded")
        if result != "passed":
            self.each(key, lambda ticket: self.write(ticket, decide("review-fixes" if result else "review-opened", ticket)))

    def expected(self, key):
        return " / ".join(text for _, text in self.log.open_questions(key)) or None

    def ask(self, key, text):
        text = one_line(text)
        questions, _ = self.questions(key)
        if text not in [question for _, question in questions]:
            self.record(key, "question", text)

        def wait(ticket):
            if not ticket.open:
                raise NotRead("ticket closed")
            self.write(ticket, {**decide("ask", ticket), "expected": self.expected(key)})
        self.each(key, wait)

    def leave_waiting(self, event, key, ticket, mark=None, text=None):
        """The status that an answer gives, once no question is left open."""
        if self.log.open_questions(key):
            fields = {"expected": self.expected(key)} if ticket.waiting else {}
        elif ticket.waiting:
            last = self.repo.last_pass()
            facts = self.facts(key, ticket, self.repo.ancestors(last) if last else None)
            facts.in_green_pass = facts.in_green_pass and not self.held_by_children(ticket)
            fields = decide(event, ticket, facts)
        else:
            fields = {}
        self.write(ticket, fields, mark, text, free=True)

    def answered(self, key):
        questions, facts = self.questions(key)
        last = next((fact for _, fact, _, _ in reversed(facts) if fact in ("question", "answered", "withdrawn")), None)
        if questions or last != "answered":
            self.record(key, "answered")
        self.each(key, lambda ticket: self.leave_waiting("answered", key, ticket))

    def withdraw(self, key, reason, question=None):
        reason, question = one_line(reason).replace(" | ", " "), None if question is None else one_line(question)
        questions, facts = self.questions(key)
        if question is None and len(questions) > 1:
            raise Stop(2, f"{key}: several questions are open, --text-file expected")
        found = next((item for item in questions if question in (None, item[1])), None)
        if found:
            # Checked before the log: a reason kept there would be the one of every later run.
            refusal = self.refused_text(f"{self.texts['withdrawn']}: {reason}")
            if refusal:
                raise Stop(1, f"{key}: not updated ({refusal}), nothing recorded")
            self.record(key, "withdrawn", reason, found[1])
        else:   # played again: the withdrawal is in the log, the ticket may still lack it
            done = next((item for item in reversed(facts) if item[1] == "withdrawn" and question in (None, item[3])), None)
            if done is None or (question is None and questions):
                raise Stop(2, f"{key}: no such open question")
            reason = done[2]
            found = next(item for item in reversed([(date, text) for date, fact, text, _ in facts if fact == "question"]) if item[1] == done[3])
        # Two questions may bear the same date: the mark holds a digest of the text too.
        mark = f"withdrawn {found[0]} {digest(found[1])}"
        self.each(key, lambda ticket: self.leave_waiting("withdraw", key, ticket, mark, f"{self.texts['withdrawn']}: {reason}"))

    def pushed(self, branch, start, end):
        """Judge the tickets of the pushed commits; the keys of the branch that have code left, for the removal of its worktree."""
        first, last = self.repo.commit_id(start), self.repo.commit_id(end)
        if first is None or last is None:
            raise Stop(2, "unknown commit: --from and --to are the two ends of the push")
        if not self.repo.on_main(last):
            raise Stop(0, "push not proved, no ticket written")
        commits = self.repo.between(first, last)
        keys = sorted({key for commit in commits for key in commit.keys})
        if not keys:
            say("no key in the pushed commits")
        worked = {key for commit in commits if not commit.revert for key in commit.keys}
        if not self.repo.is_main(branch) and self.repo.commit_id(f"refs/heads/{branch}"):
            for key in sorted(worked - self.repo.name_keys(branch)):   # main has its commits now: they no longer show whose branch it is
                self.repo.tie(branch, key)
        for key in keys:
            self.each(key, lambda ticket: self.judge_push(key, ticket, branch, last, commits))
        own = next((item.keys for item in self.repo.branches if item.name == branch), set())
        return [key for key in sorted(own | worked) if self.code_left(key, branch)]

    def judge_push(self, key, ticket, branch, end, commits):
        latest = next(commit for commit in self.repo.main if key in commit.keys)
        newest = next(commit for commit in commits if key in commit.keys)
        revert = next((commit for commit in commits if commit.revert and key in commit.keys), None)
        if revert and (newest is revert or not ticket.open):
            mark = f"reverted {revert.sha}"
            # A later commit reworked the ticket, or this push was already judged: its status is no longer the one of the revert.
            overtaken = latest not in commits and not latest.revert
            settled = self.marked(ticket, mark) and (ticket.open or newest is not revert)
            fields = {} if overtaken or settled else decide("reverted", ticket, None, self.published, self.current)
            reason = revert_reason(revert.message)
            text = f"{self.texts['reverted']} {revert.sha[:7]}: {reason or self.texts['no_reason']}"
            if not self.write(ticket, fields, mark, text, free=bool(reason)) or newest is revert:
                return
        facts = self.facts(key, ticket, pushed=branch)
        if facts.all_on_main:
            self.write(ticket, {}, f"on-main {end}", f"{self.texts['on_main']}: {end[:7]}")
        else:
            self.write(ticket, decide("part-left", ticket, facts))

    def code_left(self, key, branch):
        try:
            ticket = self.ticket(key)
        except NotRead:
            ticket = None   # judged on Git alone
        if ticket and not ticket.open:
            return False
        commits, revert = self.commits(key, ticket)
        if revert and not commits:
            return False
        if self.facts(key, ticket, pushed=branch).all_on_main:
            return False
        spec_alone = bool(commits) and key in self.repo.open_changes and all(self.repo.only_changes(commit.sha) for commit in commits)
        return not spec_alone

    def passed(self, commit):
        tested = self.repo.commit_id(commit)
        if tested is None:
            raise Stop(2, "unknown commit")
        before = self.repo.last_pass()
        self.repo.keep_pass(tested)
        ancestors = self.repo.ancestors(tested)
        try:
            tickets = self.read()
        except NotRead as error:
            known = self.repo.ancestors(before) if before else set()
            keys = {key for item in self.repo.main if item.sha in ancestors - known for key in item.keys}
            for key in sorted(keys):
                say(f"{key}: not updated ({error})")
            if not keys:
                say(f"tickets not updated ({error})")
            return
        seen = set()

        def judge(ticket):
            if ticket.number in seen:
                return
            seen.add(ticket.number)
            children = self.children(ticket)
            for child in children:   # a parent is judged after its sub-tickets, in the same run
                judge(child)
            if not ticket.open or ticket.waiting or ticket.key is None or self.held_by_children(ticket):
                return
            try:
                facts = self.facts(ticket.key, ticket, ancestors)
                commits, revert = self.commits(ticket.key, ticket)
                finished = any(child.status == "delivered" for child in children)   # none is open here
                nothing_left = (finished and not commits and revert is None and self.returned_at(ticket) is None
                                and not self.open_branches(ticket.key) and ticket.key not in self.repo.open_changes)
                question = bool(self.log.open_questions(ticket.key))   # it may be in the log alone, asked while the tracker was down
            except NotRead as error:
                say(f"{ticket.key}: not updated ({error})")
                return
            if not (facts.in_green_pass or nothing_left):
                return
            if question:
                say(f"{ticket.key}: not delivered, a question is open")
            else:
                self.write(ticket, decide("passed", ticket, facts))

        for ticket in list(tickets.values()):
            judge(ticket)

    def remove_worktrees(self, key, others_open):
        """Check every worktree of the ticket, then tag and remove each; True when one was removed. Uncommitted work refuses it all."""
        entries = self.entries()
        names = {branch.name: branch.keys for branch in self.repo.branches if branch.worktree and branch.name and key in branch.keys}
        found = [entry for entry in entries if entry["branch"] in names]
        for entry in found:
            other = sorted(name for name in names[entry["branch"]] - {key} if others_open(name))
            reason = (f"its branch also carries {', '.join(other)}" if other else "main folder" if entry is entries[0]
                      else self.helper.kept_reason(entry, entries, self.repo.main_ref, unpushed=True)
                      or self.helper.tag_refusal(self.folder, self.tag_prefix, entry["branch"]))
            if reason:
                raise Stop(1, f"{key}: refused, worktree kept ({reason}): {entry['path']}")
        for entry in found:
            try:
                self.helper.archive_and_remove(self.folder, entry, self.tag_prefix, self.remove_command)
            except self.helper.Failed as error:
                raise Stop(1, f"{key}: refused, {error}: {entry['path']}") from None
        self.repo.__dict__.pop("branches", None)
        return bool(found)

    def other_open(self, key):
        """Whether another ticket is still open; unknown counts as open."""
        try:
            return self.ticket(key).open
        except NotRead as error:
            return str(error) != "ticket not found"

    def set_aside(self, key):
        self.refuse_waiting(key)
        ticket, reason = None, None
        try:
            ticket = self.ticket(key)
        except NotRead as error:
            reason = str(error)
        self.refuse_waiting(key, ticket)
        if ticket and not ticket.open:
            raise Stop(1, f"{key}: refused, ticket closed")
        removed = self.remove_worktrees(key, self.other_open)
        if ticket is None:
            say(f"{key}: not updated ({reason})")
            return
        done = ticket.status == "backlog" and ticket.rank is None and any(SET_ASIDE_MARK.search(text) for text in ticket.comments)
        if removed or not done:
            self.write(ticket, decide("set-aside", ticket), f"set-aside {now()}", "Set aside")

    def drop(self, key, reason):
        self.refuse_waiting(key)
        ticket, unread = None, None
        try:
            ticket = self.ticket(key)
            self.refuse_waiting(key, ticket)
            still_open = [child.key or f"#{child.number}" for child in self.children(ticket) if child.open]
            if still_open:
                raise Stop(1, f"{key}: refused, open sub-ticket {', '.join(still_open)}")
        except NotRead as error:
            unread = str(error)
            if unread not in (TRACKER_DOWN, "tickets not readable"):
                raise Stop(1, f"{key}: refused, {unread}") from None
        removed = "worktree removed, " if self.remove_worktrees(key, self.other_open) else ""
        if ticket is None:   # never dropped without reading its sub-tickets
            say(f"{key}: not updated ({removed}sub-tickets not checked, ticket still to close)")
            return
        self.by_hand("drop", ticket, reason, f" ({removed}ticket still to close)", f", {removed}ticket still to close")

    def by_hand(self, event, ticket, text, failure, still=""):
        fields = decide(event, ticket)
        there = (ticket.status, ticket.open) == (fields["status"], fields.get("state") == "open")
        prefix = f"{event} {digest(text)}"
        told = any(MARK.format(prefix).removesuffix(" -->") in comment for comment in ticket.comments)
        if there and told:
            return True   # played again
        # The date of the last reopening tells a second reopening or closing, with the same text, from the first one played again.
        mark = f"{prefix} {ticket.reopened_at or '-'}"
        if event == "reopen" and ticket.open:
            if ticket.status not in ("delivered", "dropped"):
                raise Stop(1, f"{ticket.key}: refused, the ticket is open: set-aside returns it to Backlog")
            mark = None if told else mark   # a reopening interrupted halfway: its comment may be there, under the former date
        return self.write(ticket, fields, mark, text.strip(), free=True, failure=failure, still=still)

    def reopen_or_close(self, event, key, text):
        self.refuse_waiting(key)
        failure = ", run the same command again"
        try:
            ticket = self.ticket(key)
            self.refuse_waiting(key, ticket)
            if event == "close" and any(child.open for child in self.children(ticket)):
                raise Stop(1, f"{key}: refused, it has an open sub-ticket")
        except NotRead as error:
            raise Stop(3, f"{key}: not updated{failure if str(error) == TRACKER_DOWN else f' ({error})'}") from None
        if not self.by_hand(event, ticket, text, failure):
            raise Stop(3, "")


def digest(text):
    return hashlib.sha256(text.strip().encode("utf-8", "surrogateescape")).hexdigest()[:12]


def revert_reason(message):
    """What the author of a revert wrote besides the text of Git and the trailers, on one line."""
    body = REVERTS.sub("", message.partition("\n")[2])
    return one_line(" ".join(line for line in body.splitlines() if not TRAILER.match(line)))


def guarded(action, *args):
    """(exit code, result) of an event; the reason of a stop is one line."""
    try:
        return 0, action(*args)
    except Stop as stop:
        if str(stop):
            say(str(stop))
        return stop.code, None
    except NotRead as error:
        say(f"not updated ({error})")
        return 0, None


def content(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise Stop(2, "text file not readable") from None
    if not text.strip():
        raise Stop(2, "text file empty")
    return text


def run(args):
    texts = {name: content(getattr(args, name)) for name in ("text_file", "reason_file", "proof_file") if getattr(args, name, None) is not None}
    life = Life()
    key = life.key(args.ticket) if isinstance(getattr(args, "ticket", None), str) else None
    event = args.event
    if event == "opened":
        life.opened(args.branch, args.ticket)
    elif event == "pushed":
        life.pushed(args.branch, args.start, args.end)
    elif event == "passed":
        life.passed(args.commit)
    elif event == "spec-validated":
        life.spec_validated(key)
    elif event in ("review-opened", "review-closed"):
        life.review(key, getattr(args, "result", None))
    elif event == "ask":
        life.ask(key, texts["text_file"])
    elif event == "answered":
        life.answered(key)
    elif event == "withdraw":
        life.withdraw(key, texts["reason_file"], texts.get("text_file"))
    elif event == "set-aside":
        life.set_aside(key)
    elif event == "drop":
        life.drop(key, texts["reason_file"])
    else:
        life.reopen_or_close(event, key, texts["proof_file" if event == "close" else "reason_file"])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ticket_life.py", description="The life of a ticket, moved by the scripts.")
    events = parser.add_subparsers(dest="event", required=True)
    files = {"spec-validated": (), "review-opened": (), "review-closed": (), "ask": ("--text-file",), "answered": (),
             "withdraw": ("--reason-file",), "set-aside": (), "drop": ("--reason-file",), "reopen": ("--reason-file",), "close": ("--proof-file",)}
    for name, options in files.items():
        event = events.add_parser(name)
        event.add_argument("--ticket", required=True)
        for option in options:
            event.add_argument(option, required=True)
        if name == "withdraw":
            event.add_argument("--text-file")
        if name == "review-closed":
            event.add_argument("--result", required=True, choices=("passed", "fixes"))
    opened = events.add_parser("opened")
    opened.add_argument("--branch", required=True)
    opened.add_argument("--ticket", action="append", default=[])
    pushed = events.add_parser("pushed")
    pushed.add_argument("--branch", required=True)
    pushed.add_argument("--from", dest="start", required=True)
    pushed.add_argument("--to", dest="end", required=True)
    events.add_parser("passed").add_argument("--commit", required=True)
    return guarded(run, parser.parse_args(argv))[0]


if __name__ == "__main__":
    sys.exit(main())
