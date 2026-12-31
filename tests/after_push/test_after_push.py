"""The common end of a push (tools/after_push.py) and the body of a push step (tools/etapes/corps-poussee.zsh).

    python3 -I -B -m unittest discover -s tests/after_push -q

Throwaway repositories with a local bare remote, and a fake ticket service that only records its arguments. No network.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
ZSH = shutil.which("zsh") or "/bin/zsh"
MAIN_REF = "refs/remotes/origin/main"
# The tracker of tools/ticket_life.py, played by the fake command of tests/ticket_life.
TRACKER = WORKSHOP / "tests" / "ticket_life" / "fake_tracker.py"
ON_MAIN_OF_ONE = "ABC-1 one"   # a commit subject that carries the key of the ticket
SERVICE = """import sys
from pathlib import Path
log, action, key = sys.argv[1:]
with Path(log).open("a", encoding="utf-8") as stream:
    stream.write(f"{action} {key}\\n")
sys.exit(1 if key == "BROKEN-1" else 0)
"""


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        fakes = self.base / "fakes"
        fakes.mkdir()
        (fakes / "osascript").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (fakes / "osascript").chmod(0o755)
        self.env = {"PATH": f"{fakes}:{os.environ.get('PATH', '')}", "HOME": str(self.base), "LANG": "C.UTF-8", "TMPDIR": str(self.base),
                    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "A", "GIT_AUTHOR_EMAIL": "a@example.invalid",
                    "GIT_COMMITTER_NAME": "A", "GIT_COMMITTER_EMAIL": "a@example.invalid"}
        self.log = self.base / "service.log"
        service = self.base / "service.py"
        service.write_text(SERVICE, encoding="utf-8")
        self.repo = self.base / "project"
        self.git(self.base, "init", "--quiet", "--bare", "remote.git")
        self.git(self.base, "init", "--quiet", "-b", "main", "project")
        (self.repo / "tools").mkdir()
        for name in ("after_push.py", "workshop_settings.py"):
            shutil.copy(WORKSHOP / "tools" / name, self.repo / "tools" / name)
        command = [sys.executable, str(service), str(self.log)]
        (self.repo / "workshop.json").write_text(json.dumps({"after_push": {
            "main_ref": MAIN_REF, "close_ticket": [*command, "close"], "wait_ticket": [*command, "wait"]}}), encoding="utf-8")
        (self.repo / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
        self.commit(self.repo, "start")
        self.git(self.repo, "remote", "add", "origin", str(self.base / "remote.git"))
        self.git(self.repo, "push", "--quiet", "origin", "main")

    def git(self, folder, *args):
        return subprocess.run(["git", "-C", str(folder), *args], env=self.env, check=True, capture_output=True, text=True, timeout=30).stdout

    def commit(self, folder, name, message=None):
        (folder / f"{name}.txt").write_text(name, encoding="utf-8")
        self.git(folder, "add", "-A")
        self.git(folder, "commit", "--quiet", "-m", message or name)

    def worktree(self, branch, commit=True, push=False, message=None):
        path = self.base / f"wt {branch}"
        self.git(self.repo, "worktree", "add", "--quiet", "-b", branch, str(path))
        if commit:
            self.commit(path, branch, message)
        if push:
            self.git(self.repo, "push", "--quiet", "origin", f"{branch}:main")
        return path

    def run_tool(self, *args):
        return subprocess.run([sys.executable, "-I", str(self.repo / "tools" / "after_push.py"), *args], env=self.env, cwd=self.base,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=90)

    def calls(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def use_tracker(self):
        """Wire tools/ticket_life.py with its tracker, which holds ABC-1 in Code. The former commands stay in the settings."""
        self.tracker = self.base / "tracker"
        self.tracker.mkdir()
        ticket = {"number": 1, "title": "ABC-1 invented subject", "state": "open", "status": "Code", "milestone": None, "parent": None,
                  "blocked_by": [], "rank": None, "expected": None, "comments": [], "reopened_at": None, "status_changed_at": None}
        (self.tracker / "tickets.json").write_text(json.dumps({"date": "2026-03-01", "issues": [ticket], "releases": []}), encoding="utf-8")
        shutil.copy(WORKSHOP / "tools" / "ticket_life.py", self.repo / "tools" / "ticket_life.py")
        command = [sys.executable, str(TRACKER), str(self.tracker)]
        settings = json.loads((self.repo / "workshop.json").read_text(encoding="utf-8"))
        settings["ticket_life"] = {"read_command": [*command, "read"], "write_command": [*command, "write"], "key_prefix": "ABC-",
                                   "text_check": "none"}
        (self.repo / "workshop.json").write_text(json.dumps(settings), encoding="utf-8")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "--quiet", "-m", "tracker")
        self.git(self.repo, "push", "--quiet", "origin", "main")

    def ticket(self):
        return json.loads((self.tracker / "tickets.json").read_text(encoding="utf-8"))["issues"][0]

    def written(self):
        """What the tracker received, the hidden mark of a comment left out."""
        path = self.tracker / "writes.jsonl"
        writes = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
        for item in writes:
            if "comment" in item:
                item["comment"] = re.sub(r"^<!--.*?-->\s*", "", item["comment"], flags=re.S)
        return writes

    def on_main_comment(self, commit):
        return {"number": 1, "comment": f"On main: {commit[:7]}"}

    def head(self, remote, branch):
        return self.git(self.base / remote, "rev-parse", branch).strip()


class Done(Case):
    def done(self, branch, ticket="ABC-1", *more):
        run = self.run_tool("done", "--branch", branch, "--ticket", ticket, *more)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        return run.stdout

    def pushed_work(self):
        """(worktree, main before its push, pushed commit) of the work of ABC-1, the tracker wired."""
        self.use_tracker()
        start = self.head("remote.git", "main")
        path = self.worktree("one", push=True, message=ON_MAIN_OF_ONE)
        return path, start, self.head("remote.git", "main")

    def test_pushed_branch_loses_its_worktree_and_its_ticket_is_told_not_closed(self):
        path, start, tip = self.pushed_work()
        output = self.done("one", "ABC-1", "--from", start)
        self.assertFalse(path.exists())
        self.assertEqual(self.written(), [self.on_main_comment(tip)])
        self.assertEqual((self.ticket()["status"], self.ticket()["state"]), ("Code", "open"))
        self.assertEqual(self.calls(), [])
        self.assertNotIn("warning", output)

    def test_a_gesture_left_puts_the_ticket_in_waiting(self):
        _, start, _ = self.pushed_work()
        self.done("one", "ABC-1", "--from", start, "--gesture-left")
        self.assertEqual((self.ticket()["status"], self.ticket()["state"]), ("Waiting", "open"))
        self.assertTrue(self.ticket()["expected"])
        self.assertEqual(self.calls(), [])

    def test_a_branch_that_was_not_pushed_keeps_everything(self):
        self.use_tracker()
        start = self.head("remote.git", "main")
        path = self.worktree("one", message=ON_MAIN_OF_ONE)
        self.assertIn("push not proved", self.done("one", "ABC-1", "--from", start))
        self.assertTrue(path.exists())
        self.assertEqual(self.written(), [])
        self.assertEqual(self.calls(), [])

    def test_a_changed_worktree_stays_with_one_warning_and_the_ticket_is_still_told(self):
        path, start, tip = self.pushed_work()
        (path / "draft.txt").write_text("x", encoding="utf-8")
        output = self.done("one", "ABC-1", "--from", start)
        self.assertTrue((path / "draft.txt").exists())
        self.assertEqual(output.count("warning"), 1, output)
        self.assertEqual(self.written(), [self.on_main_comment(tip)])
        self.assertEqual(self.calls(), [])

    def test_a_locked_worktree_is_never_forced(self):
        path = self.worktree("one", push=True)
        self.git(self.repo, "worktree", "lock", str(path))
        self.assertIn("refused by Git", self.done("one"))
        self.assertTrue(path.exists())

    def test_a_ticket_the_tracker_refuses_is_one_line_and_code_zero(self):
        path, start, _ = self.pushed_work()
        (self.tracker / "write-down").touch()
        output = self.done("one", "ABC-1", "--from", start)
        self.assertEqual(output.count("not updated"), 1, output)
        self.assertIn("ticket: ABC-1: not updated (tracker not reachable)", output)
        self.assertFalse(path.exists(), output)

    def test_missing_settings_change_nothing_and_code_zero(self):
        path = self.worktree("one", push=True)
        (self.repo / "workshop.json").write_text("{}", encoding="utf-8")
        self.assertIn("warning", self.done("one"))
        self.assertTrue(path.exists())

    def test_a_key_that_looks_like_an_option_is_refused(self):
        self.use_tracker()
        run = self.run_tool("done", "--branch", "main", "--ticket=--force")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(self.written(), [])
        self.assertEqual(self.calls(), [])


class IgnoredAndNested(Case):
    def setUp(self):
        super().setUp()
        (self.repo / ".git" / "info" / "exclude").write_text("private/\n.claude/worktrees/\n", encoding="utf-8")
        self.path = self.worktree("one", push=True)

    def assert_kept(self, reason, survivor):
        for args in (("done", "--branch", "one", "--ticket", "ABC-1"), ("worktrees", "--remove")):
            run = self.run_tool(*args)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn(reason, run.stdout)
            self.assertTrue(survivor.exists(), run.stdout)

    def test_an_ignored_file_keeps_the_worktree(self):
        notes = self.path / "private" / "notes.txt"
        notes.parent.mkdir()
        notes.write_text("x", encoding="utf-8")
        self.assert_kept("files ignored by Git", notes)

    def test_a_nested_worktree_keeps_its_parent(self):
        inner = self.path / ".claude" / "worktrees" / "inner"
        self.git(self.repo, "worktree", "add", "--quiet", "-b", "inner", str(inner))
        (inner / "draft.txt").write_text("x", encoding="utf-8")
        self.assert_kept("nested worktree", inner / "draft.txt")

    def test_compiled_files_alone_do_not_keep_the_worktree(self):
        (self.path / "__pycache__").mkdir()
        (self.path / "__pycache__" / "module.pyc").write_bytes(b"x")
        run = self.run_tool("worktrees", "--remove")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertFalse(self.path.exists(), run.stdout)


class FromTheRemovedWorktree(Case):
    def run_from(self, folder, *args):
        return subprocess.run([sys.executable, "-I", str(folder / "tools" / "after_push.py"), *args], env=self.env, cwd=folder,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=90)

    def test_done_still_tells_the_ticket(self):
        self.use_tracker()
        start = self.head("remote.git", "main")
        path = self.worktree("one", push=True, message=ON_MAIN_OF_ONE)
        tip = self.head("remote.git", "main")
        run = self.run_from(path, "done", "--branch", "one", "--ticket", "ABC-1", "--from", start)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertFalse(path.exists(), run.stdout)
        self.assertEqual(self.written(), [self.on_main_comment(tip)])
        self.assertEqual(self.calls(), [])
        self.assertNotIn("warning", run.stdout)

    def test_the_inventory_goes_on_after_its_own_tree(self):
        first = self.worktree("one", push=True)
        self.git(self.repo, "reset", "--quiet", "--hard", "origin/main")
        paths = (first, self.worktree("two", push=True))
        run = self.run_from(paths[0], "worktrees", "--remove")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual([path.exists() for path in paths], [False, False], run.stdout)


class FakeNotification(Case):
    def test_the_fake_osascript_comes_before_any_real_one(self):
        self.assertEqual(shutil.which("osascript", path=self.env["PATH"]), str(self.base / "fakes" / "osascript"))


class Inventory(Case):
    def setUp(self):
        super().setUp()
        self.merged = self.worktree("merged", push=True)
        self.local = self.worktree("local")
        self.dirty = self.worktree("dirty", commit=False)
        (self.dirty / "draft.txt").write_text("x", encoding="utf-8")
        self.detached = self.base / "detached"
        self.git(self.repo, "worktree", "add", "--quiet", "--detach", str(self.detached))
        self.all = (self.merged, self.local, self.dirty, self.detached)

    def test_by_default_it_only_lists(self):
        run = self.run_tool("worktrees")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertTrue(all(path.exists() for path in self.all))
        self.assertIn(f"to remove: {self.merged}", run.stdout)
        for reason in ("commits missing", "uncommitted changes", "detached head"):
            self.assertIn(reason, run.stdout)

    def test_remove_takes_only_the_merged_and_clean_one(self):
        run = self.run_tool("worktrees", "--remove")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual([path.exists() for path in self.all], [False, True, True, True])


class NewWorktree(Case):
    def test_a_branch_without_a_commit_of_its_own_is_kept_and_listed(self):
        path = self.worktree("fresh", commit=False)
        for args in (("worktrees",), ("worktrees", "--remove"), ("done", "--branch", "fresh", "--ticket", "ABC-1", "--gesture-left")):
            run = self.run_tool(*args)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("no commit of the branch's own", run.stdout)
            self.assertTrue(path.exists(), run.stdout)

    def test_a_branch_only_brought_up_to_date_is_kept(self):
        path = self.worktree("fresh", commit=False)
        self.worktree("one", push=True)
        self.git(path, "merge", "--quiet", "--ff-only", "one")
        run = self.run_tool("worktrees", "--remove")
        self.assertIn("no commit of the branch's own", run.stdout)
        self.assertTrue(path.exists(), run.stdout)


class HiddenFromStatus(Case):
    def test_a_file_hidden_from_status_keeps_the_worktree(self):
        for index, mark in enumerate(("--assume-unchanged", "--skip-worktree")):
            with self.subTest(mark=mark):
                branch = f"hidden{index}"
                path = self.worktree(branch, push=True)
                self.git(path, "update-index", mark, f"{branch}.txt")
                (path / f"{branch}.txt").write_text("changed", encoding="utf-8")
                run = self.run_tool("worktrees", "--remove")
                self.assertIn("files hidden from git status", run.stdout)
                self.assertTrue(path.exists(), run.stdout)
                self.git(self.repo, "reset", "--quiet", "--hard", "origin/main")

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root reads every folder")
    def test_an_unreadable_ignored_folder_keeps_the_worktree(self):
        (self.repo / ".git" / "info" / "exclude").write_text("private/\n", encoding="utf-8")
        path = self.worktree("one", push=True)
        folder = path / "private"
        folder.mkdir()
        (folder / "notes.txt").write_text("x", encoding="utf-8")
        folder.chmod(0)
        self.addCleanup(lambda: folder.exists() and folder.chmod(0o755))
        run = self.run_tool("worktrees", "--remove")
        self.assertIn("kept", run.stdout)
        self.assertNotIn("refused by Git", run.stdout)
        folder.chmod(0o755)
        self.assertTrue((folder / "notes.txt").exists(), run.stdout)


class Ready(Case):
    def step_file(self, **values):
        declared = {"BR": "one", "TIP": "0" * 40, "TICKET": "ABC-1", **values}
        lines = [f'{name}="{value}"\n' for name, value in declared.items() if value is not None]
        (self.base / "step.zsh").write_text("".join(lines), encoding="utf-8")

    def assert_refused(self, reason):
        if not (self.base / "tracker").exists():
            self.use_tracker()
        (self.repo / "tools" / "simulation_geste.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        run = self.run_tool("ready", "--ticket", "ABC-1", "--step", "step.zsh")
        self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
        self.assertIn(reason, run.stdout)
        self.assertEqual(self.written(), [])
        self.assertEqual(self.calls(), [])

    def test_a_step_without_branch_or_tip_is_refused(self):
        for values in ({"BR": None, "TIP": None}, {"BR": ""}, {"TIP": "HEAD"}):
            with self.subTest(values=values):
                self.step_file(**values)
                self.assert_refused("BR and TIP")

    def test_another_ticket_than_the_one_of_the_step_is_refused(self):
        self.step_file(TICKET="ABC-2")
        self.assert_refused("TICKET")

    def test_only_a_green_simulation_puts_the_ticket_in_waiting(self):
        self.use_tracker()
        self.step_file()
        for code, expected in ((1, "Code"), (0, "Waiting")):
            (self.repo / "tools" / "simulation_geste.py").write_text(f"raise SystemExit({code})\n", encoding="utf-8")
            run = self.run_tool("ready", "--ticket", "ABC-1", "--step", "step.zsh")
            self.assertEqual(run.returncode, code, run.stdout + run.stderr)
            self.assertEqual(self.ticket()["status"], expected)
            self.assertEqual(self.calls(), [])
            if code:
                self.assertEqual(self.written(), [])
        self.assertIn("step.zsh", self.ticket()["expected"])


class Body(Case):
    def step_path(self, branch, ticket="ABC-1", tip=None):
        if tip is None:
            tip = self.git(self.repo, "rev-parse", branch).strip()
        template = (WORKSHOP / "tools" / "etapes" / "modele-geste.zsh").read_text(encoding="utf-8")
        head = template.split("# ===== CORPS DU FICHIER =====")[0].replace(
            "STEP_PASSWORD_PREFIX=(); STEP_PASSWORD_NAMES=()",
            "STEP_PASSWORD_PREFIX=(EXAMPLE_PASSWORD); STEP_PASSWORD_NAMES=(EXAMPLE_PASSWORD)")
        body = (WORKSHOP / "tools" / "etapes" / "corps-poussee.zsh").read_text(encoding="utf-8")
        for name, value in (("REPO", self.repo), ("BR", branch), ("TIP", tip), ("TICKET", ticket)):
            body = body.replace(f'{name}=""', f'{name}="{value}"', 1)
        path = self.base / "step.zsh"
        path.write_text(head + "# ===== CORPS DU FICHIER =====\n" + body, encoding="utf-8")
        return path

    def step(self, branch, ticket="ABC-1", tip=None):
        return self.run_step(self.step_path(branch, ticket, tip))

    def run_step(self, path):
        steps = self.base / "steps"
        steps.mkdir(exist_ok=True)
        return subprocess.run([ZSH, "-f", str(path)], env={**self.env, "ETAPE_DIR": str(steps)}, cwd=self.base, capture_output=True,
                              text=True, stdin=subprocess.DEVNULL, timeout=90)

    def work(self):
        """(worktree, commit) of the work of ABC-1, the tracker wired, nothing pushed."""
        self.use_tracker()
        path = self.worktree("one", message=ON_MAIN_OF_ONE)
        return path, self.git(self.repo, "rev-parse", "one").strip()

    def test_a_successful_push_ends_the_branch(self):
        path, tip = self.work()
        run = self.step("one")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertFalse(path.exists())
        self.assertEqual(self.written(), [self.on_main_comment(tip)])
        self.assertEqual((self.ticket()["status"], self.ticket()["state"]), ("Code", "open"))
        self.assertEqual(self.calls(), [])

    def test_a_refused_push_ends_nothing(self):
        path, _ = self.work()
        self.git(self.repo, "remote", "set-url", "origin", str(self.base / "absent.git"))
        run = self.step("one")
        self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
        self.assertTrue(path.exists())
        self.assertEqual(self.written(), [])
        self.assertEqual(self.calls(), [])

    def pushed(self, commit):
        """True when the main of the remote is this commit."""
        return self.head("remote.git", "main") == commit

    def test_a_refused_removal_leaves_the_push_successful(self):
        path, tip = self.work()
        self.git(self.repo, "worktree", "lock", str(path))
        run = self.step("one")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertTrue(self.pushed(tip))
        self.assertTrue(path.exists())
        self.assertIn("refused by Git", run.stdout)
        self.assertEqual(self.written(), [self.on_main_comment(tip)])
        self.assertEqual(self.calls(), [])

    def test_an_unreachable_service_leaves_the_push_successful(self):
        path, tip = self.work()
        absent = [str(self.base / "absent-service")]
        settings = json.loads((self.repo / "workshop.json").read_text(encoding="utf-8"))
        settings["ticket_life"].update(read_command=absent, write_command=absent)
        (self.repo / "workshop.json").write_text(json.dumps(settings), encoding="utf-8")
        run = self.step("one")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertTrue(self.pushed(tip))
        self.assertFalse(path.exists())
        self.assertIn("ticket: ABC-1: not updated (tracker not reachable)", run.stdout)
        self.assertEqual(self.written(), [])
        self.assertEqual(self.calls(), [])

    def test_a_failed_ending_keeps_the_code_of_the_push(self):
        self.worktree("one")
        tip = self.git(self.repo, "rev-parse", "one").strip()
        # The real push, then an ending that fails as a whole.
        tools = self.repo / "tools"
        (tools / "after_push.py").rename(tools / "after_push_real.py")
        (tools / "after_push.py").write_text(
            "import runpy, sys\nfrom pathlib import Path\nif sys.argv[1] == 'done':\n    sys.exit(3)\n"
            "runpy.run_path(str(Path(__file__).with_name('after_push_real.py')), run_name='__main__')\n", encoding="utf-8")
        run = self.step("one")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertTrue(self.pushed(tip))
        # A whole line: the echo of the trap command holds the word "warning" too.
        self.assertIn("warning: end of push not done", run.stdout.splitlines())


class Destination(Case):
    step, step_path, run_step, pushed = Body.step, Body.step_path, Body.run_step, Body.pushed

    def test_the_push_goes_where_main_ref_says(self):
        self.git(self.base, "init", "--quiet", "--bare", "other.git")
        self.git(self.repo, "remote", "add", "upstream", str(self.base / "other.git"))
        self.git(self.repo, "push", "--quiet", "upstream", "main:trunk")
        settings = self.repo / "workshop.json"
        settings.write_text(settings.read_text(encoding="utf-8").replace(MAIN_REF, "refs/remotes/upstream/trunk"), encoding="utf-8")
        before = self.head("remote.git", "main")
        path = self.worktree("one")
        tip = self.git(self.repo, "rev-parse", "one").strip()
        run = self.step("one")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(self.head("other.git", "trunk"), tip)
        self.assertEqual(self.head("remote.git", "main"), before)
        self.assertFalse(path.exists(), run.stdout)

    def test_a_main_ref_that_names_no_remote_branch_pushes_nothing(self):
        self.use_tracker()
        before = self.head("remote.git", "main")
        settings = self.repo / "workshop.json"
        self.worktree("one", message=ON_MAIN_OF_ONE)
        for wrong in ("refs/heads/main", "refs/remotes/nowhere/main"):
            with self.subTest(main_ref=wrong):
                text = json.loads(settings.read_text(encoding="utf-8"))
                text["after_push"]["main_ref"] = wrong
                settings.write_text(json.dumps(text), encoding="utf-8")
                run = self.step("one")
                self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
                self.assertEqual(self.head("remote.git", "main"), before)
                self.assertEqual(self.written(), [])
                self.assertEqual(self.calls(), [])

    def test_a_commit_added_after_the_review_is_not_pushed(self):
        self.use_tracker()
        path = self.worktree("one", message=ON_MAIN_OF_ONE)
        tip = self.git(self.repo, "rev-parse", "one").strip()
        self.commit(path, "later")
        run = self.step("one", tip=tip)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(self.head("remote.git", "main"), tip)
        self.assertTrue(path.exists())
        # A part of the work is left on the branch: no "On main" comment, nothing else written.
        self.assertEqual(self.written(), [])
        self.assertEqual(self.calls(), [])

    def test_a_tip_that_is_not_of_the_branch_pushes_nothing(self):
        self.worktree("one")
        self.worktree("two")
        before = self.head("remote.git", "main")
        run = self.step("one", tip=self.git(self.repo, "rev-parse", "two").strip())
        self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
        self.assertEqual(self.head("remote.git", "main"), before)

    def test_without_branch_or_tip_nothing_is_launched(self):
        self.worktree("one")
        before = self.head("remote.git", "main")
        for branch, tip in (("", ""), ("one", ""), ("", "0" * 40)):
            with self.subTest(branch=branch, tip=tip):
                run = self.step(branch, tip=tip)
                self.assertEqual(run.returncode, 2, run.stdout + run.stderr)
                self.assertEqual(self.head("remote.git", "main"), before)


class Simulated(Case):
    """The filled body through the real simulation; only the clearance tool, pgrep and docker are fakes."""
    step_path = Body.step_path

    def setUp(self):
        super().setUp()
        for name, code in (("pgrep", 1), ("docker", 0)):
            fake = self.base / "fakes" / name
            fake.write_text(f"#!/bin/sh\nexit {code}\n", encoding="utf-8")
            fake.chmod(0o755)
        (self.repo / "tools" / "etapes").mkdir()
        for name in ("simulation_geste.py", "etapes/modele-geste.zsh"):
            shutil.copy(WORKSHOP / "tools" / name, self.repo / "tools" / name)
        (self.repo / "clearance.py").write_text(
            "import sys\nfrom pathlib import Path\n"
            "sys.exit(1 if sys.argv[1] == 'masking-range' else int(Path(__file__).with_name('verdict').read_text()))\n", encoding="utf-8")
        settings = json.loads((self.repo / "workshop.json").read_text(encoding="utf-8"))
        settings["simulation_geste"] = {
            "password_prefix": "EXAMPLE_PASSWORD", "password_variables": ["EXAMPLE_PASSWORD"], "launcher_process": "example-launcher",
            "container_filters": ["example-"], "container_label": "example", "rehearsal_script": "example_rehearsal.sh",
            "clearance_tool": "clearance.py", "image_file": "compose.yaml", "throwaway_server": "example-server"}
        (self.repo / "workshop.json").write_text(json.dumps(settings), encoding="utf-8")
        self.use_tracker()
        self.worktree("one")

    def ready(self, verdict, **values):
        (self.repo / "verdict").write_text(str(verdict), encoding="utf-8")
        return self.run_tool("ready", "--ticket", "ABC-1", "--step", str(self.step_path("one", **values)))

    def test_the_review_is_checked_before_the_ticket_waits(self):
        refused = self.ready(1)
        self.assertEqual(refused.returncode, 1, refused.stdout + refused.stderr)
        self.assertIn("contrôle revue : rouge (clearance non admise", refused.stdout)
        self.assertEqual(self.written(), [])
        self.assertEqual(self.calls(), [])
        admitted = self.ready(0)
        self.assertEqual(admitted.returncode, 0, admitted.stdout + admitted.stderr)
        self.assertIn("contrôle revue : vert (clearance admise)", admitted.stdout)
        self.assertEqual((self.ticket()["status"], self.ticket()["state"]), ("Waiting", "open"))
        self.assertEqual(self.calls(), [])

    def test_the_simulation_alone_is_red_without_a_tip(self):
        path = self.step_path("one", tip="")
        run = subprocess.run([sys.executable, "-I", str(self.repo / "tools" / "simulation_geste.py"), str(path)], env=self.env,
                             cwd=self.base, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=90)
        self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
        self.assertNotIn("contrôle revue : sans objet", run.stdout)


class Interrupted(Case):
    step, step_path, run_step = Body.step, Body.step_path, Body.run_step

    def test_an_interrupted_ending_keeps_the_code_of_the_push(self):
        self.worktree("one")
        for name in ("SIGINT", "SIGTERM", "SIGHUP"):
            with self.subTest(signal=name):
                # The ending is replaced by a program that interrupts the step shell, its parent.
                (self.repo / "tools" / "after_push.py").write_text(
                    f"import os, signal, sys, time\nif sys.argv[1] == 'done':\n    os.kill(os.getppid(), signal.{name})\n    time.sleep(1)\n",
                    encoding="utf-8")
                run = self.step("one")
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                self.assertIn("push succeeded", run.stdout)
                self.assertIn("end of push interrupted", run.stdout)


if __name__ == "__main__":
    unittest.main()