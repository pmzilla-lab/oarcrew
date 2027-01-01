"""Ticket life at the end of a push: tools/after_push.py, the body of a push step and tools/ticket_life.py.

    python3 -I -B -m unittest discover -s tests/after_push -p test_ticket_life_push.py -q

One test per scenario of the spec; the name of the test is the name of the scenario. Throwaway repositories with a local bare
remote, the fake tracker of tests/ticket_life, a fake suites command. No network.
"""
import json
import os
import sqlite3
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "ticket_life"))
import harness  # noqa: E402
import test_after_push as after_push_tests  # noqa: E402

BRANCH = "feat/r12-export"
SUITES = """import sys
from pathlib import Path
marker, code = sys.argv[1], int(sys.argv[2])
Path(marker).touch()
sys.exit(code)
"""


# A removal command of the project: it records its last argument and the commit of the archive tag, then removes the worktree.
REMOVAL = """import json, subprocess, sys
from pathlib import Path
record, code, branch = sys.argv[1], int(sys.argv[2]), sys.argv[-1]
tag = subprocess.run(["git", "for-each-ref", "--format=%(objectname)", "refs/tags/archive/" + branch], capture_output=True, text=True)
Path(record).write_text(json.dumps({"last": branch, "tag": tag.stdout.strip()}))
if code:
    sys.exit(code)
listing = subprocess.run(["git", "worktree", "list", "--porcelain"], capture_output=True, text=True).stdout.split("\\n\\n")
path = next(block.split("\\n")[0][9:] for block in listing if "branch refs/heads/" + branch in block.split("\\n"))
sys.exit(subprocess.run(["git", "worktree", "remove", path]).returncode)
"""


class Push(harness.Project):
    """The step a user launches: the body of a push, filled, run by zsh."""

    step_path = after_push_tests.Body.step_path
    run_step = after_push_tests.Body.run_step

    def end(self, ticket="R-12", gesture=None, code=0):
        path = self.step_path(BRANCH, ticket)
        if gesture:   # the text of the gesture, in a file that the step names in GESTURE_FILE
            body = path.read_text(encoding="utf-8").replace('GESTURE_FILE=""\n', "")
            filled = f'GESTURE_LEFT=1\nGESTURE_FILE="{self.text(gesture)}"'
            path.write_text(body.replace("GESTURE_LEFT=0", filled, 1), encoding="utf-8")
        run = self.run_step(path)
        self.assertEqual(run.returncode, code, run.stdout + run.stderr)
        return run.stdout + run.stderr

    def work(self, status="Code", message="R-12 export", files=None):
        self.ticket("R-12", status)
        path = self.worktree(BRANCH, message, files)
        return path, self.git(path, "rev-parse", "HEAD")

    def without_ticket_settings(self, **after_push):
        content = self.read_settings()
        del content["ticket_life"]
        content["after_push"].update(after_push)
        self.settings(content)

    def old_commands(self):
        """The former commands of after_push, which record their calls."""
        log = self.base / "service.log"
        service = self.base / "service.py"
        service.write_text(after_push_tests.SERVICE, encoding="utf-8")
        command = [sys.executable, str(service), str(log)]
        return log, {"close_ticket": [*command, "close"], "wait_ticket": [*command, "wait"]}

    def assert_gone(self, path, tip, prefix="archive/"):
        self.assertFalse(path.exists())
        self.assertFalse(self.branch_exists(BRANCH))
        self.assertEqual(self.tag(prefix + BRANCH), tip)


class Gestures(Push):
    """Requirement: A question or a gesture of the user puts the ticket in Waiting (the two gestures of a push)."""

    def simulate(self):
        (self.repo / "tools" / "simulation_geste.py").write_text("raise SystemExit(0)\n", encoding="utf-8")

    def ready(self):
        path = self.step_path(BRANCH, "R-12")
        return path, harness.subprocess.run(
            [sys.executable, "-I", str(self.repo / "tools" / "after_push.py"), "ready", "--ticket", "R-12", "--step", str(path)],
            env=self.env, cwd=self.base, capture_output=True, text=True, stdin=harness.subprocess.DEVNULL, timeout=90)

    def test_gesture_left_after_a_push(self):
        self.work()
        self.end(gesture="apply the data migration")
        self.assertEqual(self.status("R-12"), "Waiting")
        self.assertEqual(self.comments("R-12"), [f"On main: {self.head_of_main()[:7]}"])
        self.assertEqual(self.of("R-12")["expected"], "apply the data migration")
        self.passed()
        self.assert_open("R-12", "Waiting")

    def test_push_reserved_for_the_user(self):
        self.work()
        self.simulate()
        path, run = self.ready()
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(self.status("R-12"), "Waiting")
        self.assertIn(path.name, self.of("R-12")["expected"])
        self.run_step(path)
        self.assertEqual(self.comments("R-12"), [f"On main: {self.head_of_main()[:7]}"])
        self.assertEqual(self.status("R-12"), "Waiting")
        self.answered("R-12")
        self.assertEqual(self.status("R-12"), "Code")

    def test_gesture_of_the_user_without_the_ticket_settings(self):
        log, commands = self.old_commands()
        self.without_ticket_settings(wait_ticket=commands["wait_ticket"])
        self.work()
        self.simulate()
        _, run = self.ready()
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("setting ticket_life missing, no ticket written", run.stdout)
        self.assertFalse(log.exists())
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.log_lines(), [])


class GestureFailures(Push):
    """A gesture that cannot be recorded, or whose text cannot be read."""

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes every file")
    def test_gesture_not_recorded(self):
        log = self.base / "ticket-life.log"
        log.write_text("", encoding="utf-8")
        log.chmod(0o444)
        self.ticket_setting(log_file=str(log))
        self.work()
        (self.repo / "tools" / "simulation_geste.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        run = harness.subprocess.run(
            [sys.executable, "-I", str(self.repo / "tools" / "after_push.py"), "ready", "--ticket", "R-12", "--step",
             str(self.step_path(BRANCH, "R-12"))], env=self.env, cwd=self.base, capture_output=True, text=True,
            stdin=harness.subprocess.DEVNULL, timeout=90)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("log not writable", run.stdout)
        self.assertEqual(log.read_text(encoding="utf-8"), "")
        self.assertEqual(self.writes(), [])
        self.assert_open("R-12", "Code")

    def test_gesture_text_not_readable(self):
        for case in ("empty", "absent"):
            with self.subTest(case):
                self.setUp()
                self.work()
                gesture = self.base / "gesture.txt"
                if case == "empty":
                    gesture.write_text("", encoding="utf-8")
                path = self.step_path(BRANCH, "R-12")
                body = path.read_text(encoding="utf-8").replace('GESTURE_FILE=""\n', "")
                path.write_text(body.replace("GESTURE_LEFT=0", f'GESTURE_LEFT=1\nGESTURE_FILE="{gesture}"', 1), encoding="utf-8")
                run = self.run_step(path)
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                warnings = [line for line in run.stdout.splitlines() if line.startswith("after push: warning:")]
                self.assertEqual(len(warnings), 1, run.stdout)
                self.assertEqual(self.of("R-12")["expected"], f"gesture left after the push of {BRANCH}")


class RemovalRefusals(Push):
    """Requirement: A worktree is removed only when nothing is left in it (removal command, shared branch, tag, unknown start)."""

    def removal(self, code):
        """A removal command of the project that records its call, then removes the worktree, or fails with `code`."""
        script, record = self.base / "remove.py", self.base / "removed.json"
        script.write_text(REMOVAL, encoding="utf-8")
        self.ticket_setting(remove_command=[sys.executable, str(script), str(record), str(code)])
        return record

    def test_removal_command_of_the_project(self):
        record = self.removal(0)
        path, tip = self.work()
        self.event("set-aside", "--ticket", "R-12")
        self.assertEqual(json.loads(record.read_text(encoding="utf-8")), {"last": BRANCH, "tag": tip})
        self.assert_gone(path, tip)

    def test_removal_command_that_fails(self):
        record = self.removal(1)
        path, _ = self.work()
        self.event("set-aside", "--ticket", "R-12", code=1)
        self.assertTrue(record.exists(), "the removal command was not called")
        self.assertTrue(path.exists())
        self.assertTrue(self.branch_exists(BRANCH))
        self.assertEqual(self.writes(), [])
        self.assert_open("R-12", "Code")

    def test_branch_shared_with_an_open_ticket(self):
        self.ticket("R-15", "Code")
        path, _ = self.work(message="R-12 export\n\nTickets: R-12, R-15")
        for args in (("set-aside",), ("drop", "--reason-file", self.text("not needed"))):
            with self.subTest(args[0]):
                output = self.event(args[0], "--ticket", "R-12", *args[1:], code=1)
                self.assertIn("R-15", output)
                self.assertTrue(path.exists())
                self.assertEqual(self.writes(), [])

    def test_archive_tag_already_taken(self):
        start = self.head_of_main()
        self.git(self.repo, "tag", f"archive/{BRANCH}", start)
        path, _ = self.work()
        output = self.end()
        self.assertIn(f"archive tag archive/{BRANCH} is on another commit", output)
        self.assertTrue(path.exists())
        self.assertEqual(self.tag(f"archive/{BRANCH}"), start)

    def test_start_of_the_push_unknown(self):
        path, tip = self.work()
        self.git(self.repo, "push", "--quiet", "origin", f"{BRANCH}:main")
        run = harness.subprocess.run(
            [sys.executable, "-I", str(self.repo / "tools" / "after_push.py"), "done", "--branch", BRANCH, "--ticket", "R-12",
             "--from=", "--to", tip], env=self.env, cwd=self.base, capture_output=True, text=True, stdin=harness.subprocess.DEVNULL,
            timeout=90)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("start of the push unknown", run.stdout)
        self.assertTrue(path.exists())
        self.assertEqual(self.writes(), [])

    def test_ticket_settings_refused_at_the_end_of_a_push(self):
        self.ticket_setting(statuses={"wating": "On hold"})
        path, _ = self.work()
        output = self.end()
        self.assertIn("work left not judged", output)
        self.assertTrue(path.exists())
        self.assertEqual(self.writes(), [])


class Worktree(Push):
    """Requirement: A worktree is removed only when nothing is left in it."""

    def test_work_finished(self):
        path, tip = self.work()
        self.end()
        self.assert_gone(path, tip)

    def test_tag_prefix_of_the_project(self):
        self.ticket_setting(archive_tag_prefix="kept/")
        path, tip = self.work()
        self.end()
        self.assert_gone(path, tip, "kept/")
        self.assertEqual(self.tag(f"archive/{BRANCH}"), "")

    def test_end_of_a_push_without_the_ticket_settings(self):
        log, commands = self.old_commands()
        self.without_ticket_settings(**commands)
        path, tip = self.work()
        output = self.end()
        self.assertIn("setting ticket_life missing, no ticket written", output)
        self.assertFalse(log.exists())
        self.assertEqual(self.writes(), [])
        self.assert_gone(path, tip)

    def open_change(self):
        self.on_main("export spec", self.change("csv-export", "R-12"))

    def test_part_left_to_do(self):
        self.ticket("R-12", "Code")
        self.open_change()
        self.validate("R-12")
        path = self.worktree(BRANCH, "R-12 first part")
        output = self.end()
        self.assertIn("work left on R-12", output)
        self.assertTrue(path.exists())
        self.assertTrue(self.branch_exists(BRANCH))

    def test_specification_alone(self):
        path, tip = self.work("Spec", "R-12 export spec", self.change("csv-export", "R-12"))
        self.end()
        self.assert_gone(path, tip)

    def test_uncommitted_work_after_a_push(self):
        path, _ = self.work()
        (path / "app.txt").write_text("modified\n", encoding="utf-8")
        self.end()
        self.assertEqual((path / "app.txt").read_text(encoding="utf-8"), "modified\n")
        self.assertEqual(self.comments("R-12"), [f"On main: {self.head_of_main()[:7]}"])

    def test_uncommitted_work(self):
        path, _ = self.work()
        (path / "app.txt").write_text("modified\n", encoding="utf-8")
        for args in (("set-aside",), ("drop", "--reason-file", self.text("not needed"))):
            with self.subTest(args[0]):
                self.event(args[0], "--ticket", "R-12", *args[1:], code=1)
                self.assertEqual((path / "app.txt").read_text(encoding="utf-8"), "modified\n")
                self.assert_open("R-12", "Code")
                self.assertEqual(self.writes(), [])

    def test_no_removal_command(self):
        path, tip = self.work()
        self.event("set-aside", "--ticket", "R-12")
        self.assert_gone(path, tip)


class Suites(Push):
    """Requirement: A push starts the full suites when the project names them; and the red pass."""

    def suites(self, code):
        script = self.base / "suites.py"
        script.write_text(SUITES, encoding="utf-8")
        marker = self.base / "suites-ran"
        self.ticket_setting(suites_command=[sys.executable, str(script), str(marker), str(code)])
        return marker

    def test_suites_green_after_the_push(self):
        marker = self.suites(0)
        self.work()
        self.end()
        self.assertTrue(marker.exists())
        self.assert_delivered("R-12")

    def test_another_run_going_on(self):
        self.suites(75)
        self.work()
        output = self.end()
        self.assertIn("suites not started (another run is going on)", output)
        self.assert_open("R-12", "Code")

    def test_project_with_its_own_pass(self):
        marker = self.base / "suites-ran"
        self.work()
        self.end()
        self.assertEqual(self.comments("R-12"), [f"On main: {self.head_of_main()[:7]}"])
        self.assertFalse(marker.exists())
        self.assert_open("R-12", "Code")
        self.passed()
        self.assert_delivered("R-12")

    def test_incomplete_or_not_started_delivers_nothing(self):
        """Scenario "End of a push" of "An incomplete pass delivers and publishes nothing"."""
        cases = {2: "suites incomplete (code 2), no ticket delivered", 75: "suites not started (another run is going on)"}
        for code, message in cases.items():
            with self.subTest(code=code):
                self.setUp()
                marker = self.suites(code)
                self.work()
                output = self.end()
                self.assertTrue(marker.exists())
                self.assertIn(message, output)
                self.assertNotIn("suites red", output)
                self.assertEqual(self.git(self.repo, "for-each-ref", "refs/ticket-life/last-green-pass"), "")
                self.assert_open("R-12", "Code")

    def test_end_of_a_push(self):
        """Scenario "End of a push" of "Each suite run leaves one row": the real launcher, run by after_push.py."""
        records, seen = self.base / "records", self.base / "suite-environment"
        content = self.read_settings()
        content["ticket_life"]["suites_command"] = ["/bin/bash", str(harness.WORKSHOP / "tools" / "run_suites.sh")]
        content["launcher"] = {"timeout": 60, "records": str(records),
                               "suites": [{"name": "unit", "folder": "tests/unit", "command": f"env > '{seen}'; echo ok"}]}
        self.on_main("suites", {"tests/unit/present.txt": "x\n", "workshop.json": json.dumps(content)})
        self.work()
        self.end()
        names = [line.split("=")[0] for line in seen.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([n for n in names if n.startswith("RUN_SUITES_") and n != "RUN_SUITES_OVERLAP"], [])
        database = records / "runs.sqlite3"
        self.assertTrue(database.is_file(), "the pass of the push is not recorded")
        connection = sqlite3.connect(database)
        self.addCleanup(connection.close)
        self.assertEqual(connection.execute('SELECT "trigger", branch, ticket FROM "pass"').fetchall(),
                         [("push", BRANCH, "R-12")])

    def test_red_pass(self):
        marker = self.suites(1)
        self.work()
        self.end()
        self.assertTrue(marker.exists())
        self.assertEqual(self.comments("R-12"), [f"On main: {self.head_of_main()[:7]}"])
        self.assertEqual([item for item in self.writes() if "status" in item or "state" in item], [])
        self.assert_open("R-12", "Code")


if __name__ == "__main__":
    unittest.main()
