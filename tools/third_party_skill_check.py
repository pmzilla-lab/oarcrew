#!/usr/bin/env python3
"""Compare a third-party skill with the file tree of its upstream commit, both ways. Read-only, offline.

    python3 -I -B tools/third_party_skill_check.py --quarantine <folder>
    python3 -I -B tools/third_party_skill_check.py --quarantine <folder> --skill-path <upstream folder> --installed <folder> [--installer]

The quarantine folder, made before the check and never edited, holds:
    files/              the upstream repository at one full commit, without its .git
    upstream-tree.txt   output of `git ls-tree -r <full commit>` in the upstream clone: the reference
    SHA256SUMS          `shasum -a 256` of every regular file of files/, paths relative to files/
    set-aside.tsv       one "upstream path<TAB>reason" line per upstream file that is not installed; may be empty
    adapted.tsv         only with --installer (skill laid by an installer): "installed path<TAB>reason" per generated or adapted file

First form: files/ against the tree listing. Second form: the same, then, when it has no gap, the installed folder against the expected list:
the files under <upstream folder> ("." for the whole repository) and the licence files of the upstream root, minus set-aside.tsv. An
upstream file that is in neither is "unlisted". A link, a submodule or a special file is a gap. The executable bit is only reported.
A green result names the files of the skill that are set aside and each adapted file, changed or added.

The second form after an installation runs on a fresh extraction of the commit (a clone, or git archive), never on the folder that was
just copied: the tool reads the disk, not the commit, so a green result on the copied folder proves nothing about the commit (Git may
ignore a file or convert its line endings).

The check trusts the tree listing written at the quarantine; it does not check it against the commit. It reads bytes only: no file of the
skill is run, imported or evaluated. Codes: 0 same files and same fingerprints; 1 at least one gap; 2 no usable reference or wrong usage.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import stat
import sys
import unicodedata
from pathlib import Path

PREFIX = "third-party skill check: "
CATEGORIES = ("missing", "extra", "different", "unlisted")
_TREE_LINE = re.compile(rb"([0-9]{6}) (blob|commit) ([0-9a-f]{40}|[0-9a-f]{64})\t(.+)")
_SUM_LINE = re.compile(r"(\\?)([0-9a-f]{64}) [ *](.+)")
# Names of licence texts only: a script such as license.py is not one.
_LICENCE = re.compile(r"(licen[cs]e|copying)([-._](md|txt|rst|mit|apache|bsd|gpl|lgpl|agpl|mpl|isc|cc0|unlicense|clause|lesser|only|or|later|[0-9]+))*",
                      re.IGNORECASE)
_REGULAR_MODES = ("100644", "100755")
_ESCAPES = {b"a": b"\a", b"b": b"\b", b"f": b"\f", b"n": b"\n", b"r": b"\r", b"t": b"\t", b"v": b"\v", b'"': b'"', b"\\": b"\\"}


class Unusable(Exception):
    """A reference is absent, empty or unreadable, or the usage is wrong: code 2."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Unusable(f"usage: {message}")


def _printable(text):
    """A name as one line of plain text: a file name cannot forge a line of the report."""
    return "".join(char if char.isprintable() else char.encode("unicode_escape").decode("ascii") for char in text)


def _read(path, name):
    try:
        if not path.is_file():
            raise Unusable(f"{name}: absent")
        return path.read_bytes()
    except OSError as error:
        raise Unusable(f"{name}: unreadable") from error


def _unquoted(name):
    """A path as git ls-tree writes it: between quotes with C escapes when it holds unusual bytes."""
    if not name.startswith(b'"'):
        return name
    if len(name) < 2 or not name.endswith(b'"'):
        raise ValueError(name)

    def decoded(match):
        escape = match.group(1)
        return bytes([int(escape, 8)]) if len(escape) == 3 else _ESCAPES[escape]

    return re.sub(rb"\\([0-7]{3}|.)", decoded, name[1:-1])


def _checked_path(path):
    if any(part in ("", ".", "..") for part in path.split("/")):
        raise ValueError(path)
    return path


def read_tree(path):
    """{upstream path: (mode, blob identifier)} from the listing written by git ls-tree."""
    name = path.name
    content = _read(path, name)
    if not content:
        raise Unusable(f"{name}: empty")
    tree = {}
    for line in content.removesuffix(b"\n").split(b"\n"):
        match = _TREE_LINE.fullmatch(line)
        try:
            if not match:
                raise ValueError(line)
            upstream = _checked_path(os.fsdecode(_unquoted(match.group(4))))
        except (ValueError, KeyError) as error:
            raise Unusable(f"{name}: line not understood") from error
        if upstream in tree:
            raise Unusable(f"{name}: path named twice: {upstream}")
        tree[upstream] = (match.group(1).decode("ascii"), match.group(3).decode("ascii"))
    return tree


def read_sums(path):
    """{path relative to files/: SHA-256} from a shasum listing."""
    name = path.name
    sums = {}
    for line in os.fsdecode(_read(path, name)).removesuffix("\n").split("\n"):
        match = _SUM_LINE.fullmatch(line)
        if not match:
            raise Unusable(f"{name}: empty or line not understood")
        escaped, digest, recorded = match.groups()
        if escaped:
            recorded = re.sub(r"\\(.)", lambda found: {"n": "\n", "r": "\r"}.get(found.group(1), found.group(1)), recorded)
        sums[recorded.removeprefix("./")] = digest
    return sums


def read_list(path):
    """{path: reason} from a "path<TAB>reason" list."""
    name = path.name
    listed = {}
    for line in os.fsdecode(_read(path, name)).split("\n"):
        if not line:
            continue
        entry, _, reason = line.partition("\t")
        if not entry or not reason.strip():
            raise Unusable(f"{name}: a path and its reason expected on each line: {entry}")
        if entry in listed:
            raise Unusable(f"{name}: path named twice: {entry}")
        listed[entry] = reason
    return listed


def read_folder(folder, name):
    """{relative path: (kind, executable)} of everything under a folder that is not a folder; no link is followed."""
    if folder.is_symlink() or not folder.is_dir():
        raise Unusable(f"{name}: folder absent or not a folder")
    found = {}
    pending = [""]
    try:
        while pending:
            parent = pending.pop()
            with os.scandir(os.path.join(folder, parent)) as entries:
                for entry in entries:
                    relative = parent + entry.name
                    mode = entry.stat(follow_symlinks=False).st_mode
                    if stat.S_ISDIR(mode):
                        pending.append(relative + "/")
                    else:
                        kind = "file" if stat.S_ISREG(mode) else "link" if stat.S_ISLNK(mode) else "special"
                        found[relative] = (kind, bool(mode & stat.S_IXUSR))
    except OSError as error:
        raise Unusable(f"{name}: unreadable") from error
    return found


def _folded(path):
    """A path as a file system that ignores case and Unicode composition may see it."""
    return unicodedata.normalize("NFC", path).casefold()


def _inside(folder, container):
    """Whether folder is container or lies under it, by identity on disk: the spelling of a path proves nothing."""
    resolved = folder.resolve()
    for candidate in (resolved, *resolved.parents):
        try:
            if os.path.samefile(candidate, container):
                return True
        except FileNotFoundError:
            continue
        except OSError as error:
            raise Unusable("installed folder: unreadable") from error
    return False


def fingerprints(path, identifier_length, name):
    """(git blob identifier, SHA-256) of the bytes of a regular file."""
    try:
        content = path.read_bytes()
    except OSError as error:
        raise Unusable(f"{name}: unreadable") from error
    algorithm = "sha1" if identifier_length == 40 else "sha256"
    blob = hashlib.new(algorithm, b"blob %d\0" % len(content), usedforsecurity=False)
    blob.update(content)
    return blob.hexdigest(), hashlib.sha256(content).hexdigest()


class Report:
    def __init__(self):
        self.gaps = {category: set() for category in CATEGORIES}
        self.executables = set()
        self.identical = 0
        self.adapted = {}  # path: "changed" or "added"
        self.skill_set_aside = set()
        self.found = set()

    def refused(self):
        return any(self.gaps.values())

    def lines(self, set_aside):
        if self.refused():
            counts = ", ".join(f"{len(self.gaps[category])} {category}" for category in CATEGORIES)
            yield f"{PREFIX}REFUSED, {counts}"
            for category in CATEGORIES:
                for path in sorted(self.gaps[category]):
                    yield f"{category}: {_printable(path)}"
        else:
            adapted = f", {len(self.adapted)} adapted" if self.adapted else ""
            yield f"{PREFIX}OK, {self.identical} files identical, {set_aside} set aside{adapted}"
            for path in sorted(self.skill_set_aside):
                yield f"set aside: {_printable(path)}"
            for path, change in sorted(self.adapted.items(), key=lambda item: (item[1], item[0])):
                yield f"adapted, {change}: {_printable(path)}"
        for path in sorted(self.executables):
            yield f"executable: {_printable(path)}"


def compare(expected, folder, name, sums=None, adapted=()):
    """Both directions between expected {path: (mode, blob identifier)} and a folder: missing, extra, then different."""
    found = read_folder(folder, name)
    report = Report()
    report.found = set(found)
    recorded = sums or {}
    report.gaps["missing"] = (expected.keys() | recorded.keys()) - found.keys()
    for path, (kind, executable) in found.items():
        excused = path in adapted and kind == "file"
        if executable:
            report.executables.add(path)
        if path not in expected:
            if excused:
                report.adapted[path] = "added"
            else:
                report.gaps["extra"].add(path)
            continue
        mode, identifier = expected[path]
        if mode == "100755":
            report.executables.add(path)
        if mode not in _REGULAR_MODES or kind != "file":
            report.gaps["different"].add(path)
            continue
        blob, digest = fingerprints(folder / path, len(identifier), name)
        if blob == identifier and (sums is None or recorded.get(path) == digest):
            report.identical += 1
        elif excused:
            report.adapted[path] = "changed"
        else:
            report.gaps["different"].add(path)
    # A link or a submodule upstream is a gap even when the copy lacks it, or holds a folder in its place.
    others = {path for path, (mode, _) in expected.items() if mode not in _REGULAR_MODES}
    report.gaps["missing"] -= others
    report.gaps["different"] |= others
    return report


def expected_installation(tree, skill_path, set_aside):
    """(expected {installed path: (mode, blob identifier)}, {installed path: upstream path} of the expected files,
    installed names of the files of the skill set aside, unlisted upstream paths)."""
    prefix = "" if skill_path in (".", "") else skill_path.rstrip("/") + "/"
    skill = {path[len(prefix):]: path for path in tree if path.startswith(prefix)}
    if not skill:
        raise Unusable(f"skill path unknown upstream: {skill_path}")
    covered = set(skill.values())
    if prefix:
        for path in tree:
            if "/" not in path and _LICENCE.fullmatch(path):
                if path in skill and tree[skill[path]] != tree[path]:
                    raise Unusable(f"skill path holds a file with the name of the root licence: {path}")
                # The root licence stays expected unless it is set aside itself, whatever happens to a copy in the skill folder.
                if path not in skill or (skill[path] in set_aside and path not in set_aside):
                    skill[path] = path
                covered.add(path)
    sources = {installed: path for installed, path in skill.items() if path not in set_aside}
    if all(_LICENCE.fullmatch(installed) for installed in sources):
        raise Unusable(f"every file of the skill is set aside: {skill_path}")
    expected = {installed: tree[path] for installed, path in sources.items()}
    return expected, sources, skill.keys() - sources.keys(), tree.keys() - covered - set_aside.keys()


def check(quarantine, skill_path=None, installed=None, installer=False):
    """(report, number of files set aside)."""
    tree = read_tree(quarantine / "upstream-tree.txt")
    sums = read_sums(quarantine / "SHA256SUMS")
    set_aside = read_list(quarantine / "set-aside.tsv")
    unknown = sorted(set_aside.keys() - tree.keys())
    if unknown:
        raise Unusable(f"set-aside.tsv: path unknown upstream: {unknown[0]}")
    report = compare(tree, quarantine / "files", "files", sums=sums)
    if installed is None or report.refused():
        return report, len(set_aside)
    if _inside(installed, quarantine):
        raise Unusable("installed folder inside the quarantine")
    adapted_list = quarantine / "adapted.tsv"
    if not installer and os.path.lexists(adapted_list):
        raise Unusable("adapted.tsv: present, read only with --installer")
    adapted = read_list(adapted_list) if installer else {}
    expected, sources, aside, unlisted = expected_installation(tree, skill_path, set_aside)
    # A file set aside stays refused when it is installed, in any case of letters, listed as adapted or not.
    refused = {_folded(path) for path in aside | set_aside.keys()}
    excused = {path for path in adapted if path in expected or _folded(path) not in refused}
    recorded = {path: sums[upstream] for path, upstream in sources.items() if upstream in sums}
    report = compare(expected, installed, "installed folder", sums=recorded, adapted=excused)
    stale = sorted(adapted.keys() - expected.keys() - report.found)
    if stale:
        raise Unusable(f"adapted.tsv: no installed file: {stale[0]}")
    report.gaps["unlisted"] = unlisted
    report.skill_set_aside = aside
    return report, len(set_aside)


def main(argv):
    parser = _Parser(prog="third_party_skill_check.py", allow_abbrev=False,
                     description="Compare a third-party skill with the file tree of its upstream commit, both ways. Read-only, offline.")
    parser.add_argument("--quarantine", required=True, type=Path, help="quarantine folder of one upstream commit")
    parser.add_argument("--skill-path", help='upstream folder of the skill ("." for the whole repository), with --installed')
    parser.add_argument("--installed", type=Path, help="installed folder of the skill, with --skill-path")
    parser.add_argument("--installer", action="store_true", help="skill laid by an installer: read adapted.tsv")
    sys.stdout.reconfigure(errors="backslashreplace")
    try:
        options = parser.parse_args(argv)
        if (options.installed is None) != (options.skill_path is None):
            raise Unusable("usage: --skill-path and --installed go together")
        if options.installer and options.installed is None:
            raise Unusable("usage: --installer goes with --installed")
        report, set_aside = check(options.quarantine, options.skill_path, options.installed, options.installer)
    except Unusable as error:
        print(f"{PREFIX}no usable reference ({_printable(str(error))})")
        return 2
    print("\n".join(report.lines(set_aside)))
    return 1 if report.refused() else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
