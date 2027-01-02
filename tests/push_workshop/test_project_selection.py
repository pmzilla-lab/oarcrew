"""Requirements: serves any project, required suites and floor read on main, doubt means every suite (2-3-0-short-branches).

    python3.15 -I -B -m unittest discover -s tests/push_workshop -p test_project_selection.py -q

Interfaces fixed here, beside those of test_project_case: a list is one suite name per line; floor is {"list": path, "tool": path};
the floor tool and the selector print one name per line; a doubtful selection says a line holding "every suite".
"""
import unittest

from test_project_case import ProjectCase

REQUIRED, FLOOR_LIST, FLOOR_TOOL = "lists/required.txt", "lists/floor.txt", "tools/floor.py"
TOUCH = {"src/alpha.txt": "fine\nmore\n"}


class AnyProject(ProjectCase):
    def test_a_project_without_guide_version_or_oarcrew_suites_pushes_with_its_touched_suite_only(self):
        self.project(drop=("VERSION", "docs/versions.md", "tools/install_version.py"))
        tip = self.branch(TOUCH)
        self.pushed(self.run_push(tip), tip, "alpha")

    def test_a_guide_without_the_guide_section_setting_adds_no_suite(self):
        guide = "## Test Oarcrew itself\n\n    sh tests/beta/run.sh\n"
        self.project(files={"docs/setup.md": guide})
        tip = self.branch(TOUCH)
        self.pushed(self.run_push(tip), tip, "alpha")


class Required(ProjectCase):
    def test_a_required_suite_runs_although_the_range_does_not_touch_it(self):
        self.project(files={REQUIRED: "beta\n"}, required_suites=REQUIRED)
        tip = self.branch(TOUCH)
        self.pushed(self.run_push(tip), tip, "alpha", "beta")

    def test_a_required_suite_runs_beside_what_the_selector_names(self):
        self.project(files={REQUIRED: "beta\n", "tools/select.sh": "echo gamma\n"}, required_suites=REQUIRED,
                     selector="sh tools/select.sh")
        tip = self.branch(TOUCH)
        self.pushed(self.run_push(tip), tip, "beta", "gamma")

    def test_a_required_suite_that_is_not_declared_not_provable_or_silent_pushes_nothing(self):
        absent = {"suites": self.declared(*("alpha", "beta", "gamma"), beta={"needs": ["store"]})["suites"],
                  "needs": {"store": "false"}}
        cases = (("ghost", "ghost\n", {}, {}),
                 ("beta", "beta\n", {"launcher": absent}, {}),
                 ("beta", "beta\n", {}, {"tests/beta/run.sh": "true\n"}))
        for name, listed, options, files in cases:
            with self.subTest(name=name, options=bool(options), files=bool(files)):
                self.again()
                self.project(files={REQUIRED: listed, **files}, required_suites=REQUIRED, **options)
                tip = self.branch(TOUCH)
                self.held_back(self.run_push(tip), name)

    def test_a_floor_list_suite_that_is_not_declared_pushes_nothing(self):
        self.project(files={FLOOR_LIST: "ghost\n", FLOOR_TOOL: "print('ghost')\n"},
                     floor={"list": FLOOR_LIST, "tool": FLOOR_TOOL})
        tip = self.branch(TOUCH)
        self.held_back(self.run_push(tip), "ghost")

    def test_a_list_that_is_absent_empty_or_unreadable_on_main_pushes_nothing_and_is_named(self):
        settings = {"required": {"required_suites": REQUIRED},
                    "floor": {"floor": {"list": FLOOR_LIST, "tool": FLOOR_TOOL}}}
        for setting, path in (("required", REQUIRED), ("floor", FLOOR_LIST)):
            for label, content in (("absent", None), ("empty", ""), ("unreadable", b"\xff\xfe two words\n")):
                with self.subTest(setting=setting, content=label):
                    self.again()
                    files = {FLOOR_TOOL: "print('beta')\n"}
                    if content is not None:
                        files[path] = content
                    self.project(files=files, **settings[setting])
                    # The branch brings a good list: it is not the one read.
                    tip = self.branch({**TOUCH, path: "beta\n"}, reviewer="Argus")
                    self.held_back(self.run_push(tip), path)


class Floor(ProjectCase):
    NAMES = ("alpha", "beta", "gamma", "delta")

    def floored(self, tool, **more):
        files = {FLOOR_LIST: "beta\ngamma\n"}
        if tool is not None:
            files[FLOOR_TOOL] = tool
        self.project(files=files, names=self.NAMES, floor={"list": FLOOR_LIST, "tool": FLOOR_TOOL}, **more)

    def test_the_floor_is_what_the_tool_of_main_names_in_its_list(self):
        self.floored("print('beta')\n")
        tip = self.branch(TOUCH)
        self.pushed(self.run_push(tip), tip, "alpha", "beta")

    def test_a_floor_that_cannot_be_computed_runs_the_whole_floor_list_and_no_other_suite(self):
        cases = (("absent", None), ("fails", "print('beta')\nraise SystemExit(1)\n"),
                 ("hangs", "import time\ntime.sleep(40)\n"), ("names nothing", "pass\n"),
                 ("names a suite outside the list", "print('delta')\n"))
        for label, tool in cases:
            with self.subTest(tool=label):
                self.again()
                self.floored(tool, command_time_limit=2)
                tip = self.branch(TOUCH)
                self.pushed(self.run_push(tip), tip, "alpha", "beta", "gamma")

    def test_the_branch_does_not_replace_the_floor_tool_of_main(self):
        self.project(files={FLOOR_LIST: "beta\ngamma\n", FLOOR_TOOL: "print('beta')\n", "tools/select.sh": "echo alpha\n"},
                     floor={"list": FLOOR_LIST, "tool": FLOOR_TOOL}, selector="sh tools/select.sh")
        tip = self.branch({FLOOR_TOOL: "print('gamma')\n"}, reviewer="Argus")
        self.pushed(self.run_push(tip), tip, "alpha", "beta")


    def test_a_floor_suite_that_is_not_provable_or_silent_pushes_nothing(self):
        absent = {"suites": self.declared(*self.NAMES, beta={"needs": ["store"]})["suites"], "needs": {"store": "false"}}
        cases = (("absent need", {"launcher": absent}, {}), ("silent", {}, {"tests/beta/run.sh": "true\n"}))
        for label, options, files in cases:
            with self.subTest(suite=label):
                self.again()
                self.project(files={FLOOR_LIST: "beta\ngamma\n", FLOOR_TOOL: "print('beta')\n", **files}, names=self.NAMES,
                             floor={"list": FLOOR_LIST, "tool": FLOOR_TOOL}, **options)
                tip = self.branch(TOUCH)
                self.held_back(self.run_push(tip), "beta")


class FirstSuites(ProjectCase):
    def test_a_first_suite_that_the_range_does_not_touch_runs_in_a_push(self):
        self.project(launcher={"first_suites": ["gamma"]})
        tip = self.branch(TOUCH)
        self.pushed(self.run_push(tip), tip, "alpha", "gamma")


class ShortenedList(ProjectCase):
    def shortened(self, reviewer):
        self.project(files={REQUIRED: "beta\ngamma\n"}, required_suites=REQUIRED)
        return self.branch({REQUIRED: "beta\n"}, reviewer=reviewer)

    def test_a_branch_that_shortens_a_list_needs_argus(self):
        tip = self.shortened(None)
        self.held_back(self.run_push(tip), REQUIRED, "review by Argus")

    def test_the_list_of_main_applies_to_the_push_that_shortens_it(self):
        self.project(files={REQUIRED: "beta\n", "lists/floor.txt": "gamma\n", "tools/floor.py": "print('gamma')\n",
                            "tools/select.sh": "echo alpha\n"}, names=("alpha", "beta", "gamma", "delta"),
                     required_suites=REQUIRED, floor={"list": FLOOR_LIST, "tool": FLOOR_TOOL}, selector="sh tools/select.sh")
        tip = self.branch({REQUIRED: "alpha\n", FLOOR_LIST: "alpha\n"}, reviewer="Argus")
        self.pushed(self.run_push(tip), tip, "alpha", "beta", "gamma")


class Selector(ProjectCase):
    def selected(self, script, **more):
        files = {} if script is None else {"tools/select.sh": script}
        self.project(files=files, selector="sh tools/select.sh", **more)
        return self.branch(TOUCH)

    def test_a_trusted_selector_replaces_the_touched_suites_with_codes_0_and_3(self):
        for code in (0, 3):
            with self.subTest(code=code):
                self.again()
                tip = self.selected(f"echo beta\necho gamma\nexit {code}\n")
                done = self.run_push(tip)
                self.pushed(done, tip, "beta", "gamma")
                self.assertNotIn("every suite", done.all)

    def test_a_selector_that_cannot_be_trusted_runs_every_suite_and_says_why(self):
        cases = (("not there", None), ("crashes", "echo beta\nkill -SEGV $$\n"), ("hangs", "echo beta\nsleep 40\n"),
                 ("code 1", "echo beta\nexit 1\n"), ("code 2", "echo beta\nexit 2\n"), ("empty list", "exit 0\n"),
                 ("empty list with code 3", "exit 3\n"), ("unknown suite", "echo beta\necho ghost\n"))
        for label, script in cases:
            with self.subTest(selector=label):
                self.again()
                tip = self.selected(script, command_time_limit=2)
                done = self.run_push(tip)
                self.pushed(done, tip, "alpha", "beta", "gamma")
                lines = [line for line in done.all.splitlines() if "every suite" in line]
                self.assertEqual(len(lines), 1, done.all)
                self.assertIn("selector", lines[0])


class NoSetting(ProjectCase):
    def test_a_covered_change_runs_its_suite_and_a_change_no_suite_names_runs_every_suite(self):
        for files, expected in ((TOUCH, ("alpha",)), ({"notes.txt": "word\n"}, ("alpha", "beta", "gamma")),
                                ({**TOUCH, "notes.txt": "word\n"}, ("alpha", "beta", "gamma"))):
            with self.subTest(files=sorted(files)):
                self.again()
                self.project()
                tip = self.branch(files)
                self.pushed(self.run_push(tip), tip, *expected)


class Base(ProjectCase):
    def test_suites_and_data_checks_are_given_the_remote_main_present_in_their_copy(self):
        seen = self.tmp / "seen"
        say = (f"echo \"$1 $PUSH_BASE $(git rev-parse --verify \"$PUSH_BASE^{{commit}}\") "
               f"$(git rev-parse refs/push/base)\" >> '{seen}'\n")
        self.ran = self.tmp / "ran"
        self.project(files={"tools/base.sh": say, "tests/alpha/run.sh": "sh tools/base.sh suite\n" + self.suite("alpha")},
                     launcher={"launch_checks": {"base": "sh tools/base.sh check"}, "data_checks": ["base"]})
        tip = self.branch(TOUCH)
        self.pushed(self.run_push(tip), tip)
        rows = sorted(seen.read_text(encoding="utf-8").splitlines())
        self.assertEqual(rows, [f"check {self.base} {self.base} {self.base}", f"suite {self.base} {self.base} {self.base}"])


if __name__ == "__main__":
    unittest.main()
