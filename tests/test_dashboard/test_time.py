"""Runs again on the same code are counted; the slowest suites and files are shown."""
import unittest

from dashboard_case import AGAIN, SLOW, DashboardCase


class RunsAgainOnTheSameCodeAreCounted(DashboardCase):
    def test_after_a_green_and_after_a_red(self):
        for _ in range(3):
            self.run_of("unit", commit="A")
        self.red("web", 120, commit="A")
        self.run_of("web", seconds=90, commit="A")
        section = self.page().sections[AGAIN]
        self.assertEqual(section.answer, "Run again on the same code: 3 suite runs, 3.5 minutes, of which 2.0 after a green")
        self.assertEqual(section.columns(), ["Suite", "Runs again", "Minutes after a green", "Minutes after a red"])
        self.assertEqual(section.rows(), [["unit", "2", "2.0", "0.0"], ["web", "1", "0.0", "1.5"]])

    def test_other_or_unknown_code_is_not_a_run_again(self):
        self.run_of("unit", commit="A")
        self.run_of("unit", commit="A", changes="abc123")
        self.run_of("unit", commit="B")
        self.run_of("unit", commit="B", changes=None)
        self.run_of("unit", commit="B", changes=None)
        section = self.page().sections[AGAIN]
        self.assertEqual((section.answer, section.tables), ("No suite ran again on the same code", []))

    def test_a_first_run_before_the_period_still_counts(self):
        self.run_of("unit", days=15, commit="A")
        self.run_of("unit", commit="A")
        self.assertEqual(self.page().sections[AGAIN].rows(), [["unit", "1", "1.0", "0.0"]])


class TheSlowestSuitesAndFilesAreShown(DashboardCase):
    def test_suites_then_files_with_the_measured_share(self):
        for _ in range(4):
            self.run_of("unit", seconds=600, files=[("test_a.py", 300), ("test_b.py", 60)])
        for _ in range(2):
            self.run_of("web", seconds=300)
        section = self.page().sections[SLOW]
        self.assertEqual(section.answer,
                         "Time of all suites: 50.0 minutes, of which 40.0 in suites measured per file (80 %)")
        self.assertEqual(section.columns(0), ["Suite", "Runs", "Total minutes", "Median seconds"])
        self.assertEqual(section.rows(0), [["unit", "4", "40.0", "600"], ["web", "2", "10.0", "300"]])
        self.assertEqual(section.columns(1), ["File", "Suite", "Runs", "Total minutes", "Median seconds"])
        self.assertEqual(section.rows(1), [["test_a.py", "unit", "4", "20.0", "300"],
                                           ["test_b.py", "unit", "4", "4.0", "60"]])

    def test_equal_times_go_by_name(self):
        self.run_of("zeta")
        self.run_of("alpha")
        self.assertEqual([row[0] for row in self.page().sections[SLOW].rows()], ["alpha", "zeta"])

    def not_measured(self):
        self.run_of("unit", seconds=600)
        section = self.page().sections[SLOW]
        self.assertIn("No test file measured", " ".join(section.paragraphs))
        self.assertEqual(len(section.tables), 1)
        self.assertEqual(section.rows(), [["unit", "1", "10.0", "600"]])

    def test_no_file_time_in_the_runs(self):
        self.not_measured()

    def test_a_record_without_the_table_of_file_times(self):
        self.files_table = False
        self.not_measured()


if __name__ == "__main__":
    unittest.main()
