"""`install_sheets.py --models`, `--lay` and the offer of a refused render, on a synthetic project.

    python3 -I -B -m unittest discover -s tests/document_models -q
"""
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_case import (  # noqa: E402
    APPLICATION_INSTRUCTIONS, CLAUDE_TITLES, DOCUMENT_MODELS, PATHS, PROJECT_INSTRUCTIONS, SETTINGS_MODEL, Case,
    complete_contents, headings, settings, snapshot,
)

OFFER = "; a model exists: see --models"
# The orchestration file of version 2.0.2, as a project kept it.
SHORT_ORCHESTRATION = (
    "# Orchestration of this workshop\n\nAt this workshop, a push is the author's own gesture: no session pushes, and there is no "
    "push envelope here.\n\nThe sheets and commands cite sections 12, 13, 14, 17 and 19 of this document. None of them exists "
    "here: a step that needs one of them is not run, and the session says so and goes on with its queue.\n"
)
# Runs the tool with an audit hook that acts just before a file is created: either another program takes the name first,
# or, from the third creation on, no byte can be written any more (a real write failure, whatever the calls used).
DRIVER = r"""
import os, resource, runpy, sys
mode, target, tool, *arguments = sys.argv[1:]
created, busy = [], []

def hook(event, args):
    if event != "open" or busy or isinstance(args[0], int) or not isinstance(args[2], int) or not args[2] & os.O_CREAT:
        return
    name = os.fsdecode(args[0])
    if mode == "meanwhile" and os.path.basename(name) == os.path.basename(target) and not created:
        busy.append(1)
        created.append(name)
        with open(target, "x") as other:
            other.write("mine")
        busy.clear()
    elif mode == "fail":
        created.append(name)
        if len(created) == 3:
            sys.stderr.write("third=" + os.path.basename(name) + "\n")
            sys.stderr.flush()
            resource.setrlimit(resource.RLIMIT_FSIZE, (0, resource.getrlimit(resource.RLIMIT_FSIZE)[1]))

sys.dont_write_bytecode = True
sys.addaudithook(hook)
sys.argv = [tool, *arguments]
sys.path.insert(0, os.path.dirname(tool))
runpy.run_path(tool, run_name="__main__")
"""


def line_of(name):
    return f"{PATHS[name]} ({name})"


class Models(Case):
    def models(self, code):
        before = snapshot(self.project)
        result = self.run_tool("--models", code=code)
        self.assertEqual(snapshot(self.project), before, "--models wrote in the project")
        return result.stdout.splitlines()

    def test_empty_project(self):
        lines = self.models(1)
        for wanted in ("missing: workshop.json (settings)", "missing: CLAUDE.md (instructions)",
                       "documents: listed once workshop.json exists"):
            self.assertIn(wanted, lines)
        self.assertEqual(snapshot(self.project), {})

    def test_one_document_missing(self):
        self.write_complete()
        (self.project / "docs/features.md").unlink()
        lines = self.models(1)
        self.assertIn("missing: docs/features.md (documents.features)", lines)
        self.assertIn("to lay: --lay documents", lines)
        self.assertEqual([l for l in lines if l.startswith(("missing: ", "sections missing: "))],
                         ["missing: docs/features.md (documents.features)"])

    def test_nothing_missing_every_line_is_present(self):
        self.write_complete()
        lines = self.models(0)
        wanted = [f"present: {line_of(name)}" for name in PATHS]
        wanted += ["present: workshop.json (settings)", "present: CLAUDE.md (instructions)",
                   "present: app/CLAUDE.md (instructions)"]
        self.assertEqual(sorted(lines), sorted(wanted))

    def test_short_orchestration_file_of_the_former_version(self):
        self.write_complete()
        self.write("docs/orchestration.md", SHORT_ORCHESTRATION)
        self.assertIn(
            "sections missing: docs/orchestration.md (documents.orchestration): 12, 13, 14, 17, 19", self.models(1))

    def test_a_close_number_is_not_the_section(self):
        self.write_complete()
        self.write("docs/orchestration.md", headings("12.1 A", "130 B", "14 C", "17. D", "19"))
        self.assertIn("sections missing: docs/orchestration.md (documents.orchestration): 12, 13", self.models(1))

    def test_a_title_as_a_bold_lead_counts(self):
        forms = {
            "stop": "**Confidentiality.** Roles, never names.", "colon": "**Confidentiality:** roles.",
            "bold alone": "**Confidentiality**", "bracket": "**Confidentiality (roles)** never names.",
            "list, other case": "- **CONFIDENTIALITY.** Roles.",
        }
        others = headings(*(t for t in CLAUDE_TITLES if t != "Confidentiality"))
        for label, lead in forms.items():
            with self.subTest(label):
                self.write_complete()
                self.write("CLAUDE.md", others + lead + "\n")
                self.assertIn("present: CLAUDE.md (instructions)", self.models(0))

    def test_a_title_inside_a_code_block_does_not_count(self):
        self.write_complete()
        others = headings(*(t for t in CLAUDE_TITLES if t != "Confidentiality"))
        self.write("CLAUDE.md", others + "```\n## Confidentiality\n```\n")
        self.assertIn("sections missing: CLAUDE.md (instructions): Confidentiality", self.models(1))

    def test_no_line_for_an_application_folder_that_is_absent(self):
        self.write_settings()
        lines = self.models(1)
        self.assertIn("missing: CLAUDE.md (instructions)", lines)
        self.assertEqual([l for l in lines if "app/CLAUDE.md" in l], [])

    def test_a_name_the_render_refuses_is_neither_present_nor_offered(self):
        for label in ("link to a file", "broken link", "folder"):
            with self.subTest(label):
                self.write_complete()
                path = self.project / "docs/features.md"
                path.unlink()
                if label == "folder":
                    path.mkdir()
                else:
                    os.symlink("installation.md" if label == "link to a file" else "gone.md", path)
                lines = self.models(1)
                named = [l for l in lines if "docs/features.md" in l]
                self.assertTrue(named, lines)
                self.assertEqual([l for l in named if l.startswith("present: ")], [])
                self.assertNotIn("to lay: --lay documents", lines)
                if path.is_symlink():
                    path.unlink()
                else:
                    path.rmdir()

    def test_settings_refused_for_another_reason(self):
        values = settings()
        del values["project"]["agent_tag"]
        self.write_settings(values)
        before = snapshot(self.project)
        result = self.run_tool("--models", code=78)
        self.assertIn("agent_tag", result.stdout + result.stderr)
        self.assertEqual(snapshot(self.project), before)

    def test_a_document_that_cannot_be_read(self):
        self.write_complete()
        path = self.project / "docs/orchestration.md"
        path.chmod(0)
        self.addCleanup(path.chmod, 0o644)
        self.run_tool("--models", code=3)

    def test_project_folder_absent(self):
        self.project = self.tmp / "nowhere"
        result = self.run_tool("--models", code=2)
        self.assertNotIn("--into", result.stderr.split("error:")[-1])
        self.assertFalse(self.project.exists())


class RefusedRender(Case):
    def refused(self):
        before = snapshot(self.project)
        out = self.tmp / "rendered"
        result = self.run_tool("--into", str(out), code=78)
        self.assertFalse(out.exists())
        self.assertEqual(snapshot(self.project), before)
        return (result.stdout + result.stderr).splitlines()

    def only(self, lines, word):
        found = [l for l in lines if word in l]
        self.assertEqual(len(found), 1, lines)
        return found[0]

    def test_absent_document_has_the_offer_on_its_line_for_each_option(self):
        self.write_complete()
        (self.project / "docs/features.md").unlink()
        self.assertTrue(self.only(self.refused(), "documents.features").endswith(OFFER))
        for option in ("--check", "--unset"):
            with self.subTest(option):
                result = self.run_tool(option, code=78)
                self.assertTrue(self.only((result.stdout + result.stderr).splitlines(), "documents.features").endswith(OFFER))

    def test_a_link_gets_the_former_line(self):
        self.write_complete()
        (self.project / "docs/features.md").unlink()
        os.symlink("installation.md", self.project / "docs/features.md")
        self.assertEqual(self.only(self.refused(), "documents.features"),
                         "setting documents.features: file missing, a link or outside the project: docs/features.md")

    def test_an_absent_script_gets_the_former_line(self):
        self.write_complete()
        values = settings()
        values["tools"] = {"doctor": "tools/doctor.py"}
        self.write_settings(values)
        self.assertEqual(self.only(self.refused(), "tools.doctor"),
                         "setting tools.doctor: file missing, a link or outside the project: tools/doctor.py")


class Lay(Case):
    def lay(self, word, code=0):
        result = self.run_tool("--lay", word, code=code)
        return result.stdout.splitlines()

    def assert_refused(self, *words, word="documents"):
        before = snapshot(self.tmp / "project")
        result = self.run_tool("--lay", word, code=78)
        for wanted in words:
            self.assertIn(wanted, result.stdout + result.stderr)
        self.assertEqual(snapshot(self.project), before, "a refused laying wrote")
        return result.stdout + result.stderr

    def assert_laid(self, name, relative_model):
        path = self.project / name
        self.assertTrue(path.is_file(), name)
        self.assertEqual(path.read_bytes(), self.model_bytes(relative_model), name)
        self.assertTrue(path.stat().st_mode & stat.S_IWUSR, f"{name} is not writable by its owner")

    def assert_others_laid(self, *but):
        for name, relative in DOCUMENT_MODELS.items():
            if name not in but:
                self.assert_laid(PATHS[name], relative)

    def test_documents_only(self):
        self.write_settings()
        lines = self.lay("documents")
        self.assert_others_laid()
        self.assertEqual(sorted(l for l in lines if l.startswith("laid: ")), sorted(f"laid: {line_of(n)}" for n in PATHS))
        self.assertFalse(os.path.lexists(self.project / "CLAUDE.md"))
        self.assertFalse(os.path.lexists(self.project / ".claude"))

    def test_optional_document_not_set(self):
        values = settings()
        del values["documents"]["audit_checks"]
        self.write_settings(values)
        lines = self.lay("documents")
        self.assertEqual(len([l for l in lines if l.startswith("laid: ")]), 7, lines)
        self.assertFalse(os.path.lexists(self.project / "docs/audit-checks.md"))

    def test_settings_on_an_empty_project(self):
        self.assertEqual(self.lay("settings"), ["laid: workshop.json (settings)"])
        self.assert_laid("workshop.json", SETTINGS_MODEL)
        self.assertEqual(sorted(snapshot(self.project)), ["workshop.json"])

    def test_settings_are_needed_first(self):
        for word in ("documents", "instructions"):
            with self.subTest(word):
                self.assert_refused("workshop.json", word=word)

    def test_without_a_word_or_with_another_word_is_a_usage_error(self):
        self.write_settings()
        before = snapshot(self.project)
        for arguments in (["--lay"], ["--lay", "all"], ["--lay", "documents", "--check"], ["--models", "--check"]):
            with self.subTest(arguments):
                result = self.run_tool(*arguments, code=2)
                self.assertIn("--lay", result.stderr)
                self.assertNotIn("unrecognized", result.stderr)
                self.assertEqual(snapshot(self.project), before)

    def test_no_other_option_writes_in_the_project(self):
        self.write_settings()
        options = (("--into", str(self.tmp / "out"), 78), ("--check", None, 78), ("--unset", None, 78), ("--models", None, 1))
        for option, value, code in options:
            with self.subTest(option):
                before = snapshot(self.project)
                self.run_tool(*[option, value] if value else [option], code=code)
                self.assertEqual(snapshot(self.project), before)

    def test_tool_files_are_not_modelled(self):
        values = settings()
        values["tools"] = {"queue_settings": "docs/queue.yaml"}
        self.write_settings(values)
        output = self.assert_refused("tools.queue_settings")
        line = [l for l in output.splitlines() if "tools.queue_settings" in l]
        self.assertEqual(len(line), 1, output)
        self.assertNotIn("model", line[0])

    def test_an_empty_file_is_kept(self):
        self.write_settings()
        self.write("docs/features.md", "")
        self.assertIn("kept: docs/features.md (documents.features)", self.lay("documents"))
        self.assertEqual((self.project / "docs/features.md").read_bytes(), b"")
        self.assert_others_laid("documents.features")

    def test_a_broken_link_is_kept(self):
        self.write_settings()
        (self.project / "docs").mkdir()
        os.symlink("../../elsewhere.md", self.project / "docs/features.md")
        self.assertIn("kept: docs/features.md (documents.features)", self.lay("documents"))
        self.assertEqual(os.readlink(self.project / "docs/features.md"), "../../elsewhere.md")
        self.assertFalse(os.path.lexists(self.tmp / "elsewhere.md"))

    def test_existing_settings_are_kept(self):
        self.write("workshop.json", "not even JSON\n")
        self.assertEqual(self.lay("settings"), ["kept: workshop.json (settings)"])
        self.assertEqual((self.project / "workshop.json").read_text(), "not even JSON\n")

    def driven(self, mode, target):
        return subprocess.run(
            [sys.executable, "-I", "-c", DRIVER, mode, str(target), str(self.tool), str(self.project), "--lay", "documents"],
            cwd=self.tmp, env=self.environment, capture_output=True, text=True, timeout=30,
        )

    def test_a_file_created_meanwhile_is_kept(self):
        self.write_settings()
        result = self.driven("meanwhile", self.project / "docs/installation.md")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.project / "docs/installation.md").read_text(), "mine")
        self.assertIn("kept: docs/installation.md (documents.installation)", result.stdout.splitlines())
        self.assert_others_laid("documents.installation")

    def test_a_write_failure_leaves_no_truncated_file_and_a_second_run_finishes(self):
        self.write_settings()
        result = self.driven("fail", "-")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        third = [l for l in result.stderr.splitlines() if l.startswith("third=")]
        self.assertEqual(len(third), 1, result.stderr)
        name = third[0].removeprefix("third=")
        self.assertFalse(os.path.lexists(self.project / "docs" / name), name)
        self.assertIn(name, result.stderr.replace(third[0], ""))
        left = sorted((self.project / "docs").glob("*.md"))
        self.assertEqual(len(left), 2, left)
        models = {PATHS[n]: m for n, m in DOCUMENT_MODELS.items()}
        for path in left:
            self.assertEqual(path.read_bytes(), self.model_bytes(models[f"docs/{path.name}"]))
        self.lay("documents")
        self.assert_others_laid()

    def test_a_second_run_writes_nothing(self):
        self.write_settings()
        self.lay("documents")
        before = snapshot(self.project)
        times = {p: p.stat().st_mtime_ns for p in self.project.rglob("*") if p.is_file()}
        lines = self.lay("documents")
        self.assertEqual(sorted(lines), sorted(f"kept: {line_of(n)}" for n in PATHS))
        self.assertEqual(snapshot(self.project), before)
        self.assertEqual({p: p.stat().st_mtime_ns for p in times}, times)

    def test_places_refused_for_a_document(self):
        for path in (".Claude/features.md", ".git/features.md", "Tools/features.md", "docs/claude.md", "docs/CLAUDE.local.md",
                     "docs/agents.md", "docs/features.sh", "workshop.json/features.md"):
            with self.subTest(path):
                values = settings()
                values["documents"]["features"] = path
                self.write_settings(values)
                self.assert_refused("documents.features")

    def test_a_linked_parent_is_refused(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        self.write_settings()
        os.symlink(outside, self.project / "docs")
        self.assert_refused("documents.features")
        self.assertEqual(list(outside.iterdir()), [])

    def test_two_missing_documents_with_one_path_are_refused(self):
        for other in ("docs/none.md", "Docs/None.md"):
            with self.subTest(other):
                values = settings()
                values["documents"]["front_checklist"] = "docs/none.md"
                values["documents"]["application_slices"] = other
                self.write_settings(values)
                self.assert_refused("documents.front_checklist", "documents.application_slices")

    def test_a_missing_document_inside_the_path_of_another_is_refused(self):
        cases = {
            "file first": ("docs/a.md", "docs/a.md/b.md"),
            "inner first": ("docs/a.md/b.md", "docs/a.md"),
            "other case": ("docs/a.md", "Docs/A.md/b.md"),
            "two levels down": ("docs/a.md", "docs/a.md/c/b.md"),
        }
        for label, (features, orchestration) in cases.items():
            with self.subTest(label):
                # A failing case may have written: each case starts from an empty project.
                shutil.rmtree(self.project)
                self.project.mkdir()
                values = settings()
                values["documents"]["features"] = features
                values["documents"]["orchestration"] = orchestration
                self.write_settings(values)
                self.assert_refused("documents.features", "documents.orchestration")

    def test_a_linked_folder_below_the_first_level_is_refused(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        values = settings()
        values["documents"]["features"] = "docs/sub/features.md"
        self.write_settings(values)
        (self.project / "docs").mkdir()
        os.symlink(outside, self.project / "docs/sub")
        self.assert_refused("documents.features")
        self.assertEqual(list(outside.iterdir()), [])

    def test_two_settings_on_one_existing_document_are_accepted(self):
        values = settings()
        values["documents"]["front_checklist"] = "docs/none.md"
        values["documents"]["application_slices"] = "docs/none.md"
        self.write_settings(values)
        self.write("docs/none.md", "Nothing.\n")
        self.lay("documents")
        self.assertEqual((self.project / "docs/none.md").read_text(), "Nothing.\n")
        self.assert_others_laid("documents.front_checklist", "documents.application_slices")


class Instructions(Case):
    def setUp(self):
        super().setUp()
        self.project = self.tmp / "my project"
        self.project.mkdir()
        self.write_settings()
        (self.project / "app").mkdir()

    def lay(self, code=0):
        return self.run_tool("--lay", "instructions", code=code).stdout.splitlines()

    def command(self, lines):
        found = [l for l in lines if "--lay instructions" in l]
        self.assertEqual(len(found), 1, lines)
        return found[0][found[0].index("python3.15 -I "):]

    def test_in_a_terminal_both_files_are_laid(self):
        self.lay()
        for name, relative in (("CLAUDE.md", PROJECT_INSTRUCTIONS), ("app/CLAUDE.md", APPLICATION_INSTRUCTIONS)):
            self.assertEqual((self.project / name).read_bytes(), self.model_bytes(relative), name)

    def test_in_a_session_nothing_is_written_and_the_command_is_given(self):
        for label, value in (("set", "1"), ("empty", "")):
            with self.subTest(label):
                self.environment["CLAUDECODE"] = value
                before = snapshot(self.project)
                lines = self.lay(code=4)
                self.assertEqual(snapshot(self.project), before)
                self.assertEqual(shlex.split(self.command(lines)),
                                 ["python3.15", "-I", str(self.tool), str(self.project), "--lay", "instructions"])

    def test_the_command_given_works_as_it_is(self):
        self.environment["CLAUDECODE"] = "1"
        command = self.command(self.lay(code=4))
        del self.environment["CLAUDECODE"]
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        result = subprocess.run(["/bin/bash", "-c", command], cwd=elsewhere, env=self.environment, capture_output=True,
                                text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.project / "CLAUDE.md").read_bytes(), self.model_bytes(PROJECT_INSTRUCTIONS))

    def test_in_a_session_with_one_file_absent_it_still_refuses(self):
        self.write("CLAUDE.md", "Mine.\n")
        self.environment["CLAUDECODE"] = "1"
        before = snapshot(self.project)
        self.command(self.lay(code=4))
        self.assertEqual(snapshot(self.project), before)

    def test_in_a_session_with_nothing_to_create(self):
        self.write("CLAUDE.md", "Mine.\n")
        self.write("app/CLAUDE.md", "Mine too.\n")
        self.environment["CLAUDECODE"] = "1"
        self.assertEqual(self.lay(), ["kept: CLAUDE.md (instructions)", "kept: app/CLAUDE.md (instructions)"])

    def test_an_existing_file_without_a_cited_section_is_not_changed(self):
        self.write("CLAUDE.md", "# Mine\n")
        self.assertIn("kept: CLAUDE.md (instructions)", self.lay())
        self.assertEqual((self.project / "CLAUDE.md").read_text(), "# Mine\n")

    def test_a_linked_application_folder_is_refused(self):
        (self.project / "app").rmdir()
        outside = self.tmp / "outside"
        outside.mkdir()
        os.symlink(outside, self.project / "app")
        before = snapshot(self.project)
        self.run_tool("--lay", "instructions", code=78)
        self.assertEqual(snapshot(self.project), before)
        self.assertEqual(list(outside.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
