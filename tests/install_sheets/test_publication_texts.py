"""The texts agree on who pushes, and the guide holds what a laying and the key need.

    python3 -I -m unittest discover -s tests/install_sheets -q
"""
import re
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
ORCHESTRATION = ("In a project that lays this model, a push is the author's own gesture unless a push envelope is declared "
                 "(`tools.push_envelope`). The workshop repository alone also publishes through the publication command (rule B1).")
A0 = "publication and tag, except those of a version of the workshop repository made by the publication command of B1"
A6 = ("The frozen copies and the settings of the machine stay with the author: one grouped gesture per version at most, run dry "
      "before it is handed over, counted apart in the report.")
B1 = ("and the frozen publication command of the workshop repository, which pushes a version to `main`, creates its tag and its "
      "release page on that exact commit, then moves the local `main` of that repository forward, fast-forward only")


def text(name):
    return (WORKSHOP / name).read_text(encoding="utf-8")


def rules(number):
    rows = [line for line in text("docs/process/rules.md").splitlines() if line.startswith(f"| {number} |")]
    return " ".join(rows)


class WhoPushes(unittest.TestCase):
    def test_rule_b1_names_the_publication_command(self):
        self.assertIn(B1, rules("B1"))

    def test_rule_a0_keeps_publication_and_tag_only_with_its_exception(self):
        found = rules("A0")
        self.assertIn(A0, found)
        self.assertEqual(found.count("publication and tag"), found.count(A0))

    def test_rule_a6_keeps_frozen_copies_and_settings_with_the_author(self):
        self.assertIn(A6, rules("A6"))

    def test_rule_c1_excepts_the_command_of_b1(self):
        self.assertIn("publication outside the command of B1", rules("C1"))

    def test_orchestration_first_paragraph(self):
        self.assertEqual(text("docs/process/orchestration.md").split("\n\n")[1], ORCHESTRATION)

    def test_no_text_still_says_that_no_session_pushes_without_the_exception(self):
        for name in ("docs/process/orchestration.md", "docs/setup.md", "README.md", "agents/janus.md"):
            for line in text(name).splitlines():
                if re.search(r"no session pushes", line, re.IGNORECASE):
                    with self.subTest(file=name, line=line):
                        self.assertRegex(line, r"B1|publication command")

    def test_changed_rules_name_no_hour(self):
        for sentence in (A0, A6, B1):
            found = [row for row in text("docs/process/rules.md").splitlines() if sentence in row]
            self.assertTrue(found, sentence)
            self.assertNotRegex(sentence, r"\d{1,2}:\d{2}")
            for row in found:
                self.assertNotRegex(row, r"\d{1,2}:\d{2}")


class Guide(unittest.TestCase):
    def test_one_command_withdraws_the_key(self):
        lines = [line.strip().strip("`") for line in text("docs/setup.md").splitlines() if "gh repo deploy-key delete" in line]
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], r"^gh repo deploy-key delete .*(--repo|-R) ")

    def test_the_guide_has_no_second_push_form(self):
        # Any "--second" is banned except the whole flag "--seconds", the duration option of the test-run record.
        self.assertNotRegex(text("docs/setup.md"), r"--second(?!s(?![\w-]))")
        self.assertNotIn("--release-published", text("docs/setup.md"))

    def test_the_guide_says_how_a_laying_is_separated_and_what_is_handed_over(self):
        found = text("docs/setup.md")
        for expected in ("tools.route_check", "step file", "author_measures.py record", "grouped gesture", "launches.tsv"):
            with self.subTest(expected=expected):
                self.assertIn(expected, found)

    def test_the_sheet_of_janus_cites_the_route_command_setting(self):
        self.assertIn("{{tools.route_check}}", text("agents/janus.md"))

    def test_the_report_row_reads_the_launches(self):
        row = next(line for line in text("skills/morning-report/SKILL.md").splitlines() if line.startswith("| AUTH-1 |"))
        self.assertIn("`launches`", row)


if __name__ == "__main__":
    unittest.main()
