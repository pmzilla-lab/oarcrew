#!/usr/bin/env python3
"""Push one reviewed branch of this repository to `main` from a session, then move the local `main` forward.

    python3 -I -B <folder>/push_workshop.py <commit>            all checks, then the two effects that are missing
    python3 -I -B <folder>/push_workshop.py --check <commit>    all checks and a push rehearsal, changes nothing
    ... --local-trial <commit>    trials only: remote_url is a bare repository of this machine, no key and no private-repository proof

It runs from a folder laid by push_install.py, never from the tree it pushes: settings.json, the fingerprints of every file it relies on,
the suites, the pre-push hook and the pinned host keys are read there. Nothing has a default: no repository is named in this file.
The suites played are those the selector names, or else those the range touches, with those of the lists of main, the first ones and the
red ones of main; in any doubt, all. The lists, the refusal checks, the database pass and the data protections are read on the reviewed
base, which is then held to the remote main: a push to any other is refused. A change of a protected file or of a data protection, a list
made shorter or a command that leaves the guide needs a passing review whose line holds `reviewer=Argus`. The key of the repository is read
from the Keychain after the suites are over (before them only for a commit that is on no branch or is not committed, to see whether main
holds it already), handed to a private ssh-agent on its standard input for a bounded time, and the agent is stopped on every exit and
before anything else runs: it is loaded for the remote reads and for the push of `main`. No tag, release page nor installed version is made.
Nothing is ever forced, moved or deleted. Codes: 0 the two effects are in place; 94 push refused; 95 condition missing, nothing pushed;
75 another full run holds the place; 96 argument; 97 fingerprint or tool; 98 `main` possibly pushed, to be checked; 99 `main` pushed, the local `main` is missing, call again. Limit: nothing here resists a hostile session running under the same account.
"""
from __future__ import annotations

import base64
import collections
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import posixpath
import pwd
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
FINGERPRINTS = "fingerprints.tsv"
JOURNAL = "journal.tsv"
SETTINGS = "settings.json"
SUITES = "workshop.json"
HOOK = "hooks/pre-push"
KNOWN_HOSTS = "known_hosts"
REQUIRED = ("push_workshop.py", SETTINGS, SUITES, "run_suites.sh", "suite_engine.sh", "workshop_settings.py", "loosened_tests.py",
            "guide_suites.py", HOOK, KNOWN_HOSTS)
PROGRAMS = ("git", "security", "ssh", "ssh_agent", "ssh_add")
NOTES, VERSION_FILE = "docs/versions.md", "VERSION"
REVIEWER = "Argus"
# The files whose change needs a review by Argus, paths from the root; a final "/" takes a whole folder. The setting only adds to it.
PROTECTED = (".claude/", "tools/hooks/", "tools/etapes/", "tools/models/names-check.json",
             *(f"tools/{name}" for name in (
                 "settings_assemble.py", "publish_release.py", "release_install.py", "edition_trial.py", "open_announcement.py",
                 "push_workshop.py", "push_install.py", "workshop_key.py", "loosened_tests.py", "after_push.py", "guide_suites.py",
                 "run_suites.sh", "suite_engine.sh", "test_runs.py", "check_names.py", "install_sheets.py", "simulation_geste.py",
                 "workshop_settings.py", "file_times.py")),
             *(f"tests/{name}/" for name in (
                 "settings_assemble", "publish_release", "release_install", "edition_trial", "open_announcement", "push_workshop",
                 "push_install", "loosened_tests", "after_push", "guide_suites", "run_suites", "suite_engine", "test_runs", "check_names",
                 "names_check", "install_sheets", "step_simulation", "workshop_settings", "file_times")))
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
ENTRY = re.compile(r"## Version ([0-9]+\.[0-9]+\.[0-9]+)(?: \(.*)?\s*")   # a heading of the notes, with or without a date
CLOCK = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
TEXT_SETTINGS = ("remote_url", "anonymous_url", "control_url", "workshop_repository", "reviews_folder", "masked_address",
                 "keychain_service", "suite_path", "copies_folder")
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")
ABBREVIATED_COMMIT = re.compile(r"[0-9a-f]{7,40}")
KEPT_REF = re.compile(r"refs/heads/version-[0-9]+|refs/tags/v[0-9]+\.[0-9]+\.[0-9]+")   # admitted on the remote, if known
TAG_NAME = re.compile(r"(?!refs/)[^\s]+")   # any tag the author declares, without its "refs/tags/"
SHOWN_NAME = re.compile(r"[A-Za-z0-9._/-]{1,100}")   # a name from the remote is printed only in this form
KEY_LIFETIME = 600   # seconds the agent keeps the key, even if this process is killed before stopping it
ACCESS_REFUSALS = ("could not read Username", "Authentication failed")
PUSHED, TO_CHECK = "pushed", "possibly pushed, to be checked"
PUBLISHED, ALREADY, INCOMPLETE = "published", "already published, nothing changed", "published, incomplete"
STARTED, REFUSED_PUSH = "push in progress", "push refused: do not force"
CHECKED = "CHECK OK: nothing was pushed"
CALLED = "after push command called"
TRIAL = "--local-trial"
RED_REF, GREEN_REF = "refs/after-push/last-red", "refs/ticket-life/last-green-pass"
PROJECT = "workshop.json"   # the settings of the project, read on main and on the pushed commit
# Read on main: a branch never removes a protection of real data.
MAIN_ONLY = ("launch_checks", "data_checks", "removed_variables", "launch_check_seconds")
DOTTED = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+")
SKIPPED = re.compile(r"(?m)^run_suites: \d+ tests skipped:")
# A journal outlives the tool that wrote it: the causes written before keep opening the first push.
PUSHED_CAUSES = (PUSHED, PUBLISHED, ALREADY, "second push", TO_CHECK, "poussée", "deuxième poussée", "poussée à vérifier")
CHECKED_CAUSES = (CHECKED, "CONTRÔLE OK : rien n'a été poussé")
SAFE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
PLAIN_FLAG = re.compile(r"-[A-Za-z]|--[a-z]+(?:-[a-z]+)*")   # one letter or one long name, never a value with it


class Stop(Exception):
    def __init__(self, code, cause, *details):
        super().__init__(cause)
        self.code, self.cause, self.details = code, cause, details


class Interrupted(BaseException):
    pass


def short(commit):
    return commit[:7]


def account_home():
    """The home of the system account: the caller's HOME would choose the Keychain and the list of names."""
    return pwd.getpwuid(os.getuid()).pw_dir


@contextlib.contextmanager
def deferred_signals():
    """Hold an interruption until the block is over, so that a started process is never left unrecorded."""
    held = []
    names = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
    previous = {name: signal.signal(name, lambda number, frame: held.append(number)) for name in names}
    try:
        yield
    finally:
        for name, handler in previous.items():
            signal.signal(name, handler)
        if held:
            signal.raise_signal(held[0])


def repository_of(url, schemes):
    """(host, path) of a repository address, or None when it cannot be told apart for sure."""
    scp = re.fullmatch(r"[\w.-]+@([\w.-]+):([^/].*)", url)
    if scp and "ssh" in schemes:
        host, path = scp.groups()
    else:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in schemes or parts.query or parts.fragment or parts.password:
            return None
        if parts.scheme == "https" and parts.username:
            return None
        host, path = parts.hostname, parts.path
    path = path.strip("/").removesuffix(".git")
    return (host.lower(), path) if host and path else None


def check_scan_command(scan, recorded, setting="scan_command"):
    """The program and every script or file it is given are absolute and fingerprinted; anything else is a plain flag.
    Also applied to `free_command`."""
    for index, part in enumerate(scan):
        flag = index > 0 and PLAIN_FLAG.fullmatch(part) is not None
        if not flag and not (os.path.isabs(part) and part in recorded):
            raise Stop(97, "control tool without a fingerprint or relative", f"element {index} of {setting}")


# --- Installed folder --------------------------------------------------------------------------------------------------------------

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def installed_files(folder):
    """Every entry of the installed folder that a fingerprint must cover."""
    found = []
    for root, folders, files in os.walk(folder):
        for name in files + [d for d in folders if os.path.islink(os.path.join(root, d))]:
            relative = os.path.relpath(os.path.join(root, name), folder)
            if relative not in (FINGERPRINTS, JOURNAL):
                found.append(relative)
    return sorted(found)


def check_fingerprints(folder):
    try:
        lines = (folder / FINGERPRINTS).read_text(encoding="utf-8").splitlines()
        recorded = {path: value for value, path in (line.split("\t", 1) for line in lines)}
        for path, value in recorded.items():
            target = folder / path   # an absolute path stays itself
            if target.is_symlink() or digest(target) != value:
                raise Stop(97, "different fingerprint", f"file: {path}")
    except (OSError, ValueError, UnicodeError):
        raise Stop(97, "unreadable fingerprints or missing file") from None
    missing = [name for name in REQUIRED if name not in recorded]
    extra = [name for name in installed_files(folder) if name not in recorded]
    if missing or extra:
        raise Stop(97, "installed folder differs from its fingerprints", *(f"file: {n}" for n in missing + extra))
    return recorded


def bare_repository(git, path):
    """Whether `path` is the absolute path of a bare repository of this machine, and nothing else."""
    if not (os.path.isabs(path) and os.path.isdir(path)):
        return False
    done = subprocess.run([git, "-C", path, "rev-parse", "--is-bare-repository", "--absolute-git-dir"], stdin=subprocess.DEVNULL,
                          env={"PATH": SAFE_PATH, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull},
                          capture_output=True, encoding="utf-8", errors="replace")
    said = done.stdout.splitlines()
    return done.returncode == 0 and len(said) == 2 and said[0] == "true" and os.path.realpath(said[1]) == os.path.realpath(path)


def read_settings(folder, recorded, trial=False):
    try:
        settings = json.loads((folder / SETTINGS).read_text(encoding="utf-8"))
        texts = [settings[name] for name in TEXT_SETTINGS] + [settings["programs"][name] for name in PROGRAMS]
        ok = all(isinstance(value, str) and value for value in texts)
        ok = ok and isinstance(settings["suites_time_limit"], int) and settings["suites_time_limit"] > 0
        ok = ok and isinstance(settings["refused_commits"], list) and isinstance(settings["scan_environment"], dict)
        scan = settings["scan_command"]
        ok = ok and isinstance(scan, list) and bool(scan) and all(isinstance(part, str) for part in scan)
        free = settings.get("free_command")
        ok = ok and (free is None or (isinstance(free, list) and bool(free) and all(isinstance(part, str) for part in free)))
        for name in ("required_files", "protected_files"):
            listed = settings.get(name, [])
            ok = ok and isinstance(listed, list) and all(isinstance(part, str) and part for part in listed)
        for name in ("required_suites", "selector", "guide_section"):
            value = settings.get(name)
            ok = ok and (value is None or (isinstance(value, str) and bool(value.strip())))
        floor = settings.get("floor")
        ok = ok and (floor is None or all(isinstance(floor[key], str) and floor[key] for key in ("list", "tool")))
        after = settings.get("after_push_command")
        ok = ok and (after is None or (isinstance(after, list) and bool(after) and all(isinstance(part, str) for part in after)
                                       and os.path.isabs(after[0])))
        limit = settings.get("command_time_limit", 1)
        ok = ok and isinstance(limit, int) and limit > 0
        hours = settings.get("quiet_hours")
        ok = ok and (hours is None or all(CLOCK.fullmatch(hours[key]) for key in ("from", "to")))
    except (OSError, ValueError, KeyError, TypeError):
        ok = False
    if not ok:
        raise Stop(97, "unreadable or incomplete settings")
    check_scan_command(scan, recorded)
    if free is not None:
        check_scan_command(free, recorded, "free_command")
    for entry in settings["refused_commits"]:
        words = entry.split() if isinstance(entry, str) else []
        if not (words and FULL_COMMIT.fullmatch(words[-1])):
            raise Stop(97, "settings: a refused commit does not end with a full identifier")
    tags = settings.get("admitted_tags", {})   # absent: no tag is admitted
    if not (isinstance(tags, dict) and all(TAG_NAME.fullmatch(name) and isinstance(value, str) and FULL_COMMIT.fullmatch(value)
                                           for name, value in tags.items())):
        raise Stop(97, "settings: an admitted tag is badly written (tag name without refs/tags/ and full identifier)")
    for name in PROGRAMS:
        program = settings["programs"][name]
        if not (os.path.isabs(program) and os.access(program, os.X_OK)):
            raise Stop(97, "missing tool", f"tool: {name}")
    private = repository_of(settings["remote_url"], ("ssh",))
    if trial:
        if private is not None:
            raise Stop(96, f"argument refused: {TRIAL} is not for an SSH remote")
        if not bare_repository(settings["programs"]["git"], settings["remote_url"]):
            raise Stop(97, f"settings: {TRIAL} takes the absolute path of a bare repository of this machine")
    elif private is None or repository_of(settings["anonymous_url"], ("https",)) != private:
        raise Stop(97, "settings: the anonymous address does not name the pushed repository")
    return settings


# --- Journal -----------------------------------------------------------------------------------------------------------------------

def record(folder, commit, code, cause):
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    try:
        # Never creates the journal: a missing one must stay visible, it says that the trial was made.
        handle = os.open(folder / JOURNAL, os.O_WRONLY | os.O_APPEND)
        try:
            os.write(handle, f"{stamp}\t{commit}\t{code}\t{cause}\n".encode("utf-8"))
        finally:
            os.close(handle)
    except OSError:
        print("push_workshop: journal not written", file=sys.stderr)
        return False
    return True


def check_journal(folder):
    try:
        lines = (folder / JOURNAL).read_text(encoding="utf-8").splitlines()
        if any(len(line.split("\t")) != 4 for line in lines):
            raise ValueError
    except (OSError, ValueError, UnicodeError):
        raise Stop(95, "unreadable journal") from None


def journal_says(folder, commit, causes):
    rows = [line.split("\t") for line in (folder / JOURNAL).read_text(encoding="utf-8").splitlines()]
    return any(len(row) == 4 and row[1] == commit and row[3] in causes for row in rows)


def pushed_already(folder, commit):
    """An earlier call pushed this commit: nothing of main is left to repair by calling again."""
    return journal_says(folder, commit, (PUSHED, PUBLISHED, ALREADY))


def dry_run_logged(folder):
    """A successful --check, or an earlier push, opens the first push."""
    rows = [line.split("\t") for line in (folder / JOURNAL).read_text(encoding="utf-8").splitlines()]
    return any(len(row) == 4 and row[3] in (*CHECKED_CAUSES, *PUSHED_CAUSES) for row in rows)


@contextlib.contextmanager
def only_call(folder):
    """One call at a time, from the reading of the journal to its last line: a lock on the journal itself."""
    try:
        handle = os.open(folder / JOURNAL, os.O_RDONLY)
    except OSError:
        raise Stop(95, "unreadable journal") from None
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Stop(95, "another call is in progress") from None
        yield
    finally:
        os.close(handle)


# --- Reviews -----------------------------------------------------------------------------------------------------------------------

def read_reviews(folder):
    """[(commit, base, passed, reviewer)] of every review header of the folder, in file name order.

    One form passes: full `sha` and `base`, `verdict=passe`, `bloquants=0`. Any other header that names a commit, even shortened or as
    `sommet`, counts as not passed.
    """
    reviews = []
    try:
        for path in sorted(Path(folder).iterdir()):
            if path.suffix != ".md" or not path.is_file():
                continue
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip().strip("`")
                if not line.startswith("revue :"):
                    continue
                fields = dict(part.strip().split("=", 1) for part in line.split(";") if "=" in part)
                for key in ("sha", "sommet"):
                    named = fields.get(key, "")
                    if not ABBREVIATED_COMMIT.fullmatch(named):
                        continue
                    base = fields.get("base", "")
                    passed = (key == "sha" and bool(FULL_COMMIT.fullmatch(named) and FULL_COMMIT.fullmatch(base))
                              and fields.get("verdict") == "passe" and fields.get("bloquants") == "0")
                    reviews.append((named, base, passed, fields.get("reviewer")))
    except OSError:
        raise Stop(95, "review missing or not valid: unreadable review folder") from None
    return reviews


def check_review(reviews, commit, base=None):
    named = [review for review in reviews if commit.startswith(review[0])]
    if not named:
        details = [f"the last review names {short(reviews[-1][0])}, the commit is {short(commit)}"] if reviews else []
        raise Stop(95, "review missing or not valid", *details)
    if not all(passed for _, _, passed, _ in named):
        raise Stop(95, "review missing or not valid", f"a review of {short(commit)} does not pass")
    if base is not None and any(reviewed != base for _, reviewed, _, _ in named):
        raise Stop(95, "review missing or not valid", f"the reviewed base is not the remote main {short(base)}")


# --- What the commit says ----------------------------------------------------------------------------------------------------------

def newest_version(text):
    """The number of the first version heading of the notes, written newest first; None without one, "" when it cannot be read."""
    first = next((line for line in text.splitlines() if line.startswith("## Version ")), None)
    if first is None:
        return None
    entry = ENTRY.fullmatch(first)
    return entry[1] if entry else ""


def is_protected(path, listed):
    return any(path == entry.rstrip("/") or path.startswith(entry.rstrip("/") + "/") for entry in listed)


def weakened(before, after):
    """The names of the "push" section that a commit removes or changes: a refusal check, the database pass or one of its suites.
    What is only added is not named."""
    checks = after.get("refusal_checks") or {}
    found = [f"refusal_checks.{name}" for name, check in (before.get("refusal_checks") or {}).items() if checks.get(name) != check]
    old, new = before.get("database_pass"), after.get("database_pass")
    if old:
        if not new or {**old, "suites": None} != {**new, "suites": None} or set(old.get("suites", [])) - set(new.get("suites", [])):
            found.append("database_pass")
    return found


def named_paths(command):
    """The words of a command that may name a file or a folder of the tree: split on spaces, quotes and shell punctuation, and a
    module name, dotted or behind -m, read as its folder and its file."""
    words = [word for word in re.split(r"""[\s'"`;&|()<>{}=$]+""", command) if word]
    modules = [word for word in words if DOTTED.fullmatch(word)]
    modules += [word[2:] or following for word, following in zip(words, [*words[1:], ""]) if word.startswith("-m")]
    paths = {posixpath.normpath(word) for word in words}
    for module in modules:
        path = module.replace(".", "/")
        paths |= {path, path + ".py"}
    return paths


def in_quiet_hours(hours, now):
    start, end = hours["from"], hours["to"]
    return start <= now < end if start <= end else now >= start or now < end


# --- Processes ---------------------------------------------------------------------------------------------------------------------

def parsed(text, what):
    """The object a settings file holds; refused when it cannot be read."""
    try:
        content = json.loads(text)
        if not isinstance(content, dict) or not all(isinstance(content.get(key, {}), dict) for key in ("launcher", "push")):
            raise ValueError
    except (ValueError, RecursionError):
        raise Stop(95, f"{what} is unreadable") from None
    return content


def bounded(command, cwd, environment, limit, keep=False):
    """(code, None past the time limit; standard output; errors) of a command of the project, in a process group of its own.

    `keep` leaves what a command that ended has started: a database that its start command leaves running.
    """
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as errors:
        child = subprocess.Popen(command, cwd=cwd, env=environment, stdin=subprocess.DEVNULL, stdout=out, stderr=errors,
                                 start_new_session=True)
        code = None
        try:
            code = child.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            pass
        finally:
            if code is None or not keep:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(child.pid, signal.SIGKILL)
            child.wait()
        texts = []
        for sink in (out, errors):
            sink.seek(0)
            texts.append(sink.read().decode("utf-8", "replace"))
    return code, texts[0], texts[1]


class Run:
    def __init__(self, folder, settings, work, trial=False):
        self.folder, self.settings, self.trial = folder, settings, trial
        self.branch = "main"
        self.limit = settings.get("command_time_limit", settings["suites_time_limit"])
        self.agent = None
        self.pushing = False
        self.published = False
        self.done, self.missing = [], ""
        self.private = None
        self.known_hosts = folder / KNOWN_HOSTS
        self.use(work)

    def use(self, work):
        self.work = work
        home = work / "home"
        home.mkdir()
        self.environment = {"PATH": SAFE_PATH, "HOME": str(home), "TMPDIR": str(work), "LANG": "en_US.UTF-8",
                            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0",
                            "GIT_NO_REPLACE_OBJECTS": "1"}

    def seal(self):
        """A new folder that the suites were never given, for everything that touches the key or the push."""
        self.private = Path(tempfile.mkdtemp(prefix="p-")).resolve()
        self.use(self.private)

    def discard(self):
        if self.private is not None:
            shutil.rmtree(self.private, ignore_errors=True)

    def git(self, repository, *args, environment=None, settings=(), text=None):
        command = [self.settings["programs"]["git"], "-c", "credential.helper=", "-c", f"core.hooksPath={os.devnull}"]
        for setting in settings:
            command += ["-c", setting]
        source = {"stdin": subprocess.DEVNULL} if text is None else {"input": text}
        return subprocess.run([*command, "-C", str(repository), *args], env=environment or self.environment,
                              capture_output=True, encoding="utf-8", errors="replace", **source)

    def must(self, repository, *args, cause="cannot read with Git", **options):
        done = self.git(repository, *args, **options)
        if done.returncode != 0:
            raise Stop(95, cause)
        return done.stdout.strip()

    def committed(self, copy, commit, path):
        """The text of a file of the commit, None when the commit does not hold it."""
        done = self.git(copy, "show", f"{commit}:{path}")
        return done.stdout if done.returncode == 0 else None

    def fresh_copy(self, name, commit):
        copy = self.work / name
        copy.mkdir()
        self.must(copy, "init", "--quiet", "--template=")
        self.must(copy, "fetch", "--quiet", "--no-tags", self.settings["workshop_repository"], commit,
                  cause="commit not found in the workshop repository")
        return copy

    def changed_paths(self, copy, base, commit):
        """Every path a commit of the range adds, changes or deletes, a renamed file under both names."""
        listed = self.must(copy, "log", "--no-renames", "--name-only", "--format=", "-z", f"{base}..{commit}")
        return sorted({name.lstrip("\n") for name in listed.split("\0")} - {""})

    # --- The forms a push takes ---

    def check_forms(self, commit):
        """The commit is on a local branch other than main, whose worktree has no uncommitted tracked file; unless main holds it."""
        repository = self.settings["workshop_repository"]
        if self.git(repository, "cat-file", "-e", f"{commit}^{{commit}}").returncode != 0:
            return   # refused when its copy is made
        rows = [row.split(" ", 1) for row in self.must(repository, "for-each-ref", "--contains", commit,
                                                       "--format=%(objectname) %(refname)", "refs/heads").splitlines()]
        rows = [(tip, name) for tip, name in rows if name != "refs/heads/main"]
        names = [name for tip, name in rows if tip == commit] or [name for _, name in rows]
        problem = None if names else "the commit is on no local branch other than main"
        if names:
            self.branch = names[0].removeprefix("refs/heads/")
        worktree = ""
        for line in self.must(repository, "worktree", "list", "--porcelain").splitlines():
            key, _, value = line.partition(" ")
            if key == "worktree":
                worktree = value
            elif key == "branch" and value in names and os.path.isdir(worktree):
                if self.must(worktree, "status", "--porcelain", "--untracked-files=no",
                             environment={**self.environment, "GIT_OPTIONAL_LOCKS": "0"}):
                    problem = "the worktree of the branch has a modified or staged tracked file"
        if problem and self.remote_now() != commit:
            raise Stop(95, problem)

    def remote_now(self):
        self.load_key()
        try:
            return self.remote_refs(self.work).get("refs/heads/main")
        finally:
            self.unload_key()

    # --- Which suites ---

    def touched_suites(self, copy, base, commit, suites, every_push=frozenset()):
        """The suites that cover a changed file: in their folder, or its path or bare name held by a file of it. The suites of
        `every_push` run anyway and cover by their folder only: what their files hold says nothing. All suites when a changed file
        is covered by none, when none is picked or when the range cannot be read."""
        try:
            changed = self.changed_paths(copy, base, commit)
        except Stop:
            return suites
        folders = {suite["name"]: suite["folder"].rstrip("/") + "/" for suite in suites if suite.get("folder")}
        picked = set()
        for path in changed:
            # The bare name as a whole file name: "test_db.py" does not hold "db.py". A held path ends with it.
            name = re.sub(r"[.^$*+?()\[\]{}|\\]", r"\\\g<0>", path.rsplit("/", 1)[-1])
            whole = rf"(^|[^[:alnum:]_.-]){name}($|[^[:alnum:]_.-]|\.($|[^[:alnum:]_-]))"
            done = self.git(copy, "grep", "-l", "-z", "-E", "-e", whole, commit, "--", *folders.values())
            if done.returncode not in (0, 1):
                return suites
            holding = [path] + [found.split(":", 1)[1] for found in done.stdout.split("\0") if ":" in found]
            covering = {name for name, folder in folders.items()
                        if any(file.startswith(folder) for file in ([path] if name in every_push else holding))}
            if not covering:
                return suites
            picked |= covering
        picked |= {suite["name"] for suite in suites if not suite.get("folder")}
        return [suite for suite in suites if suite["name"] in picked] or suites

    def project_settings(self, copy, base, commit):
        """(what the launcher gets, the settings of main): the suites of the pushed commit over the laid ones, the protections of main."""
        try:
            laid = parsed((self.folder / SUITES).read_text(encoding="utf-8"), SUITES)
        except (Stop, OSError, UnicodeError):
            laid = None
        texts = {side: self.committed(copy, side, PROJECT) for side in (base, commit)}
        main = laid if texts[base] is None else parsed(texts[base], f"{PROJECT} of main")
        own = None if texts[commit] is None else parsed(texts[commit], f"{PROJECT} of the commit")
        if main is None or (laid is None and own is None):
            raise Stop(95, f"{PROJECT}: neither the repository nor the laid copy can be read")
        content = dict(laid if laid is not None else own)
        launcher = dict(content.get("launcher", {}))
        ours = (own or {}).get("launcher", {})
        launcher["suites"] = list({suite["name"]: suite for source in (launcher, ours) for suite in source.get("suites", [])}.values())
        needs = {**launcher.get("needs", {}), **ours.get("needs", {})}
        if needs:
            launcher["needs"] = needs
        if "first_suites" in ours:
            launcher["first_suites"] = ours["first_suites"]
        for key in MAIN_ONLY:
            launcher.pop(key, None)
            if key in main.get("launcher", {}):
                launcher[key] = main["launcher"][key]
        content["launcher"] = launcher
        section = self.settings.get("guide_section")
        if section:
            import guide_suites
            try:
                launcher["suites"] = guide_suites.guide_suites(self.committed(copy, commit, guide_suites.GUIDE) or "",
                                                               launcher["suites"], f"## {section}")
            except guide_suites.GuideError as error:
                raise Stop(95, str(error)) from None
        return content, main

    def list_of(self, copy, side, path):
        """The names of a list of the project, one per line; None when it is absent, empty or unreadable."""
        import workshop_settings
        names = [line.strip() for line in (self.committed(copy, side, path) or "").splitlines() if line.strip()]
        return names if names and all(workshop_settings.SUITE_NAME.fullmatch(name) for name in names) else None

    def main_list(self, copy, base, path, declared):
        names = self.list_of(copy, base, path)
        if names is None:
            raise Stop(95, f"list of main absent, empty or unreadable: {path}")
        missing = sorted(set(names) - declared)
        if missing:
            raise Stop(95, f"suite listed on main and not declared: {', '.join(missing)}", f"list: {path}")
        return names

    def floor_suites(self, copy, base, listed, environment):
        """What the floor tool of main names in its list; the whole list when that cannot be computed."""
        source = self.committed(copy, base, self.settings["floor"]["tool"])
        if source is not None:
            tool = self.work / "floor.py"
            tool.write_text(source, encoding="utf-8")
            code, said, _ = bounded([sys.executable, "-I", "-B", str(tool)], copy, environment, self.limit)
            names = said.split()
            if code == 0 and names and set(names) <= set(listed):
                return names
        print("push_workshop: floor not computable, the whole floor list runs")
        return listed

    def selected_by_selector(self, copy, environment, declared):
        code, said, _ = bounded(["/bin/sh", "-c", self.settings["selector"]], copy, environment, self.limit)
        names = [line.strip() for line in said.splitlines() if line.strip()]
        if code is None:
            why = "time limit exceeded"
        elif code not in (0, 3):
            why = f"code {code}"
        elif not names:
            why = "no name"
        elif not set(names) <= declared:
            why = "a name that is not declared"
        else:
            return set(names)
        print(f"push_workshop: selector not trusted ({why}): every suite runs")
        return set(declared)

    def main_red(self):
        """None while main is not red; else the names of its red suites, empty when they are not known.

        A check records the trigger "check" or "night". On the commit of the red reference, which only a check writes, the "push"
        of `after_push.py done` is read too; elsewhere a run of a push is not a check."""
        import workshop_settings
        repository = Path(self.settings["workshop_repository"])
        red, green = (self.git(repository, "rev-parse", "--quiet", "--verify", f"{ref}^{{commit}}").stdout.strip()
                      for ref in (RED_REF, GREEN_REF))
        try:
            set_up = (repository / PROJECT).exists() and "suites_command" in workshop_settings.keys(repository, "ticket_life")
        except workshop_settings.SettingsError:
            set_up = True
        if set_up and not (red or green):
            raise Stop(95, "no readable verdict of the check of main: run after_push.py check")
        behind = bool(red) and not (green and self.git(repository, "merge-base", "--is-ancestor", red, green).returncode == 0)
        checks = ('SELECT id, result FROM "pass" WHERE project = ? AND commit_id = ? AND kind = \'full\' AND '
                  '("trigger" IN (\'check\', \'night\') AND result IN (\'green\', \'red\') OR "trigger" = \'push\' AND result = \'red\' AND ?) '
                  "ORDER BY rowid DESC LIMIT 1")
        try:
            import test_runs
            records, project = workshop_settings.record_place(repository)

            def newest(commit, referred=False):
                if not commit or records == "none":
                    return []
                return test_runs.read_record(Path(records), checks, (project, commit, referred))

            found = newest(green)
            if not (found and found[0][1] == "red"):
                if not behind:
                    return None
                found = newest(red, referred=True)
            if not found:
                return set()
            runs = dict(test_runs.read_record(Path(records), "SELECT suite, result FROM suite_run WHERE pass_id = ? ORDER BY id",
                                              (found[0][0],)))
            return {suite for suite, result in runs.items() if result not in ("green", "not-proven")}
        except (OSError, sqlite3.Error, workshop_settings.SettingsError):
            return set() if behind or set_up else None

    def selection(self, copy, base, commit, content, environment, red):
        """The names of the suites this push runs."""
        suites = content["launcher"]["suites"]
        declared = {suite["name"] for suite in suites}
        always = set(content["launcher"].get("first_suites", []))
        if self.settings.get("required_suites"):
            required = set(self.main_list(copy, base, self.settings["required_suites"], declared))
            # A second command of a required folder bears another name (names_check-2): it is required with it.
            folders = {suite["folder"].rstrip("/") for suite in suites if suite["name"] in required}
            always |= {suite["name"] for suite in suites if suite["name"] in required or suite["folder"].rstrip("/") in folders}
        if self.settings.get("floor"):
            listed = self.main_list(copy, base, self.settings["floor"]["list"], declared)
            always |= set(self.floor_suites(copy, base, listed, environment))
        if self.settings.get("selector"):
            picked = self.selected_by_selector(copy, environment, declared)
        else:
            picked = {suite["name"] for suite in self.touched_suites(copy, base, commit, suites, always)}
        picked |= always
        if red is not None:
            if not red:
                print("push_workshop: the red suites of main are not known: every suite runs")
                return declared
            if red - declared:
                raise Stop(95, "main is red", f"main is red, and these suites are not declared: {', '.join(sorted(red - declared))}")
            picked |= red
        return picked

    # --- The refusals of the project, as on main ---

    def play_refusals(self, copy, base, checks, environment):
        for number, (name, entry) in enumerate(checks.items()):
            folder = self.work / f"refusal-{number}"
            folder.mkdir()
            for path in entry["files"]:
                done = subprocess.run([self.settings["programs"]["git"], "-C", str(copy), "cat-file", "blob", f"{base}:{path}"],
                                      env=self.environment, stdin=subprocess.DEVNULL, capture_output=True)
                if os.path.isabs(path) or ".." in path.split("/") or done.returncode != 0:
                    raise Stop(95, f"refusal of the project that cannot be played: {name}", f"file of main not read: {path}")
                target = folder / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(done.stdout)
            code, said, errors = bounded(["/bin/sh", "-c", entry["command"]], folder, {**environment, "PUSH_COPY": str(copy)},
                                         self.limit)
            if code == 0:
                continue
            details = (said + errors).strip().splitlines()[-10:]
            if code is not None and code == entry.get("returns_to_user"):
                raise Stop(95, f"refused by the project: {name}: a gesture of the user", *details)
            raise Stop(95, f"refused by the project: {name}", *details)

    # --- Suites, on their own copy ---

    def run_suites(self, commit, base, published):
        copy = self.fresh_copy("suites", commit)
        self.must(copy, "checkout", "--quiet", "--detach", commit)
        if self.git(copy, "cat-file", "-e", f"{base}^{{commit}}").returncode != 0:
            self.must(copy, "fetch", "--quiet", "--no-tags", self.settings["workshop_repository"], base,
                      cause="review missing or not valid: the reviewed base is not a commit of the workshop repository")
        self.must(copy, "update-ref", "refs/push/base", base)
        target = copy / SUITES
        if target.is_symlink():
            target.unlink()
        sys.path.insert(0, str(self.folder))   # its modules are imported late: their fingerprints are checked first
        content, main = self.project_settings(copy, base, commit)
        lock = content["launcher"].get("heavy_lock")
        if isinstance(lock, str) and lock.startswith("~/"):   # the launcher gets a throwaway HOME
            content["launcher"]["heavy_lock"] = os.path.join(account_home(), lock[2:])
        home = self.work / "suites-home"
        home.mkdir()
        environment = {"PATH": self.settings["suite_path"], "HOME": str(home), "TMPDIR": str(self.work), "LANG": "en_US.UTF-8",
                       "PUSH_WORKSHOP_RUN": uuid.uuid4().hex, "PUSH_BASE": base}
        red = None if published else self.main_red()
        # Before the selector, a script of the project that may write in the copy.
        self.play_refusals(copy, base, main.get("push", {}).get("refusal_checks", {}), environment)
        picked = self.selection(copy, base, commit, content, environment, red)
        database = main.get("push", {}).get("database_pass")
        own = self.committed(copy, commit, PROJECT)
        if database and own is not None:   # its commands are those of main, its suites those of both
            more = parsed(own, f"{PROJECT} of the commit").get("push", {}).get("database_pass") or {}
            database = {**database, "suites": [*database["suites"], *more.get("suites", [])]}
        target.write_text(json.dumps(content), encoding="utf-8")
        names = [suite["name"] for suite in content["launcher"]["suites"]]
        played = [name for name in names if name in picked] or names
        self.declared, self.played = set(names), set(played)
        try:
            self.launch_all(copy, content, database, names, played, environment)
        except Stop as stop:
            if not red or stop.code != 95:
                raise
            raise Stop(95, "main is red", f"main is red, these suites must be green in this push: {', '.join(sorted(red))}",
                       stop.cause, *stop.details) from None

    def launch_all(self, copy, content, database, names, picked, environment):
        stored = [name for name in picked if database and name in database["suites"]]
        if not stored:
            self.launch(copy, environment, [] if picked == names else picked)
            return
        # The launcher takes the place for a run of every suite only: here the command holds it over both launches.
        with self.place(content):
            others = [name for name in picked if name not in stored]
            if others:
                self.launch(copy, environment, others)
            try:
                code, said, errors = bounded(["/bin/sh", "-c", database["start"]], copy, environment, self.limit, keep=True)
                if code != 0:
                    raise Stop(95, "throwaway database not started", *(said + errors).strip().splitlines()[-10:])
                self.launch(copy, environment, ["--database", *stored])
            finally:
                if bounded(["/bin/sh", "-c", database["stop"]], copy, environment, self.limit)[0] != 0:
                    print("push_workshop: warning: the throwaway database may still be running")

    @contextlib.contextmanager
    def place(self, content):
        """One of the places of full runs, taken without waiting."""
        lock = content["launcher"].get("heavy_lock")
        if lock is None:
            yield
            return
        folder = Path(lock)   # "~/" was resolved for the launcher and for this place alike
        handle = None
        try:
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            for number in range(1, content.get("rhythm", {}).get("heavy_computations", 1) + 1):
                handle = os.open(folder / f"place.{number}", os.O_RDWR | os.O_CREAT, 0o600)
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    os.close(handle)
                    handle = None
        except OSError:
            raise Stop(95, "the place of full runs cannot be checked") from None
        if handle is None:
            raise Stop(75, "another run is going on, no suite was started")
        try:
            os.ftruncate(handle, 0)
            os.pwrite(handle, f"trigger push, branch {self.branch}\n".encode("utf-8"), 0)
            yield
        finally:
            os.close(handle)

    def launch(self, copy, environment, arguments):
        """One call of the launcher; without a name, every suite, and the launcher then takes the place itself."""
        environment = {**environment, "RUN_SUITES_TRIGGER": "push", "RUN_SUITES_BRANCH": self.branch}
        output = self.work / "suites.txt"
        with open(output, "wb") as sink:
            child = subprocess.Popen(["/bin/bash", str(self.folder / "run_suites.sh"), *arguments], cwd=copy, env=environment,
                                     stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                code = child.wait(timeout=self.settings["suites_time_limit"])
            except subprocess.TimeoutExpired:
                code = None
            finally:
                stop_session(child.pid, str(copy))
                child.wait()
        said = output.read_text(encoding="utf-8", errors="replace")
        print(said, end="", flush=True)
        if code is None:
            raise Stop(95, "suites: time limit exceeded")
        if code == 75:
            raise Stop(75, "another run is going on, no suite was started")
        if code == 2:
            raise Stop(95, "suites incomplete: not everything was proven", "the lines above name it")
        if code != 0:
            raise Stop(95, "suite red or without a result", "the lines above name it")
        if "--database" in arguments and SKIPPED.search(said):
            raise Stop(95, "a database test was skipped", "the lines above name it")

    # Key: Keychain to ssh-agent, by standard input only.
    def load_key(self):
        if self.trial:
            return
        self.unload_key()   # one agent at a time: a second load would leave the first one running
        refused = Stop(95, "access missing or withdrawn")
        read = subprocess.run([self.settings["programs"]["security"], "find-generic-password",
                               "-s", self.settings["keychain_service"], "-w"],
                              env={"PATH": SAFE_PATH, "HOME": account_home()},
                              stdin=subprocess.DEVNULL, capture_output=True)
        try:
            key = base64.b64decode(read.stdout.strip(), validate=True)
        except ValueError:
            raise refused from None
        if read.returncode != 0 or not key.startswith(b"-----BEGIN"):
            raise refused
        socket = self.work / "agent"
        socket.unlink(missing_ok=True)
        lifetime = ["-t", str(KEY_LIFETIME)]
        with deferred_signals():
            self.agent = subprocess.Popen([self.settings["programs"]["ssh_agent"], *lifetime, "-D", "-a", str(socket)],
                                          env=self.environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL)
        for _ in range(200):
            if os.path.exists(socket) or self.agent.poll() is not None:
                break
            time.sleep(0.05)
        if self.agent.poll() is not None or not os.path.exists(socket):
            raise Stop(95, "key agent not started")
        added = subprocess.run([self.settings["programs"]["ssh_add"], *lifetime, "-"], input=key, capture_output=True,
                               env={**self.environment, "SSH_AUTH_SOCK": str(socket)})
        if added.returncode != 0:
            raise refused

    def unload_key(self):
        if self.agent is not None:
            self.agent.kill()
            self.agent.wait()
            self.agent = None
            (self.work / "agent").unlink(missing_ok=True)

    def network_environment(self):
        if self.trial:
            return self.environment
        ssh = [self.settings["programs"]["ssh"], "-F", os.devnull, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
               *(["-o", f"UserKnownHostsFile='{self.known_hosts}'", "-o", "GlobalKnownHostsFile=/dev/null"] if self.known_hosts else []),
               "-o", "UpdateHostKeys=no", "-o", "IdentityFile=none", "-o", f"IdentityAgent='{self.work / 'agent'}'",
               "-o", "PreferredAuthentications=publickey"]
        return {**self.environment, "GIT_SSH_COMMAND": " ".join(f'"{part}"' for part in ssh)}

    def remote_refs(self, repository):
        done = self.git(repository, "ls-remote", self.settings["remote_url"], environment=self.network_environment())
        if done.returncode != 0:
            if "Host key verification failed" in done.stderr:
                raise Stop(95, "unknown host key: refused")
            if "Permission denied" in done.stderr or "Repository not found" in done.stderr:
                raise Stop(95, "access missing or withdrawn")
            raise Stop(95, "unreadable remote repository")
        return {name: value for value, name in (line.split("\t", 1) for line in done.stdout.splitlines() if "\t" in line)}

    def check_private(self):
        anonymous = self.git(self.work, "ls-remote", self.settings["anonymous_url"])
        if anonymous.returncode == 0:
            raise Stop(95, "the remote repository is public")
        if not any(refusal in anonymous.stderr for refusal in ACCESS_REFUSALS):
            raise Stop(95, "private repository not proved: the anonymous read fails without an access refusal")
        if self.git(self.work, "ls-remote", self.settings["control_url"]).returncode != 0:
            raise Stop(95, "private repository not proved: the control read fails too")

    def check_range(self, copy, base, commit, reviews):
        if self.git(copy, "merge-base", "--is-ancestor", base, commit).returncode != 0:
            raise Stop(95, "do not force: the remote main is not an ancestor of the commit",
                       f"remote {short(base)}, commit {short(commit)}")
        rows = self.must(copy, "log", "--format=%H%x09%P%x09%ae%x09%ce", f"{base}..{commit}").splitlines()
        refused = {entry.split()[-1] for entry in self.settings["refused_commits"] if entry.strip()}
        failed = tuple(reviewed for reviewed, _, passed, _ in reviews if not passed)
        history = set(self.must(copy, "rev-list", commit).split())
        if refused & history:
            raise Stop(95, "refused commit in the history", *(f"commit {short(c)}" for c in sorted(refused & history)))
        for sha, parents, author, committer in (row.split("\t") for row in rows):
            if len(parents.split()) != 1:
                raise Stop(95, "merge commit in the range", f"commit {short(sha)}")
            if {author, committer} != {self.settings["masked_address"]}:
                raise Stop(95, "unmasked address in the range", f"commit {short(sha)}")
            if sha.startswith(failed):
                raise Stop(95, "version whose review did not pass", f"commit {short(sha)}")

    def scan(self, copy, base, commit):
        """Names, secrets and personal identifiers, commit by commit, by the installed control tool; closed on any doubt."""
        self.must(copy, "update-ref", "refs/remotes/origin/main", base)
        environment = {"PATH": SAFE_PATH, "LANG": "en_US.UTF-8", "TMPDIR": str(self.work),
                       **self.settings["scan_environment"], "HOME": account_home()}
        done = subprocess.run([*self.settings["scan_command"], commit, "--repo", str(copy), "--json"], env=environment,
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace")
        try:
            report = json.loads(done.stdout)
            findings = [(f["kind"], f["file"], f["commit"]) for f in report.get("findings", [])]
            unread = report["not_examined"]["files"] if done.returncode in (0, 1) else []
            blind = bool(report["warnings"]) or any(report["not_examined"][k] for k in ("binary", "size"))
            complete = report["tip"] == commit and report["base"]["sha"] == base
        except (ValueError, KeyError, TypeError):
            raise Stop(95, "check impossible: search for names and secrets") from None
        if findings:
            raise Stop(95, "name, secret or identifier in the range",
                       *(f"{kind}: {describe(name)}, commit {short(sha or '')}" for kind, name, sha in findings))
        if done.returncode != 0 or blind or not complete:
            raise Stop(95, "check impossible: search for names and secrets",
                       *(f"not read: {describe(entry['file'])}" for entry in unread))

    def save_copy(self, copy, base):
        """A bundle of the remote main as it is now, verified by reading it back; no earlier copy is overwritten."""
        refused = Stop(95, "copy before push impossible")
        folder = Path(self.settings["copies_folder"])
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        target = folder / f"{stamp}-{short(base)}-{uuid.uuid4().hex[:6]}.bundle"
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise refused from None
        check = self.work / "check.git"
        self.must(copy, "update-ref", "refs/heads/main", base, cause=refused.cause)
        self.must(copy, "bundle", "create", str(target), "refs/heads/main", cause=refused.cause)
        self.must(self.work, "clone", "--quiet", "--bare", "--template=", str(target), str(check), cause=refused.cause)
        self.must(check, "fsck", cause=refused.cause)
        if self.must(check, "rev-parse", "refs/heads/main", cause=refused.cause) != base:
            raise refused
        print(f"copy before push: {target.name}")

    def known_refs(self):
        """Version branches and release tags of the workshop repository: name, then object, as ls-remote lists them.

        A fetch can bring a remote tag into that repository, so a tag counts only if the installed settings also admit that object."""
        rows = self.must(self.settings["workshop_repository"], "for-each-ref",
                         "--format=%(refname)%09%(objectname)%09%(*objectname)", "refs/heads", "refs/tags")
        known = {}
        for name, value, peeled in ((row + "\t").split("\t")[:3] for row in rows.splitlines()):
            admitted = self.settings.get("admitted_tags", {})
            tag = name.startswith("refs/tags/")
            if tag and admitted.get(name.removeprefix("refs/tags/")) != value:
                continue
            if tag or KEPT_REF.fullmatch(name):
                known[name] = value
                if peeled:
                    known[name + "^{}"] = peeled
        return known

    def own_tag(self, copy, commit, name, value, peeled):
        """A tag this command made: same object as recomputed, on the commit or an ancestor of it, whose VERSION is its name."""
        number = name.removeprefix("refs/tags/v")
        if not (name.startswith("refs/tags/") and KEPT_REF.fullmatch(name) and value and peeled):
            return False
        if self.git(copy, "merge-base", "--is-ancestor", peeled, commit).returncode != 0:
            return False
        written = self.committed(copy, peeled, VERSION_FILE)
        return written is not None and written.strip() == number and self.tag_object(copy, peeled, number) == value

    def remote_main(self, copy, commit, refs=None):
        refs = self.remote_refs(copy) if refs is None else refs
        known = self.known_refs()
        unknown = set()
        for reference, value in refs.items():
            name = reference.removesuffix("^{}")
            if reference in ("HEAD", "refs/heads/main") or known.get(reference) == value:
                continue
            if not self.own_tag(copy, commit, name, refs.get(name), refs.get(name + "^{}")):
                unknown.add(name)
        if unknown:
            raise Stop(95, "the remote repository holds something other than main",
                       *(f"reference: {self.shown(name)}" for name in sorted(unknown)[:5]))
        if "refs/heads/main" not in refs:
            raise Stop(95, "main missing from the remote repository")
        return refs["refs/heads/main"]

    def tag_object(self, copy, commit, number):
        """The identifier of the annotated tag that depends only on the commit: name as message, committer as tagger, unsigned."""
        who = self.must(copy, "log", "-1", "--date=raw", "--format=%cn <%ce> %cd", commit)
        body = f"object {commit}\ntype commit\ntag v{number}\ntagger {who}\n\nv{number}\n"
        done = self.git(copy, "hash-object", "-t", "tag", "--stdin", text=body)
        if done.returncode != 0:
            raise Stop(95, "tag cannot be built")
        return done.stdout.strip()

    def address(self):
        """(host, path) of the remote; for a local trial, its path twice."""
        url = self.settings["remote_url"]
        return (url.lower(), url) if self.trial else repository_of(url, ("ssh",))

    def shown(self, name):
        """A ref name of the remote, unless it has an unusual form or shows where the repository is."""
        host, path = self.address()
        hidden = host in name.lower() or path.lower() in name.lower() or not SHOWN_NAME.fullmatch(name)
        return "name not shown" if hidden else name

    def redact(self, text):
        """The last lines of a Git error, without any line that shows where the repository is."""
        host, path = self.address()
        return [line for line in text.strip().splitlines() if host not in line.lower() and path not in line][-5:]

    def push(self, copy, base, commit):
        hooks = f"core.hooksPath={self.folder / 'hooks'}"
        self.load_key()
        if self.remote_main(copy, commit) != base:
            raise Stop(95, "do not force: the remote main moved during the checks")
        self.check_quiet_hours()   # the suites may have run into them
        red = self.main_red()   # a check of main may have ended during the suites
        unplayed = set() if red is None else (red or self.declared) - self.played
        if unplayed:
            raise Stop(95, "main is red", f"main is red, and these suites were not played in this push: {', '.join(sorted(unplayed))}")
        if not record(self.folder, commit, "-", STARTED):
            raise Stop(95, "journal cannot be written")
        self.pushing = True
        done = self.git(copy, "push", "--no-follow-tags", self.settings["remote_url"], f"{commit}:refs/heads/main",
                        environment=self.network_environment(), settings=(hooks,))
        try:
            after = self.remote_refs(copy).get("refs/heads/main")
        except Stop:
            after = None
        self.unload_key()
        if done.returncode != 0:
            if after != base:   # unreadable or changed: it may have reached the remote
                raise Stop(98, TO_CHECK)
            self.pushing = False
            raise Stop(94, REFUSED_PUSH, *self.redact(done.stderr))
        if after != commit:
            raise Stop(98, TO_CHECK)
        self.published, self.pushing = True, False
        self.done.append("main")
        try:
            if not self.trial:
                self.check_private()
        except Stop as stop:
            self.published = False   # main is not confirmed private: nothing later is tried
            self.pushing = True
            raise Stop(98, TO_CHECK, f"after the push: {stop.cause}") from None

    # --- Conditions ---

    def check_quiet_hours(self):
        hours = self.settings.get("quiet_hours")
        if hours and in_quiet_hours(hours, datetime.datetime.now().strftime("%H:%M")):
            raise Stop(95, "quiet hours: nothing is published now")

    def check_machine(self):
        self.check_quiet_hours()
        command = self.settings.get("free_command")
        if command is None:
            print("push_workshop: machine not checked")
        elif subprocess.run(command, env={"PATH": SAFE_PATH, "HOME": account_home()}, stdin=subprocess.DEVNULL,
                            capture_output=True).returncode != 0:
            raise Stop(95, "machine not free")

    def check_version(self, copy, commit, versioned):
        """VERSION is the newest entry of the notes, and the required files are there. A project whose main and commit hold no
        VERSION has no version to hold to its notes."""
        if versioned:
            self.check_notes(copy, commit)
        missing = [name for name in self.settings.get("required_files", [])
                   if self.git(copy, "cat-file", "-e", f"{commit}:{name}").returncode != 0]
        if missing:
            raise Stop(95, "required file absent from the commit", *(f"file: {name}" for name in missing))

    def check_notes(self, copy, commit):
        written = (self.committed(copy, commit, VERSION_FILE) or "").strip()
        if not VERSION.fullmatch(written):
            raise Stop(95, "VERSION of the commit is not x.y.z")
        newest = newest_version(self.committed(copy, commit, NOTES) or "")
        if newest is None:
            raise Stop(95, f"docs/versions.md has no entry for the version {written}")
        if not newest:
            raise Stop(95, "the first version heading of docs/versions.md cannot be read")
        if newest != written:
            raise Stop(95, f"VERSION says {written}, the newest entry of docs/versions.md says {newest}")

    def started_by_checks(self, copy, base, commit, main, after):
        """(the files and folders that a data check or a refusal check starts, a line per check from which none can be read)."""
        tracked = {name for side in (base, commit)
                   for name in self.must(copy, "ls-tree", "-r", "-z", "--name-only", side).split("\0") if name}
        known = tracked | {"."}
        known |= {name[:index] for name in tracked for index, character in enumerate(name) if character == "/"}
        checks = []
        for launcher in (main.get("launcher", {}), after):
            commands = launcher.get("launch_checks", {})
            checks += [(f"data check {name}", named_paths(commands.get(name, ""))) for name in launcher.get("data_checks", [])]
        for name, entry in main.get("push", {}).get("refusal_checks", {}).items():
            checks.append((f"refusal check {name}", named_paths(entry["command"]) | {posixpath.normpath(f) for f in entry["files"]}))
        started, unread = set(), {}
        for what, paths in checks:
            if paths & known:
                started |= paths & known
            else:
                unread[f"no tracked file can be read from the command of the {what}"] = None
        return started, list(unread)

    def check_protected(self, copy, base, commit, reviews):
        """A change of a protected file or of a data protection, a list made shorter or a command that leaves the guide needs a
        passing review by Argus of this commit."""
        listed = (*PROTECTED, *self.settings.get("protected_files", []))
        changed = self.changed_paths(copy, base, commit)
        main = self.project_settings(copy, base, commit)[1]
        before = main.get("launcher", {})
        text = self.committed(copy, commit, PROJECT)
        if text is not None:
            after = parsed(text, PROJECT).get("launcher", {})
        else:   # removed by the range, or never tracked: the laid copy stays
            after = {} if self.committed(copy, base, PROJECT) is not None else before
        started, unread = self.started_by_checks(copy, base, commit, main, after)
        details = [f"protected file: {path}" for path in changed
                   if is_protected(path, listed) or is_protected(path, started) or "." in started]
        details += unread
        details += [f"data protection changed: launcher.{key}" for key in MAIN_ONLY[:3]
                    if (before.get(key) or None) != (after.get(key) or None)]
        ours = main.get("push", {})
        if text is not None:
            theirs = parsed(text, PROJECT).get("push", {})
        else:
            theirs = {} if self.committed(copy, base, PROJECT) is not None else ours
        details += [f"push setting removed or weakened: {name}" for name in weakened(ours, theirs)]
        floor = self.settings.get("floor") or {}
        for path in (self.settings.get("required_suites"), floor.get("list")):
            if path and set(self.list_of(copy, base, path) or ()) - set(self.list_of(copy, commit, path) or ()):
                details.append(f"list made shorter: {path}")
        section = self.settings.get("guide_section")
        if section:
            import guide_suites
            old, new = (collections.Counter(guide_suites.guide_commands(self.committed(copy, side, guide_suites.GUIDE) or "",
                                                                        f"## {section}")) for side in (base, commit))
            details += [f"command leaving the guide: {line}" for line in old - new]
        if details and not any(commit.startswith(named) and passed and reviewer == REVIEWER
                               for named, _, passed, reviewer in reviews):
            raise Stop(95, "a review by Argus is needed (reviewer=Argus)", *details)

    def check_loosened(self, copy, base, commit):
        """Every test the range loosens is named in a review of the commit."""
        texts = [path.read_text(encoding="utf-8", errors="replace")
                 for path in sorted(Path(self.settings["reviews_folder"]).glob("*.md")) if path.is_file()]
        review = self.work / "reviews.md"
        review.write_text("\n".join(text for text in texts if commit[:7] in text), encoding="utf-8")
        done = subprocess.run([sys.executable, "-I", "-B", str(self.folder / "loosened_tests.py"), str(copy), base, commit, str(review)],
                              env=self.environment, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace")
        if done.returncode != 0:
            raise Stop(95, "loosened tests not named in the review", *done.stdout.strip().splitlines()[-10:])

    def execute(self, mode, commit):
        reviews = read_reviews(self.settings["reviews_folder"])
        check_review(reviews, commit)
        check_journal(self.folder)   # an unreadable journal stops before the suites
        self.check_machine()
        self.check_forms(commit)
        # The base the review names; it is held to the remote main once the key may be read.
        chosen = [reviewed for named, reviewed, _, _ in reviews if commit.startswith(named)][-1]
        self.run_suites(commit, chosen, pushed_already(self.folder, commit))
        self.seal()
        recorded = check_fingerprints(self.folder)   # a suite runs under the same account
        read_settings(self.folder, recorded, self.trial)
        copy = self.fresh_copy("push", commit)
        self.check_version(copy, commit, any(self.committed(copy, side, VERSION_FILE) is not None for side in (chosen, commit)))
        # The key is loaded for the remote reads only, then again for the push, once every check has passed.
        self.load_key()
        refs = self.remote_refs(copy)
        base = self.remote_main(copy, commit, refs)
        published = base == commit
        if published:
            # A second call: the range checked is the one the passing review names.
            base = [reviewed for named, reviewed, _, _ in reviews if commit.startswith(named)][-1]
        if mode != "--check" and not dry_run_logged(self.folder):
            raise Stop(95, "first push: run the --check trial first")
        self.must(copy, "fetch", "--quiet", "--no-tags", self.settings["remote_url"], "refs/heads/main",
                  environment=self.network_environment(), cause="unreadable remote repository")
        self.unload_key()
        self.check_range(copy, base, commit, reviews)
        reviews = read_reviews(self.settings["reviews_folder"])
        check_review(reviews, commit, base)
        if base != chosen and not published:
            raise Stop(95, "review missing or not valid", "the suites were chosen on another base than the reviewed one")
        self.check_protected(copy, base, commit, reviews)
        self.check_loosened(copy, base, commit)
        self.scan(copy, base, commit)
        if not self.trial:
            self.check_private()
        if mode == "--check":
            self.rehearse(copy, commit)
            return CHECKED
        if published:
            self.published = True
            self.done.append("main")
        else:
            self.save_copy(copy, base)
            self.push(copy, base, commit)
        self.call_after_push(commit)
        changed = self.advance_local(commit)
        if not published:
            return PUSHED
        return PUBLISHED if changed else ALREADY

    def rehearse(self, copy, commit):
        self.load_key()
        done = self.git(copy, "push", "--dry-run", "--no-follow-tags", self.settings["remote_url"], f"{commit}:refs/heads/main",
                        environment=self.network_environment(), settings=(f"core.hooksPath={self.folder / 'hooks'}",))
        self.unload_key()
        if done.returncode != 0:
            raise Stop(95, "push rehearsal refused", *self.redact(done.stderr))
        print(f"push_workshop: local main: {self.expected_advance(commit)}")

    def call_after_push(self, commit):
        """The program of the project, once for a commit confirmed on the remote main; its failure changes no code."""
        command = self.settings.get("after_push_command")
        if command is None or journal_says(self.folder, commit, (CALLED,)):
            return
        record(self.folder, commit, "-", CALLED)
        try:
            code = bounded([*command, self.branch, commit], self.settings["workshop_repository"], dict(os.environ), self.limit)[0]
        except OSError:
            code = -1
        if code != 0:
            why = "time limit exceeded" if code is None else "not started" if code == -1 else f"code {code}"
            print(f"push_workshop: warning: after_push_command failed ({why})")

    def expected_advance(self, commit):
        """What advance() would do to the local main as it is now."""
        folder = self.settings["workshop_repository"]
        if self.git(folder, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip() != "main":
            return "would not move: the workshop folder is on another branch than main"
        if self.git(folder, "rev-parse", "HEAD").stdout.strip() == commit:
            return f"already on {short(commit)}, nothing to move"
        if self.git(folder, "merge-base", "--is-ancestor", "HEAD", commit).returncode != 0:
            return f"would not move: it cannot go forward to {short(commit)}"
        return f"would move forward to {short(commit)}, fast-forward only"

    # --- The effect after main: skipped when done ---

    def advance_local(self, commit):
        self.missing = "local main"
        try:
            changed = self.advance(commit)
        except Stop as stop:
            raise Stop(99, self.incomplete(stop.cause), *stop.details) from None
        self.done.append("local main")
        return changed

    def incomplete(self, why):
        return f"{INCOMPLETE}: done {', '.join(self.done)}; missing {self.missing or 'the later effects'} ({why})"

    def advance(self, commit):
        """`git merge --ff-only` in the workshop folder, its hooks active: Git refuses local files and divergence by itself."""
        folder = self.settings["workshop_repository"]
        if self.git(folder, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip() != "main":
            raise Stop(99, "the workshop folder is on another branch than main")
        before = self.git(folder, "rev-parse", "HEAD").stdout.strip()
        if before == commit:   # nothing to move: no hook or setting of the folder runs
            return False
        environment = {"PATH": SAFE_PATH, "HOME": account_home(), "LANG": "en_US.UTF-8"}
        if "CLAUDECODE" in os.environ:
            environment["CLAUDECODE"] = os.environ["CLAUDECODE"]
        done = subprocess.run([self.settings["programs"]["git"], "-c", "core.fsmonitor=false", "-C", str(folder), "merge", "--ff-only", "--no-autostash",
                               "--quiet", commit],
                              env=environment, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace")
        if done.returncode != 0:
            raise Stop(99, f"Git or a hook of the folder refused: local main {short(before)}, published {short(commit)}",
                       *done.stderr.strip().splitlines()[-5:])
        return self.git(folder, "rev-parse", "HEAD").stdout.strip() != before


def describe(name):
    if name is None:
        return "commit message"
    return f"file no. {name.get('index')}" if isinstance(name, dict) else str(name)


def stop_session(session, marker):
    """Stop every process left by the suites: same session as the runner, or a command line that names their copy."""
    for _ in range(3):
        listed = subprocess.run(["/bin/ps", "-axo", "pid=,command="], capture_output=True, encoding="utf-8", errors="replace")
        for line in listed.stdout.splitlines():
            number, _, command = line.strip().partition(" ")
            pid = int(number)
            if pid == os.getpid():
                continue
            try:
                if os.getsid(pid) == session or marker in command:
                    os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        time.sleep(0.1)


def interrupt(signum, frame):
    raise Interrupted()


def arguments(argv):
    """(mode, whether a local trial, commit)."""
    flags, rest = argv[:-1], argv[-1:]
    if len(set(flags)) != len(flags) or not set(flags) <= {"--check", TRIAL} or not (rest and FULL_COMMIT.fullmatch(rest[0])):
        raise Stop(96, f"argument refused: [--check] [{TRIAL}] <full commit>")
    return "--check" if "--check" in flags else "", TRIAL in flags, rest[0]


def after_failure(run, code, cause, why):
    """An unexpected end: what it means depends on what had reached the remote."""
    if run and run.published:
        return 99, run.incomplete(why)
    return (98, TO_CHECK) if run and run.pushing else (code, cause)


def command(folder, argv):
    held = contextlib.ExitStack()   # the lock lasts until the last line of the journal is written
    with held:
        return locked_command(folder, argv, held)


def locked_command(folder, argv, held):
    mode, commit, run = "", "-", None
    try:
        recorded = check_fingerprints(folder)
        mode, trial, commit = arguments(argv)
        settings = read_settings(folder, recorded, trial)
        if settings.get("active") is not True:
            raise Stop(95, "not in service yet")
        held.enter_context(only_call(folder))
        for name in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(name, interrupt)
        with tempfile.TemporaryDirectory(prefix="push-", ignore_cleanup_errors=True) as work:
            run = Run(folder, settings, Path(work).resolve(), trial)
            if trial:
                print("push_workshop: local trial: a bare repository of this machine, no key, no private-repository proof")
            try:
                cause = run.execute(mode, commit)
            finally:
                run.unload_key()
                run.discard()
        code, details = 0, ()
    except Stop as stop:
        code, cause, details = stop.code, stop.cause, stop.details
    except Interrupted:
        code, cause = after_failure(run, 95, "interrupted, nothing pushed", "interrupted")
        details = ()
    except Exception as error:   # the type only: a text could hold a value
        code, cause = after_failure(run, 97, "tool failed", type(error).__name__)
        details = (type(error).__name__,)
    for line in details:
        print(f"push_workshop: {line}")
    print(f"push_workshop: {cause} (code {code})")
    record(folder, commit, code, cause)
    return code


if __name__ == "__main__":
    # Before anything: nothing is read nor pushed by another Python.
    if sys.version_info[:2] != (3, 15):
        print("push_workshop: Python 3.15 required, found Python %d.%d.%d; nothing was pushed. Run it with python3.15." % sys.version_info[:3])
        sys.exit(97)
    sys.exit(command(HERE, sys.argv[1:]))
