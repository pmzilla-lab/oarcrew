"""The full pass checks the installed deny rules of the tree that holds this suite, when that tree has .claude/.

Without .claude/, only a linked git worktree skips the check; anywhere else it fails.

    python3 -I -B -m unittest discover -s tests/settings_assemble -p test_installed_settings.py -v
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def is_linked_worktree(root):
    """.git is a file naming an entry of a worktrees folder of a git directory, not a separate one or a submodule."""
    try:
        line = (root / ".git").read_text(encoding="utf-8").strip()
        gitdir = root / line.removeprefix("gitdir: ")
        return line.startswith("gitdir: ") and gitdir.parent.name == "worktrees" and (gitdir / "commondir").is_file()
    except (OSError, ValueError):
        return False


class InstalledSettings(unittest.TestCase):
    def test_the_installed_settings_pass_the_check_and_a_minimum_is_set(self):
        if not os.path.lexists(ROOT / ".claude"):
            if is_linked_worktree(ROOT):
                self.skipTest("new working copy (linked git worktree): .claude/ is not installed here")
            self.fail(".claude/ is missing: only a new working copy (a linked git worktree) may skip this test")
        done = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "tools" / "settings_assemble.py"), "--check"],
                              capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        try:
            settings = json.loads((ROOT / "workshop.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            settings = {}
        self.assertIn("minimum_rules", settings.get("settings_assemble", {}),
                      "settings_assemble.minimum_rules is not set in workshop.json")


if __name__ == "__main__":
    unittest.main()
