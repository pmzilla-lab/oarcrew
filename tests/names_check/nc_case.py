"""Throwaway world of the names check. Invented names only, no network, no real setting.

Interfaces fixed here (the design leaves them open):
- the tool is tools/check_names.py, with any tools/check_names*.py beside it;
- a laid folder holds the tool, names-check.json (the settings), fingerprints.json
  ({"files": {full path: sha256}}: every laid file and the common-word file) and pre-push;
- the state file is {"base": sha, "counts": {"names": n, "labels": n}, "accepted": [], "numbers": {}};
- "lay" reads the commit in the repository that holds the running tool, and installs the hook in the
  repository of the current folder;
- the replay result is {"date", "status": "clean"|"findings"|"not checked", "main", "commits", "tags",
  "seconds", "accepted", "register_numbers", "findings": [{"kind", "file", "line", "commit", "number"}]};
- an entry of "accepted" is {"address", "commit", "kind", "place", "hits"};
- every run of a check says "check-names: commits read: <n>" on standard error;
- an unmoved base is said with "base unchanged".
"""

import hashlib
import json
import os
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "check_names.py"
MODEL = ROOT / "models" / "names-check.json"
GIT = shutil.which("git")
MARK = "check-names: refused: "
ZERO = "0" * 40

NAME = "Zorblat"                      # sensitive-names list
TEAM = "Grumlo Quibbles"              # team extract
LOCAL_ID = "xq-local-ident"           # identifiers file
AUTHOR_ID = "case-author-vvox"        # key author of cases.yaml
AGREED = "agreed@example.invalid"
HELPER = "helper@example.invalid"
STRANGER_NAME = "Vex Unlisted"
STRANGER = "vex.unlisted@example.invalid"
ACCENT = "Québlor"                    # sensitive-names list, accented
BOM = chr(0xFEFF)
FORBIDDEN_IN_OUTPUT = (NAME, TEAM, LOCAL_ID, AUTHOR_ID, STRANGER_NAME, STRANGER, ACCENT)
IDENTITIES = [{"name": "Agreed", "email": AGREED}, {"name_prefix": "Claude", "email": HELPER}]
DATE = "1700000000 +0000"
# A token shape, put together at run time only.
SECRET = "gh" + "p_" + "Ab3x" * 9

PRIVATE_SLUG = "acme-demo/tool-dev"
PUBLIC_SLUG = "acme-demo/tool"
PRIVATE_URL = "git@github.com:%s.git" % PRIVATE_SLUG
PUBLIC_URL = "git@github.com:%s.git" % PUBLIC_SLUG
PRIVATE_URLS = ["https://github.com/%s" % PRIVATE_SLUG, "https://github.com/%s.git" % PRIVATE_SLUG,
                "git@github.com:%s" % PRIVATE_SLUG, PRIVATE_URL,
                "ssh://git@github.com/%s.git" % PRIVATE_SLUG]
WORDS_BRANCH = "private/release-words"
WORDS_FILE = "release-words.txt"
# Words of the common-word list, invented for these tests.
COMMON = "data\nplatform\nops\nshared\ntech\nteam\nproduct\n"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def executable(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!%s\n%s" % (sys.executable, body))
    path.chmod(0o755)
    return path


class Done:
    def __init__(self, returncode, stdout, text, stderr=None):
        self.returncode, self.stdout, self.text = returncode, stdout, text
        self.stderr = text if stderr is None else stderr


class SandboxCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for name in ("home", "tmp", "logs", "bin"):
            (self.root / name).mkdir()
        gitconfig = self.root / "home" / ".gitconfig"
        gitconfig.write_text("[user]\n\tname = Tester\n\temail = tester@example.invalid\n"
                             "[protocol \"https\"]\n\tallow = never\n"
                             "[protocol \"http\"]\n\tallow = never\n"
                             "[protocol \"ssh\"]\n\tallow = never\n")
        self.env = {
            "PATH": "/usr/bin:/bin", "HOME": str(self.root / "home"),
            "TMPDIR": str(self.root / "tmp"), "LANG": "en_US.UTF-8",
            "GIT_CONFIG_GLOBAL": str(gitconfig), "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ALLOW_PROTOCOL": "file", "GIT_OPTIONAL_LOCKS": "0",
            "PYTHONDONTWRITEBYTECODE": "1",
        }

    def git(self, repo, *args, env=None, check=True):
        done = subprocess.run([GIT, "-C", str(repo)] + list(args), capture_output=True,
                              text=True, env=dict(self.env, **(env or {})), timeout=60)
        if check and done.returncode:
            raise RuntimeError("fixture: git %s: %s" % (" ".join(args), done.stderr))
        return done.stdout.strip()

    def new_repo(self, name, files=None):
        repo = self.root / name
        repo.mkdir(parents=True)
        self.git(repo, "init", "-q", "-b", "main")
        self.commit(repo, files or {"README.md": "Demo\n"}, "first")
        return repo

    def commit(self, repo, files, message):
        for name, text in files.items():
            path = repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", message)
        return self.git(repo, "rev-parse", "HEAD")

    def bare(self, name):
        path = self.root / name
        subprocess.run([GIT, "init", "-q", "--bare", "-b", "main", str(path)],
                       check=True, env=self.env, timeout=60)
        return path

    def words_branch(self, repo, words=("zorblat",)):
        """Orphan branch holding only the word list, main left checked out."""
        self.git(repo, "checkout", "-q", "--orphan", WORDS_BRANCH)
        self.git(repo, "rm", "-rfq", ".")
        sha = self.commit(repo, {WORDS_FILE: "".join(w + "\n" for w in words)}, "words")
        self.git(repo, "checkout", "-q", "main")
        return sha

    def refs(self, bare):
        return sorted(self.git(bare, "for-each-ref", "--format=%(refname)").split())


class CheckCase(SandboxCase):
    def setUp(self):
        super().setUp()
        self.lab = self.root / "lab"
        self.sources = {
            "names list": self.lab / "names.txt",
            "team extract": self.lab / "teams.yaml",
            "identifiers file": self.lab / "identifiers.txt",
            "case author": self.lab / "cases.yaml",
        }
        for source, text in (
                ("names list", "# invented\n%s\n%s\n" % (NAME, ACCENT)),
                ("team extract", "referential_teams:\n- name: %s\n" % TEAM),
                ("identifiers file", LOCAL_ID + "\n"),
                ("case author", "author: %s\n" % AUTHOR_ID)):
            self.sources[source].parent.mkdir(parents=True, exist_ok=True)
            self.sources[source].write_text(text, encoding="utf-8")
        self.generic_path = self.lab / "generic.txt"
        self.generic_path.write_text("Unused Generic Entry\n")
        self.common_path = self.lab / "common.txt"
        self.common_path.write_text(COMMON)

        self.identity = {"GIT_AUTHOR_NAME": "Agreed", "GIT_AUTHOR_EMAIL": AGREED,
                         "GIT_COMMITTER_NAME": "Agreed", "GIT_COMMITTER_EMAIL": AGREED}
        self.env.update(self.identity)
        self.repo = self.new_repo("pushed", {"README.md": "Demo\n"})
        self.base = self.git(self.repo, "rev-parse", "HEAD")
        self.public = self.bare("public.git")

        self.tool = self.root / "tool"
        self.tool.mkdir()
        self.settings_path = self.tool / "names-check.json"
        self.state_path = self.root / "state" / "state.json"
        self.state_path.parent.mkdir()
        self.result_path = self.root / "state" / "result.json"
        self.write_state(self.base, {"names": 1, "labels": 1})
        self.settings()

    # -- settings and state ---------------------------------------------
    def labels(self, **changes):
        return dict({"file": str(self.sources["team extract"]),
                     "sections": ["referential_teams"],
                     "generic_file": str(self.generic_path),
                     "common_words": str(self.common_path)}, **changes)

    def default_settings(self):
        return {
            "names": [str(self.sources["names list"])],
            "labels": self.labels(),
            "identifiers": [str(self.sources["identifiers file"]),
                            {"file": str(self.sources["case author"]), "key": "author"}],
            "workspace_paths": "none",
            "secret_variables": [{"name": "ZORBLAT_DB_PASSWORD", "suffix": True}],
            "identities": IDENTITIES,
            "public_identity": "none",
            "tolerated_line": "none",
            "remote_urls": PRIVATE_URLS,
            "forbidden_history": "none",
            "other_hooks": "none",
            "replay_url": str(self.public),
            "state_file": str(self.state_path),
            "result_file": str(self.result_path),
            "python": sys.executable,
            "git": GIT,
        }

    def settings(self, drop=(), **changes):
        """Writes the laid settings. "base" and "recorded_counts" go to the state file."""
        if "base" in changes:
            self.write_state(changes.pop("base"), self.state().get("counts"))
        if "recorded_counts" in changes:
            counts = changes.pop("recorded_counts")
            self.write_state(self.state()["base"], None if counts is None else
                             {"names": counts["names list"], "labels": 1})
        if "allowed_identities" in changes:
            changes["identities"] = changes.pop("allowed_identities")
        data = dict(self.default_settings(), **changes)
        for key in drop:
            del data[key]
        self.settings_path.write_text(json.dumps(data))

    def allow(self, *names):
        """Admit these exact names too, so that only the other rules can refuse them."""
        self.settings(identities=IDENTITIES + [
            {"name": n, "email": e} for n in names for e in (AGREED, HELPER)])

    def write_state(self, base, counts):
        data = {"base": base, "accepted": [], "numbers": {}}
        if counts is not None:
            data["counts"] = counts
        self.state_path.write_text(json.dumps(data))

    def state(self):
        return json.loads(self.state_path.read_text())

    # -- the laid folder ------------------------------------------------
    def arm(self):
        """Copies the tool beside the settings and records the fingerprints, as a laying does."""
        self.assertTrue(TOOL.is_file(), "not written yet: %s" % TOOL)
        files = [self.settings_path, self.common_path]
        for source in TOOL.parent.glob("check_names*.py"):
            shutil.copy(source, self.tool / source.name)
            files.append(self.tool / source.name)
        (self.tool / "fingerprints.json").write_text(json.dumps(
            {"files": {str(p): digest(p) for p in files if p.is_file()}}))

    def command(self):
        return [sys.executable, "-B", str(self.tool / TOOL.name)]

    def tool_run(self, args, stdin="", cwd=None, env=None, arm=True, timeout=60):
        if arm:
            self.arm()
        done = subprocess.run(
            self.command() + list(args), input=stdin, capture_output=True, text=True,
            encoding="utf-8", errors="surrogateescape", cwd=str(cwd or self.repo),
            env=dict(self.env, **(env or {})), timeout=timeout)
        done.text = done.stdout + done.stderr
        return done

    def author(self, args, env=None, arm=True, redirected=False, cwd=None, command=None):
        """An author command in a terminal (a pseudo-terminal); redirected: output to a pipe."""
        if arm:
            self.arm()
        master, slave = pty.openpty()
        chunks, out = [], b""
        try:
            process = subprocess.Popen(
                (command or self.command()) + list(args), stdin=slave,
                stdout=subprocess.PIPE if redirected else slave, stderr=slave,
                cwd=str(cwd or self.repo), env=dict(self.env, **(env or {})))
            os.close(slave)
            slave = None
            end = time.monotonic() + 60
            while time.monotonic() < end:
                if select.select([master], [], [], 0.05)[0]:
                    try:
                        data = os.read(master, 4096)
                    except OSError:
                        break
                    if not data:
                        break
                    chunks.append(data)
                elif process.poll() is not None:
                    break
            if redirected:
                out = process.communicate(timeout=60)[0]
            process.wait(timeout=60)
        finally:
            if slave is not None:
                os.close(slave)
            os.close(master)
        text = (out + b"".join(chunks)).decode("utf-8", "replace").replace("\r\n", "\n")
        return Done(process.returncode, out.decode("utf-8", "replace"), text)

    # -- the three inputs ------------------------------------------------
    def run_check(self, stdin=None, cwd=None, url=PRIVATE_URL, env=None, arm=True):
        if stdin is None:
            stdin = self.line(self.git(self.repo, "rev-parse", "HEAD"))
        where = self.git(cwd or self.repo, "rev-parse", "--absolute-git-dir")
        return self.tool_run(["push", "origin", url], stdin=stdin, cwd=cwd, arm=arm,
                             env=dict({"GIT_DIR": where}, **(env or {})))

    def run_range(self, sha=None, base=None, extra=()):
        self.git(self.repo, "update-ref", "refs/remotes/origin/main", base or self.base)
        sha = sha or self.git(self.repo, "rev-parse", "HEAD")
        return self.tool_run([sha, "--repo", str(self.repo), "--json"] + list(extra),
                             cwd=self.root)

    def run_text(self, text, arm=True):
        if arm:
            self.arm()
        data = text if isinstance(text, bytes) else text.encode()
        done = subprocess.run(self.command() + ["text"], input=data, capture_output=True,
                              cwd=str(self.root), env=self.env, timeout=120)
        return Done(done.returncode, done.stdout.decode("utf-8", "replace"),
                    (done.stdout + done.stderr).decode("utf-8", "replace"),
                    done.stderr.decode("utf-8", "replace"))

    def publish(self, *refs):
        """Sends refs of the pushed repository to the public repository."""
        self.git(self.repo, "push", "-q", "--force", "--no-verify", str(self.public),
                 *(refs or ("main",)))

    def run_replay(self, cwd=None):
        """From the pushed repository, as the night pass does; cwd for a replay from elsewhere."""
        return self.tool_run(["replay"], cwd=cwd)

    def result(self):
        self.assertTrue(self.result_path.is_file(), "no replay result")
        return json.loads(self.result_path.read_text())

    # -- laying ------------------------------------------------------------
    def tool_repo(self):
        """A throwaway repository that holds the tool of this worktree, committed."""
        self.assertTrue(TOOL.is_file(), "not written yet: %s" % TOOL)
        source = self.root / "source"
        if not source.exists():
            (source / "tools").mkdir(parents=True)
            for path in TOOL.parent.glob("check_names*.py"):
                shutil.copy(path, source / "tools" / path.name)
            if MODEL.is_file():
                (source / "models").mkdir()
                shutil.copy(MODEL, source / "models" / MODEL.name)
            self.git(source, "init", "-q", "-b", "main")
            self.git(source, "add", "-A")
            self.git(source, "commit", "-q", "-m", "tool")
        return source, self.git(source, "rev-parse", "HEAD")

    def lay(self, folder=None, commit=None, settings=None, env=None, base=None):
        """Runs "lay" for self.repo; returns (result, laid folder)."""
        source, head = self.tool_repo()
        folder = folder or self.root / "laid"
        done = self.author(
            ["lay", str(folder), "--commit", commit or head,
             "--settings", str(settings or self.settings_path)]
            + ([] if base is None else ["--base", base]), env=env, arm=False,
            command=[sys.executable, "-B", str(source / "tools" / TOOL.name)])
        return done, folder

    def hook_push(self, url=PRIVATE_URL, stdin=None, env=None):
        """The hook installed in self.repo, called as Git calls it."""
        if stdin is None:
            stdin = self.line(self.git(self.repo, "rev-parse", "HEAD"))
        hook = self.repo / ".git" / "hooks" / "pre-push"
        self.assertTrue(hook.exists(), "no hook installed")
        done = subprocess.run(
            [str(hook), "origin", url], input=stdin, capture_output=True, text=True,
            cwd=str(self.repo), env=dict(self.env, GIT_DIR=".git", **(env or {})), timeout=60)
        done.text = done.stdout + done.stderr
        return done

    # -- objects -------------------------------------------------------
    @staticmethod
    def who(name="Agreed", email=AGREED):
        return "%s <%s> %s" % (name, email, DATE)

    def raw(self, kind, data):
        """Write an object byte for byte, as another tool than git could."""
        done = subprocess.run(
            [GIT, "-C", str(self.repo), "hash-object", "-w", "--literally", "-t", kind,
             "--stdin"], input=data, capture_output=True, env=self.env, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.decode().strip()

    @staticmethod
    def bytes_of(value):
        return value if isinstance(value, bytes) else value.encode()

    def raw_commit(self, author=None, committer=None, extra=(), message="change\n",
                   parents=None):
        head = self.git(self.repo, "rev-parse", "HEAD")
        lines = ["tree " + self.git(self.repo, "rev-parse", "HEAD^{tree}")]
        lines += ["parent " + p for p in (parents or [head])]
        lines += [b"author " + self.bytes_of(author or self.who()),
                  b"committer " + self.bytes_of(committer or self.who())]
        lines += list(extra)
        return self.raw("commit", b"\n".join(map(self.bytes_of, lines)) + b"\n\n"
                        + self.bytes_of(message))

    def tag_bytes(self, target, tagger=None, message="Version 9\n", extra=()):
        lines = ["object " + target, "type commit", "tag v9",
                 b"tagger " + self.bytes_of(tagger or self.who())] + list(extra)
        return b"\n".join(map(self.bytes_of, lines)) + b"\n\n" + self.bytes_of(message)

    def add(self, files=None, message="change", env=None):
        for name, text in (files or {"notes.txt": "plain %d\n" % len(self.git(
                self.repo, "rev-list", "HEAD").split())}).items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text if isinstance(text, bytes) else text.encode())
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", message, env=env)
        return self.git(self.repo, "rev-parse", "HEAD")

    def tag(self, name, message, env=None, target="HEAD"):
        self.git(self.repo, "tag", "-a", name, "-m", message, target, env=env)
        return self.git(self.repo, "rev-parse", "refs/tags/" + name)

    @staticmethod
    def line(sha, ref="refs/heads/main"):
        return "%s %s %s %s\n" % (ref, sha, ref, ZERO)

    # -- verdicts ------------------------------------------------------
    def admitted(self, **kwargs):
        done = self.run_check(**kwargs)
        self.assertEqual(done.returncode, 0, done.text)
        return done

    def assert_nothing_leaked(self, done):
        for secret in FORBIDDEN_IN_OUTPUT:
            self.assertNotIn(secret.lower(), done.text.lower())

    def refused(self, reason, **kwargs):
        done = self.run_check(**kwargs)
        self.assertEqual(done.returncode, 1, done.text)
        said = [l for l in done.stderr.splitlines() if l.startswith(MARK)]
        self.assertTrue(said, done.text)
        self.assertNotIn("check impossible", done.text)
        self.assertIn(reason, "\n".join(said))
        self.assert_nothing_leaked(done)
        return done

    def refused_any(self, reasons=("finding", "push input", "identity"), **kwargs):
        """Refused for one of these reasons: the requirement leaves the way open."""
        done = self.run_check(**kwargs)
        self.assertEqual(done.returncode, 1, done.text)
        said = "\n".join(l for l in done.stderr.splitlines() if l.startswith(MARK))
        self.assertNotIn("check impossible", done.text)
        self.assertTrue(any(r in said for r in reasons), done.text)
        self.assert_nothing_leaked(done)
        return done

    def commits_read(self, done, count):
        self.assertRegex(done.stderr, r"(?m)^check-names: commits read: %d\b" % count)
