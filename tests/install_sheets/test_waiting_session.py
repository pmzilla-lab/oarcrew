"""A waiting session takes the next subject (R-1187): line 11 of rule C1 and rows QUEUE-4 and QUEUE-5 of the morning report.

    python3 -I -m unittest discover -s tests/install_sheets -q
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_install_sheets as base  # noqa: E402

RULES = base.WORKSHOP / "docs" / "process" / "rules.md"
SKILL = Path(".claude", "skills", "morning-report", "SKILL.md")

LINE_11 = (
    "11. No subject left to take: tell me at once, with the cause of each subject left. Until then, a session that waits "
    "takes the next subject this list allows; before it says there is nothing to do, it rereads the queue at its source, "
    "never from memory. A queue that cannot be read is not an empty queue: tell me at once, with its path."
)
QUEUE_4 = (
    "| QUEUE-4 | Hours without work while the queue is not empty, since the previous report, each stretch with its cause; "
    "tasks set aside with their cause; what the silence held back. A stretch is more than 30 min with no action of any "
    "session of the project nor of its agents, cut at the time of the report; a computation that runs alone is not work. "
    "It counts from the later of its start and the moment a subject was in the queue and ready, to its end; if that "
    'moment cannot be shown, it is listed apart as "queue unknown", outside the total. The total is a minimum. Mandatory '
    "in every report | traces of the sessions and of their agents (times only); git log; the queue and its tickets | "
    "30 min at most, counted in all | over the threshold: correct one line of C1 or the queue, no new rule | read by hand |"
)
QUEUE_5 = (
    "| QUEUE-5 | Share of product pushed; wait before a push per branch | none | none | none | "
    "read by hand (wait: not measured) |"
)


class WaitingSessionRule(unittest.TestCase):
    def test_line_11_of_c1_tells_a_waiting_session_to_take_the_next_subject_and_reread_the_queue(self):
        rows = [line for line in RULES.read_text(encoding="utf-8").splitlines() if line.startswith("| C1 |")]
        self.assertEqual(len(rows), 1)
        cell = rows[0].removesuffix(" |")
        numbered = [part for part in cell.split("<br>") if re.match(r"\d+\. ", part)]
        self.assertEqual([part.split(".")[0] for part in numbered], [str(n) for n in range(1, 12)])
        self.assertEqual(numbered[10], LINE_11)

    def test_the_rule_is_written_in_one_place_only(self):
        files = [RULES] + [
            path
            for folder in (*base.TEMPLATE_FOLDERS, "models")
            for path in sorted((base.WORKSHOP / folder).rglob("*"))
            if path.is_file()
        ]
        found = [
            str(path.relative_to(base.WORKSHOP))
            for path in files
            for _ in range(path.read_text(encoding="utf-8").count("rereads the queue"))
        ]
        self.assertEqual(found, ["docs/process/rules.md"])


class WaitingSessionMeasure(unittest.TestCase):
    setUp = base.InstallSheets.setUp
    write = base.InstallSheets.write
    write_settings = base.InstallSheets.write_settings
    run_tool = base.InstallSheets.run_tool
    render = base.InstallSheets.render

    def skill(self):
        self.render()
        return (self.out / SKILL).read_text(encoding="utf-8")

    def row(self, text, identifier):
        rows = [line for line in text.splitlines() if line.startswith(f"| {identifier} |")]
        self.assertEqual(len(rows), 1, identifier)
        return rows[0]

    def test_queue_4_gives_the_hours_without_work_while_the_queue_is_not_empty(self):
        self.assertEqual(self.row(self.skill(), "QUEUE-4"), QUEUE_4)

    def test_queue_5_no_longer_counts_the_empty_place(self):
        text = self.skill()
        self.assertEqual(self.row(text, "QUEUE-5"), QUEUE_5)
        self.assertNotIn("free place", text)
        self.assertNotIn("minutes of empty place", text)

    def test_the_step_that_reads_by_hand_reads_the_traces_of_every_session(self):
        steps = [line for line in self.skill().splitlines() if line.startswith("3. Complete by hand")]
        self.assertEqual(len(steps), 1)
        self.assertIn("traces of the sessions,", steps[0])
        self.assertNotIn("morning sessions", steps[0])


if __name__ == "__main__":
    unittest.main()
