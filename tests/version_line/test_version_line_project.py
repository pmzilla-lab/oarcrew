"""The version line judged on the treated project: settings_assemble.py --root, and run_suites.sh on the current folder.

    python3 -I -B -m unittest discover -s tests/version_line -q

On invented trees, without git, database or network.
"""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_version_line import COMMIT, LIST, MISLAID, OTHER, OUTSIDE, WORKSHOP, make_writable  # noqa: E402

SAME = "settings_assemble : identique (1 règles deny)\n"


class ProjectLine(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.addCleanup(make_writable, self.tmp)
        self.project = self.tmp / "project"
        self.write(self.project, ".claude/settings.base.json", json.dumps({"permissions": {"deny": []}}))
        self.write(self.project, ".claude/deny/08-keys.txt", "Read(./keys)\n")
        self.write(self.project, ".claude/deny/ORDRE", "08-keys.txt\n")

    def write(self, root, name, text):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def lay(self, root, names, mode=0o444):
        (root / "tools").mkdir(parents=True, exist_ok=True)
        for name in names:
            shutil.copyfile(WORKSHOP / "tools" / name, root / "tools" / name)
            (root / "tools" / name).chmod(mode)
        return root / "tools" / names[0]

    def run_command(self, *args):
        result = subprocess.run(
            [str(arg) for arg in args], cwd=self.project, capture_output=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=90,
        )
        return result.returncode, result.stdout

    def assemble(self, script, *args):
        return self.run_command(sys.executable, "-I", "-B", script, *args)

    def pin(self, commit, root=None):
        self.write(root or self.project, "workshop.version", f"{commit}\n")

    def installed(self):
        """settings_assemble.py in an installed version that names, as a real one may, another version."""
        version = self.tmp / "versions" / COMMIT
        self.write(version, "workshop.version", f"{OTHER}\n")
        script = self.lay(version, ["settings_assemble.py"])
        self.assertEqual(self.assemble(script, "--write", "--root", self.project)[0], 0)
        return script

    def test_installed_version_judged_on_the_treated_project(self):
        script = self.installed()
        check = (script, "--check", "--root", self.project)
        self.assertEqual(self.assemble(*check), (0, SAME))
        self.pin(COMMIT)
        self.assertEqual(self.assemble(*check), (0, f"settings_assemble : version {COMMIT}\n{SAME}"))
        self.pin(OTHER)
        self.assertEqual(self.assemble(*check), (0, f"settings_assemble : {OUTSIDE}\n{SAME}"))
        self.pin(COMMIT)
        script.chmod(0o644)
        self.assertEqual(self.assemble(*check), (0, f"settings_assemble : {OUTSIDE}\n{SAME}"))

    def test_copy_noted_in_the_treated_project(self):
        script = self.lay(self.project, ["settings_assemble.py"], 0o644)
        self.assertEqual(self.assemble(script, "--write")[0], 0)
        content = script.read_bytes()
        blob = hashlib.sha1(b"blob %d" % len(content) + bytes(1) + content).hexdigest()
        self.pin(COMMIT)
        self.write(self.project, LIST, f"tools/settings_assemble.py\t{COMMIT}\t{blob}\n")
        check = (script, "--check", "--root", self.project)
        self.assertEqual(self.assemble(*check), (0, f"settings_assemble : version {COMMIT}\n{SAME}"))
        (self.project / LIST).unlink()
        self.assertEqual(self.assemble(*check), (0, f"settings_assemble : {MISLAID}\n{SAME}"))

    def test_run_suites_says_its_version_only_in_a_project_that_names_one(self):
        names = ["run_suites.sh", "suite_engine.sh", "workshop_settings.py"]
        launcher = self.lay(self.tmp / "versions" / COMMIT, names)
        # Each of the other launchers breaks one condition only, so that each check of the line is proved by itself.
        writable = self.lay(self.tmp / "writable" / COMMIT, names, 0o644)
        renamed = self.lay(self.tmp / "renamed" / OTHER, names)
        short = self.lay(self.tmp / "versions" / COMMIT[:7], names)
        self.write(self.project, "tests/unit/present.txt", "x\n")
        suites = [{"name": "unit", "folder": "tests/unit", "command": "echo ok"}]
        self.write(self.project, "workshop.json", json.dumps({"launcher": {"timeout": 60, "suites": suites}}))
        cases = {
            "installed version": (launcher, COMMIT, f"version {COMMIT}"),
            "right name, writable": (writable, COMMIT, OUTSIDE),
            "read-only, another name": (renamed, COMMIT, OUTSIDE),
            "project names another commit": (launcher, OTHER, OUTSIDE),
            "commit cut short, folder of that name": (short, COMMIT[:7], OUTSIDE),
        }
        for state, (script, commit, line) in cases.items():
            with self.subTest(state=state):
                (self.project / "workshop.version").unlink(missing_ok=True)
                code, bare = self.run_command("/bin/bash", script)
                self.assertEqual(code, 0, bare)
                self.assertNotIn(" : version ", bare)
                self.pin(commit)
                code, full = self.run_command("/bin/bash", script)
                self.assertEqual((code, full.splitlines()[0]), (0, f"run_suites : {line}"))
                # A refusal keeps its code, after the version line.
                code, refused = self.run_command("/bin/bash", script, "nowhere")
                self.assertEqual((code, refused.splitlines()), (2, [f"run_suites : {line}", "run_suites: unknown suite: nowhere"]))


if __name__ == "__main__":
    unittest.main()
