"""Reds are compared with the period before; causes are those of the record."""
import re
import subprocess
import sys
import unittest

from dashboard_case import CAUSES, EARLIER, REDS, TOOLS, DashboardCase, test_runs


class RedsAreComparedWithThePeriodBefore(DashboardCase):
    def runs(self, reds, greens, days=1):
        for _ in range(reds):
            self.red(days=days)
        for _ in range(greens):
            self.run_of(days=days)

    def test_fewer_reds_than_before_reads_better_with_the_lost_minutes(self):
        self.old_run()
        self.red("a", 600)
        for _ in range(7):
            self.run_of("a")
        self.red("b", 480)
        self.red("c", 120)
        for _ in range(10):
            self.run_of("d")
        for _ in range(6):
            self.red("a", 300, days=EARLIER)
        for _ in range(14):
            self.run_of("d", days=EARLIER)
        section = self.page().sections[REDS]
        self.assertIn("Red suite runs: 3 of 20 (15 %), before 6 of 20 (30 %): better", section.paragraphs)
        self.assertIn("Lost minutes: 20.0, before 30.0", " ".join(section.paragraphs))
        self.assertEqual(section.columns(), ["Suite", "Red runs", "Runs", "Lost minutes", "Before"])
        self.assertEqual(section.rows()[0], ["a", "1", "8", "10.0", "30.0"])

    def test_more_reds_than_before_reads_worse(self):
        self.old_run()
        self.runs(3, 17)
        self.runs(2, 18, EARLIER)
        self.assertTrue(self.page().sections[REDS].answer.endswith("worse"))

    def test_equal_shares_read_same(self):
        self.old_run()
        self.runs(3, 17)
        self.runs(3, 17, EARLIER)
        self.assertTrue(self.page().sections[REDS].answer.endswith("same"))

    NOT_ENOUGH = "Red suite runs: 3 of 20 (15 %), before: not enough runs to compare"

    def not_compared(self):
        section = self.page().sections[REDS]
        self.assertEqual(section.answer, self.NOT_ENOUGH)
        self.assertEqual({row[4] for row in section.rows()}, {"-"})

    def test_nine_earlier_runs_are_not_enough(self):
        self.old_run()
        self.runs(3, 17)
        self.runs(0, 9, EARLIER)
        self.not_compared()

    def test_ten_earlier_runs_are_compared(self):
        self.old_run()
        self.runs(3, 17)
        self.runs(0, 10, EARLIER)
        self.assertIn("before 0 of 10 (0 %): worse", self.page().sections[REDS].answer)

    def test_a_record_that_does_not_cover_both_periods_is_not_compared(self):
        self.runs(3, 17)
        self.runs(0, 10, EARLIER)
        self.not_compared()

    def test_running_dead_launcher_and_not_proven(self):
        dead = subprocess.Popen([sys.executable, "-I", "-c", ""])
        dead.wait()
        alive = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(60)"])
        self.addCleanup(alive.wait)
        self.addCleanup(alive.kill)
        self.old_run()
        self.run_of()
        self.run_of(result=None, seconds=None, pid=alive.pid, pid_started=test_runs.process_start(alive.pid))
        self.run_of(result=None, seconds=None, pid=dead.pid, pid_started="Mon Jan  1 00:00:00 2001")
        self.run_of(result="not-proven", seconds=None, cause="prerequisite")
        said = " ".join(self.page().sections[REDS].paragraphs)
        self.assertIn("Red suite runs: 1 of 2 (50 %)", said)
        self.assertIn("Lost minutes: 0.0, 1 red run of unknown duration", said)

    def suites(self, long, short):
        self.old_run()
        for number in range(long):
            self.red(f"long-{number:02}", 120)
        for number in range(short):
            self.red(f"short-{number}", 40)
        return self.page().sections[REDS]

    def test_beyond_ten_suites_the_rest_is_one_line(self):
        section = self.suites(10, 3)
        self.assertEqual([row[0] for row in section.rows()[:10]], [f"long-{number:02}" for number in range(10)])
        self.assertFalse([row for row in section.rows() if row[0].startswith("short-")])
        self.assertIn("and 3 more: 2.0 minutes", self.page().text)

    def test_eleven_suites_leave_one_in_the_rest(self):
        self.suites(10, 1)
        self.assertIn("and 1 more: 0.7 minutes", self.page().text)

    def test_ten_suites_leave_no_rest(self):
        section = self.suites(10, 0)
        self.assertEqual(len(section.rows()), 10)
        self.assertIsNone(re.search(r"and \d+ more", self.page().text))

    def test_another_period_is_named_and_leaves_older_reds_out(self):
        self.old_run()
        self.red(days=10)
        self.run_of()
        page = self.page("--days", "7")
        self.assertIn("Last 7 days, compared with the 7 days before", page.text)
        self.assertIn("Red suite runs: 0 of 1", page.sections[REDS].answer)


class CausesAreThoseOfTheRecord(DashboardCase):
    def test_the_unknown_share_comes_first_and_each_cause_has_its_line(self):
        self.old_run()
        self.red("a", 600, "unknown")
        self.red("b", 480, "timeout")
        self.red("c", 120, "second_attempt")
        section = self.page().sections[CAUSES]
        self.assertEqual(section.answer, "Unknown cause: 10.0 of 20.0 lost minutes (50 %)")
        self.assertEqual(section.columns(), ["Cause", "Red runs", "Lost minutes"])
        self.assertEqual(section.rows(), [["unknown", "1", "10.0"], ["time limit reached", "1", "8.0"],
                                          ["passed on a second attempt", "1", "2.0"]])

    def test_each_cause_of_the_record_has_its_words(self):
        shown = {"assertion": "failed test (defect or changed text)", "error": "test in error", "machine": "machine",
                 "interrupted": "interrupted"}
        for place, cause in enumerate(shown):
            self.red(cause, 600 - 60 * place, cause)
        self.assertEqual([row[0] for row in self.page().sections[CAUSES].rows()], list(shown.values()))

    def test_the_figures_are_those_of_the_summary(self):
        dead = subprocess.Popen([sys.executable, "-I", "-c", ""])
        dead.wait()
        self.red("a", 600, "unknown")
        self.red("b", 300, "assertion")
        self.run_of(result=None, seconds=None, pid=dead.pid, pid_started="Mon Jan  1 00:00:00 2001")
        summary = subprocess.run([sys.executable, "-I", "-B", str(TOOLS / "test_runs.py"), "summary", "--records",
                                  str(self.records), "--project", "demo"], capture_output=True, text=True, timeout=30).stdout
        self.assertIn("lost: 15.0 minutes, 3 red suite runs, 1 of unknown duration", summary)
        self.assertIn("unknown cause: 10.0 minutes (67 %)", summary)
        page = self.page()
        said = " ".join(page.sections[REDS].paragraphs)
        self.assertIn("Red suite runs: 3 of 3", said)
        self.assertIn("Lost minutes: 15.0, 1 red run of unknown duration", said)
        self.assertEqual(page.sections[CAUSES].answer, "Unknown cause: 10.0 of 15.0 lost minutes (67 %)")

    def test_no_red_says_so_and_holds_no_table(self):
        self.old_run()
        self.run_of()
        section = self.page().sections[CAUSES]
        self.assertEqual((section.answer, section.tables), ("No red suite run", []))


if __name__ == "__main__":
    unittest.main()
