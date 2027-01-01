"""The step of the morning report that makes the test dashboard page (change test-dashboard).

    python3 -I -B -m unittest discover -s tests/generic_texts -q
"""
import re
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2] / "skills/morning-report/SKILL.md"


def steps(text):
    """The numbered steps under "## Steps of Iris", each with its continuation lines, in order."""
    section = re.split(r"^## ", text.split("\n## Steps of Iris\n", 1)[1], flags=re.MULTILINE)[0]
    return [step.strip() for step in re.split(r"^(?=[0-9]+\. )", section, flags=re.MULTILINE) if re.match(r"[0-9]+\. ", step)]


def sentences(text):
    return [part.strip() for part in re.split(r"(?<=[.;])\s+|\n+", text) if part.strip()]


class DashboardStep(unittest.TestCase):
    def setUp(self):
        self.steps = steps(SKILL.read_text(encoding="utf-8"))

    def step(self):
        named = [step for step in self.steps if "test_dashboard.py" in step]
        self.assertEqual(len(named), 1, f"steps of Iris that name test_dashboard.py: {named}")
        return named[0]

    def one_sentence(self, *patterns):
        """A sentence of the step that matches every pattern, the case of letters left aside."""
        step = self.step()
        found = [part for part in sentences(step) if all(re.search(pattern, part, re.IGNORECASE) for pattern in patterns)]
        self.assertTrue(found, f"no sentence matches {patterns} in: {step}")
        return found[0]

    def test_one_step_runs_the_page_before_the_report_is_written(self):
        step = self.step()
        self.assertIn("--records", step)
        self.assertIn("--project", step)
        writing = [number for number, text in enumerate(self.steps) if re.match(r"[0-9]+\. Write the report", text)]
        self.assertEqual(len(writing), 1, "one step writes the report")
        self.assertLess(self.steps.index(step), writing[0])

    def test_the_full_path_of_the_page_goes_in_section_4(self):
        self.one_sentence(r"\bfull path\b", r"\bsection 4\b")

    def test_a_project_without_a_record_runs_nothing_and_says_nothing(self):
        self.one_sentence(r"\bno record\b", r"\bnot run\b|\bdo not run\b|\bnever run\b", r"\bnothing\b")

    def test_no_run_recorded_says_nothing(self):
        self.one_sentence(r"\bno run recorded\b", r"\bnothing\b")

    def test_a_failed_page_puts_its_line_in_section_2(self):
        self.one_sentence(r"\bother than 0\b|\bcode 1 or 2\b", r"\bline\b", r"\bsection 2\b")

    def test_a_failed_page_leaves_out_the_path_of_the_former_page(self):
        self.one_sentence(r"\bformer page\b", r"\bnot\b|\bno\b|\bwithout\b|\bleave out\b|\bnever\b")

    def test_a_failed_page_does_not_stop_the_report(self):
        self.one_sentence(r"\breport\b", r"\ball the same\b|\banyway\b|\bstill\b")

    def test_the_user_may_run_the_same_command_at_any_time(self):
        self.one_sentence(r"\buser\b", r"\bsame command\b", r"\bany time\b")


if __name__ == "__main__":
    unittest.main()
