"""Requirements: which suites a range touches (#467, review finding on the suites of a tool that build its path in pieces).

    python3.15 -I -B -m unittest discover -s tests/push_workshop -p test_project_touched.py -q

A suite covers a changed file of its folder, or one whose path or bare file name a file of its folder holds. The suites run at every
push (the list of required_suites: the command holds no suite name) cover nothing by that alone. A changed file no suite covers runs
every suite.
"""
import os
import unittest
from pathlib import Path

from test_project_case import ProjectCase
from test_push_workshop import REAL_GIT, WORKSHOP, guide, push_workshop

EVERY_PUSH = ("names_check", "settings_assemble")
REQUIRED = "lists/required.txt"
LISTED = "".join(f"{name}\n" for name in EVERY_PUSH)
PIECES = 'TOOL = WORKSHOP / "tools" / "saw.py"\n'


class GuidedProject(ProjectCase):
    """The invented project, with a guide that lists the same suites: a command that reads the guide and one that does not agree."""

    def project(self, files=None, names=("alpha", "beta", "gamma"), **settings):
        listed = guide(*(f"sh tests/{name}/run.sh" for name in names))
        super().project(files={"docs/setup.md": listed, **(files or {})}, names=names, **settings)


class Covered(GuidedProject):
    def test_a_suite_that_builds_the_path_of_a_tool_in_pieces_runs_beside_the_one_that_writes_it_whole(self):
        self.project(files={"tools/saw.py": "TEETH = 1\n", "tests/alpha/test_use.py": "# runs tools/saw.py\n",
                            "tests/beta/test_saw.py": PIECES})
        tip = self.branch({"tools/saw.py": "TEETH = 2\n"})
        self.pushed(self.run_push(tip), tip, "alpha", "beta")

    def test_a_change_inside_the_folder_of_a_suite_runs_that_suite_only(self):
        self.project()
        tip = self.branch({"tests/beta/data.txt": "more\n"})
        self.pushed(self.run_push(tip), tip, "beta")

    def every_push_project(self, files=None):
        """names_check and settings_assemble are listed on main as required: they run at every push."""
        self.project(files={REQUIRED: LISTED, **(files or {})}, names=(*EVERY_PUSH, "alpha", "beta"), required_suites=REQUIRED)

    def test_a_changed_file_no_suite_covers_runs_every_suite_although_a_suite_of_every_push_holds_its_name(self):
        self.every_push_project(files={"tests/names_check/words.txt": "orphan.txt\n"})
        tip = self.branch({"src/orphan.txt": "nobody names me\n"})
        self.pushed(self.run_push(tip), tip, *EVERY_PUSH, "alpha", "beta")

    def test_one_uncovered_file_beside_a_covered_one_runs_every_suite(self):
        self.project()
        tip = self.branch({"src/alpha.txt": "fine\nmore\n", "src/orphan.txt": "nobody names me\n"})
        self.pushed(self.run_push(tip), tip, "alpha", "beta", "gamma")

    def test_a_covered_file_runs_its_suite_and_the_suites_of_every_push_only(self):
        self.every_push_project()
        tip = self.branch({"src/alpha.txt": "fine\nmore\n"})
        self.pushed(self.run_push(tip), tip, *EVERY_PUSH, "alpha")

    def test_without_the_required_list_no_suite_runs_for_its_name_alone(self):
        self.project(names=(*EVERY_PUSH, "alpha", "beta"))
        tip = self.branch({"src/alpha.txt": "fine\nmore\n"})
        self.pushed(self.run_push(tip), tip, "alpha")


class ProtectedTools(GuidedProject):
    def test_a_change_of_the_settings_reader_or_of_the_file_times_tool_needs_argus(self):
        for path in ("tools/workshop_settings.py", "tools/file_times.py"):
            with self.subTest(path=path):
                self.again()
                self.project(files={path: "ONE = 1\n"})
                tip = self.branch({path: "ONE = 2\n"})
                self.held_back(self.run_push(tip), "review by Argus", f"protected file: {path}")
                self.line(tip, "Argus")
                self.pushed(self.run_push(tip), tip)


class OwnSuiteOfEveryTool(unittest.TestCase):
    """The tree of this repository, read with Git only: nothing is written."""

    def test_a_change_of_a_tool_selects_the_suite_that_bears_its_name(self):
        suites = [{"name": folder.name, "folder": f"tests/{folder.name}"} for folder in sorted((WORKSHOP / "tests").iterdir())
                  if folder.is_dir() and folder.name != "__pycache__"]
        names = {suite["name"] for suite in suites}
        tools = [path for path in sorted((WORKSHOP / "tools").iterdir()) if path.suffix in (".py", ".sh") and path.stem in names]
        self.assertGreater(len(tools), 10)
        run = object.__new__(push_workshop.Run)
        run.settings = {"programs": {"git": REAL_GIT}}
        run.environment = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "GIT_CONFIG_NOSYSTEM": "1",
                           "GIT_CONFIG_GLOBAL": os.devnull}
        missed = []
        for tool in tools:
            run.changed_paths = lambda copy, base, commit, path=f"tools/{tool.name}": [path]
            selected = {suite["name"] for suite in run.touched_suites(WORKSHOP, None, "HEAD", suites)}
            if tool.stem not in selected:
                missed.append(tool.name)
        self.assertEqual(missed, [])


if __name__ == "__main__":
    unittest.main()
