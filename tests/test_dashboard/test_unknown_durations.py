"""A dead launcher's run has no duration: no figure it enters may read as a measured zero."""
import subprocess
import sys
import unittest

from dashboard_case import AGAIN, CAUSES, EARLIER, NEEDS, REDS, SLOW, DashboardCase


class UnknownDurationsAreNeverShownAsZero(DashboardCase):
    def dead_run(self, suite="dead", **more):
        launcher = subprocess.Popen([sys.executable, "-I", "-c", ""])
        launcher.wait()
        self.run_of(suite, result=None, seconds=None, pid=launcher.pid, pid_started="Mon Jan  1 00:00:00 2001", **more)

    def unknown(self, figure, text):
        with self.subTest(figure=figure):
            self.assertIn("unknown", text.lower())

    def row(self, section, name, table=0):
        return dict(zip(section.columns(table), next(row for row in section.rows(table) if row[0] == name)))

    def test_a_suite_whose_only_run_is_a_dead_launcher(self):
        self.old_run()
        self.dead_run()
        sections = self.page().sections
        self.unknown("lost minutes", next(p for p in sections[REDS].paragraphs if p.startswith("Lost minutes")))
        self.unknown("red runs by suite", self.row(sections[REDS], "dead")["Lost minutes"])
        self.unknown("lost minutes of all causes", sections[CAUSES].answer.partition(" of ")[2])
        self.unknown("red runs by cause", self.row(sections[CAUSES], "interrupted")["Lost minutes"])
        self.unknown("minutes of the reds on main", sections[NEEDS].answer.partition("Reds on main itself")[2])
        self.unknown("time of all suites", sections[SLOW].answer)
        self.unknown("time by suite", self.row(sections[SLOW], "dead")["Total minutes"])
        with self.subTest(figure="median seconds"):
            self.assertRegex(self.row(sections[SLOW], "dead")["Median seconds"], r"^(-|.*unknown.*)$")

    def test_a_run_again_that_ended_with_a_dead_launcher(self):
        self.old_run()
        self.run_of("dead", commit="A")
        self.dead_run(commit="A")
        section = self.page().sections[AGAIN]
        minutes, _, after_green = section.answer.partition(" of which ")
        self.unknown("minutes run again", minutes)
        self.unknown("minutes after a green", after_green)
        self.unknown("runs again by suite", self.row(section, "dead")["Minutes after a green"])

    def test_a_dead_launcher_in_the_earlier_period(self):
        self.old_run()
        for _ in range(10):
            self.run_of("unit")
        self.dead_run(days=EARLIER)
        for _ in range(9):
            self.run_of("unit", days=EARLIER)
        section = self.page().sections[REDS]
        self.assertIn("before 1 of 10", section.answer)
        lost = next(p for p in section.paragraphs if p.startswith("Lost minutes"))
        self.unknown("lost minutes before", lost.partition("before")[2])
        self.unknown("before, by suite", self.row(section, "dead")["Before"])


if __name__ == "__main__":
    unittest.main()
