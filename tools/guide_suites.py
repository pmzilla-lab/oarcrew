#!/usr/bin/env python3
"""The suites of the guide: one list, with one name per command, and the command that plays them for the check of main.

    python3.15 -I -B tools/guide_suites.py        from the worktree of the checked commit, as ticket_life.suites_command

It plays every command of the section "Test Oarcrew itself" of docs/setup.md at the commit of the worktree, with the other launcher
settings (records, lock, time limit) of the workshop.json of the main clone, which Git ignores. That file is written in the worktree for
the launcher, which then takes the place of this process; a different one already there is never overwritten. Codes: those of
run_suites.sh (0 all green, 1 a red, 2 not proven, 75 place taken); 2 also when nothing could be started; 3 the section of the guide is
empty or names no suite. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

GUIDE = "docs/setup.md"
SUITE_SECTION = "## Test Oarcrew itself"
SUITE_FOLDER = re.compile(r"(?<![\w./-])tests/([A-Za-z0-9_-]+)")
SETTINGS = "workshop.json"
NOT_PROVEN, NO_SUITE = 2, 3


class GuideError(Exception):
    """The guide gives no list of suites."""


class NotStarted(Exception):
    pass


def guide_commands(text, section=SUITE_SECTION):
    """The commands of the suite section of the guide: its indented lines."""
    found, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.startswith(section)
        elif inside and line.startswith("    ") and line.strip():
            found.append(line.strip())
    return found


def guide_suites(text, declared=(), section=SUITE_SECTION):
    """The `declared` suites, then one per command of the guide that they do not hold word for word.

    The name is the folder under tests/; when it is taken, the first free number follows it: prices, prices-2.
    """
    commands = guide_commands(text, section)
    folders = [SUITE_FOLDER.search(command) for command in commands]
    if not commands or not all(folders):
        raise GuideError("suites of the guide: the section is empty or a command names no folder under tests/")
    suites = list(declared)
    held, names = {suite["command"] for suite in suites}, {suite["name"] for suite in suites}
    for command, folder in zip(commands, folders):
        if command in held:
            continue
        name, number = folder[1], 2
        while name in names:
            name, number = f"{folder[1]}-{number}", number + 1
        names.add(name)
        suites.append({"name": name, "folder": folder[0], "command": command})
    return suites


def git(*args):
    # A hook hands Git variables down that would name another tree.
    environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    done = subprocess.run(["git", "--no-replace-objects", *args], env=environment, stdin=subprocess.DEVNULL, capture_output=True,
                          encoding="utf-8", errors="surrogateescape")
    if done.returncode != 0:
        raise NotStarted(f"cannot read with Git: {args[0]}")
    return done.stdout


def prepare():
    """Write the settings of the run at the root of the worktree and go there."""
    tree = Path(git("rev-parse", "--show-toplevel").removesuffix("\n"))
    clone = Path(git("worktree", "list", "--porcelain").splitlines()[0].removeprefix("worktree "))
    if tree.resolve() == clone.resolve():
        raise NotStarted("run it from a worktree of the checked commit, not from the main clone")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import workshop_settings
    try:
        if not workshop_settings.keys(clone, "launcher"):   # also refuses a link, a duplicate key and an unreadable file
            raise NotStarted(f"{SETTINGS} of the main clone: section launcher is missing")
    except workshop_settings.SettingsError as error:
        raise NotStarted(f"main clone: {error}") from None
    content = json.loads((clone / SETTINGS).read_text(encoding="utf-8"))
    content["launcher"]["suites"] = guide_suites(git("show", f"HEAD:{GUIDE}"))
    text, target = json.dumps(content), tree / SETTINGS
    try:
        with open(target, "x", encoding="utf-8") as handle:
            handle.write(text)
    except FileExistsError:   # left by an earlier run of this command: the same text
        if target.is_symlink() or target.read_text(encoding="utf-8") != text:
            raise NotStarted(f"the worktree already holds another {SETTINGS}") from None
    os.chdir(tree)


def main(argv):
    try:
        if argv:
            raise NotStarted("no argument is expected")
        prepare()
        launcher = str(Path(__file__).resolve().parent / "run_suites.sh")
        os.execv("/bin/bash", ["/bin/bash", launcher])   # its codes and the signals it gets are its own
    except GuideError as error:
        print(f"guide_suites: {error}", file=sys.stderr)
        return NO_SUITE
    except (NotStarted, OSError, ValueError) as error:
        print(f"guide_suites: no suite started: {error}", file=sys.stderr)
        return NOT_PROVEN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
