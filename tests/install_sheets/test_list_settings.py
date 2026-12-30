"""The nine settings of a project that stand for its own names: each ban or rule that cites one stays whole without it.

    python3 -I -m unittest discover -s tests/install_sheets -q
"""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_install_sheets as base  # noqa: E402
import test_optional_settings as optional  # noqa: E402

RESERVED = 'Also reserved: any calculation with the database as source (`--source db`)'
CLOSED = ('- Read the content folders and closed paths of the project ({}; `CLAUDE.md`, "Closed and readable paths"), '
          "the database backups or the journal")
QUEUE_RESERVED = "the reserved actions of the project ({})"

# (setting, template, how the line starts, what the line holds once rendered; {} is what the mark becomes).
CASES = [
    *(("limits.reserved_actions", f"commands/{name}.md", "- Launch anything reserved to the user:", QUEUE_RESERVED)
      for name in ("batch", "next", "start")),
    ("limits.reserved_actions", "commands/implement.md", "- The reserved actions", "The reserved actions of the project ({});"),
    *(("limits.closed_paths", f"commands/{name}.md", "- Read ", CLOSED) for name in ("batch", "close", "implement", "start")),
    ("limits.closed_paths", "commands/pilot.md", "- Read ",
     '- Read the content folders or closed paths of the project ({}; `CLAUDE.md`, "Closed and readable paths").'),
    ("limits.closed_paths", "commands/audit.md", "- Same reading bans as always:",
     "you read neither the content folders and closed paths of the project ({}), nor the journal"),
    ("limits.closed_paths", "agents/ada.md", "- Reading ",
     "- Reading the journal, the closed paths of the project ({}) or any agent memory folder."),
    ("limits.audit_closed_paths", "commands/audit.md", "- Same reading bans as always:",
     "nor the folders closed to an audit ({}; only exception, "),
    ("limits.audit_readable_files", "commands/audit.md", "- Same reading bans as always:",
     "only exception, {}), nor the backups, the exports or the books."),
    ("limits.structure_only_files", "agents/ada.md", "- Describe ",
     "- Describe the files that hold the project's own values ({}) by structure, never by value."),
    ("limits.protective_suites", "agents/janus.md", "- Before each push,",
     "the protective suites of the project ({}) run at every push "
     "(none named: this control counts as NOT PASSED, with no push)"),
    ("limits.masking_threshold", "agents/penelope.md", "description: ",
     "masking cases under the masking threshold, at least 5 ({}), the demo-page e2e"),
    ("limits.masking_threshold", "agents/penelope.md", "- For every new displayed datum,",
     'a masking case under the masking threshold, at least 5 ({}) ("masqué", never an estimate).'),
    ("documents.demo_journey", "agents/penelope.md", "- For a product feature:",
     "its step to the demo journey ({}); a feature whose spec says"),
    ("documents.readme_sections", "agents/calliope.md", "- README:",
     "Sections: those of the product's README ({})."),
]
NEW_SETTINGS = sorted({case[0] for case in CASES})


class BansWithoutTheirSetting(optional.OptionalCase):
    def assert_cases(self, value_of):
        texts = self.rendered()
        for setting, name, start, wanted in CASES:
            section, key = setting.split(".")
            with self.subTest(setting=setting, file=name, line=start):
                found = [line for line in texts[name].splitlines() if wanted.format(value_of(section, key)) in line]
                self.assertEqual(len(found), 1, f"{name}: {wanted}")
                self.assertTrue(found[0].startswith(start), found[0])

    def test_the_nine_settings_are_the_ones_tried_here(self):
        self.assertEqual(len(NEW_SETTINGS), 9)
        self.assertEqual(
            NEW_SETTINGS,
            sorted(f"{section}.{key}" for section, key in base.LIST_SETTINGS if (section, key) != base.LIST_SETTING),
        )

    def test_with_the_settings_left_out_each_line_keeps_its_ban_and_names_the_setting(self):
        self.assert_cases(base.none_named)

    def test_with_the_settings_empty_each_line_keeps_its_ban_and_names_the_setting(self):
        for setting in NEW_SETTINGS:
            section, key = setting.split(".")
            self.settings.setdefault(section, {})[key] = []
        self.write_settings()
        self.assert_cases(base.none_named)

    def test_with_the_settings_filled_each_line_names_every_entry(self):
        self.fill_every_optional_setting()
        self.assert_cases(lambda section, key: ", ".join(f"`{item}`" for item in base.OPTIONAL[section][key]))

    def test_the_other_reservations_stay_beside_the_reserved_actions(self):
        texts = self.rendered()
        for name in ("batch", "next", "start"):
            with self.subTest(command=name):
                [line] = [l for l in texts[f"commands/{name}.md"].splitlines() if l.startswith("- Launch anything reserved")]
                self.assertIn(RESERVED, line)
                self.assertIn("any database client (`psql`, `docker exec`)", line)


class FormOfTheSettings(optional.OptionalCase):
    def refused(self, section, key, value):
        """Code 78 for the form of the value, not because the setting is unknown; nothing is written."""
        self.settings = copy.deepcopy(base.SETTINGS)
        self.settings.setdefault(section, {})[key] = value
        self.write_settings()
        before = base.snapshot(self.project)
        out = self.tmp / "refused"
        result = self.run_tool("--into", str(out))
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 78, output)
        self.assertIn(f"{section}.{key}", output)
        self.assertNotIn("unknown setting", output)
        self.assertFalse(out.exists())
        self.assertEqual(base.snapshot(self.project), before)

    def test_a_list_setting_that_is_not_a_list_of_plain_entries_is_refused(self):
        for setting in NEW_SETTINGS:
            section, key = setting.split(".")
            for case, value in (("text", "5"), ("number", [5]), ("star", ["zz*"]), ("shell mark", ["zz; rm"]),
                                ("backtick", ["zz`x`"])):
                with self.subTest(setting=setting, case=case):
                    self.refused(section, key, value)

    def test_a_masking_threshold_that_is_not_one_integer_of_5_or_more_is_refused(self):
        for value in (["4"], ["1"], ["0"], ["-7"], ["5.5"], ["five"], ["5", "7"], ["4", "7"], ["7 8"]):
            with self.subTest(value=value):
                self.refused("limits", "masking_threshold", value)

    def test_a_masking_threshold_of_5_or_more_is_written_in_the_sheet(self):
        for value in ("5", "12", "100"):
            with self.subTest(value=value):
                self.settings["limits"] = {"masking_threshold": [value]}
                self.write_settings()
                self.assertIn(f"at least 5 (`{value}`)", self.rendered()["agents/penelope.md"])


if __name__ == "__main__":
    unittest.main()
