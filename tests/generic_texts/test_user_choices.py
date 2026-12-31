"""The user's rhythm and language are settings with defaults, cited where a text depends on them (R-1188).

    python3 -I -B -m unittest discover -s tests/generic_texts -q
"""
import re
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
COMMANDS = ("audit", "batch", "close", "implement", "next", "pilot", "start")
KEYS = ("user.language", "rhythm.slot_end", "rhythm.last_push", "rhythm.quiet_hours", "rhythm.heavy_computations")


def read(name):
    return (WORKSHOP / name).read_text(encoding="utf-8")


class Case(unittest.TestCase):
    def only_line(self, name, start):
        lines = [line for line in read(name).splitlines() if line.startswith(start)]
        self.assertTrue(lines, f"{name}: no line starts with {start!r}")
        return lines[0]

    def rule(self, number):
        """The row of this rule: the first one, in the rules in force."""
        return self.only_line("docs/process/rules.md", f"| {number} |")

    def assert_words(self, text, *words):
        missing = [word for word in words if word.lower() not in text.lower()]
        self.assertFalse(missing, f"missing {missing} in: {text[:300]}")

    def sentences_with(self, text, key):
        found = [part for part in re.split(r"<br>|(?<=[.;]) ", text) if key in part]
        self.assertTrue(found, f"{key} is not cited")
        return " ".join(found)


class Rhythm(Case):
    def test_w32_cites_the_end_of_the_slot_and_counts_two_subjects_per_day(self):
        self.assert_words(self.rule("W32"), "`rhythm.slot_end`", "two", "per day")

    def test_c1_cites_the_last_push_hour(self):
        self.assert_words(self.rule("C1"), "`rhythm.last_push`")

    def test_c1_allows_one_heavy_computation_unless_set(self):
        sentences = self.sentences_with(self.rule("C1"), "`rhythm.heavy_computations`")
        self.assertRegex(sentences, r"\b(?:1|one|One)\b")

    def test_c1_keeps_the_pass_alone_and_lets_a_lock_of_the_project_prevail(self):
        self.assert_words(self.rule("C1"), "Neither run nor push during a pass")
        self.assertRegex(self.rule("C1"), r"\block\b")

    def test_janus_and_run_7_follow_the_number_of_heavy_computations(self):
        self.assert_words(read("agents/janus.md"), "`rhythm.heavy_computations`")
        self.assert_words(self.only_line("skills/morning-report/SKILL.md", "| RUN-7 |"), "`rhythm.heavy_computations`")

    def test_auth_4_is_not_measured_without_quiet_hours(self):
        row = self.only_line("skills/morning-report/SKILL.md", "| AUTH-4 |")
        self.assert_words(row, "`rhythm.quiet_hours`", "not measured")

    def test_the_daily_reading_of_argus_goes_with_the_complete_pass_without_an_hour(self):
        line = self.only_line("agents/argus.md", "- Daily reading:")
        self.assert_words(line, "complete pass")
        self.assertNotRegex(line, r"\bhour\b")


class Language(Case):
    def test_each_command_cites_the_language_setting(self):
        for command in COMMANDS:
            with self.subTest(command=command):
                self.assert_words(read(f"commands/{command}.md"), "`user.language`")

    def test_the_report_has_the_english_labels_and_the_fr_labels(self):
        skill = read("skills/morning-report/SKILL.md")
        self.assert_words(skill, "`user.language`")
        for label in ("What waits for the author", "Failures", "Measures out of threshold", "The rest", "Nothing to report.",
                      "Ce qui attend l'auteur", "Échecs", "Mesures hors seuil", "Le reste", "Rien à signaler."):
            with self.subTest(label=label):
                self.assertIn(label, skill)

    def test_the_report_is_not_written_in_one_language_whatever_the_setting(self):
        self.assertNotIn("the report is written in French", read("skills/morning-report/SKILL.md"))


class OneUserAmongOthers(Case):
    CHOICES = ("name", "hour", "model", "language", "path")

    def test_w28_covers_the_choices_of_a_user(self):
        self.assert_words(self.rule("W28"), "user", "setting", "default", "delivered file", *self.CHOICES)

    def test_athena_and_the_critic_skill_check_it(self):
        lines = {
            "agents/athena.md": self.only_line("agents/athena.md", "- Blocking:"),
            "skills/spec-critique/SKILL.md": self.only_line(
                "skills/spec-critique/SKILL.md", "- A requirement that assumes one organisation"),
        }
        for name, line in lines.items():
            with self.subTest(file=name):
                self.assert_words(line, "W28", "user's", "setting with a default", *self.CHOICES)


class ProtectionsKeepTheirReach(Case):
    def test_t1_keeps_real_data_on_the_machine_of_the_user(self):
        self.assert_words(self.rule("T1"), "no real data outside the user's machine")

    def test_a0_and_a3_keep_every_secret_of_the_secret_store_with_the_author(self):
        for number in ("A0", "A3"):
            with self.subTest(rule=number):
                self.assert_words(self.rule(number), "secret", "system's secret store")
        self.assert_words(self.rule("A3"), "system's secret store and every secret, wherever it is")


class ReportRows(Case):
    def test_a_computed_row_the_summary_does_not_print_is_listed_as_not_measured(self):
        lines = [line for line in read("skills/morning-report/SKILL.md").splitlines() if "does not print" in line]
        self.assertEqual(len(lines), 1, "one rule for a computed row that the summary does not print")
        self.assert_words(lines[0], "computed", "not measured", "never dropped", "not a failure")


class Adoption(Case):
    def notes(self):
        version = read("docs/versions.md").split("## Version 2.1.0", 1)[1].split("\n## Version ", 1)[0]
        return version.split("What to know when changing version:", 1)[1]

    def test_the_notes_of_2_1_0_name_the_settings_their_defaults_and_fr(self):
        notes = self.notes()
        for key in KEYS:
            with self.subTest(key=key):
                self.assert_words(notes, f"`{key}`")
        self.assert_words(notes, "`fr`")
        self.assertRegex(notes, r"\bnone\b")
        self.assertRegex(notes, r"(?<![\d.])1(?![\d.])")

    def test_the_guide_names_the_settings(self):
        guide = read("docs/setup.md")
        for key in KEYS:
            with self.subTest(key=key):
                self.assert_words(guide, f"`{key}`")


if __name__ == "__main__":
    unittest.main()
