#!/usr/bin/env python3
"""Fill the agent sheets, commands and skills of this version (agents/, commands/, skills/, docs/agents/) with the settings of a project (`workshop.json`), or check them.

    python3 -I <version>/tools/install_sheets.py <project> --into <new folder>
    python3 -I <version>/tools/install_sheets.py <project> --check
    python3 -I <version>/tools/install_sheets.py <project> --unset

A mark `{{section.key}}` in a template is replaced by the setting of the same name; nothing else changes. The tool never writes in
the project: `--into` renders into a new folder outside it, whose content is copied by a separate, reviewed step. Every fault of
the settings and of the templates is listed at once, and then nothing is written. In a project that has
`workshop.version`, `--check` first writes « install_sheets : version <commit> », even when every sheet is right, if the tool is in the installed
version of that commit, still read-only; else « install_sheets : version NON PROUVÉE (…) ». The exit code never changes.

The settings of `OPTIONAL` may be left out: a missing tool or document renders as `NOT-SET-<key>`, a missing or empty list as
« none named in `section.key` ». A project lists in `limits.required_settings` the optional
settings it requires: one of them left out or empty is refused. `--unset` prints one line per optional setting not filled and writes nothing.

Exit codes: 0 rendered, sheets identical to the render, or unset settings listed; 1 (`--check`) sheets different or missing; 2 usage, or output folder
already there or inside the project; 3 read or write impossible; 78 settings or templates refused.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import workshop_settings  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# The only folders of a version that hold templates: nothing else of the repository is ever read.
TEMPLATE_FOLDERS = ("agents", "commands", "skills", "docs/agents")
COMMON_BLOCK = Path("docs/agents/common-block.md")
MARK = re.compile(r"\{\{([a-z_]+\.[a-z_]+)\}\}")
# In the list of granted tools, a value could widen a right: only the local folder of the project goes there, and in
# `allowed-tools` the scripts below, whose launcher and subcommand stay in the reviewed template.
RIGHTS_LINE = re.compile(r"(allowed-)?tools:")
ALLOWED_IN_RIGHTS = "folders.local"
SCRIPTS_IN_GRANTS = {f"tools.{key}" for key in ("queue_reader", "worktree", "run_tree", "suites", "identifier_scan")}
# Each setting and the kind of value it takes. No value holds a quote, a backtick, `$`, a bracket or a glob: it lands in a shell
# command, a list of rights and Markdown.
SETTINGS = {
    "process.rules": "document",
    "sandbox.signal": "signal",
    "documents.common_block": "target",
    "documents.features": "document",
    "documents.orchestration": "document",
    "documents.test_strategy": "document",
    "documents.installation": "document",
    "documents.front_checklist": "document",
    "documents.application_slices": "document",
    "documents.consumer_section": "phrase",
    "folders.workshop": "folder",
    "folders.data": "folder",
    "folders.security_method": "folder",
    "folders.local": "local",
    "project.application": "word",
    "project.workshop_label": "word",
    "project.variable_prefix": "word",
    "project.agent_tag": "word",
}
# The settings a project may leave out, with their kind.
OPTIONAL = {
    **{f"tools.{key}": "script" for key in (
        "tracker", "queue_reader", "worktree", "run_tree", "suites", "suite_selector", "identifier_scan", "review_converter",
        "doctor", "morning_summary",
    )},
    **{f"tools.{key}": "document" for key in ("queue_settings", "suite_list", "edition_rules", "added_guards")},
    "documents.audit_checks": "document",
    **{f"tools.{key}": "program" for key in ("push_envelope", "test_database_envelope", "image_envelope")},
    "limits.reserved_commands": "commands",
    **{f"limits.{key}": "commands" for key in (
        "reserved_actions", "closed_paths", "audit_closed_paths", "audit_readable_files", "structure_only_files",
        "protective_suites", "masking_threshold",
    )},
    "documents.demo_journey": "commands",
    "documents.readme_sections": "commands",
}
# The lowest masking threshold a project may set: a smaller one would show cells that the rules mask.
MASKING_FLOOR = 5
NUMBER = re.compile(r"[1-9][0-9]*")
# The optional settings a project requires. Not one of `OPTIONAL`: it fills no mark and `--unset` never lists it.
REQUIRED_LIST = "limits.required_settings"
# Sections that hold nothing but settings of this tool: an unknown key there is a typo, which would turn a name into NOT-SET.
CLOSED_SECTIONS = ("tools", "limits")
SCRIPT_SUFFIXES = (".py", ".sh", ".zsh")
PROGRAM = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
COMMAND = re.compile(r"[A-Za-z0-9_./-]+( [A-Za-z0-9_./-]+)*")
WORD = re.compile(r"[A-Za-z0-9_-]+")
NAMES = re.compile(r"[\w .-]+(/[\w .-]+)*")
PHRASE = re.compile(r"[\w-]+( [\w-]+)*")
# A configurable folder never leads into the settings of the agents, a Git folder or the code of the tools.
CLOSED_FOLDERS = {".claude", ".git", "tools"}
# Instruction files the common block must never take the place of.
INSTRUCTION_FILES = {"claude.md", "claude.local.md", "agents.md"}


class Refused(Exception):
    """Settings or templates refused: one line per fault."""


def _is_path(value):
    return bool(NAMES.fullmatch(value)) and not {".", ".."} & set(value.split("/"))


def _is_open_folder(path):
    return _is_path(path) and not CLOSED_FOLDERS & set(path.casefold().split("/"))


def _well_formed(kind, value):
    if kind == "word":
        return bool(WORD.fullmatch(value))
    if kind == "phrase":
        return bool(PHRASE.fullmatch(value))
    if kind == "signal":
        # Never a personal folder written out: the sheets are committed.
        return value.startswith("/") and _is_path(value[1:]) and value.split("/")[1] not in ("Users", "home")
    if kind == "folder":
        return _is_open_folder(value.removeprefix("~/"))
    if kind == "local":
        return _is_open_folder(value) and " " not in value
    if kind == "script":
        # One file of the project: no space, no option, never through the settings of the agents or a Git folder.
        parts = value.casefold().split("/")
        return (_is_path(value) and " " not in value and not value.startswith("-")
                and not {".claude", ".git"} & set(parts) and value.endswith(SCRIPT_SUFFIXES))
    if kind == "program":
        return bool(PROGRAM.fullmatch(value))
    return _is_path(value)


def _admitted(name, kind, value):
    if name == "limits.masking_threshold":
        return len(value) == 1 and bool(NUMBER.fullmatch(value[0])) and int(value[0]) >= MASKING_FLOOR
    if kind == "commands":
        return all(COMMAND.fullmatch(item) for item in value)
    return _well_formed(kind, value)


def _file_fault(project, name, kind, value):
    """The fault of a setting that names a file of the project, or None."""
    path = project / value
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(project):
        return f"setting {name}: file missing, a link or outside the project: {value}"
    # A linked folder on the way must not lead a script where its written path may not.
    if kind == "script" and {".claude", ".git"} & {part.casefold() for part in path.resolve().relative_to(project).parts}:
        return f"setting {name}: file missing, a link or outside the project: {value}"
    return None


def read_settings(project):
    """(values by `section.key`, faults): every setting is read and checked, so that all faults are said at once.
    An optional setting left out, or an empty list, has no value."""
    values, faults, unfilled = {}, [], set()
    for name, kind in {**SETTINGS, **OPTIONAL}.items():
        section, key = name.split(".")
        try:
            if name in SETTINGS:
                value = workshop_settings.read(project, section, key, str)
            else:
                value = workshop_settings.read_optional(project, section, key, list if kind == "commands" else str, None)
        except workshop_settings.SettingsError as error:
            faults.append(str(error))
            continue
        if value is None or value == []:
            unfilled.add(name)
            continue
        if not _admitted(name, kind, value):
            faults.append(f"{workshop_settings.NAME}: setting {name} refused (value of a form not admitted)")
            continue
        values[name] = value
        if kind in ("document", "script"):
            fault = _file_fault(project, name, kind, value)
            if fault:
                faults.append(fault)
    reserved = {Path(entry.split()[0]).name.casefold() for entry in values.get("limits.reserved_commands", [])}
    for name, value in values.items():
        if OPTIONAL.get(name) == "script" and Path(value).name.casefold() in reserved:
            faults.append(f"{workshop_settings.NAME}: setting {name} refused (the script of a reserved command)")
    for section in CLOSED_SECTIONS:
        try:
            written = workshop_settings.keys(project, section)
        except workshop_settings.SettingsError as error:
            faults.append(str(error))
            continue
        faults += [f"{workshop_settings.NAME}: unknown setting {section}.{key}"
                   for key in written if f"{section}.{key}" not in {**SETTINGS, **OPTIONAL, REQUIRED_LIST: "names"}]
    faults += _required_faults(project, unfilled)
    block = values.get("documents.common_block")
    if block is not None:
        # The tool brings this file: it must not land on a right, an instruction or another cited document.
        others = {value.casefold() for name, value in values.items()
                  if name != "documents.common_block" and isinstance(value, str)}
        parts = block.casefold().split("/")
        if not parts[-1].endswith(".md") or parts[-1] in INSTRUCTION_FILES or ".claude" in parts or block.casefold() in others:
            faults.append(f"{workshop_settings.NAME}: setting documents.common_block refused (place not admitted)")
    return values, list(dict.fromkeys(faults))


def _required_faults(project, unfilled):
    """The faults of `limits.required_settings`: its own form, then each setting it names that is in `unfilled`. A setting written
    with a value that is refused already has its line."""
    try:
        required = workshop_settings.read_optional(project, *REQUIRED_LIST.split("."), list, None)
    except workshop_settings.SettingsError as error:
        return [str(error)]
    if required == []:
        return [f"{workshop_settings.NAME}: setting {REQUIRED_LIST} is empty"]
    faults = []
    for name in required or []:
        if name not in OPTIONAL:
            faults.append(f"{workshop_settings.NAME}: {REQUIRED_LIST}: not an optional setting: {name}")
        elif name in unfilled:
            faults.append(f"{workshop_settings.NAME}: setting {name} is missing or empty, and {REQUIRED_LIST} requires it")
    return faults


def installed_path(template, values):
    """Where the template `template` (relative to the root of the version) goes in the project."""
    if template == COMMON_BLOCK:
        return Path(values["documents.common_block"])
    if template.parts[0] not in ("agents", "commands", "skills"):
        raise OSError(f"template with no known place: {template.as_posix()}")
    return Path(".claude", *template.parts)


def _written(name, values):
    """What the mark `name` becomes in a sheet."""
    value = values.get(name)
    if OPTIONAL.get(name) == "commands":
        return ", ".join(f"`{item}`" for item in value) if value else f"none named in `{name}`"
    return f"NOT-SET-{name.split('.')[1]}" if value is None else value


def render(project):
    """(the filled files, {path in the project: bytes}; the optional settings not filled)."""
    templates = {
        path.relative_to(ROOT): path.read_bytes().decode("utf-8")
        for folder in TEMPLATE_FOLDERS for path in sorted((ROOT / folder).rglob("*")) if path.is_file()
    }
    if not templates:
        raise OSError("no template in agents/, commands/, skills/ or docs/agents/")
    values, faults = read_settings(project)
    for template, text in templates.items():
        where = f"template {template.as_posix()}"
        faults += [f"{where}: unknown mark {name}" for name in sorted(set(MARK.findall(text)) - set(SETTINGS) - set(OPTIONAL))]
        if text.count("{{") != len(MARK.findall(text)):
            faults.append(f"{where}: badly written mark")
        lines = text.splitlines()
        for line, following in zip(lines, [*lines[1:], ""]):
            if RIGHTS_LINE.match(line) and (not line.split(":", 1)[1].strip() or following.startswith((" ", "\t"))):
                faults.append(f"{where}: a list of tools on several lines is not admitted")
            rights = RIGHTS_LINE.match(line)
            admitted = {ALLOWED_IN_RIGHTS} | (SCRIPTS_IN_GRANTS if rights and rights.group(1) else set())
            if rights and set(MARK.findall(line)) - admitted:
                faults.append(f"{where}: only {ALLOWED_IN_RIGHTS} is admitted in a list of tools "
                              f"(allowed-tools also takes {', '.join(sorted(SCRIPTS_IN_GRANTS))})")
    if faults:
        raise Refused("\n".join(faults))
    files = {
        installed_path(template, values): MARK.sub(lambda mark: _written(mark.group(1), values), text).encode("utf-8")
        for template, text in templates.items()
    }
    return files, [name for name in OPTIONAL if name not in values]


def write_new_folder(files, out):
    """All the files under `out`, or no folder at all."""
    partial = Path(tempfile.mkdtemp(prefix=".install_sheets-", dir=out.parent))
    try:
        for name, content in files.items():
            path = partial / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        partial.chmod(0o755)
        os.rename(partial, out)
    finally:
        shutil.rmtree(partial, ignore_errors=True)


def differences(files, project):
    lines = []
    for name, content in sorted(files.items()):
        path = project / name
        if not os.path.lexists(path):
            lines.append(f"missing: {name.as_posix()}")
        elif path.resolve() != path or not path.is_file() or path.read_bytes() != content:
            lines.append(f"different: {name.as_posix()}")
    return lines


def version_line(project):
    """The line that proves which version ran on `project`, or None when the project names no version (no workshop.version). The commit is given only
    when this file is in the installed version of that commit (the folder has its name) and still read-only, as install_version.py left it."""
    pinned = Path(project) / "workshop.version"
    if not os.path.lexists(pinned):
        return None
    tool = Path(__file__).resolve()
    try:
        commit = pinned.read_text(encoding="utf-8").strip()
        sealed = not tool.stat().st_mode & 0o222
    except (OSError, UnicodeError):
        commit, sealed = "", False
    if re.fullmatch(r"[0-9a-f]{40}", commit) and tool.parents[1].name == commit and sealed:
        return f"install_sheets : version {commit}"
    return "install_sheets : version NON PROUVÉE (outil hors de la version installée que nomme workshop.version, ou modifiable)"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Fill the agent sheets, commands and skills with the settings of a project.")
    parser.add_argument("project", type=Path, help="root of the project, which holds workshop.json")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--into", type=Path, help="new folder, outside the project, that receives the filled files")
    action.add_argument("--check", action="store_true", help="compare the files of the project with the render")
    action.add_argument("--unset", action="store_true", help="list the optional settings not filled; write nothing")
    args = parser.parse_args(argv)
    line = version_line(args.project) if args.check else None
    if line:
        print(line)
    try:
        project = args.project.resolve()
        if args.into is not None and (os.path.lexists(args.into) or args.into.resolve().is_relative_to(project)):
            print("install_sheets: the output folder must be new and outside the project", file=sys.stderr)
            return 2
        files, unset = render(project)
        if args.unset:
            if unset:
                print("\n".join(unset))
        elif args.check:
            lines = differences(files, project)
            if lines:
                print("\n".join(lines))
            return 1 if lines else 0
        else:
            write_new_folder(files, args.into.resolve())
    except Refused as refusal:
        print(refusal, file=sys.stderr)
        return 78
    except (OSError, UnicodeError) as error:
        print(f"install_sheets: cannot read or write: {error}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
