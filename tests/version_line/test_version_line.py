"""The line « <tool> : version <commit> » that five tools write first in a project that names its version (workshop.version).

    python3 -I -B -m unittest discover -s tests/version_line -q

On invented trees: the line is given only when it is proved, and nothing else changes (same code, same error output, same standard
output once the line is removed). Git is used by one test, to install a version for real. No database, no network, no zsh: the
simulation is tried on its refusals only.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
READER = "workshop_settings.py"
COMMIT, OTHER = "a" * 40, "b" * 40
LIST = "tests/laid_copies/laid_files.tsv"
OUTSIDE = "version NON PROUVÉE (outil hors de la version installée que nomme workshop.version, ou modifiable)"
MISLAID = "version NON PROUVÉE (copie différente de tests/laid_copies/laid_files.tsv ou de workshop.version)"
BAD_PINS = {"commit cut short": COMMIT[:7].encode(), "empty": b"", "not UTF-8": b"\xff\n", "broken link": None}


def make_writable(root):
    for folder, _, files in os.walk(root):
        for path in [folder, *(os.path.join(folder, name) for name in files)]:
            if not os.path.islink(path):
                os.chmod(path, os.stat(path).st_mode | 0o200)


class VersionLine(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.addCleanup(make_writable, self.tmp)
        self.project = self.tmp / "project"
        self.project.mkdir()

    def write(self, name, text, root=None):
        path = (root or self.project) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def lay(self, tool, root, mode=0o444):
        """The tool and its settings reader in root/tools; the path of the tool."""
        (root / "tools").mkdir(parents=True)
        for name in (tool, READER):
            shutil.copyfile(WORKSHOP / "tools" / name, root / "tools" / name)
            (root / "tools" / name).chmod(mode)
        return root / "tools" / tool

    def pin(self, content, root=None):
        """workshop.version with these bytes; None: a broken link."""
        path = (root or self.project) / "workshop.version"
        path.unlink(missing_ok=True)
        if content is None:
            path.symlink_to(self.tmp / "nowhere")
        else:
            path.write_bytes(content)

    def run_tool(self, script, *args):
        return subprocess.run(
            [sys.executable, "-I", "-B", str(script), *map(str, args)],
            cwd=self.project, capture_output=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=60,
        )

    def compare(self, code, script, *args, root=None, line=f"version {COMMIT}"):
        """Run without workshop.version, then with it; return the lines written besides the version line (None: no line expected)."""
        (root or self.project).joinpath("workshop.version").unlink(missing_ok=True)
        bare = self.run_tool(script, *args)
        self.assertEqual(bare.returncode, code, bare.stdout + bare.stderr)
        self.assertNotIn(" : version ", bare.stdout)
        self.pin(f"{COMMIT}\n".encode(), root)
        self.expect(bare, line, script, *args)
        return bare.stdout.splitlines()

    def expect(self, bare, line, script, *args):
        full = self.run_tool(script, *args)
        first = f"{script.stem} : {line}\n" if line else ""
        self.assertEqual((full.returncode, full.stdout, full.stderr), (bare.returncode, first + bare.stdout, bare.stderr))

    def lay_copy(self, tool):
        """A tool copied in a project of its own, with its line in the list of laid copies: (root, script, line of the list)."""
        root = self.tmp / tool.removesuffix(".py")
        script = self.lay(tool, root, 0o644)
        content = script.read_bytes()
        row = f"tools/{tool}\t{COMMIT}\t{hashlib.sha1(b'blob %d' % len(content) + bytes(1) + content).hexdigest()}\n"
        self.write(LIST, "# comment\n" + row, root)
        return root, script, row

    def fill_sheets(self, version):
        """A template in the version and the settings it needs in the project."""
        sys.path.insert(0, str(WORKSHOP / "tools"))
        self.addCleanup(sys.path.remove, str(WORKSHOP / "tools"))
        import install_sheets
        values = {"document": "docs/{key}.md", "signal": "/opt/example/signal.json", "target": "docs/common.md",
                  "phrase": "What it consumes", "folder": "~/Example", "local": ".example", "word": "example"}
        settings = {}
        for name, kind in install_sheets.SETTINGS.items():
            section, key = name.split(".")
            settings.setdefault(section, {})[key] = values[kind].format(key=key)
            if kind == "document":
                self.write(settings[section][key], "invented\n")
        self.write("agents/x.md", "For {{project.application}}.\n", version)
        return json.dumps(settings)

    # Tools launched from the installed version.
    def test_spec_drift_check(self):
        script = self.lay("spec_drift.py", self.tmp / COMMIT)
        self.compare(3, script, "check")
        self.write("openspec/specs/cap/spec.md", "## Requirements\n\n### Requirement: View\nBaseline.\n")
        self.write("openspec/changes/chg/specs/cap/spec.md", "## MODIFIED Requirements\n\n### Requirement: View\nChanged.\n")
        self.assertEqual(self.compare(0, script, "check")[-1], "spec_drift: no difference in the parts read")
        self.write("openspec/changes/chg/bases.txt", "#\ncap\tView\t" + "0" * 64 + "\n")
        self.assertEqual(self.compare(1, script, "check")[-1], "spec_drift: 1 difference(s)")
        self.compare(0, script, "stamp", "chg", line=None)
        self.compare(2, script, line=None)

    def test_install_sheets_check(self):
        version = self.tmp / COMMIT
        script = self.lay("install_sheets.py", version)
        settings = self.fill_sheets(version)
        self.compare(78, script, self.project, "--check")
        self.write("workshop.json", settings)
        self.assertEqual(self.compare(1, script, self.project, "--check"), ["missing: .claude/agents/x.md"])
        self.write(".claude/agents/x.md", "For example.\n")
        self.assertEqual(self.compare(0, script, self.project, "--check"), [])
        rendered = self.run_tool(script, self.project, "--into", self.tmp / "rendered")
        self.assertEqual((rendered.returncode, rendered.stdout, rendered.stderr), (0, "", ""))

    def test_an_installed_tool_out_of_line_is_not_proved(self):
        for tool, args in (("spec_drift.py", ("check",)), ("install_sheets.py", (self.project, "--check"))):
            base = self.tmp / tool.removesuffix(".py")
            script = self.lay(tool, base / COMMIT)
            clone = self.lay(tool, base / "clone")
            # The number of a clone proves nothing: it must never be given.
            self.write("VERSION", "47\n", base / "clone")
            (self.project / "workshop.version").unlink(missing_ok=True)
            bare = self.run_tool(script, *args)
            self.assertNotIn(" : version ", bare.stdout)
            with self.subTest(tool=tool, state="aligned"):
                self.pin(f"{COMMIT}\n".encode())
                self.expect(bare, f"version {COMMIT}", script, *args)
            with self.subTest(tool=tool, state="launched from a clone"):
                self.expect(bare, OUTSIDE, clone, *args)
            with self.subTest(tool=tool, state="tool made writable"):
                script.chmod(0o644)
                self.expect(bare, OUTSIDE, script, *args)
                script.chmod(0o444)
            for state, content in {"project names another version": f"{OTHER}\n".encode(), **BAD_PINS}.items():
                with self.subTest(tool=tool, state=state):
                    self.pin(content)
                    self.expect(bare, OUTSIDE, script, *args)

    def test_a_version_installed_for_real(self):
        source = self.tmp / "source"
        for name in ("spec_drift.py", "install_sheets.py", "install_version.py", READER):
            self.write(f"tools/{name}", (WORKSHOP / "tools" / name).read_text(encoding="utf-8"), source)
        self.write("VERSION", "47\n", source)
        self.write("workshop.json", self.fill_sheets(source))
        self.write(".claude/agents/x.md", "For example.\n")
        (self.project / "openspec" / "changes").mkdir(parents=True)
        environment = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.tmp), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

        def git(*args):
            return subprocess.run(["git", "-C", str(source), *args], env=environment, check=True, capture_output=True, encoding="utf-8").stdout.strip()

        git("init", "--quiet")
        git("add", "--all")
        git("-c", "user.name=Example", "-c", "user.email=example@example.invalid", "commit", "--quiet", "-m", "version")
        commit = git("rev-parse", "HEAD")
        installed = self.run_tool(source / "tools" / "install_version.py", commit, "--into", self.tmp / "versions")
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        self.pin(f"{commit}\n".encode())
        tools = self.tmp / "versions" / commit / "tools"
        # The same read-only files under another folder name: only the name of the folder tells them apart.
        shutil.copytree(self.tmp / "versions" / commit, self.tmp / "renamed" / OTHER)
        renamed = self.tmp / "renamed" / OTHER / "tools"
        for tool, args, rest in (("spec_drift", ("check",), "spec_drift: no difference in the parts read\n"), ("install_sheets", (self.project, "--check"), "")):
            with self.subTest(tool=tool):
                result = self.run_tool(tools / f"{tool}.py", *args)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, f"{tool} : version {commit}\n{rest}", ""))
                clone = self.run_tool(source / "tools" / f"{tool}.py", *args)
                self.assertEqual((clone.returncode, clone.stdout, clone.stderr), (0, f"{tool} : {OUTSIDE}\n{rest}", ""))
                self.assertFalse((renamed / f"{tool}.py").stat().st_mode & 0o222, "the renamed copy is writable")
                moved = self.run_tool(renamed / f"{tool}.py", *args)
                self.assertEqual((moved.returncode, moved.stdout, moved.stderr), (0, f"{tool} : {OUTSIDE}\n{rest}", ""))

    # Tools copied in the project.
    def test_settings_assemble(self):
        root, script, _ = self.lay_copy("settings_assemble.py")
        self.compare(2, script, "--check", root=root)
        self.write(".claude/settings.base.json", json.dumps({"permissions": {"deny": []}}), root)
        self.write(".claude/deny/08-keys.txt", "Read(./keys)\n", root)
        self.write(".claude/deny/ORDRE", "08-keys.txt\n", root)
        self.compare(1, script, "--check", root=root)
        self.assertEqual(self.run_tool(script, "--write").returncode, 0)
        same = ["settings_assemble : identique (1 règles deny)"]
        self.assertEqual(self.compare(0, script, "--check", root=root), same)
        self.assertEqual(self.compare(0, script, "--write", root=root), [same[0] + ", rien à écrire"])
        self.write("workshop.json", json.dumps({"settings_assemble": {"guard_marks": ["08"]}}), root)
        self.compare(0, script, "--list", "--json", root=root, line=None)

    def test_simulation(self):
        root, script, _ = self.lay_copy("simulation_geste.py")
        self.compare(2, script, root=root, line=None)
        self.compare(2, script, "step.zsh", root=root)
        self.write("workshop.json", json.dumps({"simulation_geste": {
            "password_prefix": "EXAMPLE_PASSWORD", "password_variables": ["EXAMPLE_PASSWORD"], "launcher_process": "ci/start.sh",
            "container_filters": ["example-"], "container_label": "example container", "rehearsal_script": "rehearse.sh",
            "clearance_tool": "tools/clearance.py", "image_file": "compose.yml", "throwaway_server": "example-server"}}), root)
        self.write("step.zsh", "not a step file\n")
        self.assertEqual(self.compare(3, script, "step.zsh", root=root), ["simulation: script not from the template (modele-geste marker missing)"])

    def test_a_laid_copy_out_of_line_is_not_proved(self):
        for tool, args in (("settings_assemble.py", ("--check",)), ("simulation_geste.py", ("step.zsh",))):
            root, script, row = self.lay_copy(tool)
            kept = script.read_bytes()
            # The project has its own VERSION: it must never be given as the version of the tool.
            self.write("VERSION", "12\n", root)
            bare = self.run_tool(script, *args)
            self.assertNotIn(" : version ", bare.stdout)
            pinned = f"{COMMIT}\n".encode()
            moved = f"{OTHER}\n".encode()
            states = {
                "aligned": (pinned, ("# comment\n" + row).encode(), kept, f"version {COMMIT}"),
                "copy changed by hand": (pinned, row.encode(), kept + b"# changed\n", MISLAID),
                "project moved to another version, copy left behind": (moved, row.encode(), kept, MISLAID),
                "list moved, copy left behind": (moved, f"tools/{tool}\t{OTHER}\t{'c' * 40}\n".encode(), kept, MISLAID),
                "copy not in the list": (pinned, b"# comment\n", kept, MISLAID),
                "copy twice in the list": (pinned, (row + row).encode(), kept, MISLAID),
                "no list": (pinned, None, kept, MISLAID),
                "list not UTF-8": (pinned, row.encode() + b"\xff\n", kept, MISLAID),
                "commit cut short on both sides": (COMMIT[:7].encode(), row.replace(COMMIT, COMMIT[:7]).encode(), kept, MISLAID),
                **{f"workshop.version: {name}": (content, row.encode(), kept, MISLAID) for name, content in BAD_PINS.items()},
            }
            for state, (pin, listed, content, expected) in states.items():
                with self.subTest(tool=tool, state=state):
                    self.pin(pin, root)
                    (root / LIST).unlink(missing_ok=True)
                    if listed is not None:
                        (root / LIST).write_bytes(listed)
                    script.write_bytes(content)
                    self.expect(bare, expected, script, *args)


if __name__ == "__main__":
    unittest.main()
