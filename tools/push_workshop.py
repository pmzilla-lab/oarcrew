#!/usr/bin/env python3
"""Push one reviewed commit of this repository to the private remote `main`, from a session, without any forced push.

    python3 -I -B <folder>/push_workshop.py <commit>            all checks, then one push
    python3 -I -B <folder>/push_workshop.py --check <commit>    all checks, pushes nothing
    python3 -I -B <folder>/push_workshop.py --second <commit>   second push of the day, owner only, in a terminal

It runs from a folder laid by push_install.py, never from the tree it pushes: settings.json, the fingerprints of every file it relies on,
the suites, the pre-push hook and the pinned host keys are read there. Nothing has a default: no repository is named in this file.
The key is read from the Keychain after the suites are over, handed to a private ssh-agent on its standard input for a bounded time, and
the agent is stopped on every exit: once after the remote reads, then again after the push, for which the key is loaded a second time. Codes: 0 done; 94 push refused; 95 condition missing, nothing pushed; 96 argument; 97 fingerprint or tool;
98 possibly pushed, to be checked. Limit: nothing here resists a hostile session running under the same account.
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
REQUIRED = ("push_workshop.py", SETTINGS, SUITES, "run_suites.sh", "suite_engine.sh", "workshop_settings.py", HOOK, KNOWN_HOSTS)
PROGRAMS = ("git", "security", "ssh", "ssh_agent", "ssh_add")
TEXT_SETTINGS = ("remote_url", "anonymous_url", "control_url", "workshop_repository", "reviews_folder", "masked_address",
                 "keychain_service", "suite_path", "copies_folder")
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")
ABBREVIATED_COMMIT = re.compile(r"[0-9a-f]{7,40}")
KEPT_REF = re.compile(r"refs/heads/version-[0-9]+|refs/tags/v[0-9]+\.[0-9]+\.[0-9]+")   # admitted on the remote, if known
TAG_NAME = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")
SHOWN_NAME = re.compile(r"[A-Za-z0-9._/-]{1,100}")   # a name from the remote is printed only in this form
KEY_LIFETIME = 600   # seconds the agent keeps the key, even if this process is killed before stopping it
ACCESS_REFUSALS = ("could not read Username", "Authentication failed")
PUSHED, SECOND_PUSH, TO_CHECK = "pushed", "second push", "possibly pushed, to be checked"
STARTED, REFUSED_PUSH = "push in progress", "push refused: do not force"
CHECKED = "CHECK OK: nothing was pushed"
# A journal outlives the tool that wrote it: the causes written before the English version keep counting, never less than before.
PUSHED_CAUSES = (PUSHED, SECOND_PUSH, TO_CHECK, "poussée", "deuxième poussée", "poussée à vérifier")
STARTED_CAUSES = (STARTED, "poussée en cours")
REFUSED_CAUSES = (REFUSED_PUSH, "poussée refusée : ne pas forcer")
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


def check_scan_command(scan, recorded):
    """The program and every script or file it is given are absolute and fingerprinted; anything else is a plain flag."""
    for index, part in enumerate(scan):
        flag = index > 0 and PLAIN_FLAG.fullmatch(part) is not None
        if not flag and not (os.path.isabs(part) and part in recorded):
            raise Stop(97, "control tool without a fingerprint or relative", f"element {index} of scan_command")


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
    except (OSError, ValueError, KeyError, TypeError):
        ok = False
    if not ok:
        raise Stop(97, "unreadable or incomplete settings")
    check_scan_command(scan, recorded)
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
        # Never creates the journal: a missing one must stay visible, it holds the count of the day.
        handle = os.open(folder / JOURNAL, os.O_WRONLY | os.O_APPEND)
        try:
            os.write(handle, f"{stamp}\t{commit}\t{code}\t{cause}\n".encode("utf-8"))
        finally:
            os.close(handle)
    except OSError:
        print("push_workshop: journal not written", file=sys.stderr)
        return False
    return True


def pushed_today(folder):
    today = datetime.date.today().isoformat()
    try:
        lines = (folder / JOURNAL).read_text(encoding="utf-8").splitlines()
        rows = [line.split("\t") for line in lines]
        if any(len(row) != 4 for row in rows):
            raise ValueError
    except (OSError, ValueError, UnicodeError):
        raise Stop(95, "wait for tomorrow: unreadable journal") from None
    pending = False   # a push that started and left no answer counts: it may have reached the remote
    for stamp, _, _, cause in rows:
        if not stamp.startswith(today):
            continue
        if cause in PUSHED_CAUSES:
            return True
        if cause in STARTED_CAUSES:
            pending = True
        elif cause in REFUSED_CAUSES:
            pending = False
    return pending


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
        raise Stop(95, "wait for tomorrow: unreadable journal") from None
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


# --- Processes ---------------------------------------------------------------------------------------------------------------------

class Run:
    def __init__(self, folder, settings, work):
        self.folder, self.settings = folder, settings
        self.agent = None
        self.pushing = False
        self.private = None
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

    def git(self, repository, *args, environment=None, settings=()):
        command = [self.settings["programs"]["git"], "-c", "credential.helper=", "-c", f"core.hooksPath={os.devnull}"]
        for setting in settings:
            command += ["-c", setting]
        return subprocess.run([*command, "-C", str(repository), *args], env=environment or self.environment,
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace")

    def must(self, repository, *args, cause="cannot read with Git", **options):
        done = self.git(repository, *args, **options)
        if done.returncode != 0:
            raise Stop(95, cause)
        return done.stdout.strip()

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
        target.write_bytes((self.folder / SUITES).read_bytes())
        home = self.work / "suites-home"
        home.mkdir()
        environment = {"PATH": self.settings["suite_path"], "HOME": str(home), "TMPDIR": str(self.work), "LANG": "en_US.UTF-8",
                       "PUSH_WORKSHOP_RUN": uuid.uuid4().hex}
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
        if code != 0:
            raise Stop(95, "suite red or without a result", "the lines above name it")

    # Key: Keychain to ssh-agent, by standard input only.
    def load_key(self):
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
               "-o", f"UserKnownHostsFile='{self.folder / KNOWN_HOSTS}'", "-o", "GlobalKnownHostsFile=/dev/null",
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

    def remote_main(self, copy):
        refs = self.remote_refs(copy)
        known = self.known_refs()
        unknown = {name.removesuffix("^{}") for name, value in refs.items()
                   if name not in ("HEAD", "refs/heads/main") and known.get(name) != value}
        if unknown:
            raise Stop(95, "the remote repository holds something other than main",
                       *(f"reference: {self.shown(name)}" for name in sorted(unknown)[:5]))
        if "refs/heads/main" not in refs:
            raise Stop(95, "main missing from the remote repository")
        return refs["refs/heads/main"]

    def shown(self, name):
        """A ref name of the remote, unless it has an unusual form or shows where the repository is."""
        host, path = repository_of(self.settings["remote_url"], ("ssh",))
        hidden = host in name.lower() or path.lower() in name.lower() or not SHOWN_NAME.fullmatch(name)
        return "name not shown" if hidden else name

    def redact(self, text):
        """The last lines of a Git error, without any line that shows where the repository is."""
        host, path = repository_of(self.settings["remote_url"], ("ssh",))
        return [line for line in text.strip().splitlines() if host not in line.lower() and path not in line][-5:]

    def push(self, copy, base, commit, cause):
        hooks = f"core.hooksPath={self.folder / 'hooks'}"
        self.load_key()
        if self.remote_main(copy) != base:
            raise Stop(95, "do not force: the remote main moved during the checks")
        if not record(self.folder, commit, "-", STARTED):
            raise Stop(95, "wait for tomorrow: journal cannot be written")
        self.pushing = True
        done = self.git(copy, "push", "--no-follow-tags", self.settings["remote_url"], f"{commit}:refs/heads/main",
                        environment=self.network_environment(), settings=(hooks,))
        try:
            after = self.remote_refs(copy).get("refs/heads/main")
        except Stop:
            after = None
        if done.returncode != 0:
            if after != base:   # unreadable or changed: it may have reached the remote
                raise Stop(98, TO_CHECK)
            self.pushing = False
            raise Stop(94, REFUSED_PUSH, *self.redact(done.stderr))
        if after != commit:
            raise Stop(98, TO_CHECK)
        try:
            self.check_private()
        except Stop as stop:
            raise Stop(98, TO_CHECK, f"after the push: {stop.cause}") from None
        return cause

    def execute(self, mode, commit):
        reviews = read_reviews(self.settings["reviews_folder"])
        check_review(reviews, commit)
        pushed_today(self.folder)   # an unreadable journal stops before the suites
        self.run_suites(commit)
        self.seal()
        recorded = check_fingerprints(self.folder)   # a suite runs under the same account
        read_settings(self.folder, recorded)
        copy = self.fresh_copy("push", commit)
        # The key is loaded for the remote reads only, then again for the push, once every check has passed.
        self.load_key()
        base = self.remote_main(copy)
        if base == commit:
            return "already pushed"
        if mode != "--check" and not dry_run_logged(self.folder):
            raise Stop(95, "first push: run the --check trial first")
        if mode != "--second" and pushed_today(self.folder):
            raise Stop(95, "wait for tomorrow: a push is already in the journal today")
        self.must(copy, "fetch", "--quiet", "--no-tags", self.settings["remote_url"], "refs/heads/main",
                  environment=self.network_environment(), cause="unreadable remote repository")
        self.unload_key()
        self.check_range(copy, base, commit, reviews)
        check_review(read_reviews(self.settings["reviews_folder"]), commit, base)
        self.scan(copy, base, commit)
        self.check_private()
        if mode == "--check":
            return CHECKED
        self.save_copy(copy, base)
        return self.push(copy, base, commit, SECOND_PUSH if mode == "--second" else PUSHED)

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
    mode = argv[0] if argv and argv[0] in ("--check", "--second") else ""
    rest = argv[1:] if mode else argv
    if len(rest) != 1 or not FULL_COMMIT.fullmatch(rest[0]):
        raise Stop(96, "argument refused: [--check | --second] <full commit>")
    if mode == "--second" and ("CLAUDECODE" in os.environ or not sys.stdin.isatty()):
        raise Stop(96, "--second is run by the author, in their Terminal")
    return mode, rest[0]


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
        if cause in (PUSHED, SECOND_PUSH):
            details = ("push confirmed; the installation remains the author's gesture",)
    except Stop as stop:
        code, cause, details = stop.code, stop.cause, stop.details
    except Interrupted:
        code, cause = (98, TO_CHECK) if run and run.pushing else (95, "interrupted, nothing pushed")
        details = ()
    except Exception as error:   # the type only: a text could hold a value
        code, cause = (98, TO_CHECK) if run and run.pushing else (97, "tool failed")
        details = (type(error).__name__,)
    for line in details:
        print(f"push_workshop: {line}")
    print(f"push_workshop: {cause} (code {code})")
    record(folder, commit, code, cause)
    return code


if __name__ == "__main__":
    sys.exit(command(HERE, sys.argv[1:]))
