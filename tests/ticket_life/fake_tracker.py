"""A tracker played by a command that keeps its tickets in one JSON file and records every write. Invented data, no network.

    fake_tracker.py <folder> read
    fake_tracker.py <folder> write      (one JSON object on the input: the ticket number and only the fields to set)

A file `read-down` or `write-down` in the folder makes that command fail, as a tracker that does not answer; `write-down-<number>`
fails the writes of that ticket alone.
`read` prints the queue export (docs/queue.md) plus rank, expected, comments, reopened_at, status_changed_at, and the releases.
"""
import json
import sys
from pathlib import Path

REOPENED_AT = "2026-03-10T09:00:00Z"
FIELDS = {"number", "status", "state", "rank", "expected", "release", "comment"}

folder, action = Path(sys.argv[1]), sys.argv[2]
state = folder / "tickets.json"
if (folder / f"{action}-down").exists():
    sys.exit(1)
data = json.loads(state.read_text(encoding="utf-8"))
if action == "read":
    print(json.dumps(data))
    sys.exit(0)
change = json.load(sys.stdin)
if (folder / f"write-down-{change['number']}").exists():   # the write of this ticket alone fails
    sys.exit(1)
if set(change) - FIELDS:
    sys.exit(f"unknown field: {sorted(set(change) - FIELDS)}")
with (folder / "writes.jsonl").open("a", encoding="utf-8") as stream:
    stream.write(json.dumps(change) + "\n")
ticket = next(item for item in data["issues"] if item["number"] == change["number"])
if ticket["state"] == "closed" and change.get("state") == "open":
    ticket["reopened_at"] = REOPENED_AT
for name in ("status", "state", "rank", "expected"):
    if name in change:
        ticket[name] = change[name]
if "release" in change:
    ticket["milestone"] = {"title": change["release"]} if change["release"] else None
if "comment" in change:
    ticket["comments"].append(change["comment"])
state.write_text(json.dumps(data), encoding="utf-8")
