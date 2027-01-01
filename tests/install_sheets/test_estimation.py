"""The estimation method, read in the delivered skill: one test per requirement of the change "estimation".

The sentences prove that the method is written, not that an agent follows it: a trial on invented data does that.

    python3.15 -I -B -m unittest discover -s tests/install_sheets -p test_estimation.py
"""
import re
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
SKILL = WORKSHOP / "skills" / "estimation" / "SKILL.md"


class Estimation(unittest.TestCase):
    def text(self):
        self.assertTrue(SKILL.is_file(), "skills/estimation/SKILL.md is missing")
        return " ".join(SKILL.read_text(encoding="utf-8").split())

    def holds(self, *sentences):
        text = self.text()
        for sentence in sentences:
            with self.subTest(sentence):
                self.assertIn(sentence, text)

    def test_one_line_per_ticket(self):
        self.holds("one line with its type of subject, its numbers of runs, passes, reviews and gestures, "
                   "its computing time and what blocks it")

    def test_computing_time_is_steps_times_measured_medians(self):
        self.holds("the sum, over its runs, passes and reviews, of the number of steps times the 7-day median of that "
                   "step for its type of subject",
                   "once with the low counts and once with the high counts")

    def test_unknown_stays_unknown(self):
        self.holds("`unknown: no measure for",
                   "`unknown: number of",
                   "a guess, a partial sum or the median of another type",
                   "more than 7 days ago",
                   "too old")

    def test_gestures_stay_apart_and_people_are_never_measured(self):
        self.holds("outside every computing time",
                   "no duration, pace or comparison of a person",
                   "a row whose step is `gesture`, or that names a person",
                   "one row was left out, without its value or the name")

    def test_no_date_in_a_forecast(self):
        self.holds("no arrival date, no arrival time and no number of days",
                   "no date is given")

    def test_a_release_is_filled_in_the_order_of_the_queue(self):
        self.holds("in the order of the queue",
                   "add the high times",
                   "stop at the first ticket that goes over the capacity",
                   "`possible`",
                   "low times",
                   "an open blocker that is not earlier in the same content",
                   "accept or change")

    def test_the_capacity_is_proposed_from_measures(self):
        self.holds("latest three",
                   "half their sum, rounded down",
                   "a step without a measure",
                   "left out",
                   "`capacity proposed: ",
                   " min, median of ",
                   "`capacity: unknown, no measured release`",
                   "the author may give one")

    def test_ulysses_holds_the_skill_and_no_sheet_loads_it(self):
        head = re.match(r"---\n(.*?)\n---\n", SKILL.read_text(encoding="utf-8") if SKILL.is_file() else "", re.DOTALL)
        self.assertIsNotNone(head, "skills/estimation/SKILL.md is missing or has no header")
        self.assertRegex(head.group(1), r"(?m)^description: .*Used by Ulysses")
        sheets = sorted((WORKSHOP / "agents").glob("*.md"))
        self.assertTrue(sheets, "no sheet read")
        loaders = [sheet.name for sheet in sheets
                   if re.search(r"(?m)^skills:(\n +- .*)*?\n +- estimation *$", sheet.read_text(encoding="utf-8"))
                   or re.search(r"(?m)^skills:.*\bestimation\b", sheet.read_text(encoding="utf-8"))]
        self.assertEqual(loaders, [])


if __name__ == "__main__":
    unittest.main()
