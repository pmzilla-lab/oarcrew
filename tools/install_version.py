#!/usr/bin/env python3
"""Extract one version of this repository, given by its full commit, into a folder named after that commit.

    python3.15 -I tools/install_version.py <commit> --into <folder> [--from <repository>]

The repository is the one that holds this file; --from names another one, which an installed version needs since it holds no .git.
Standard library and git only. The content comes from `git archive`, so uncommitted edits are never in a version. The git settings of the
account that would change it are overridden, and the extracted files are compared with the commit (names, bytes, executable bit): any
difference is refused. The files are extracted into a partial folder, compared, made read-only, then renamed: the rename is the only step
that makes a version visible. An installed version is never changed nor deleted; one already there is compared with its commit the same way, and refused when it differs. There is no default
versions folder. Codes: 0 installed or already installed, 2 usage or malformed commit, 3 unknown commit, installation impossible, installed
version that differs, or a Python other than 3.15.
"""
from __future__ import annotations

import sys

# Python 3.15 only, checked before anything else is read: an older interpreter must get this refusal, not an error.
if __name__ == "__main__" and sys.version_info[:2] != (3, 15):
    print("install_version: Python 3.15 required, found Python %d.%d.%d; nothing was written. Run it with python3.15." % sys.version_info[:3])
    sys.exit(3)

import hashlib
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

USAGE = "install_version: usage: install_version.py <commit> --into <folder>"
_COMMIT = re.compile(r"[0-9a-f]{40}")
# Git settings of the account or of the repository that change what `git archive` writes, set back to one value everywhere.
_FIXED_SETTINGS = ("core.autocrlf=false", "core.eol=lf", f"core.attributesFile={os.devnull}", "tar.umask=0002")


class Impossible(Exception):
    """Extraction or writing impossible: code 3."""


def _environment():
    """The environment without the GIT_ variables, which could point git to another repository, and without the attributes of the machine."""
    kept = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    return dict(kept, GIT_ATTR_NOSYSTEM="1")


def _command(repository, *args):
    settings = [part for setting in _FIXED_SETTINGS for part in ("-c", setting)]
    return ["git", "--no-replace-objects", *settings, "-C", str(repository), *args]


def _git(repository, *args):
    return subprocess.run(_command(repository, *args), capture_output=True, encoding="utf-8", errors="replace", env=_environment())


def commit_exists(repository, commit):
    check = _git(repository, "rev-parse", "--git-dir")
    if check.returncode != 0:
        raise Impossible("unreadable git repository")
    kind = _git(repository, "cat-file", "-t", commit)
    return kind.returncode == 0 and kind.stdout.strip() == "commit"


def _set_writable(root, writable):
    """Add or remove the write permission on `root` and everything in it, links excepted."""
    for folder, _, files in os.walk(root, topdown=False):
        for path in [os.path.join(folder, name) for name in files] + [folder]:
            if os.path.islink(path):
                continue
            mode = os.stat(path).st_mode & 0o7777
            os.chmod(path, mode | 0o200 if writable else mode & ~0o222)


def _remove(folder):
    """Remove a partial folder; another process may be removing the same one. A link is left alone, never followed."""
    if folder.is_symlink():
        return
    try:
        _set_writable(folder, True)
    except FileNotFoundError:
        pass
    shutil.rmtree(folder, ignore_errors=True)


def _is_running(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OverflowError):
        return True
    return True


def _remove_abandoned(into, commit):
    """Remove the partial folders of this commit whose process no longer runs."""
    prefix = f".{commit}.partial-"
    if not into.is_dir():
        return
    for entry in into.iterdir():
        suffix = entry.name[len(prefix):]
        if entry.name.startswith(prefix) and re.fullmatch(r"[0-9]+", suffix) and not _is_running(int(suffix)):
            _remove(entry)


def _checked(members):
    """Yield the members of the archive, refusing all but plain files and folders inside the version."""
    for member in members:
        parts = member.name.split("/")
        if not (member.isfile() or member.isdir()) or member.name.startswith("/") or ".." in parts:
            raise Impossible(f"archive entry refused: {member.name}")
        yield member


def _extract(repository, commit, folder):
    archive = subprocess.Popen(_command(repository, "archive", "--format=tar", commit), stdout=subprocess.PIPE, env=_environment())
    try:
        with tarfile.open(fileobj=archive.stdout, mode="r|") as tar:
            options = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
            tar.extractall(folder, members=_checked(tar), **options)
        archive.stdout.read()
    finally:
        archive.stdout.close()
        code = archive.wait()
    if code != 0:
        raise Impossible(f"git archive: code {code}")


def _committed_files(repository, commit):
    """Each file of the commit, by name in bytes: (executable, blob identifier). No attribute nor setting changes this list."""
    listing = subprocess.run(_command(repository, "ls-tree", "-r", "-z", commit), capture_output=True, env=_environment())
    if listing.returncode != 0:
        raise Impossible(f"git ls-tree: code {listing.returncode}")
    files = {}
    for entry in listing.stdout.split(b"\0")[:-1]:
        details, name = entry.split(b"\t", 1)
        mode, _, identifier = details.split()
        files[name] = (mode == b"100755", identifier.decode("ascii"))
    return files


def _unreadable(error):
    """A folder that cannot be listed is refused, never skipped as os.walk does."""
    raise error


def _extracted_files(folder):
    """Each file under `folder`, in the form of _committed_files."""
    root = os.fsencode(folder)
    files = {}
    for parent, _, names in os.walk(root, onerror=_unreadable):
        for name in names:
            path = os.path.join(parent, name)
            with open(path, "rb") as stream:
                content = stream.read()
            identifier = hashlib.sha1(b"blob %d\0" % len(content) + content, usedforsecurity=False).hexdigest()
            files[os.path.relpath(path, root)] = (bool(os.stat(path).st_mode & 0o100), identifier)
    return files


def _check_same_content(repository, commit, folder):
    """Refuse a folder that is not exactly the commit: an attribute or a filter can still remove or rewrite a file."""
    committed, extracted = _committed_files(repository, commit), _extracted_files(folder)
    different = sorted(name for name in committed.keys() | extracted.keys() if committed.get(name) != extracted.get(name))
    if different:
        raise Impossible(f"content differs from the commit: {different[0].decode('utf-8', 'replace')}")


def _check_installed(repository, commit, target):
    """Refuse an installed version that is no longer its commit; nothing is changed. A link is never part of a version."""
    for parent, folders, files in os.walk(target, onerror=_unreadable):
        links = [name for name in folders + files if os.path.islink(os.path.join(parent, name))]
        if links:
            raise Impossible(f"content differs from the commit: {os.path.relpath(os.path.join(parent, links[0]), target)}")
    _check_same_content(repository, commit, target)


def install(repository, commit, into):
    """Install the version; return True when it was installed, False when it was already there."""
    target = into / commit
    into.mkdir(parents=True, exist_ok=True)
    _remove_abandoned(into, commit)
    if target.is_symlink():
        raise Impossible("the version is a link")
    if target.is_dir():
        _check_installed(repository, commit, target)
        return False
    partial = into / f".{commit}.partial-{os.getpid()}"
    if partial.is_symlink():
        raise Impossible("the partial folder is a link")
    if partial.exists():
        _remove(partial)
    partial.mkdir()
    try:
        _extract(repository, commit, partial)
        _check_same_content(repository, commit, partial)
        _set_writable(partial, False)
        try:
            os.rename(partial, target)
        except OSError:
            if target.is_symlink() or not target.is_dir():
                raise
            _check_installed(repository, commit, target)   # it appeared meanwhile: it is compared like any other
            return False
        return True
    finally:
        if partial.exists():
            _remove(partial)


def main(argv):
    source = None
    if len(argv) == 5 and argv[3] == "--from" and argv[4]:
        argv, source = argv[:3], argv[4]
    if len(argv) != 3 or argv[1] != "--into" or not argv[2]:
        print(USAGE)
        return 2
    commit, into = argv[0], Path(argv[2])
    if not _COMMIT.fullmatch(commit):
        print("install_version: version refused: 40 hexadecimal characters expected")
        return 2
    repository = Path(source) if source else Path(__file__).resolve().parents[1]
    try:
        if not commit_exists(repository, commit):
            print(f"install_version: unknown commit: {commit}")
            return 3
        installed = install(repository, commit, into)
    except (Impossible, OSError, tarfile.TarError) as error:
        cause = str(error) if isinstance(error, Impossible) else type(error).__name__
        print(f"install_version: installation impossible ({cause})")
        return 3
    print(f"install_version : version {'installée' if installed else 'déjà installée'} : {commit}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
