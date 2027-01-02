"""
A first suite (SU_FIRST) when several suites run at once and the start order comes from measured durations (DUREES_FICHIER).

    python3 -m unittest discover -s tests/suite_engine -p test_first_suites.py -v

Standard library only, temporary folders: no network, no container, no database, no home.
"""
import unittest

import test_engine_settings as base

# Left open a moment, so that a suite started beside another one is seen in the witness file.
SUITE = 'echo "start NAME" >> "$WITNESS"\nsleep 0.5\necho "end NAME" >> "$WITNESS"\necho "1 passed, 0 failed"\n'
# The first suite has the shortest estimate: by durations alone it would start last.
ESTIMATES = 'print("alpha:shell\\t1")\nprint("beta:shell\\t9")\nprint("delta:shell\\t5")\n'


class FirstSuiteWithDurations(base.Mini):
    def test_a_first_suite_starts_once_and_alone(self):
        for name in ("alpha", "beta", "delta"):
            self.write(f"tests/{name}.sh", SUITE.replace("NAME", name))
        self.order_tool.write_text(ESTIMATES)
        result = self.run_mini("alpha:shell", "beta:shell", "delta:shell", MINI_TASKS=2, patch="SU_FIRST=(1)",
                               MINI_DURATIONS=self.durations, MINI_ORDER_TOOL=self.order_tool)
        lines = self.lines(result, 0)
        self.assertIn("mini: start order by measured durations (2 suites measured, 0 without a measure)", lines)
        events = self.witness.read_text().splitlines()
        self.assertEqual(events[:2], ["start alpha", "end alpha"], events)
        self.assertEqual(sorted(events[2:]), ["end beta", "end delta", "start beta", "start delta"], events)


if __name__ == "__main__":
    unittest.main()
