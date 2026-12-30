"""Project module of an invented bike rental project, laid beside the pilot under the name pilot_project.py by the test case.

The lock of the invented project is one small JSON file in the common Git folder: branch, start, token, pid, worktrees (a list of paths, or
null when no list can be read). It is stale when its process is gone or when it is older than BIKE_LOCK_MAX_AGE seconds.
"""
import json
import os
import subprocess
import time
from pathlib import Path

NOTES_FOLDER = "bike-notes"
SNAPSHOT_FILE = "queue.json"
PENDING_FILE = "steps/pending.md"
LOCK_NAME = "bike-finish.json"
GRACE = 60


def _record(common, now):
    path = Path(common) / LOCK_NAME
    try:
        age = time.time() - path.stat().st_mtime
    except FileNotFoundError:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    now = int(time.time()) if now is None else now
    pid, start = data.get("pid"), data.get("start")
    stale = not pid and age > GRACE
    if pid:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            stale = True
        except PermissionError:
            pass
    if start is not None and now - start > int(os.environ.get("BIKE_LOCK_MAX_AGE", "21600")):
        stale = True
    return {"branch": data.get("branch", "?"), "start": start, "token": data.get("token", ""), "worktrees": data.get("worktrees"), "stale": stale}


def read_lock(common, now=None):
    record = _record(common, now)
    return None if record is None else {"branch": record["branch"], "start": record["start"], "stale": record["stale"]}


def clock_text(start):
    return time.strftime("%H:%M", time.localtime(start))


def freeze_scope(common, now=None):
    record = _record(common, now)
    if record is None:
        return {"branch": None, "start": None, "token": None, "worktrees": [], "stale": False, "held": False}
    listed = record["worktrees"]
    return {"branch": record["branch"], "start": record["start"], "token": record["token"], "worktrees": listed or [],
            "stale": record["stale"], "held": not record["stale"], "readable": listed is not None}


def _on_main_or_detached(worktree):
    result = subprocess.run(["git", "-C", str(worktree), "symbolic-ref", "--quiet", "--short", "HEAD"], capture_output=True, text=True)
    return result.returncode != 0 or result.stdout.strip() == "main"


def freezes(common, worktree, token, protected=False, now=None, scope=None):
    scope = freeze_scope(common, now) if scope is None else scope
    if not scope["held"] or (token and token == scope["token"]):
        return None
    listed = [os.path.realpath(path) for path in scope["worktrees"]]
    if not scope.get("readable") or os.path.realpath(worktree) in listed or (protected and _on_main_or_detached(worktree)):
        return scope
    return None


def note_has_name(text):
    """True when the text holds an invented name or identifier; raises when the lists cannot be read or hold nothing."""
    names = Path(os.environ["BIKE_NAMES"]).read_text(encoding="utf-8").splitlines()
    wanted = [line.strip().lower() for line in names if line.strip() and not line.startswith("#")]
    if not wanted:
        raise ValueError("empty list of names")
    identifiers = Path(os.environ["BIKE_WORKSPACE"]) / ".bike" / "identifiers.txt"
    wanted += [line.strip().lower() for line in identifiers.read_text(encoding="utf-8").splitlines() if line.strip()]
    return any(word in text.lower() for word in wanted)
