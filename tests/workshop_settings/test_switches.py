"""Switches of tools/workshop_settings.py: an unfinished subject is on main, turned off (change main-always-publishable).

    python3 -I -m unittest discover -s tests/workshop_settings -q
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(TOOLS))
import workshop_settings  # noqa: E402


class Project(unittest.TestCase):
    """A fictitious project: a throwaway repository with its own settings file."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, capture_output=True)
        self.declare({"new-report": "off"})

    def put(self, text):
        (self.root / "workshop.json").write_text(text, encoding="utf-8")

    def declare(self, switches):
        self.put(json.dumps({"switches": switches}))


class SwitchCommand(Project):
    def run_switch(self, *names, cwd=None, git=None):
        environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")} | (git or {})
        return subprocess.run([sys.executable, "-I", "-B", str(TOOLS / "workshop_settings.py"), "switch", *names],
                              cwd=cwd or self.root, env=environment, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)

    def assert_answers(self, name, answer, **place):
        done = self.run_switch(name, **place)
        self.assertEqual((done.stdout, done.returncode), (answer + "\n", 0), done.stderr)

    def assert_refused(self, *names):
        done = self.run_switch(*names)
        self.assertEqual((done.stdout, done.returncode), ("", 2), done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        return done.stderr

    def test_off_then_on(self):
        self.assert_answers("new-report", "off")
        self.declare({"new-report": "on"})
        self.assert_answers("new-report", "on")

    def test_a_subfolder_answers_from_the_root_of_its_tree(self):
        self.declare({"new-report": "on"})
        folder = self.root / "reports" / "monthly"
        folder.mkdir(parents=True)
        self.assert_answers("new-report", "on", cwd=folder)

    def test_git_variables_naming_another_tree_do_not_move_the_answer(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        other = Path(temporary.name).resolve()
        subprocess.run(["git", "init", "-q", str(other)], check=True, capture_output=True)
        (other / "workshop.json").write_text('{"switches": {"new-report": "on"}}', encoding="utf-8")
        self.assert_answers("new-report", "off", git={"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)})

    def test_a_switch_not_declared_is_off(self):
        self.assert_answers("other-subject", "off")

    def test_every_switch_is_off_without_the_section(self):
        self.put("{}")
        self.assert_answers("new-report", "off")

    def test_wrong_value_or_unreadable_settings_is_an_error_never_on(self):
        cases = (('{"switches": {"new-report": "yes"}}', "switches.new-report"),
                 ('{"switches": {"new-report": true}}', "switches.new-report"),
                 ('{"switches": ["new-report"]}', "switches"),
                 ('{"switches": {"new-report": "on"', "workshop.json"))
        for text, named in cases:
            with self.subTest(text=text):
                self.put(text)
                self.assertIn(named, self.assert_refused("new-report"))

    def test_a_name_with_a_space_is_refused(self):
        self.assert_refused("new report")

    def test_the_name_is_required(self):
        self.assert_refused()


class SwitchFunction(Project):
    def test_python_gets_the_same_answer(self):
        self.assertTrue(hasattr(workshop_settings, "switch"), "workshop_settings.switch(root, name) is missing")
        self.assertIs(workshop_settings.switch(self.root, "new-report"), False)
        self.declare({"new-report": "on"})
        self.assertIs(workshop_settings.switch(self.root, "new-report"), True)
        self.declare({"new-report": "yes"})
        with self.assertRaises(workshop_settings.SettingsError) as raised:
            workshop_settings.switch(self.root, "new-report")
        self.assertIn("switches.new-report", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
