#!/usr/bin/env python3
"""Check of names and secrets on a push, a range of commits, a free text and the published repository.

    check_names.py push <remote> <address>                 ref lines on standard input (the laid hook)
    check_names.py <commit> --repo <folder> --json [--branch <name>]
    check_names.py text                                     the text on standard input
    check_names.py replay
    check_names.py count | unsearched                       the author, outside a session
    check_names.py accept <public address> <full commit> [--finding <number>]
    check_names.py lay <new folder> --commit <full commit> --settings <file> [--base <full commit>]
    check_names.py restore <folder>

It runs from a folder laid by "lay": the settings (names-check.json) and the fingerprints of every file it relies on are read there.

One set of rules for the four inputs: listed names and labels, identifiers, secret shapes, admitted identities, and what cannot be
searched. A finding is said by its kind and its place, never by its value. In doubt, refused.

Codes: 0 done or admitted; 1 refused ("push": any refusal; the others: a finding); 2 refused or check impossible.
"""
from __future__ import annotations

import contextlib
import datetime
import getpass
import hashlib
import html
import itertools
import json
import os
import pwd
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.parse
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
TOOL_NAME = "check_names.py"
TOOL_FILES = "check_names*.py"
SETTINGS, FINGERPRINTS, FORMER, FORMER_HOOK, HOOK = "names-check.json", "fingerprints.json", "former.json", "former-pre-push", "pre-push"
OPTIONAL = ("labels", "identifiers", "workspace_paths", "secret_variables", "public_identity", "tolerated_line",
            "forbidden_history", "other_hooks")   # the keys that also take "none"
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")
OBJECT_NAME = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
SAFE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
SHORTEST_IDENTIFIER = 3
MARK = "check-names: "


class Stop(Exception):
    """The run ends here. Without a code: 1 for "push", 2 for every other command."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


class Interrupted(BaseException):
    pass


def refused(reason):
    return Stop("refused: " + reason)


def say(line, stream=None):
    print(MARK + line, file=stream or sys.stderr, flush=True)


# --- Strict reading ------------------------------------------------------------------------------------------------------------------

def unique_pairs(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("a key written twice")
    return found


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)


def read_yaml(text):
    """Like yaml.safe_load, but a key written twice is refused: the last value would silently replace the list."""
    import yaml   # only the settings that declare a YAML file need it

    class Loader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            keys = [key.value for key, _ in node.value if isinstance(key, yaml.ScalarNode) and key.value != "<<"]
            if len(set(keys)) != len(keys):
                raise ValueError("a key written twice")
            return super().construct_mapping(node, deep)

    return yaml.load(text, Loader=Loader)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_atomically(path, data, mode=None):
    """One replacement: a reader sees the former content or the new one. A link at this path is replaced, never followed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".write-", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        if mode is not None:
            os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.lexists(temporary):
            os.unlink(temporary)


def write_json(path, content):
    write_atomically(path, (json.dumps(content, indent=1) + "\n").encode("utf-8"))


# --- Settings ------------------------------------------------------------------------------------------------------------------------

def is_text(value):
    return isinstance(value, str) and value != ""


def is_path(value):
    return is_text(value) and os.path.isabs(value)


def is_line(value):
    """One line that nothing would shorten: no control character, no space around it."""
    return is_text(value) and value == value.strip() and not any(unicodedata.category(c) == "Cc" for c in value)


def is_person(value):
    """What git can write as a name or an address in a commit."""
    return is_line(value) and not set(value) & set("<>")


def is_branch(value):
    """A short branch name that git accepts (git check-ref-format), without "refs/"."""
    return (is_line(value) and not value.startswith(("-", "refs/")) and not value.endswith(".") and value != "@"
            and not re.search(r"[ ~^:?*\[\\]|\.\.|@\{", value)
            and all(part and not part.startswith(".") and not part.endswith(".lock") for part in value.split("/")))


def is_workspace(value):
    """Searched as it is written: a pattern would never match."""
    return is_line(value) and is_path(value) and os.path.normpath(value).strip("/") != "" and not set(value) & set("*?")


def is_repository_path(value):
    """A file path as git gives it: from the root of the repository, without detour."""
    return is_line(value) and not os.path.isabs(value) and os.path.normpath(value) == value and value.split("/")[0] not in (".", "..")


def is_variable(value):
    """A bare name; with a suffix, the sign "_" is added by the search."""
    return (is_record(value, name=is_text, suffix=lambda item: isinstance(item, bool))
            and bool(re.fullmatch(r"[\w.-]+", value["name"])) and not (value["suffix"] and value["name"].endswith("_")))


def is_list(value, item):
    return isinstance(value, list) and bool(value) and all(item(entry) for entry in value)


def is_record(value, **fields):
    return isinstance(value, dict) and set(value) == set(fields) and all(test(value[name]) for name, test in fields.items())


def valid_labels(value):
    optional_path = lambda item: item is None or is_path(item)
    return is_record(value, file=is_path, sections=lambda item: is_list(item, is_text), generic_file=optional_path,
                     common_words=optional_path)


def valid_identifiers(value):
    keyed = lambda item: is_record(item, file=is_path, key=is_text)
    return is_list(value, lambda item: is_path(item) or keyed(item)) and sum(map(keyed, value)) <= 1


def valid_identity(value):
    prefix = lambda item: is_text(item) and is_person(item.removesuffix(" "))   # "Claude " asks for a whole word
    return is_record(value, name=is_person, email=is_person) or is_record(value, name_prefix=prefix, email=is_person)


VALID = {
    "names": lambda v: is_list(v, is_path),
    "labels": valid_labels,
    "identifiers": valid_identifiers,
    "workspace_paths": lambda v: is_list(v, is_workspace),
    "secret_variables": lambda v: is_list(v, is_variable),
    "identities": lambda v: is_list(v, valid_identity),
    "public_identity": lambda v: is_record(v, name=is_person, email=is_person),
    "tolerated_line": lambda v: is_record(v, file=is_repository_path, sentence=lambda s: is_text(s) and "\n" not in s),
    "remote_urls": lambda v: is_list(v, is_line),
    "forbidden_history": lambda v: is_record(v, branch=is_branch, commit=lambda c: is_text(c) and bool(FULL_COMMIT.fullmatch(c))),
    "other_hooks": lambda v: is_list(v, is_path),
    "replay_url": is_line,
    "state_file": is_path,
    "result_file": is_path,
    "python": is_path,
    "git": is_path,
}


def read_settings(path):
    """Every key is required; a refusal names the key, never its value."""
    try:
        settings = read_json(path)
    except (OSError, ValueError):
        settings = None
    if not isinstance(settings, dict):
        raise refused("settings: unreadable file")
    for key, valid in VALID.items():
        if key not in settings or not (key in OPTIONAL and settings[key] == "none" or valid(settings[key])):
            raise refused("settings: " + key)
    if unknown := sorted(set(settings) - set(VALID)):   # a misspelt key would otherwise change nothing without a word
        raise refused("settings: unknown key " + unknown[0])
    public = settings["public_identity"]
    if public != "none" and public not in settings["identities"]:
        raise refused("settings: public_identity")
    return settings


def check_laid_files(folder):
    """The settings of a laid folder, once every file the check relies on has its recorded fingerprint."""
    altered = lambda path: refused("laid file altered: " + str(path))
    try:
        recorded = read_json(folder / FINGERPRINTS)["files"]
        recorded = {str(Path(path)): value for path, value in recorded.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise altered(FINGERPRINTS) from None
    for path, value in recorded.items():
        try:
            same = digest(path) == value
        except OSError:
            same = False
        if not same:
            raise altered(path)
    for path in (folder / SETTINGS, *sorted(folder.glob(TOOL_FILES))):
        if str(path) not in recorded and os.path.lexists(path):   # settings that are not there are refused as settings
            raise altered(path)
    settings = read_settings(folder / SETTINGS)
    labels = settings["labels"]
    if labels != "none" and labels["common_words"] is not None and str(Path(labels["common_words"])) not in recorded:
        raise altered(labels["common_words"])
    return settings


# --- Git -----------------------------------------------------------------------------------------------------------------------------

def clean_environment(**extra):
    """For our own reading: no configuration of the account, no replaced object, no prompt."""
    environment = {"PATH": SAFE_PATH, "HOME": os.devnull, "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                   "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"}
    for name in ("TMPDIR", "GIT_ALLOW_PROTOCOL"):
        if name in os.environ:
            environment[name] = os.environ[name]
    environment.update(extra)
    return environment


class Git:
    """The git program in the repository that Git names: the current folder, and GIT_DIR in a hook."""

    def __init__(self, program, folder=None, git_dir=None):
        self.program, self.folder = program, folder
        self.environment = clean_environment(**({"GIT_DIR": git_dir} if git_dir else {}))

    def run(self, *args, environment=None, data=b""):
        where = ["-C", str(self.folder)] if self.folder else []
        return subprocess.run([self.program, "-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false", *where, *args],
                              env=environment or self.environment, input=data, capture_output=True)

    def read_bytes(self, *args):
        done = self.run(*args)
        if done.returncode != 0:
            raise Stop("check impossible: git " + args[0])
        return done.stdout

    def read(self, *args):
        return self.read_bytes(*args).decode("utf-8", "surrogateescape")

    def holds(self, commit):
        done = self.run("cat-file", "-t", commit)
        return done.returncode == 0 and done.stdout.strip() == b"commit"


def check_programs(settings):
    for key in ("python", "git"):
        if not (os.path.isfile(settings[key]) and os.access(settings[key], os.X_OK)):
            raise refused("missing program: " + key)
    if Git(settings["git"]).run("--version").returncode != 0:
        raise refused("missing program: git")


# --- Sources and state ---------------------------------------------------------------------------------------------------------------

class Sources(NamedTuple):
    names: list
    labels: list                # the entries that YAML gives: what is counted
    line_labels: list           # the values read line by line, searched too
    identifiers: list
    identifier_comments: list   # the comment lines of these files, searched as they are
    key_identifiers: list       # the value of the {file, key} item
    generic: list
    common: list
    names_by_file: dict         # {path: number of entries}


def read_source(kind, path, encoding="utf-8-sig"):
    try:
        text = Path(path).read_text(encoding=encoding)
    except (OSError, UnicodeError):
        raise refused(kind) from None
    if "\0" in text:   # UTF-16 read as UTF-8: no text would hold its entries
        raise refused(kind)
    return text


def read_exceptions(path):
    """The generic names or the common words: a declared file holds at least one."""
    found = entries(read_source("team extract", path))
    if not found:
        raise refused("team extract")
    return found


def visible(value):
    """Whether something is left to search once the invisible characters are taken away."""
    return bare(value).strip() != ""


def entries(text):
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def unquoted(value):
    """Without one pair of quotes, as the label reader has always done."""
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1].replace('\\"', '"')
    return value


def labels_by_line(text, sections):
    """The value of each "name:" line of the declared sections, at any depth."""
    section, found = None, []
    for line in text.splitlines():
        if line and not line[0].isspace() and not line.startswith("-"):
            section = line.split(":", 1)[0].strip()
            continue
        match = re.match(r"\s*(?:-\s+)?name:\s*(.*?)\s*$", line)
        if match and section in sections:
            found.append(unquoted(match.group(1)).strip())
    return [label for label in found if label]


def read_labels(declared):
    """(entries that YAML gives, values read line by line): each reading alone would miss some that the other gives."""
    kind = "team extract"
    text = read_source(kind, declared["file"])
    try:
        content = read_yaml(text)
        sections = [content[section] for section in declared["sections"]]   # an absent section is refused, an empty one is not
        if not all(section is None or isinstance(section, list) for section in sections):
            raise ValueError("a section that is not a list")
        rows = [row for section in sections for row in section or []]
        labels = [row["name"] if isinstance(row, dict) else row for row in rows]
    except Exception:
        raise refused(kind) from None
    if not labels or not all(is_text(label) and visible(label) for label in labels):
        raise refused(kind)
    return labels, labels_by_line(text, declared["sections"])


def read_unmarked(kind, path):
    """A byte order mark would be read as part of the first value: refused."""
    text = read_source(kind, path, "utf-8")
    if text.startswith("\N{ZERO WIDTH NO-BREAK SPACE}"):
        raise refused(kind)
    return text


def read_key(item):
    """The value of one key, read line by line; a writing that YAML could read otherwise is refused."""
    stop = refused("case author")
    lines = read_unmarked("case author", item["file"]).splitlines()
    rows = [number for number, line in enumerate(lines) if line.startswith(item["key"] + ":")]
    if len(rows) != 1:
        raise stop
    value = re.sub(r"[ \t]#.*$", "", lines[rows[0]][len(item["key"]) + 1:]).strip()
    following = next((line for line in lines[rows[0] + 1:] if line.strip() and not line.lstrip().startswith("#")), "")
    if value.startswith(tuple("|>&*![{%@`")) or following[:1].isspace():
        raise stop
    if value[:1] in ("'", '"'):
        quote, inside = value[0], value[1:-1]
        if len(value) < 2 or value[-1] != quote or quote in inside or (quote == '"' and "\\" in inside):
            raise stop
        value = inside.strip()
    if len(value) < SHORTEST_IDENTIFIER or not visible(value):
        raise stop
    return value


def read_sources(settings):
    """Every declared list, each of which must hold something to search."""
    names, names_by_file = [], {}
    for path in settings["names"]:
        found = entries(read_source("names list", path))
        if not found or not all(map(visible, found)):
            raise refused("names list")
        names += found
        names_by_file[path] = len(found)
    declared, labels, line_labels, generic, common = settings["labels"], [], [], [], []
    if declared != "none":
        labels, line_labels = read_labels(declared)
        generic = read_exceptions(declared["generic_file"]) if declared["generic_file"] else []
        common = read_exceptions(declared["common_words"]) if declared["common_words"] else []
    identifiers, comments, keyed = [], [], []
    for item in settings["identifiers"] if settings["identifiers"] != "none" else ():
        if isinstance(item, dict):
            keyed.append(read_key(item))
            continue
        text = read_unmarked("identifiers file", item)
        found = [entry for entry in entries(text) if len(entry) >= SHORTEST_IDENTIFIER]
        if not found or not all(map(visible, found)):
            raise refused("identifiers file")
        identifiers += found
        comments += [line.strip() for line in text.splitlines() if line.strip().startswith("#")]
    return Sources(names, labels, line_labels, identifiers, comments, keyed, generic, common, names_by_file)


def load_state(path):
    """Strict: a damaged file is refused, never completed."""
    by_file = lambda count: isinstance(count, dict) and bool(count) and all(type(size) is int for size in count.values())
    try:
        state = read_json(path)
        good = (isinstance(state, dict) and isinstance(state["base"], str) and FULL_COMMIT.fullmatch(state["base"])
                and isinstance(state["numbers"], dict)
                and all(set(entry) == {"address", "commit", "kind", "place", "hits"} for entry in state["accepted"])
                and all(type(count) is int or key == "names" and by_file(count) for key, count in state.get("counts", {}).items()))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        good = False
    if not good:
        raise refused("state")
    return state


def compared_counts(state, sources):
    """[(what a line says, entries found, entries recorded or None)]: each names file when there are several, all of them, the labels.
    "names" is recorded as one number for one file, and as {path: number} for several."""
    counts = state.get("counts") or {}
    recorded, files, rows = counts.get("names"), sources.names_by_file, []
    each = recorded if isinstance(recorded, dict) else {}
    if each or len(files) > 1:
        rows = [("names list, file number %d" % rank, size, each.get(path)) for rank, (path, size) in enumerate(files.items(), 1)]
    rows.append(("names list", sum(files.values()), sum(each.values()) if each else recorded))
    if sources.labels:
        rows.append(("team extract", len(sources.labels), counts.get("labels")))
    return rows


def check_counts(state, sources):
    for kind, found, recorded in compared_counts(state, sources):
        if recorded is None:
            raise refused("no recorded count of the %s; the author runs: check_names.py count" % kind)
        if 2 * found < recorded:
            raise refused("%s: fewer than half of the recorded entries" % kind)


# --- Secret shapes -------------------------------------------------------------------------------------------------------------------
# No shape asks for a boundary: a secret glued to a letter or a digit is found too.

KEY_HEADER = re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")
TOKENS = tuple((family, re.compile(shape)) for family, shape in (
    ("cloud key", r"(?:AKIA|ASIA|AGPA|AIDA|AROA|ANPA|ANVA|AIPA)([0-9A-Z]{16})"),
    ("GitHub token", r"gh[pousr]_([A-Za-z0-9]{36,255})"),
    ("GitHub token", r"github_pat_([A-Za-z0-9_]{22,255})"),
    ("Anthropic key", r"sk-ant-([A-Za-z0-9_-]{20,})"),
    ("Atlassian token", r"AT(?:ATT|CTT)([A-Za-z0-9_=-]{20,})"),
    ("Slack token", r"xox[abprs]-([A-Za-z0-9-]{10,})"),
    ("Slack token", r"xapp-[0-9]-([A-Za-z0-9-]{10,})")))
# The host is only looked at: taken, it could hide the ":" of an address glued after it.
ADDRESS_PASSWORD = re.compile(r"""://[^\s:/@'"`]+:([^\s@/'"`]+)@(?=[^\s/'"`])""")
# A password that begins with $ may hold a space, / or @; only a whole variable right before the host is admitted.
DOLLAR_PASSWORD = re.compile(r"""://[^\s:/@'"`]*:(?=(\$[^'"`\n]{0,128}))""")
VARIABLE_PASSWORD = re.compile(r"""(?:\$\{[A-Za-z_][A-Za-z0-9_]*\}|\$[A-Z_][A-Z0-9_]*)@[^\s/'"`@]*(?:[\s/'"`]|$)""")
PASSWORD_END = re.compile(r"""(?<!/)@[^\s/'"`@]""")   # "/@" is a path, as in a package address
# What an assigned variable is given is only looked at: taken, it could hide the next assignment. Bare, it stops at a comma and at the
# closing signs of a call; its length is bounded so that a very long line is read once.
ASSIGNED = r"""(?=(?![A-Za-z0-9_])["']?\]?\s*(?:=|:(?![-=?+]))[ \t]*(?:"([^"]*)"|'([^']*)'|([^\s"'#;&|,)\]}]{1,512})))"""
CONSTANT_NAME = re.compile(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+")
BRACED_NAME = re.compile(r"\{[A-Z][A-Z0-9_]*\}")
# A file carried as base64 text cannot be searched: data: addresses and notebook outputs.
EMBEDDED = re.compile(r"""data:[\w.+/-]*(?:;[\w.+-]+=[^;,\s"]*)*;base64,[A-Za-z0-9+/]{16}"""
                      r"""|"(?:image/(?!svg)[\w.+-]+|application/pdf)"\s*:\s*(?:\[\s*)?"[A-Za-z0-9+/]{32}""", re.IGNORECASE)
LINE_SEPARATORS = {code: " " for code in (*range(0x0b, 0x0e), *range(0x1c, 0x1f), 0x85, 0x2028, 0x2029)}


def is_placeholder(value):
    return (len(set(value)) <= 1 or value.startswith(("$", "{{", "%(")) or "$" + "{" in value
            or bool(BRACED_NAME.fullmatch(value)) or (value.startswith("<") and value.endswith(">")))


def secret_names(variables):
    """A pattern of the declared secret variables, the longest name first."""
    names = sorted(variables, key=lambda entry: len(entry["name"]), reverse=True)
    return "(?:%s)" % "|".join(re.escape(entry["name"]) + ("(?:_[A-Z0-9_]+)?" if entry["suffix"] else "") for entry in names)


def assignment_shape(variables):
    """The assignment of a declared secret variable, or None when none is declared."""
    return None if variables == "none" else re.compile(secret_names(variables) + ASSIGNED)


def default_shape(variables):
    """The names of the declared secret variables that a line gives a shell default, whatever it holds unless empty; None when
    none is declared. Each scan starts at a "$" and reads one word once: a long line costs no more than its length."""
    if variables == "none":
        return None
    operator = r""":?[-=](?!(?:""|'')?\})"""
    direct = re.compile(r"\$\{(%s)" % secret_names(variables) + operator)
    # A prefix, the doubled brace of an f-string, zsh flags and the indirect form; the word is compared afterwards.
    other = re.compile(r"\$\{\{?(?:\([^(){}$]*\)|[!=#^~])*(?:\$\{([A-Za-z0-9_]*)\}|([A-Za-z0-9_]*))" + operator)

    def declared(word):
        upper_tail = len(word.rstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"))   # a suffix holds no other character
        for entry in variables:
            name = entry["name"]
            if word.endswith(name):
                return True
            if entry["suffix"] and 0 <= word.find(name + "_", max(0, upper_tail - len(name))) < len(word) - len(name) - 1:
                return True
        return False

    def names(line):
        found = {match.start(): match.group(match.lastindex) for match in other.finditer(line) if declared(match.group(match.lastindex))}
        found |= {match.start(): match.group(1) for match in direct.finditer(line)}
        return [found[start] for start in sorted(found)]

    return names


# --- Readings of a text --------------------------------------------------------------------------------------------------------------

APOSTROPHES = str.maketrans(dict.fromkeys(
    "\N{LEFT SINGLE QUOTATION MARK}\N{RIGHT SINGLE QUOTATION MARK}\N{PRIME}\N{SINGLE HIGH-REVERSED-9 QUOTATION MARK}"
    "\N{MODIFIER LETTER APOSTROPHE}\N{ACUTE ACCENT}", "'"))
DASHES = "\N{HYPHEN}-\N{HORIZONTAL BAR}\N{MINUS SIGN}"   # as a range of a character class
JOINERS = re.compile("[-_%s]+" % DASHES)
SIGNS = re.compile(r"[\W_]+")
LONGEST_SIGNS = 12   # a longer run of signs (a ruler, a drawing) keeps the words apart, as a blank line does
BLANK_LINE = re.compile(r"\n[ \t\r]*\n")
LETTERS = str.maketrans({   # read as two letters, without their stroke or with their dot, on both sides
    "\N{LATIN SMALL LIGATURE OE}": "oe", "\N{LATIN SMALL LETTER AE}": "ae", "\N{LATIN SMALL LETTER O WITH STROKE}": "o",
    "\N{LATIN SMALL LETTER L WITH STROKE}": "l", "\N{LATIN SMALL LETTER D WITH STROKE}": "d", "\N{LATIN SMALL LETTER DOTLESS I}": "i"})
UMLAUTS = str.maketrans({
    "\N{LATIN SMALL LETTER A WITH DIAERESIS}": "ae", "\N{LATIN SMALL LETTER O WITH DIAERESIS}": "oe",
    "\N{LATIN SMALL LETTER U WITH DIAERESIS}": "ue", "\N{LATIN CAPITAL LETTER A WITH DIAERESIS}": "Ae",
    "\N{LATIN CAPITAL LETTER O WITH DIAERESIS}": "Oe", "\N{LATIN CAPITAL LETTER U WITH DIAERESIS}": "Ue"})
# Other characters that a comparison without letter case takes for an ASCII letter.
TWINS = str.maketrans({"\N{LATIN CAPITAL LETTER I WITH DOT ABOVE}": "i", "\N{LATIN SMALL LETTER DOTLESS I}": "i",
                       "\N{LATIN SMALL LETTER LONG S}": "s", "\N{KELVIN SIGN}": "k"})
# A word cut at a line end, after any hyphen; quote and comment marks may start the next line.
CUT = re.compile("(?<=\\w)[\\-\N{SOFT HYPHEN}%s]\r?\n[ \t>+#*/|]*" % DASHES)
DECODING_PASSES = 5
BYTES = re.compile(r"(?:\\(?:[0-7]{3}|x[0-9a-fA-F]{2}))+")   # accents as git and python print them
CODED = re.compile(r"[%&\\]")
# What a tool writes as a code. "old percent" is a %xx that is not UTF-8, as in "%data".
CODES = ("percent", "old percent", "html", "unicode", "bytes", "controls")
WORD = re.compile(r"[^\W_]+")
WORD_WITH_APOSTROPHE = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
TOKEN = re.compile(r"[A-Za-z0-9_]+|\n|[^\S\n]+|[^A-Za-z0-9_\s]")


def from_bytes(match):
    codes = re.findall(r"\\([0-7]{3}|x[0-9a-fA-F]{2})", match.group(0))
    raw = bytes(int(code[1:], 16) if code[0] == "x" else int(code, 8) & 255 for code in codes)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def decoded(text, kept=()):
    """The text behind the codes a tool writes, coded once or several times; the kinds of code in "kept" stay as written."""
    def percent(match):
        raw = urllib.parse.unquote_to_bytes(match.group(0))
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return match.group(0) if "old percent" in kept else raw.decode("latin-1")

    for _ in range(DECODING_PASSES):
        before = text
        text = re.sub(r"\\{2,}", lambda match: "\\", text)
        if "percent" not in kept:
            text = re.sub(r"(?:%[0-9a-fA-F]{2})+", percent, text)
        if "html" not in kept:
            text = html.unescape(text)
        if "unicode" not in kept:
            text = re.sub(r"\\[u]([0-9a-fA-F]{4})", lambda match: chr(int(match.group(1), 16)), text)
        if "bytes" not in kept:
            text = BYTES.sub(from_bytes, text)
        if "controls" not in kept:
            text = re.sub(r"\\[nrt]", " ", text)
        if text == before:
            break
    return text


def partly_decoded(text):
    """The coded lines, each kind of code in turn decoded or left: a name may need one kind read each way."""
    lines = [line for line in text.split("\n") if CODED.search(line)]
    if not lines:
        return []
    text = "\n\n".join(lines)
    whole = decoded(text)
    present = [kind for kind in CODES if decoded(text, (kind,)) != whole]
    return [decoded(text, kept) for size in range(1, len(present) + 1) for kept in itertools.combinations(present, size)]


def bare(text):
    """Without accents, invisible characters, letter case nor joined letters; the signs stay."""
    if not text.isascii():
        text = "".join(c for c in unicodedata.normalize("NFKD", text) if unicodedata.category(c) not in ("Mn", "Cf"))
        text = text.translate(APOSTROPHES)
    return text.casefold().translate(LETTERS)


def fold(text):
    """Bare words with one space for each short run of signs or line break between them; a blank line stays a limit."""
    parts = []
    for part in BLANK_LINE.split(text):
        part = " ".join(bare(part).split())
        parts.append(SIGNS.sub(lambda match: " " if len(match.group(0)) <= LONGEST_SIGNS else " . ", part).strip())
    return " . ".join(part for part in parts if part)


def without_markup(text):
    """Link targets and tags taken away, for the words they stand between."""
    text = re.sub(r"\[([^\]\n]*)\]\([^)\n]*\)", r"\1", text)
    return re.sub(r"</?[A-Za-z][^<>\n]*>", " ", text)


def normalised(text):
    """Line by line: NFKC, no invisible character, one kind of dash."""
    if text.isascii():
        return text
    visible = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return re.sub("[%s]" % DASHES, "-", unicodedata.normalize("NFKC", visible))


def tokens(text):
    """Words of ASCII letters, digits and "_", and each other sign alone: a name is found between two of them."""
    if text.isascii():
        return TOKEN.findall(re.sub(r"[^\S\n]+", " ", text.lower()))
    return [token if token == "\n" else " " if token.isspace() else token.casefold() for token in TOKEN.findall(text)]


# --- Forms of a listed value ---------------------------------------------------------------------------------------------------------

def misread(value):
    """value as a program shows its UTF-8 bytes when it takes them for Windows text."""
    raw = value.encode("utf-8")
    try:
        return raw.decode("cp1252")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def orders_of(spelling):
    """The last word first, and the two words of a name as one from 6 letters or digits, in both orders. The words are what
    spaces cut, then what signs cut: a word may hold a sign ("R&D Quibbles")."""
    found = []
    for words in ([word for word in spelling.split() if WORD.search(word)],
                  WORD_WITH_APOSTROPHE.findall(spelling.translate(APOSTROPHES))):
        if len(words) < 2:
            continue
        found.append(fold(words[-1]) + " " + fold(" ".join(words[:-1])))
        if len(words) == 2:
            first, second = (SIGNS.sub("", fold(word)) for word in words)
            if len(first + second) >= 6:
                found += [first + second, second + first]
    return found


def forms_of(value, name):
    """The other writings of one listed value. name: a listed name or label, not an identifier."""
    composed, found = unicodedata.normalize("NFC", value), []
    for spelling in dict.fromkeys((value, composed.translate(UMLAUTS), misread(composed))):
        found += [spelling, JOINERS.sub(" ", spelling).strip(), fold(spelling)] + (orders_of(spelling) if name else [])
    # "C++" must not become the letter c
    return [form for form in dict.fromkeys(found) if form and form != value and len(form) >= min(3, len(value))]


def account_names():
    """The names of the account and of its home folder, the common account of a container left out."""
    account = pwd.getpwuid(os.getuid())
    found = (getpass.getuser(), Path.home().name, account.pw_name, Path(account.pw_dir).name)
    return [name for name in dict.fromkeys(found) if name.strip().lower() not in ("node", "root", "runner")]


# --- Rules ---------------------------------------------------------------------------------------------------------------------------

SHORTEST_LABEL = 6
WINDOW = 8   # lines over which a split name is given its own line; a longer split is given the first line of its block


def plain_word(word):
    return "".join(c for c in unicodedata.normalize("NFD", word) if unicodedata.category(c) != "Mn").casefold()


class Rules:
    """What the lists and the settings make searchable."""

    def __init__(self, sources, settings):
        self.starts, self.pairs, self.identifiers, self.workspaces = {}, {}, [], []
        self.identifiers_written = []   # the listed identifiers without their other forms, for an agreed identity
        self.common = {plain_word(word) for word in sources.common}
        self.generic = {name.casefold() for name in sources.generic}
        self.assignment = assignment_shape(settings["secret_variables"])
        self.default = default_shape(settings["secret_variables"])
        for name in sources.names:
            self.add_name(name, [name, *forms_of(name, True)])
        labels = list(dict.fromkeys(label.strip() for label in sources.labels + sources.line_labels))
        for label in labels:
            self.add_label(label)
        for value in sources.identifiers:
            self.add_identifier(value, "file", forms_of(value, False))
        for value in sources.key_identifiers:
            self.add_identifier(value, "key", forms_of(value, False))
        for value in sources.identifier_comments:
            self.add_identifier(value, "file")
        for value in account_names():
            self.add_identifier(value, "account")
        for path in settings["workspace_paths"] if settings["workspace_paths"] != "none" else ():
            self.workspaces += [form.rstrip("/").lower() for form in (path, os.path.realpath(path)) if form.strip("/")]
        self.not_searched = [label for label in labels if not self.hits(label)]
        if not any(self.hits(name) for name in sources.names):
            raise refused("names list: nothing to search in it")
        if labels and len(self.not_searched) == len(labels):
            raise refused("team extract: nothing to search in it")

    def add_identifier(self, value, source, forms=()):
        entry = lambda form: (form.lower(), value.casefold(), source)
        long_enough = lambda form: len(form.strip()) >= SHORTEST_IDENTIFIER
        self.identifiers += [entry(form) for form in (value, *forms) if long_enough(form)]
        self.identifiers_written += [entry(form) for form in (value, normalised(value)) if long_enough(form)]

    def add_name(self, value, forms):
        key = normalised(value).casefold()
        for form in forms:
            for written in (form, normalised(form)):
                sequence = tokens(written.strip())
                if sequence:
                    self.starts.setdefault(sequence[0], {})[tuple(sequence)] = key

    def distinctive(self, label):
        words = [word for word in re.split(r"[\s\-_]+", label.strip()) if len(word) > 3]
        return len(label.strip()) >= SHORTEST_LABEL and any(plain_word(word) not in self.common for word in words)

    def add_label(self, label):
        if label.casefold() in self.generic or len(label) < SHORTEST_LABEL:
            return
        if self.distinctive(label):   # a form made of common words, or listed as generic, would refuse ordinary text
            self.add_name(label, [label] + [form for form in forms_of(label, True)
                                            if self.distinctive(form) and form.casefold() not in self.generic])
        words = WORD.findall(bare(label))
        if len(words) == 2 and not self.distinctive(" ".join(words)):
            self.pairs[tuple(words)] = normalised(label).casefold()

    # -- one text --------------------------------------------------------
    def names_in(self, text):
        found, sequence = set(), tokens(text)
        if self.starts.keys().isdisjoint(sequence):
            return found
        for position, token in enumerate(sequence):
            for listed, key in self.starts.get(token, {}).items():
                if key not in found and tuple(sequence[position:position + len(listed)]) == listed:
                    found.add(key)
        return found

    def pairs_in(self, text):
        """Labels of two common words, with a sign between them; a plain space is ordinary text."""
        found = set()
        if not self.pairs:
            return found
        text = bare(text)
        for first, second in itertools.pairwise(WORD.finditer(text)):
            key = self.pairs.get((first.group(), second.group()))
            between = text[first.end():second.start()] if key else ""
            if between.strip() and not BLANK_LINE.search(between) and len(" ".join(between.split())) <= LONGEST_SIGNS:
                found.add(key)
        return found

    def hits(self, text, path=False, without=(), as_written=False):
        """{(kind, listed value)} of a text in every reading. path: "-" and "_" separate words, as in a file or ref name.
        without: sources of identifiers that do not apply. as_written: identifiers are compared only raw and normalised, on
        both sides; names and labels keep every reading."""
        written = [text, "\n".join(map(normalised, text.split("\n")))]
        if not text.isascii():
            written.append(text.translate(TWINS))
        if path:   # "_" alone too: a listed name may end with "-"
            written += [JOINERS.sub(" ", text), text.replace("_", " ")]
        plain = list(dict.fromkeys((text, decoded(text))))
        partly = partly_decoded(text)
        whole = plain + [CUT.sub("", reading) for reading in plain] + partly
        forms = dict.fromkeys(form for reading in dict.fromkeys(whole) for form in (reading, without_markup(reading)))
        everything = "\n\n".join(dict.fromkeys(written + [fold(form) for form in forms]))
        plain += partly
        found = {("name", key) for key in self.names_in(everything) | self.pairs_in("\n\n".join(plain))}
        lower = everything.lower()
        identifiers, sought = self.identifiers, lower
        if as_written:
            identifiers, sought = self.identifiers_written, "\n\n".join((text, normalised(text))).lower()
        found |= {("identifier", key) for form, key, source in identifiers if source not in without and form in sought}
        if self.workspaces:
            lower += "\n" + "\n".join(plain).lower()
            found |= {("identifier", folder) for folder in self.workspaces if folder in lower}
        return found

    def places(self, lines, **scope):
        """[(kind, value, first line, last line)], from 0: each line that holds a listed value, and each group of lines that
        holds one only when read together."""
        read = lambda start, end: self.hits("\n".join(lines[start:end]), **scope)
        listed = read(0, len(lines))
        if not listed or len(lines) == 1:
            return [(*key, 0, 0) for key in listed]
        found = {}

        def look(start, end, keys):
            keys = keys & read(start, end)
            if not keys:
                return
            if end - start > 4 * WINDOW:
                middle = (start + end) // 2
                look(start, middle + WINDOW, keys)
                look(middle, end, keys)
                return
            for first in range(start, end):
                last = min(first + WINDOW, end)
                left = keys & read(first, last)
                if not left:
                    continue
                for key in left & read(first, first + 1):
                    found[key, first] = first
                for stop in range(first + 2, last + 1):
                    for key in (left & read(first, stop)) - read(first + 1, stop):
                        found.setdefault((key, first), stop - 1)

        look(0, len(lines), listed)
        for key in listed - {key for key, _ in found}:
            found[key, 0] = len(lines) - 1
        return [(*key, first, last) for (key, first), last in found.items()]

    def secrets(self, line):
        """[(family, value)] of one line; the value serves only to tell two secrets of a line apart."""
        line = line.translate(LINE_SEPARATORS)
        found = [("private key", match.group(0)) for match in KEY_HEADER.finditer(line)]
        for family, shape in (*TOKENS, ("address with a password", ADDRESS_PASSWORD)):
            found += [(family, match.group(1)) for match in shape.finditer(line) if not is_placeholder(match.group(1))]
        for match in self.assignment.finditer(line) if self.assignment else ():
            value = next(group for group in match.groups() if group is not None)
            constant = match.group(3) is not None and CONSTANT_NAME.fullmatch(value)
            if not (is_placeholder(value) or value.startswith(("(", "[", "$", "<", "{", "`", "%")) or constant):
                found.append(("secret variable", value))
        return found

    def defaulted(self, line):
        """The names of the secret variables that a line gives a default."""
        return self.default(line) if self.default else []


def unsearchable(text):
    """[(kind, value, reason, start, end)]: a password that begins with $, and a file carried as base64 text."""
    found = [("secret", ("address with a password", match.group(1)), "an address with a password that begins with $",
              match.start(), match.end()) for match in DOLLAR_PASSWORD.finditer(text)
             if PASSWORD_END.search(match.group(1)) and not VARIABLE_PASSWORD.match(match.group(1))]
    return found + [("unreadable", "base64", "a file embedded as base64 text, it cannot be searched", match.start(), match.end())
                    for match in EMBEDDED.finditer(text)]


# --- Git objects ---------------------------------------------------------------------------------------------------------------------

IDENTITY = re.compile(r"([^<>]*) <([^<>]*)> [0-9]+ [+-][0-9]{4}")
CO_AUTHOR = re.compile(r"\s*co-authored-by\s*:(.*)$", re.IGNORECASE)
SIGNATURE = re.compile(r"-----BEGIN [A-Z0-9 ]*(?:SIGNATURE|SIGNED MESSAGE|PGP MESSAGE)-----")
REGISTER_NUMBER = re.compile(r"(?<!\w)R-[0-9]+(?:-[0-9]+)*")
LFS_POINTERS = (b"version https://git-lfs.github.com/spec/", b"version https://hawser.github.com/spec/",
                b"version http://git-media.io/v/")
LINK, SUBMODULE = "120000", "160000"
# The headers that can be searched or hold nothing to search; any other one is refused.
HEADERS = {
    "commit": {"tree": OBJECT_NAME.pattern, "parent": OBJECT_NAME.pattern, "author": ".*", "committer": ".*",
               "encoding": "(?i:utf-?8)", "mergetag": ".*"},
    "tag": {"object": OBJECT_NAME.pattern, "type": "commit|tag|tree|blob", "tag": ".*", "tagger": ".*"},
}
DIFFERENCE = ("-r", "--no-renames", "--no-ext-diff", "--no-color")
LIST_OF_FILES = ("git -c core.quotepath=off diff-tree -m --root -r --no-renames --no-commit-id --name-only --diff-filter=d %s"
                 " | LC_ALL=C sort -u")


@contextlib.contextmanager
def private_copy(git):
    """The objects of a repository without its settings, attributes, grafts nor replaced objects; nothing is written in it."""
    if git.read("rev-parse", "--is-shallow-repository").strip() != "false":
        raise refused("push input: a shallow repository, some commits are missing")
    common = git.read("rev-parse", "--path-format=absolute", "--git-common-dir").rstrip("\n")
    with tempfile.TemporaryDirectory(prefix="names-check-") as temporary:
        copy = os.path.join(temporary, "copy")
        done = Git(git.program).run("clone", "--quiet", "--shared", "--no-checkout", "--template=", common, copy,
                                    environment=clean_environment(GIT_ALLOW_PROTOCOL="file"))
        if done.returncode != 0:
            raise Stop("check impossible: temporary copy")
        yield Git(git.program, folder=copy)


def split_object(raw):
    """(header lines, message, whether all of it is UTF-8)."""
    try:
        text, good = raw.decode("utf-8"), True
    except UnicodeDecodeError:
        text, good = raw.decode("utf-8", "replace"), False
    head, _, message = text.partition("\n\n")
    return head.split("\n"), message, good


def values_of(header, name):
    return [line[len(name) + 1:] for line in header if line.startswith(name + " ")]


def merged_tags(header):
    """The text of each tag that git copied into a merge commit."""
    tags = []
    for line in header:
        if line.startswith("mergetag "):
            tags.append([line[len("mergetag "):]])
            inside = True
        elif line.startswith(" ") and tags and inside:
            tags[-1].append(line[1:])
        else:
            inside = False
    return ["\n".join(lines) for lines in tags]


class Changed(NamedTuple):
    """One file of a commit compared with one parent."""
    mode: str
    blob: str
    blocks: list    # [(first line number, [line as bytes])], one line around each change
    added: set      # numbers of the added lines
    cut: set        # numbers of the lines that follow a removed one

    def holds_new(self, first, last):
        """Whether these lines, read together, are new for that parent."""
        return any(n in self.added for n in range(first, last + 1)) or any(n in self.cut for n in range(first + 1, last + 1))


def read_patch(patch):
    """[(blocks, added, cut)] of each part of a patch, in its order."""
    parts, block, left = [], None, 0
    for line in patch.split(b"\n"):
        if left > 0 and line[:1] in (b" ", b"+", b"-", b""):
            _, added, cut = parts[-1]
            if line.startswith(b"-"):
                removed = True
                continue
            if line.startswith(b"+"):
                added.add(number)
            if removed:
                cut.add(number)
            removed = False
            block.append(line[1:])
            number, left = number + 1, left - 1
        elif line.startswith(b"diff --git "):
            parts.append(([], set(), set()))
        elif start := re.match(rb"@@ -\S+ \+(\d+)(?:,(\d+))? @@", line):
            number, left, removed, block = int(start.group(1)), int(start.group(2) or 1), False, []
            parts[-1][0].append((number, block))
    return parts


# --- Reading of what is sent or published --------------------------------------------------------------------------------------------

class Hit(NamedTuple):
    kind: str             # name, identifier, secret, identity, binary, unreadable
    place: str            # where an acceptance applies: "file number 2, line 3", "message, line 3", "author"
    file: str             # what the replay result gives: a path, "file number 2", "message", "ref", "tag message"
    line: int | None
    commit: str | None    # None: held by a branch or a tag only
    reason: str           # what a refusal says, never a value
    named: str | None     # the commit a refusal names: for a tag, the tagged one


class Report(NamedTuple):
    hits: list
    registers: list       # places of the register numbers
    commits: int
    unread: list          # binary files, as the publication command reads them


class Source(NamedTuple):
    """Where a text comes from."""
    place: str
    file: str
    shown: str
    commit: str | None = None
    named: str | None = None


class Reader:
    """Reads texts, refs and commits with the rules. again: also what a parent of the commit already holds beside a change, or that
    a merge brings, as a push does; without it each line is read once, in the commit that adds it."""

    def __init__(self, rules, settings, git=None, again=False):
        self.rules, self.settings, self.git, self.again = rules, settings, git, again
        self.hits, self.registers, self.unread, self.commits, self.seen, self.set_apart = [], [], [], 0, set(), {}

    def report(self):
        return Report(self.hits, self.registers, self.commits, self.unread)

    def add(self, kind, source, reason, value=None, line=None):
        place = source.place if line is None else "%s, line %d" % (source.place, line)
        if (source.commit, source.named, place, kind, value) in self.seen:
            return
        self.seen.add((source.commit, source.named, place, kind, value))
        self.hits.append(Hit(kind, place, source.file, line, source.commit, reason, source.named or source.commit))

    # -- texts -----------------------------------------------------------
    def read_lines(self, lines, source, first=1, new=None, tolerated=None, path=False):
        """new(first, last): whether these lines are new in the commit; tolerated: number of the line where an identifier is."""
        found = [(start, end, kind, value, kind) for kind, value, start, end in self.rules.places(lines, path=path)]
        for index, line in enumerate(lines):
            found += [(index, index, "secret", secret, "secret") for secret in self.rules.secrets(line)]
            found += [(index, index, "secret", ("default", name), "a non-empty default on " + self.variable_said(name))
                      for name in self.rules.defaulted(line)]
        text = "\n".join(lines)
        for kind, value, reason, start, end in unsearchable(text):
            found.append((text.count("\n", 0, start), text.count("\n", 0, end), kind, value, reason))
        for start, end, kind, value, reason in sorted(found, key=repr_of_place):
            line = first + start
            if kind == "identifier" and start == end and line == tolerated:
                continue
            if self.again or new is None or new(line, first + end):
                self.add(kind, source, "finding: %s in %s, line %d" % (reason, source.shown, line), value, line)
        for index, line in enumerate(lines, first):
            if new is None or new(index, index):
                self.read_registers(line, "%s, line %d" % (source.shown, index), (source.commit, source.place, index))

    def variable_said(self, name):
        """The suffix of a variable name is free text: a name that holds a finding is not printed."""
        held = self.rules.places([name], path=True) or self.rules.secrets(name) or unsearchable(name)
        return "a secret variable, name withheld" if held else "the secret variable " + name

    def read_registers(self, text, place, where):
        for rank, _ in enumerate(REGISTER_NUMBER.finditer(text)):
            if (*where, "register", rank) not in self.seen:
                self.seen.add((*where, "register", rank))
                self.registers.append(place)

    def read_name(self, text, source, path=True, without=(), as_written=False):
        """A path, a ref name or a person; returns whether it holds a finding."""
        lines = text.split("\n")
        found = {(kind, value) for kind, value, _, _ in self.rules.places(lines, path=path, without=without, as_written=as_written)}
        found |= {("secret", secret) for line in lines for secret in self.rules.secrets(line)}
        found |= {(kind, value) for kind, value, *_ in unsearchable(text)}
        for kind, value in sorted(found, key=repr):
            self.add(kind, source, "finding: %s in %s" % (kind, source.shown), value)
        return bool(found)

    # -- people, commits and tags ----------------------------------------
    def admitted(self, name, email, co_author=False):
        """A name and an address together; a prefix entry holds for co-authors only."""
        return any(entry["email"] == email and (entry.get("name") == name or (
            co_author and "name_prefix" in entry and name.startswith(entry["name_prefix"]))) for entry in self.settings["identities"])

    def read_person(self, header, role, source, exception=True):
        found = values_of(header, role)
        match = IDENTITY.fullmatch(found[0]) if len(found) == 1 else None
        source = source._replace(place=source.place + role, shown=role, file=role if source.file == "message" else source.file)
        agreed = bool(match) and self.admitted(match.group(1), match.group(2))
        if not agreed:
            self.add("identity", source, "identity: %s not in the agreed list" % role)
        if match:
            public = exception and {"name": match.group(1), "email": match.group(2)} == self.settings["public_identity"]
            self.read_name(match.group(1), source, path=False, without=("account", "key") if public else ("account",),
                           as_written=agreed)

    def read_message(self, message, source):
        """The names of the co-authors are read with the message."""
        for number, line in enumerate(message.split("\n"), 1):
            trailer = CO_AUTHOR.match(line)
            person = re.fullmatch(r"([^<>]*)<([^<>]+)>", trailer.group(1).strip()) if trailer else None
            if trailer and not (person and self.admitted(person.group(1).strip(), person.group(2), co_author=True)):
                self.add("identity", source, "identity: co-author not in the agreed list", line=number)
        self.read_lines(message.split("\n"), source)

    def check_headers(self, kind, header, good, source):
        """What cannot be searched as written is refused: another encoding, any other header."""
        source = source._replace(place=source.place + "header", file=source.file)
        if not good:
            self.add("unreadable", source, "push input: text that is not UTF-8", "encoding")
        previous = None
        for line in header:
            if line.startswith(" ") and previous == "mergetag":
                continue
            previous, _, value = line.partition(" ")
            if previous not in HEADERS[kind] or not re.fullmatch(HEADERS[kind][previous], value):
                self.add("unreadable", source, "push input: a header that cannot be searched", "header")

    def read_tag(self, header, message, good, source, exception=True):
        """source: place is what comes before the parts of the tag in the place of a hit."""
        self.check_headers("tag", header, good, source)
        if SIGNATURE.search(message):
            self.add("unreadable", source._replace(place=source.place + "signature"),
                     "push input: a signature that cannot be searched", "signature")
        self.read_person(header, "tagger", source, exception)
        for name in values_of(header, "tag"):
            self.read_name(name, source._replace(place=source.place + "tag name", shown="tag name"))
        self.read_message(message, source._replace(place=source.place + "message"))

    def read_ref(self, ref, sha):
        """The name of a branch or a tag and its tag objects; returns the commit."""
        tags = []
        while True:
            kind = self.git.run("cat-file", "-t", sha)
            kind = kind.stdout.strip() if kind.returncode == 0 else b"unknown object"
            if kind == b"commit":
                break
            tag = self.git.run("cat-file", "tag", sha)
            if kind != b"tag" or tag.returncode != 0:
                raise refused("push input: a ref that does not name a commit")
            tags.append(split_object(tag.stdout))
            target = values_of(tags[-1][0][:1], "object")
            if not target or not OBJECT_NAME.fullmatch(target[0]):
                raise refused("push input: unreadable tag")
            sha = target[0]
        self.read_ref_name(ref, sha)
        for header, message, good in tags:
            self.read_tag(header, message, good, Source("", "tag message", "message", named=sha))
        return sha

    def read_ref_name(self, ref, commit):
        source = Source("ref", "ref", "branch", named=commit)
        try:
            ref.encode("utf-8")
        except UnicodeEncodeError:
            self.add("unreadable", source, "push input: a ref name that is not UTF-8")
            ref = ref.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
        self.read_name(ref, source)
        self.read_registers(ref, "ref", (ref, commit))

    def read_commits(self, tips, base=None):
        """Each commit reachable from the tips and not from the base, once, the oldest first."""
        if not tips:
            return
        commits = self.git.read("rev-list", "--topo-order", "--reverse", *dict.fromkeys(tips), *(["--not", base] if base else []),
                                "--").split()
        self.commits = len(commits)
        for sha, raw in zip(commits, self.objects(commits)):
            header, message, good = split_object(raw)
            source = Source("", "message", "message", commit=sha)
            self.check_headers("commit", header, good, source)
            for role in ("author", "committer"):
                self.read_person(header, role, source)
            self.read_message(message, source._replace(place="message"))
            for rank, text in enumerate(merged_tags(header), 1):
                tag, _, tag_message = text.partition("\n\n")
                self.read_tag(tag.split("\n"), tag_message, True, source._replace(place="merged tag %d, " % rank), exception=False)
            self.read_files(sha, values_of(header, "parent"))

    # -- files -----------------------------------------------------------
    def objects(self, names):
        """The content of each object, in the same order."""
        done = self.git.run("cat-file", "--batch", data="".join(name + "\n" for name in names).encode())
        found, position = [], 0
        for name in names:
            end = done.stdout.find(b"\n", position)
            fields = done.stdout[position:end].split()
            if done.returncode != 0 or end < 0 or len(fields) != 3 or fields[0] != name.encode():
                raise refused("push input: unreadable object")
            position = end + 1 + int(fields[2])
            found.append(done.stdout[end + 1:position])
            position += 1
        return found

    def changes(self, parent, sha):
        """{path as bytes: Changed} of the files that a commit adds or changes, compared with one parent or with nothing."""
        scope = [parent, sha] if parent else ["--root", "--no-commit-id", sha]
        listed = self.git.read_bytes("diff-tree", "--raw", "-z", "--no-abbrev", *DIFFERENCE, *scope).split(b"\0")
        parts = iter(read_patch(self.git.read_bytes("-c", "diff.suppressBlankEmpty=false", "diff-tree", "-p", "-U1", "--text",
                                                    "--no-textconv", *DIFFERENCE, *scope)))
        found, unreadable = {}, refused("push input: a change that cannot be read, commit " + sha[:12])
        for entry, path in zip(listed[::2], listed[1::2]):
            _, mode, _, blob, status = entry.decode("ascii").split()
            part = next(parts, None)
            if status == "T":   # a file replaced by a link, or the reverse: removed, then added
                part = next(parts, None)
            if part is None:
                raise unreadable
            if mode != "000000":
                found[path] = Changed(mode, blob, *part)
        if next(parts, None) is not None:
            raise unreadable
        return found

    def apart(self, sha):
        """The submodules and the empty folders of a commit. This listing obeys no setting, unlike a difference."""
        if sha not in self.set_apart:
            empty = self.git.read("hash-object", "-t", "tree", os.devnull).strip().encode()
            entries = self.git.read_bytes("ls-tree", "-r", "-t", "-z", "--full-tree", sha).split(b"\0")
            self.set_apart[sha] = {entry for entry in entries if entry.startswith((SUBMODULE.encode(), b"040000 tree " + empty))}
        return self.set_apart[sha]

    def read_files(self, sha, parents):
        apart = self.apart(sha)
        if not self.again:
            apart = apart.difference(*map(self.apart, parents))
        for rank, entry in enumerate(sorted(apart), 1):
            what = "a submodule" if entry.startswith(SUBMODULE.encode()) else "an empty folder"
            self.add("unreadable", Source("%s, number %d" % (what[what.index(" ") + 1:], rank), "file", "", commit=sha),
                     "push input: %s, its name may not be searched" % what)
        compared = [self.changes(parent, sha) for parent in parents or [None]]
        paths = sorted(set().union(*compared))
        blobs = sorted({changed.blob for changes in compared for changed in changes.values() if changed.mode != SUBMODULE})
        contents = dict(zip(blobs, self.objects(blobs)))
        for rank, raw in enumerate(paths, 1):
            changed = [changes.get(raw) for changes in compared]
            if self.again or all(changed):   # otherwise the file is the one of a parent
                self.read_file(sha, rank, raw, [one for one in changed if one], contents, all(changed))

    def read_file(self, sha, rank, raw, changed, contents, new_file):
        number = "file number %d" % rank
        source = Source("path, " + number, "path, " + number, "path, " + number, commit=sha)
        try:
            path = raw.decode("utf-8")
        except UnicodeDecodeError:
            path = raw.decode("utf-8", "replace")
            self.add("unreadable", source, "push input: a file path that is not UTF-8, %s" % number)
        masked = self.read_name(path, source) or not path.isprintable() or "\N{REPLACEMENT CHARACTER}" in path
        if new_file:
            self.read_registers(path, "path, " + number, (sha, number))
        if changed[0].mode == SUBMODULE:
            return
        shown = number if masked else path
        source = Source(number, shown, shown, commit=sha)
        content = contents[changed[0].blob]
        if b"\0" in content:
            self.add("binary", source, "finding: a binary file, it cannot be searched, %s" % shown)
            self.unread.append({"commit": sha, "file": shown, "reason": "binary"})
            return
        if content.lstrip().startswith(LFS_POINTERS):
            self.add("unreadable", source, "push input: a Git LFS pointer, its file is not read, %s" % shown, "pointer")
        try:
            content.decode("utf-8")
        except UnicodeDecodeError:
            self.add("unreadable", source, "push input: a file that is not UTF-8, %s" % shown, "encoding")
        lines = content.split(b"\n")
        if lines[-1] == b"":
            lines.pop()
        tolerated, declared = None, self.settings["tolerated_line"]
        if declared != "none" and path == declared["file"] and lines and lines[-1] == declared["sentence"].encode():
            tolerated = len(lines)
        new = lambda first, last: new_file and all(one.holds_new(first, last) for one in changed)
        for one in changed:
            for first, block in one.blocks:
                if lines[first - 1:first - 1 + len(block)] != block:
                    raise refused("push input: a change that cannot be read, commit " + sha[:12])
                self.read_lines([line.decode("utf-8", "replace") for line in block], source, first, new, tolerated,
                                path=one.mode == LINK)


def repr_of_place(found):
    """The order in which the hits of a text are given, the same at each run."""
    start, end, kind, value, _ = found
    return start, kind, repr(value), end


# --- The four inputs -----------------------------------------------------------------------------------------------------------------

def read_push(rules, settings, git, base, refs):
    with private_copy(git) as copy:
        reader, tips = Reader(rules, settings, copy, again=True), []
        for _, sha, ref, _ in refs:
            if not sha.strip("0"):
                continue
            if not ref.startswith(("refs/heads/", "refs/tags/")):
                raise refused("push input: only a branch or a tag can be pushed")
            tips.append(reader.read_ref(ref, sha))
        reader.read_commits(tips, base)
        return reader.report()


def read_range(rules, settings, git, base, tip, branches):
    with private_copy(git) as copy:
        reader = Reader(rules, settings, copy)
        for branch in branches:
            reader.read_ref_name(branch, None)
        reader.read_commits([tip], base)
        return reader.report()


def read_text(rules, settings, text):
    reader = Reader(rules, settings)
    reader.read_lines(text.split("\n"), Source("text", "text", "text"))
    return reader.report()


def read_all_refs(rules, settings, clone):
    """Every branch and tag, from the first commit."""
    reader, tips = Reader(rules, settings, clone), []
    for line in clone.read("for-each-ref", "--format=%(objectname) %(refname)", "refs/heads", "refs/tags").splitlines():
        sha, ref = line.split(" ", 1)
        tips.append(reader.read_ref(ref, sha))
    reader.read_commits(tips)
    return reader.report()


# --- Verdict -------------------------------------------------------------------------------------------------------------------------

def key_of(hit):
    return "%s|%s" % (hit.kind, hit.place)


def accepted_hits(state, address, commit, key):
    return sum(entry["hits"] for entry in state["accepted"]
               if (entry["address"], entry["commit"], "%s|%s" % (entry["kind"], entry["place"])) == (address, commit, key))


def unaccepted(report, state, address):
    """(hits that still refuse, number of hits set aside by the author's acceptances)."""
    seen, left = {}, []
    for hit in report.hits:
        place = (hit.commit, key_of(hit))
        seen[place] = seen.get(place, 0) + 1
        if hit.commit is None or seen[place] > accepted_hits(state, address, *place):
            left.append(hit)
    return left, len(report.hits) - len(left)


def tell(report, rules):
    for place in report.registers:
        say("register number: " + place)
    if rules.not_searched:
        say("not searched: %d" % len(rules.not_searched))


def refuse_hits(hits, published=(), address=""):
    """published: the commits whose findings the last replay numbered."""
    numbered = []
    for hit in hits:
        if hit.commit and hit.commit in published:
            say("refused: published finding: %s; the author runs: check_names.py accept %s %s"
                % (hit.commit[:12], address, hit.commit))
            continue
        say("refused: " + hit.reason + (", commit " + hit.named[:12] if hit.named else ""))
        if hit.commit and "file number " in hit.reason and hit.commit not in numbered:
            numbered.append(hit.commit)
    for commit in numbered:
        say("files of that commit, in the order of their numbers: " + LIST_OF_FILES % commit[:12])


class Run:
    """One run of a check: what the last line says."""

    def __init__(self):
        self.commits, self.started = 0, time.monotonic()

    def seconds(self):
        return round(time.monotonic() - self.started, 1)


def prepare(folder):
    settings = check_laid_files(folder)
    check_programs(settings)
    return settings


def rules_and_state(settings):
    sources = read_sources(settings)
    state = load_state(settings["state_file"])
    check_counts(state, sources)
    if settings["labels"] == "none":
        say("labels: none")
    return Rules(sources, settings), state


# --- Around a push -------------------------------------------------------------------------------------------------------------------

def run_other_hooks(settings, arguments, lines):
    """The project's own hooks, first, as Git would call them: same arguments, ref lines, folder and environment."""
    if settings["other_hooks"] == "none":
        return
    for hook in settings["other_hooks"]:
        try:
            code = subprocess.run([hook, *arguments], input=lines).returncode
        except OSError:
            code = None
        if code != 0:
            raise refused("other hook: " + hook)


def shown_address(address):
    """An address as it may be printed: no password, and nothing before "@" in an http address."""
    address, found = re.subn(r"(?i)^(https?://).*@", r"\1...@", address)
    if not found:
        address = re.sub(r"^([A-Za-z][A-Za-z0-9+.-]*://)[^/]*:[^/]*@", r"\1...@", address)
        address = re.sub(r"^[^/@:]*:[^/]*@", "...@", address)
    return address


def parse_ref_lines(lines):
    parsed = []
    for line in lines.decode("utf-8", "surrogateescape").split("\n"):
        if not line:
            continue
        fields = line.split(" ")
        if len(fields) != 4 or not (OBJECT_NAME.fullmatch(fields[1]) and OBJECT_NAME.fullmatch(fields[3])):
            raise refused("push input")
        parsed.append(fields)
    return parsed


def check_forbidden_history(settings, git, refs):
    """Neither the declared branch, nor a commit, nor an exact file of the history of the declared commit or of the branch."""
    declared = settings["forbidden_history"]
    if declared == "none":
        return
    stop = refused("forbidden history: " + declared["branch"])
    name = "refs/heads/" + declared["branch"]
    if any(name in (local_ref, remote_ref) for local_ref, _, remote_ref, _ in refs):
        raise stop
    if not git.holds(declared["commit"]):
        raise refused("forbidden history: %s: the declared commit is not held here, nothing to compare with" % declared["branch"])
    held, unreadable = [declared["commit"]], refused("forbidden history: %s: the branch cannot be read" % declared["branch"])
    listed = git.run("for-each-ref", "--format=%(objectname) %(refname)", name)
    if listed.returncode != 0 or listed.stderr:   # a broken ref is only warned about, then left out
        raise unreadable
    tip = dict(row.split(" ", 1)[::-1] for row in listed.stdout.decode("utf-8", "surrogateescape").splitlines()).get(name)
    if tip:
        if not git.holds(tip):
            raise unreadable
        held.append(tip)
    elif git.run("symbolic-ref", "-q", name).returncode != 1:   # a link to nothing is left out without a word
        raise unreadable
    objects = lambda *tips: {row.split(" ", 1)[0] for row in git.read("rev-list", "--objects", *tips).splitlines()}
    empty = git.read("hash-object", "-t", "blob", os.devnull).strip()
    commits = set(git.read("rev-list", *held).split())
    files = {row.split()[2] for commit in commits for row in git.read("ls-tree", "-r", commit).splitlines()} - {empty}
    tips = [sha for _, sha, _, _ in refs if sha.strip("0")]
    if tips and objects(*tips) & (commits | files):
        raise stop


def check_push(folder, arguments, run):
    if len(arguments) != 2:
        raise refused("arguments")
    settings = check_laid_files(folder)
    lines = sys.stdin.buffer.read()
    run_other_hooks(settings, arguments, lines)
    if arguments[1] not in settings["remote_urls"]:
        raise refused("address: " + shown_address(arguments[1]))
    check_programs(settings)
    git = Git(settings["git"], git_dir=os.environ.get("GIT_DIR"))
    refs = parse_ref_lines(lines)
    check_forbidden_history(settings, git, refs)
    rules, state = rules_and_state(settings)
    if not git.holds(state["base"]):
        raise refused("state")
    report = read_push(rules, settings, git, state["base"], refs)
    run.commits = report.commits
    tell(report, rules)
    hits, accepted = unaccepted(report, state, settings["replay_url"])
    if accepted:
        say("accepted: %d" % accepted)
    refuse_hits(hits, state["numbers"], settings["replay_url"])
    return 1 if hits else 0


# --- Ranges and texts ----------------------------------------------------------------------------------------------------------------

def check_range(folder, arguments, run):
    commit, rest, options, branches = arguments[0], arguments[1:], {}, []
    while rest:
        if rest[0] == "--json":
            options["json"], rest = True, rest[1:]
        elif rest[0] == "--repo" and len(rest) > 1:
            options["repo"], rest = rest[1], rest[2:]
        elif rest[0] == "--branch" and len(rest) > 1:
            branches.append(rest[1])
            rest = rest[2:]
        else:
            raise refused("arguments")
    if not (options.get("json") and options.get("repo")):
        raise refused("arguments")
    settings = prepare(folder)
    rules, _ = rules_and_state(settings)
    git = Git(settings["git"], folder=options["repo"])
    base = git.run("rev-parse", "--verify", "--quiet", "refs/remotes/origin/main^{commit}").stdout.decode("ascii").strip()
    if not (base and git.holds(commit)):
        raise refused("range: origin/main or the commit is not held by this repository")
    report = read_range(rules, settings, git, base, commit, branches)
    run.commits = report.commits
    tell(report, rules)
    refuse_hits(report.hits)
    code = 1 if report.hits else 0
    # The form that the publication command reads. A binary file is not a finding there: it is a file that was not read.
    print(json.dumps({
        "format": 1, "base": {"ref": "origin/main", "sha": base}, "tip": commit, "commits": report.commits,
        "findings": [{"kind": hit.kind, "file": hit.file, "line": hit.line, "commit": hit.commit}
                     for hit in report.hits if hit.kind != "binary"],
        "accepted_examples": [], "not_examined": {"binary": len(report.unread), "size": 0, "files": report.unread},
        "warnings": [], "exit": code}))
    return code


def check_text(folder, arguments, run):
    if arguments:
        raise refused("arguments")
    settings = prepare(folder)
    try:
        text = sys.stdin.buffer.read().decode("utf-8")
    except UnicodeError:
        raise refused("text: not UTF-8") from None
    rules, _ = rules_and_state(settings)
    report = read_text(rules, settings, text)
    tell(report, rules)
    refuse_hits(report.hits)
    return 1 if report.hits else 0


# --- Replay and acceptance -----------------------------------------------------------------------------------------------------------

def number_findings(hits, numbers):
    """Gives each hit of a commit its number and records them: a number once given never goes to another finding."""
    given, found = {}, []
    for hit in hits:
        if hit.commit is None:
            found.append((hit, None))
            continue
        record = numbers.setdefault(hit.commit, {"last": 0, "places": {}, "taken": []})
        place = given.setdefault(hit.commit, {}).setdefault(key_of(hit), [])
        former = record["places"].get(key_of(hit), [])
        if len(place) < len(former):
            number = former[len(place)]
        else:
            record["last"] += 1
            number = record["last"]
        place.append(number)
        found.append((hit, number))
    for commit, record in numbers.items():
        record["places"] = given.get(commit, {})
    return found


def set_aside(found, state, address):
    """(findings that remain, number set aside): at each place, the numbers the author accepted go first."""
    places, remain = {}, []
    for hit, number in found:
        places.setdefault((hit.commit, key_of(hit)), []).append((hit, number))
    for (commit, key), group in places.items():
        if commit is None:
            remain += group
            continue
        taken = state["numbers"][commit]["taken"]
        group.sort(key=lambda entry: entry[1] not in taken)
        remain += group[accepted_hits(state, address, commit, key):]
    return remain, len(found) - len(remain)


def why_not_moved(clone, settings, base, main):
    """None when the published main may become the base."""
    if main == base:
        return "main is the base"
    if clone.run("merge-base", "--is-ancestor", base, main).returncode != 0:
        return "main does not descend from the base"
    here = Git(settings["git"])
    if here.run("rev-parse", "--git-dir").returncode != 0:
        return "the current folder is not in a repository"
    if not here.holds(main):
        return "this repository does not hold main"
    return None


def read_published(settings, temporary, run):
    """A fresh full copy of every branch and tag, taken without an account."""
    environment = clean_environment(HOME=temporary, GIT_SSH_COMMAND="false")
    copy = Path(temporary) / "published.git"
    done = Git(settings["git"]).run("-c", "credential.helper=", "clone", "--quiet", "--bare", "--no-local", settings["replay_url"],
                                    str(copy), environment=environment)
    if done.returncode != 0:
        raise Stop("check impossible: the public repository cannot be read")
    clone = Git(settings["git"], folder=copy)
    if clone.read("rev-parse", "--is-shallow-repository").strip() != "false":
        raise Stop("check impossible: the copy of the public repository is shallow")
    return clone


def replay(folder, arguments, run):
    if arguments:
        raise refused("arguments")
    settings = check_laid_files(folder)
    result = {"date": datetime.datetime.now().astimezone().isoformat(), "status": "not checked", "main": None, "commits": 0,
              "tags": 0, "seconds": 0, "accepted": 0, "register_numbers": 0, "findings": []}
    write_json(settings["result_file"], result)   # before anything is read: a run cut short leaves no clean result
    reason = "check impossible"
    try:
        check_programs(settings)
        rules, state = rules_and_state(settings)
        with tempfile.TemporaryDirectory(prefix="names-check-") as temporary:
            clone = read_published(settings, temporary, run)
            main = clone.read("rev-parse", "--verify", "refs/heads/main^{commit}").strip()
            tags = clone.read("for-each-ref", "--format=%(refname)", "refs/tags").splitlines()
            report = read_all_refs(rules, settings, clone)
            run.commits = report.commits
            found = number_findings(report.hits, state["numbers"])
            remain, accepted = set_aside(found, state, settings["replay_url"])
            reason = "findings" if remain else why_not_moved(clone, settings, state["base"], main)
    except Stop as stop:
        say("base unchanged: " + str(stop))
        raise
    if reason is None:
        state["base"] = main
    else:
        say("base unchanged: " + reason)
    write_json(settings["state_file"], state)
    result.update(status="findings" if remain else "clean", main=main, commits=report.commits, tags=len(tags), seconds=run.seconds(),
                  accepted=accepted, register_numbers=len(report.registers),
                  findings=[{"kind": hit.kind, "file": hit.file, "line": hit.line, "commit": hit.commit, "number": number}
                            for hit, number in remain])
    write_json(settings["result_file"], result)
    if accepted:
        say("accepted: %d" % accepted)
    return 1 if remain else 0


def accept(folder, arguments):
    wanted = None
    if len(arguments) == 4 and arguments[2] == "--finding" and arguments[3].isdigit():
        wanted, arguments = int(arguments[3]), arguments[:2]
    if len(arguments) != 2 or not FULL_COMMIT.fullmatch(arguments[1]):
        raise refused("arguments: accept <public address> <full commit> [--finding <number>]")
    settings = prepare(folder)
    address, commit = arguments
    if address != settings["replay_url"]:
        raise refused("address: not the one of the replay")
    state = load_state(settings["state_file"])
    try:
        numbers = [finding["number"] for finding in read_json(settings["result_file"])["findings"] if finding["commit"] == commit]
        record = state["numbers"][commit] if numbers else None
    except (OSError, ValueError, KeyError, TypeError):
        raise refused("no finding of this commit in the last replay") from None
    if not numbers:
        raise refused("no finding of this commit in the last replay")
    if wanted is None and len(numbers) > 1:
        raise refused("several findings in this commit: give --finding " + " or ".join(map(str, sorted(numbers))))
    wanted = numbers[0] if wanted is None else wanted
    key = next((key for key, given in record["places"].items() if wanted in given), None)
    if wanted not in numbers or key is None:
        raise refused("no such finding in the last replay")
    record["taken"] = sorted({*record["taken"], wanted})
    kind, place = key.split("|", 1)
    state["accepted"] = [entry for entry in state["accepted"]
                         if (entry["address"], entry["commit"], entry["kind"], entry["place"]) != (address, commit, kind, place)]
    state["accepted"].append({"address": address, "commit": commit, "kind": kind, "place": place,
                              "hits": len(set(record["places"][key]) & set(record["taken"]))})
    write_json(settings["state_file"], state)
    say("accepted: finding %d of %s" % (wanted, commit[:12]))
    return 0


# --- Counts --------------------------------------------------------------------------------------------------------------------------

def count(folder, arguments):
    if arguments:
        raise refused("arguments")
    settings = prepare(folder)
    sources = read_sources(settings)
    state = load_state(settings["state_file"])
    for kind, found, former in compared_counts(state, sources):
        say("%s: recorded before: %s, now: %d" % (kind, "none" if former is None else former, found))
        if found < (former or 0):
            say("warning: the %s got shorter" % kind)
    files = sources.names_by_file
    state["counts"] = {"names": files if len(files) > 1 else sum(files.values())}
    if sources.labels:
        state["counts"]["labels"] = len(sources.labels)
    write_json(settings["state_file"], state)
    return 0


def unsearched(folder, arguments):
    if arguments:
        raise refused("arguments")
    if not sys.stdout.isatty():
        raise refused("the labels are printed on a terminal only")
    settings = prepare(folder)
    for label in Rules(read_sources(settings), settings).not_searched:
        print(label)
    return 0


# --- Laying and the way back ---------------------------------------------------------------------------------------------------------

# What the hook runs: it reads the tool once and runs those bytes only when they are the laid ones. An emptied tool would exit 0.
LAUNCHER = """import hashlib, sys
path = %r
try:
    data = open(path, "rb").read()
except OSError:
    data = None
if data is None or hashlib.sha256(data).hexdigest() != %r:
    sys.exit("check-names: refused: laid file altered: " + path)
sys.argv = [path, "push", *sys.argv[1:]]
exec(compile(data, path, "exec"), {"__name__": "__main__", "__file__": path})
"""

def hooks_folder(program):
    """The hooks folder of the repository of the current folder; refused when writing there would write elsewhere."""
    environment = {name: value for name, value in os.environ.items() if name not in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE")}
    git = Git(program)
    # Not through Git.run, whose own "-c core.hooksPath" would answer: every level of the caller is read.
    configured = subprocess.run([program, "config", "--get", "core.hooksPath"], env=environment, capture_output=True)
    if configured.returncode != 1:
        raise refused("core.hooksPath is set")
    common = git.run("rev-parse", "--path-format=absolute", "--git-common-dir")
    if common.returncode != 0:
        raise refused("the current folder is not in a repository")
    hooks = Path(os.fsdecode(common.stdout.rstrip(b"\n"))) / "hooks"
    if hooks.is_symlink():
        raise refused("the hooks folder is a symbolic link")
    return hooks


def is_own_hook(entry, hooks):
    """Whether the entry, or a link on its way, is the pre-push that "lay" writes: that hook would call itself."""
    step, own = Path(entry), os.path.realpath(hooks).casefold()
    for _ in range(40):   # a loop of links ends the walk
        if step.name.casefold() == HOOK and os.path.realpath(step.parent).casefold() == own:
            return True
        if not step.is_symlink():
            break
        step = step.parent / os.readlink(step)
    return False


def lay_options(arguments):
    options = dict(zip(arguments[1::2], arguments[2::2]))
    if len(arguments) % 2 != 1 or len(options) != len(arguments) // 2 or not {"--commit", "--settings"} <= set(options) \
            or set(options) - {"--commit", "--settings", "--base"}:
        raise refused("arguments: lay <new folder> --commit <full commit> --settings <file> [--base <full commit>]")
    return Path(arguments[0]).resolve(), options


def committed_tool(program, commit):
    """{name: bytes} of the tool as the commit holds it, read in the repository that holds the running file."""
    source = Git(program, folder=HERE)
    if not (FULL_COMMIT.fullmatch(commit) and source.holds(commit)):
        raise refused("commit: a full commit of the repository of this tool is required")
    names = [name for name in source.read("ls-tree", "--name-only", commit).splitlines() if Path(name).match(TOOL_FILES)]
    if TOOL_NAME not in names:
        raise refused("commit: it holds no " + TOOL_NAME)
    files = {}
    for name in names:
        done = source.run("cat-file", "blob", "%s:./%s" % (commit, name))
        if done.returncode != 0:
            raise refused("commit: unreadable file")
        files[name] = done.stdout
    return files


def first_base(settings, base):
    """The content of a new state file, or None when a valid one is there and stays as it is."""
    if os.path.lexists(settings["state_file"]):
        load_state(settings["state_file"])
        if base is not None:
            raise refused("base: the state file has one, only a replay moves it")
        return None
    here = Git(settings["git"])
    if base is None or not (FULL_COMMIT.fullmatch(base) and here.holds(base)):
        raise refused("base: --base with a full commit of this repository is required")
    say("first base: %s, commits set aside: %s" % (base[:12], here.read("rev-list", "--count", base).strip()), sys.stdout)
    return {"base": base, "accepted": [], "numbers": {}}


def lay(arguments):
    folder, options = lay_options(arguments)
    settings_file = Path(options["--settings"])
    settings = read_settings(settings_file)
    check_programs(settings)
    hooks = hooks_folder(settings["git"])
    others = settings["other_hooks"]
    if others != "none" and any(is_own_hook(entry, hooks) for entry in others):
        raise refused("settings: other_hooks names the repository's own pre-push")
    if os.path.lexists(folder):
        raise refused("the folder exists")
    files = committed_tool(settings["git"], options["--commit"])
    files[SETTINGS] = settings_file.read_bytes()
    labels = settings["labels"]
    common = labels["common_words"] if labels != "none" else None
    if common is not None:
        read_source("team extract", common)
    hook = hooks / HOOK
    former, mode = {"kind": "none"}, None
    if hook.is_symlink():
        former = {"kind": "link", "target": os.readlink(hook)}
    elif hook.exists():
        mode = hook.stat().st_mode & 0o777
        former, files[FORMER_HOOK] = {"kind": "file", "mode": mode}, hook.read_bytes()
    files[FORMER] = json.dumps(former).encode("utf-8")
    launcher = LAUNCHER % (str(folder / TOOL_NAME), hashlib.sha256(files[TOOL_NAME]).hexdigest())
    command = shlex.join([settings["python"], "-I", "-B", "-c", launcher])
    files[HOOK] = ('#!/bin/sh\nexec %s "$@"\n' % command).encode("utf-8")
    state = first_base(settings, options.get("--base"))

    folder.mkdir(parents=True)
    try:
        for name, data in files.items():
            (folder / name).write_bytes(data)
        (folder / HOOK).chmod(0o755)
        fingerprinted = [str(folder / name) for name in files] + ([common] if common is not None else [])
        write_json(folder / FINGERPRINTS, {"files": {path: digest(path) for path in fingerprinted}})
        if state is not None:
            write_json(settings["state_file"], state)
        write_atomically(hook, files[HOOK], 0o755)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    say("laid in " + str(folder), sys.stdout)
    return 0


def restore(arguments):
    """Puts the former hook back, whatever the state of the laid tool and settings; only what it kept must be intact."""
    if len(arguments) != 1:
        raise refused("arguments: restore <folder>")
    folder = Path(arguments[0]).resolve()
    program = shutil.which("git")
    if program is None:
        raise refused("missing program: git")
    hook = hooks_folder(program) / HOOK
    try:
        recorded = read_json(folder / FINGERPRINTS)["files"]
        intact = lambda name: recorded[str(folder / name)] == digest(folder / name)
        former = read_json(folder / FORMER) if intact(FORMER) else None
        kept = None
        if former and former["kind"] == "file":
            kept = (folder / FORMER_HOOK).read_bytes() if intact(FORMER_HOOK) else None
            former = former if kept is not None else None
    except (OSError, ValueError, KeyError, TypeError):
        former = None
    if not former:
        raise refused("laid file altered: the former hook kept in " + str(folder))
    if former["kind"] == "file":
        write_atomically(hook, kept, former["mode"])
    elif former["kind"] == "link":
        temporary = hook.with_name(".restore-pre-push")
        temporary.unlink(missing_ok=True)
        temporary.symlink_to(former["target"])
        os.replace(temporary, hook)
    else:
        hook.unlink(missing_ok=True)
    say("former hook restored", sys.stdout)
    return 0


# --- Command line --------------------------------------------------------------------------------------------------------------------

CHECKS = {"push": check_push, "text": check_text, "replay": replay}
AUTHOR = {"count": count, "unsearched": unsearched, "accept": accept}
LAYING = {"lay": lay, "restore": restore}


def interrupt(number, frame):
    raise Interrupted()


def dispatch(command, arguments, run):
    if command in AUTHOR or command in LAYING:
        if "CLAUDECODE" in os.environ:   # before anything is read
            raise refused("the author runs this command, outside a session")
        return LAYING[command](arguments) if command in LAYING else AUTHOR[command](HERE, arguments)
    if command in CHECKS:
        return CHECKS[command](HERE, arguments, run)
    if OBJECT_NAME.fullmatch(command):
        return check_range(HERE, [command, *arguments], run)
    raise refused("arguments")


def main(argv):
    command, arguments = (argv[0], argv[1:]) if argv else ("", [])
    failed = 1 if command == "push" else 2
    run = Run()
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, interrupt)
    try:
        return dispatch(command, arguments, run)
    except Stop as stop:
        say(str(stop))
        return failed if stop.code is None else stop.code
    except Interrupted:
        say("check impossible: interrupted")
        return failed
    except Exception as error:   # the type only: a text could hold a value
        say("check impossible: " + type(error).__name__)
        return failed
    finally:
        if command in CHECKS or OBJECT_NAME.fullmatch(command):
            say("commits read: %d, %s s" % (run.commits, run.seconds()))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
