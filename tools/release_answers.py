#!/usr/bin/env python3
"""Add one user's three yes/no answers to the totals of a release, or show these totals.

    python3.15 -I -B <version>/tools/release_answers.py <project> <release> [<used> <decision> <miss>]

The answers file, `release-answers.json` in the folder of `folders.workshop`, holds totals only: no name, date or comment.
Nothing is sent. Two commands at the same moment are not handled: one person types.

Exit codes: 0 added or shown; 2 usage; 3 answers file unreadable or not written; 78 setting missing or refused.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import workshop_settings  # noqa: E402

FILE = "release-answers.json"
COUNTS = ("used", "decision", "miss")
USAGE = "usage: release_answers.py <project> <release> [<used> <decision> <miss>]  (each of the three: yes or no)"


def _once(pairs):
    """A key written twice, at either level, would drop totals without a word: the file is damaged."""
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError
    return values


def _read(path):
    """The totals by release, empty without a file; ValueError for a damaged file."""
    try:
        content = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_once)
    except (FileNotFoundError, NotADirectoryError):
        return {}
    if not isinstance(content, dict):
        raise ValueError
    for totals in content.values():
        if not isinstance(totals, dict) or set(totals) != {"answers", *COUNTS}:
            raise ValueError
        # bool is a subclass of int: true is not a number of answers.
        if any(type(number) is not int for number in totals.values()):
            raise ValueError
        if any(not 0 <= number <= totals["answers"] for number in totals.values()):
            raise ValueError
    return content


def _write(path, content):
    """Written beside the file, then put in its place: the former file stays whole until then."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{FILE}.")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o600)
            json.dump(content, stream)
        os.replace(temporary, path)
    finally:
        if os.path.lexists(temporary):
            os.unlink(temporary)


def _line(release, totals):
    if not totals or not totals["answers"]:
        return f"{release}: no answer, use unknown"
    number = totals["answers"]
    return (f"{release}: {number} answer{'s' if number > 1 else ''}; used it {totals['used']}, "
            f"changed a decision {totals['decision']}, would miss it {totals['miss']}")


def main(arguments):
    if len(arguments) not in (2, 5):
        print(USAGE, file=sys.stderr)
        return 2
    project, release, *words = arguments
    if not 0 < len(release) <= 80 or not release.isprintable() or any(word not in ("yes", "no") for word in words):
        print(USAGE, file=sys.stderr)
        return 2
    try:
        folder = workshop_settings.read(project, "folders", "workshop", str)
    except workshop_settings.SettingsError as error:
        print(f"release_answers: {error}", file=sys.stderr)
        return 78
    # A relative folder is read from the project, never from the current folder.
    path = Path(project, os.path.expanduser(folder), FILE)
    try:
        content = _read(path)
    except (OSError, ValueError, RecursionError):
        print(f"release_answers: {FILE} is unreadable", file=sys.stderr)
        return 3
    if words:
        totals = content.setdefault(release, dict.fromkeys(("answers", *COUNTS), 0))
        totals["answers"] += 1
        for key, word in zip(COUNTS, words):
            totals[key] += word == "yes"
        try:
            _write(path, content)
        except OSError:
            print(f"release_answers: {FILE} cannot be written", file=sys.stderr)
            return 3
    print(_line(release, content.get(release)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
