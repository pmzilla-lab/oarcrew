"""The texts of the scheduled departure (R-1183): the rules, the sheets, the README and the guide give the same six conditions.

    python3 -I -B -m unittest discover -s tests/install_sheets -q
"""
import re
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
SIX = ("mechanical checks green", "audit of Argus without blocker on the exact commit", "empty-folder trial green",
       "announcement made", "delay passed", "no stop")


def read(name):
    """The file on one line, so that a wrapped sentence is still found."""
    return re.sub(r"\s+", " ", (WORKSHOP / name).read_text(encoding="utf-8"))


def row(name, start):
    (line,) = [line for line in (WORKSHOP / name).read_text(encoding="utf-8").splitlines() if line.startswith(start)]
    return line


class RulesAndSheets(unittest.TestCase):
    def test_rule_a0_lists_the_six_conditions(self):
        a0 = row("docs/process/rules.md", "| A0 |")
        for part in ("the scheduled departure", *SIX, "always reported to the author with the reason"):
            self.assertIn(part, a0)

    def test_rule_c19_limits_what_a_session_adds_to_an_announced_release(self):
        rows = [line for line in (WORKSHOP / "docs/process/rules.md").read_text(encoding="utf-8").splitlines()
                if line.startswith("| C19 |")]
        self.assertEqual(len(rows), 1, "rule C19 is missing from the rules")
        for part in ("Once a version is announced or ready, and until it is public",
                     "a session adds to its release only a blocking defect, with the reason written on the ticket",
                     "any other ticket goes to the next release", "The author may add any ticket.",
                     "Every ticket added holds the version."):
            self.assertIn(part, rows[0])

    def test_line_3_of_c1_leaves_the_scheduled_departure_aside(self):
        self.assertIn("the scheduled departure of A0 (c)", row("docs/process/rules.md", "| C1 |"))

    def test_janus_hands_publication_to_the_author_only_without_a_departure(self):
        sheet = read("agents/janus.md")
        self.assertIn("If the project has set the scheduled departure (rule A0 (c)), announce it with `announce`; "
                      "otherwise hand publication to the author.", sheet)
        self.assertIn("record it at once with `stop <tag>`", sheet)
        self.assertIn("You never call `publish` or `depart`.", sheet)
        self.assertEqual(sheet.count("hand publication to the author"), 1)

    def test_argus_audits_before_the_announcement(self):
        self.assertIn("before the announcement of a scheduled departure, then on the exact commit that leaves, "
                      "or before the author's publication gesture", read("agents/argus.md"))

    def test_readme_names_the_exception(self):
        self.assertIn("Objectives, real data and publication stay with the person, who may let a fully proven version leave "
                      "on its own after an announcement.", read("README.md"))

    def test_guide_lists_the_six_conditions_and_the_limits(self):
        guide = read("docs/setup.md")
        for part in (*SIX, "departures.jsonl", "delay_hours", "stop <tag>",
                     "protects against errors, not against a malicious session"):
            self.assertIn(part, guide)


if __name__ == "__main__":
    unittest.main()
