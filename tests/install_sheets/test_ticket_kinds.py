"""Ticket 432: one definition of a bug and of an improvement, the label type:bug and the release rule, read in the
delivered skill that sorts the tickets.

One test per point of the ticket; the name of the test says the point.

    python3 -I -B -m unittest discover -s tests/install_sheets -p test_ticket_kinds.py
"""
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
SKILL = WORKSHOP / "skills" / "ticket-triage" / "SKILL.md"
HEADING = "\n## Bugs and improvements\n"


class TicketKinds(unittest.TestCase):
    """The delivered triage skill tells bugs from improvements."""

    def section(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertEqual(text.count(HEADING), 1, "the section 'Bugs and improvements' is missing")
        return text.split(HEADING, 1)[1].split("\n## ", 1)[0]

    def holds(self, *sentences):
        section = self.section()
        for sentence in sentences:
            with self.subTest(sentence):
                self.assertIn(sentence, section)

    def test_one_definition_of_each_kind_and_doubt_is_an_improvement(self):
        self.holds("A bug: something the spec or the documentation promises does not work.",
                   "An improvement: it works as intended and we want better.",
                   "In doubt: improvement.")

    def test_a_wrong_figure_or_verdict_is_a_bug_of_a_patch_release(self):
        self.holds("In a product, a wrong figure or verdict is a bug that goes into a patch release, even if nothing crashes.")

    def test_the_label_type_bug_replaces_the_title_prefix(self):
        self.holds("A bug carries the label `type:bug`, beside `type:idea` and `type:feature`, with the same label and "
                   "definition for the workshop and the product.",
                   'The label replaces the title prefix "Bug: ".')

    def test_only_a_blocking_security_or_real_data_bug_takes_a_patch_release(self):
        self.holds("A bug that prevents working, or touches security or real data, goes into a patch release; other bugs "
                   "and improvements wait for the next release.")

    def test_closed_tickets_are_not_typed_and_a_mixed_ticket_stays_whole(self):
        self.holds("New and open tickets are typed, not closed ones.",
                   "A ticket that mixes both kinds is split only if one of its bugs must leave before the rest.")


if __name__ == "__main__":
    unittest.main()
