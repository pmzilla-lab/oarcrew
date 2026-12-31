#!/usr/bin/env python3
"""Read one value of the settings file of a product, `workshop.json` at the root of the tree worked on.

Standard library only. No search in parent folders, no default value of its own: a missing or wrong setting raises SettingsError,
whose text names the file or the key, and the caller stops before writing anything, with its own exit code. A setting that may be left
out is read by `read_optional`, with the default of the caller. Unknown keys are ignored. A link in
place of the file and a key written twice are refused: the reviewed file must hold the values that apply. The caller chooses `root`
(the launcher never takes it from the tree it judges) and checks that a value makes sense for it: an empty list is returned as is.
An object of texts, such as the names of the ticket statuses, is read by `read_texts`.
The one list of objects, the declared suites of the simple launcher, is read by `suites`, which checks it in full.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

NAME = "workshop.json"
SUITE_FIELDS = ("name", "folder", "command")
# ASCII only, no leading "-": a name is typed as an argument of the launcher.
SUITE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*")


class SettingsError(Exception):
    """A missing, unreadable or wrong setting."""


def _has_kind(value, kind):
    if kind is list:
        return isinstance(value, list) and all(isinstance(item, str) for item in value)
    # bool is a subclass of int: true is not a number of the settings.
    return isinstance(value, kind) and not isinstance(value, bool)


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
    """As `read`, for a setting that may be left out: `default` when the section or the key is absent, and only then."""
    if kind not in (str, int, list):
        raise ValueError("kind is str, int or list")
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


def keys(root, section):
    """The keys written in `section`, none when it is absent or not an object: for a caller that refuses unknown keys."""
    values = _content(root).get(section)
    return list(values) if isinstance(values, dict) else []


def _typed(value, section, key, kind):
    if not _has_kind(value, kind):
        raise SettingsError(f"{NAME}: setting {section}.{key} has an unexpected type")
    return value


def suites(root):
    """The list `launcher.suites` of the tree `root`: at least one suite, each with exactly the fields of SUITE_FIELDS.

    `folder` is relative to the root and never goes up; `command` is one line. A folder that does not exist is not a setting error.
    """
    declared = _section(root, "launcher", "suites")["suites"]
    if not isinstance(declared, list) or not declared:
        raise SettingsError(f"{NAME}: setting launcher.suites: a non-empty list of suites is expected")
    names = set()
    for rank, entry in enumerate(declared, 1):
        where = f"{NAME}: launcher.suites, suite {rank}"
        if not isinstance(entry, dict) or set(entry) != set(SUITE_FIELDS):
            raise SettingsError(f"{where}: expected fields {', '.join(SUITE_FIELDS)}, and only those")
        for field in SUITE_FIELDS:
            value = entry[field]
            if not isinstance(value, str) or not value or any(mark in value for mark in "\n\r\0"):
                raise SettingsError(f"{where}: {field} must be a non-empty one-line text")
        if not SUITE_NAME.fullmatch(entry["name"]):
            raise SettingsError(f"{where}: invalid name")
        if entry["name"] in names:
            raise SettingsError(f"{where}: duplicate name {entry['name']}")
        names.add(entry["name"])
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
