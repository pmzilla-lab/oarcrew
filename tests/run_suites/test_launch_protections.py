"""Requirements "First suites", "Real data is protected at every launch" (the launcher's part) and "One full run at a time".

    python3 -I -B -m unittest discover -s tests/run_suites -p test_launch_protections.py -q

Settings launcher.first_suites, launcher.data_checks, launcher.removed_variables and the flag run_suites.sh --database.
Every project, variable and value here is invented; every lock is a folder of the test.
"""
import fcntl
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lock_case import HELD, LockCase  # noqa: E402
from test_parallel import PROBE  # noqa: E402

REFUSED = "run_suites: refused before any suite: "
LISTED = ("DEMO_DB_PASSWORD", "DEMO_TRACKER_TOKEN")


class ProtectionCase(LockCase):
    def marking(self, names):
        """Suites that leave `<name>.ran`."""
        return {name: f"touch '{self.tmp / (name + '.ran')}'; echo ok" for name in names}

    def ran(self):
        return sorted(path.stem for path in self.tmp.glob("*.ran"))

    def clear_markers(self):
        for path in self.tmp.glob("*.ran"):
            path.unlink()

    def assert_setting_refused(self, project, *words, names=()):
        code, output = self.run_pass(project, *names)
        self.assertEqual(code, 2, output)
        for word in words:
            self.assertIn(word, output)
        self.assertEqual(self.ran(), [], "a suite started")


class DataChecks(ProtectionCase):
    def declare(self, data_checks=("guard",), guard="exit 1", **launcher):
        checks = {"guard": f"echo x >> '{self.tmp / 'guard.tried'}'; {guard}",
                  "review": f"echo x >> '{self.tmp / 'review.tried'}'; exit 0"}
        return self.make_project("demo", self.marking(("unit", "web")), launch_checks=checks,
                                 data_checks=list(data_checks), **launcher)

    def tried(self, name):
        path = self.tmp / f"{name}.tried"
        return len(path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0

    def test_a_failing_data_check_refuses_a_named_suite(self):
        code, output = self.run_pass(self.declare(), "unit")
        self.assertEqual(code, 2, output)
        self.assertIn(REFUSED + "guard (code 1)", output.splitlines())
        self.assertEqual(self.ran(), [], "a suite started")
        self.assertEqual(self.passes("kind, result"), [("named", "refused")])

    def test_a_failing_data_check_refuses_every_form_of_launch(self):
        cases = {"full": ((), {}), "named for a push": (("unit",), {"RUN_SUITES_TRIGGER": "push"}),
                 "full with --database": (("--database",), {}), "named with --database": (("--database", "unit"), {})}
        for label, (names, environment) in cases.items():
            with self.subTest(label):
                code, output = self.run_pass(self.declare(), *names, **environment)
                self.assertEqual(code, 2, output)
                self.assertIn(REFUSED + "guard (code 1)", output.splitlines())
                self.assertEqual(self.ran(), [], "a suite started")

    def test_a_named_launch_tries_the_data_checks_and_no_other_check(self):
        code, output = self.run_pass(self.declare(guard="exit 0"), "unit")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.ran(), ["unit"])
        self.assertEqual((self.tried("guard"), self.tried("review")), (1, 0), output)

    def test_a_full_launch_tries_each_check_once(self):
        code, output = self.run_pass(self.declare(guard="exit 0"))
        self.assertEqual(code, 0, output)
        self.assertEqual(self.ran(), ["unit", "web"])
        self.assertEqual((self.tried("guard"), self.tried("review")), (1, 1), output)

    def test_a_data_check_that_is_not_a_launch_check_is_refused_before_anything(self):
        for names in ((), ("unit",)):
            with self.subTest(names=names):
                project = self.declare(("guard", "absent-check"), guard="exit 0")
                self.assert_setting_refused(project, "launcher.data_checks", "absent-check", names=names)
                self.assertEqual((self.tried("guard"), self.tried("review")), (0, 0), "a check was tried")

    def test_a_data_check_without_any_launch_check_is_refused(self):
        project = self.make_project("demo", self.marking(("unit",)), data_checks=["guard"])
        self.assert_setting_refused(project, "launcher.data_checks", "guard")

    def test_data_checks_that_are_not_a_list_of_names_are_refused(self):
        for value in ("guard", {"guard": "true"}, [1], [""]):
            with self.subTest(value=value):
                project = self.make_project("demo", self.marking(("unit",)), launch_checks={"guard": "true"},
                                            data_checks=value)
                self.assert_setting_refused(project, "launcher.data_checks")


class RemovedVariables(ProtectionCase):
    def declare(self, **launcher):
        """Two suites and a data check that each write what they see of the listed variables and of one unlisted."""
        seen = " ".join("\"${%s-absent}\"" % name for name in (*LISTED, "DEMO_UNLISTED"))
        command = "echo {seen} > '{path}'; {then}"
        suites = {name: command.format(seen=seen, path=self.tmp / f"{name}.seen", then="echo ok") for name in ("unit", "web")}
        checks = {"guard": command.format(seen=seen, path=self.tmp / "guard.seen", then="true")}
        return self.make_project("demo", suites, launch_checks=checks, data_checks=["guard"],
                                 removed_variables=list(LISTED), **launcher)

    def seen_after(self, *names):
        for path in self.tmp.glob("*.seen"):
            path.unlink()
        code, output = self.run_pass(self.declare(), *names, DEMO_DB_PASSWORD="invented-one",
                                     DEMO_TRACKER_TOKEN="invented-two", DEMO_UNLISTED="invented-three")
        self.assertEqual(code, 0, output)
        return {path.stem: path.read_text(encoding="utf-8").strip() for path in self.tmp.glob("*.seen")}

    def test_a_listed_variable_is_absent_from_a_named_suite_and_its_data_check(self):
        gone = "absent absent invented-three"
        self.assertEqual(self.seen_after("unit"), {"unit": gone, "guard": gone})

    def test_a_listed_variable_is_absent_from_every_suite_and_check_of_a_full_launch(self):
        gone = "absent absent invented-three"
        self.assertEqual(self.seen_after(), {"unit": gone, "web": gone, "guard": gone})

    def test_a_need_and_a_user_gesture_of_a_full_launch_do_not_see_a_listed_variable(self):
        seen = " ".join("\"${%s-absent}\"" % name for name in (*LISTED, "DEMO_UNLISTED"))
        record = lambda name: f"echo {seen} > '{self.tmp / (name + '.seen')}'"
        project = self.make_project("demo", self.marking(("unit",)), needs={"base": record("need")},
                                    user_gestures={"deploy": record("gesture")}, removed_variables=list(LISTED))
        content = json.loads((project / "workshop.json").read_text(encoding="utf-8"))
        content["launcher"]["suites"][0]["needs"] = ["base"]   # a need is tried only when an asked suite has it
        (project / "workshop.json").write_text(json.dumps(content) + "\n", encoding="utf-8")
        code, output = self.run_pass(project, DEMO_DB_PASSWORD="invented-one", DEMO_TRACKER_TOKEN="invented-two",
                                     DEMO_UNLISTED="invented-three")
        self.assertEqual(code, 0, output)
        found = {path.stem: path.read_text(encoding="utf-8").strip() for path in self.tmp.glob("*.seen")}
        gone = "absent absent invented-three"
        self.assertEqual(found, {"need": gone, "gesture": gone})

    def test_database_keeps_the_listed_variables(self):
        kept = "invented-one invented-two invented-three"
        self.assertEqual(self.seen_after("--database"), {"unit": kept, "web": kept, "guard": kept})

    def test_database_keeps_them_for_a_named_suite_too(self):
        kept = "invented-one invented-two invented-three"
        self.assertEqual(self.seen_after("--database", "web"), {"web": kept, "guard": kept})

    def test_removed_variables_that_are_not_a_list_of_names_are_refused(self):
        for value in ("DEMO_DB_PASSWORD", {"DEMO_DB_PASSWORD": True}, [1], [""]):
            with self.subTest(value=value):
                project = self.make_project("demo", self.marking(("unit",)), removed_variables=value)
                self.assert_setting_refused(project, "launcher.removed_variables")


class ProbeCase(ProtectionCase):
    def setUp(self):
        super().setUp()
        self.events = self.tmp / "events"

    def declare(self, suites, serial=(), **launcher):
        """`suites`: name -> options of the probe of test_parallel.py."""
        commands = {name: f"python3 -I -B probe.py '{self.events}' {name} {options}" for name, options in suites.items()}
        project = self.make_project("demo", commands, **launcher)
        (project / "probe.py").write_text(PROBE, encoding="utf-8")
        content = json.loads((project / "workshop.json").read_text(encoding="utf-8"))
        for suite in content["launcher"]["suites"]:
            if suite["name"] in serial:
                suite["serial"] = True
        (project / "workshop.json").write_text(json.dumps(content) + "\n", encoding="utf-8")
        return project

    def log(self):
        if not self.events.exists():
            return []
        return [tuple(line.split()[:2]) for line in self.events.read_text(encoding="utf-8").splitlines()]

    def assert_one_after_the_other(self, events, names, output):
        """`events` is start then end of each of `names`, never two at once, in either order."""
        order = [name for event, name in events if event == "start"]
        self.assertEqual(sorted(order), sorted(names), output)
        self.assertEqual(events, [(event, name) for name in order for event in ("start", "end")], output)


class DatabaseRun(ProbeCase):
    def test_database_runs_one_suite_at_a_time_whatever_the_parallel_setting(self):
        project = self.declare({"a": "", "b": "", "c": ""}, parallel=4)
        code, output = self.run_pass(project, "--database")
        self.assertEqual(code, 0, output)
        self.assert_one_after_the_other(self.log(), ["a", "b", "c"], output)

    def test_database_with_named_suites_runs_them_one_at_a_time(self):
        project = self.declare({"a": "", "b": "", "c": ""}, parallel=4)
        code, output = self.run_pass(project, "--database", "c", "a")
        self.assertEqual(code, 0, output)
        self.assert_one_after_the_other(self.log(), ["a", "c"], output)


class FirstSuites(ProbeCase):
    # The two first suites are declared last, one of them serial, and stay open long enough for an overlap to show.
    SUITES = {"a": "--meet a,b", "b": "--meet a,b", "early": "--more 1", "early_serial": "--more 1"}
    FIRST = ["early", "early_serial"]

    def test_first_suites_end_one_after_the_other_before_another_starts(self):
        project = self.declare(self.SUITES, serial=("early_serial",), parallel=4, first_suites=self.FIRST)
        code, output = self.run_pass(project)
        self.assertEqual(code, 0, output)
        self.assert_one_after_the_other(self.log()[:4], self.FIRST, output)
        self.assertEqual(sorted(name for event, name in self.log()[4:] if event == "start"), ["a", "b"], output)

    def test_a_named_launch_that_holds_a_first_suite_runs_it_before_the_others(self):
        project = self.declare(self.SUITES, parallel=4, first_suites=self.FIRST)
        code, output = self.run_pass(project, "a", "b", "early")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.log()[:2], [("start", "early"), ("end", "early")], output)
        self.assertEqual(sorted(name for event, name in self.log() if event == "start"), ["a", "b", "early"], output)

    def assert_first_then_declared_order(self, names, **launcher):
        project = self.declare({"a": "", "b": "", "early": ""}, first_suites=["early"], **launcher)
        code, output = self.run_pass(project, *names)
        self.assertEqual(code, 0, output)
        self.assertEqual(self.log(), [(event, name) for name in ("early", "a", "b") for event in ("start", "end")], output)

    def test_without_the_parallel_setting_a_first_suite_declared_last_runs_first(self):
        self.assert_first_then_declared_order(())

    def test_with_database_a_first_suite_declared_last_runs_first(self):
        self.assert_first_then_declared_order(("--database",), parallel=4)

    def test_a_red_first_suite_does_not_stop_the_others(self):
        suites = {"a": "", "early": "--then 7", "early_two": ""}
        project = self.declare(suites, parallel=4, first_suites=["early", "early_two"])
        code, output = self.run_pass(project)
        self.assertEqual(code, 1, output)
        self.assert_one_after_the_other(self.log()[:4], ["early", "early_two"], output)
        self.assertEqual(self.log()[4:], [("start", "a"), ("end", "a")], output)

    def test_a_first_suite_that_is_not_declared_is_refused_before_anything(self):
        for names in ((), ("unit",)):
            with self.subTest(names=names):
                project = self.make_project("demo", self.marking(("unit",)), first_suites=["unit", "nowhere"])
                self.assert_setting_refused(project, "launcher.first_suites", "nowhere", names=names)

    def test_first_suites_that_are_not_a_list_of_names_are_refused(self):
        for value in ("unit", {"unit": True}, [1], [""]):
            with self.subTest(value=value):
                project = self.make_project("demo", self.marking(("unit",)), first_suites=value)
                self.assert_setting_refused(project, "launcher.first_suites")


class OneFullRun(ProtectionCase):
    def taken_place(self):
        """The place held as the push command holds it: a lock on the open file place.1."""
        handle = os.open(self.lock / "place.1", os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, handle)
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.write(handle, b"trigger push, branch demo, ticket unknown, since 00:00\n")

    def assert_place_taken(self, *names):
        project = self.make_project("demo", self.marking(("unit",)))
        self.taken_place()
        code, output = self.run_pass(project, *names)
        self.assertEqual(code, 75, output)
        self.assertIn(HELD + "trigger push, branch demo, ticket unknown, since 00:00", output.splitlines())
        self.assertEqual(self.ran(), [], "a suite started")

    def test_a_full_run_exits_75_while_the_place_is_held(self):
        # Existing behaviour, kept under test.
        self.assert_place_taken()

    def test_a_full_run_with_database_is_still_a_full_run(self):
        self.assert_place_taken("--database")


if __name__ == "__main__":
    unittest.main()
