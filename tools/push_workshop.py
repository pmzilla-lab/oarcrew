#!/usr/bin/env python3
"""Publish one reviewed version of this repository from a session: `main`, installed version, tag, release page, local `main`.

    python3 -I -B <folder>/push_workshop.py <commit>            all checks, then the five effects that are missing
    python3 -I -B <folder>/push_workshop.py --check <commit>    all checks and a push rehearsal, changes nothing

It runs from a folder laid by push_install.py, never from the tree it pushes: settings.json, the fingerprints of every file it relies on,
the suites, the pre-push hook and the pinned host keys are read there. Nothing has a default: no repository is named in this file.
The key of the repository is read from the Keychain after the suites are over, handed to a private ssh-agent on its standard input for a
bounded time, and the agent is stopped on every exit and before anything else runs: it is loaded for the remote reads, for the push of
`main`, and for the push of the tag. The `gh` login of the account serves the release page only; `gh` never gets the key, Git never gets
the login. Nothing is ever forced, moved or deleted. Codes: 0 the five effects are in place; 94 push refused; 95 condition missing, nothing
pushed; 96 argument; 97 fingerprint or tool; 98 `main` possibly pushed, to be checked; 99 `main` published, a later effect is missing, call
again. Limit: nothing here resists a hostile session running under the same account.
"""
from __future__ import annotations

import base64
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import pwd
import re
import shutil
import signal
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
REQUIRED = ("push_workshop.py", SETTINGS, SUITES, "run_suites.sh", "suite_engine.sh", "workshop_settings.py", "loosened_tests.py", HOOK,
            KNOWN_HOSTS)
PROGRAMS = ("git", "security", "ssh", "ssh_agent", "ssh_add", "gh")
GUIDE, NOTES, VERSION_FILE, INSTALLER = "docs/setup.md", "docs/versions.md", "VERSION", "tools/install_version.py"
SUITE_SECTION = "## Test Oarcrew itself"
SUITE_FOLDER = re.compile(r"(?<![\w./-])tests/[A-Za-z0-9_-]+")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
ENTRY = re.compile(r"## Version ([0-9]+\.[0-9]+\.[0-9]+)(?: \(.*)?\s*")   # a heading of the notes, with or without a date
CLOCK = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
TEXT_SETTINGS = ("remote_url", "anonymous_url", "control_url", "workshop_repository", "reviews_folder", "masked_address",
                 "keychain_service", "suite_path", "copies_folder", "installed_versions")
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")
ABBREVIATED_COMMIT = re.compile(r"[0-9a-f]{7,40}")
KEPT_REF = re.compile(r"refs/heads/version-[0-9]+|refs/tags/v[0-9]+\.[0-9]+\.[0-9]+")   # admitted on the remote, if known
TAG_NAME = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")
SHOWN_NAME = re.compile(r"[A-Za-z0-9._/-]{1,100}")   # a name from the remote is printed only in this form
KEY_LIFETIME = 600   # seconds the agent keeps the key, even if this process is killed before stopping it
ACCESS_REFUSALS = ("could not read Username", "Authentication failed")
PUSHED, TO_CHECK = "pushed", "possibly pushed, to be checked"
PUBLISHED, ALREADY, INCOMPLETE = "published", "already published, nothing changed", "published, incomplete"
STARTED, REFUSED_PUSH = "push in progress", "push refused: do not force"
CHECKED = "CHECK OK: nothing was pushed"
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


def read_settings(folder, recorded):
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
        required = settings.get("required_files", [])
        ok = ok and isinstance(required, list) and all(isinstance(part, str) and part for part in required)
        hours = settings.get("quiet_hours")
        ok = ok and (hours is None or all(CLOCK.fullmatch(hours[key]) for key in ("from", "to")))
    except (OSError, ValueError, KeyError, TypeError):
        ok = False
    if not ok:
        raise Stop(97, "unreadable or incomplete settings")
    check_scan_command(scan, recorded)
    if free is not None:
        check_scan_command(free, recorded, "free_command")
    if not os.path.isabs(settings["installed_versions"]):
        raise Stop(97, "settings: installed_versions is not an absolute path")
    for entry in settings["refused_commits"]:
        words = entry.split() if isinstance(entry, str) else []
        if not (words and FULL_COMMIT.fullmatch(words[-1])):
            raise Stop(97, "settings: a refused commit does not end with a full identifier")
    tags = settings.get("admitted_tags", {})   # absent: no tag is admitted
    if not (isinstance(tags, dict) and all(TAG_NAME.fullmatch(name) and isinstance(value, str) and FULL_COMMIT.fullmatch(value)
                                           for name, value in tags.items())):
        raise Stop(97, "settings: an admitted tag is badly written (name v<x.y.z> and full identifier)")
    private = repository_of(settings["remote_url"], ("ssh",))
    if private is None or repository_of(settings["anonymous_url"], ("https",)) != private:
        raise Stop(97, "settings: the anonymous address does not name the pushed repository")
    for name in PROGRAMS:
        program = settings["programs"][name]
        if not (os.path.isabs(program) and os.access(program, os.X_OK)):
            raise Stop(97, "missing tool", f"tool: {name}")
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
    """[(commit, base, passed)] of every review header of the folder, in file name order.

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
                    reviews.append((named, base, passed))
    except OSError:
        raise Stop(95, "review missing or not valid: unreadable review folder") from None
    return reviews


def check_review(reviews, commit, base=None):
    named = [review for review in reviews if commit.startswith(review[0])]
    if not named:
        details = [f"the last review names {short(reviews[-1][0])}, the commit is {short(commit)}"] if reviews else []
        raise Stop(95, "review missing or not valid", *details)
    if not all(passed for _, _, passed in named):
        raise Stop(95, "review missing or not valid", f"a review of {short(commit)} does not pass")
    if base is not None and any(reviewed != base for _, reviewed, _ in named):
        raise Stop(95, "review missing or not valid", f"the reviewed base is not the remote main {short(base)}")


# --- What the commit says ----------------------------------------------------------------------------------------------------------

def guide_commands(text):
    """The commands of the suite section of the guide: its indented lines."""
    found, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.startswith(SUITE_SECTION)
        elif inside and line.startswith("    ") and line.strip():
            found.append(line.strip())
    return found


def suites_to_run(laid, guide):
    """The laid list, a floor, plus every command of the guide at the commit that it does not hold word for word."""
    commands = guide_commands(guide)
    folders = [SUITE_FOLDER.search(command) for command in commands]
    if not commands or not all(folders):
        raise Stop(95, "suites of the guide: the section is empty or a command names no folder under tests/")
    content = json.loads(laid)
    declared = content["launcher"]["suites"]
    held = {suite["command"] for suite in declared}
    declared += [{"name": f"guide-{rank}", "folder": folder.group(0), "command": command}
                 for rank, (command, folder) in enumerate(zip(commands, folders), 1) if command not in held]
    return json.dumps(content)


def release_notes(text, number):
    """The entry of the version in the notes, up to the next one; None without an entry."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if (entry := ENTRY.fullmatch(line)) and entry[1] == number), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return "\n".join(lines[start:end]).strip() + "\n"


def newest_version(text):
    """The number of the first version heading of the notes, written newest first; None without one, "" when it cannot be read."""
    first = next((line for line in text.splitlines() if line.startswith("## Version ")), None)
    if first is None:
        return None
    entry = ENTRY.fullmatch(first)
    return entry[1] if entry else ""


def in_quiet_hours(hours, now):
    start, end = hours["from"], hours["to"]
    return start <= now < end if start <= end else now >= start or now < end


# --- Processes ---------------------------------------------------------------------------------------------------------------------

class Run:
    def __init__(self, folder, settings, work):
        self.folder, self.settings = folder, settings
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

    # Suites, on their own copy, before any access to the key.
    def run_suites(self, commit):
        copy = self.fresh_copy("suites", commit)
        self.must(copy, "checkout", "--quiet", "--detach", commit)
        target = copy / SUITES
        if target.is_symlink():
            target.unlink()
        guide = self.committed(copy, commit, GUIDE)
        target.write_text(suites_to_run((self.folder / SUITES).read_text(encoding="utf-8"), guide or ""), encoding="utf-8")
        home = self.work / "suites-home"
        home.mkdir()
        environment = {"PATH": self.settings["suite_path"], "HOME": str(home), "TMPDIR": str(self.work), "LANG": "en_US.UTF-8",
                       "PUSH_WORKSHOP_RUN": uuid.uuid4().hex, "RUN_SUITES_TRIGGER": "push"}
        output = self.work / "suites.txt"
        with open(output, "wb") as sink:
            child = subprocess.Popen(["/bin/bash", str(self.folder / "run_suites.sh")], cwd=copy, env=environment,
                                     stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                code = child.wait(timeout=self.settings["suites_time_limit"])
            except subprocess.TimeoutExpired:
                code = None
            finally:
                stop_session(child.pid, str(copy))
                child.wait()
        print(output.read_text(encoding="utf-8", errors="replace"), end="", flush=True)
        if code is None:
            raise Stop(95, "suites: time limit exceeded")
        if code == 75:
            raise Stop(95, "another run is going on, no suite was started")
        if code == 2:
            raise Stop(95, "suites incomplete: not everything was proven", "the lines above name it")
        if code != 0:
            raise Stop(95, "suite red or without a result", "the lines above name it")

    # Key: Keychain to ssh-agent, by standard input only.
    def load_key(self):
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
        failed = tuple(reviewed for reviewed, _, passed in reviews if not passed)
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
            if name.startswith("refs/tags/") and admitted.get(name.removeprefix("refs/tags/")) != value:
                continue
            if KEPT_REF.fullmatch(name):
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
        current = f"refs/tags/v{self.number}"   # judged by check_tag
        unknown = set()
        for reference, value in refs.items():
            name = reference.removesuffix("^{}")
            if reference in ("HEAD", "refs/heads/main") or name == current or known.get(reference) == value:
                continue
            if not self.own_tag(copy, commit, name, refs.get(name), refs.get(name + "^{}")):
                unknown.add(name)
        if unknown:
            raise Stop(95, "the remote repository holds something other than main",
                       *(f"reference: {self.shown(name)}" for name in sorted(unknown)[:5]))
        if "refs/heads/main" not in refs:
            raise Stop(95, "main missing from the remote repository")
        return refs["refs/heads/main"]

    def tag_object(self, copy, commit, number, write=False):
        """The identifier of the annotated tag that depends only on the commit: name as message, committer as tagger, unsigned."""
        who = self.must(copy, "log", "-1", "--date=raw", "--format=%cn <%ce> %cd", commit)
        body = f"object {commit}\ntype commit\ntag v{number}\ntagger {who}\n\nv{number}\n"
        done = self.git(copy, "hash-object", "-t", "tag", *(["-w"] if write else []), "--stdin", text=body)
        if done.returncode != 0:
            raise Stop(95, "tag cannot be built")
        return done.stdout.strip()

    def other_commit(self, name, found, commit):
        return Stop(95, f"tag {name} already names another commit: {short(found)}, not {short(commit)}")

    def check_tag(self, copy, commit, refs):
        """The tag of the version, in the workshop repository and on the remote. True when the remote already holds it."""
        name = f"v{self.number}"
        local = self.git(self.settings["workshop_repository"], "rev-parse", "--verify", "--quiet", f"refs/tags/{name}^{{commit}}")
        if local.returncode == 0 and local.stdout.strip() != commit:
            raise self.other_commit(name, local.stdout.strip(), commit)
        value = refs.get(f"refs/tags/{name}")
        if value is None:
            return False
        found = refs.get(f"refs/tags/{name}^{{}}", value)
        if found != commit:
            raise self.other_commit(name, found, commit)
        if value != self.tag_object(copy, commit, self.number):
            print(f"push_workshop: warning: {name} has another object, the next version will refuse it until the author admits it")
        return True

    def shown(self, name):
        """A ref name of the remote, unless it has an unusual form or shows where the repository is."""
        host, path = repository_of(self.settings["remote_url"], ("ssh",))
        hidden = host in name.lower() or path.lower() in name.lower() or not SHOWN_NAME.fullmatch(name)
        return "name not shown" if hidden else name

    def redact(self, text):
        """The last lines of a Git error, without any line that shows where the repository is."""
        host, path = repository_of(self.settings["remote_url"], ("ssh",))
        return [line for line in text.strip().splitlines() if host not in line.lower() and path not in line][-5:]

    def push(self, copy, base, commit):
        hooks = f"core.hooksPath={self.folder / 'hooks'}"
        self.load_key()
        if self.remote_main(copy, commit) != base:
            raise Stop(95, "do not force: the remote main moved during the checks")
        self.check_quiet_hours()   # the suites may have run into them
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
            self.check_private()
        except Stop as stop:
            self.published = False   # main is not confirmed private: nothing later is tried
            self.pushing = True
            raise Stop(98, TO_CHECK, f"after the push: {stop.cause}") from None

    # --- Release service: the login of the account, never the key ---

    def gh(self, *args, text=None):
        host, path = repository_of(self.settings["remote_url"], ("ssh",))
        source = {"stdin": subprocess.DEVNULL} if text is None else {"input": text}
        return subprocess.run([self.settings["programs"]["gh"], *args, "--repo", f"{host}/{path}"], cwd=self.work,
                              env={"PATH": SAFE_PATH, "HOME": account_home(), "LANG": "en_US.UTF-8"},
                              capture_output=True, encoding="utf-8", errors="replace", **source)

    def read_release(self):
        """The release page of the tag as `gh` prints it, or None when there is none."""
        done = self.gh("release", "view", f"v{self.number}", "--json", "tagName,name,body,isDraft")
        if done.returncode == 0:
            return done.stdout
        if "release not found" in done.stderr:
            return None
        raise Stop(95, "release service unreadable")

    def compare_release(self, found, notes):
        """One warning line when the page already there differs from the version; the page is not quoted."""
        try:
            page = json.loads(found)
        except ValueError:
            raise Stop(95, "release service unreadable") from None
        name = f"v{self.number}"
        plain = lambda text: text.replace("\r\n", "\n").strip()
        differs = [label for label, other in (("draft", page.get("isDraft") is not False), ("title", page.get("name") != name),
                                              ("notes", plain(page.get("body") or "") != plain(notes))) if other]
        if differs:
            print(f"push_workshop: warning: release page {name} differs: {', '.join(differs)}")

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

    def read_version(self, copy, commit):
        """The release notes of the commit; sets the version number."""
        written = (self.committed(copy, commit, VERSION_FILE) or "").strip()
        if not VERSION.fullmatch(written):
            raise Stop(95, "VERSION of the commit is not x.y.z")
        self.number = written
        text = self.committed(copy, commit, NOTES) or ""
        newest = newest_version(text)
        if newest is None:
            raise Stop(95, f"docs/versions.md has no entry for the version {written}")
        if not newest:
            raise Stop(95, "the first version heading of docs/versions.md cannot be read")
        if newest != written:
            raise Stop(95, f"VERSION says {written}, the newest entry of docs/versions.md says {newest}")
        notes = release_notes(text, written)
        missing = [name for name in self.settings.get("required_files", [])
                   if self.git(copy, "cat-file", "-e", f"{commit}:{name}").returncode != 0]
        if missing:
            raise Stop(95, "required file absent from the commit", *(f"file: {name}" for name in missing))
        return notes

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
        self.run_suites(commit)
        self.seal()
        recorded = check_fingerprints(self.folder)   # a suite runs under the same account
        read_settings(self.folder, recorded)
        copy = self.fresh_copy("push", commit)
        notes = self.read_version(copy, commit)
        found = self.read_release()
        has_page = found is not None
        if has_page:
            self.compare_release(found, notes)
        # The key is loaded for the remote reads only, then again for each push, once every check has passed.
        self.load_key()
        refs = self.remote_refs(copy)
        tagged = self.check_tag(copy, commit, refs)
        base = self.remote_main(copy, commit, refs)
        published = base == commit
        if published:
            # A second call: the range checked is the one the passing review names.
            base = [reviewed for named, reviewed, _ in reviews if commit.startswith(named)][-1]
        if mode != "--check" and not dry_run_logged(self.folder):
            raise Stop(95, "first push: run the --check trial first")
        self.must(copy, "fetch", "--quiet", "--no-tags", self.settings["remote_url"], "refs/heads/main",
                  environment=self.network_environment(), cause="unreadable remote repository")
        self.unload_key()
        self.check_range(copy, base, commit, reviews)
        check_review(read_reviews(self.settings["reviews_folder"]), commit, base)
        self.check_loosened(copy, base, commit)
        self.scan(copy, base, commit)
        self.check_private()
        if mode == "--check":
            self.rehearse(copy, commit, tagged, has_page)
            return CHECKED
        if published:
            self.published = True
            self.done.append("main")
        else:
            self.save_copy(copy, base)
            self.push(copy, base, commit)
        changed = self.later_effects(copy, commit, tagged, notes)
        if not published:
            return PUSHED
        return PUBLISHED if changed else ALREADY

    def rehearse(self, copy, commit, tagged, has_page):
        self.load_key()
        done = self.git(copy, "push", "--dry-run", "--no-follow-tags", self.settings["remote_url"], f"{commit}:refs/heads/main",
                        environment=self.network_environment(), settings=(f"core.hooksPath={self.folder / 'hooks'}",))
        self.unload_key()
        if done.returncode != 0:
            raise Stop(95, "push rehearsal refused", *self.redact(done.stderr))
        name = f"v{self.number}"
        print(f"push_workshop: tag {name}: {'already there' if tagged else 'would be created on ' + short(commit)}")
        print(f"push_workshop: release page {name}: {'already there' if has_page else 'would be created'}")
        print(f"push_workshop: local main: {self.expected_advance(commit)}")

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

    # --- The effects after main: each skipped when done, the first failure stops ---

    def later_effects(self, copy, commit, tagged, notes):
        changed = False
        for effect, step in (("installed version", lambda: self.install(copy, commit)),
                             ("tag", lambda: not tagged and self.push_tag(copy, commit)),
                             ("release page", lambda: self.release_page(notes)),
                             ("local main", lambda: self.advance(commit))):
            self.missing = effect
            try:
                changed = bool(step()) or changed
            except Stop as stop:
                raise Stop(99, self.incomplete(stop.cause), *stop.details) from None
            self.done.append(effect)
        return changed

    def incomplete(self, why):
        return f"{INCOMPLETE}: done {', '.join(self.done)}; missing {self.missing or 'the later effects'} ({why})"

    def install(self, copy, commit):
        """The version extracted by the script of the commit, without the key, then compared here with the commit."""
        into = Path(self.settings["installed_versions"])
        target = into / commit
        new = not os.path.lexists(target)
        if new:
            script = self.committed(copy, commit, INSTALLER)
            if script is None:
                raise Stop(99, "the commit holds no installation script")
            tool = self.work / "install" / "install_version.py"
            tool.parent.mkdir(exist_ok=True)
            tool.write_text(script, encoding="utf-8")
            done = subprocess.run([sys.executable, "-I", "-B", str(tool), commit, "--into", str(into), "--from", str(copy)],
                                  env=self.environment, stdin=subprocess.DEVNULL, capture_output=True)
            if done.returncode != 0:
                raise Stop(99, "installation failed")
        self.compare_installed(copy, commit, target)
        return new

    def compare_installed(self, copy, commit, target):
        different = Stop(99, "the installed version differs from the commit")
        committed = {}
        for row in self.must(copy, "ls-tree", "-r", "-z", commit).split("\0"):
            if row:
                details, name = row.split("\t", 1)
                mode, _, identifier = details.split()
                committed[name] = (mode == "100755", identifier)
        if target.is_symlink() or not target.is_dir():
            raise different
        found = {}
        for parent, folders, files in os.walk(target):
            for name in files + [d for d in folders if os.path.islink(os.path.join(parent, d))]:
                path = Path(parent) / name
                if path.is_symlink():
                    raise different
                content = path.read_bytes()
                identifier = hashlib.sha1(b"blob %d\0" % len(content) + content, usedforsecurity=False).hexdigest()
                found[path.relative_to(target).as_posix()] = (bool(path.stat().st_mode & 0o100), identifier)
        if found != committed:
            raise different

    def push_tag(self, copy, commit):
        name = f"refs/tags/v{self.number}"
        value = self.tag_object(copy, commit, self.number, write=True)
        self.load_key()
        done = self.git(copy, "push", "--no-follow-tags", self.settings["remote_url"], f"{value}:{name}",
                        environment=self.network_environment(), settings=(f"core.hooksPath={self.folder / 'hooks'}",))
        after = self.remote_refs(copy).get(name)
        self.unload_key()
        if done.returncode != 0 or after != value:
            raise Stop(99, "the tag was not read back on the remote")
        return True

    def release_page(self, notes):
        """Creates the page of the tag; an existing page, draft included, is left as it is."""
        if self.read_release() is not None:
            return False
        name = f"v{self.number}"
        done = self.gh("release", "create", name, "--verify-tag", "--title", name, "--notes-file", "-", text=notes)
        if done.returncode != 0:
            raise Stop(99, "the release service refused the page")
        return True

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
    mode = argv[0] if argv and argv[0] == "--check" else ""
    rest = argv[1:] if mode else argv
    if len(rest) != 1 or not FULL_COMMIT.fullmatch(rest[0]):
        raise Stop(96, "argument refused: [--check] <full commit>")
    return mode, rest[0]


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
        mode, commit = arguments(argv)
        settings = read_settings(folder, recorded)
        if settings.get("active") is not True:
            raise Stop(95, "not in service yet")
        held.enter_context(only_call(folder))
        for name in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(name, interrupt)
        with tempfile.TemporaryDirectory(prefix="push-", ignore_cleanup_errors=True) as work:
            run = Run(folder, settings, Path(work).resolve())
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
    # Before anything: the installer of the published commit refuses another Python, and it runs after the push of main.
    if sys.version_info[:2] != (3, 15):
        print("push_workshop: Python 3.15 required, found Python %d.%d.%d; nothing was pushed. Run it with python3.15." % sys.version_info[:3])
        sys.exit(97)
    sys.exit(command(HERE, sys.argv[1:]))
