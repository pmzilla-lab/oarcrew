"""Requirement "The running suite is shown with its usual duration": what `usual` reads in the record.

    python3.15 -I -B -m unittest discover -s tests/test_runs -p test_usual.py -q
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_case import RecordCase  # noqa: E402


class Usual(RecordCase):
    def run_of(self, number, suite, seconds, result="green"):
        self.record(f"p{number}", "--suite", suite, "--result", result, "--seconds", str(seconds))

    def usual(self):
        """{suite: (median, green runs read)}: one line per suite, name, median in seconds, number."""
        result = self.tool("usual", "--records", str(self.records), "--project", "demo")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lines = [re.split(r"[\s,:]+", line.strip()) for line in result.stdout.splitlines()]
        return {name: (float(median), int(count)) for name, median, count in lines}

    def test_median_of_the_last_ten_green_runs(self):
        # Two old runs that would move the median, then the last ten, then a red that does not count.
        for number, seconds in enumerate((5000, 5000, 10, 20, 30, 40, 50, 61, 70, 80, 90, 100)):
            self.run_of(number, "long", seconds)
        self.run_of(20, "long", 1, result="red")
        for number, seconds in enumerate((1700, 1750, 1800), start=30):
            self.run_of(number, "three", seconds)
        found = self.usual()
        self.assertEqual(found["three"], (1750, 3))
        self.assertEqual(found["long"][1], 10)
        self.assertIn(found["long"][0], (55, 56))   # (50 + 61) / 2, "to the second"


if __name__ == "__main__":
    unittest.main()
