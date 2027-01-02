"""Requirement: the project's refusals are played as on main. Removing or weakening a refusal check or the database pass of the
"push" section needs a review by Argus; adding stays free (2-3-0-short-branches).

    python3.15 -I -B -m unittest discover -s tests/push_workshop -p test_project_push_section.py -q
"""
import json
import unittest

from test_project_case import ProjectCase

CHECK = "tools/word.sh"
TOUCH = {"src/alpha.txt": "fine\nmore\n"}


class PushSection(ProjectCase):
    NAMES = ("alpha", "store")

    def declared_section(self, tracked=True):
        """Main (or the laid copy) declares one refusal check and one database pass."""
        self.ran = self.tmp / "ran"
        push = {"refusal_checks": {"word": {"command": f"sh {CHECK}", "files": [CHECK]}},
                "database_pass": {"start": f"echo start >> '{self.ran}'", "stop": f"echo stop >> '{self.ran}'",
                                  "suites": ["store"]}}
        return self.project(files={CHECK: "exit 0\n"}, names=self.NAMES, sections={"push": push}, tracked=tracked)

    def needs_argus(self, change):
        tip = self.branch({**TOUCH, **change})
        self.held_back(self.run_push(tip), "review by Argus")
        self.line(tip, "Argus")
        self.pushed(self.run_push(tip), tip)

    def weakened(self, edit):
        content = self.declared_section()
        edit(content["push"])
        self.needs_argus({"workshop.json": json.dumps(content) + "\n"})

    def test_removing_a_refusal_check_needs_argus(self):
        self.weakened(lambda push: push.pop("refusal_checks"))

    def test_setting_the_command_of_a_refusal_check_to_true_needs_argus(self):
        self.weakened(lambda push: push["refusal_checks"]["word"].update(command="true"))

    def test_dropping_the_database_pass_needs_argus(self):
        self.weakened(lambda push: push.pop("database_pass"))

    def test_tracking_the_settings_without_the_push_section_of_the_laid_copy_needs_argus(self):
        content = self.declared_section(tracked=False)
        bare = {"launcher": content["launcher"]}
        self.needs_argus({".gitignore": "", "workshop.json": json.dumps(bare) + "\n"})

    def test_adding_a_suite_a_refusal_check_and_a_database_suite_stays_free(self):
        content = self.declared_section()
        content["launcher"]["suites"].append({"name": "shelf", "folder": "tests/shelf", "command": "sh tests/shelf/run.sh"})
        content["push"]["refusal_checks"]["more"] = {"command": "true", "files": []}
        content["push"]["database_pass"]["suites"].append("shelf")
        tip = self.branch({"tests/shelf/run.sh": self.suite("shelf"), "src/shelf.txt": "fine\n",
                           "workshop.json": json.dumps(content) + "\n"})
        self.pushed(self.run_push(tip), tip)


if __name__ == "__main__":
    unittest.main()
