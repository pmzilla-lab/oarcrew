#!/usr/bin/env python3
"""Read one value of the settings file of a product, `workshop.json` at the root of the tree worked on.

Standard library only. No search in parent folders, no default value of its own: a missing or wrong setting raises SettingsError,
whose text names the file or the key, and the caller stops before writing anything, with its own exit code. A setting that may be left
out is read by `read_optional`, with the default of the caller. Unknown keys are ignored. A link in
place of the file and a key written twice are refused: the reviewed file must hold the values that apply. The caller chooses `root`
(the launcher never takes it from the tree it judges) and checks that a value makes sense for it: an empty list is returned as is.
A switch of the section `switches` is read by `switch`, or by the command `workshop_settings.py switch <name>`, which prints on or off.
An object of texts, such as the names of the ticket statuses, is read by `read_texts`.
The one list of objects, the declared suites of the simple launcher, is read by `suites`, which checks it in full.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

NAME = "workshop.json"
SUITE_FIELDS = ("name", "folder", "command")
SUITE_OPTIONS = ("timeout", "needs", "keep_output", "serial")
# A command the recorder of test files can stand in: these characters only, so that no shell reads anything in it but words.
PLAIN_CHARACTERS = re.compile(r"[A-Za-z0-9 _./=:,-]+")
PYTHON_NAME = re.compile(r"(.*/)?python(3(\.\d+)?)?")
COMMAND_NAME = re.compile(r"[A-Za-z0-9_.-]+")
# ASCII only, no leading "-": a name is typed as an argument of the launcher.
SUITE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*")
SWITCH_NAME = re.compile(r"[A-Za-z0-9_-]+")
VARIABLE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class SettingsError(Exception):
    """A missing, unreadable or wrong setting."""


def _has_kind(value, kind):
    if kind is list:
        return isinstance(value, list) and all(isinstance(item, str) for item in value)
    # bool is a subclass of int: true is not a number of the settings.
    return isinstance(value, kind) and (kind is bool or not isinstance(value, bool))


def _without_duplicates(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise SettingsError(f"{NAME}: duplicate key {key}")
        values[key] = value
    return values


def read(root, section, key, kind):
    """The value `section.key` of the settings of the tree `root`; `kind` is str, int or list (of texts)."""
    if kind not in (str, int, list):
        raise ValueError("kind is str, int or list")
    return _typed(_section(root, section, key)[key], section, key, kind)


def read_optional(root, section, key, kind, default):
    """As `read`, for a setting that may be left out: `default` when the section or the key is absent, and only then; `kind` may be bool."""
    if kind not in (str, int, list, bool):
        raise ValueError("kind is str, int, list or bool")
    content = _content(root)
    if section not in content:
        return default
    values = content[section]
    if not isinstance(values, dict):
        raise SettingsError(f"{NAME}: section {section} has an unexpected type")
    return _typed(values[key], section, key, kind) if key in values else default


def read_texts(root, section, key, default):
    """An object of texts, each name of `default` replaced alone; an unknown name or an empty text is refused.

    `default` gives every name the setting may hold, and the texts that apply when it is absent.
    """
    content = _content(root)
    values = content.get(section, {})
    if not isinstance(values, dict):
        raise SettingsError(f"{NAME}: section {section} has an unexpected type")
    if key not in values:
        return dict(default)
    texts = values[key]
    if not isinstance(texts, dict):
        raise SettingsError(f"{NAME}: setting {section}.{key} has an unexpected type")
    for name, text in texts.items():
        if name not in default:
            raise SettingsError(f"{NAME}: setting {section}.{key}: unknown name {name}")
        if not isinstance(text, str) or not text.strip():
            raise SettingsError(f"{NAME}: setting {section}.{key}.{name}: a non-empty text is expected")
    return {**default, **texts}


def read_commands(root, section, key):
    """The object `section.key`, a one-line command for each name, in the written order; empty when absent."""
    content = _content(root)
    values = content.get(section, {})
    if not isinstance(values, dict):
        raise SettingsError(f"{NAME}: section {section} has an unexpected type")
    commands = values.get(key, {})
    if not isinstance(commands, dict):
        raise SettingsError(f"{NAME}: setting {section}.{key} has an unexpected type")
    for name, command in commands.items():
        if not COMMAND_NAME.fullmatch(name):
            raise SettingsError(f"{NAME}: setting {section}.{key}: a name holds letters, digits, _ - . only")
        if not isinstance(command, str) or not command.strip() or any(mark in command for mark in "\n\r\0"):
            raise SettingsError(f"{NAME}: setting {section}.{key}.{name}: a non-empty one-line command is expected")
    return commands


def read_seconds(root, section, key, names):
    """The object `section.key`: whole seconds, 1 or more, for some of `names`; empty when absent."""
    values = _content(root).get(section, {})
    if not isinstance(values, dict):
        raise SettingsError(f"{NAME}: section {section} has an unexpected type")
    seconds = values.get(key, {})
    if not isinstance(seconds, dict):
        raise SettingsError(f"{NAME}: setting {section}.{key} has an unexpected type")
    for name, value in seconds.items():
        if name not in names:
            raise SettingsError(f"{NAME}: setting {section}.{key}: a name is not declared")
        if not (_has_kind(value, int) and value >= 1):
            raise SettingsError(f"{NAME}: setting {section}.{key}.{name}: a whole number of seconds, 1 or more")
    return seconds


def read_names(root, section, key, declared):
    """The list `section.key`, each name one of `declared`; empty when absent."""
    names = read_optional(root, section, key, list, [])
    for name in names:
        if name not in declared:
            raise SettingsError(f"{NAME}: setting {section}.{key}: {name or 'an empty name'} is not declared")
    return names


def read_variables(root, section, key):
    """The list `section.key` of names of environment variables; empty when absent."""
    names = read_optional(root, section, key, list, [])
    # The entry is not repeated: it may be a value written by mistake.
    if not all(VARIABLE_NAME.fullmatch(name) for name in names):
        raise SettingsError(f"{NAME}: setting {section}.{key}: an entry is not the name of a variable")
    return names


def read_above(root, section, key, minimum, default):
    """A number, whole or not, above `minimum`; `default` when the section or the key is absent."""
    values = _content(root).get(section, {})
    if not isinstance(values, dict):
        raise SettingsError(f"{NAME}: section {section} has an unexpected type")
    if key not in values:
        return default
    value = values[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not minimum < value < float("inf"):
        raise SettingsError(f"{NAME}: setting {section}.{key}: a number above {minimum} is expected")
    return value


def keys(root, section):
    """The keys written in `section`, none when it is absent or not an object: for a caller that refuses unknown keys."""
    values = _content(root).get(section)
    return list(values) if isinstance(values, dict) else []


def _typed(value, section, key, kind):
    if not _has_kind(value, kind):
        raise SettingsError(f"{NAME}: setting {section}.{key} has an unexpected type")
    return value


def switch(root, name):
    """True only when `switches.name` is "on"; off when the switch or the section is absent; a switch is never a protection."""
    if not SWITCH_NAME.fullmatch(name):
        raise SettingsError("switches: a name holds letters, digits, _ - only")
    switches = _content(root).get("switches", {})
    if not isinstance(switches, dict):
        raise SettingsError(f"{NAME}: setting switches has an unexpected type")
    value = switches.get(name, "off")
    if value not in ("on", "off"):
        raise SettingsError(f'{NAME}: setting switches.{name}: "on" or "off" is expected')
    return value == "on"


def record_place(root):
    """(folder, project) of the record of test runs of the tree `root`; ("none", "") when nothing is to be recorded.

    One answer for the launcher that writes the record and for the tools that read it.
    """
    records = read_optional(root, "launcher", "records", str, None)
    if records is None:   # the default place; without one, nothing is recorded and nothing is said
        try:
            workshop = read_optional(root, "folders", "workshop", str, "")
        except SettingsError:
            workshop = ""
        records = os.path.join(workshop, "test-runs") if workshop.startswith(("/", "~/")) else "none"
    elif records != "none" and (not records.startswith(("/", "~/")) or any(mark in records for mark in "\n\r\0")):
        raise SettingsError(f'{NAME}: setting launcher.records: a full path, "~/..." or "none"')
    if records == "none":
        return "none", ""
    project = read_optional(root, "launcher", "project", str, None)
    if project is None:
        project = _repository_name(root)
    elif not re.fullmatch(r"\S+", project):
        raise SettingsError(f"{NAME}: setting launcher.project: a name without a space")
    return os.path.expanduser(records), project


def _repository_name(root):
    """The name of the main folder of the repository, not of a worktree."""
    # Git absent, broken or hanging: the name of the folder, never a stopped run.
    try:
        found = subprocess.run(["git", "-C", str(root), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        found = None
    common = os.fsdecode(found.stdout.rstrip(b"\n")) if found and found.returncode == 0 else ""
    folder = os.path.dirname(common) if common else os.path.abspath(root)
    return re.sub(r"\s", "_", os.path.basename(folder)) or "unknown"


def split_plain(command):
    """(before, after) the "-m unittest" of a plain discovery: optional "uv run" and options, python, options; None otherwise."""
    if not PLAIN_CHARACTERS.fullmatch(command):
        return None
    words = command.split()
    start = 0
    if words[:2] == ["uv", "run"]:
        start = 2
        while start < len(words) and not (PYTHON_NAME.fullmatch(words[start]) and words[start - 1] not in ("--with", "--python", "-p")):
            if not (words[start].startswith("-") or words[start - 1].startswith("-")):
                return None
            start += 1
    if start >= len(words) or not PYTHON_NAME.fullmatch(words[start]):
        return None
    at = start + 1
    while at < len(words) and words[at] != "-m":
        if words[at] in ("-W", "-X"):
            at += 2
        elif re.fullmatch(r"-[IBEsSuObdqvPR]+|-[WX].+", words[at]):
            at += 1
        else:
            return None
    if words[at:at + 3] != ["-m", "unittest", "discover"]:
        return None
    return " ".join(words[:at]), " ".join(words[at + 2:])


def suites(root):
    """The list `launcher.suites` of the tree `root`: at least one suite, each with the fields of SUITE_FIELDS, those of SUITE_OPTIONS allowed.

    `folder` is relative to the root and never goes up; `command` is one line. A folder that does not exist is not a setting error.
    """
    declared = _section(root, "launcher", "suites")["suites"]
    if not isinstance(declared, list) or not declared:
        raise SettingsError(f"{NAME}: setting launcher.suites: a non-empty list of suites is expected")
    names = set()
    for rank, entry in enumerate(declared, 1):
        where = f"{NAME}: launcher.suites, suite {rank}"
        if not isinstance(entry, dict) or not set(SUITE_FIELDS) <= set(entry) <= set(SUITE_FIELDS + SUITE_OPTIONS):
            raise SettingsError(f"{where}: expected fields {', '.join(SUITE_FIELDS)}, optionally {', '.join(SUITE_OPTIONS)}, and only those")
        for field in SUITE_FIELDS:
            value = entry[field]
            if not isinstance(value, str) or not value or any(mark in value for mark in "\n\r\0"):
                raise SettingsError(f"{where}: {field} must be a non-empty one-line text")
        if not SUITE_NAME.fullmatch(entry["name"]):
            raise SettingsError(f"{where}: invalid name")
        if entry["name"] in names:
            raise SettingsError(f"{where}: duplicate name {entry['name']}")
        names.add(entry["name"])
        if "timeout" in entry and not (_has_kind(entry["timeout"], int) and entry["timeout"] >= 1):
            raise SettingsError(f"{where} ({entry['name']}): timeout must be a whole number of seconds, 1 or more")
        if "needs" in entry and not _has_kind(entry["needs"], list):
            raise SettingsError(f"{where} ({entry['name']}): needs must be a list of names")
        if "serial" in entry and not _has_kind(entry["serial"], bool):
            raise SettingsError(f"{where} ({entry['name']}): serial must be true or false")
        if "keep_output" in entry and not _has_kind(entry["keep_output"], bool):
            raise SettingsError(f"{where} ({entry['name']}): keep_output must be true or false")
        if entry["folder"].startswith("/") or ".." in entry["folder"].split("/"):
            raise SettingsError(f"{where}: folder must be relative to the root, without \"..\"")
    return declared


def _section(root, section, key):
    """The object `section` of the settings file, which holds `key`."""
    values = _content(root).get(section)
    if not isinstance(values, dict) or key not in values:
        raise SettingsError(f"{NAME}: setting {section}.{key} is missing")
    return values


def _content(root):
    """The whole settings file, an object."""
    path = Path(root) / NAME
    if path.is_symlink():
        raise SettingsError(f"{NAME} is a link")
    try:
        content = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_without_duplicates)
    except FileNotFoundError:
        raise SettingsError(f"{NAME} is missing") from None
    except (OSError, ValueError, RecursionError):
        raise SettingsError(f"{NAME} is unreadable") from None
    if not isinstance(content, dict):
        raise SettingsError(f"{NAME} is unreadable")
    return content


def _tree():
    """The root of the tree worked on: that of the current folder, the folder itself outside a repository."""
    # A hook hands Git variables down that would name another tree.
    environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    try:
        found = subprocess.run(["git", "rev-parse", "--show-toplevel"], env=environment,
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        found = None
    return os.fsdecode(found.stdout.rstrip(b"\n")) if found and found.returncode == 0 else os.getcwd()


def main(arguments):
    if len(arguments) != 2 or arguments[0] != "switch":
        print("usage: workshop_settings.py switch <name>", file=sys.stderr)
        return 2
    try:
        state = switch(_tree(), arguments[1])
    except SettingsError as error:
        print(error, file=sys.stderr)
        return 2
    print("on" if state else "off")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
