#!/usr/bin/env python3
"""Check the queue of a project (one file: the order of the work and what each release holds) against an export of its tickets.

    python3 -I <version>/tools/queue_check.py <project> [--short]

Settings, section `queue` of <project>/workshop.json: `file` (the queue), `tickets` (the JSON export), `statuses`, `ready`, `started`
and `max_age_days`. A path is relative to the project, absolute or `~/...`. Settings and formats: docs/queue.md.
The tool only reads these files: it writes nothing and calls neither the network nor any other program.

`--short` prints one line holding every gap, or nothing when there is none.
Exit codes: 0 no gap; 1 gaps; 2 usage; 3 queue or export unreadable, malformed or too old; 78 settings refused.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import workshop_settings  # noqa: E402

REF = r"R-\d+|#\d+"
ENTRY = re.compile(rf"(?:- )?({REF})(?:\s*\|\s*ahead:\s*(\S.*?))?\s*")
TITLE_KEY = re.compile(r"(R-\d+)(?![\w/-])")
# Order and titles of the gaps.
KINDS = {"unknown": "unknown reference", "twice": "listed twice", "closed": "closed but still queued",
         "order": "placed before its dependency", "jumped": "started ahead without a reason",
         "outside": "started but not in the queue",
         "missing": "in a release but not in the queue", "release": "queued under another release"}
SHOWN = 5  # per kind, in the short line


class Unreadable(Exception):
    """The queue or the export cannot be read as described: nothing is checked."""


def read_queue(path):
    """[(reference, release or None, reason or None)] in the order of the file."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        raise Unreadable(f"queue unreadable: {path.name}") from None
    entries, release, releases = [], None, set()
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if line.startswith("## "):
            release = line[3:].strip()
            releases.add(release)
        elif line and not (line.startswith("#") and not re.match(r"#(?:\d|#)", line)):
            found = ENTRY.fullmatch(line)
            if not found:
                raise Unreadable(f"queue line {number} not understood")
            entries.append((found[1], release, found[2]))
    if not entries or not releases:
        raise Unreadable("queue without an entry or without a `## <release>` line")
    return entries, releases


def read_tickets(path, statuses, max_age_days):
    """{number: ticket} of the export `{"date": ..., "issues": [...]}`; every field the checks read must be there with its type."""
    fields = {"number": int, "title": str, "state": str, "status": (str, type(None)), "parent": (int, type(None)),
              "blocked_by": list}
    try:
        export = json.loads(path.read_text(encoding="utf-8-sig"))
        age = (datetime.date.today() - datetime.date.fromisoformat(export["date"])).days
        issues = export["issues"]
        if not issues or not isinstance(issues, list):
            raise ValueError
        for ticket in issues:
            if any(not isinstance(ticket[name], kind) for name, kind in fields.items()):
                raise ValueError
            if ticket["state"] not in ("open", "closed") or any(not isinstance(n, int) for n in ticket["blocked_by"]):
                raise ValueError
            milestone = ticket["milestone"]
            ticket["release"] = None if milestone is None else str(milestone["title"])
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        raise Unreadable(f"ticket export unreadable or incomplete: {path.name}") from None
    if not 0 <= age <= max_age_days:
        raise Unreadable(f"ticket export dated {export['date']}: make a new one")
    unknown = sorted({ticket["status"] for ticket in issues} - set(statuses) - {None})
    if unknown:
        raise Unreadable(f"status of the export missing from queue.statuses: {', '.join(unknown)}")
    return {ticket["number"]: ticket for ticket in issues}


def gaps(entries, releases, tickets, ready, started):
    """[(kind, text)] for one queue and one export."""
    found, names, keys = [], {}, {}
    for number, ticket in tickets.items():
        # A sub-ticket's title starts with the key of its parent: only the parent carries it.
        key = TITLE_KEY.match(ticket["title"]) if ticket["parent"] is None else None
        names[number] = key[1] if key else f"#{number}"
        keys[f"#{number}"] = [number]
        if key:
            keys.setdefault(key[1], []).append(number)
    # A release no ticket carries is most likely misspelled: its missing tickets would go unseen.
    carried = {ticket["release"] for ticket in tickets.values()}
    found += [("unknown", f"release {name}") for name in sorted(releases - carried)]
    queued = {}  # number -> (position, release, reason)
    for position, (ref, release, reason) in enumerate(entries):
        numbers = keys.get(ref, [])
        numbers = [n for n in numbers if tickets[n]["state"] == "open"] or numbers
        if len(numbers) != 1:  # none, or a key that several tickets carry
            found.append(("unknown", ref))
        elif numbers[0] in queued:
            found.append(("twice", ref))
        else:
            queued[numbers[0]] = (position, release, reason)

    def open_blockers(number):
        return [n for n in tickets[number]["blocked_by"] if n not in tickets or tickets[n]["state"] == "open"]

    def subject(number):
        seen = {number}  # parents that loop stop the climb
        while (parent := tickets[number]["parent"]) in tickets and parent not in seen:
            seen.add(parent)
            number = parent
        return number

    waiting = []  # ready, not started, met so far in the order of the queue
    for number, (position, release, reason) in sorted(queued.items(), key=lambda item: item[1][0]):
        ticket, name = tickets[number], names[number]
        found += [("unknown", f"#{n} (dependency of {name})") for n in ticket["blocked_by"] if n not in tickets]
        if ticket["state"] == "closed":
            found.append(("closed", name))
            continue
        for blocker in [n for n in open_blockers(number) if n in tickets]:
            needed = blocker if blocker in queued else subject(blocker)  # a sub-ticket is queued through its parent
            if needed != number and (needed not in queued or queued[needed][0] > position):
                found.append(("order", f"{name} needs {names[needed]}"))
        if release != ticket["release"]:
            found.append(("release", f"{name} ({ticket['release'] or 'no release'})"))
        if ticket["status"] in started:
            if waiting and not reason:
                found.append(("jumped", f"{name} passed {waiting[0]}"))
        elif ticket["status"] in ready and not open_blockers(number):
            waiting.append(name)
    for number, ticket in sorted(tickets.items()):
        # A sub-ticket follows its parent: only the parent is a subject of the queue.
        if ticket["state"] != "open" or ticket["parent"] is not None or number in queued:
            continue
        if ticket["status"] in started:
            found.append(("outside", names[number]))
        elif ticket["release"] in releases:
            found.append(("missing", f"{names[number]} ({ticket['release']})"))
    return found


def report(found, short):
    by_kind = [(title, [text for kind, text in found if kind == code]) for code, title in KINDS.items()]
    by_kind = [(title, texts) for title, texts in by_kind if texts]
    if not short:
        return "\n".join(f"{title}: {text}" for title, texts in by_kind for text in texts)
    parts = [f"{title}: {', '.join(texts[:SHOWN])}" + (f" (+{len(texts) - SHOWN})" if len(texts) > SHOWN else "")
             for title, texts in by_kind]
    return "queue: " + "; ".join(parts) if parts else ""


def settings(project):
    kinds = {"file": str, "tickets": str, "statuses": list, "ready": list, "started": list, "max_age_days": int}
    values = {name: workshop_settings.read(project, "queue", name, kind) for name, kind in kinds.items()}
    for name, value in values.items():
        wrong = value < 0 if name == "max_age_days" else not value
        if name in ("ready", "started"):
            wrong = wrong or not set(value) <= set(values["statuses"])
        if wrong:
            raise workshop_settings.SettingsError(f"{workshop_settings.NAME}: queue.{name} is empty or not admitted")
    for name in ("file", "tickets"):
        values[name] = project / Path(values[name]).expanduser()  # an absolute path replaces the project
    return values


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check the queue of a project against an export of its tickets.")
    parser.add_argument("project", type=Path, help="root of the project, which holds workshop.json")
    parser.add_argument("--short", action="store_true", help="one line of gaps, or nothing")
    args = parser.parse_args(argv)
    try:
        values = settings(args.project.resolve())
        entries, releases = read_queue(values["file"])
        tickets = read_tickets(values["tickets"], values["statuses"], values["max_age_days"])
    except workshop_settings.SettingsError as error:
        print(f"queue_check: {error}", file=sys.stderr)
        return 78
    except (Unreadable, RuntimeError) as error:  # RuntimeError: `~` without a home folder
        print(f"queue_check: {error}", file=sys.stderr)
        return 3
    found = gaps(entries, releases, tickets, set(values["ready"]), set(values["started"]))
    if found:
        print(report(found, args.short))
    elif not args.short:
        print(f"queue_check: {len(entries)} entries, no gap")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
