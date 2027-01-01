"""Requirement "The commit of a pass is fixed at its start".

    python3 -I -B -m unittest discover -s tests/run_suites -p test_fixed_commit.py -q

One test per scenario; fictitious projects in Git, synthetic data.
"""
import os
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lock_case import LockCase  # noqa: E402

CHANGED = "run_suites: the commit changed during the run: "


class FixedCommit(LockCase):
    def setUp(self):
        super().setUp()
        self.environment.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="A",
                                GIT_AUTHOR_EMAIL="a@example.invalid", GIT_COMMITTER_NAME="A",
                                GIT_COMMITTER_EMAIL="a@example.invalid")

    def git(self, project, *args):
        return subprocess.run(["git", "-C", str(project), *args], env=self.environment, check=True, capture_output=True,
                              text=True, timeout=30).stdout.strip()

    def commit(self, project, message):
        self.git(project, "add", "-A")
        self.git(project, "commit", "--quiet", "--allow-empty", "-m", message)
        return self.git(project, "rev-parse", "HEAD")

    def waiting(self, name, end="echo ok"):
        """A suite that says it started, then waits for the file `<name>.go` (30 s at most)."""
        return (f"touch '{self.tmp / (name + '.started')}'; i=0; while [ ! -f '{self.tmp / (name + '.go')}' ] "
                f"&& [ ! -f '{self.release}' ] && [ $i -lt 300 ]; do sleep 0.1; i=$((i+1)); done; {end}")

    def make_git_project(self, commands):
        project = self.make_project("demo", commands)
        self.git(project, "init", "--quiet", "-b", "feature-a")
        return project, self.commit(project, "A")

    def watched(self, project, *names):
        self.log = self.tmp / "output"
        with self.log.open("wb") as handle:
            process = subprocess.Popen(
                ["/bin/bash", str(self.tools / "run_suites.sh"), *names], cwd=project, env=self.environment,
                stdin=subprocess.DEVNULL, stdout=handle, stderr=subprocess.STDOUT, start_new_session=True)
        self.processes.append(process)
        return process

    def lines(self):
        return self.log.read_text(encoding="utf-8", errors="replace").splitlines()

    def started(self, name):
        self.wait_for((self.tmp / f"{name}.started").exists, f"the suite {name}")

    def go(self, name):
        (self.tmp / f"{name}.go").touch()

    def line(self, first, second):
        return f"{CHANGED}{first[:12]} at the start, {second[:12]} now"

    def seen(self, expected):
        """The line of the change, within 10 s of the commit."""
        self.wait_for(lambda: expected in self.lines(), expected, 10)

    def assert_end(self, process, code):
        self.assertEqual(process.wait(timeout=60), code, self.lines())
        self.assertEqual(len([line for line in self.lines() if line.startswith(CHANGED)]), 1, self.lines())

    def test_a_commit_during_the_pass(self):
        project, first = self.make_git_project({"one": self.waiting("one"), "two": self.waiting("two")})
        process = self.watched(project)
        self.started("one")
        time.sleep(3)
        second = self.commit(project, "B")
        self.seen(self.line(first, second))
        self.assertFalse(any(" tests · " in line for line in self.lines()), "said only after the first suite")
        self.go("one")
        self.go("two")
        self.assert_end(process, 2)
        self.assertTrue((self.tmp / "two.started").exists())
        self.assertTrue(self.lines()[-1].endswith("INCOMPLET"), self.lines())
        connection_rows = self.passes('commit_id, result')
        self.assertEqual(connection_rows, [(first, "incomplete")])

    def test_with_a_red(self):
        project, first = self.make_git_project({"one": self.waiting("one", "exit 1"), "two": "echo ok"})
        process = self.watched(project)
        self.started("one")
        second = self.commit(project, "B")
        self.seen(self.line(first, second))
        self.go("one")
        self.assert_end(process, 1)

    def test_back_to_the_first_commit(self):
        project, first = self.make_git_project({"one": self.waiting("one"), "two": "echo ok"})
        process = self.watched(project)
        self.started("one")
        second = self.commit(project, "B")
        self.seen(self.line(first, second))
        time.sleep(12)   # several readings on B before the return
        self.git(project, "reset", "--quiet", "--soft", first)
        time.sleep(6)    # one more reading on A
        self.go("one")
        self.assert_end(process, 2)

    def test_change_seen_only_at_the_end(self):
        project, first = self.make_git_project(
            {"one": "git commit --quiet --allow-empty -m B && sleep 1 && echo ok"})
        process = self.watched(project)
        self.assertEqual(process.wait(timeout=60), 2, self.lines())
        lines = self.lines()
        expected = self.line(first, self.git(project, "rev-parse", "HEAD"))
        self.assertIn(expected, lines)
        self.assertLess(lines.index(expected), len(lines) - 1)

    def test_a_launch_check_that_commits(self):
        project = self.make_project(
            "demo", {"one": "echo ok"}, launch_checks={"review": "git commit --quiet --allow-empty -m B"})
        self.git(project, "init", "--quiet", "-b", "feature-a")
        first = self.commit(project, "A")
        code, output = self.run_pass(project)
        second = self.git(project, "rev-parse", "HEAD")
        self.assertNotEqual(first, second, "the launch check did not commit")
        self.assertEqual(code, 2, output)
        self.assertIn(self.line(first, second), output.splitlines())
        self.assertTrue(output.splitlines()[-1].endswith("INCOMPLET"), output)

    def tools_folder(self):
        folder = self.tmp / "bin"
        folder.mkdir(exist_ok=True)
        return folder

    def unreadable_commit(self, how):
        """A `git` that answers as usual, except that reading HEAD does `how` while the file `broken` exists."""
        broken = self.tmp / "broken"
        fake = self.tools_folder() / "git"
        fake.write_text(f"#!/bin/sh\nif [ -f '{broken}' ] && [ \"$*\" = 'rev-parse --verify HEAD' ]; then {how}; fi\n"
                        f"exec '{shutil.which('git', path=self.environment['PATH'])}' \"$@\"\n", encoding="utf-8")
        fake.chmod(0o755)
        return broken

    def assert_never_green(self, how):
        for moment in ("at the start", "at the final reading"):
            with self.subTest(moment):
                broken = self.tmp / "broken"
                broken.unlink(missing_ok=True)
                suite = f"touch '{broken}'; echo ok" if moment == "at the final reading" else "echo ok"
                project = self.make_project(f"demo-{moment.split()[-1]}", {"one": suite})
                self.git(project, "init", "--quiet", "-b", "feature-a")
                self.commit(project, "A")
                self.unreadable_commit(how)
                if moment == "at the start":
                    broken.touch()
                code, output = self.run_pass(project, PATH=f"{self.tools_folder()}{os.pathsep}{self.environment['PATH']}")
                self.assertEqual(code, 2, output)
                self.assertTrue(output.splitlines()[-1].endswith("INCOMPLET"), output)

    def test_the_commit_cannot_be_read(self):
        self.assert_never_green("exit 128")

    def test_the_commit_is_not_read_in_time(self):
        self.assert_never_green("exec sleep 20")

    def test_a_machine_without_git(self):
        project, _ = self.make_git_project({"unit": "echo ok"})
        folder = self.tools_folder()
        for source in ("/bin", "/usr/bin"):
            for program in Path(source).iterdir():
                if not program.name.startswith(("git", "python")) and not (folder / program.name).exists():
                    (folder / program.name).symlink_to(program)
        (folder / "python3").symlink_to(sys.executable)
        self.assertIsNone(shutil.which("git", path=str(folder)))
        code, output = self.run_pass(project, PATH=str(folder))
        self.assertEqual(code, 2, output)
        self.assertIn("run_suites: the commit cannot be read at the start of the run", output.splitlines())
        self.assertTrue(output.splitlines()[-1].endswith("INCOMPLET"), output)

    def assert_incomplete(self, code, output):
        self.assertEqual(code, 2, output)
        self.assertTrue(output.splitlines()[-1].endswith("INCOMPLET"), output)

    def test_a_suite_moves_git_away(self):
        project, _ = self.make_git_project({"unit": f"mv .git '{self.tmp / 'git-away'}' && echo ok"})
        code, output = self.run_pass(project)
        self.assertTrue((self.tmp / "git-away").exists(), "the suite did not move .git")
        self.assert_incomplete(code, output)

    def test_another_commit_then_a_failed_reading(self):
        # After the suite, HEAD answers another commit once, then nothing. The wait lets the first watcher reading pass.
        broken, seen = self.tmp / "broken", self.tmp / "seen"
        project, _ = self.make_git_project({"unit": f"sleep 2; touch '{broken}'; echo ok"})
        self.unreadable_commit(f"if [ -f '{seen}' ]; then exit 128; fi; touch '{seen}'; echo {'b' * 40}; exit 0")
        code, output = self.run_pass(project, PATH=f"{self.tools_folder()}{os.pathsep}{self.environment['PATH']}")
        self.assertTrue(seen.exists(), "HEAD was not read after the suite")
        self.assert_incomplete(code, output)

    def test_the_commit_reader_crashes(self):
        # A `python3` that fails only for the program that reads HEAD: 4 arguments at the start, 7 with a last 0 at the end.
        conditions = {"at the start": '[ $# -eq 4 ]', "at the final reading": '[ $# -eq 7 ] && [ "$7" = 0 ]'}
        for moment, condition in conditions.items():
            with self.subTest(moment):
                crashed = self.tmp / f"crashed-{moment.split()[-1]}"
                project = self.make_project(f"demo-{moment.split()[-1]}", {"one": "echo ok"})
                self.git(project, "init", "--quiet", "-b", "feature-a")
                self.commit(project, "A")
                fake = self.tools_folder() / "python3"
                fake.write_text(f"#!/bin/sh\ncase \"$4\" in *'def head('*) if {condition}; then touch '{crashed}'; exit 1; fi ;; esac\n"
                                f"exec '{sys.executable}' \"$@\"\n", encoding="utf-8")
                fake.chmod(0o755)
                code, output = self.run_pass(project, PATH=f"{self.tools_folder()}{os.pathsep}{self.environment['PATH']}")
                self.assertTrue(crashed.exists(), "the commit reader was not crashed")
                self.assert_incomplete(code, output)

    def test_named_suites(self):
        project, first = self.make_git_project({"unit": self.waiting("unit"), "web": "echo ok"})
        process = self.watched(project, "unit")
        self.started("unit")
        second = self.commit(project, "B")
        self.seen(self.line(first, second))
        self.go("unit")
        self.assert_end(process, 2)

    def test_same_commit_and_no_git(self):
        project, _ = self.make_git_project({"unit": "echo changed >> tests/unit/present.txt; sleep 6; echo ok"})
        for label in ("modified without a commit", "without Git"):
            with self.subTest(label):
                if label == "without Git":
                    (project / ".git").rename(self.tmp / "git-away")
                process = self.watched(project)
                self.assertEqual(process.wait(timeout=60), 0, self.lines())
                self.assertNotIn("commit changed", "\n".join(self.lines()))


if __name__ == "__main__":
    unittest.main()
