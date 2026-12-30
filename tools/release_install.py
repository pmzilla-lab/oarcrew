#!/usr/bin/env python3
"""Lay the frozen copy of the publication script with its reviewed settings and their fingerprints.

    python3 -I -B tools/release_install.py lay <folder> --settings <file>

The folder must not exist. It receives publish_release.py, settings.json and fingerprints.tsv; publish_release.py refuses to run when
one of them differs. Refused in a session. Codes: 0 laid, 2 usage or folder already there, 3 session, 4 settings refused.
"""
import os
import sys

if __name__ == "__main__" and not sys.flags.isolated:
    os.execv(sys.executable, [sys.executable, "-I", "-B", *sys.argv])

import importlib.util
import shutil
from pathlib import Path

USAGE = "release_install: usage: release_install.py lay <folder> --settings <file>"


def load():
    """The script to lay, loaded from beside this file, without leaving a cache."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("publish_release", Path(__file__).resolve().parent / "publish_release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv):
    if len(argv) != 4 or argv[0] != "lay" or argv[2] != "--settings":
        print(USAGE)
        return 2
    if "CLAUDECODE" in os.environ:
        print("release_install: laying is the author's gesture: refused in a session")
        return 3
    publish, folder = load(), Path(argv[1])
    try:
        content = Path(argv[3]).read_bytes()
        publish.parse_settings(content.decode("utf-8"))
    except (OSError, ValueError, publish.Refusal) as problem:
        print(f"release_install: settings refused: {problem}")
        return 4
    if folder.exists() or folder.is_symlink():
        print("release_install: the folder already exists; lay into a new folder")
        return 2
    partial = folder.with_name(folder.name + ".partial")
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    files = {publish.SCRIPT: (Path(publish.__file__)).read_bytes(), publish.SETTINGS: content}
    for name, data in files.items():
        (partial / name).write_bytes(data)
    lines = "".join(f"{name}\t{publish.sha(data)}\n" for name, data in sorted(files.items()))
    (partial / publish.FINGERPRINTS).write_text(lines, encoding="utf-8")
    for path in partial.iterdir():
        path.chmod(0o444)
    partial.rename(folder)
    print(lines, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
