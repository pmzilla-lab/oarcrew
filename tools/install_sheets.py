#!/usr/bin/env python3
"""Fill the agent sheets, commands and skills of this version (agents/, commands/, skills/, docs/agents/) with the settings of a project (`workshop.json`), or check them.

    python3.15 -I <version>/tools/install_sheets.py <project> --into <new folder>
    python3.15 -I <version>/tools/install_sheets.py <project> --check
    python3.15 -I <version>/tools/install_sheets.py <project> --unset
    python3.15 -I <version>/tools/install_sheets.py <project> --models
    python3.15 -I <version>/tools/install_sheets.py <project> --lay settings|documents|instructions

`--models` says which modelled files and cited sections are missing and writes nothing; `--lay` copies the missing models of one
word, and never touches anything that already bears a name.

A mark `{{section.key}}` in a template is replaced by the setting of the same name; nothing else changes. `--into`, `--check`,
`--unset` and `--models` never write in the project: `--into` renders into a new folder outside it, whose content is copied by a separate, reviewed step. Every fault of
the settings and of the templates is listed at once, and then nothing is written. In a project that has
`workshop.version`, `--check` first writes « install_sheets : version <commit> », even when every sheet is right, if the tool is in the installed
version of that commit, still read-only; else « install_sheets : version NON PROUVÉE (…) ». The exit code never changes.

The settings of `OPTIONAL` may be left out: a missing tool or document renders as `NOT-SET-<key>`, a missing or empty list as
« none named in `section.key` ». A project lists in `limits.required_settings` the optional
settings it requires: one of them left out or empty is refused. `--unset` prints one line per optional setting not filled and writes nothing.
`limits.protective_suites` also takes the exact text "none", the declaration of a project with nothing to protect: rendered as such,
not listed by `--unset`, and refused when the setting is required.

Exit codes: 0 rendered, sheets identical to the render, unset settings listed, nothing missing (`--models`) or every name of the word
taken (`--lay`); 1 (`--check`) sheets different or missing, or (`--models`) a file or a cited section missing, or a document's
name taken by something the render refuses; 2 usage, project folder
absent, or output folder already there or inside the project; 3 read or write impossible; 4 (`--lay instructions`) a file to create inside
a Claude Code session; 78 settings, templates or place refused,
or, in every mode, a Python other than 3.15.
"""
from __future__ import annotations

import sys

# Python 3.15 only, checked before anything else is read: an older interpreter must get this refusal, not an error.
if __name__ == "__main__" and sys.version_info[:2] != (3, 15):
    print("install_sheets: Python 3.15 required, found Python %d.%d.%d; nothing was written. Run it with python3.15." % sys.version_info[:3], file=sys.stderr)
    sys.exit(78)

import argparse
import os
import re
import shlex
import shutil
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
        "doctor", "morning_summary", "route_check",
    )},
    **{f"tools.{key}": "document" for key in ("queue_settings", "suite_list", "edition_rules", "added_guards")},
    "documents.audit_checks": "document",
    "documents.step_medians": "document",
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
# The one list setting that also takes a text: the declaration that the project has nothing to protect.
PROTECTIVE = "limits.protective_suites"
NOTHING = "none"
EXAMPLE_SUITES = 'write the names of your own suites, such as ["access_guard", "export_guard"]'
PROTECTIVE_REFUSED = (f'{workshop_settings.NAME}: setting {PROTECTIVE} refused: {EXAMPLE_SUITES}, '
                      f'or "{NOTHING}" if the project has nothing to protect')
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
# Each modelled file: the setting or file, its model in the version, the sections cited in it, the word of `--lay` that writes it.
MODELS = (
    ("workshop.json", "models/workshop.json", (), "settings"),
    ("process.rules", "docs/process/rules.md", ("10",), "documents"),
    ("documents.features", "models/features.md", (), "documents"),
    ("documents.orchestration", "docs/process/orchestration.md", ("12", "13", "14", "17", "19"), "documents"),
    ("documents.test_strategy", "models/test-strategy.md", ("2",), "documents"),
    ("documents.installation", "models/installation.md", (), "documents"),
    ("documents.front_checklist", "models/front-checklist.md", (), "documents"),
    ("documents.application_slices", "models/application-slices.md", (), "documents"),
    ("documents.audit_checks", "models/audit-checks.md", (), "documents"),
    ("documents.step_medians", "models/step-medians.md", (), "documents"),
    ("CLAUDE.md", "models/project-instructions.md", (
        "Commands the user alone runs", "Closed and readable paths", "Confidentiality", "What goes back to the user",
        "Switchover"), "instructions"),
    ("application CLAUDE.md", "models/application-instructions.md", ("What a session never does",), "instructions"),
)
# The optional settings of the user: the session reads them, the install only checks their form. They fill no mark and `--unset`
# never lists them.
CLOCK = r"([01][0-9]|2[0-3]):[0-5][0-9]"
USER_SETTINGS = {
    "user.language": (str, re.compile(r"[a-z]{2,3}(-[A-Z]{2})?").fullmatch),
    "rhythm.slot_end": (str, re.compile(CLOCK).fullmatch),
    "rhythm.last_push": (str, re.compile(CLOCK).fullmatch),
    "rhythm.quiet_hours": (str, re.compile(f"{CLOCK}-{CLOCK}").fullmatch),
    "rhythm.heavy_computations": (int, lambda value: value >= 1),
}
MODELLED_SETTINGS = {name for name, _, _, word in MODELS if word == "documents"}
MODEL_OFFER = "; a model exists: see --models"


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


def _read_protective(project):
    """The list of the protective suites, the text of the declaration, or None when left out; Refused for a value of another
    form. A fault of the file or of the section raises SettingsError, as for any setting."""
    section, key = PROTECTIVE.split(".")
    written = key in workshop_settings.keys(project, section)
    for kind in (list, str):
        try:
            value = workshop_settings.read_optional(project, section, key, kind, None)
        except workshop_settings.SettingsError:
            if not written:
                raise
            continue
        if value is None or value == NOTHING or (kind is list and NOTHING not in map(str.casefold, value)
                                                 and _admitted(PROTECTIVE, "commands", value)):
            return value
        break
    raise Refused(PROTECTIVE_REFUSED)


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


def read_settings(project, laying=False):
    """(values by `section.key`, faults): every setting is read and checked, so that all faults are said at once.
    An optional setting left out, or an empty list, has no value. With `laying`, a modelled document that is not there as a
    file is no fault."""
    values, faults, unfilled = {}, [], set()
    for name, kind in {**SETTINGS, **OPTIONAL}.items():
        section, key = name.split(".")
        try:
            if name in SETTINGS:
                value = workshop_settings.read(project, section, key, str)
            elif name == PROTECTIVE:
                value = _read_protective(project)
            else:
                value = workshop_settings.read_optional(project, section, key, list if kind == "commands" else str, None)
        except (workshop_settings.SettingsError, Refused) as error:
            faults.append(str(error))
            continue
        if value is None or value == []:
            unfilled.add(name)
            continue
        if name != PROTECTIVE and not _admitted(name, kind, value):
            faults.append(f"{workshop_settings.NAME}: setting {name} refused (value of a form not admitted)")
            continue
        values[name] = value
        if kind in ("document", "script"):
            fault = _file_fault(project, name, kind, value)
            if fault and not (laying and name in MODELLED_SETTINGS):
                if name in MODELLED_SETTINGS and name in SETTINGS and not os.path.lexists(project / value):
                    fault += MODEL_OFFER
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
    faults += _user_faults(project)
    faults += _required_faults(project, unfilled, values.get(PROTECTIVE) == NOTHING)
    block = values.get("documents.common_block")
    if block is not None:
        # The tool brings this file: it must not land on a right, an instruction or another cited document.
        others = {value.casefold() for name, value in values.items()
                  if name != "documents.common_block" and isinstance(value, str)}
        parts = block.casefold().split("/")
        if not parts[-1].endswith(".md") or parts[-1] in INSTRUCTION_FILES or ".claude" in parts or block.casefold() in others:
            faults.append(f"{workshop_settings.NAME}: setting documents.common_block refused (place not admitted)")
    return values, list(dict.fromkeys(faults))


def _user_faults(project):
    """The faults of the sections `user` and `rhythm`: an unknown key, or a value of another form. An absent section has none."""
    faults = []
    try:
        for section in dict.fromkeys(name.split(".")[0] for name in USER_SETTINGS):
            faults += [f"{workshop_settings.NAME}: unknown setting {section}.{key}"
                       for key in workshop_settings.keys(project, section) if f"{section}.{key}" not in USER_SETTINGS]
    except workshop_settings.SettingsError as error:
        return [str(error)]
    for name, (kind, admitted) in USER_SETTINGS.items():
        try:
            value = workshop_settings.read_optional(project, *name.split("."), kind, None)
        except workshop_settings.SettingsError as error:
            faults.append(str(error))
            continue
        if value is not None and not admitted(value):
            faults.append(f"{workshop_settings.NAME}: setting {name} refused (value of a form not admitted)")
    return faults


def _required_faults(project, unfilled, declared):
    """The faults of `limits.required_settings`: its own form, then each setting it names that is in `unfilled`, or the protective
    suites when `declared` "none". A setting written with a value that is refused already has its line."""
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
        elif name in unfilled or (name == PROTECTIVE and declared):
            state = f'is "{NOTHING}"' if name == PROTECTIVE and declared else "is missing or empty"
            example = f": {EXAMPLE_SUITES}" if name == PROTECTIVE else ""
            faults.append(f"{workshop_settings.NAME}: setting {name} {state}, and {REQUIRED_LIST} requires it{example}")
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
    if name == PROTECTIVE and value == NOTHING:
        return f'declared "{NOTHING}" in `{name}`'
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


def modelled_files(values):
    """(name shown between brackets, path in the project, model, sections, word) for each modelled file that these settings
    call for, in the order of MODELS."""
    files = []
    for name, model, sections, word in MODELS:
        if word == "settings":
            files.append(("settings", workshop_settings.NAME, model, sections, word))
        elif word == "documents":
            if name in values:
                files.append((name, values[name], model, sections, word))
        elif name == "CLAUDE.md":
            files.append(("instructions", name, model, sections, word))
        else:
            application = values.get("project.application")
            if application and os.path.isdir(values["project"] / application):
                files.append(("instructions", f"{application}/CLAUDE.md", model, sections, word))
    return files


def settings_for_models(project):
    """The settings read for `--models` and `--lay`, with the project under `project`; Refused for any fault that no model mends."""
    values, faults = read_settings(project, laying=True)
    if faults:
        raise Refused("\n".join(faults))
    values["project"] = project
    return values


def has_section(text, wanted):
    """Whether `text` has the section `wanted`, a number or a title; a fenced code block does not count."""
    fenced = False
    title = re.escape(wanted)
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced:
            heading = re.match(r"#+\s+(.*?)\s*$", line)
            if wanted.isdigit():
                if heading and re.match(rf"{title}\.?(\s|$)", heading.group(1)):
                    return True
            elif heading:
                if heading.group(1).casefold() == wanted.casefold():
                    return True
            elif re.match(rf"(- )?\*\*{title}([.:*]| \()", line, re.IGNORECASE):
                return True
    return False


def list_models(project):
    """`--models`: one line per modelled file, then what to lay. Writes nothing."""
    settings_there = os.path.lexists(project / workshop_settings.NAME)
    values = settings_for_models(project) if settings_there else {"project": project}
    lines, words, code = [], [], 0
    for name, path, _, sections, word in modelled_files(values):
        target = project / path
        if word == "documents" and os.path.lexists(target) and _file_fault(project, name, "document", path):
            # The name is taken, so nothing can be laid there, and the render refuses it: neither present nor offered.
            lines.append(f"refused: {path} ({name}): a link, a folder or outside the project")
            code = 1
            continue
        if not target.is_file():
            lines.append(f"missing: {path} ({name})")
            words.append(word)
            code = 1
            continue
        lacking = [wanted for wanted in sections if not has_section(target.read_text(encoding="utf-8"), wanted)]
        if lacking:
            lines.append(f"sections missing: {path} ({name}): {', '.join(lacking)}")
            code = 1
        else:
            lines.append(f"present: {path} ({name})")
    if not settings_there:
        lines.append("documents: listed once workshop.json exists")
    lines += [f"to lay: --lay {word}" for word in dict.fromkeys(words)]
    print("\n".join(lines))
    return code


def place_faults(project, targets):
    """The faults of the places where `targets`, the modelled files that are not there, would be written."""
    faults, seen = [], {}
    for name, path, word in targets:
        parts = path.casefold().split("/")
        refused = word == "documents" and (
            CLOSED_FOLDERS & set(parts) or parts[-1] in INSTRUCTION_FILES or not parts[-1].endswith(".md"))
        parents = [project.joinpath(*Path(path).parts[:depth]) for depth in range(1, len(parts))]
        refused = refused or any(os.path.lexists(p) and (p.is_symlink() or not p.is_dir()) for p in parents)
        if refused:
            faults.append(f"{workshop_settings.NAME}: {name} refused (place not admitted): {path}")
        if word == "documents":
            seen.setdefault(path.casefold(), []).append(name)
    faults += [f"{workshop_settings.NAME}: {' and '.join(names)} refused (two missing documents with one path)"
               for names in seen.values() if len(names) > 1]
    # One missing document inside the path of another: the first would be a file where the second needs a folder.
    faults += [f"{workshop_settings.NAME}: {' and '.join(seen[outer] + seen[inner])} refused (one missing document inside the path "
               "of another)" for outer in seen for inner in seen if inner.startswith(outer + "/")]
    return faults


def create_file(path, content):
    """True when the file is written, False when something already bears the name. No truncated file stays."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    except FileExistsError:
        return False
    try:
        try:
            left = memoryview(content)
            while left:
                left = left[os.write(descriptor, left):]
        except OSError as error:
            raise OSError(error.errno, error.strerror, str(path)) from None
        finally:
            os.close(descriptor)
    except BaseException:
        os.unlink(path)
        raise
    return True


def lay(project, word):
    """`--lay word`: copies the models of this word whose file is not there."""
    values = {"project": project} if word == "settings" else settings_for_models(project)
    files = [(name, path, model, kind) for name, path, model, _, kind in modelled_files(values) if kind == word]
    absent = [(name, path, kind) for name, path, _, kind in files if not os.path.lexists(project / path)]
    faults = place_faults(project, absent)
    if faults:
        raise Refused("\n".join(faults))
    # A safeguard against error, not a barrier: the instructions of a project are the user's own gesture.
    if word == "instructions" and absent and "CLAUDECODE" in os.environ:
        command = shlex.join(["python3.15", "-I", str(Path(__file__).resolve()), str(project), "--lay", word])
        print(f"install_sheets: CLAUDE.md is laid by the user; run in a terminal: {command}")
        return 4
    contents = {model: (ROOT / model).read_bytes() for _, _, model, _ in files}
    for name, path, model, _ in files:
        target = project / path
        written = not os.path.lexists(target) and create_file(target, contents[model])
        print(f"{'laid' if written else 'kept'}: {path} ({name})", flush=True)
    return 0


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
    action.add_argument("--models", action="store_true", help="list the missing files and cited sections; write nothing")
    action.add_argument("--lay", choices=("settings", "documents", "instructions"), help="copy the missing models of this word")
    args = parser.parse_args(argv)
    line = version_line(args.project) if args.check else None
    if line:
        print(line)
    try:
        project = args.project.resolve()
        if args.models or args.lay:
            if not project.is_dir():
                print(f"install_sheets: project folder absent: {project}", file=sys.stderr)
                return 2
            return list_models(project) if args.models else lay(project, args.lay)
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
