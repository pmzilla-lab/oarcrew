"""Review findings on tools/push_workshop.py and tools/after_push.py (#467, 2-3-0-short-branches).

    python3.15 -I -B -m unittest discover -s tests/push_workshop -p test_project_review.py -q

Interfaces: none beside those of test_project_case and test_project_main. A push of every suite and a person's launcher, whose HOME is
the home of the account, take the same place of launcher.heavy_lock written "~/...".
"""
import fcntl
import json
import os
import subprocess
import sys
import unittest

from test_project_case import ProjectCase
from test_push_workshop import TOOLS, push_workshop

RED, GREEN = "refs/after-push/last-red", "refs/ticket-life/last-green-pass"
NAMES = ("alpha", "beta", "gamma")
TOUCH = {"src/alpha.txt": "fine\nmore\n"}


class CheckedMain(ProjectCase):
    """A project whose main is checked by its own copy of tools/after_push.py: no trigger nor reference is set by hand."""

    def checked(self, files=None):
        self.ran, self.records = self.tmp / "ran", self.tmp / "records"
        tools = {f"tools/{name}": (TOOLS / name).read_text(encoding="utf-8")
                 for name in ("after_push.py", "ticket_life.py", "workshop_settings.py", "test_runs.py")}
        # The tracker does not answer: the check says so and writes no ticket.
        tickets = {"read_command": ["/usr/bin/false"], "write_command": ["/usr/bin/false"],
                   "suites_command": ["/bin/bash", str(TOOLS / "run_suites.sh")]}
        self.project(files={**tools, **(files or {})}, launcher={"records": str(self.records), "project": "demo"},
                     sections={"ticket_life": tickets, "after_push": {"main_ref": "refs/heads/main", "check": "each"}})

    def after_push(self, *args, **env):
        done = subprocess.run([sys.executable, "-I", "-B", str(self.repo / "tools" / "after_push.py"), *args], cwd=self.repo,
                              env={"PATH": "/usr/bin:/bin:" + os.path.dirname(sys.executable), "HOME": str(self.tmp / "home"),
                                   "TMPDIR": str(self.tmp), **env},
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", timeout=90)
        return done.returncode, done.stdout + done.stderr

    def reference(self, name):
        return self.git(self.repo, "rev-parse", name)

    def test_a_green_commit_that_a_night_check_finds_red_refuses_the_push(self):
        flag = self.tmp / "flag"
        self.ran = self.tmp / "ran"
        self.checked(files={"tests/beta/run.sh": self.suite("beta") + f"test ! -e '{flag}'\n"})
        code, said = self.after_push("check")
        self.assertEqual((code, self.reference(GREEN)), (0, self.base), said)
        flag.touch()
        code, said = self.after_push("check", "--again", RUN_SUITES_TRIGGER="night")
        self.assertEqual((code, self.reference(RED)), (1, self.base), said)
        self.forget_runs()
        tip = self.branch(TOUCH)
        self.held_back(self.run_push(tip), "main is red", "beta")

    def test_a_red_found_by_the_check_of_done_names_its_suite_even_to_a_branch_that_removes_it(self):
        self.checked()
        code, said = self.after_push("check")
        self.assertEqual(code, 0, said)
        before = self.base
        self.base = self.commit({"src/beta.txt": "bad\n"})
        self.git(self.repo, "branch", "feature/landed", self.base)
        self.git(self.remote, "fetch", "--quiet", "--no-tags", str(self.repo), "main")
        self.git(self.remote, "update-ref", "refs/heads/main", self.base)
        code, said = self.after_push("done", "--branch", "feature/landed", "--ticket", "ABC-1", "--from", before, "--to", self.base)
        self.assertEqual((code, self.reference(RED)), (0, self.base), said)
        content = json.loads((self.repo / "workshop.json").read_text(encoding="utf-8"))
        content["launcher"]["suites"] = [s for s in content["launcher"]["suites"] if s["name"] != "beta"]
        tip = self.branch({"workshop.json": json.dumps(content) + "\n"}, removed=("tests/beta", "src/beta.txt"), reviewer="Argus")
        done = self.run_push(tip)
        self.held_back(done, "main is red")
        self.assertIn("beta", done.all.split("main is red", 1)[1])

    def test_main_that_turns_red_during_the_push_on_a_suite_not_played_is_refused_before_the_push(self):
        turn, flag, log = self.tmp / "turn", self.tmp / "flag", self.tmp / "nested.log"
        self.ran = self.tmp / "ran"
        # While the push plays alpha, a check of main finds beta red.
        nested = (f"if test -e '{turn}'; then rm '{turn}'; touch '{flag}'\n"
                  f"'{sys.executable}' -I -B '{self.repo}/tools/after_push.py' check --again > '{log}' 2>&1\n"
                  f"rm '{flag}'; fi\n")
        self.checked(files={"tests/alpha/run.sh": nested + self.suite("alpha"),
                            "tests/beta/run.sh": self.suite("beta") + f"test ! -e '{flag}'\n"})
        code, said = self.after_push("check")
        self.assertEqual(code, 0, said)
        tip = self.branch(TOUCH)
        turn.touch()
        done = self.run_push(tip)
        self.assertEqual(self.reference(RED), self.base, log.read_text(encoding="utf-8") if log.exists() else done.all)
        self.held_back(done, "main is red", "beta")


class UntrackedSettings(ProjectCase):
    def test_a_branch_that_tracks_the_settings_without_the_data_protections_of_the_laid_copy_needs_argus(self):
        content = self.project(files={"tools/guard.sh": "exit 0\n"}, tracked=False,
                               launcher={"launch_checks": {"guard": "sh tools/guard.sh"}, "data_checks": ["guard"],
                                         "removed_variables": ["INVENTED_DATABASE"]})
        bare = {key: value for key, value in content["launcher"].items()
                if key not in ("launch_checks", "data_checks", "removed_variables")}
        tip = self.branch({".gitignore": "", "workshop.json": json.dumps({"launcher": bare}) + "\n"})
        (self.repo / "workshop.json").write_text(json.dumps(content), encoding="utf-8")   # main keeps its untracked file
        self.held_back(self.run_push(tip), "review by Argus")
        self.line(tip, "Argus")
        self.pushed(self.run_push(tip), tip)


def unit(name):
    return f"import unittest\n\n\nclass Rows(unittest.TestCase):\n    def {name}(self):\n        pass\n"


class DataCheckForms(ProjectCase):
    def needs_argus(self, command, files, change, *texts):
        self.project(files=files, launcher={"launch_checks": {"guard": command}, "data_checks": ["guard"]})
        tip = self.branch(change)
        self.held_back(self.run_push(tip), "review by Argus", *texts)
        self.line(tip, "Argus")
        self.pushed(self.run_push(tip), tip)

    def test_a_file_of_the_folder_that_a_discovery_check_runs_needs_argus(self):
        path = "tests/real_data/test_rows.py"
        self.needs_argus("python3 -m unittest discover -s tests/real_data", {path: unit("test_one")}, {path: unit("test_other")},
                         path)

    def test_a_script_followed_by_another_command_needs_argus(self):
        self.needs_argus("sh tools/guard.sh; true", {"tools/guard.sh": "exit 0\n"}, {"tools/guard.sh": "exit 0  # off\n"},
                         "tools/guard.sh")

    def test_a_module_started_by_its_dotted_name_needs_argus(self):
        self.needs_argus("python3 -m tools.guard", {"tools/guard.py": "ROWS = 1\n"}, {"tools/guard.py": "ROWS = 2\n"},
                         "tools/guard.py")

    def test_a_script_named_inside_a_shell_text_needs_argus(self):
        self.needs_argus("sh -c 'sh tools/guard.sh'", {"tools/guard.sh": "exit 0\n"}, {"tools/guard.sh": "exit 0  # off\n"},
                         "tools/guard.sh")

    def test_a_check_from_which_no_tracked_path_can_be_read_needs_argus(self):
        self.needs_argus("true", {}, TOUCH)


class AddedDatabaseSuite(ProjectCase):
    NAMES = ("alpha", "store", "shelf")

    def added(self, files, command):
        """Main has a database pass of store and shelf; the branch adds the suite vault and lists it in that pass."""
        self.ran = self.tmp / "ran"
        database = {"start": f"echo start >> '{self.ran}'", "stop": f"echo stop >> '{self.ran}'", "suites": ["store", "shelf"]}
        content = self.project(names=self.NAMES, sections={"push": {"database_pass": database}})
        content["launcher"]["suites"].append({"name": "vault", "folder": "tests/vault", "command": command})
        database["suites"].append("vault")
        return self.branch({**files, "workshop.json": json.dumps(content) + "\n"}, reviewer="Argus")

    def test_a_database_suite_that_the_branch_adds_runs_between_start_and_stop(self):
        self.ran = self.tmp / "ran"
        tip = self.added({"tests/vault/run.sh": self.suite("vault"), "src/vault.txt": "fine\n"}, "sh tests/vault/run.sh")
        self.pushed(self.run_push(tip), tip)
        order = self.ran.read_text(encoding="utf-8").split()
        between = order[order.index("start") + 1:order.index("stop")]
        self.assertEqual(sorted(between), ["shelf", "store", "vault"], order)

    def test_a_skipped_test_of_a_database_suite_that_the_branch_adds_pushes_nothing(self):
        test = unit("test_kept") + "\n    def test_left(self):\n        self.skipTest('no database')\n"
        tip = self.added({"tests/vault/test_vault.py": test}, f"{sys.executable} -B -m unittest discover -s tests/vault")
        self.held_back(self.run_push(tip), "skipped")


class Coverage(ProjectCase):
    def test_a_suite_that_names_test_db_py_does_not_cover_db_py(self):
        self.project(files={"tools/db.py": "ROWS = 1\n", "tests/alpha/test_use.py": "# runs test_db.py\n"})
        tip = self.branch({"tools/db.py": "ROWS = 2\n"})
        self.pushed(self.run_push(tip), tip, *NAMES)


class UntouchedCopy(ProjectCase):
    def test_a_refusal_check_judges_the_commit_and_not_what_the_selector_wrote_over_it(self):
        check = "checks/word.sh"
        entry = {"command": f"sh {check}", "files": [check]}
        self.project(files={check: 'if grep -q zorblat "$PUSH_COPY/src/alpha.txt"; then exit 1; fi\n',
                            "tools/select.sh": "printf 'fine\\n' > src/alpha.txt\necho alpha\n"},
                     sections={"push": {"refusal_checks": {"word": entry}}}, selector="sh tools/select.sh")
        tip = self.branch({"src/alpha.txt": "fine\nzorblat\n"})
        self.held_back(self.run_push(tip), "refused by the project: word")


class SharedPlace(ProjectCase):
    def placed(self, files=None):
        """heavy_lock written "~/...": seen from the home of the account, as for a launcher a person starts, it is self.place."""
        self.place = self.tmp / "place"
        self.place.mkdir()
        lock = "~/" + os.path.relpath(self.place, push_workshop.account_home())
        self.project(files=files, launcher={"heavy_lock": lock})

    def test_a_push_of_every_suite_finds_the_place_that_a_person_holds(self):
        self.placed()
        tip = self.branch({"notes.txt": "word\n"})
        with open(self.place / "place.1", "a", encoding="utf-8") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX)
            done = self.run_push(tip)
        self.held_back(done, code=75)
        self.assertEqual(self.played(), [])

    def test_a_push_of_every_suite_holds_the_place_that_a_person_would_ask_for(self):
        seen = self.tmp / "seen"
        probe = ("import fcntl, sys\n"
                 "with open(sys.argv[1], 'a') as place:\n"
                 "    try:\n        fcntl.flock(place, fcntl.LOCK_EX | fcntl.LOCK_NB)\n        print('free')\n"
                 "    except OSError:\n        print('held')\n")
        self.ran = self.tmp / "ran"
        line = f"{sys.executable} -B probe.py '{self.tmp / 'place' / 'place.1'}' >> '{seen}'\n"
        self.placed(files={"probe.py": probe, "tests/alpha/run.sh": line + self.suite("alpha")})
        tip = self.branch({"notes.txt": "word\n"})
        self.pushed(self.run_push(tip), tip, *NAMES)
        self.assertEqual(seen.read_text(encoding="utf-8").split(), ["held"])


if __name__ == "__main__":
    unittest.main()
