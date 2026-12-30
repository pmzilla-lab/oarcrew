"""The throwaway world of the publication tests: a private repository, a public one with its local copy, fake programs, invented data."""
import datetime
import hashlib
import json
import os
import pty
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "tools"
FAKES = Path(__file__).resolve().parent / "fake_programs.py"
REAL_GIT = shutil.which("git", path="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")
COMMAND, INSTALLER = "publish_release.py", "release_install.py"
BRANCH, TAG = "trunk-example", "v7.7.7"
IDENTITY = {"name": "Bike Rental Example", "email": "bikes@example.invalid"}
SCOPE = ("tree", "edition", "history", "git-metadata")
NOTES = "# Bikes 7.7.7\n\nBaskets on every bike.\n\n## Known limits\n\n- No child seat.\n"
FILES = {"README.md": "Bikes\n", "app/bikes.py": "BIKES = 3\n", "tools/ring.sh": "echo ring\n", "private/plan.md": "plan\n",
         "archive/old.md": "old page\n", "published.txt": "README.md\napp/\ntools/\n"}


class ReleaseCase(unittest.TestCase):
    def setUp(self):
        self.world_up()

    def world_up(self):
        """A new world. The audited commit is self.start; nothing is judged yet."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        for name in ("fakes", "home", "outside"):
            (self.tmp / name).mkdir()
        self.fakes, self.repo, self.copy = self.tmp / "fakes", self.tmp / "repo", self.tmp / "public-copy"
        self.private_remote, self.public_remote = self.tmp / "private.git", self.tmp / "public.git"
        self.installed, self.records = self.tmp / "installed", self.tmp / "outside/records"
        self.registry, self.pass_journal = self.tmp / "outside/registry.jsonl", self.tmp / "outside/pass.tsv"
        self.notes, self.release_file = self.tmp / "outside/notes.md", self.tmp / "outside/release.json"
        self.identity_file = self.tmp / "outside/identity.json"
        self.notes.write_text(NOTES, encoding="utf-8")
        self.identity_file.write_text(json.dumps(IDENTITY), encoding="utf-8")
        self.write_release()
        source = FAKES.read_text(encoding="utf-8")
        for name in ("git", "github", "build", "check", "ready"):
            program = self.fakes / name
            program.write_text(f"#!{sys.executable} -B\n" + source, encoding="utf-8")
            program.chmod(0o755)
        (self.fakes / "names.txt").write_text("Listedperson\n", encoding="utf-8")
        self.git(self.tmp, "init", "--quiet", "--bare", "-b", BRANCH, str(self.private_remote))
        self.git(self.tmp, "init", "--quiet", "--bare", "-b", "main", str(self.public_remote))
        self.git(self.tmp, "init", "--quiet", "-b", "main", str(self.copy))
        self.git(self.copy, "remote", "add", "origin", str(self.public_remote))
        (self.copy / "former.md").write_text("former release\n", encoding="utf-8")
        self.git(self.copy, "add", "-A")
        self.git(self.copy, "commit", "--quiet", "-m", "former")
        self.git(self.copy, "push", "--quiet", "origin", "main")
        self.git(self.tmp, "init", "--quiet", "-b", BRANCH, str(self.repo))
        self.git(self.repo, "remote", "add", "origin", str(self.private_remote))
        self.settled = {"public_copy": str(self.copy), "public_remote": str(self.public_remote), "releases": {}}
        self.world()
        self.start = self.commit(FILES)

    # --- Fixtures ---

    def git(self, folder, *args):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp / "home"), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
               "GIT_AUTHOR_NAME": IDENTITY["name"], "GIT_AUTHOR_EMAIL": IDENTITY["email"],
               "GIT_COMMITTER_NAME": IDENTITY["name"], "GIT_COMMITTER_EMAIL": IDENTITY["email"]}
        done = subprocess.run([REAL_GIT, "-C", str(folder), *args], env=env, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def world(self, **changes):
        """The behaviour of the fake programs; the releases already created are kept."""
        path = self.fakes / "world.json"
        if path.exists():
            self.settled["releases"] = json.loads(path.read_text(encoding="utf-8"))["releases"]
        path.write_text(json.dumps({**self.settled, **changes}), encoding="utf-8")

    def write_release(self, **changes):
        release = {"tag": TAG, "notes": str(self.notes), "ships": ["Baskets"], "postponed": ["Child seats"], **changes}
        self.release_file.write_text(json.dumps(release), encoding="utf-8")

    def commit(self, files, message="change"):
        for name, content in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            if name.endswith(".sh"):
                path.chmod(0o755)
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "--quiet", "--allow-empty", "-m", message)
        self.git(self.repo, "push", "--quiet", "origin", BRANCH)
        return self.git(self.repo, "rev-parse", "HEAD")

    def settings(self, **changes):
        states = {"0": "green", "7": "red", "8": "broken"}
        finding = r"^[a-z-]+: (?P<path>.+), line (?P<line>\d+)"
        check = [str(self.fakes / "check")]
        return {"repository": str(self.repo), "branch": BRANCH, "private_remote": "origin", "public_copy": str(self.copy),
                "public_url": str(self.public_remote), "public_branch": "main", "public_slug": "bike-example/rental",
                "identity_file": str(self.identity_file), "registry": str(self.registry), "records_folder": str(self.records),
                "pass_journal": str(self.pass_journal), "release_file": str(self.release_file),
                "hours": {"from": "00:00", "to": "23:59"}, "private_folders": ["private"], "refused_variables": ["BIKES_FAKE_BUILD"],
                "mac_replay_required": True, "known_limits_heading": "## Known limits", "title": "Bike rental {tag}",
                "commit_message": "Bike release {tag}", "tag_message": "Bike label {tag}",
                "build": {"command": [str(self.fakes / "build"), str(self.repo), "{commit}", "{output}"], "time_limit": 20},
                "checks": [{"name": "whole-bike-check", "command": [*check, "{tree}"], "codes": states, "finding": finding,
                            "time_limit": 20}],
                "text_check": {"name": "bike-text-check", "command": [*check, "{folder}"], "codes": states, "finding": finding,
                               "time_limit": 20},
                "preconditions": [{"name": "bike-shed-open", "command": [str(self.fakes / "ready")]}],
                "programs": {"git": str(self.fakes / "git"), "github": str(self.fakes / "github")}, **changes}

    def environment(self, **more):
        return {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp / "home"), "TMPDIR": str(self.tmp), "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull, **more}

    # --- The commands under test ---

    def python(self, script, *args, stdin=subprocess.DEVNULL, **env):
        if not Path(script).is_file():
            self.fail(f"not written yet: tools/{Path(script).name}")
        done = subprocess.run([sys.executable, "-I", "-B", str(script), *map(str, args)], env=self.environment(**env), stdin=stdin,
                              capture_output=True, encoding="utf-8", timeout=90)
        done.all = done.stdout + done.stderr
        return done

    def try_lay(self, settings=None, folder=None, **env):
        source = self.tmp / "settings-to-lay.json"
        source.write_text(settings if isinstance(settings, str) else json.dumps(settings or self.settings()), encoding="utf-8")
        return self.python(TOOLS / INSTALLER, "lay", folder or self.installed, "--settings", source, **env)

    def lay(self, folder=None, **changes):
        """Lay the frozen copy and use it from now on."""
        folder = folder or self.installed
        self.expect(self.try_lay(self.settings(**changes), folder), 0)
        self.installed = folder

    def tool(self, *args, **options):
        return self.python(self.installed / COMMAND, *args, **options)

    def dry_run(self, **options):
        return self.tool("dry-run", **options)

    def publish(self, answer="y", **options):
        """The owner's command; the answer is typed in a terminal, None closes it."""
        if answer is None:
            return self.tool("publish", **options)
        master, slave = pty.openpty()
        try:
            os.write(master, answer.encode() + b"\n")
            return self.tool("publish", stdin=slave, **options)
        finally:
            os.close(master)
            os.close(slave)

    def note(self, *args):
        self.expect(self.tool("note", *args), 0)

    # --- What the night, the reviewers and the pass leave ---

    def edition(self, commit):
        """The edition of a commit, as the night built it."""
        output = Path(tempfile.mkdtemp(dir=self.tmp)) / "edition"
        output.mkdir()
        before = self.fakes / "calls.jsonl"
        kept = before.read_bytes() if before.exists() else b""
        subprocess.run([str(self.fakes / "build"), str(self.repo), commit, str(output)], check=True)
        before.write_bytes(kept)
        return output

    def try_record(self, judged, /, verdict="green", **changes):
        with open(self.pass_journal, "a", encoding="utf-8") as sink:
            sink.write(f"2026-01-02T03:04:05\t{judged}\t{verdict}\n")
        results = self.tmp / "results.json"
        results.write_text(json.dumps({"commit": judged, "verdict": verdict, "e2e_green": 12, "mac_replay": "green",
                                       "reserves": [], **changes}), encoding="utf-8")
        return self.tool("record", "--results", results, "--edition", self.edition(judged))

    def record(self, commit, **changes):
        self.expect(self.try_record(commit, **changes), 0)

    def record_files(self):
        return {p: p.read_bytes() for p in self.records.rglob("*") if p.is_file()} if self.records.exists() else {}

    def audit(self, commit, scope=SCOPE):
        self.note("audit", "--commit", commit, "--scope", *scope, "--edition", self.edition(commit))

    def review(self, start, end, *more):
        self.note("review", "--from", start, "--to", end, *more)

    def ready(self, files=None, **changes):
        """Lay, audit the start, then one more commit, reviewed and green: the candidate."""
        self.lay()
        self.audit(self.start)
        candidate = self.commit(files or {"app/bikes.py": "BIKES = 4\n"})
        self.review(self.start, candidate)
        self.record(candidate, **changes)
        self.forget_calls()
        return candidate

    # --- What is seen ---

    def forget_calls(self):
        (self.fakes / "calls.jsonl").write_text("", encoding="utf-8")

    def calls(self, program=None, command=None):
        path = self.fakes / "calls.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
        return [r for r in rows if program in (None, r["program"]) and command in (None, r["command"])]

    def public_pushes(self):
        return [call for call in self.calls("git", "push") if call["public"]]

    def releases(self):
        return json.loads((self.fakes / "world.json").read_text(encoding="utf-8"))["releases"]

    def refs(self, folder):
        return self.git(folder, "for-each-ref", "--format=%(refname) %(objectname)")

    def outside_state(self):
        """Everything a publication may change outside its own files."""
        return {"public": self.refs(self.public_remote), "private": self.refs(self.private_remote), "releases": self.releases(),
                "copy refs": "\n".join(r for r in self.refs(self.copy).splitlines() if "refs/remotes/" not in r),
                "copy": self.git(self.copy, "status", "--porcelain", "--ignored"), "repo": self.git(self.repo, "tag", "-l")}

    @staticmethod
    def files_of(folder):
        return {str(p.relative_to(folder)): (hashlib.sha256(p.read_bytes()).hexdigest(), os.access(p, os.X_OK))
                for p in Path(folder).rglob("*") if p.is_file() and ".git" not in p.relative_to(folder).parts}

    def expect(self, done, code, *texts):
        self.assertEqual(done.returncode, code, done.all)
        for text in texts:
            self.assertIn(text, done.all)

    def expect_not_ready(self, *texts):
        done = self.dry_run()
        self.expect(done, 78, "not publishable: ", *texts)
        return done

    def expect_candidate(self, commit):
        done = self.dry_run()
        self.expect(done, 0)
        self.assertEqual(done.stdout.strip().splitlines()[-1], f"publishable: {commit}")

    def closed_window(self):
        """Opening hours that do not hold the present time."""
        early = datetime.datetime.now().hour < 12
        return {"from": "20:00", "to": "21:00"} if early else {"from": "01:00", "to": "02:00"}
