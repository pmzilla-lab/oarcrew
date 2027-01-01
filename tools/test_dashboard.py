#!/usr/bin/env python3
"""The page of the test runs, made to decide what to repair, split or stop running. Standard library only.

    test_dashboard.py --records <folder> --project <name> [--days 14] [--main main]

Reads the record that test_runs.py writes, without changing it, and replaces dashboard-<project>.html beside it, readable
by you alone. The page holds no script and loads nothing. Exit codes: 0 written, or no run recorded; 1 the record
cannot be read or the page cannot be written, and the former page stays; 2 wrong argument.
"""
from __future__ import annotations

import argparse
import datetime
import html
import os
import re
import sqlite3
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the folder of the tool out
import test_runs  # noqa: E402

DAY = 86400
SHOWN_LINES = 10       # lines of a table; the rest is one line
COMPARED_RUNS = 10     # finished runs each period must hold to be compared
NOT_THE_CODE = ("second_attempt", "machine", "interrupted")
CAUSE_WORDS = {"assertion": "failed test (defect or changed text)", "error": "test in error",
               "timeout": "time limit reached", "second_attempt": "passed on a second attempt"}
CANDIDATE = "A candidate is a need whose run was red. It is not a proven cause."
STYLE = """:root { color-scheme: light dark; }
body { font-family: system-ui, sans-serif; line-height: 1.4; margin: 0 auto; max-width: 60rem; padding: 1rem; }
.table { overflow-x: auto; }
table { border-collapse: collapse; }
caption { text-align: left; padding: 0.25rem 0; }
th, td { border: 1px solid GrayText; padding: 0.25rem 0.5rem; text-align: right; }
th:first-child { text-align: left; }"""


class LaterFormat(Exception):
    pass


# Reading

def read_record(database, project):
    """(suite runs of the project in the order they started, its passes), as they are at one moment."""
    connection = sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True, timeout=test_runs.STEP_LIMIT, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("BEGIN")
        if connection.execute("PRAGMA user_version").fetchone()[0] > test_runs.FORMAT:
            raise LaterFormat

        def rows(sql):
            return [dict(row) for row in connection.execute(sql, (project,))]

        of_project = 'JOIN "pass" p ON p.id = r.pass_id WHERE p.project = ?'
        passes = rows('SELECT started, not_recorded FROM "pass" WHERE project = ?')
        runs = rows(f"SELECT r.*, p.branch, p.ticket, p.commit_id, p.changes FROM suite_run r {of_project} ORDER BY r.started, r.id")
        by_number = {run["id"]: run for run in runs}
        for run in runs:
            run.update(failed=set(), files=[])
        for row in rows(f"SELECT f.suite_run_id, f.test FROM failing_test f JOIN suite_run r ON r.id = f.suite_run_id {of_project}"):
            by_number[row["suite_run_id"]]["failed"].add(row["test"])
        if connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'file_time'").fetchone():
            for row in rows(f"SELECT f.suite_run_id, f.file, f.seconds FROM file_time f JOIN suite_run r ON r.id = f.suite_run_id {of_project}"):
                by_number[row["suite_run_id"]]["files"].append((row["file"], row["seconds"]))
    finally:
        connection.close()
    return runs, passes


def finished_runs(runs):
    """The green and red runs; "result" says which."""
    finished = []
    for run in runs:
        red = test_runs.as_red(run)
        if red:
            finished.append({**red, "result": "red"})
        elif run["result"] == "green":
            finished.append(run)
    return finished


# Writing the parts

def total_of(durations):
    """The sum of the known durations; None when there are durations and none is known, which is not zero."""
    known = [seconds for seconds in durations if seconds is not None]
    return sum(known) if known or not durations else None


def seconds_of(runs):
    return total_of([run["seconds"] for run in runs])


def shown(seconds):
    return "unknown" if seconds is None else test_runs.minutes(seconds)


def minutes_of(runs):
    return shown(seconds_of(runs))


def counted(number, word):
    return f"{number} {word}{'' if number == 1 else 's'}"


def grouped(items, key):
    groups = {}
    for item in items:
        groups.setdefault(key(item), []).append(item)
    return groups


def paragraph(text):
    return f"<p>{html.escape(text)}</p>"


def table(caption, columns, lines):
    """A table of [(seconds that order it, [cells])], the longest first, ties by name; above ten lines, the rest is one line."""
    lines = sorted(lines, key=lambda line: (-(line[0] or 0), [str(cell) for cell in line[1]]))
    head = "".join(f'<th scope="col">{html.escape(column)}</th>' for column in columns)
    body = []
    for _, (name, *cells) in lines[:SHOWN_LINES]:
        cells = "".join(f"<td>{html.escape(str(cell))}</td>" for cell in cells)
        body.append(f'<tr><th scope="row">{html.escape(str(name))}</th>{cells}</tr>')
    parts = [f'<div class="table"><table><caption>{html.escape(caption)}</caption>', f"<thead><tr>{head}</tr></thead>",
             "<tbody>", *body, "</tbody></table></div>"]
    rest = lines[SHOWN_LINES:]
    if rest:
        parts.append(paragraph(f"and {len(rest)} more: {shown(total_of([line[0] for line in rest]))} minutes"))
    return "\n".join(parts)


# The five sections: each returns its parts, the answer line first

def reds_section(period, before, compared):
    reds = [run for run in period if run["result"] == "red"]
    old_reds = [run for run in before if run["result"] == "red"] if compared else []

    def share(red, runs):
        return f"{len(red)} of {len(runs)}" + (f" ({round(100 * len(red) / len(runs))} %)" if runs else "")

    answer = f"Red suite runs: {share(reds, period)}, "
    if compared:
        now, then = round(100 * len(reds) / len(period)), round(100 * len(old_reds) / len(before))
        word = "better" if now < then else "worse" if now > then else "same"
        answer += f"before {share(old_reds, before)}: {word}"
    else:
        answer += "before: not enough runs to compare"
    parts = [paragraph(answer)]
    if not reds and not old_reds:
        return parts
    lost = f"Lost minutes: {test_runs.minutes(seconds_of(reds) or 0)}"   # the count beside it says what is unknown
    unknown = sum(run["seconds"] is None for run in reds)
    if unknown:
        lost += f", {counted(unknown, 'red run')} of unknown duration"
    if compared:
        lost += f", before {minutes_of(old_reds)}"
    parts.append(paragraph(lost))
    runs, now, then = (grouped(found, lambda run: run["suite"]) for found in (period, reds, old_reds))
    lines = []
    for suite in {*now, *then}:
        mine = now.get(suite, [])
        former = minutes_of(then.get(suite, [])) if compared else "-"
        lines.append((seconds_of(mine), [suite, len(mine), len(runs.get(suite, [])), minutes_of(mine), former]))
    parts.append(table("Red runs by suite", ["Suite", "Red runs", "Runs", "Lost minutes", "Before"], lines))
    return parts


def causes_section(period):
    reds = [run for run in period if run["result"] == "red"]
    if not reds:
        return [paragraph("No red suite run")]
    causes = grouped(reds, lambda run: run["cause"] or "unknown")
    lost, unknown = seconds_of(reds), seconds_of(causes.get("unknown", []))
    answer = f"Unknown cause: {shown(unknown)} of {shown(lost)} lost minutes"
    if unknown is not None and lost is not None:
        answer += f" ({round(100 * unknown / lost) if lost else 0} %)"
    lines = [(seconds_of(found), [CAUSE_WORDS.get(cause, cause), len(found), minutes_of(found)]) for cause, found in causes.items()]
    return [paragraph(answer), table("Red runs by cause", ["Cause", "Red runs", "Lost minutes"], lines)]


def placed(red, reference):
    """The column of the red of a need, against the last run of its suite on main before it."""
    if red["cause"] in NOT_THE_CODE:
        return "not the code"
    if reference is None:
        return "unknown"
    if reference["result"] == "green":
        return "new"
    if (red["failed"] and red["failed"] <= reference["failed"]) or red["cause"] == reference["cause"] == "timeout":
        return "already on main"
    if reference["failed"] and red["failed"] - reference["failed"]:
        return "new"
    return "unknown"


def needs_section(finished, start, main):
    references, needs, on_main = {}, {}, []
    for run in finished:   # in the order they started: the reference seen so far is the one before this run
        red = run["result"] == "red" and run["started"] >= start
        if run["branch"] == main:
            if red:
                on_main.append(run)
            if run["changes"] == "none":
                references[run["suite"]] = run
        elif red:
            column = placed(run, references.get(run["suite"]))
            needs.setdefault(run["ticket"] or run["branch"] or "unknown", []).append((column, run))
    if not needs and not on_main:
        return [paragraph("No red suite run")]
    new = [run for found in needs.values() for column, run in found if column == "new"]
    parts = [paragraph(f"New reds: {len(new)}, {minutes_of(new)} minutes. "
                       f"Reds on main itself: {len(on_main)}, {minutes_of(on_main)} minutes")]
    if needs:
        lines = []
        for need, found in needs.items():
            columns = grouped(found, lambda pair: pair[0])
            fresh = [run for _, run in columns.get("new", [])]
            others = [len(columns.get(column, [])) for column in ("already on main", "not the code", "unknown")]
            lines.append((seconds_of(fresh), [need, len(fresh), minutes_of(fresh), *others]))
        parts.append(paragraph(CANDIDATE))
        parts.append(table("Reds by candidate need", ["Candidate need", "New", "Minutes of the new", "Already on main",
                                                       "Not the code", "Unknown"], lines))
    return parts


def again_section(finished, start):
    seen, again = {}, []
    for run in finished:
        if not (run["commit_id"] and run["changes"]):
            continue
        code = run["suite"], run["commit_id"], run["changes"]
        if code in seen and run["started"] >= start:
            again.append((seen[code], run))
        seen[code] = seen.get(code, False) or run["result"] == "green"   # whether one run of this code was green
    if not again:
        return [paragraph("No suite ran again on the same code")]
    every = [run for _, run in again]
    answer = (f"Run again on the same code: {counted(len(every), 'suite run')}, {minutes_of(every)} minutes, "
              f"of which {minutes_of([run for green, run in again if green])} after a green")
    lines = []
    for suite, found in grouped(again, lambda pair: pair[1]["suite"]).items():
        greens, reds = ([run for green, run in found if green is after] for after in (True, False))
        lines.append((seconds_of(greens + reds), [suite, len(found), minutes_of(greens), minutes_of(reds)]))
    return [paragraph(answer), table("Runs again by suite",
                                     ["Suite", "Runs again", "Minutes after a green", "Minutes after a red"], lines)]


def time_line(name, durations):
    """(total seconds, the cells of a line of the slowest suites or files)."""
    known = [seconds for seconds in durations if seconds is not None]
    median = int(statistics.median(known) + 0.5) if known else "-"
    total = total_of(durations)
    return total, [*name, len(durations), shown(total), median]


def time_section(period):
    if not period:
        return [paragraph("No finished suite run")]
    total, measured = seconds_of(period), seconds_of([run for run in period if run["files"]])
    share = f" ({round(100 * measured / total)} %)" if total and measured is not None else ""
    suites = grouped(period, lambda run: run["suite"])
    parts = [paragraph(f"Time of all suites: {shown(total)} minutes, of which "
                       f"{shown(measured)} in suites measured per file{share}"),
             table("Time by suite", ["Suite", "Runs", "Total minutes", "Median seconds"],
                   [time_line([suite], [run["seconds"] for run in found]) for suite, found in suites.items()])]
    files = {}
    for run in period:
        for name, seconds in run["files"]:
            files.setdefault((name, run["suite"]), []).append(seconds)
    if files:
        parts.append(table("Time by test file", ["File", "Suite", "Runs", "Total minutes", "Median seconds"],
                           [time_line(name, durations) for name, durations in files.items()]))
    else:
        parts.append(paragraph("No test file measured"))
    return parts


def page(runs, passes, project, days, main, now):
    finished = finished_runs(runs)
    start, earlier = now - days * DAY, now - 2 * days * DAY
    period = [run for run in finished if run["started"] >= start]
    before = [run for run in finished if earlier <= run["started"] < start]
    compared = min(len(period), len(before)) >= COMPARED_RUNS and runs[0]["started"] <= earlier
    sections = (("How many reds, and is it getting better?", reds_section(period, before, compared)),
                ("What caused them?", causes_section(period)),
                ("Which needs are candidates?", needs_section(finished, start, main)),
                ("What ran again on the same code?", again_section(finished, start)),
                ("What takes the most time?", time_section(period)))
    title = html.escape(f"Tests: {project}")
    made = datetime.datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M")
    span = counted(days, "day")
    parts = ["<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
             "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">",
             '<meta name="viewport" content="width=device-width, initial-scale=1">', f"<title>{title}</title>",
             f"<style>\n{STYLE}\n</style>", "</head>", "<body>", f"<h1>{title}</h1>",
             paragraph(f"Last {span}, compared with the {span} before. Made {made}.")]
    for heading, content in sections:
        parts += [f"<h2>{heading}</h2>", *content]
    lost = sum(row["not_recorded"] or 0 for row in passes if (row["started"] or 0) >= start)
    if lost:
        parts.append(paragraph(f"Rows not recorded: {lost}. The figures above are too low."))
    return "\n".join(parts + ["</body>", "</html>", ""])


def put(path, content):
    """Writes the page beside its place, then puts it there in one step."""
    handle, temporary = tempfile.mkstemp(prefix=".dashboard-", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", errors="replace") as out:
            os.fchmod(handle, 0o600)
            out.write(content)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def main(argv):
    parser = argparse.ArgumentParser(prog="test_dashboard.py", allow_abbrev=False, description="Write the page of the test runs.")
    parser.add_argument("--records", required=True, type=Path, help="folder of the record")
    parser.add_argument("--project", required=True, help="name of the project in the record")
    parser.add_argument("--days", default=14, type=test_runs.whole(1), help="length of the period, 14 without it")
    parser.add_argument("--main", default="main", help="name of the main branch, main without it")
    args = parser.parse_args(argv)
    folder = args.records.resolve()
    database = folder / test_runs.DATABASE
    runs, passes = [], []
    if database.exists():
        try:
            runs, passes = read_record(database, args.project)
        except LaterFormat:
            print("record of a later format")
            return 1
        except sqlite3.Error:
            print("record unreadable")
            return 1
    if not runs:
        print("no run recorded")
        return 0
    path = folder / f"dashboard-{re.sub(r'[^\w.-]', '_', args.project)}.html"
    try:
        put(path, page(runs, passes, args.project, args.days, args.main, time.time()))
    except OSError as error:
        print(f"page not written: {error.strerror or type(error).__name__}")
        return 1
    print(f"dashboard: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
