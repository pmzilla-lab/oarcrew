"""Requirements: real data protected at every launch (push scenarios), the project's refusals are played as on main, the database pass
in a push, one full run at a time (push scenarios) (2-3-0-short-branches).

    python3.15 -I -B -m unittest discover -s tests/push_workshop -p test_project_refusals.py -q

Interfaces fixed here, beside those of test_project_case: a check that returns to the user says "gesture of the user".
"""
import fcntl
import json
import sys
import unittest

from test_project_case import ProjectCase

TOUCH = {"src/alpha.txt": "fine\nmore\n"}


class DataChecks(ProjectCase):
    def guarded(self, **more):
        """Main declares the data check "guard", started by tools/guard.sh, green while no file says "bad" in it."""
        self.mark = self.tmp / "guard-ran"
        script = f"echo ran >> '{self.mark}'\ntest ! -e '{self.tmp / 'refuse'}'\n"
        return self.project(files={"tools/guard.sh": script},
                            launcher={"launch_checks": {"guard": "sh tools/guard.sh"}, "data_checks": ["guard"],
                                      "removed_variables": ["INVENTED_DATABASE"]}, **more)

    def test_a_check_neutered_and_undeclared_on_the_local_main_only_still_runs(self):
        content = self.guarded()
        bare = {key: value for key, value in content["launcher"].items() if key not in ("launch_checks", "data_checks")}
        self.commit({"tools/guard.sh": "exit 0\n", "workshop.json": json.dumps({"launcher": bare}) + "\n"})
        (self.tmp / "refuse").touch()
        tip = self.branch(TOUCH)
        self.held_back(self.run_push(tip), "guard")
        self.assertTrue(self.mark.exists())
        self.assertEqual(self.played(), [])

    def test_a_data_check_of_main_runs_although_the_laid_copy_does_not_hold_it(self):
        content = self.guarded()
        bare = {"launcher": {key: value for key, value in content["launcher"].items()
                             if key not in ("launch_checks", "data_checks", "removed_variables")}}
        self.lay_copy(json.dumps(bare))
        (self.tmp / "refuse").touch()
        tip = self.branch(TOUCH)
        self.held_back(self.run_push(tip), "guard")
        self.assertEqual(self.played(), [])

    def test_an_untracked_settings_file_leaves_the_checks_of_the_laid_copy(self):
        self.guarded(tracked=False)
        tip = self.branch(TOUCH)
        (self.tmp / "refuse").touch()
        self.held_back(self.run_push(tip), "guard")
        (self.tmp / "refuse").unlink()
        self.pushed(self.run_push(tip), tip, "alpha")

    def test_untracked_settings_and_an_unreadable_laid_copy_push_nothing(self):
        self.guarded(tracked=False)
        self.lay_copy("not json\n")
        tip = self.branch(TOUCH)
        self.held_back(self.run_push(tip), "workshop.json")

    def test_a_change_of_a_file_that_a_data_check_starts_needs_argus(self):
        self.guarded()
        change = {"tools/guard.sh": "exit 0\n"}
        tip = self.branch(change)
        self.held_back(self.run_push(tip), "tools/guard.sh", "review by Argus")
        self.line(tip, "Argus")
        self.pushed(self.run_push(tip), tip)

    def test_a_branch_that_removes_a_data_check_keeps_the_check_of_main_and_needs_argus(self):
        content = self.guarded()
        launcher = {key: value for key, value in content["launcher"].items() if key not in ("launch_checks", "data_checks")}
        tip = self.branch({"workshop.json": json.dumps({"launcher": launcher}) + "\n"})
        self.held_back(self.run_push(tip), "review by Argus")
        self.line(tip, "Argus")
        self.mark.unlink(missing_ok=True)
        (self.tmp / "refuse").touch()
        self.held_back(self.run_push(tip), "guard")
        self.assertTrue(self.mark.exists())

    def test_a_branch_that_removes_a_removed_variable_needs_argus(self):
        content = self.guarded()
        launcher = {**content["launcher"], "removed_variables": []}
        tip = self.branch({"workshop.json": json.dumps({"launcher": launcher}) + "\n"})
        self.held_back(self.run_push(tip), "review by Argus")
        self.line(tip, "Argus")
        self.pushed(self.run_push(tip), tip)

    def test_no_inherited_variable_reaches_the_suites_and_checks(self):
        seen = self.tmp / "env"
        say = f"echo \"${{INVENTED_DATABASE:-none}} ${{INVENTED_OTHER:-none}}\" >> '{seen}'\n"
        self.ran = self.tmp / "ran"
        self.project(files={"tools/guard.sh": say, "tests/alpha/run.sh": say + self.suite("alpha")},
                     launcher={"launch_checks": {"guard": "sh tools/guard.sh"}, "data_checks": ["guard"]})
        tip = self.branch(TOUCH)
        done = self.run_push(tip, env={"INVENTED_DATABASE": "somewhere", "INVENTED_OTHER": "value"})
        self.pushed(done, tip, "alpha")
        self.assertEqual(seen.read_text(encoding="utf-8").splitlines(), ["none none", "none none"])


class ProjectRefusals(ProjectCase):
    CHECK = "checks/word.sh"
    WORD = 'if grep -q zorblat "$PUSH_COPY/src/alpha.txt"; then exit 1; fi\n'
    BROUGHT = {"src/alpha.txt": "fine\nzorblat\n"}

    def judged(self, script=WORD, returns=None, **more):
        entry = {"command": f"sh {self.CHECK}", "files": [self.CHECK]}
        if returns is not None:
            entry["returns_to_user"] = returns
        files = {} if script is None else {self.CHECK: script}
        return self.project(files=files, sections={"push": {"refusal_checks": {"word": entry}}}, **more)

    def test_a_refusal_check_of_main_refuses_what_it_judges_and_lets_the_rest_pass(self):
        self.judged()
        tip = self.branch(self.BROUGHT)
        self.held_back(self.run_push(tip), "word")
        tip = self.branch(TOUCH)
        self.pushed(self.run_push(tip), tip)

    def test_a_judge_neutered_and_undeclared_on_the_local_main_only_still_refuses(self):
        content = self.judged()
        self.commit({self.CHECK: "exit 0\n", "workshop.json": json.dumps({"launcher": content["launcher"]}) + "\n"})
        tip = self.branch(self.BROUGHT)
        self.held_back(self.run_push(tip), "word")

    def test_a_branch_that_neuters_a_declared_helper_of_the_check_is_still_judged_by_main(self):
        helper = "checks/helper.sh"
        entry = {"command": f"sh {self.CHECK}", "files": [self.CHECK, helper]}
        self.project(files={self.CHECK: f"sh {helper}\n", helper: self.WORD},
                     sections={"push": {"refusal_checks": {"word": entry}}})
        tip = self.branch({**self.BROUGHT, helper: "exit 0\n"}, reviewer="Argus")
        self.held_back(self.run_push(tip), "word")

    def test_a_branch_that_edits_or_removes_the_judge_is_still_judged_by_main(self):
        for label in ("edits the file", "removes the file", "removes the declaration"):
            with self.subTest(branch=label):
                self.again()
                content = self.judged()
                no_declaration = json.dumps({"launcher": content["launcher"]}) + "\n"
                files, removed = {"edits the file": ({self.CHECK: "exit 0\n"}, ()),
                                  "removes the file": ({}, (self.CHECK,)),
                                  "removes the declaration": ({"workshop.json": no_declaration}, ())}[label]
                tip = self.branch({**self.BROUGHT, **files}, removed=removed, reviewer="Argus")
                self.held_back(self.run_push(tip), "word")

    def test_a_check_that_returns_to_the_user_refuses_and_says_it_is_their_gesture(self):
        self.judged("exit 7\n", returns=7)
        tip = self.branch(TOUCH)
        self.held_back(self.run_push(tip), "word", "gesture of the user")

    def test_a_check_of_main_that_is_absent_crashes_or_hangs_pushes_nothing(self):
        for label, script in (("absent", None), ("crashes", "kill -SEGV $$\n"), ("hangs", "sleep 40\n")):
            with self.subTest(check=label):
                self.again()
                self.judged(script, command_time_limit=2)
                tip = self.branch(TOUCH)
                self.held_back(self.run_push(tip), "word")


class DatabasePass(ProjectCase):
    NAMES = ("alpha", "store", "shelf")

    def database(self, start=None, suites=("store", "shelf"), files=None, **more):
        """Main declares a database pass; start and stop note themselves in the file of the suites that ran."""
        self.ran = self.tmp / "ran"
        start = start or f"echo start >> '{self.ran}'"
        pass_ = {"start": start, "stop": f"echo stop >> '{self.ran}'", "suites": list(suites)}
        return self.project(files=files, names=self.NAMES, sections={"push": {"database_pass": pass_}}, **more)

    def order(self):
        return self.ran.read_text(encoding="utf-8").split() if self.ran.exists() else []

    def test_touched_database_suites_run_one_at_a_time_between_start_and_stop(self):
        alone = f"mkdir '{self.tmp / 'busy'}' || exit 1\nsleep 1\nrmdir '{self.tmp / 'busy'}'\n"
        self.ran = self.tmp / "ran"
        files = {f"tests/{name}/run.sh": alone + self.suite(name) for name in ("store", "shelf")}
        self.database(files=files, launcher={"parallel": 4})
        tip = self.branch({"src/store.txt": "fine\nmore\n", "src/shelf.txt": "fine\nmore\n"})
        self.pushed(self.run_push(tip), tip)
        order = self.order()
        self.assertEqual((order[0], sorted(order[1:-1]), order[-1]), ("start", ["shelf", "store"], "stop"))

    def test_a_branch_that_empties_or_drops_the_database_pass_still_gets_the_pass_of_main(self):
        for label in ("empties its suites", "drops it"):
            with self.subTest(branch=label):
                self.again()
                content = self.database()
                if label == "drops it":
                    del content["push"]
                else:
                    content["push"]["database_pass"]["suites"] = []
                tip = self.branch({"src/store.txt": "fine\nmore\n", "workshop.json": json.dumps(content) + "\n"},
                                  reviewer="Argus")
                self.pushed(self.run_push(tip), tip)
                # workshop.json is covered by no suite: every suite runs, and both database suites of main stay in the pass.
                steps = [step for step in self.order() if step != "alpha"]
                self.assertEqual((steps[0], sorted(steps[1:-1]), steps[-1]), ("start", ["shelf", "store"], "stop"))

    def test_the_database_is_stopped_when_a_database_suite_is_red(self):
        self.database()
        tip = self.branch({"src/store.txt": "bad\n"})
        self.held_back(self.run_push(tip))
        self.assertEqual(self.order(), ["start", "store", "stop"])

    def test_the_start_command_read_is_that_of_main(self):
        content = self.database()
        content["push"]["database_pass"]["start"] = f"echo other >> '{self.ran}'"
        tip = self.branch({"src/store.txt": "fine\nmore\n", "workshop.json": json.dumps(content) + "\n"}, reviewer="Argus")
        done = self.run_push(tip)
        self.assertEqual(done.returncode, 0, done.all)
        self.assertIn("start", self.order())
        self.assertNotIn("other", self.order())

    def test_a_required_database_suite_runs_with_the_database(self):
        self.database(suites=("store",), files={"lists/required.txt": "store\n"}, required_suites="lists/required.txt")
        tip = self.branch(TOUCH)
        self.pushed(self.run_push(tip), tip)
        self.assertEqual([step for step in self.order() if step in ("start", "store", "stop")], ["start", "store", "stop"])

    def test_a_database_that_fails_to_start_or_hangs_pushes_nothing(self):
        for label, start in (("fails", "false"), ("hangs", "sleep 40")):
            with self.subTest(start=label):
                self.again()
                self.database(start=start, command_time_limit=2)
                tip = self.branch({"src/store.txt": "fine\nmore\n"})
                self.held_back(self.run_push(tip), "database")

    def test_a_skipped_database_test_pushes_nothing(self):
        test = ("import unittest\n\n\nclass Store(unittest.TestCase):\n    def test_kept(self):\n        pass\n\n"
                "    def test_left(self):\n        self.skipTest('no database')\n")
        self.ran = self.tmp / "ran"
        content = self.database(suites=("store",), files={"tests/store/test_store.py": test})
        content["launcher"]["suites"][1]["command"] = f"{sys.executable} -B -m unittest discover -s tests/store"
        self.git(self.repo, "checkout", "--quiet", "main")
        self.base = self.commit({"workshop.json": json.dumps(content) + "\n"})
        self.git(self.remote, "fetch", "--quiet", "--no-tags", str(self.repo), "main")
        self.git(self.remote, "update-ref", "refs/heads/main", self.base)
        self.lay_copy(json.dumps(content))
        tip = self.branch({"tests/store/cases.txt": "one more\n"})
        self.held_back(self.run_push(tip), "skipped")


class Place(ProjectCase):
    def placed(self, **more):
        self.place = self.tmp / "place"
        self.place.mkdir()
        launcher = {"heavy_lock": str(self.place), **more.pop("launcher", {})}
        return self.project(launcher=launcher, **more)

    def held(self):
        holder = open(self.place / "place.1", "a", encoding="utf-8")
        self.addCleanup(holder.close)
        fcntl.flock(holder, fcntl.LOCK_EX)

    def test_a_push_of_every_suite_does_not_wait_for_the_place(self):
        self.placed()
        tip = self.branch({"notes.txt": "word\n"})
        self.held()
        self.held_back(self.run_push(tip), code=75)
        self.assertEqual(self.played(), [])

    def test_a_push_with_the_database_pass_does_not_wait_for_the_place(self):
        self.ran = self.tmp / "ran"
        pass_ = {"start": f"echo start >> '{self.ran}'", "stop": "true", "suites": ["alpha"]}
        self.placed(sections={"push": {"database_pass": pass_}})
        tip = self.branch(TOUCH)
        self.held()
        self.held_back(self.run_push(tip), code=75)
        self.assertEqual(self.played(), [])

    def test_a_push_of_some_suites_without_database_does_not_need_the_place(self):
        self.placed()
        tip = self.branch(TOUCH)
        self.held()
        self.pushed(self.run_push(tip), tip, "alpha")

    def test_a_push_of_every_suite_holds_the_place_while_its_suites_run(self):
        seen = self.tmp / "seen"
        probe = ("import fcntl, sys\n"
                 "with open(sys.argv[1], 'a') as place:\n"
                 "    try:\n        fcntl.flock(place, fcntl.LOCK_EX | fcntl.LOCK_NB)\n        print('free')\n"
                 "    except OSError:\n        print('held')\n")
        self.ran = self.tmp / "ran"
        line = f"{sys.executable} -B probe.py '{self.tmp / 'place' / 'place.1'}' >> '{seen}'\n"
        self.placed(files={"probe.py": probe, "tests/alpha/run.sh": line + self.suite("alpha")})
        tip = self.branch({"notes.txt": "word\n"})
        self.pushed(self.run_push(tip), tip, "alpha", "beta", "gamma")
        self.assertEqual(seen.read_text(encoding="utf-8").split(), ["held"])


if __name__ == "__main__":
    unittest.main()
