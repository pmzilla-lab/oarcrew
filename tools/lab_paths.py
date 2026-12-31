#!/usr/bin/env python3
"""Shared resolution of the folders of a lab, the place around a project. Shell twin: tools/lab_paths.sh.

No tool computes one of these folders itself. The values (names of the variables, default folders, register of local files) are
written by the project in `hooks/lab_paths.tsv`, beside this module (links of the module followed); the rules are here:
  - code root: the working folder that holds this file; never the lab folder nor the content folder;
  - content root: the variable of the folder `content` when set and not empty (a missing folder is a failure, never a fallback),
    else the parent of the common Git folder of the code root (five seconds, one absolute line), else a failure;
  - lab folder: the parent of the content root;
  - `data`: its variable, else its default under the home folder; `backups`: its variable, else its default under `data`;
  - `run`, `context`, `worktrees`, `pinned`: the variable, else the default under the lab folder; `~` is expanded;
  - local files: `local_file(name)` gives the absolute path (first variable set, else the place under the content root).
The module creates none of these folders, and opens no local file: the settings file is the only file it reads.

Settings file: printable ASCII and tabs, one entry per line, fields separated by one tab; empty lines and lines starting with "#"
are ignored; "-" means none.
    folder <name> <variable> <default>    the seven names of FOLDERS, once each; the default is "-" for `content` only
    file   <name> <place> <variables>     place under the content folder; variables by priority, separated by a comma, or "-"
A variable name that the shell module writes itself (WRITTEN_BY_SHELL) is refused. The value of a variable must be an absolute
path, "~" or "~/..."; only the variable of `content` may also be relative (the folder is then resolved). "~account" is refused.
It is read at the first use. Missing or wrong: one line on the error output and code 78, before any folder is given.

    python3 tools/lab_paths.py

writes eight folders, one line `name=path` each (`--lang en` for the messages in English).
Exit codes: 0 folders written; 78 settings file missing or wrong, content folder not found, its variable on a missing folder, or
the value of a variable refused.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

EXIT_CONFIG = 78
GIT_TIMEOUT = 5
# A hook gives these to its children: the search for the content folder must follow the location of the code, never the caller.
GIT_REDIRECTIONS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")

FOLDERS = ("content", "data", "backups", "run", "context", "worktrees", "pinned")
WRITTEN_BY_SHELL = frozenset("LAB_" + name for name in (
    "CODE_ROOT", "CONTENT_ROOT", "FOLDER", "RUN_TREE", "DATA_FOLDER", "BACKUPS_FOLDER", "CONTEXT_FOLDER", "WORKTREES_FOLDER",
    "PINNED_TREE"))
SETTINGS_FILE = os.path.join(os.path.dirname(os.path.realpath(__file__)), "hooks", "lab_paths.tsv")
_VARIABLE = re.compile(r"[A-Z_][A-Z0-9_]*")
_CHARACTERS = re.compile(rb"[\t\x20-\x7e]*")

MESSAGES = {
    "fr": {
        "settings_missing": "chemins du lab : lab_paths.tsv absent",
        "settings_unreadable": "chemins du lab : lab_paths.tsv illisible, ligne {line}",
        "not_found": "chemins du lab : dossier de contenu introuvable ; poser {variable} ou lancer depuis un clone Git du dépôt",
        "missing_folder": "chemins du lab : {variable} désigne un dossier absent",
        "not_absolute": "chemins du lab : {variable} attend un chemin absolu, « ~ » ou « ~/... »",
    },
    "en": {
        "settings_missing": "lab paths: lab_paths.tsv missing",
        "settings_unreadable": "lab paths: lab_paths.tsv unreadable, line {line}",
        "not_found": "lab paths: content folder not found; set {variable} or run from a Git clone of the repository",
        "missing_folder": "lab paths: {variable} names a missing folder",
        "not_absolute": "lab paths: {variable} expects an absolute path, \"~\" or \"~/...\"",
    },
}

_loaded = None


class LabPathsError(Exception):
    """Failed resolution. `key` is `not_found` or `missing_folder`; the message never holds a path."""

    def __init__(self, key: str, lang: str = "en"):
        self.key = key
        self.lang = lang if lang in MESSAGES else "en"
        super().__init__(MESSAGES[self.lang][key].format(variable=_variable("content", self.lang)))


class _WrongLine(Exception):
    pass


def _inside(path: str) -> bool:
    """No empty element (hence no absolute path), no "." nor "..": both languages then write the same text."""
    return all(part not in ("", ".", "..") for part in path.split("/"))


def _read_entry(line: bytes, folders: dict, files: dict) -> None:
    """Add one line of the settings file to `folders` or `files`; _WrongLine when it is refused."""
    if not _CHARACTERS.fullmatch(line):
        raise _WrongLine
    if not line or line.startswith(b"#"):
        return
    fields = line.decode("ascii").split("\t")
    if len(fields) != 4 or not all(fields):
        raise _WrongLine
    kind, name, third, fourth = fields
    if kind == "folder":
        default_is_right = fourth == "-" if name == "content" else fourth != "-" and _inside(fourth)
        if name not in FOLDERS or name in folders or not _VARIABLE.fullmatch(third) or third in WRITTEN_BY_SHELL or not default_is_right:
            raise _WrongLine
        folders[name] = (third, fourth)
    elif kind == "file":
        variables = () if fourth == "-" else tuple(fourth.split(","))
        if name == "-" or name in files or third == "-" or not _inside(third) or not all(map(_VARIABLE.fullmatch, variables)) \
                or WRITTEN_BY_SHELL.intersection(variables):
            raise _WrongLine
        files[name] = (tuple(third.split("/")), variables)
    else:
        raise _WrongLine


def _stop(lang: str, key: str, **values):
    print(MESSAGES.get(lang, MESSAGES["en"])[key].format(**values), file=sys.stderr)
    raise SystemExit(EXIT_CONFIG)


def _settings(lang: str = "en") -> dict:
    """The accepted settings file: {"folders": ..., "files": ...}. A refusal is a SystemExit, which no caller takes for an absent folder."""
    global _loaded
    if _loaded is not None:
        return _loaded
    try:
        with open(SETTINGS_FILE, "rb") as stream:
            data = stream.read()
    except FileNotFoundError:
        _stop(lang, "settings_missing")
    except OSError:
        _stop(lang, "settings_unreadable", line=0)
    folders, files = {}, {}
    for number, line in enumerate(data.split(b"\n"), 1):
        try:
            _read_entry(line, folders, files)
        except _WrongLine:
            _stop(lang, "settings_unreadable", line=number)
    if len(folders) != len(FOLDERS):
        _stop(lang, "settings_unreadable", line=0)
    _loaded = {"folders": folders, "files": files}
    return _loaded


def _variable(folder: str, lang: str = "en") -> str:
    declared = _settings(lang)["folders"][folder][0]
    return globals().get("VAR_" + folder.upper(), declared)


def _local_files() -> dict:
    """The register of local files, one dictionary for the life of the module: name -> (parts of the place, variables)."""
    files = _settings()["files"]
    return globals().setdefault("LOCAL_FILES", files)


def __getattr__(name: str):
    """`VAR_<FOLDER>` and `LOCAL_FILES`, computed from the settings file when first asked for."""
    if name == "LOCAL_FILES":
        return _local_files()
    if name.startswith("VAR_") and name.isupper() and name[4:].lower() in FOLDERS:
        return _variable(name[4:].lower())
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _expanded(variable: str, value: str, lang: str, relative: bool = False) -> Path:
    """The path named by the value of a variable, "~" expanded; a refused value is a SystemExit 78, as for the settings file."""
    home = value == "~" or value.startswith("~/")
    if not (home or os.path.isabs(value) or (relative and not value.startswith("~"))):
        _stop(lang, "not_absolute", variable=variable)
    return Path(value).expanduser()


def _chosen(folder: str, env, base: Path, lang: str = "en") -> Path:
    """The variable of the folder when set and not empty, else its default under `base`."""
    env = os.environ if env is None else env
    wanted = env.get(_variable(folder))
    return _expanded(_variable(folder), wanted, lang) if wanted else base / _settings()["folders"][folder][1]


def code_root(file: str | os.PathLike | None = None) -> Path:
    """The working folder that holds the given file (this module by default), links followed: the parent of `tools/`."""
    _settings()
    return Path(file if file is not None else __file__).resolve().parents[1]


def _git_common_parent(code: Path) -> Path | None:
    try:
        result = subprocess.run(["git", "-C", str(code), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True, timeout=GIT_TIMEOUT, stdin=subprocess.DEVNULL,
                                env={name: value for name, value in os.environ.items() if name not in GIT_REDIRECTIONS})
    except (OSError, subprocess.SubprocessError):
        return None
    lines = result.stdout.splitlines()
    if result.returncode != 0 or len(lines) != 1 or not os.path.isabs(lines[0]):
        return None
    parent = Path(lines[0]).parent
    return parent if parent.is_dir() else None


def content_root(env=None, code: Path | None = None, lang: str = "en") -> Path:
    env = os.environ if env is None else env
    wanted = env.get(_variable("content", lang))
    if wanted:
        folder = _expanded(_variable("content", lang), wanted, lang, relative=True)
        if not folder.is_dir() or not os.access(folder, os.X_OK):
            raise LabPathsError("missing_folder", lang)
        return folder.resolve()
    parent = _git_common_parent(code if code is not None else code_root())
    if parent is None:
        raise LabPathsError("not_found", lang)
    return parent


def lab_folder(content: Path) -> Path:
    _settings()
    return content.parent


def run_tree(content: Path, env=None, lang: str = "en") -> Path:
    return _chosen("run", env, lab_folder(content), lang)


def data_folder(env=None, lang: str = "en") -> Path:
    return _chosen("data", env, Path.home(), lang)


def backups_folder(env=None, lang: str = "en") -> Path:
    """Folder of the backups, never created nor opened here."""
    return _chosen("backups", env, data_folder(env, lang), lang)


def context_folder(content: Path, env=None, lang: str = "en") -> Path:
    """Context folder: never created, listed nor opened here, nor any path inside it."""
    return _chosen("context", env, lab_folder(content), lang)


def worktrees_folder(content: Path, env=None, lang: str = "en") -> Path:
    """Folder of the worktrees, never created, listed nor opened here."""
    return _chosen("worktrees", env, lab_folder(content), lang)


def pinned_tree(content: Path, env=None, lang: str = "en") -> Path:
    """Pinned copy of the tools: never created, listed nor opened here; not in the printed output (eight folders)."""
    return _chosen("pinned", env, lab_folder(content), lang)


def local_file(name: str, content: Path, env=None, lang: str = "en") -> Path:
    """Absolute path of a declared local file: the first variable set, else its place under the content root."""
    env = os.environ if env is None else env
    place, variables = _local_files()[name]
    for variable in variables:
        if env.get(variable):
            return _expanded(variable, env[variable], lang)
    return content.joinpath(*place)


def local_file_or_exit(name: str, env=None, file: str | os.PathLike | None = None, lang: str = "en") -> Path:
    """Path of a declared local file: its variable when set (the content folder is then not looked for), else its place under the
    content folder; failed resolution: message, code 78."""
    env = os.environ if env is None else env
    _settings(lang)
    for variable in _local_files()[name][1]:
        if env.get(variable):
            return _expanded(variable, env[variable], lang)
    return local_file(name, resolve_or_exit(env, file, lang)["content_root"], env, lang)


def local_file_for(name: str, code: str | os.PathLike, env=None, lang: str = "en") -> Path | None:
    """Path of a declared local file for a tool that works on a given code folder (`code`, a repository or a tree). Its variable
    when set; else its place under the content folder of `code` (variable of `content`, else the common Git repository of `code`).
    None when that folder is not found for lack of a Git repository: the file is then absent, and the tool keeps its behaviour
    without it. Variable of `content` on a missing folder: message, code 78."""
    env = os.environ if env is None else env
    _settings(lang)
    for variable in _local_files()[name][1]:
        if env.get(variable):
            return _expanded(variable, env[variable], lang)
    try:
        return local_file(name, content_root(env, Path(code), lang), env, lang)
    except LabPathsError as error:
        if error.key == "missing_folder":
            print(str(error), file=sys.stderr)
            sys.exit(EXIT_CONFIG)
        return None


def resolve(env=None, file: str | os.PathLike | None = None, lang: str = "en") -> dict:
    """The eight folders (code, content, lab, run, data, backups, context, worktrees); raises LabPathsError."""
    _settings(lang)
    code = code_root(file)
    content = content_root(env, code, lang)
    folders = {"code_root": code, "content_root": content, "lab_folder": lab_folder(content),
               "run_tree": run_tree(content, env, lang), "data_folder": data_folder(env, lang),
               "backups_folder": backups_folder(env, lang), "context_folder": context_folder(content, env, lang),
               "worktrees_folder": worktrees_folder(content, env, lang)}
    pinned_tree(content, env, lang)  # not returned, but refused here as the shell module does
    return folders


def resolve_or_exit(env=None, file: str | os.PathLike | None = None, lang: str = "en") -> dict:
    """Like `resolve`, but writes the message on the error output and exits with code 78."""
    try:
        return resolve(env, file, lang)
    except LabPathsError as error:
        print(str(error), file=sys.stderr)
        sys.exit(EXIT_CONFIG)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    lang = "fr" if argv[-1:] == ["fr"] and argv[-2:-1] == ["--lang"] else "en"
    for name, path in resolve_or_exit(lang=lang).items():
        print(f"{name}={path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
