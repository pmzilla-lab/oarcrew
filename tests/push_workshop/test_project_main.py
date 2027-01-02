"""Requirements: a red main is repaired first, a call after a successful push, and the refused forms of "A branch reaches main without
the full suites" (2-3-0-short-branches).

    python3.15 -I -B -m unittest discover -s tests/push_workshop -p test_project_main.py -q

Interfaces fixed here, beside those of test_project_case: the refusal of a red main says "main is red" and names the red suites;
the check of main is set up when the main clone declares ticket_life.suites_command.
"""
import contextlib
import json
import os
import sqlite3
import subprocess
import sys
import unittest

from test_project_case import BRANCH, ProjectCase
from test_push_workshop import TOOLS

RED, GREEN = "refs/after-push/last-red", "refs/ticket-life/last-green-pass"
SET_UP = {"ticket_life": {"suites_command": ["/usr/bin/true"]},
          "after_push": {"main_ref": "refs/heads/main", "check": "grouped"}}
NAMES = ("alpha", "beta", "gamma")
MEND = {f"src/{name}.txt": "fine\n" for name in ("alpha", "beta")}


class RedMain(ProjectCase):
    def checked_project(self, **more):
        self.records = self.tmp / "records"
        return self.project(launcher={"records": str(self.records), "project": "demo"}, sections=SET_UP, **more)

    def reference(self, name, commit):
        self.git(self.repo, "update-ref", name, commit)

    def full_pass(self, code, trigger="check"):
        """A full run of the suites on main in the main clone, recorded with this trigger."""
        done = subprocess.run(["/bin/bash", str(TOOLS / "run_suites.sh")], cwd=self.repo,
                              env={"PATH": "/usr/bin:/bin:" + os.path.dirname(sys.executable), "HOME": str(self.tmp / "home"),
                                   "TMPDIR": str(self.tmp), "RUN_SUITES_TRIGGER": "author"},
                              capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        with contextlib.closing(sqlite3.connect(self.records / "runs.sqlite3")) as connection, connection:
            connection.execute('UPDATE "pass" SET "trigger" = ? WHERE "trigger" = ?', (trigger, "author"))
        self.forget_runs()

    def red_on_two(self):
        """Main is red on alpha and beta: checked, recorded and referred to."""
        self.checked_project(files={"src/alpha.txt": "bad\n", "src/beta.txt": "bad\n"})
        self.full_pass(1)
        self.reference(RED, self.base)

    def red_line(self, done):
        return [line for line in done.all.splitlines() if line.startswith("push_workshop: ") and "main is red" in line]

    def test_a_branch_that_corrects_one_red_suite_of_two_pushes_nothing_and_the_other_is_named(self):
        self.red_on_two()
        tip = self.branch({"src/alpha.txt": "fine\n"})
        done = self.run_push(tip)
        self.held_back(done, "main is red")
        self.assertIn("beta", self.played())
        self.assertIn("beta", done.all.split("main is red", 1)[1])

    def test_a_branch_that_removes_a_red_suite_pushes_nothing_and_it_is_named(self):
        self.red_on_two()
        content = json.loads((self.repo / "workshop.json").read_text(encoding="utf-8"))
        content["launcher"]["suites"] = [s for s in content["launcher"]["suites"] if s["name"] != "beta"]
        tip = self.branch({"src/alpha.txt": "fine\n", "workshop.json": json.dumps(content) + "\n"},
                          removed=("tests/beta", "src/beta.txt"), reviewer="Argus")
        done = self.run_push(tip)
        self.held_back(done, "main is red")
        self.assertIn("beta", done.all.split("main is red", 1)[1])

    def test_a_branch_that_repairs_every_red_suite_is_pushed(self):
        self.red_on_two()
        tip = self.branch(MEND)
        self.pushed(self.run_push(tip), tip, "alpha", "beta")

    def test_a_red_full_pass_after_the_green_of_the_same_commit_makes_main_red(self):
        flag = self.tmp / "flag"
        self.ran = self.tmp / "ran"
        self.checked_project(files={"tests/alpha/run.sh": self.suite("alpha") + f"test ! -e '{flag}'\n"})
        self.full_pass(0)
        self.reference(GREEN, self.base)
        flag.touch()
        self.full_pass(1)
        tip = self.branch({"src/gamma.txt": "fine\nmore\n"})
        self.held_back(self.run_push(tip), "main is red")
        self.assertEqual(self.played(), ["alpha", "gamma"])
        flag.unlink()
        self.forget_runs()
        self.pushed(self.run_push(tip), tip, "alpha", "gamma")

    def test_a_red_push_run_is_not_read_as_a_check(self):
        flag = self.tmp / "flag"
        self.ran = self.tmp / "ran"
        self.checked_project(files={"tests/alpha/run.sh": self.suite("alpha") + f"test ! -e '{flag}'\n"})
        self.full_pass(0)
        self.reference(GREEN, self.base)
        flag.touch()
        self.full_pass(1, trigger="push")
        tip = self.branch({"src/gamma.txt": "fine\nmore\n"})
        self.pushed(self.run_push(tip), tip, "gamma")

    def test_a_red_commit_that_the_green_one_contains_adds_nothing(self):
        self.checked_project()
        red = self.base
        self.git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "repair")
        self.base = self.git(self.repo, "rev-parse", "HEAD")
        self.git(self.remote, "fetch", "--quiet", "--no-tags", str(self.repo), "main")
        self.git(self.remote, "update-ref", "refs/heads/main", self.base)
        self.reference(RED, red)
        self.reference(GREEN, self.base)
        tip = self.branch({"src/gamma.txt": "fine\nmore\n"})
        self.pushed(self.run_push(tip), tip, "gamma")

    def test_a_red_main_whose_red_suites_are_unknown_runs_every_suite(self):
        self.checked_project()
        self.reference(RED, self.base)
        tip = self.branch({"src/gamma.txt": "fine\nmore\n"})
        self.pushed(self.run_push(tip), tip, *NAMES)

    def test_a_check_of_main_without_any_verdict_pushes_nothing(self):
        self.checked_project()
        tip = self.branch({"src/gamma.txt": "fine\nmore\n"})
        self.held_back(self.run_push(tip), "after_push.py check")


# Writes "<fake agents started> <of which still alive>".
PROBE = """import json, os, sys

def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False

with open(sys.argv[1], encoding="utf-8") as calls:
    pids = [row["pid"] for row in map(json.loads, calls) if row["program"] == "ssh-agent"]
print(len(pids), sum(map(alive, pids)))
"""


class CallAfterPush(ProjectCase):
    def called(self, behaviour="", **more):
        """Lays a program that notes its arguments and the state of the key agent; `behaviour` ends it."""
        self.log, self.agents = self.tmp / "after.log", self.tmp / "agents.log"
        probe = self.tmp / "agents.py"
        probe.write_text(PROBE, encoding="utf-8")
        program = self.tmp / "after.sh"
        program.write_text(f"#!/bin/sh\necho \"$*\" >> '{self.log}'\n"
                           f"'{sys.executable}' -B '{probe}' '{self.fakes / 'calls.jsonl'}' >> '{self.agents}'\n{behaviour}\n",
                           encoding="utf-8")
        program.chmod(0o755)
        self.project(after_push_command=[str(program), "ticket"], **more)
        return program

    def told(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def test_it_is_told_the_branch_and_the_commit_once_however_often_the_command_is_called(self):
        self.called()
        tip = self.branch({"src/alpha.txt": "fine\nmore\n"})
        self.pushed(self.run_push(tip), tip)
        self.assertEqual(self.told(), [f"ticket {BRANCH} {tip}"])
        self.assertEqual(self.run_push(tip).returncode, 0)
        self.assertEqual(self.told(), [f"ticket {BRANCH} {tip}"])

    def test_the_key_agent_is_no_longer_loaded_when_it_is_called(self):
        self.called()
        tip = self.branch({"src/alpha.txt": "fine\nmore\n"})
        self.pushed(self.run_push(tip), tip)
        started, alive = map(int, self.agents.read_text(encoding="utf-8").split())
        self.assertGreater(started, 0)
        self.assertEqual(alive, 0)

    def test_it_is_not_called_by_a_refusal_a_check_or_a_push_to_be_checked(self):
        self.called()
        tip = self.branch({"src/alpha.txt": "bad\n"})
        self.held_back(self.run_push(tip))
        tip = self.branch({"src/alpha.txt": "fine\nmore\n"})
        self.assertEqual(self.run_push("--check", tip).returncode, 0)
        self.world["push"] = "lost"
        self.save_world()
        self.assertEqual(self.run_push(tip).returncode, 98)
        self.assertEqual(self.told(), [])

    def test_it_is_called_when_main_is_confirmed_although_a_later_effect_is_missing(self):
        self.called()
        tip = self.branch({"src/alpha.txt": "fine\nmore\n"})
        self.git(self.repo, "checkout", "--quiet", "-b", "elsewhere")
        done = self.run_push(tip)
        self.assertEqual(done.returncode, 99, done.all)
        self.assertEqual(self.told(), [f"ticket {BRANCH} {tip}"])

    def test_a_program_that_fails_is_absent_or_hangs_gives_one_warning_and_the_same_code(self):
        for label, behaviour in (("fails", "exit 1"), ("absent", None), ("hangs", "sleep 40")):
            with self.subTest(program=label):
                self.again()
                program = self.called(behaviour or "", command_time_limit=2)
                if behaviour is None:
                    program.unlink()
                tip = self.branch({"src/alpha.txt": "fine\nmore\n"})
                done = self.run_push(tip)
                self.pushed(done, tip)
                warnings = [line for line in done.all.splitlines() if "warning" in line and "after_push_command" in line]
                self.assertEqual(len(warnings), 1, done.all)


class RefusedForms(ProjectCase):
    CHANGE = {"src/alpha.txt": "fine\nmore\n"}

    def nothing_started(self, tip):
        self.line(tip)
        self.held_back(self.run_push(tip))
        self.assertEqual(self.played(), [])

    def test_a_commit_on_a_detached_head_only_pushes_nothing(self):
        self.project()
        aside = self.tmp / "aside"
        self.git(self.repo, "worktree", "add", "--quiet", "--detach", str(aside), self.base)
        (aside / "src" / "alpha.txt").write_text(self.CHANGE["src/alpha.txt"], encoding="utf-8")
        self.git(aside, "commit", "--quiet", "-am", "change")
        tip = self.git(aside, "rev-parse", "HEAD")
        self.nothing_started(tip)
        self.git(self.repo, "branch", "--quiet", BRANCH, tip)   # the same commit on a branch is pushed
        self.pushed(self.run_push(tip), tip, "alpha")

    def test_a_commit_on_main_only_pushes_nothing_until_it_is_on_the_remote_main(self):
        self.project()
        tip = self.commit(self.CHANGE)
        self.nothing_started(tip)
        self.git(self.repo, "branch", "--quiet", BRANCH, tip)
        self.pushed(self.run_push(tip), tip, "alpha")
        self.git(self.repo, "branch", "--quiet", "-D", BRANCH)   # now on main only, and on the remote main
        done = self.run_push(tip)
        self.assertEqual(done.returncode, 0, done.all)

    def test_a_modified_then_a_staged_tracked_file_in_the_worktree_of_the_branch_pushes_nothing(self):
        self.project()
        tip = self.branch(self.CHANGE)
        aside = self.tmp / "aside"
        self.git(self.repo, "worktree", "add", "--quiet", str(aside), BRANCH)
        (aside / "src" / "beta.txt").write_text("fine\nnot committed\n", encoding="utf-8")
        self.nothing_started(tip)
        self.git(aside, "add", "src/beta.txt")
        self.nothing_started(tip)
        self.git(aside, "commit", "--quiet", "-m", "kept aside")
        (aside / "untracked.txt").write_text("not tracked\n", encoding="utf-8")
        self.pushed(self.run_push(tip), tip, "alpha")


if __name__ == "__main__":
    unittest.main()
