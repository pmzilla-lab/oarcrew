#!/usr/bin/env python3
"""Export every ticket of the project's tracker to one file, and check it by counting.

    python3 -I tools/tickets_export.py export --into <new file>
    python3 -I tools/tickets_export.py check <file>

Settings, section `tickets_export` of the `workshop.json` at the root of the tree that holds the tool, two commands as lists of words
(run at that root, no shell): `list_command` prints `{"issues": [...]}`, every ticket, open and closed, each with an integer `number`,
a `state` (`open` or `closed`) and, when the project exports them, its list `comments`; `count_command` prints what the tracker itself
counts, `{"total": n, "open": n, "closed": n}`, with `"comments": n` when the comments are exported. The counts must be asked of the
tracker another way than the list, or a truncated list would confirm itself. This tool knows no ticket service and writes nothing to it.

`export` never replaces a file and never writes inside a Git repository. It writes the file readable by its owner alone, reads it
back and compares it with the counts; a file that does not match is removed. `check` compares a file already written with the counts of the tracker now.
The tickets hold whatever their authors typed: keep the file out of any repository.
Exit codes: 0 the file matches the counts; 1 it does not, or a command failed; 2 usage or setting. Standard library only.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECTION = "tickets_export"
TIMEOUT = 600
STATES = ("open", "closed")


class Stop(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def command(key):
    path = Path(__file__).resolve().parent / "workshop_settings.py"
    try:
        spec = importlib.util.spec_from_file_location("workshop_settings", path)
        reader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reader)
        words = reader.read(ROOT, SECTION, key, list)
    except Exception:   # a missing reader or a refused setting: nothing is run
        raise Stop(2, f"setting {SECTION}.{key} missing or unreadable") from None
    if not words:
        raise Stop(2, f"setting {SECTION}.{key} is empty")
    return words


def answer(key, words):
    """The JSON object a command of the project prints. Its output is never quoted: it holds the tickets."""
    try:
        result = subprocess.run(words, capture_output=True, cwd=ROOT, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise Stop(1, f"{key}: the command could not be started or did not finish") from None
    if result.returncode != 0:
        raise Stop(1, f"{key}: the command failed (code {result.returncode})")
    return parsed(key, result.stdout)


def parsed(name, raw):
    try:
        value = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise Stop(1, f"{name}: unreadable JSON") from None
    if not isinstance(value, dict):
        raise Stop(1, f"{name}: a JSON object is expected")
    return value


def counted(export):
    """The counts of an export; refused when a ticket cannot be counted once."""
    issues = export.get("issues")
    if not isinstance(issues, list):
        raise Stop(1, 'export: list "issues" missing')
    numbers, found, comments, with_comments = set(), dict.fromkeys(STATES, 0), 0, 0
    for issue in issues:
        number = issue.get("number") if isinstance(issue, dict) else None
        if type(number) is not int:
            raise Stop(1, "export: a ticket has no number")
        if number in numbers:
            raise Stop(1, f"export: ticket {number} appears twice")
        numbers.add(number)
        if issue.get("state") not in STATES:
            raise Stop(1, f"export: ticket {number}: unknown state")
        found[issue["state"]] += 1
        if isinstance(issue.get("comments"), list):
            with_comments += 1
            comments += len(issue["comments"])
    if with_comments not in (0, len(issues)):
        raise Stop(1, f"export: comments present on only {with_comments} of {len(issues)} ticket(s)")
    counts = {"total": len(issues), **found}
    if with_comments:
        counts["comments"] = comments
    return counts


def compare(export, expected):
    """The line that says what matches; Stop(1) on the first gap."""
    counts = counted(export)
    for key in ("total", *STATES, *(("comments",) if "comments" in expected else ())):
        if type(expected.get(key)) is not int:
            raise Stop(1, f'count_command: number "{key}" missing')
    if ("comments" in counts) != ("comments" in expected) and counts["total"]:
        raise Stop(1, "comments counted on one side only (export or count_command)")
    for key, value in counts.items():
        if key in expected and expected[key] != value:
            raise Stop(1, f'mismatch on "{key}": {value} in the file, {expected[key]} according to the source')
    comments = f", {counts['comments']} comment(s)" if "comments" in counts else ", comments not exported"
    return f"{counts['total']} ticket(s): {counts['open']} open, {counts['closed']} closed{comments}"


def read_back(path):
    try:
        raw = Path(path).read_bytes()
    except OSError:
        raise Stop(1, "unreadable file") from None
    return parsed("file", raw)


def in_repository(path):
    """Whether a folder above the file holds `.git`: a folder in a clone, a file in a worktree."""
    folder = Path(path).resolve().parent
    return any(os.path.lexists(above / ".git") for above in (folder, *folder.parents))


def export(into):
    list_words, count_words = command("list_command"), command("count_command")
    if os.path.lexists(into):
        raise Stop(2, "the file already exists: nothing is replaced")
    if in_repository(into):
        raise Stop(2, "the file would be inside a Git repository: nothing is written")
    tickets = answer("list_command", list_words)
    try:
        descriptor = os.open(into, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError:
        raise Stop(2, "the file cannot be created") from None
    matches = False
    try:
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(json.dumps(tickets).encode("ascii"))
        except OSError:
            raise Stop(1, "cannot write the file") from None
        line = compare(read_back(into), answer("count_command", count_words))
        matches = True
    finally:
        if not matches:
            Path(into).unlink(missing_ok=True)
    return line


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tickets_export.py", description="Export the tickets and check the file by counting.")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("export").add_argument("--into", required=True)
    sub.add_parser("check").add_argument("file")
    args = parser.parse_args(argv)
    try:
        if args.action == "export":
            line = export(args.into)
        else:
            words = command("count_command")
            line = compare(read_back(args.file), answer("count_command", words))
    except Stop as stop:
        print(f"tickets export: {stop}", file=sys.stderr)
        return stop.code
    print(f"tickets export: matches: {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
