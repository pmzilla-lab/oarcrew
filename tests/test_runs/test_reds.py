"""The command `reds` of tools/test_runs.py: the red suites of the newest full pass of a commit, and where each was green.

    python3 -I -B -m unittest discover -s tests/test_runs -p test_reds.py -q

Requirement "A red names candidates and reverts nothing" (what `reds` prints; damaged record). Synthetic data, no network.
"""
import json
import unittest

from record_case import RecordCase


class Reds(RecordCase):
    def setUp(self):
        super().setUp()
        self.first = self.git("rev-parse", "HEAD")

    def run_of(self, launch, suite, result, *extra, launcher="other"):
        self.record(launch, "--suite", suite, "--result", result, "--seconds", "1", "--code",
                    "0" if result == "green" else "1", *extra, launcher=launcher)

    def reds(self, commit, code=0):
        run = self.tool("reds", "--records", str(self.records), "--project", "demo", "--commit", commit)
        self.assertEqual(run.returncode, code, run.stdout + run.stderr)
        lines = run.stdout.splitlines()
        if code:
            return lines
        self.assertTrue(all(line.startswith("{") for line in lines), run.stdout + run.stderr)
        return sorted((json.loads(line) for line in lines), key=lambda item: item["suite"])

    def test_red_suites_with_their_green_commits_and_first_run(self):
        self.run_of("p1", "web", "green", launcher="one")
        self.run_of("p1", "unit", "green")
        self.add("app.txt", "B\n")
        second = self.commit("B")
        self.run_of("p2", "unit", "green")
        self.run_of("p3", "unit", "timeout")
        self.run_of("p3", "web", "red")
        self.run_of("p3", "lint", "green")
        before = self.passes(), self.suite_runs()
        found = self.reds(second)
        for item in found:
            item["greens"] = sorted(item["greens"])
        self.assertEqual(found, [
            {"suite": "unit", "cause": "timeout", "greens": sorted([self.first, second]), "first_run": False},
            {"suite": "web", "cause": "unknown", "greens": [self.first], "first_run": True},
        ])
        self.assertEqual((self.passes(), self.suite_runs()), before)

    def test_green_on_a_modified_tree_does_not_count(self):
        self.add("app.txt", "changed, not committed\n")
        self.run_of("p1", "web", "green")
        self.git("add", "-A")
        second = self.commit("B")
        self.run_of("p2", "web", "red")
        self.assertEqual(self.reds(second), [{"suite": "web", "cause": "unknown", "greens": [], "first_run": True}])

    def test_the_newest_pass_that_is_not_named_is_read(self):
        self.run_of("p1", "web", "red", "--kind", "full")
        self.run_of("p2", "web", "green", "--kind", "full")
        self.run_of("p3", "unit", "red", "--kind", "named")
        self.assertEqual(self.reds(self.first), [])

    def test_a_later_pass_that_did_not_finish_does_not_hide_the_red(self):
        self.run_of("p1", "web", "red", "--kind", "full")
        self.record("p1", "--result", "red", "--seconds", "1")
        expected = [{"suite": "web", "cause": "unknown", "greens": [], "first_run": True}]
        self.record("p2", "--kind", "full", "--result", "refused", "--seconds", "0")
        with self.subTest(later="refused"):
            self.assertEqual(self.reds(self.first), expected)
        self.run_of("p3", "unit", "interrupted", "--kind", "full")
        self.record("p3", "--result", "interrupted", "--seconds", "1")
        with self.subTest(later="interrupted"):
            self.assertEqual(self.reds(self.first), expected)

    def test_damaged_record(self):
        self.records.mkdir()
        (self.records / "runs.sqlite3").write_bytes(b"not a database" * 100)
        self.assertEqual(self.reds(self.first, code=1)[1:], [])


if __name__ == "__main__":
    unittest.main()
