"""Requirement "A missing launch check refuses the full pass before any suite".

    python3 -I -B -m unittest discover -s tests/run_suites -p test_launch_checks.py -q

One test per scenario; the summary and another launcher are in tests/test_runs/test_summary.py.
"""
import json
import sqlite3
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lock_case import LockCase  # noqa: E402

REFUSED = "run_suites: refused before any suite: "
CHECKS = {"masking-review": "test -s reviews/masking.txt", "security-review": "test -s reviews/security.txt"}


class LaunchChecks(LockCase):
    def declare(self, checks=CHECKS, suites=None, masking=True, security=True, **launcher):
        """Three green suites unless said otherwise; each leaves a marker `<name>.ran`."""
        suites = suites or {name: f"touch '{self.tmp / (name + '.ran')}'; echo ok" for name in ("unit", "web", "api")}
        project = self.make_project("demo", suites, launch_checks=checks, **launcher)
        (project / "reviews").mkdir(exist_ok=True)
        for name, present in (("masking", masking), ("security", security)):
            path = project / "reviews" / f"{name}.txt"
            path.unlink(missing_ok=True)
            if present:
                path.write_text("read\n", encoding="utf-8")
        return project

    def ran(self):
        return sorted(path.stem for path in self.tmp.glob("*.ran"))

    def rows(self, query):
        connection = sqlite3.connect(self.records / "runs.sqlite3", timeout=10)
        try:
            return connection.execute(query).fetchall()
        finally:
            connection.close()

    def refused_names(self):
        if not self.rows("SELECT 1 FROM sqlite_master WHERE name = 'refused_check'"):
            return "the record has no table refused_check"
        return self.rows('SELECT name FROM refused_check ORDER BY name')

    def assert_refused(self, project, named):
        code, output = self.run_pass(project)
        self.assertEqual(code, 2, output)
        self.assertIn(REFUSED + named, output.splitlines())
        self.assertEqual(self.ran(), [], "a suite started")

    def test_a_review_mark_is_missing(self):
        tried = self.tmp / "need-tried"
        project = self.declare(masking=False, needs={"database": f"touch '{tried}'"})
        content = json.loads((project / "workshop.json").read_text(encoding="utf-8"))
        content["launcher"]["suites"][0]["needs"] = ["database"]
        (project / "workshop.json").write_text(json.dumps(content) + "\n", encoding="utf-8")
        began = time.monotonic()
        self.assert_refused(project, "masking-review (code 1)")
        self.assertLess(time.monotonic() - began, 25)
        self.assertTrue(tried.exists(), "the need was not tried: one start shows every gap")
        self.assertEqual(self.passes("result"), [("refused",)])
        self.assertEqual(self.refused_names(), [("masking-review",)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM suite_run"), [(0,)])

    def test_every_missing_mark_at_once(self):
        project = self.declare(masking=False, security=False)
        self.assert_refused(project, "masking-review (code 1), security-review (code 1)")
        self.assertEqual(self.refused_names(), [("masking-review",), ("security-review",)])

    def test_everything_in_one_block(self):
        project = self.declare(masking=False, needs={"test_database": "exit 1"}, user_gestures={"protected-path": "exit 92"})
        content = json.loads((project / "workshop.json").read_text(encoding="utf-8"))
        for suite in content["launcher"]["suites"]:
            if suite["name"] == "web":
                suite["needs"] = ["test_database"]
        (project / "workshop.json").write_text(json.dumps(content) + "\n", encoding="utf-8")
        code, output = self.run_pass(project)
        self.assertEqual(code, 2, output)
        lines = output.splitlines()
        block = [REFUSED + "masking-review (code 1)", "run_suites: cannot be proven here: web (test_database)",
                 "run_suites: reserved to the user: protected-path (code 92)"]
        self.assertIn(block[0], lines)
        start = lines.index(block[0])
        self.assertEqual(lines[start:start + 3], block, output)
        self.assertEqual(self.ran(), [], "a suite started")

    def test_every_mark_is_there(self):
        code, output = self.run_pass(self.declare())
        self.assertEqual(code, 0, output)
        self.assertEqual(self.ran(), ["api", "unit", "web"])
        self.assertEqual(self.refused_names(), [])

    def test_a_check_that_cannot_answer(self):
        cases = {"sleep 60": "masking-review (no answer in 10 s)",
                 "program-that-does-not-exist": "masking-review (code 127)"}
        for command, named in cases.items():
            with self.subTest(command=command):
                began = time.monotonic()
                self.assert_refused(self.declare({**CHECKS, "masking-review": command}), named)
                self.assertLess(time.monotonic() - began, 25)

    def test_a_named_check_gets_its_own_time_limit_and_the_message_says_it(self):
        project = self.declare({**CHECKS, "masking-review": "sleep 60"}, launch_check_seconds={"masking-review": 1})
        began = time.monotonic()
        self.assert_refused(project, "masking-review (no answer in 1 s)")
        self.assertLess(time.monotonic() - began, 8)

    def test_a_longer_limit_lets_a_slow_check_answer_while_another_check_keeps_10_s(self):
        # The one real wait above 10 s: a shorter one would not show that the limit can be raised.
        project = self.declare({"slow-review": "sleep 11", "stuck-review": "sleep 60"},
                               launch_check_seconds={"slow-review": 30})
        self.assert_refused(project, "stuck-review (no answer in 10 s)")

    def test_needs_and_gestures_ignore_the_limit_of_a_check_of_the_same_name(self):
        project = self.declare({"shared": "sleep 60", "unnamed-review": "sleep 2"}, launch_check_seconds={"shared": 1},
                               needs={"shared": "sleep 2"}, user_gestures={"shared": "sleep 2; exit 92"})
        content = json.loads((project / "workshop.json").read_text(encoding="utf-8"))
        content["launcher"]["suites"][0]["needs"] = ["shared"]
        (project / "workshop.json").write_text(json.dumps(content) + "\n", encoding="utf-8")
        code, output = self.run_pass(project)
        self.assertEqual(code, 2, output)
        lines = output.splitlines()
        self.assertIn(REFUSED + "shared (no answer in 1 s)", lines)
        self.assertIn("run_suites: reserved to the user: shared (code 92)", lines)
        self.assertNotIn("cannot be proven here", output)
        self.assertEqual(self.ran(), [], "a suite started")

    def test_wrong_time_limit_of_a_launch_check(self):
        tried = self.tmp / "tried"
        checks = {"masking-review": f"touch '{tried}'"}
        cases = {"zero": {"masking-review": 0}, "negative": {"masking-review": -1}, "fraction": {"masking-review": 1.5},
                 "whole float": {"masking-review": 20.0}, "text": {"masking-review": "20"}, "true": {"masking-review": True},
                 "null": {"masking-review": None}, "not an object": [20], "a single number": 20,
                 "undeclared name": {"other-review": 20}, "one good, one undeclared": {"masking-review": 20, "other-review": 20}}
        # A full pass, then named suites, where no check is tried: the setting is refused all the same.
        for label, value in cases.items():
            for names in ((), ("unit",)):
                with self.subTest(label, names=names):
                    code, output = self.run_pass(self.declare(checks, launch_check_seconds=value), *names)
                    self.assertEqual(code, 2, output)
                    self.assertIn("launcher.launch_check_seconds", output)
                    self.assertFalse(tried.exists(), "a check was tried")
                    self.assertEqual(self.ran(), [], "a suite started")

    def test_a_time_limit_without_any_declared_check(self):
        code, output = self.run_pass(self.declare(None, launch_check_seconds={"masking-review": 20}))
        self.assertEqual(code, 2, output)
        self.assertIn("launcher.launch_check_seconds", output)
        self.assertEqual(self.ran(), [], "a suite started")

    def test_the_same_check_stays_in_its_suite(self):
        project = self.declare(suites={"remove": "rm reviews/masking.txt; echo ok", "marks": "test -s reviews/masking.txt && echo ok"})
        code, output = self.run_pass(project)
        self.assertEqual(code, 1, output)
        self.assertEqual(self.rows("SELECT suite, result FROM suite_run ORDER BY suite"),
                         [("marks", "red"), ("remove", "green")])
        self.assertEqual(self.refused_names(), [])

    def test_the_place_is_taken_and_the_waiting_time(self):
        holder = self.held_by(self.waiting_project("other"))
        project = self.declare(masking=False)
        code, output = self.run_pass(project)
        self.assertEqual(code, 2, output)
        self.assertIn(REFUSED + "masking-review (code 1)", output.splitlines())
        self.assertNotIn("holds the place", output)
        self.release.touch()
        self.finish(holder)
        # Moved back in time, so that counting this refusal would show.
        connection = sqlite3.connect(self.records / "runs.sqlite3", timeout=10)
        connection.execute("UPDATE \"pass\" SET started = ? WHERE project = 'demo'", (int(time.time()) - 150,))
        connection.commit()
        connection.close()
        code, output = self.run_pass(self.declare())
        self.assertEqual(code, 0, output)
        self.assertEqual(self.passes("waited_seconds", "project = 'demo' AND result = 'green'"), [(0,)])

    def test_named_suites_and_no_check_declared(self):
        code, output = self.run_pass(self.declare(masking=False), "unit")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.ran(), ["unit"])
        code, output = self.run_pass(self.declare(masking=False), "unit", RUN_SUITES_TRIGGER="author")
        self.assertEqual(code, 0, output)
        self.assert_refused_after_removing_markers()
        code, output = self.run_pass(self.declare(None, masking=False))
        self.assertEqual(code, 0, output)
        self.assertEqual(self.ran(), ["api", "unit", "web"])

    def assert_refused_after_removing_markers(self):
        """The same project, launched without a name, is refused: the check is declared and does refuse."""
        for path in self.tmp.glob("*.ran"):
            path.unlink()
        self.assert_refused(self.declare(masking=False), "masking-review (code 1)")

    def test_some_suites_only_before_a_push(self):
        project = self.declare(masking=False)
        code, output = self.run_pass(project, "unit", CLAUDECODE="1", RUN_SUITES_TRIGGER="push")
        self.assertEqual(code, 2, output)
        self.assertIn(REFUSED + "masking-review (code 1)", output.splitlines())
        self.assertEqual(self.ran(), [], "a suite started")
        self.assertEqual(self.passes('kind, "trigger", result'), [("named", "push", "refused")])
        self.assertEqual(self.refused_names(), [("masking-review",)])
        code, output = self.run_pass(self.declare(), "unit", CLAUDECODE="1", RUN_SUITES_TRIGGER="push")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.ran(), ["unit"])

    def test_unknown_trigger(self):
        code, output = self.run_pass(self.declare(), "unit", RUN_SUITES_TRIGGER="Push")
        self.assertEqual(code, 2, output)
        self.assertIn("RUN_SUITES_TRIGGER", output)
        self.assertEqual(self.ran(), [], "a suite started")

    def test_wrong_setting(self):
        for value in (["true"], {"masking review": "true"}, {"masking-review": ""}):
            with self.subTest(value=value):
                code, output = self.run_pass(self.declare(value))
                self.assertEqual(code, 2, output)
                self.assertIn("launcher.launch_checks", output)
                self.assertEqual(self.ran(), [], "a suite started")


GESTURE = "if cmp -s settings/rules.txt settings/main.txt; then exit 0; else echo settings/rules.txt; exit 92; fi"
RESERVED = "run_suites: reserved to the user: protected-path "


class UserGestures(LockCase):
    """Requirement "A gesture reserved to the user is announced at launch"."""

    def declare(self, gestures={"protected-path": GESTURE}, differs=True):
        project = self.make_project("demo", {name: f"touch '{self.tmp / (name + '.ran')}'; echo ok" for name in ("unit", "web", "api")},
                                    user_gestures=gestures)
        (project / "settings").mkdir(exist_ok=True)
        (project / "settings" / "main.txt").write_text("rule\n", encoding="utf-8")
        (project / "settings" / "rules.txt").write_text("other\n" if differs else "rule\n", encoding="utf-8")
        for path in self.tmp.glob("*.ran"):
            path.unlink()
        return project

    def ran(self):
        return sorted(path.stem for path in self.tmp.glob("*.ran"))

    def suite_lines(self, lines):
        return [index for index, line in enumerate(lines) if " tests · " in line]

    def test_a_gesture_will_be_needed(self):
        code, output = self.run_pass(self.declare())
        self.assertEqual(code, 0, output)
        lines = output.splitlines()
        self.assertIn(RESERVED + "(code 92)", lines)
        self.assertIn("settings/rules.txt", lines)
        named, first = lines.index(RESERVED + "(code 92)"), self.suite_lines(lines)[0]
        self.assertLess(lines.index("settings/rules.txt"), named)
        self.assertLess(named, first)
        self.assertEqual(self.ran(), ["api", "unit", "web"])

    def test_no_gesture(self):
        # Control: the same declaration does announce when the file differs.
        self.assertIn(RESERVED + "(code 92)", self.run_pass(self.declare())[1].splitlines())
        for project in (dict(differs=False), dict(gestures=None)):
            with self.subTest(project):
                code, output = self.run_pass(self.declare(**project))
                self.assertEqual(code, 0, output)
                self.assertNotIn("reserved to the user", output)

    def test_a_command_that_cannot_answer(self):
        began = time.monotonic()
        code, output = self.run_pass(self.declare({"protected-path": "sleep 60"}))
        self.assertLess(time.monotonic() - began, 25)
        self.assertEqual(code, 0, output)
        self.assertIn(RESERVED + "(no answer in 10 s)", output.splitlines())
        self.assertEqual(self.ran(), ["api", "unit", "web"])

    def test_named_suites_and_wrong_setting(self):
        tried = self.tmp / "tried"
        gestures = {"protected-path": f"touch '{tried}'; {GESTURE}"}
        code, output = self.run_pass(self.declare(gestures), "unit")
        self.assertEqual(code, 0, output)
        self.assertFalse(tried.exists(), "the command was tried")
        self.assertNotIn("reserved to the user", output)
        code, output = self.run_pass(self.declare(gestures), "unit", RUN_SUITES_TRIGGER="push")
        self.assertEqual(code, 0, output)
        lines = output.splitlines()
        self.assertIn(RESERVED + "(code 92)", lines)
        self.assertLess(lines.index(RESERVED + "(code 92)"), self.suite_lines(lines)[0])
        self.assertEqual(self.ran(), ["unit"])
        code, output = self.run_pass(self.declare(["true"]))
        self.assertEqual(code, 2, output)
        self.assertIn("launcher.user_gestures", output)
        self.assertEqual(self.ran(), [], "a suite started")


if __name__ == "__main__":
    unittest.main()
