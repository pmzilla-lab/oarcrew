"""The tools a project may leave out: the optional settings of tools/install_sheets.py, on invented tools.

    python3 -I -m unittest discover -s tests/install_sheets -q
"""
import copy
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_install_sheets as base  # noqa: E402

SIX_COMMANDS = ("batch", "close", "implement", "next", "pilot", "start")
SEVEN_COMMANDS = ("audit", *SIX_COMMANDS)
QUEUE_COMMANDS = ("batch", "close", "next", "start")
RESERVED_MARK = "{{limits.reserved_commands}}"
RIGHTS_SETTINGS = ("queue_reader", "worktree", "run_tree", "suites", "identifier_scan")
NOT_SET = re.compile(r"NOT-SET-([a-z_]+)")
NOT_SET_SENTENCE = (
    "`NOT-SET-<key>` stands for a tool this project has not set in `workshop.json` and is never run nor replaced by another "
    "tool: a convenience step that needs it is skipped and named in the final message; a control that needs it (tests, choice "
    "of the suites, identifier scan, conversion of the review) counts as NOT PASSED, which is said before the commit is asked "
    "for and again at the end, with no push, no publication and no closing; `/next`, `/start`, `/batch` and `/close` stop "
    "at once and name every missing queue setting together, \"goes on with its queue\" not applying to them; a ban that names "
    "it stays whole."
)
QUEUE_STOP = "If one of them begins with `NOT-SET-`, stop now and name all those that do."
GENERAL_WORDS = (
    'the list is `CLAUDE.md`, "Commands the user alone runs", which prevails over this reminder',
    "any launch against the real tracker",
    "the database scripts and the others of that list",
    "--source db",
    "psql",
    "docker exec",
)


def template_texts():
    return {path.as_posix(): (base.WORKSHOP / path).read_text(encoding="utf-8") for path in base.templates()}


def check_reserved_commands(texts, entries):
    """Every entry, subcommand included, is written in each of the six commands. An empty list checks nothing: it fails."""
    if not entries:
        raise AssertionError("no reserved command to check")
    missing = [
        f"{command}: {entry}"
        for command in SIX_COMMANDS
        for entry in entries
        if f"`{entry}`" not in texts[command]
    ]
    if missing:
        raise AssertionError("reserved command missing from " + ", ".join(missing))


class OptionalCase(unittest.TestCase):
    setUp = base.InstallSheets.setUp
    write = base.InstallSheets.write
    write_settings = base.InstallSheets.write_settings
    run_tool = base.InstallSheets.run_tool
    render = base.InstallSheets.render
    install = base.InstallSheets.install

    def fill_every_optional_setting(self):
        """The invented tools, and the files they name in the project."""
        for section, keys in copy.deepcopy(base.OPTIONAL).items():
            self.settings.setdefault(section, {}).update(keys)
        for key, value in base.OPTIONAL["tools"].items():
            if "/" in value:
                self.write(self.project / value, f"invented {key}\n")
        self.write(self.project / base.OPTIONAL["documents"]["audit_checks"], "invented checks\n")
        self.write(self.project / base.OPTIONAL["documents"]["step_medians"], "invented medians\n")
        self.write_settings()

    def rendered(self):
        """{template path: rendered text} of a render into a new folder."""
        self.out = Path(tempfile.mkdtemp(dir=self.tmp)) / "rendered"
        self.render()
        return {
            template.as_posix(): (self.out / base.installed_path(template, self.settings)).read_text(encoding="utf-8")
            for template in base.templates()
        }

    def rendered_commands(self, texts=None):
        texts = texts or self.rendered()
        return {command: texts[f"commands/{command}.md"] for command in SIX_COMMANDS}

    def invented_workshop(self, templates):
        """A version with the tool and only these templates, {relative path: text}."""
        workshop = Path(tempfile.mkdtemp(dir=self.tmp))
        (workshop / "tools").mkdir()
        for tool in (base.SCRIPT, base.SCRIPT.with_name("workshop_settings.py")):
            shutil.copy(tool, workshop / "tools" / tool.name)
        for name, text in templates.items():
            self.write(workshop / name, text)
        out = workshop / "rendered"
        result = subprocess.run(
            [sys.executable, "-I", str(workshop / "tools" / base.SCRIPT.name), str(self.project), "--into", str(out)],
            cwd=self.tmp, capture_output=True, text=True, timeout=30,
        )
        return result, out


class CitedTools(unittest.TestCase):
    def test_every_program_named_in_the_templates_is_a_delivered_tool(self):
        delivered = {path.name for path in (base.WORKSHOP / "tools").rglob("*") if path.is_file()}
        cited = {
            name
            for text in template_texts().values()
            for name in re.findall(r"[A-Za-z0-9_-]+\.(?:py|sh|zsh)\b", text)
        }
        self.assertEqual(sorted(cited - delivered), [])

    def test_every_tools_and_edition_path_of_the_templates_is_delivered(self):
        cited = {
            path.rstrip("./")
            for text in template_texts().values()
            for path in re.findall(r"(?<![A-Za-z0-9_./-])(?:tools|edition)/[A-Za-z0-9_./-]+", text)
        }
        self.assertTrue(cited, "no path read in the templates")
        self.assertEqual(sorted(path for path in cited if not (base.WORKSHOP / path).exists()), [])


class UnsetAndSet(OptionalCase):
    def test_with_no_optional_setting_each_tool_reads_as_not_set(self):
        texts = self.rendered()
        everything = "".join(texts.values())
        self.assertNotIn("{{", everything)
        expected = sorted(key for section, key in base.OPTIONAL_NAMES if (section, key) not in base.LIST_SETTINGS)
        self.assertEqual(sorted(set(NOT_SET.findall(everything))), expected)
        for section, key in base.LIST_SETTINGS:
            with self.subTest(setting=f"{section}.{key}"):
                self.assertIn(base.none_named(section, key), everything)
        for command, text in self.rendered_commands(texts).items():
            with self.subTest(command=command):
                self.assertIn(base.NONE_NAMED, text)

    def test_every_filled_setting_is_in_each_file_that_holds_its_mark(self):
        self.fill_every_optional_setting()
        texts = self.rendered()
        templates = template_texts()
        for section, key in base.OPTIONAL_NAMES:
            with self.subTest(setting=f"{section}.{key}"):
                holders = [name for name, text in templates.items() if f"{{{{{section}.{key}}}}}" in text]
                self.assertTrue(holders, "no template holds the mark")
                value = base.OPTIONAL[section][key]
                if (section, key) in base.LIST_SETTINGS:
                    value = ", ".join(f"`{item}`" for item in value)
                for name in holders:
                    self.assertIn(value, texts[name], name)
        for name, text in texts.items():
            with self.subTest(file=name):
                kept = [line for line in text.replace(NOT_SET_SENTENCE, "").splitlines() if not line.startswith("Queue settings:")]
                self.assertNotIn("NOT-SET-", "\n".join(kept))


class ReservedCommands(OptionalCase):
    ENTRIES = base.OPTIONAL["limits"]["reserved_commands"]

    def test_each_reserved_command_is_in_each_of_the_six_commands(self):
        self.fill_every_optional_setting()
        check_reserved_commands(self.rendered_commands(), self.ENTRIES)

    def test_the_check_of_reserved_commands_fails_on_an_empty_list(self):
        self.fill_every_optional_setting()
        commands = self.rendered_commands()
        check_reserved_commands(commands, self.ENTRIES)
        with self.assertRaisesRegex(AssertionError, "no reserved command to check"):
            check_reserved_commands(commands, [])

    def test_the_check_of_reserved_commands_names_the_one_command_that_lost_the_mark(self):
        self.fill_every_optional_setting()
        for damaged in SIX_COMMANDS:
            with self.subTest(command=damaged):
                templates = template_texts()
                name = f"commands/{damaged}.md"
                self.assertIn(RESERVED_MARK, templates[name], "the mark to remove is not there")
                templates[name] = templates[name].replace(RESERVED_MARK, "")
                result, out = self.invented_workshop(templates)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                commands = {
                    command: (out / ".claude" / "commands" / f"{command}.md").read_text(encoding="utf-8")
                    for command in SIX_COMMANDS
                }
                with self.assertRaises(AssertionError) as raised:
                    check_reserved_commands(commands, self.ENTRIES)
                for command in SIX_COMMANDS:
                    self.assertEqual(f"{command}: " in str(raised.exception), command == damaged, str(raised.exception))

    def test_the_general_words_of_the_ban_stay_with_and_without_the_setting(self):
        for filled in (False, True):
            if filled:
                self.fill_every_optional_setting()
            for command, text in self.rendered_commands().items():
                for words in GENERAL_WORDS:
                    with self.subTest(setting_filled=filled, command=command, words=words):
                        self.assertIn(words, text)


class NotSetRule(unittest.TestCase):
    def test_the_sentence_on_not_set_is_the_same_in_the_common_block_and_the_seven_commands(self):
        templates = template_texts()
        names = ["docs/agents/common-block.md", *(f"commands/{command}.md" for command in SEVEN_COMMANDS)]
        for name in names:
            with self.subTest(file=name):
                self.assertEqual(templates[name].count(NOT_SET_SENTENCE), 1)
        missing_key_lines = {
            line
            for command in SEVEN_COMMANDS
            for line in templates[f"commands/{command}.md"].splitlines()
            if NOT_SET_SENTENCE in line
        }
        self.assertEqual(len(missing_key_lines), 1, "the seven commands carry one and the same line")
        [line] = missing_key_lines
        self.assertTrue(line.startswith("If the key `process.rules` or its file"), line)

    def test_the_queue_commands_name_their_settings_before_the_first_step(self):
        templates = template_texts()
        for command in QUEUE_COMMANDS:
            with self.subTest(command=command):
                text = templates[f"commands/{command}.md"]
                lines = text.splitlines()
                queue = [rank for rank, line in enumerate(lines) if line.startswith("Queue settings:")]
                self.assertEqual(len(queue), 1, "one line of queue settings")
                line = lines[queue[0]]
                expected = ["tracker", "queue_reader", "queue_settings"]
                if command in ("start", "batch"):
                    expected.append("worktree")
                self.assertEqual(sorted(re.findall(r"`\{\{tools\.([a-z_]+)\}\}`", line)), sorted(expected))
                self.assertTrue(line.endswith(QUEUE_STOP), line)
                [sentence] = [rank for rank, line in enumerate(lines) if NOT_SET_SENTENCE in line]
                first_step = next(rank for rank, line in enumerate(lines) if re.match(r"(## 1\.|1\. )", line))
                self.assertLess(sentence, queue[0])
                self.assertLess(queue[0], first_step)


class Refusals(OptionalCase):
    def assert_refused(self, settings, named, files=()):
        """Code 78, the faulty setting named, nothing written."""
        self.settings = copy.deepcopy(base.SETTINGS)
        for section, keys in settings.items():
            self.settings.setdefault(section, {}).update(keys)
        for name in files:
            self.write(self.project / name, "invented\n")
        self.write_settings()
        before = base.snapshot(self.project)
        out = Path(tempfile.mkdtemp(dir=self.tmp)) / "rendered"
        result = self.run_tool("--into", str(out))
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 78, output)
        self.assertIn(named, output)
        self.assertFalse(out.exists())
        self.assertEqual(base.snapshot(self.project), before)

    def test_a_wrong_optional_setting_is_refused_and_nothing_is_written(self):
        outside = self.tmp / "elsewhere" / "zz_outside.py"
        self.write(outside, "outside\n")
        self.write(self.project / "ops" / "zz_real.py", "real\n")
        (self.project / "ops" / "zz_link.py").symlink_to(self.project / "ops" / "zz_real.py")
        (self.project / "away").symlink_to(outside.parent)
        cases = [
            ("unknown key in tools", {"tools": {"trakcer": "ops/zz_real.py"}}, "trakcer", ()),
            ("unknown key in limits", {"limits": {"reserved_command": ["zz.py"]}}, "reserved_command", ()),
            ("script missing", {"tools": {"tracker": "ops/zz_absent.py"}}, "tools.tracker", ()),
            ("script is a link", {"tools": {"tracker": "ops/zz_link.py"}}, "tools.tracker", ()),
            ("script outside", {"tools": {"tracker": "away/zz_outside.py"}}, "tools.tracker", ()),
            ("script of another kind", {"tools": {"tracker": "ops/zz_notes.txt"}}, "tools.tracker", ("ops/zz_notes.txt",)),
            (
                "script also reserved",
                {"tools": {"suites": "ops/zz_suites.sh"}, "limits": {"reserved_commands": ["zz_suites.sh full"]}},
                "tools.suites",
                ("ops/zz_suites.sh",),
            ),
            ("space", {"tools": {"suites": "ops/zz suites.sh"}}, "tools.suites", ("ops/zz suites.sh",)),
            ("parenthesis", {"tools": {"suites": "ops/zz).sh"}}, "tools.suites", ("ops/zz).sh",)),
            ("star", {"tools": {"suites": "ops/zz*.sh"}}, "tools.suites", ("ops/zz*.sh",)),
            ("through .claude", {"tools": {"worktree": ".claude/zz.sh"}}, "tools.worktree", (".claude/zz.sh",)),
            ("through .git", {"tools": {"worktree": ".git/zz.sh"}}, "tools.worktree", (".git/zz.sh",)),
            ("program with a folder", {"tools": {"push_envelope": "ops/zz_push.sh"}}, "tools.push_envelope", ()),
            ("reserved command with a shell mark", {"limits": {"reserved_commands": ["zz.py; rm"]}}, "limits.reserved_commands", ()),
            ("reserved command with two spaces", {"limits": {"reserved_commands": ["zz.py  run"]}}, "limits.reserved_commands", ()),
            ("number for a script", {"tools": {"tracker": 3}}, "tools.tracker", ()),
            ("text for the list", {"limits": {"reserved_commands": "zz.py"}}, "limits.reserved_commands", ()),
            ("number in the list", {"limits": {"reserved_commands": [3]}}, "limits.reserved_commands", ()),
        ]
        for case, settings, named, files in cases:
            with self.subTest(case=case):
                self.assert_refused(settings, named, files)


class Rights(OptionalCase):
    def test_only_five_tool_settings_are_admitted_in_the_granted_tools(self):
        self.fill_every_optional_setting()
        for key in RIGHTS_SETTINGS:
            with self.subTest(admitted=key):
                result, out = self.invented_workshop({"commands/x.md": f"allowed-tools: Bash(bash {{{{tools.{key}}}}}:*)\n"})
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(
                    (out / ".claude" / "commands" / "x.md").read_text(encoding="utf-8"),
                    f"allowed-tools: Bash(bash {base.OPTIONAL['tools'][key]}:*)\n",
                )
        refused = [("allowed-tools:", section, key) for section, key in base.OPTIONAL_NAMES if key not in RIGHTS_SETTINGS]
        refused += [("tools:", "tools", key) for key in RIGHTS_SETTINGS]
        for head, section, key in refused:
            with self.subTest(head=head, refused=f"{section}.{key}"):
                result, out = self.invented_workshop({"commands/x.md": f"{head} Read, Bash({{{{{section}.{key}}}}}:*)\n"})
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, 78, output)
                self.assertIn("only folders.local is admitted", output)
                self.assertNotIn("unknown mark", output)
                self.assertFalse(out.exists())

    def test_the_grant_of_an_unset_tool_names_it_and_the_other_grants_do_not_move(self):
        texts = self.rendered()
        named = set()
        for name, template in template_texts().items():
            for line, made in zip(template.splitlines(), texts[name].splitlines()):
                if line.startswith("allowed-tools:"):
                    with self.subTest(file=name):
                        self.assertEqual(made, base.filled(line, self.settings))
                        named |= set(NOT_SET.findall(made))
        self.assertEqual(sorted(named), sorted(RIGHTS_SETTINGS))


class Unset(OptionalCase):
    def unset(self, code=0):
        before = base.snapshot(self.tmp)
        result = self.run_tool("--unset")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual(base.snapshot(self.tmp), before, "--unset wrote")
        return result

    def assert_one_line_each(self, output, names):
        lines = output.splitlines()
        self.assertEqual(len(lines), len(names), output)
        for section, key in names:
            found = [line for line in lines if re.search(rf"\b{section}\.{key}\b", line)]
            self.assertEqual(len(found), 1, f"{section}.{key}: {output}")

    def test_unset_lists_each_optional_setting_left_out_and_only_those(self):
        with self.subTest(case="none filled"):
            self.assert_one_line_each(self.unset().stdout, base.OPTIONAL_NAMES)
        self.fill_every_optional_setting()
        with self.subTest(case="all filled"):
            result = self.unset()
            self.assertEqual(result.stdout + result.stderr, "")
        with self.subTest(case="one key absent and the list empty"):
            del self.settings["tools"]["doctor"]
            self.settings["limits"]["reserved_commands"] = []
            self.write_settings()
            self.assert_one_line_each(self.unset().stdout, (("tools", "doctor"), base.LIST_SETTING))
        with self.subTest(case="into and check print nothing"):
            self.out = self.tmp / "installed"
            result = self.run_tool("--into", str(self.out))
            self.assertEqual((result.returncode, result.stdout + result.stderr), (0, ""))
            shutil.copytree(self.out, self.project, dirs_exist_ok=True)
            result = self.run_tool("--check")
            self.assertEqual((result.returncode, result.stdout + result.stderr), (0, ""))
        with self.subTest(case="a fault"):
            self.settings["tools"]["tracker"] = "tools/zz_absent.py"
            self.write_settings()
            self.assertIn("tools.tracker", self.unset(78).stderr)


if __name__ == "__main__":
    unittest.main()
