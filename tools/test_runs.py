#!/usr/bin/env python3
"""The record of the test runs: the only writer and reader of runs.sqlite3. Standard library only.

    test_runs.py record --records <folder> --root <tree> --project <name> --launcher <name> --pass <id> [...]
    test_runs.py summary --records <folder> [--project <name>] [--since YYYY-MM-DD]
    test_runs.py usual --records <folder> --project <name>
    test_runs.py waited --records <folder> --project <name> --root <tree> [--branch <name>]
    test_runs.py reds --records <folder> --project <name> --commit <commit>

"record" always exits 0 and prints one line, "recorded: <number>" or "not recorded: <reason>": it never fails a run.
"summary" exits 0, or 1 when the record is unreadable; so do "usual" (the usual duration of each suite) and "waited" (the seconds a
full pass waited for its place), which the launcher of Oarcrew reads. "reds" prints one JSON line per red suite of
the newest finished pass of a commit that is not "named": suite, cause, greens (the commits where it was green with changes "none") and first_run. The fields, the values and the arguments are those of the section
"Recording test runs from another launcher" of the guide. A row holds no line of an output, only identifiers and types.
"""
from __future__ import annotations

import argparse
import bisect
import datetime
import hashlib
import json
import math
import os
import re
import signal
import sqlite3
import stat
import statistics
import subprocess
import sys
import time
from pathlib import Path

FORMAT = 1
DATABASE = "runs.sqlite3"
OUTPUTS = "outputs"
TOTAL_LIMIT = 20   # seconds for one call of "record"
STEP_LIMIT = 5     # seconds on a busy file, and for each Git or ps call
DEFAULT_DAYS = 30
DEFAULT_KB = 1024  # size of a kept output, its errors and marks aside
SUITE_RESULTS = ("green", "red", "timeout", "interrupted", "not-proven")
PASS_RESULTS = ("green", "red", "incomplete", "refused", "interrupted")
TRIGGERS = ("session", "push", "night", "author", "check")
GIT_REDIRECTIONS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE")

SCHEMA = (
    'CREATE TABLE "pass" (id TEXT PRIMARY KEY, project TEXT, launcher TEXT, kind TEXT, "trigger" TEXT, ticket TEXT, '
    "branch TEXT, commit_id TEXT, changes TEXT, sandbox TEXT, pid INTEGER, pid_started TEXT, started INTEGER, "
    "seconds REAL, result TEXT, not_recorded INTEGER, waited_seconds REAL)",
    "CREATE TABLE suite_run (id INTEGER PRIMARY KEY, pass_id TEXT, suite TEXT, attempt INTEGER, pid INTEGER, "
    "pid_started TEXT, started INTEGER, seconds REAL, result TEXT, cause TEXT, cause_before TEXT, code INTEGER, "
    "time_limit INTEGER, parallel INTEGER, tests INTEGER, skipped INTEGER, silent_seconds INTEGER, "
    "test_in_progress TEXT, test_seconds REAL, interpreter TEXT, measured TEXT, other_passes INTEGER, "
    "load_start REAL, load_end REAL, cores INTEGER, output_file TEXT)",
    "CREATE TABLE failing_test (suite_run_id INTEGER, test TEXT, exception TEXT)",
)
# Added within format 1: also created in a record that an earlier version began.
FILE_TIME = "CREATE TABLE IF NOT EXISTS file_time (suite_run_id INTEGER, file TEXT, tests INTEGER, seconds REAL, result TEXT)"
REFUSED_CHECK = "CREATE TABLE IF NOT EXISTS refused_check (pass_id TEXT, name TEXT)"
PROPOSAL_RUNS = 10   # green runs before a time limit is proposed
USUAL_RUNS = 10      # green runs whose median is the usual duration of a suite
PROPOSAL_FLOOR = 60  # seconds


class NotRecorded(Exception):
    """Why nothing is written."""


# Reading an output

ENTRY = re.compile(r"(FAIL|ERROR): (\w+) \(([\w.]+)\)")
RAN = re.compile(r"Ran (\d+) tests? in ")
COUNTS = re.compile(r"(\d+) passed, (\d+) failed(?:, (\d+) skipped)?")
EXCEPTION = re.compile(r"([A-Za-z_][\w.]*)(?::|$)")
CHAINED = ("During handling of the above exception", "The above exception was the direct cause")
NOTHING_RAN = "0 green, 0 red"   # the count line a launcher of Oarcrew adds when nothing could run


def exception_type(block):
    """The type of the exception of one report of unittest, never its message; None when it cannot be told."""
    found, awaiting, chained = None, False, False
    for line in block:
        if line.startswith("Traceback (most recent call last):"):
            awaiting = found is None or chained
        elif line.startswith(CHAINED):
            chained = True
        elif awaiting and line and not line[0].isspace():
            match = EXCEPTION.match(line)
            found, awaiting, chained = (match.group(1) if match else None), False, False
    return found


def read_output(text):
    """(kinds of the failed entries, [(test, exception)], tests, skipped) of the whole output of a suite."""
    lines = text.splitlines()
    tests = skipped = None
    for index, line in enumerate(lines):
        match = RAN.match(line)
        if match:
            tests = (tests or 0) + int(match.group(1))
            verdict = next((other for other in lines[index + 1:index + 4] if other.strip()), "")
            skips = re.match(r"(?:OK|FAILED) \(.*?skipped=(\d+)", verdict)
            skipped = (skipped or 0) + (int(skips.group(1)) if skips else 0)
    if tests is None:   # no summary of unittest: the count line of the guide, and no failed test is believed
        for line in lines:
            match = COUNTS.fullmatch(line)
            if match:
                tests = (tests or 0) + sum(int(number or 0) for number in match.groups())
                skipped = (skipped or 0) + int(match.group(3) or 0)
        return set(), [], tests, skipped
    kinds, failed = set(), {}   # a dictionary as an ordered set
    for index in range(1, len(lines)):
        match = ENTRY.match(lines[index])
        if not match or lines[index - 1] != "=" * 70:
            continue
        kinds.add(match.group(1))
        name, inner = match.group(2), match.group(3)
        test = inner if inner == name or inner.endswith("." + name) else f"{inner}.{name}"
        end = index + 1
        while end < len(lines) and lines[end] != "=" * 70 and not RAN.match(lines[end]):
            end += 1
        failed[test, exception_type(lines[index + 1:end])] = None
    return kinds, list(failed), tests, skipped


def in_progress(text):
    """The test a verbose unittest was running when it was stopped, or None."""
    # Matched from the start of a word only, so that a long run without a space is read once.
    text = re.sub(r"(?<!\S)\S+: alive at the timeout: .*", "", text).rstrip()
    match = re.search(r"(?m)^(\w+) \(([\w.]+)\)(?:\n.*)? \.\.\.\Z", text)
    if not match:
        return None
    name, inner = match.groups()
    return inner if inner.endswith("." + name) else f"{inner}.{name}"


# Reading the result of the recorder of test files (tools/file_times.py)

def read_times(path):
    """(files [(file, tests, seconds, result)], interpreter, (test in progress, seconds) at the stop) of the recorder's result."""
    files, interpreter, running, stopped = [], None, {}, None
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError:
        lines = []
    for line in lines:
        fields = line.split("\t")
        try:
            if len(fields) == 4 and fields[3] in ("ok", "fail"):
                files.append((fields[0], int(fields[1]), float(fields[2]), fields[3]))
            elif len(fields) == 3 and fields[0] == "running":
                running[fields[1]] = float(fields[2])
            elif len(fields) == 3 and fields[0] == "ran":
                running.pop(fields[1], None)
            elif len(fields) == 2 and fields[0] == "interpreter":
                interpreter = fields[1]
            elif len(fields) == 2 and fields[0] == "stopped":
                stopped = float(fields[1])
        except ValueError:
            pass
    progress = None
    if running:
        test, since = max(running.items(), key=lambda item: item[1])
        progress = test, None if stopped is None else round(max(stopped - since, 0), 1)
    return files, interpreter, progress


# The machine and the tree

def command(*args, cwd=None):
    """The bytes a command prints, None when it fails or lasts too long."""
    env = {name: value for name, value in os.environ.items() if name not in GIT_REDIRECTIONS}
    env.update(LC_ALL="C", GIT_OPTIONAL_LOCKS="0")
    try:
        result = subprocess.run(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=STEP_LIMIT)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def process_start(pid):
    found = command("/bin/ps", "-o", "lstart=", "-p", str(pid))
    return found.decode("ascii", "replace").strip() or None if found else None


def alive(pid, started):
    """Whether the process `pid` seen at `started` still runs; another start time is another process."""
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (OSError, OverflowError):
        pass
    now = process_start(pid)
    return not (started and now and now != started)


def tree_state(root):
    """(commit, branch, changes) of the tree; None for what Git cannot tell."""
    def git(*args):
        return command("git", "-C", root, *args)

    top = git("rev-parse", "--show-toplevel")
    if top is None:
        return None, None, None
    top = os.fsdecode(top.rstrip(b"\n"))
    head = git("rev-parse", "--verify", "HEAD")
    commit = head.decode().strip() if head else None
    name = git("symbolic-ref", "--quiet", "--short", "HEAD")
    branch = os.fsdecode(name.rstrip(b"\n")) if name else None
    difference = command("git", "-C", top, "diff", "--no-ext-diff", "--no-textconv", "--binary", "HEAD") if commit else None
    untracked = command("git", "-C", top, "ls-files", "--others", "--exclude-standard", "-z")
    if difference is None or untracked is None:
        return commit, branch, None
    if not difference and not untracked:
        return commit, branch, "none"
    digest = hashlib.sha256(difference)
    for path in sorted(filter(None, untracked.split(b"\0"))):
        full = os.path.join(os.fsencode(top), path)
        try:
            if os.path.islink(full):
                content = os.readlink(full)
            elif os.path.isfile(full):
                with open(full, "rb") as handle:
                    content = handle.read()
            else:
                content = b""
        except OSError:
            return commit, branch, None
        digest.update(b"\0" + path + b"\0" + hashlib.sha256(content).digest())
    return commit, branch, digest.hexdigest()


# Writing

def open_record(records):
    """The connection to the record, created with its folder when absent; refused inside a Git tree."""
    folder = Path(os.path.realpath(records))
    if any(os.path.lexists(parent / ".git") for parent in (folder, *folder.parents)):
        raise NotRecorded(f"{records} is inside a Git tree")
    if not folder.is_dir():
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder.chmod(0o700)
    database = folder / DATABASE
    try:
        os.close(os.open(database, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        database.chmod(0o600)
    except FileExistsError:
        pass
    return folder, sqlite3.connect(database, timeout=STEP_LIMIT, isolation_level=None)


def check_format(connection):
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version > FORMAT:
        raise NotRecorded("later format")
    return version


KEPT_NAME = re.compile(r"\d+-\d+\.txt")   # the name keep_output gives a copy


def kept_copies(folder):
    """[(modification time in ns, size, path)] of the regular files named as keep_output names them: nothing else is pruned."""
    try:
        entries = list((folder / OUTPUTS).iterdir())
    except OSError:
        return []
    found = []
    for path in entries:
        try:
            state = path.lstat()
        except OSError:
            continue
        if KEPT_NAME.fullmatch(path.name) and stat.S_ISREG(state.st_mode):
            found.append((state.st_mtime_ns, state.st_size, path))
    return found


def prune_outputs(folder, days):
    """Removes the kept outputs older than `days` days."""
    limit = (time.time() - days * 86400) * 1e9
    for changed, _, path in kept_copies(folder):
        if changed < limit:
            try:
                path.unlink()
            except OSError:
                pass


def prune_total(folder, limit):
    """Removes the oldest kept outputs until the others fit in `limit` bytes; the newest always stays."""
    total = 0
    for rank, (_, size, path) in enumerate(sorted(kept_copies(folder), reverse=True)):
        total += size
        if rank and total > limit:
            try:
                path.unlink()
            except OSError:
                pass


def failing_blocks(lines, offsets):
    """The spans (start, end) of the failing-test blocks of unittest, in bytes."""
    bare = [line.rstrip(b"\r\n") for line in lines]
    texts = [(index, line.decode("utf-8", "replace")) for index, line in enumerate(bare) if line.startswith(b"Ran ")]
    ran = {index for index, text in texts if RAN.match(text)}
    if not ran:
        return []
    spans, begun = [], None
    for index, line in enumerate(bare):
        if begun is not None and (line == b"=" * 70 or (line == b"-" * 70 and index + 1 in ran)):
            spans.append((begun, offsets[index]))
            begun = None
        if line == b"=" * 70 and index + 1 < len(bare) and ENTRY.match(bare[index + 1].decode("utf-8", "replace")):
            begun = offsets[index]
    if begun is not None:
        spans.append((begun, offsets[-1]))
    return spans


def tracebacks(lines, offsets, blocks):
    """The spans of the Python tracebacks that no failing-test block holds."""
    spans, begun, block = [], None, 0
    for index, line in enumerate(lines):
        if begun is not None and not line.startswith(b" "):
            spans.append((begun, offsets[index + 1]))
            begun = None
            continue
        while block < len(blocks) and blocks[block][1] <= offsets[index]:
            block += 1
        inside = block < len(blocks) and blocks[block][0] <= offsets[index]
        if begun is None and not inside and line.startswith(b"Traceback (most recent call last):"):
            begun = offsets[index]
    if begun is not None:
        spans.append((begun, offsets[-1]))
    return spans


def cut_output(content, limit):
    """The copy to keep of an output: whole up to `limit` bytes; above, its start, its end and the errors between them."""
    size = len(content)
    if size <= limit:
        return content
    head, tail = limit // 4, size - (limit - limit // 4)
    lines = content.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    blocks = failing_blocks(lines, offsets)
    # What the start or the end already holds of an error is not counted again. Blocks come first: they are served first.
    errors = [(max(start, head), min(end, tail)) for start, end in blocks + tracebacks(lines, offsets, blocks)
              if max(start, head) < min(end, tail)]
    share = None
    if sum(end - start for start, end in errors) > limit:
        share = max(limit // len(errors), 1024)
    served = errors if share is None else errors[:limit // share]
    dropped = sorted(start for start, _ in errors[len(served):])
    kept, shortened = [(0, head), (tail, size)], set()
    for start, end in served:
        if share is None or end - start <= share:
            kept.append((start, end))
        else:
            first, last = start + share // 4, end - (share - share // 4)
            kept += [(start, first), (last, end)]
            shortened.add((first, last))
    copy, done = bytearray(), 0
    for start, end in sorted(kept):
        if start > done:
            if (done, start) in shortened:
                ending = " inside an error"
            else:
                count = bisect.bisect_left(dropped, start) - bisect.bisect_left(dropped, done)
                ending = f", {count} errors among them" if count else ""
            if not copy.endswith(b"\n"):
                copy += b"\n"
            copy += f"[test_runs: {start - done} bytes cut{ending}]\n".encode()
        copy += content[max(start, done):end]
        done = max(done, end)
    return bytes(copy)


def keep_output(folder, content, limit):
    try:
        content = cut_output(content, limit)
    except Exception:   # a cut that fails keeps the whole output: no error is lost without a mark
        pass
    name = f"{OUTPUTS}/{int(time.time())}-{os.getpid()}.txt"
    try:
        (folder / OUTPUTS).mkdir(mode=0o700, exist_ok=True)
        handle = os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "wb") as out:
            os.fchmod(handle, 0o600)
            out.write(content)
    except OSError:
        return None
    return name


def insert(connection, table, values):
    columns = ", ".join(f'"{name}"' for name in values)
    marks = ", ".join("?" for _ in values)
    return connection.execute(f'INSERT INTO "{table}" ({columns}) VALUES ({marks})', list(values.values())).lastrowid


def update(connection, table, key, values):
    values = {name: value for name, value in values.items() if value is not None}
    if values:
        columns = ", ".join(f'"{name}" = ?' for name in values)
        connection.execute(f'UPDATE "{table}" SET {columns} WHERE id = ?', [*values.values(), key])


def other_passes(connection, pass_id):
    rows = connection.execute('SELECT pid, pid_started FROM "pass" WHERE id != ? AND result IS NULL AND pid IS NOT NULL', (pass_id,))
    return sum(alive(pid, started) for pid, started in rows.fetchall())


def load():
    try:
        return round(os.getloadavg()[0], 2)
    except (OSError, AttributeError):
        return None


def cores():
    return getattr(os, "process_cpu_count", os.cpu_count)()


def write_pass(connection, args):
    values = {}
    if args.suite is None:
        if args.open:
            values.update(pid=args.pid, pid_started=process_start(args.pid))
        else:
            values.update(result=args.result, seconds=args.seconds, not_recorded=args.not_recorded)
    update(connection, "pass", args.pass_id, values)
    for name, value in (("kind", args.kind), ("trigger", args.trigger), ("ticket", args.ticket), ("branch", args.branch),
                        ("waited_seconds", args.waited)):
        if value is not None:   # the first recorded value is kept
            connection.execute(f'UPDATE "pass" SET "{name}" = COALESCE("{name}", ?) WHERE id = ?', (value, args.pass_id))


def analysis_of(result, output):
    """What the end of a suite run takes from its output, worked out before the write lock is taken."""
    if output is None:
        return set(), [], None, None, False, None
    text = output.decode("utf-8", "replace")
    stopped = in_progress(text) if result == "timeout" else None
    return (*read_output(text), text.strip() == NOTHING_RAN, stopped)


def finished(connection, args, number, analysis):
    """The columns that the end of a suite run gives, its failed tests written beside."""
    result = "red" if args.result in ("timeout", "interrupted") else args.result
    kinds, failed, tests, skipped, nothing_ran, stopped = analysis
    values = {"result": result, "seconds": args.seconds, "code": args.code, "time_limit": args.limit,
              "parallel": args.parallel, "tests": tests, "skipped": skipped, "silent_seconds": args.silent,
              "load_end": load()}
    if result == "red":
        row = connection.execute("SELECT load_start, cores, other_passes FROM suite_run WHERE id = ?", (number,)).fetchone()
        start_load, count, others = row
        if args.result in ("timeout", "interrupted"):
            cause = args.result
        elif "ERROR" in kinds or nothing_ran:
            cause = "error"
        elif "FAIL" in kinds:
            cause = "assertion"
        elif others or (start_load is not None and count and start_load > 2 * count):
            cause = "machine"
        else:
            cause = "unknown"
        values["cause"] = cause
        if cause == "timeout":
            values["test_in_progress"] = stopped
        for test, exception in failed:
            insert(connection, "failing_test", {"suite_run_id": number, "test": test, "exception": exception})
    elif result == "not-proven":
        values["cause"] = "prerequisite"
    return values


def second_attempt(connection, number):
    """A green attempt: the earlier reds of the same suite, project, commit and changes passed on a later one."""
    same = ('SELECT r.id FROM suite_run r JOIN "pass" p ON p.id = r.pass_id JOIN suite_run g ON g.id = ? '
            'JOIN "pass" q ON q.id = g.pass_id WHERE r.id < g.id AND r.suite = g.suite AND p.project = q.project '
            "AND p.commit_id = q.commit_id AND p.changes = q.changes AND r.result = 'red' "
            "AND r.cause NOT IN ('interrupted', 'second_attempt')")
    connection.execute(f"UPDATE suite_run SET cause_before = cause, cause = 'second_attempt' WHERE id IN ({same})", (number,))


def write_times(connection, args, number, measure):
    files, interpreter, progress = measure
    if args.counts_only:   # the name of a test can hold a value of the run
        progress = None
    values = {"interpreter": interpreter, "measured": "file" if files else None}
    if args.result == "timeout" and progress:
        values.update(test_in_progress=progress[0], test_seconds=progress[1])
    update(connection, "suite_run", number, values)
    for name, tests, seconds, result in files:
        insert(connection, "file_time", {"suite_run_id": number, "file": name, "tests": tests, "seconds": seconds,
                                         "result": result})


def write_suite(connection, args, analysis, kept):
    if args.run is None:
        state = connection.execute('SELECT project, commit_id, changes FROM "pass" WHERE id = ?', (args.pass_id,)).fetchone()
        attempt = None
        if state[1] and state[2]:
            attempt = 1 + connection.execute(
                'SELECT COUNT(*) FROM suite_run r JOIN "pass" p ON p.id = r.pass_id WHERE r.suite = ? AND p.project = ? '
                "AND p.commit_id = ? AND p.changes = ?", (args.suite, *state)).fetchone()[0]
        started = args.started
        if started is None:
            started = int(time.time() - (args.seconds or 0))
        values = {"pass_id": args.pass_id, "suite": args.suite, "attempt": attempt, "started": started,
                  "time_limit": args.limit, "parallel": args.parallel, "measured": "suite", "cores": cores(),
                  "other_passes": other_passes(connection, args.pass_id)}
        if args.open:
            values.update(pid=args.pid, pid_started=process_start(args.pid), load_start=load())
        number = insert(connection, "suite_run", values)
    else:
        found = connection.execute("SELECT id FROM suite_run WHERE id = ? AND pass_id = ? AND suite = ?",
                                   (args.run, args.pass_id, args.suite)).fetchone()
        if not found:
            raise NotRecorded(f"--run {args.run}: no such run of this suite in this pass")
        number = args.run
    if not args.open:
        values = finished(connection, args, number, analysis)
        values.update(started=args.started, output_file=kept)
        update(connection, "suite_run", number, values)
        if values["result"] == "green":
            second_attempt(connection, number)
    return number


def record(args):
    output, kept = None, None
    if args.output is not None:
        try:
            with open(args.output, "rb") as handle:
                output = handle.read()
        except OSError:
            raise NotRecorded(f"--output {args.output}: unreadable") from None
    try:
        folder, connection = open_record(args.records)
        check_format(connection)
        known = connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'pass'").fetchone()
        if known:
            known = connection.execute('SELECT 1 FROM "pass" WHERE id = ?', (args.pass_id,)).fetchone()
        state = None if known else tree_state(args.root)
        analysis = None
        measure = None if args.file_times is None or args.open else read_times(args.file_times)
        if args.suite is not None and not args.open:   # other writers wait on the lock: only database writes are held in it
            analysis = analysis_of(args.result, output)
            if args.counts_only:   # the counts and the cause only: no failed test, no test in progress
                kinds, _, tests, skipped, nothing_ran, _ = analysis
                analysis = kinds, [], tests, skipped, nothing_ran, None
            elif output is not None and args.result in ("red", "timeout", "interrupted"):
                kept = keep_output(folder, output, (args.red_output_kb or DEFAULT_KB) * 1024)
        connection.execute("BEGIN IMMEDIATE")
        if check_format(connection) == 0:
            if connection.execute("SELECT 1 FROM sqlite_master").fetchone():
                raise NotRecorded("record unreadable")
            for statement in SCHEMA:
                connection.execute(statement)
            connection.execute(f"PRAGMA user_version = {FORMAT}")
        connection.execute(FILE_TIME)
        connection.execute(REFUSED_CHECK)
        new = not connection.execute('SELECT 1 FROM "pass" WHERE id = ?', (args.pass_id,)).fetchone()
        if new:
            commit, branch, changes = state or tree_state(args.root)
            insert(connection, "pass", {
                "id": args.pass_id, "project": args.project, "launcher": args.launcher, "branch": branch,
                "commit_id": commit, "changes": changes, "sandbox": "yes" if "SANDBOX_RUNTIME" in os.environ else None,
                "started": int(time.time() - (args.seconds or 0 if args.suite is None else 0))})
        write_pass(connection, args)
        for name in args.refused_by or []:
            insert(connection, "refused_check", {"pass_id": args.pass_id, "name": name})
        if args.suite is not None:
            number = write_suite(connection, args, analysis, kept)
            if measure:
                write_times(connection, args, number, measure)
        else:
            number = connection.execute('SELECT rowid FROM "pass" WHERE id = ?', (args.pass_id,)).fetchone()[0]
        connection.execute("COMMIT")
        kept = None   # a row names the copy: it stays
    except sqlite3.OperationalError as error:
        if "locked" in str(error) or "busy" in str(error):
            raise NotRecorded("the record is busy") from None
        raise NotRecorded(f"cannot write in {args.records}") from None
    except sqlite3.DatabaseError:
        raise NotRecorded("record unreadable") from None
    except OSError:
        raise NotRecorded(f"cannot write in {args.records}") from None
    finally:
        if kept:   # nothing was written: no copy that no row names
            (folder / kept).unlink(missing_ok=True)
    if new:
        prune_outputs(folder, args.red_output_days or DEFAULT_DAYS)
    if args.red_outputs_total_kb:
        prune_total(folder, args.red_outputs_total_kb * 1024)
    return number


# Command line

def token(text):
    if not re.fullmatch(r"\S+", text):
        raise argparse.ArgumentTypeError("a name without a space is expected")
    return text


def identifier(text):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", text):
        raise argparse.ArgumentTypeError("letters, digits, _ - . only")
    return text


def whole(minimum):
    def read(text):
        if not re.fullmatch(r"\d{1,12}", text) or int(text) < minimum:
            raise argparse.ArgumentTypeError(f"a whole number, {minimum} or more, is expected")
        return int(text)
    return read


def duration(text):
    if not re.fullmatch(r"\d{1,12}(\.\d+)?", text):
        raise argparse.ArgumentTypeError("a number of seconds is expected")
    return float(text)


def full_path(text):
    if not os.path.isabs(text):
        raise argparse.ArgumentTypeError("a full path is expected")
    return text


class RecordParser(argparse.ArgumentParser):
    def error(self, message):
        raise NotRecorded(message)


def record_parser():
    parser = RecordParser(prog="test_runs.py record", allow_abbrev=False, description="Write one suite run or one pass.")
    add = parser.add_argument
    add("--records", required=True, type=full_path, help="folder of the record")
    add("--pass", dest="pass_id", required=True, type=identifier, help="identifier of the launch")
    add("--root", required=True, type=full_path, help="tree tested")
    add("--project", required=True, type=token)
    add("--launcher", required=True, type=token)
    add("--kind", choices=("full", "named"))
    add("--suite", type=token, help="name of the suite; without it, the call is about the pass")
    add("--open", action="store_true", help="the run starts now")
    add("--pid", type=whole(1), help="process of the launcher")
    add("--run", type=whole(1), help="number given at the opening")
    add("--result", help="green, red, timeout, interrupted, not-proven, incomplete or refused")
    add("--code", type=whole(0), help="exit code of the suite")
    add("--started", type=whole(0), help="start, seconds since 1970")
    add("--seconds", type=duration, help="duration")
    add("--limit", type=whole(1), help="time limit in seconds")
    add("--parallel", type=whole(1), help="number of suites at once")
    add("--silent", type=whole(0), help="seconds without output before a timeout")
    add("--output", help="file with the full output of the suite")
    add("--file-times", help="result of the recorder of test files (tools/file_times.py)")
    add("--trigger", choices=TRIGGERS)
    add("--ticket")
    add("--branch", help="branch when the tree is on none")
    add("--not-recorded", type=whole(0), help="rows lost, on the closing of a pass")
    add("--waited", type=duration, help="seconds the pass waited for its place")
    add("--refused-by", action="append", type=identifier, help="launch check that refused the pass")
    add("--red-output-days", type=whole(1), help="days a red output is kept")
    add("--red-output-kb", type=whole(16), help="size above which a kept output is cut, in KiB")
    add("--red-outputs-total-kb", type=whole(1), help="size the kept outputs may take together, in KiB")
    add("--counts-only", action="store_true", help="read --output for the cause and the counts only: no copy, no failed test")
    return parser


def check_call(args):
    if args.waited is not None and args.suite is not None:
        raise NotRecorded("--waited: on a call about the pass only")
    if args.refused_by and (args.suite is not None or args.result != "refused"):
        raise NotRecorded("--refused-by: with --result refused on a call about the pass only")
    if args.open:
        if args.pid is None:
            raise NotRecorded("--pid is missing: it goes with --open")
        if args.result is not None:
            raise NotRecorded("--result: not with an opening")
        return
    if args.result is None:
        raise NotRecorded("--result is missing")
    allowed = PASS_RESULTS if args.suite is None else SUITE_RESULTS
    if args.result not in allowed:
        raise NotRecorded(f"--result {args.result}: one of {', '.join(allowed)}")
    if args.seconds is None and args.result != "not-proven":
        raise NotRecorded("--seconds is missing")


def too_long(*_):
    os.write(1, b"not recorded: too long\n")
    os._exit(0)


def main_record(argv):
    try:
        signal.signal(signal.SIGALRM, too_long)
        signal.alarm(TOTAL_LIMIT)
        args = record_parser().parse_args(argv)
        check_call(args)
        print(f"recorded: {record(args)}")
    except NotRecorded as error:
        print("not recorded: " + " ".join(str(error).split()))
    except SystemExit:
        raise
    except Exception as error:   # whatever happens, the call never fails a run
        print(f"not recorded: {type(error).__name__}")
    return 0


# Summary

def minutes(seconds):
    return f"{seconds / 60:.1f}"


def ranked(rows, key):
    """[(name, seconds)], the longest first."""
    totals = {}
    for row in rows:
        totals[row[key]] = totals.get(row[key], 0) + (row["seconds"] or 0)
    return sorted(totals.items(), key=lambda item: (-item[1], str(item[0])))


def listed(pairs):
    return ", ".join(f"{name} {minutes(seconds)}" for name, seconds in pairs)


def shown(value, unit=""):
    return "unknown" if value is None else f"{value}{unit}"


def proposed_limits(runs):
    """A line per suite with enough green runs: twice the longest, a floor under it. Nothing is ever applied."""
    greens, now = {}, {}
    for run in runs:   # in the order of the record: the last limit seen is the one in force
        key = (run["project"], run["suite"])
        if run["time_limit"] is not None:
            now[key] = run["time_limit"]
        if run["result"] == "green" and run["seconds"] is not None:
            greens.setdefault(key, []).append(run["seconds"])
    return [f"limit proposed: {key[1]} {max(math.ceil(2 * max(seconds)), PROPOSAL_FLOOR)} s (now {shown(now.get(key), ' s')})"
            for key, seconds in sorted(greens.items(), key=str) if len(seconds) >= PROPOSAL_RUNS]


def as_red(run):
    """The run as a red one, or None; a run left open by a dead launcher is a red, interrupted and of unknown duration."""
    if run["result"] is None and run["pid"] and not alive(run["pid"], run["pid_started"]):
        return {**run, "cause": "interrupted", "seconds": None}
    return run if run["result"] == "red" else None


def summary_lines(runs, passes, checks):
    reds = [red for red in map(as_red, runs) if red]
    lost = sum(run["seconds"] or 0 for run in reds)
    first = f"lost: {minutes(lost)} minutes, {len(reds)} red suite run{'' if len(reds) == 1 else 's'}"
    unknown_durations = sum(run["seconds"] is None for run in reds)
    if unknown_durations:
        first += f", {unknown_durations} of unknown duration"
    lines = [first]
    if reds:
        unknown = [run for run in reds if run["cause"] == "unknown"]
        part = sum(run["seconds"] or 0 for run in unknown)
        lines.append(f"unknown cause: {minutes(part)} minutes ({round(100 * part / lost) if lost else 0} %)")
        lines.append(f"by cause: {listed(ranked(reds, 'cause'))}")
        lines.append(f"by suite: {listed(ranked(reds, 'suite')[:5])}")
        unseen = [run for run in unknown if run["tests"] is None]
        if unseen:
            lines.append(f"unknown without a test summary: {listed(ranked(unseen, 'suite')[:5])}")
    for run in reds:
        if run["cause"] == "timeout":
            lines.append(f"timeout: {run['suite']}, limit {shown(run['time_limit'], ' s')}, "
                         f"silent {shown(run['silent_seconds'], ' s')}, test in progress {shown(run['test_in_progress'])}")
    again = [run for run in reds if run["cause"] == "second_attempt"]
    if again:
        lines.append(f"passed on a second attempt: {listed(ranked(again, 'suite'))}")
    refused = sum(row["result"] == "refused" for row in passes)
    if refused:
        lines.append(f"refused starts: {refused}")
    if checks:
        counts = sorted((name, checks.count(name)) for name in set(checks))
        lines.append("refused by a launch check: " + ", ".join(f"{name} {number}" for name, number in counts))
    missing = sum(row["not_recorded"] or 0 for row in passes)
    if missing:
        lines.append(f"rows not recorded: {missing}")
    return lines + proposed_limits(runs)


def since_date(text):
    day = datetime.datetime.strptime(text, "%Y-%m-%d")
    return int(day.replace(tzinfo=datetime.timezone.utc).timestamp())


def main_summary(argv):
    parser = argparse.ArgumentParser(prog="test_runs.py summary", allow_abbrev=False, description="Say where the minutes are lost.")
    parser.add_argument("--records", required=True, type=Path, help="folder of the record")
    parser.add_argument("--project")
    parser.add_argument("--since", type=since_date, help="YYYY-MM-DD")
    args = parser.parse_args(argv)
    database = args.records.resolve() / DATABASE
    runs, passes, checks = [], [], []
    if database.exists():
        try:
            connection = sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True, timeout=STEP_LIMIT)
            connection.row_factory = sqlite3.Row
            values = {"project": args.project, "since": args.since}
            passes = [dict(row) for row in connection.execute(
                'SELECT * FROM "pass" WHERE (:project IS NULL OR project = :project) '
                "AND (:since IS NULL OR started >= :since)", values)]
            runs = [dict(row) for row in connection.execute(
                'SELECT r.*, p.project FROM suite_run r JOIN "pass" p ON p.id = r.pass_id WHERE (:project IS NULL OR p.project = :project) '
                "AND (:since IS NULL OR r.started >= :since) ORDER BY r.id", values)]
            if connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'refused_check'").fetchone():
                kept = {row["id"] for row in passes}
                checks = [row["name"] for row in connection.execute("SELECT pass_id, name FROM refused_check") if row["pass_id"] in kept]
            connection.close()
        except sqlite3.Error:
            print("record unreadable")
            return 1
    print("\n".join(summary_lines(runs, passes, checks) if runs or passes else ["no run recorded"]))
    return 0


def read_record(records, sql, values):
    """The rows of one reading, none when there is no record; sqlite3.Error when it cannot be read."""
    database = records.resolve() / DATABASE
    if not database.exists():
        return []
    connection = sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True, timeout=STEP_LIMIT)
    try:
        return connection.execute(sql, values).fetchall()
    finally:
        connection.close()


def main_usual(argv):
    parser = argparse.ArgumentParser(prog="test_runs.py usual", allow_abbrev=False, description="The usual duration of each suite.")
    parser.add_argument("--records", required=True, type=Path)
    parser.add_argument("--project", required=True)
    args = parser.parse_args(argv)
    signal.alarm(STEP_LIMIT)
    try:
        rows = read_record(args.records, 'SELECT r.suite, r.seconds FROM suite_run r JOIN "pass" p ON p.id = r.pass_id '
                           "WHERE p.project = ? AND r.result = 'green' AND r.seconds IS NOT NULL ORDER BY r.id", (args.project,))
    except sqlite3.Error:
        return 1
    suites = {}
    for suite, seconds in rows:
        suites.setdefault(suite, []).append(seconds)
    for suite, seconds in suites.items():
        last = seconds[-USUAL_RUNS:]
        print(suite, int(statistics.median(last) + 0.5), len(last))
    return 0


def main_waited(argv):
    """Since the first start that the lock refused, after which no full pass of the same branch and commit has started."""
    parser = argparse.ArgumentParser(prog="test_runs.py waited", allow_abbrev=False, description="Seconds waited for a place.")
    parser.add_argument("--records", required=True, type=Path)
    parser.add_argument("--project", required=True)
    parser.add_argument("--root", required=True)
    parser.add_argument("--branch")
    args = parser.parse_args(argv)
    signal.alarm(TOTAL_LIMIT)
    commit, branch, _ = tree_state(args.root)
    try:
        named = read_record(args.records, "SELECT 1 FROM sqlite_master WHERE name = 'refused_check'", ())
        unchecked = "NOT EXISTS (SELECT 1 FROM refused_check c WHERE c.pass_id = p.id)" if named else "1"
        rows = read_record(args.records, f'SELECT p.result, p.started, {unchecked} FROM "pass" p WHERE p.project = ? AND '
                           "p.branch IS ? AND p.commit_id IS ? AND p.kind = 'full' ORDER BY p.rowid",
                           (args.project, args.branch or branch, commit))
    except sqlite3.Error:
        return 1
    first = None
    for result, started, by_lock in rows:
        if result != "refused":
            first = None
        elif by_lock and first is None:
            first = started
    print(0 if first is None else max(int(time.time()) - first, 0))
    return 0


def reds(records, project, commit):
    """The red suites of the newest finished pass of `commit` that is not named; none when there is no record; sqlite3.Error when unreadable.

    Finished: closed as green, red or incomplete, or written by a launcher that neither opens nor closes its passes.

    A suite is red when its last run of that pass is. `first_run`: no earlier pass ran it on this commit.
    """
    found = read_record(records, 'SELECT id FROM "pass" WHERE project = ? AND commit_id = ? AND kind IS NOT \'named\' '
                        "AND (result IN ('green', 'red', 'incomplete') OR (result IS NULL AND pid IS NULL)) "
                        "ORDER BY rowid DESC LIMIT 1", (project, commit))
    if not found:
        return []
    pass_id, runs = found[0][0], {}
    for number, suite, result, cause in read_record(records, "SELECT id, suite, result, cause FROM suite_run WHERE pass_id = ? ORDER BY id",
                                                    (pass_id,)):
        first = runs[suite][0] if suite in runs else number
        runs[suite] = first, result, cause
    lines = []
    for suite, (first, result, cause) in runs.items():
        if result != "red":
            continue
        earlier = read_record(records, 'SELECT 1 FROM suite_run r JOIN "pass" p ON p.id = r.pass_id WHERE r.suite = ? AND p.project = ? '
                              "AND p.commit_id = ? AND r.pass_id != ? AND r.id < ? LIMIT 1", (suite, project, commit, pass_id, first))
        greens = read_record(records, 'SELECT DISTINCT p.commit_id FROM suite_run r JOIN "pass" p ON p.id = r.pass_id WHERE r.suite = ? '
                             "AND p.project = ? AND r.result = 'green' AND p.changes = 'none' AND p.commit_id IS NOT NULL", (suite, project))
        lines.append({"suite": suite, "cause": cause or "unknown", "greens": [row[0] for row in greens], "first_run": not earlier})
    return lines


def main_reds(argv):
    parser = argparse.ArgumentParser(prog="test_runs.py reds", allow_abbrev=False, description="The red suites of a commit.")
    parser.add_argument("--records", required=True, type=Path)
    parser.add_argument("--project", required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args(argv)
    signal.alarm(TOTAL_LIMIT)
    try:
        found = reds(args.records, args.project, args.commit)
    except sqlite3.Error:
        print("record unreadable")
        return 1
    for line in found:
        print(json.dumps(line))
    return 0


def main(argv):
    if argv[:1] == ["record"]:
        return main_record(argv[1:])
    if argv[:1] == ["summary"]:
        return main_summary(argv[1:])
    if argv[:1] == ["usual"]:
        return main_usual(argv[1:])
    if argv[:1] == ["waited"]:
        return main_waited(argv[1:])
    if argv[:1] == ["reds"]:
        return main_reds(argv[1:])
    print("usage: test_runs.py record|summary|usual|waited|reds [--help]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
