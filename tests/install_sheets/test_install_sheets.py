"""tools/install_sheets.py on an invented project, with the templates of agents/, commands/, skills/ and docs/agents/ (cases a to f of the design).

    python3 -I -m unittest discover -s tests/install_sheets -q

Layout expected from the tool: agents/X, commands/X and skills/X are rendered under .claude/, docs/agents/common-block.md
at the place named by documents.common_block.
"""
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
SCRIPT = WORKSHOP / "tools" / "install_sheets.py"
TEMPLATE_FOLDERS = ("agents", "commands", "skills", "docs/agents")
COMMON_BLOCK = Path("docs/agents/common-block.md")
STOPPING_COMMANDS = ("audit", "batch", "close", "implement", "pilot", "start")
MARK = re.compile(r"\{\{([a-z_]+)\.([a-z_]+)\}\}")

SETTINGS = {
    "process": {"rules": "handbook/process-rules.md"},
    "sandbox": {"signal": "/Library/Application Support/Acme/50-acme-sandbox.json"},
    "documents": {
        "common_block": "handbook/agents/common.md",
        "features": "handbook/features.md",
        "orchestration": "handbook/sequencing.md",
        "test_strategy": "handbook/testing.md",
        "installation": "handbook/setup-steps.md",
        "front_checklist": "handbook/agents/front-list.md",
        "application_slices": "handbook/slices.md",
        "consumer_section": "What Acme will consume",
    },
    "folders": {"workshop": "~/Acme-Lab", "data": "~/.acme-data", "local": ".acme", "security_method": "~/Acme-Lab/method-copy"},
    "project": {
        "application": "shopfront",
        "workshop_label": "acme",
        "variable_prefix": "ACME",
        "agent_tag": "Acme-Tag",
    },
}

# The settings a project may leave out, all invented. A script lives in tools/ here on purpose: that folder is open to a script.
OPTIONAL = {
    "tools": {
        "tracker": "tools/zz_tracker.py", "queue_reader": "tools/zz_queue_reader.py", "worktree": "tools/zz_worktree.sh",
        "run_tree": "tools/zz_run_tree.sh", "suites": "checks/zz_suites.sh", "suite_selector": "tools/zz_selector.py",
        "identifier_scan": "tools/zz_scan.py", "review_converter": "tools/zz_converter.py", "doctor": "tools/zz_doctor.py",
        "morning_summary": "tools/zz_summary.zsh",
        "route_check": "tools/zz_route.py",
        "queue_settings": "handbook/zz_queue.yaml", "suite_list": "checks/zz_suite_list.txt",
        "edition_rules": "handbook/zz_edition.yaml", "added_guards": "handbook/zz_guards.tsv",
        "push_envelope": "zz_push.sh", "test_database_envelope": "zz_dbtest.sh", "image_envelope": "zz_image.sh",
    },
    "documents": {
        "audit_checks": "handbook/zz_audit_checks.md",
        "step_medians": "handbook/zz_step_medians.md",
        "demo_journey": ["checks/zz_journey.spec.ts"],
        "readme_sections": ["the zz rentals", "the zz repairs"],
    },
    "limits": {
        "reserved_commands": ["zz_admin.py", "zz_admin.py purge", "zz_ledger.sh close-year"],
        "reserved_actions": ["zz catalogue rebuild", "zz archive purge"],
        "closed_paths": ["zz-shelf", "zz_inbox/raw"],
        "audit_closed_paths": ["zz-vault/"],
        "audit_readable_files": ["zz_open.yaml"],
        "structure_only_files": ["zz_values.yaml", "zz_sizes.yaml"],
        "protective_suites": ["zz_guard", "zz_fence"],
        "masking_threshold": ["7"],
    },
}
OPTIONAL_NAMES = tuple((section, key) for section, keys in OPTIONAL.items() for key in keys)
LIST_SETTING = ("limits", "reserved_commands")
NONE_NAMED = "none named in `limits.reserved_commands`"
# Every setting written as a list: left out or empty, it renders as "none named in `section.key`".
LIST_SETTINGS = tuple(
    (section, key) for section, keys in OPTIONAL.items() for key, value in keys.items() if isinstance(value, list)
)


def none_named(section, key):
    return f"none named in `{section}.{key}`"

# Written by hand in a sheet, these are settings left unfilled. Every other <...> is plain text and stays.
UNFILLED = (
    "{{",
    "<application>",
    "<workshop folder>",
    "<workshop>",
    "<PROJECT>",
    "<initiative>",
    "<data folder>",
    "<sandbox.signal>",
    "[Oarcrew]",
    "What the application will consume",
    "about the workshop",
    "library indexer",
    ".workshop/",
    "process.rules` (`workshop.json`)",
    "docs/agents/argus-liste-passe-front.md",
    "docs/agents/bloc-commun.md",
    "docs/agents/common-block.md",
    "application-tranches",
    "docs/index-features.md",
    "docs/installation.md",
    "docs/orchestration.md",
    "docs/strategie-tests.md",
)


def unfilled_found(name, text):
    """The words not to be left in the file `name` that `text` holds ("{{" included)."""
    return [w for w in unfilled_words(name) if w in text]


def unfilled_words(name):
    """The words not to be left in the file `name`. "about the workshop" is original text in calliope.md: only iris.md, whose
    ban is about the whole lab, must not carry it."""
    return [w for w in UNFILLED if w != "about the workshop" or name == "iris.md"]


def templates():
    return sorted(
        p.relative_to(WORKSHOP) for folder in TEMPLATE_FOLDERS for p in (WORKSHOP / folder).rglob("*") if p.is_file()
    )


def installed_path(template, settings):
    if template == COMMON_BLOCK:
        return Path(settings["documents"]["common_block"])
    return Path(".claude", *template.parts)


def filled(text, settings):
    def value_of(mark):
        section, key = mark.group(1), mark.group(2)
        value = settings.get(section, {}).get(key)
        if value is None or value == []:
            if (section, key) in LIST_SETTINGS:
                return none_named(section, key)
            if (section, key) in OPTIONAL_NAMES:
                return f"NOT-SET-{key}"
        if isinstance(value, list):
            return ", ".join(f"`{item}`" for item in value)
        return settings[section][key]

    return MARK.sub(value_of, text)


def snapshot(root):
    return {
        str(p.relative_to(root)): p.read_bytes() if p.is_file() else None
        for p in sorted(root.rglob("*"))
    }


class Templates(unittest.TestCase):
    """(a) The templates hold marks, no setting written by hand."""

    def test_no_setting_is_written_by_hand(self):
        left = sorted(
            f"{template}: {word}"
            for template in templates()
            for word in unfilled_found(template.name, (WORKSHOP / template).read_text(encoding="utf-8"))
            if word != "{{"
        )
        self.assertEqual(left, [])

    def test_every_mark_names_a_known_setting(self):
        marks = set()
        for template in templates():
            text = (WORKSHOP / template).read_text(encoding="utf-8")
            marks |= set(MARK.findall(text))
            self.assertEqual(text.count("{{"), len(MARK.findall(text)), str(template))
        self.assertTrue(marks, "no mark in the templates")
        self.assertEqual(sorted(m for m in marks if m[1] not in SETTINGS.get(m[0], {}) and m not in OPTIONAL_NAMES), [])


class InstallSheets(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.project = self.tmp / "project"
        self.out = self.tmp / "rendered"
        self.project.mkdir()
        self.settings = copy.deepcopy(SETTINGS)
        self.write_settings()
        # Every cited document exists, except the common block, which the tool brings.
        for key, name in [("rules", SETTINGS["process"]["rules"]), *SETTINGS["documents"].items()]:
            if key not in ("common_block", "consumer_section"):
                self.write(self.project / name, f"invented {key}\n")

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def write_settings(self):
        self.write(self.project / "workshop.json", json.dumps(self.settings))

    def run_tool(self, *args):
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT), str(self.project), *args],
            cwd=self.tmp, capture_output=True, text=True, timeout=30,
        )

    def render(self):
        result = self.run_tool("--into", str(self.out))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def install(self):
        self.render()
        shutil.copytree(self.out, self.project, dirs_exist_ok=True)

    def check(self, code):
        before = snapshot(self.project)
        result = self.run_tool("--check")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual(snapshot(self.project), before, "--check wrote in the project")
        return result.stdout + result.stderr

    # (a)
    def test_full_render_leaves_no_setting_unfilled(self):
        before = snapshot(self.project)
        self.render()
        self.assertEqual(snapshot(self.project), before, "--into wrote in the project")
        rendered = sorted(str(p.relative_to(self.out)) for p in self.out.rglob("*") if p.is_file())
        self.assertEqual(rendered, sorted(str(installed_path(t, self.settings)) for t in templates()))
        for name in rendered:
            text = (self.out / name).read_text(encoding="utf-8")
            self.assertEqual(unfilled_found(Path(name).name, text), [], name)
        everything = "".join((self.out / name).read_text(encoding="utf-8") for name in rendered)
        for word in ("<n>", "<branch>", "<verdict>"):
            self.assertIn(word, everything)
        for command in STOPPING_COMMANDS:
            text = (self.out / ".claude" / "commands" / f"{command}.md").read_text(encoding="utf-8")
            self.assertIn(SETTINGS["process"]["rules"], text, command)

    # (b)
    def test_three_faults_are_listed_at_once_and_nothing_is_written(self):
        del self.settings["project"]["agent_tag"]
        self.settings["folders"]["workshop"] = "~/Acme-Lab/`x`"
        self.write_settings()
        (self.project / SETTINGS["documents"]["features"]).unlink()
        result = self.run_tool("--into", str(self.out))
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 78, output)
        lines = [line for line in output.splitlines() if line.strip()]
        self.assertEqual(len(lines), 3, output)
        for key in ("project.agent_tag", "folders.workshop", "documents.features"):
            self.assertEqual(sum(key in line for line in lines), 1, output)
        self.assertFalse(self.out.exists())

    # (c)
    def test_a_trapped_value_is_refused(self):
        traps = (
            ("folders", "local", "x), Bash(*"),
            ("sandbox", "signal", '/tmp/a" ] || true; [ -f "b'),
        )
        for section, key, value in traps:
            with self.subTest(setting=f"{section}.{key}"):
                self.settings = copy.deepcopy(SETTINGS)
                self.settings[section][key] = value
                self.write_settings()
                result = self.run_tool("--into", str(self.out))
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, 78, output)
                self.assertIn(f"{section}.{key}", output)
                self.assertFalse(self.out.exists())

    # (c)
    def test_a_folder_through_claude_git_or_tools_is_refused(self):
        traps = {
            "local": (".claude/commands", ".git", "tools/hooks", ".Claude", ".acme/.GIT", "Tools/hooks"),
            "workshop": ("~/.claude", "~/Acme-Lab/.Git", "~/Acme-Lab/tools"),
            "data": ("~/.CLAUDE/data", "~/.git", "~/.acme-data/tools"),
        }
        for key, values in traps.items():
            for value in values:
                with self.subTest(setting=f"folders.{key}", value=value):
                    self.settings = copy.deepcopy(SETTINGS)
                    self.settings["folders"][key] = value
                    self.write_settings()
                    out = self.tmp / f"refused-{key}-{values.index(value)}"
                    result = self.run_tool("--into", str(out))
                    output = result.stdout + result.stderr
                    self.assertEqual(result.returncode, 78, output)
                    self.assertIn(f"folders.{key}", output)
                    self.assertFalse(out.exists())

    def rendered_text(self, *parts):
        return self.out.joinpath(".claude", *parts).read_text(encoding="utf-8")

    def test_the_tag_of_the_sheets_is_a_setting(self):
        self.render()
        sheets = sorted((self.out / ".claude" / "agents").glob("*.md"))
        self.assertTrue(sheets)
        for sheet in sheets:
            with self.subTest(sheet=sheet.name):
                self.assertIn("\ndescription: [Acme-Tag] ", sheet.read_text(encoding="utf-8"))

    def test_the_controlled_section_of_implement_is_a_setting(self):
        self.render()
        self.assertIn('the section "What Acme will consume"', self.rendered_text("commands", "implement.md"))

    def test_iris_sends_nothing_about_the_lab(self):
        self.render()
        self.assertIn("send nothing about the lab in an address", self.rendered_text("agents", "iris.md"))

    def test_ada_follows_the_slices_document_of_the_settings(self):
        self.render()
        [line] = [l for l in self.rendered_text("agents", "ada.md").splitlines() if "(W19)" in l and "follow" in l]
        self.assertIn(SETTINGS["documents"]["application_slices"], line)

    # Janus converts the review with the whole path of the record (change janus-review-record-path).
    def set_the_review_converter(self):
        self.write(self.project / "tools" / "zz_converter.py", "# invented converter\n")
        self.settings["tools"] = {"review_converter": "tools/zz_converter.py"}
        self.write_settings()

    def test_janus_is_given_the_whole_conversion_command_and_reads_no_settings_file(self):
        self.set_the_review_converter()
        self.render()
        janus = self.rendered_text("agents", "janus.md")
        self.assertIn("`tools/zz_converter.py <review> <tree> --sortie ~/.acme-data/revue-poussee/<tree>.json`", janus)
        self.assertIn("read no settings file to find it", janus)
        self.assertNotIn("<review file of the tree>", janus)

    def test_the_path_of_the_record_follows_the_data_folder_of_the_settings(self):
        self.set_the_review_converter()
        self.settings["folders"]["data"] = "~/Bike-Records"
        self.write_settings()
        self.render()
        janus = self.rendered_text("agents", "janus.md")
        self.assertIn("`tools/zz_converter.py <review> <tree> --sortie ~/Bike-Records/revue-poussee/<tree>.json`", janus)
        self.assertNotIn(".acme-data", janus)

    def test_without_a_converter_the_command_is_not_set_and_the_review_is_not_passed(self):
        self.render()
        janus = self.rendered_text("agents", "janus.md")
        self.assertIn("`NOT-SET-review_converter <review> <tree> --sortie ~/.acme-data/revue-poussee/<tree>.json`", janus)
        common = (self.out / SETTINGS["documents"]["common_block"]).read_text(encoding="utf-8")
        for words in ("conversion of the review", "counts as NOT PASSED", "with no push"):
            self.assertIn(words, common)

    def test_janus_returns_a_refused_conversion_and_never_writes_the_record(self):
        self.render()
        janus = self.rendered_text("agents", "janus.md")
        self.assertIn("is returned as is, never worked around; the same holds when the command itself is refused", janus)
        self.assertIn("you never write or edit the review or the JSON yourself", janus)

    def test_the_guide_says_the_data_folder_is_the_one_the_push_envelope_reads(self):
        guide = (WORKSHOP / "docs" / "setup.md").read_text(encoding="utf-8")
        [row] = [line for line in guide.splitlines() if line.startswith("| `folders.data` |")]
        for words in ("push envelope reads", "`revue-poussee/`", "`~/`", "without a space"):
            with self.subTest(words):
                self.assertIn(words, row)

    # (d)
    def test_check_sees_a_retouched_sheet_then_a_changed_setting(self):
        self.install()
        self.check(0)

        sheet = self.project / ".claude" / "agents" / "eumaeus.md"
        kept = sheet.read_bytes()
        sheet.write_bytes(kept + b"one line added by hand\n")
        self.assertIn(".claude/agents/eumaeus.md", self.check(1))
        sheet.write_bytes(kept)
        self.check(0)

        self.settings["project"]["variable_prefix"] = "OTHER"
        self.write_settings()
        self.check(1)

    # (e)
    def test_a_sheet_of_the_project_is_neither_touched_nor_reported(self):
        own = self.project / ".claude" / "agents" / "own-critic.md"
        self.write(own, "written by the project, with a <workshop> of its own\n")
        kept = own.read_bytes()
        self.install()
        self.assertFalse((self.out / ".claude" / "agents" / "own-critic.md").exists())
        self.assertNotIn("own-critic", self.check(0))
        self.assertEqual(own.read_bytes(), kept)

    # (f)
    def test_outside_the_marks_the_render_is_the_template(self):
        self.render()
        for template in templates():
            with self.subTest(template=str(template)):
                source = (WORKSHOP / template).read_bytes().decode("utf-8")
                made = (self.out / installed_path(template, self.settings)).read_bytes()
                self.assertEqual(made, filled(source, self.settings).encode("utf-8"))

    def refused(self, *expected, code=78):
        """A render refused with `code`, that says each of `expected` and writes nothing."""
        before = snapshot(self.project)
        result = self.run_tool("--into", str(self.out))
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        for word in expected:
            self.assertIn(word, output)
        self.assertFalse(self.out.exists())
        self.assertEqual(snapshot(self.project), before)

    def test_a_common_block_on_a_right_an_instruction_or_a_cited_document_is_refused(self):
        places = (
            "handbook/common.txt", "CLAUDE.md", "handbook/claude.MD", "CLAUDE.local.md", "handbook/AGENTS.md",
            ".claude/agents/common.md", "handbook/.Claude/common.md", SETTINGS["documents"]["features"].upper(),
            SETTINGS["process"]["rules"],
        )
        for place in places:
            with self.subTest(place=place):
                self.settings = copy.deepcopy(SETTINGS)
                self.settings["documents"]["common_block"] = place
                self.write_settings()
                self.refused("documents.common_block")

    def test_a_cited_document_that_is_a_link_or_leads_out_of_the_project_is_refused(self):
        document = self.project / SETTINGS["documents"]["features"]
        inside = self.project / SETTINGS["documents"]["orchestration"]
        self.write(self.tmp / "elsewhere" / "features.md", "outside\n")
        with self.subTest(case="link to a file of the project"):
            document.unlink()
            document.symlink_to(inside)
            self.refused("documents.features")
        with self.subTest(case="folder link out of the project"):
            document.unlink()
            (self.project / "out").symlink_to(self.tmp / "elsewhere")
            self.settings["documents"]["features"] = "out/features.md"
            self.write_settings()
            self.refused("documents.features")

    def test_a_signal_written_in_a_personal_folder_is_refused(self):
        for value in ("/Users/someone/signal.json", "/home/someone/signal.json", "relative/signal.json"):
            with self.subTest(value=value):
                self.settings["sandbox"]["signal"] = value
                self.write_settings()
                self.refused("sandbox.signal")

    def test_an_output_folder_already_there_or_inside_the_project_is_a_usage_error(self):
        there = self.tmp / "there"
        there.mkdir()
        dangling = self.tmp / "dangling"
        dangling.symlink_to(self.tmp / "nowhere")
        for out in (there, dangling, self.project / "rendered", self.project):
            with self.subTest(out=out.name):
                before = snapshot(self.tmp)
                result = self.run_tool("--into", str(out))
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertEqual(snapshot(self.tmp), before)

    def test_check_reports_a_linked_folder_of_the_project(self):
        self.install()
        agents = self.project / ".claude" / "agents"
        moved = self.tmp / "agents-elsewhere"
        agents.rename(moved)
        agents.symlink_to(moved)
        result = self.run_tool("--check")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(".claude/agents/eumaeus.md", result.stdout)


class TemplateGuards(unittest.TestCase):
    """The guards on the templates, on invented template folders next to a copy of the tool."""

    setUp = InstallSheets.setUp
    write = InstallSheets.write
    write_settings = InstallSheets.write_settings

    def refused(self, template, expected, code=78, name="agents/x.md"):
        workshop = Path(tempfile.mkdtemp(dir=self.tmp))
        (workshop / "tools").mkdir()
        for tool in (SCRIPT, SCRIPT.with_name("workshop_settings.py")):
            shutil.copy(tool, workshop / "tools" / tool.name)
        if template is not None:
            self.write(workshop / name, template)
        result = subprocess.run(
            [sys.executable, "-I", str(workshop / "tools" / SCRIPT.name), str(self.project), "--into", str(self.out)],
            cwd=self.tmp, capture_output=True, text=True, timeout=30,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        self.assertIn(expected, output)
        self.assertFalse(self.out.exists())

    def test_the_invented_templates_are_rendered_when_they_are_sound(self):
        workshop = self.tmp / "sound"
        (workshop / "tools").mkdir(parents=True)
        for tool in (SCRIPT, SCRIPT.with_name("workshop_settings.py")):
            shutil.copy(tool, workshop / "tools" / tool.name)
        self.write(workshop / "agents" / "x.md", "tools: Read, Write({{folders.local}}/**)\n")
        # Files outside the template folders are never read: they would be refused if they were.
        for elsewhere in ("README.md", "docs/process/x.md", "tools/x.md"):
            self.write(workshop / elsewhere, "see {{project.unknown}}\n")
        result = subprocess.run(
            [sys.executable, "-I", str(workshop / "tools" / SCRIPT.name), str(self.project), "--into", str(self.out)],
            cwd=self.tmp, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual([str(p.relative_to(self.out)) for p in self.out.rglob("*") if p.is_file()], [".claude/agents/x.md"])

    def test_a_setting_other_than_the_local_folder_in_a_list_of_rights_is_refused(self):
        for head in ("tools:", "allowed-tools:"):
            with self.subTest(head=head):
                self.refused(f"{head} Read, Write({{{{folders.data}}}}/**)\n", "only folders.local is admitted")

    def test_a_list_of_rights_over_several_lines_is_refused(self):
        for template in ("tools:\n- Read\n", "allowed-tools: Read,\n  Write\n", "tools: Read,\n\tWrite\n"):
            with self.subTest(template=template):
                self.refused(template, "several lines")

    def test_an_unknown_or_badly_written_mark_is_refused(self):
        self.refused("see {{project.unknown}}\n", "unknown mark project.unknown")
        for template in ("see {{Project.application}}\n", "see {{ project.application }}\n", "see {{project}}\n"):
            with self.subTest(template=template):
                self.refused(template, "badly written mark")

    def test_a_template_without_a_place_or_no_template_writes_nothing(self):
        self.refused("text\n", "no known place", code=3, name="docs/agents/x.md")
        self.refused(None, "no template", code=3)


if __name__ == "__main__":
    unittest.main()
