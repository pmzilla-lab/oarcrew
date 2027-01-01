"""End of a pass: under the count of skipped tests, each distinct reason of each suite with its own count (#439).

    python3 -I -B -m unittest discover -s tests/run_suites -p test_skip_reasons.py -q

One line per suite and distinct reason, before the last line: "run_suites: skipped in <suite>: <count> x <reason>".
A suite with "keep_output": false has its count only. Markers are joined by the suite at run time.
"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_case import ProjectCase  # noqa: E402

REASON_LINE = re.compile(r"run_suites: skipped in (\S+): (\d+) x (.*)")


def skipping(*reasons, failing=False):
    """A test file with one passing test, one test skipped per reason given, and a failing test if asked."""
    lines = ["import unittest", "", "", "class Cases(unittest.TestCase):",
             "    def test_passes(self):", "        pass"]
    for number, reason in enumerate(reasons):
        lines += ["", f"    def test_skipped_{number}(self):", f"        self.skipTest({reason!r})"]
    if failing:
        lines += ["", "    def test_fails(self):", "        self.fail('no')"]
    return "\n".join(lines) + "\n"


class SkipReasons(ProjectCase):
    def declare(self, *names, records=False, **fields):
        """One plain unittest suite per name; `fields`: suite name -> fields added to that suite."""
        suites = []
        for name in names:
            suites.append({"name": name, "folder": f"tests/{name}",
                           "command": f"python3 -I -B -m unittest discover -s tests/{name}", **fields.get(name, {})})
        launcher = {"timeout": 60, "suites": suites}
        if records:
            launcher.update(records=str(self.tmp / "records"), project="demo")
        self.add("workshop.json", json.dumps({"launcher": launcher}) + "\n")

    def run_pass(self, code=0):
        result = self.launch()
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        return output

    def reasons(self, output):
        """(suite, count, reason) of every reason line, sorted; none may follow the last line of the pass."""
        lines = output.splitlines()
        self.assertRegex(lines[-1], r"^run_suites: \d+ asked of ", output)
        found = [REASON_LINE.fullmatch(line) for line in lines]
        return sorted((match[1], int(match[2]), match[3]) for match in found if match)

    def test_each_distinct_reason_of_each_suite_is_given_with_its_count(self):
        for records in (False, True):
            with self.subTest(records=records):
                self.declare("unit", "other", records=records)
                self.add("tests/unit/test_one.py", skipping("no network", "needs docker"))
                self.add("tests/unit/test_two.py", skipping("no network"))
                self.add("tests/other/test_three.py", skipping("no network"))
                output = self.run_pass()
                self.assertIn("run_suites: 4 tests skipped: unit 3, other 1", output.splitlines())
                self.assertEqual(self.reasons(output), [
                    ("other", 1, "no network"), ("unit", 1, "needs docker"), ("unit", 2, "no network")])

    def test_a_skipped_class_counts_each_of_its_tests_under_its_reason(self):
        self.declare("unit")
        self.add("tests/unit/test_class.py", "import unittest\n\n\n"
                 "@unittest.skip('not on this system')\n"
                 "class Cases(unittest.TestCase):\n"
                 "    def test_a(self):\n        pass\n\n"
                 "    def test_b(self):\n        pass\n")
        output = self.run_pass()
        self.assertEqual(self.reasons(output), [("unit", 2, "not on this system")])

    def test_a_red_suite_gives_the_reasons_of_its_skips(self):
        self.declare("unit")
        self.add("tests/unit/test_one.py", skipping("needs docker", failing=True))
        output = self.run_pass(code=1)
        self.assertEqual(self.reasons(output), [("unit", 1, "needs docker")])

    def test_a_suite_whose_output_is_not_kept_gives_its_count_and_no_reason(self):
        for records in (False, True):
            with self.subTest(records=records):
                self.declare("secret", "plain", records=records, secret={"keep_output": False})
                self.add("tests/secret/test_one.py", "import unittest\n\n\n"
                         "class Cases(unittest.TestCase):\n"
                         "    def test_skipped(self):\n"
                         "        self.skipTest('MARK-' + 'HIDDEN')\n")
                self.add("tests/plain/test_one.py", skipping("needs docker"))
                output = self.run_pass()
                self.assertIn("run_suites: 2 tests skipped: secret 1, plain 1", output.splitlines())
                self.assertEqual(self.reasons(output), [("plain", 1, "needs docker")])
                self.assertNotIn("MARK-HIDDEN", output)
                self.assertEqual([str(path) for path in self.tmp.rglob("*")
                                  if path.is_file() and b"MARK-HIDDEN" in path.read_bytes()], [])

    def test_a_pass_without_a_skip_has_no_skip_line(self):
        self.declare("unit")
        self.add("tests/unit/test_one.py", skipping())
        output = self.run_pass()
        self.assertEqual(self.reasons(output), [])
        self.assertNotIn("skipped", output)


if __name__ == "__main__":
    unittest.main()
