"""The session tools and the components watch of an installed version, on the fictitious bike rental project.

The project helpers are those of test_example_project.py; only the steps are here.
"""
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_example_project as example  # noqa: E402

TESTS = example.WORKSHOP / "tests"
RELAY_SETTINGS = {"folder": "drafts/relays", "time_zone": "Asia/Tokyo"}
NOTES = "## Travail en cours\nrepair bike 3\n\n## File\n- bike 4\n\n## Questions en attente\naucune\n\n## Prochaine étape\ncheck the brakes\n"
INVENTORY = """components:
  - name: node-shop
    kind: node-runtime
    pinned_in: shop/.node-version
    upstream: Node.js releases
    procedure: Update the Node of the shop
"""


class SessionToolsInANewProject(unittest.TestCase):
    setUp = example.ExampleProject.setUp
    tearDown = example.ExampleProject.tearDown
    add = example.ExampleProject.add
    run_command = example.ExampleProject.run_command
    git = example.ExampleProject.git
    lines = example.ExampleProject.lines
    install = example.ExampleProject.install
    installed_tools = example.ExampleProject.installed_tools

    def own_tools(self, *names):
        """The project holds its copy of each tool, with its own settings and project modules beside it."""
        installed = self.installed_tools()
        own = self.project / "tools"
        (own / "hooks").mkdir(parents=True, exist_ok=True)
        for name in names:
            shutil.copyfile(installed / name, own / name)
        shutil.copyfile(example.WORKSHOP / example.LAB_SETTINGS, own / "hooks" / "lab_paths.tsv")
        return own

    def python_tool(self, *command):
        return self.run_command(sys.executable, "-I", "-B", *command)

    def test_freeze_with_no_lock_then_relay_written_and_taken_over(self):
        own = self.own_tools("pilot.py", "pilot_messages.py", "relais_session.py", "messages.py", "lab_paths.py")
        shutil.copyfile(TESTS / "pilot" / "invented_pilot_project.py", own / "pilot_project.py")
        (own / "hooks" / "session_relay.json").write_text(json.dumps(RELAY_SETTINGS), encoding="utf-8")
        self.lines(self.run_command("git", "init", "--quiet"), 0)
        self.assertEqual(self.lines(self.python_tool(own / "pilot.py", "freeze", "--check"), 0), ["pilot: no branch finish running"])
        notes = self.tmp / "notes.md"
        notes.write_text(NOTES, encoding="utf-8")
        written = self.lines(self.python_tool(own / "relais_session.py", "ecrire", "--notes", notes), 0)
        [relay] = sorted((self.tmp / "drafts" / "relays").glob("*.md"))
        self.assertEqual(written[0], f"relay written: {relay}")
        self.assertEqual(self.lines(self.python_tool(own / "relais_session.py", "reprendre"), 0), [f"relay to resume: {relay}"])

    def test_inventory_of_one_component(self):
        own = self.own_tools("composants.py", "composants.py.lock")
        shutil.copyfile(TESTS / "composants" / "invented_components_project.py", own / "components_project.py")
        self.add("shop/.node-version", "24.1.0\n")
        self.add("docs/components.yaml", INVENTORY)
        printed = self.lines(self.python_tool(own / "composants.py", "inventory", "--root", self.project), 0)
        self.assertIn("node-shop · node-runtime · 24.1.0 · shop/.node-version", printed)


if __name__ == "__main__":
    unittest.main()
