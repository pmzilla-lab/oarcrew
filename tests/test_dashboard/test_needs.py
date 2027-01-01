"""Reds are tied to a need, those of main apart."""
import unittest

from dashboard_case import NEEDS, DashboardCase

COLUMNS = ["Candidate need", "New", "Minutes of the new", "Already on main", "Not the code", "Unknown"]


class RedsAreTiedToANeed(DashboardCase):
    def main_run(self, result="green", days=3, **more):
        if result == "red":
            self.red(days=days, **more)
        else:
            self.run_of("a", days=days, **more)

    def need_red(self, **more):
        self.red(**{"branch": "feature-a", "ticket": "T-12", **more})

    def lines(self, *args):
        section = self.page(*args).sections[NEEDS]
        self.assertEqual(section.columns(), COLUMNS)
        return {row[0]: row[1:] for row in section.rows()}

    def test_a_red_on_a_suite_green_on_main_is_new(self):
        self.main_run()
        self.need_red()
        self.assertEqual(self.lines(), {"T-12": ["1", "10.0", "0", "0", "0"]})

    def test_the_need_is_a_candidate_and_never_a_culprit(self):
        self.main_run()
        self.need_red()
        page = self.page()
        self.assertIn("Which needs are candidates?", page.headings)
        self.assertEqual(page.sections[NEEDS].columns()[0], "Candidate need")
        self.assertIn("A candidate is a need whose run was red. It is not a proven cause.", page.sections[NEEDS].paragraphs[1:])
        for word in ("culprit", "brought"):
            self.assertNotIn(word, page.source.lower())

    def test_the_same_failed_test_on_main_is_already_on_main(self):
        self.main_run("red", failed=["t.Case.x"])
        self.need_red(failed=["t.Case.x"])
        self.assertEqual(self.lines(), {"T-12": ["0", "0.0", "1", "0", "0"]})

    def test_one_more_failed_test_than_main_is_new(self):
        self.main_run("red", failed=["t.Case.x"])
        self.need_red(failed=["t.Case.x", "t.Case.y"])
        self.assertEqual(self.lines()["T-12"], ["1", "10.0", "0", "0", "0"])

    def test_a_repair_on_main_in_between_makes_the_red_new(self):
        self.main_run("red", days=3, failed=["t.Case.x"])
        self.main_run(days=2)
        self.need_red(failed=["t.Case.x"])
        self.assertEqual(self.lines()["T-12"][0], "1")

    def test_a_time_limit_on_both_sides_is_already_on_main(self):
        self.main_run("red", cause="timeout")
        self.need_red(cause="timeout")
        self.assertEqual(self.lines()["T-12"], ["0", "0.0", "1", "0", "0"])

    UNPLACED = ["0", "0.0", "0", "0", "1"]

    def test_a_suite_never_run_on_main_cannot_be_placed(self):
        self.need_red()
        self.assertEqual(self.lines()["T-12"], self.UNPLACED)

    def test_a_run_on_main_with_uncommitted_changes_is_no_reference(self):
        self.main_run(changes="abc123")
        self.need_red()
        self.assertEqual(self.lines()["T-12"], self.UNPLACED)

    def test_a_red_on_main_without_a_known_failed_test_cannot_be_compared(self):
        self.main_run("red")
        self.need_red(failed=["t.Case.x"])
        self.assertEqual(self.lines()["T-12"], self.UNPLACED)

    def test_a_run_on_main_started_after_the_red_is_no_reference(self):
        self.need_red(days=2)
        self.main_run(days=1)
        self.assertEqual(self.lines()["T-12"], self.UNPLACED)

    def test_a_reference_older_than_the_periods_still_counts(self):
        self.main_run(days=60)
        self.need_red()
        self.assertEqual(self.lines()["T-12"][0], "1")

    def test_causes_outside_the_code_make_no_new_red(self):
        self.main_run()
        for cause in ("second_attempt", "machine", "interrupted"):
            self.need_red(cause=cause)
        self.assertEqual(self.lines()["T-12"], ["0", "0.0", "0", "3", "0"])

    def test_the_branch_then_unknown_name_the_need_and_main_is_counted_apart(self):
        self.main_run()
        self.red(branch="feature-b")
        self.red(branch=None)
        self.red(branch="main")
        page = self.page()
        section = page.sections[NEEDS]
        self.assertEqual({row[0]: row[1] for row in section.rows()}, {"feature-b": "1", "unknown": "1"})
        self.assertEqual(section.answer, "New reds: 2, 20.0 minutes. Reds on main itself: 1, 10.0 minutes")

    def test_the_main_branch_has_the_name_given(self):
        self.run_of("a", days=3, branch="trunk")
        self.need_red()
        self.assertEqual(self.lines("--main", "trunk")["T-12"], ["1", "10.0", "0", "0", "0"])
        self.assertEqual(self.lines()["T-12"], self.UNPLACED)


if __name__ == "__main__":
    unittest.main()
