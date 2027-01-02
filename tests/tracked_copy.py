"""Copies a folder of the workshop for a suite: the files Git tracks, as they are in the working folder, and no other.
A workshop without .git (an extracted version) is copied whole. __pycache__ is never copied."""
import fnmatch
import os
import shutil
import subprocess
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[1]


def copy_tracked(source, target, workshop=WORKSHOP, without=(), dirs_exist_ok=False):
    """Copies the folder `source` of `workshop` to `target`; a file or folder whose name matches `without` is left out."""
    source, target, workshop = Path(source).resolve(), Path(target), Path(workshop).resolve()
    left_out = ("__pycache__", *without)
    if not (workshop / ".git").exists():
        shutil.copytree(source, target, ignore=shutil.ignore_patterns(*left_out), dirs_exist_ok=dirs_exist_ok)
        return
    # A hook sets these for its own repository; they must not change which one is listed here.
    environment = {name: value for name, value in os.environ.items() if name not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    listed = subprocess.run(["git", "-C", str(workshop), "ls-files", "-z", "--", source.relative_to(workshop).as_posix()],
                            check=True, capture_output=True, env=environment)
    names = [os.fsdecode(name) for name in listed.stdout.split(b"\0") if name]
    if not names:
        raise FileNotFoundError(f"nothing tracked under {source}")
    target.mkdir(parents=True, exist_ok=dirs_exist_ok)
    for name in names:
        path = workshop / name
        relative = path.relative_to(source)
        if any(fnmatch.fnmatch(part, pattern) for part in relative.parts for pattern in left_out) or not os.path.lexists(path):
            continue
        copy = target / relative
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, copy)
