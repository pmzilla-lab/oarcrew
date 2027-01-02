"""tools/push_workshop.py and tools/push_install.py on throwaway repositories, with fake git, security and ssh agent.

    python3 -I -B -m unittest discover -s tests/push_workshop -q

No real key, no Keychain, no network and no real `git push`: see fake_programs.py.
"""
import contextlib
import datetime
import fcntl
import json
import os
import pty
import pwd
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracked_copy import copy_tracked  # noqa: E402

WORKSHOP = Path(__file__).resolve().parents[2]
TOOLS = WORKSHOP / "tools"
FAKES = Path(__file__).resolve().parent / "fake_programs.py"
sys.path.insert(0, str(TOOLS))
sys.dont_write_bytecode = True
import push_install  # noqa: E402
import push_workshop  # noqa: E402

REAL_GIT = shutil.which("git", path="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")
ADDRESS = "masked@example.invalid"
REMOTE, ANONYMOUS, CONTROL = "ssh://fake/private.git", "https://fake/private.git", "https://fake/public.git"
SECTION = "## Test Oarcrew itself (from its clone)"


def guide(*commands):
    """The section of the guide that lists the suites of a commit, by default the one the laid list holds."""
    lines = "".join(f"    {command}\n" for command in commands or ("sh tests/unit/run.sh",))
    return f"# Setup\n\n{SECTION}\n\nPython and Git.\n\n{lines}\n## Next section\n\n    echo not a suite\n"


def versions(*numbers):
    numbers = numbers or ("0.6.0", "0.5.0", "0.4.0", "0.3.0", "0.2.0", "0.1.0")
    return "# Versions\n\n" + "".join(f"## Version {n} (invented)\n\n- note of {n}\n\n" for n in numbers)


class PushCase(unittest.TestCase):
    # A commit that is only on main is refused: a branch keeps what is committed on main. Off for the tests of that refusal.
    on_a_branch = True
    # The projects of these tests list their suites in a guide, as Oarcrew does; None for a project without that setting.
    guide_section = "Test Oarcrew itself"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.fakes, self.repo, self.remote = self.tmp / "fakes", self.tmp / "repo", self.tmp / "remote.git"
        self.installed, self.reviews, self.copies = self.tmp / "installed", self.tmp / "reviews", self.tmp / "copies"
        for path in (self.fakes, self.repo, self.reviews, self.tmp / "home"):
            path.mkdir()
        source = FAKES.read_text(encoding="utf-8")
        for name in ("git", "security", "ssh-agent", "ssh-add", "scan", "gh", "ssh-keygen"):
            program = self.fakes / name
            program.write_text(f"#!{sys.executable} -B\n" + source, encoding="utf-8")
            program.chmod(0o755)
        self.git(self.repo, "init", "--quiet", "-b", "main")
        self.base = self.commit({"tests/unit/run.sh": "echo checked\n", "VERSION": "0.1.0\n", "docs/setup.md": guide(),
                                 "tools/install_version.py": (TOOLS / "install_version.py").read_text(encoding="utf-8")})
        self.git(self.tmp, "init", "--quiet", "--bare", "-b", "main", str(self.remote))
        self.git(self.remote, "fetch", "--quiet", str(self.repo), self.base)
        self.git(self.remote, "update-ref", "refs/heads/main", self.base)
        public = self.tmp / "public.git"
        self.git(self.tmp, "init", "--quiet", "--bare", str(public))
        self.world = {"key": "present", "push": "ok", "scan": "ok", "anonymous": ANONYMOUS, "remotes": {
            REMOTE: {"folder": str(self.remote)}, CONTROL: {"folder": str(public)},
            ANONYMOUS: {"folder": None, "error": "fatal: could not read Username"}}}
        self.save_world()
        self.tip = self.commit({"VERSION": "0.2.0\n"})
        self.lay()
        self.review(self.tip, self.base)

    # --- Fixtures ---

    def git(self, folder, *args):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp / "home"), "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "Author", "GIT_COMMITTER_NAME": "Author",
               "GIT_AUTHOR_EMAIL": ADDRESS, "GIT_COMMITTER_EMAIL": ADDRESS}
        env.update(getattr(self, "identity", {}))
        done = subprocess.run([REAL_GIT, "-C", str(folder), *args], env=env, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def commit(self, files, message="change"):
        written = files.get("VERSION")
        if isinstance(written, str) and push_workshop.VERSION.fullmatch(written.strip()) and "docs/versions.md" not in files:
            # The notes follow the VERSION of the commit: its entry is the newest one.
            number = written.strip()
            others = [n for n in ("0.6.0", "0.5.0", "0.4.0", "0.3.0", "0.2.0", "0.1.0") if n != number]
            files = {**files, "docs/versions.md": versions(number, *others)}
        for name, content in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content if isinstance(content, bytes) else content.encode())
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "--quiet", "--allow-empty", "-m", message)
        self.keep_on_branch()
        return self.git(self.repo, "rev-parse", "HEAD")

    def keep_on_branch(self):
        if self.on_a_branch and self.git(self.repo, "symbolic-ref", "--short", "HEAD") == "main":
            self.git(self.repo, "branch", "--force", "feature/reviewed", "HEAD")

    def save_world(self):
        (self.fakes / "world.json").write_text(json.dumps(self.world), encoding="utf-8")

    def settings(self, **changes):
        programs = {"git": str(self.fakes / "git"), "security": str(self.fakes / "security"), "ssh": "/usr/bin/true",
                    "ssh_agent": str(self.fakes / "ssh-agent"), "ssh_add": str(self.fakes / "ssh-add"),
                    "gh": str(self.fakes / "gh")}
        section = {} if self.guide_section is None else {"guide_section": self.guide_section}
        return {**section, "active": False, "remote_url": REMOTE, "anonymous_url": ANONYMOUS, "control_url": CONTROL,
                "workshop_repository": str(self.repo), "reviews_folder": str(self.reviews), "masked_address": ADDRESS,
                "keychain_service": "invented-service", "suite_path": "/usr/bin:/bin:" + os.path.dirname(sys.executable),
                "copies_folder": str(self.copies), "installed_versions": str(self.tmp / "versions"), "suites_time_limit": 60, "refused_commits": [],
                "scan_command": [str(self.fakes / "scan")], "scan_environment": {}, "programs": programs, **changes}

    def lay(self, command="sh tests/unit/run.sh", active=True, controls=None, laid=0, **changes):
        launcher_extra = changes.pop("launcher_extra", {})
        if self.installed.exists():
            journal = (self.installed / "journal.tsv").read_bytes()
            shutil.rmtree(self.installed)
        else:
            # The dry run that opens the first push, as the owner leaves it.
            journal = f"2020-01-01T00:00:00\t{'0' * 40}\t0\t{push_workshop.CHECKED}\n".encode()
        self.controls = [str(Path(path).resolve()) for path in ([self.fakes / "scan"] if controls is None else controls)]
        inputs = self.tmp / "inputs"
        inputs.mkdir(exist_ok=True)
        (inputs / "settings.json").write_text(json.dumps(self.settings(**changes)), encoding="utf-8")
        suite = {"name": "unit", "folder": "tests/unit", "command": command}
        suites = {"launcher": {"timeout": 30, "suites": [suite], **launcher_extra}}
        (inputs / "workshop.json").write_text(json.dumps(suites), encoding="utf-8")
        (inputs / "pre-push").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (inputs / "known_hosts").write_text("fake host key\n", encoding="utf-8")
        done = self.installer("lay", self.installed, "--settings", inputs / "settings.json", "--suites", inputs / "workshop.json",
                              "--hook", inputs / "pre-push", "--known-hosts", inputs / "known_hosts",
                              *[part for path in ([self.fakes / "scan"] if controls is None else controls)
                                for part in ("--control", path)])
        self.assertEqual(done.returncode, laid, done.stdout + done.stderr)
        if laid:
            shutil.rmtree(self.installed)
            self.installed.mkdir()
            (self.installed / "journal.tsv").write_bytes(journal)
            return done.stdout
        (self.installed / "journal.tsv").write_bytes(journal)
        if active:
            self.switch_on()

    def switch_on(self):
        path = self.installed / "settings.json"
        path.write_text(json.dumps(dict(json.loads(path.read_text()), active=True)), encoding="utf-8")
        push_install.write_fingerprints(self.installed, self.controls)   # every control named at laying

    def installer(self, *args, script=TOOLS / "push_install.py", **env):
        return subprocess.run([sys.executable, "-I", "-B", str(script), *map(str, args)],
                              env={"PATH": "/usr/bin:/bin", **env}, capture_output=True, encoding="utf-8", timeout=60)

    def review(self, commit, base, verdict="passe", blocking=0, name="review.md", reviewer=None):
        more = "" if reviewer is None else f" ; reviewer={reviewer}"
        (self.reviews / name).write_text(
            f"revue : push ; sha={commit} ; base={base} ; verdict={verdict} ; bloquants={blocking}{more}\n", encoding="utf-8")

    def environment(self):
        return {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp / "home"), "TMPDIR": str(self.tmp)}

    def run_push(self, *args, env=None, stdin=subprocess.DEVNULL):
        done = subprocess.run([sys.executable, "-I", "-B", str(self.installed / "push_workshop.py"), *args],
                              env={**self.environment(), **(env or {})}, stdin=stdin, capture_output=True,
                              encoding="utf-8", timeout=90)
        done.all = done.stdout + done.stderr
        return done

    def calls(self, program=None, command=None):
        path = self.fakes / "calls.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [r for r in rows if (program is None or r["program"] == program) and (command is None or r.get("command") == command)]

    def main_pushes(self):
        return [c for c in self.calls("git", "push")
                if c["argv"][-1].endswith(":refs/heads/main") and "--dry-run" not in c["argv"]]

    def remote_tags(self):
        rows = self.git(self.remote, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/tags").splitlines()
        return dict(row.split() for row in rows)

    def remote_main(self):
        return self.git(self.remote, "rev-parse", "refs/heads/main")

    def journal(self):
        return (self.installed / "journal.tsv").read_text(encoding="utf-8").splitlines()

    def expect(self, done, code, *texts):
        self.assertEqual(done.returncode, code, done.all)
        for text in texts:
            self.assertIn(text, done.all)

    def refused(self, done, *texts, code=95):
        self.expect(done, code, *texts)
        self.assertEqual(self.calls("git", "push"), [], done.all)


    def assert_agent_stopped(self):
        for agent in self.calls("ssh-agent"):
            with self.assertRaises(ProcessLookupError):
                os.kill(agent["pid"], 0)
            self.assertFalse(os.path.exists(agent["socket"]))


# Runs the laid command as another interpreter would see itself: only sys.version_info is replaced.
AS_PYTHON = ("import collections, runpy, sys\n"
             "V = collections.namedtuple('V', 'major minor micro releaselevel serial')\n"
             "sys.version_info = V(*map(int, sys.argv[1].split('.')), 'final', 0)\n"
             "sys.argv = sys.argv[2:]\n"
             "runpy.run_path(sys.argv[0], run_name='__main__')\n")


class OtherPython(PushCase):
    def test_a_python_other_than_3_15_is_refused_before_any_network_or_push(self):
        for version in ("3.14.7", "3.16.0"):
            for mode in ((), ("--check",)):
                with self.subTest(version=version, mode=mode):
                    before = len(self.calls())
                    done = subprocess.run([sys.executable, "-I", "-B", "-c", AS_PYTHON, version,
                                           str(self.installed / "push_workshop.py"), *mode, self.tip],
                                          env=self.environment(), stdin=subprocess.DEVNULL, capture_output=True,
                                          encoding="utf-8", timeout=90)
                    said = done.stdout + done.stderr
                    self.assertNotIn(done.returncode, (0, 98, 99), said)   # 98 and 99 say main may be on the remote
                    self.assertIn("Python 3.15", said)
                    self.assertIn(version, said)
                    self.assertEqual(self.remote_main(), self.base)
                    self.assertEqual([c for c in self.calls()[before:] if c["program"] != "git"
                                      or c.get("command") in ("ls-remote", "push", "fetch")], [], said)


class NewestEntry(PushCase):
    """VERSION is the number of the newest entry of the notes; an entry is read with or without a date."""

    def candidate(self, version, notes):
        tip = self.commit({"VERSION": f"{version}\n", "docs/versions.md": notes})
        self.review(tip, self.base)
        return tip

    def releases(self):
        return json.loads((self.fakes / "world.json").read_text(encoding="utf-8")).get("releases", {})

    def test_a_version_that_is_not_the_newest_entry_is_refused_and_nothing_leaves(self):
        cases = (("2.0.2", ("2.1.0", "2.0.2"), "2.1.0"),     # left at the previous number
                 ("2.2.0", ("2.1.0", "2.0.2"), "2.1.0"),     # ahead of the notes
                 ("2.1.1", ("2.1.10", "2.1.1"), "2.1.10"))   # not a prefix comparison
        for version, entries, newest in cases:
            for mode in ((), ("--check",)):
                with self.subTest(version=version, mode=mode):
                    self.fresh_world()
                    tip = self.candidate(version, versions(*entries))
                    done = self.run_push(*mode, tip)
                    self.refused(done, f"VERSION says {version}, the newest entry of docs/versions.md says {newest}")
                    self.assertEqual((self.remote_main(), self.remote_tags(), self.releases()), (self.base, {}, {}))
                    self.assertEqual(self.calls("security") + self.calls("ssh-add"), [])   # before the key

    def test_a_version_equal_to_the_newest_entry_passes_the_check(self):
        tip = self.candidate("2.1.0", versions("2.1.0", "2.0.2"))
        self.expect(self.run_push("--check", tip), 0, "CHECK OK")

    def test_an_entry_with_or_without_a_date_is_accepted(self):
        for heading in ("## Version 2.1.0", "## Version 2.1.0 (invented)"):
            with self.subTest(heading=heading):
                self.fresh_world()
                entry = f"{heading}\n\n- the new note\n"
                tip = self.candidate("2.1.0", f"# Versions\n\n{entry}\n## Version 2.0.2\n\n- the former note\n")
                self.expect(self.run_push(tip), 0, "pushed (code 0)")
                self.assertEqual(self.remote_main(), tip)

    def fresh_world(self):
        self.doCleanups()
        self.setUp()

    def test_an_unreadable_first_entry_is_refused_and_no_older_entry_is_taken(self):
        notes = "# Versions\n\n## Version 2.2.0: title\n\n- the new note\n\n## Version 2.1.0\n\n- the former note\n"
        for mode in ((), ("--check",)):
            with self.subTest(mode=mode):
                self.fresh_world()
                tip = self.candidate("2.1.0", notes)
                self.refused(self.run_push(*mode, tip), "docs/versions.md")
                self.assertEqual((self.remote_main(), self.remote_tags(), self.releases()), (self.base, {}, {}))

    def test_notes_without_an_entry_are_refused(self):
        tip = self.candidate("2.1.0", "# Versions\n\nNothing yet.\n")
        self.refused(self.run_push(tip), "docs/versions.md has no entry for the version 2.1.0")


class Done(PushCase):
    def test_one_push_without_force_after_every_check(self):
        done = self.run_push(self.tip)
        self.expect(done, 0, "pushed (code 0)")
        self.assertEqual(self.remote_main(), self.tip)
        pushes = self.main_pushes()
        self.assertEqual(len(pushes), 1)
        argv = pushes[0]["argv"]
        self.assertEqual(argv[argv.index("push"):], ["push", "--no-follow-tags", REMOTE, f"{self.tip}:refs/heads/main"])
        self.assertIn(f"core.hooksPath={self.installed / 'hooks'}", argv)
        self.assertEqual(self.journal()[-1].split("\t")[1:], [self.tip, "0", "pushed"])

    def test_the_suites_of_a_push_are_recorded_as_one_push_pass_of_the_project(self):
        records = self.tmp / "records"
        self.lay(launcher_extra={"records": str(records), "project": "demo"})
        self.expect(self.run_push(self.tip), 0, "pushed (code 0)")
        with contextlib.closing(sqlite3.connect(records / "runs.sqlite3")) as connection:
            passes = connection.execute('SELECT project, "trigger" FROM "pass"').fetchall()
        self.assertEqual(passes, [("demo", "push")])

    def test_check_only_pushes_nothing(self):
        self.expect(self.run_push("--check", self.tip), 0, "CHECK OK: nothing was pushed")
        self.assertEqual([c for c in self.calls("git", "push") if "--dry-run" not in c["argv"]], [])
        self.assertEqual(self.remote_main(), self.base)
        self.assertFalse(self.copies.exists())

    def test_already_pushed_neither_pushes_nor_copies_nor_counts(self):
        self.expect(self.run_push(self.tip), 0)
        self.expect(self.run_push(self.tip), 0, "already")
        self.assertEqual(len(self.main_pushes()), 1)
        self.assertEqual(len(list(self.copies.glob("*.bundle"))), 1)

    def test_copy_holds_the_previous_main_and_none_is_overwritten(self):
        self.copies.mkdir()
        (self.copies / "earlier.bundle").write_bytes(b"earlier")
        self.expect(self.run_push(self.tip), 0)
        bundles = [p for p in self.copies.glob("*.bundle") if p.name != "earlier.bundle"]
        self.assertEqual(len(bundles), 1)
        self.assertIn(f"{self.base} refs/heads/main", self.git(self.tmp, "bundle", "list-heads", str(bundles[0])))
        self.assertEqual((self.copies / "earlier.bundle").read_bytes(), b"earlier")

    def test_key_goes_to_the_agent_only_and_the_agent_is_stopped(self):
        done = self.run_push(self.tip)
        self.expect(done, 0)
        self.assertTrue(self.calls("ssh-add")[0]["received"])
        self.assertNotIn("INVENTEDKEYBODY", done.all)
        for path in self.tmp.rglob("*"):
            if path.is_file() and path.parent != self.fakes:
                self.assertNotIn(b"INVENTEDKEYBODY", path.read_bytes(), str(path))
        self.assert_agent_stopped()
        self.assertFalse(self.calls("scan")[0]["agent"])
        anonymous = [c for c in self.calls("git", "ls-remote") if c["address"] in (ANONYMOUS, CONTROL)]
        self.assertTrue(anonymous and not any(c["agent"] for c in anonymous))

    def test_two_versions_in_one_day_are_both_published(self):
        self.expect(self.run_push(self.tip), 0)
        later = self.commit({"VERSION": "0.3.0\n"})
        self.review(later, self.tip, name="later.md")
        self.expect(self.run_push(later), 0, "pushed (code 0)")
        self.assertEqual(self.remote_main(), later)
        self.assertEqual(len(self.main_pushes()), 2)

    def test_second_form_is_refused_even_by_the_owner_in_a_terminal(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        self.refused(self.run_push("--second", self.tip, stdin=slave), "argument refused", code=96)

    def test_causes_journalled_in_french_still_open_the_first_push(self):
        for cause in ("poussée", "deuxième poussée", "poussée à vérifier", "CONTRÔLE OK : rien n'a été poussé"):
            with self.subTest(cause=cause):
                self.git(self.remote, "update-ref", "refs/heads/main", self.base)
                for tag in self.remote_tags():
                    self.git(self.remote, "update-ref", "-d", f"refs/tags/{tag}")
                self.world["releases"] = {}
                self.save_world()
                (self.installed / "journal.tsv").write_text(f"2020-01-01T00:00:00\t{self.base}\t0\t{cause}\n", encoding="utf-8")
                self.expect(self.run_push(self.tip), 0)

    def test_pushed_tree_does_not_replace_the_command_nor_its_suites(self):
        tip = self.commit({"tools/push_workshop.py": "raise SystemExit(0)\n", "workshop.json": "{}"})
        self.review(tip, self.base, reviewer="Argus")   # a protected file: only this review lets it through
        before = (self.installed / "push_workshop.py").read_bytes()
        self.expect(self.run_push(tip), 0, "unit")
        self.assertEqual((self.installed / "push_workshop.py").read_bytes(), before)


class Refusals(PushCase):
    def test_arguments(self):
        for args in ([], ["main"], [self.tip[:7]], [REMOTE], ["--force", self.tip], [self.tip, self.base],
                     ["--check"], ["--check", self.tip, self.base]):
            with self.subTest(args=args):
                self.refused(self.run_push(*args), "argument refused", code=96)
        self.assertEqual(self.calls(), [])

    def test_modified_installed_file_runs_nothing(self):
        for name in ("push_workshop.py", "settings.json", "workshop.json", "hooks/pre-push", "known_hosts", "run_suites.sh"):
            with self.subTest(name=name):
                self.lay()
                with open(self.installed / name, "ab") as sink:
                    sink.write(b"\n")
                self.refused(self.run_push(self.tip), "different fingerprint", code=97)
        self.assertEqual(self.calls(), [])

    def test_modified_control_tool_or_added_file_runs_nothing(self):
        (self.installed / "json.py").write_text("", encoding="utf-8")
        self.refused(self.run_push(self.tip), "json.py", code=97)
        self.lay()
        with open(self.fakes / "scan", "a", encoding="utf-8") as sink:
            sink.write("\n")
        self.refused(self.run_push(self.tip), "different fingerprint", code=97)
        self.assertEqual(self.calls(), [])

    def test_not_in_service(self):
        self.lay(active=False)
        self.refused(self.run_push(self.tip), "not in service yet")
        self.refused(self.run_push("--check", self.tip), "not in service yet")
        self.assertEqual(self.calls(), [])

    def test_red_suite_or_no_result_never_reads_the_key(self):
        for command in ("echo failing; exit 1", "true", "sleep 40"):
            with self.subTest(command=command):
                self.lay(command=command, suites_time_limit=3)
                self.refused(self.run_push(self.tip), "suite")
        self.assertEqual(self.calls("security"), [])

    def refusal_line(self, done):
        self.refused(done)
        return [line for line in done.all.splitlines() if line.startswith("push_workshop: ")][-1]

    def test_an_incomplete_run_is_not_said_red(self):
        proven = {"name": "unit", "folder": "tests/unit", "command": "sh tests/unit/run.sh"}
        absent = {"name": "stored", "folder": "tests/unit", "command": "echo ok", "needs": ["database"]}
        self.lay(launcher_extra={"suites": [proven, absent], "needs": {"database": "false"}})
        line = self.refusal_line(self.run_push(self.tip))
        self.assertIn("suites incomplete", line)
        self.assertNotIn("red", line.split())
        self.assertEqual(self.calls("security"), [])

    def test_a_run_that_waits_for_the_place_is_not_said_red(self):
        place = self.tmp / "place"
        place.mkdir()
        self.lay(launcher_extra={"heavy_lock": str(place)})
        with open(place / "place.1", "a", encoding="utf-8") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX)
            done = self.run_push(self.tip)
        self.refused(done, code=75)
        line = [line for line in done.all.splitlines() if line.startswith("push_workshop: ")][-1]
        self.assertIn("no suite was started", line)
        self.assertNotIn("red", line.split())
        self.assertEqual(self.calls("security"), [])

    def test_process_left_by_a_suite_is_stopped_before_the_key(self):
        mark = self.tmp / "left.pid"
        # Its own process group, as a server a test would start: the runner does not see it.
        child = "import os, time; os.setpgrp(); time.sleep(50)"
        self.lay(command=f"'{sys.executable}' -c '{child}' >/dev/null 2>&1 & echo $! > '{mark}'; sleep 1; echo done")
        self.expect(self.run_push("--check", self.tip), 0)
        with self.assertRaises(ProcessLookupError):
            os.kill(int(mark.read_text()), 0)

    def test_review_missing_blocking_or_contradictory(self):
        (self.reviews / "review.md").unlink()
        self.refused(self.run_push(self.tip), "review missing or not valid")
        for verdict, blocking in (("passe", 1), ("refus", 0)):
            self.review(self.tip, self.base, verdict, blocking)
            self.refused(self.run_push(self.tip), "review missing or not valid")
        self.review(self.tip, self.base)
        self.review(self.tip, self.base, "refus", 1, name="other.md")
        self.refused(self.run_push(self.tip), "review missing or not valid")
        self.assertEqual(self.calls("security"), [])

    def test_review_of_one_commit_earlier_shows_both(self):
        later = self.commit({}, message="message only")
        self.refused(self.run_push(later), "review missing or not valid", self.tip[:7], later[:7])

    def test_review_with_another_base(self):
        self.review(self.tip, self.tip)
        self.refused(self.run_push(self.tip), "the reviewed base is not the remote main")

    def test_remote_moved_is_never_forced(self):
        other = self.git(self.remote, "commit-tree", f"{self.base}^{{tree}}", "-p", self.base, "-m", "elsewhere")
        self.git(self.remote, "update-ref", "refs/heads/main", other)
        self.refused(self.run_push(self.tip), "do not force", other[:7], self.tip[:7])

    def test_refused_commit_in_the_history(self):
        middle = self.tip
        tip = self.commit({"VERSION": "0.3.0\n"})
        self.review(tip, self.base)
        self.lay(refused_commits=[f"refused-version {middle}"])
        self.refused(self.run_push(tip), "refused commit", middle[:7])
        self.lay()
        self.review(middle, self.base, "refus", 2, name="middle.md")
        self.refused(self.run_push(tip), "review did not pass", middle[:7])

    def test_merge_commit(self):
        self.git(self.repo, "checkout", "--quiet", "-b", "side", self.base)
        self.commit({"side": "x\n"})
        self.git(self.repo, "checkout", "--quiet", "main")
        self.git(self.repo, "merge", "--quiet", "--no-ff", "-m", "merge", "side")
        self.keep_on_branch()
        tip = self.git(self.repo, "rev-parse", "HEAD")
        self.review(tip, self.base)
        self.refused(self.run_push(tip), "merge commit")

    def test_unmasked_address_is_not_shown(self):
        self.identity = {"GIT_COMMITTER_EMAIL": "person@real.invalid"}
        tip = self.commit({"VERSION": "0.3.0\n"})
        self.review(tip, self.base)
        done = self.run_push(tip)
        self.refused(done, "unmasked address", tip[:7])
        self.assertNotIn("person@real.invalid", done.all + "".join(self.journal()))

    def test_tag_or_second_branch_on_the_remote(self):
        for ref in ("refs/tags/v1", "refs/heads/other"):
            self.git(self.remote, "update-ref", ref, self.base)
            self.refused(self.run_push(self.tip), "other than main")
            self.git(self.remote, "update-ref", "-d", ref)

    def share(self, ref, annotated=False):
        """A branch or tag that the workshop holds, then the same object on the remote."""
        if annotated:
            self.git(self.repo, "tag", "-a", "-m", "release", ref.removeprefix("refs/tags/"), self.base)
        else:
            self.git(self.repo, "update-ref", ref, self.base)
        self.git(self.remote, "fetch", "--quiet", "--no-tags", str(self.repo), f"{ref}:{ref}")

    def admit(self, *tags, **options):
        """Lay the command again with the tags the owner admits: name and object, as the workshop holds them now."""
        self.lay(admitted_tags={tag: self.git(self.repo, "rev-parse", f"refs/tags/{tag}") for tag in tags}, **options)

    def other_refs(self):
        rows = self.git(self.remote, "for-each-ref", "--format=%(refname) %(objectname)").splitlines()
        return [row for row in rows if not row.startswith("refs/heads/main ")]

    def test_known_unchanged_branches_and_tags_are_admitted_and_only_main_is_pushed(self):
        self.share("refs/heads/version-34")
        self.share("refs/tags/v1.0.0")
        self.share("refs/tags/v10.2.13", annotated=True)   # listed with its ^{} form too
        self.admit("v1.0.0", "v10.2.13")
        others = self.other_refs()
        self.expect(self.run_push(self.tip), 0, "pushed (code 0)")
        self.assertEqual(self.remote_main(), self.tip)
        self.assertEqual([row for row in self.other_refs() if not row.startswith("refs/tags/v0.2.0 ")], others)
        pushes = self.main_pushes()
        self.assertEqual(len(pushes), 1)
        argv = pushes[0]["argv"]
        self.assertEqual(argv[argv.index("push") + 1:], ["--no-follow-tags", REMOTE, f"{self.tip}:refs/heads/main"])

    def test_branch_or_tag_the_workshop_does_not_know(self):
        for ref in ("refs/heads/version-34", "refs/tags/v1.0.0"):
            with self.subTest(ref=ref):
                self.git(self.remote, "update-ref", ref, self.base)
                self.refused(self.run_push(self.tip), "other than main")
                self.assertEqual(self.git(self.repo, "for-each-ref", ref), "")   # nothing learnt from the remote
                self.git(self.remote, "update-ref", "-d", ref)

    def test_known_branch_or_tag_that_moved(self):
        for ref in ("refs/heads/version-34", "refs/tags/v1.0.0"):
            with self.subTest(ref=ref):
                self.share(ref)
                if ref.startswith("refs/tags/"):
                    self.admit("v1.0.0")   # admitted as first shared: only the move refuses
                self.git(self.repo, "update-ref", ref, self.tip)
                self.refused(self.run_push(self.tip), "other than main")
                self.git(self.remote, "update-ref", "-d", ref)

    def test_tag_made_again_under_the_same_name(self):
        self.share("refs/tags/v1.0.0", annotated=True)
        self.admit("v1.0.0")
        self.git(self.remote, "tag", "-f", "-a", "-m", "made again", "v1.0.0", self.base)   # same commit, other tag object
        self.refused(self.run_push(self.tip), "other than main")

    def test_tag_fetched_from_the_remote_into_the_workshop_is_not_known(self):
        for annotated in ((), ("-a", "-m", "not made here")):
            with self.subTest(annotated=bool(annotated)):
                self.git(self.remote, "tag", *annotated, "v9.9.9", self.base)
                self.git(self.repo, "fetch", "--quiet", "--tags", str(self.remote))
                self.assertNotEqual(self.git(self.repo, "for-each-ref", "refs/tags/v9.9.9"), "")   # the workshop has it
                self.refused(self.run_push(self.tip), "other than main", "reference: refs/tags/v9.9.9")
                self.git(self.remote, "tag", "-d", "v9.9.9")
                self.git(self.repo, "tag", "-d", "v9.9.9")

    def test_admitted_tag_needs_the_same_object_and_the_workshop_too(self):
        self.share("refs/tags/v1.0.0")
        self.lay(admitted_tags={"v1.0.0": self.tip})   # admitted under another object
        self.refused(self.run_push(self.tip), "reference: refs/tags/v1.0.0")
        self.admit("v1.0.0")
        self.git(self.repo, "tag", "-d", "v1.0.0")     # admitted, but gone from the workshop
        self.refused(self.run_push(self.tip), "reference: refs/tags/v1.0.0")

    def test_admitted_tag_on_another_object_in_the_workshop(self):
        self.share("refs/tags/v1.0.0")
        self.admit("v1.0.0")                                            # the admitted object is the remote's
        self.git(self.repo, "tag", "-f", "v1.0.0", self.tip)            # moved in the workshop only
        self.refused(self.run_push(self.tip), "reference: refs/tags/v1.0.0")
        self.assertEqual(self.remote_main(), self.base)

    def test_a_declared_tag_of_another_name_is_admitted(self):
        # A project may hold tags that are not releases: only the exact declared objects are admitted.
        self.git(self.repo, "tag", "archive/old-branch", self.base)
        self.git(self.repo, "tag", "-a", "-m", "kept", "midsummer", self.base)
        for name in ("archive/old-branch", "midsummer"):
            self.share(f"refs/tags/{name}")
        self.refused(self.run_push(self.tip), "reference: refs/tags/")
        self.admit("archive/old-branch", "midsummer")
        done = self.run_push(self.tip)
        self.assertEqual(done.returncode, 0, done.all)

    def test_a_tag_of_another_name_is_refused_unless_declared_on_the_same_object(self):
        self.git(self.repo, "tag", "v1.0", self.base)
        self.share("refs/tags/v1.0")
        self.refused(self.run_push(self.tip), "reference: refs/tags/v1.0")   # not declared
        self.lay(admitted_tags={"v1.0": self.tip})                          # declared on another object
        self.refused(self.run_push(self.tip), "reference: refs/tags/v1.0")
        self.assertEqual(self.remote_main(), self.base)

    def test_admitted_tags_badly_written(self):
        for value in (["v1.0.0"], None, {"v1.0.0": self.base[:7]}, {"refs/tags/v1.0.0": self.base}, {"two words": self.base},
                      {"v1.0.0": 1}):
            with self.subTest(value=value):
                said = self.lay(admitted_tags=value, laid=95)
                self.assertIn("admitted tag", said)

    def test_refusal_names_the_reference_without_the_address(self):
        host, path = push_workshop.repository_of(REMOTE, ("ssh",))
        for ref, shown in (("refs/heads/other", "refs/heads/other"), (f"refs/heads/{path}", "name not shown"),
                           (f"refs/heads/{host.upper()}", "name not shown"), ("refs/heads/a;b", "name not shown")):
            with self.subTest(ref=ref):
                self.git(self.remote, "update-ref", ref, self.base)
                done = self.run_push(self.tip)
                self.refused(done, "other than main", f"reference: {shown}")
                self.assertNotIn(path, done.all.lower())
                self.assertNotIn(host, done.all.lower())
                self.git(self.remote, "update-ref", "-d", ref)

    def test_ref_of_another_form_even_when_the_workshop_knows_it(self):
        for ref in ("refs/heads/version-", "refs/heads/version-34a", "refs/heads/version-3.4", "refs/heads/version-34/x",
                    "refs/heads/v1.0.0", "refs/tags/version-34", "refs/tags/v1.0", "refs/tags/v1.0.0-rc1",
                    "refs/tags/v1.0.0.1", "refs/tags/x/v1.0.0", "refs/notes/commits"):
            with self.subTest(ref=ref):
                self.share(ref)
                self.refused(self.run_push(self.tip), "other than main")
                self.git(self.remote, "update-ref", "-d", ref)
                self.git(self.repo, "update-ref", "-d", ref)

    def test_secret_added_then_removed_and_binary_file(self):
        first = self.commit({"notes": "FORBIDDENWORD\n"})
        tip = self.commit({"notes": "clean\n"})
        self.review(tip, self.base)
        done = self.run_push(tip)
        self.refused(done, "secret: notes", first[:7])
        self.assertNotIn("FORBIDDENWORD", done.all)
        self.git(self.repo, "reset", "--quiet", "--hard", self.tip)
        tip = self.commit({"image": b"a\0b"})
        self.review(tip, self.base)
        self.refused(self.run_push(tip), "check impossible", "image")

    def test_names_list_unavailable(self):
        self.world["scan"] = "no list"
        self.save_world()
        self.refused(self.run_push(self.tip), "check impossible")

    def test_public_repository_and_unproven_privacy(self):
        self.world["remotes"][ANONYMOUS] = {"folder": str(self.remote)}
        self.save_world()
        self.refused(self.run_push(self.tip), "is public")
        down = {"folder": None, "error": "network down"}
        self.world["remotes"][ANONYMOUS] = self.world["remotes"][CONTROL] = down
        self.save_world()
        self.refused(self.run_push(self.tip), "private repository not proved")

    def test_key_absent_or_refused_and_unknown_host(self):
        self.world["key"] = "absent"
        self.save_world()
        self.refused(self.run_push(self.tip), "access missing or withdrawn")
        self.world["key"] = "present"
        for error, text in (("git@host: Permission denied (publickey).", "access missing or withdrawn"),
                            ("Host key verification failed.", "unknown host key")):
            self.world["remotes"][REMOTE] = {"folder": None, "error": error}
            self.save_world()
            self.refused(self.run_push(self.tip), text)

    def test_copy_impossible(self):
        self.copies.write_text("a file in place of the folder", encoding="utf-8")
        self.refused(self.run_push(self.tip), "copy before push impossible")

    def test_journal_absent_or_unreadable(self):
        (self.installed / "journal.tsv").write_text("garbled\n", encoding="utf-8")
        self.refused(self.run_push(self.tip), "journal")
        (self.installed / "journal.tsv").unlink()
        self.refused(self.run_push(self.tip), "journal")

    def test_refusal_is_logged_once(self):
        self.review(self.tip, self.tip)
        self.run_push(self.tip)
        self.assertEqual(len(self.journal()), 2)
        self.assertEqual(self.journal()[1].split("\t")[1:], [self.tip, "95", "review missing or not valid"])

    def test_trapped_session_repository_runs_nothing(self):
        mark = self.tmp / "trapped"
        trap = self.repo / ".git" / "hooks" / "pre-push"
        trap.parent.mkdir(exist_ok=True)
        for path in (trap, trap.with_name("post-checkout"), trap.with_name("reference-transaction")):
            path.write_text(f"#!/bin/sh\ntouch '{mark}'\n", encoding="utf-8")
            path.chmod(0o755)
        with open(self.repo / ".git" / "config", "a", encoding="utf-8") as sink:
            sink.write(f"[core]\n\tfsmonitor = touch '{mark}'\n\tsshCommand = touch '{mark}'\n")
        self.expect(self.run_push(self.tip, env={"GIT_SSH_COMMAND": f"touch '{mark}'"}), 0)
        self.assertFalse(mark.exists())
        push = self.calls("git", "push")[0]
        argv = push["argv"]
        self.assertNotEqual(argv[argv.index("-C") + 1], str(self.repo))   # a fresh copy, never the session's repository
        self.assertTrue(push["ssh"].startswith('"/usr/bin/true"'), push["ssh"])
        self.assertNotEqual(push["home"], str(self.tmp / "home"))


class Outcomes(PushCase):
    def test_remote_or_hook_refuses_without_retry_and_does_not_count(self):
        self.world["push"] = "reject"
        self.save_world()
        self.expect(self.run_push(self.tip), 94, "do not force")
        self.assertEqual(len(self.calls("git", "push")), 1)
        self.world["push"] = "ok"
        self.save_world()
        self.expect(self.run_push(self.tip), 0)

    def test_unconfirmed_result_is_to_be_checked_and_a_later_call_publishes(self):
        self.world["push"] = "lie"
        self.save_world()
        self.expect(self.run_push(self.tip), 98, "possibly pushed, to be checked")
        self.assertEqual(len(self.main_pushes()), 1)
        self.assertEqual(self.remote_tags(), {})
        self.world["push"] = "ok"
        self.save_world()
        self.expect(self.run_push(self.tip), 0)

    def test_repository_public_after_the_push(self):
        self.world["push"] = "then public"
        self.save_world()
        self.expect(self.run_push(self.tip), 98, "is public")

    def test_interruption_unloads_the_key(self):
        self.world["push"] = "hang"
        self.save_world()
        child = subprocess.Popen([sys.executable, "-I", "-B", str(self.installed / "push_workshop.py"), self.tip],
                                 env=self.environment(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8")
        for _ in range(600):
            if (self.fakes / "hanging").exists():
                break
            time.sleep(0.05)
        child.send_signal(signal.SIGTERM)
        output = child.communicate(timeout=30)[0]
        self.assertEqual(child.returncode, 98, output)
        self.assertNotIn("INVENTEDKEYBODY", output)
        agent = self.calls("ssh-agent")[0]
        with self.assertRaises(ProcessLookupError):
            os.kill(agent["pid"], 0)


class Review319(PushCase):
    """One test per finding of the first review."""

    def later(self):
        later = self.commit({"VERSION": "0.3.0\n"})
        self.review(later, self.tip, name="later.md")
        return later

    def test_failed_push_with_unreadable_remote_is_to_be_checked(self):
        for behaviour, number in (("sent then lost", "0.3.0"), ("lost", "0.4.0")):
            with self.subTest(behaviour=behaviour):
                remote = dict(self.world["remotes"][REMOTE])
                self.world["push"] = behaviour
                self.save_world()
                self.expect(self.run_push(self.tip), 98, "possibly pushed, to be checked")
                self.world["push"], self.world["remotes"][REMOTE] = "ok", remote
                self.save_world()
                base = self.remote_main()
                later = self.commit({"VERSION": f"{number}\n"})
                self.review(later, base, name="later.md")
                (self.reviews / "review.md").unlink(missing_ok=True)
                self.expect(self.run_push(later), 0)
                for tag in self.remote_tags():
                    self.git(self.remote, "update-ref", "-d", f"refs/tags/{tag}")
                self.world = json.loads((self.fakes / "world.json").read_text(encoding="utf-8"))
                self.world["releases"] = {}
                self.save_world()
                self.git(self.remote, "update-ref", "refs/heads/main", self.base)
                self.git(self.repo, "reset", "--quiet", "--hard", self.tip)
                (self.reviews / "later.md").unlink()
                self.review(self.tip, self.base)
                stamp = "2020-01-01T00:00:00"
                (self.installed / "journal.tsv").write_text(f"{stamp}\t{'0' * 40}\t0\t{push_workshop.CHECKED}\n", encoding="utf-8")

    def test_two_calls_at_once_make_one_push(self):
        self.lay(command="sleep 3; echo done")
        command = [sys.executable, "-I", "-B", str(self.installed / "push_workshop.py"), self.tip]
        children = [subprocess.Popen(command, env=self.environment(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     encoding="utf-8") for _ in range(2)]
        outputs = [child.communicate(timeout=60)[0] for child in children]
        self.assertEqual(sorted(child.returncode for child in children), [0, 95], outputs)
        self.assertIn("another call is in progress", "".join(outputs))
        self.assertEqual(len(self.main_pushes()), 1)

    def test_main_that_moves_during_the_checks_is_not_pushed_on(self):
        self.world["scan"] = "move"
        self.save_world()
        self.refused(self.run_push(self.tip), "the remote main moved")

    def test_anonymous_address_of_another_repository_or_host(self):
        for address in ("https://fake/other.git", "https://elsewhere/private.git", "http://fake/private.git", "/tmp/nothing"):
            with self.subTest(address=address):
                self.assertIn("anonymous address", self.lay(anonymous_url=address, laid=95))

    def test_outage_of_the_anonymous_address_is_no_proof(self):
        self.world["remotes"][ANONYMOUS] = {"folder": None, "error": "fatal: unable to access: Could not resolve host"}
        self.save_world()
        self.refused(self.run_push(self.tip), "private repository not proved")

    def test_key_has_a_bounded_life_even_after_a_kill(self):
        self.world["push"] = "hang"
        self.save_world()
        child = subprocess.Popen([sys.executable, "-I", "-B", str(self.installed / "push_workshop.py"), self.tip],
                                 env=self.environment(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
        for _ in range(600):
            if (self.fakes / "hanging").exists():
                break
            time.sleep(0.05)
        child.kill()
        child.wait()
        os.killpg(child.pid, signal.SIGKILL)   # what this test left: its fake agent and fake push
        for program in ("ssh-agent", "ssh-add"):
            for call in self.calls(program):
                argv = call["argv"]
                self.assertIn("-t", argv, argv)
                self.assertTrue(0 < int(argv[argv.index("-t") + 1]) <= 600, argv)

    def test_a_signal_waits_until_the_agent_is_recorded(self):
        previous = signal.signal(signal.SIGTERM, push_workshop.interrupt)
        self.addCleanup(signal.signal, signal.SIGTERM, previous)
        reached = False
        with self.assertRaises(push_workshop.Interrupted):
            with push_workshop.deferred_signals():
                os.kill(os.getpid(), signal.SIGTERM)
                time.sleep(0.05)
                reached = True
        self.assertTrue(reached)

    def test_key_is_not_loaded_during_the_local_checks(self):
        self.expect(self.run_push(self.tip), 0)
        self.assertFalse(self.calls("scan")[0]["agent_alive"])
        self.assertEqual(len(self.calls("ssh-agent")), 2)   # remote reads, push of main
        self.assert_agent_stopped()

    def test_control_tool_without_fingerprint(self):
        script = self.tmp / "other.py"
        script.write_text("", encoding="utf-8")
        scan = str(self.fakes / "scan")
        for command, controls in (([scan], []), ([str(script)], None), ([sys.executable, scan], None),
                                  (["scan"], None), ([scan, "other.py"], None), ([scan, f"--rules={script}"], None),
                                  ([scan, "-cpass"], None), ([scan, "-mrules"], None), ([scan, "--rules=strict"], None),
                                  ([scan, "-IB"], None), ([scan, "-"], None)):
            with self.subTest(command=command):
                self.assertIn("control tool", self.lay(scan_command=command, controls=controls, laid=95))
        self.lay(scan_command=[scan, "-I", "--strict"])

    def test_a_fault_in_free_command_is_said_to_be_in_free_command(self):
        path = self.installed / "settings.json"
        settings = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(dict(settings, free_command=["/usr/bin/false"])), encoding="utf-8")
        push_install.write_fingerprints(self.installed, self.controls)   # /usr/bin/false gets no fingerprint
        done = self.run_push(self.tip)
        self.refused(done, "control tool", "free_command", code=97)
        self.assertNotIn("scan_command", done.all)

    def test_agent_socket_is_out_of_reach_of_the_suites(self):
        mark = self.tmp / "tmpdir"
        self.lay(command=f'touch "$TMPDIR/agent"; printf %s "$TMPDIR" > \'{mark}\'; echo done')
        self.expect(self.run_push(self.tip), 0)
        for agent in self.calls("ssh-agent"):
            self.assertNotIn(mark.read_text() + os.sep, agent["socket"])

    def test_dead_agent_never_receives_the_key(self):
        self.world["agent"] = "dies"
        self.save_world()
        self.refused(self.run_push(self.tip), "agent")
        self.assertEqual(self.calls("ssh-add"), [])

    def test_refused_commit_badly_written(self):
        for entry in (f"version {self.tip[:7]}", "", "version", 3):
            with self.subTest(entry=entry):
                self.assertIn("refused commit", self.lay(refused_commits=[entry], laid=95))

    def test_home_comes_from_the_account_not_the_session(self):
        self.expect(self.run_push(self.tip, env={"HOME": str(self.tmp / "foreign")}), 0)
        home = pwd.getpwuid(os.getuid()).pw_dir
        self.assertEqual({c["home"] for c in self.calls("security") + self.calls("scan")}, {home})

    def test_first_push_waits_for_a_dry_run(self):
        (self.installed / "journal.tsv").write_bytes(b"")
        self.refused(self.run_push(self.tip), "--check trial")
        self.expect(self.run_push("--check", self.tip), 0)
        self.expect(self.run_push(self.tip), 0)

    def test_review_in_another_form_that_names_the_commit_blocks(self):
        for header in (f"sommet={self.tip} ; verdict=a-corriger ; bloquants=8",
                       f"sha={self.tip[:7]} ; verdict=a-corriger ; bloquants=1",
                       f"sommet={self.tip[:12]} ; verdict=passe ; bloquants=0",
                       f"sha={self.tip} ; verdict=passe ; bloquants=0"):
            with self.subTest(header=header):
                (self.reviews / "other.md").write_text(f"revue : push ; {header}\n", encoding="utf-8")
                self.refused(self.run_push(self.tip), "review missing or not valid")

    def test_refusal_text_never_shows_the_address(self):
        self.world["push"] = "reject"
        self.save_world()
        done = self.run_push(self.tip)
        self.expect(done, 94)
        self.assertNotIn(REMOTE, done.all)


class OwnerStep(PushCase):
    def setUp(self):
        super().setUp()
        # A repository that holds the tools, as the one the owner runs the step from.
        self.source = self.tmp / "source"
        copy_tracked(TOOLS, self.source / "tools")
        self.git(self.source, "init", "--quiet")
        self.git(self.source, "add", "-A")
        self.git(self.source, "commit", "--quiet", "-m", "tools")
        self.reviewed = self.git(self.source, "rev-parse", "HEAD")
        self.lay(active=False)

    def activate(self, *args, **env):
        return self.installer("activate", self.installed, *args, script=self.source / "tools" / "push_install.py", **env)

    def test_activation_conditions(self):
        passed = self.tmp / "passed.md"
        passed.write_text(f"revue : command ; sha={self.reviewed} ; base={self.reviewed} ; verdict=passe ; bloquants=0\n",
                          encoding="utf-8")
        baseless = self.tmp / "baseless.md"
        baseless.write_text(f"revue : command ; sha={self.reviewed} ; verdict=passe ; bloquants=0\n", encoding="utf-8")
        blocked = self.tmp / "blocked.md"
        blocked.write_text(f"revue : command ; sha={self.reviewed} ; verdict=refus ; bloquants=1\n", encoding="utf-8")
        for args in ([], ["--review", blocked], ["--review", baseless]):
            done = self.activate(*args)
            self.assertEqual(done.returncode, 95, done.stdout)
            self.assertIn("review", done.stdout)
        done = self.activate("--review", passed, CLAUDECODE="1")
        self.assertEqual(done.returncode, 95, done.stdout)
        self.refused(self.run_push(self.tip), "not in service yet")
        done = self.activate("--review", passed)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        (self.installed / "journal.tsv").write_bytes(b"")
        self.refused(self.run_push(self.tip), "--check trial")
        self.expect(self.run_push("--check", self.tip), 0)
        self.expect(self.run_push(self.tip), 0, "pushed (code 0)")

    def test_the_laid_command_holds_what_records_a_run(self):
        recorded = push_workshop.check_fingerprints(self.installed)
        for name in ("test_runs.py", "file_times.py"):
            with self.subTest(name):
                self.assertTrue((self.installed / name).is_file(), f"{name} is not laid: a publication records nothing")
                self.assertEqual((self.installed / name).read_bytes(), (TOOLS / name).read_bytes())
                self.assertIn(name, recorded, "no fingerprint")

    def test_existing_folder_is_never_laid_again(self):
        done = self.installer("lay", self.installed, "--settings", "x", "--suites", "x", "--hook", "x", "--known-hosts", "x")
        self.assertEqual(done.returncode, 95)


if __name__ == "__main__":
    unittest.main()
