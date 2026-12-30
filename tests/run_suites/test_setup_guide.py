"""docs/setup.md, followed to the letter on a fictitious project: its settings file, its model scripts, its command.

What the guide must hold for this test:
- one `json` block holding the "launcher" settings, with a Python (unittest) suite and a sh suite;
- two `sh` blocks, each starting with "# unittest model: <path>" or "# sh model: <path>", the file the block is saved as;
  each is called as "sh <path> <test command>"; EXPECTED_SKIPS (default 0) is the number of skips the project expects;
- the sh model reads the line "N passed, M failed, K skipped" of the test script, here "<folder of the sh suite>/test_exemple.sh".
"""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_case import WORKSHOP, ProjectCase  # noqa: E402

GUIDE = WORKSHOP / "docs" / "setup.md"


def blocks(language):
    text = GUIDE.read_text(encoding="utf-8")
    found = re.findall(rf"^([ \t]*)```{language}[ \t]*\n(.*?)^\1```[ \t]*$", text, re.M | re.S)
    return [re.sub(rf"^{indent}", "", body, flags=re.M) for indent, body in found]


def python_test(passing, skipped):
    lines = ["import unittest", "", "class Rental(unittest.TestCase):", "    pass_marker = True"]
    lines += [f"    def test_pass_{i}(self):\n        pass" for i in range(passing)]
    lines += [f"    @unittest.skip('not today')\n    def test_skip_{i}(self):\n        pass" for i in range(skipped)]
    return "\n".join(lines) + "\n"


class Guide(ProjectCase):
    def setUp(self):
        super().setUp()
        declared = [body for body in blocks("json") if '"launcher"' in body]
        self.assertEqual(len(declared), 1, "one json block of launcher settings in docs/setup.md")
        self.add("workshop.json", declared[0])
        suites = json.loads(declared[0])["launcher"]["suites"]
        self.python = self.only([s for s in suites if "unittest" in s["command"]])
        self.shell = self.only([s for s in suites if "unittest" not in s["command"]])
        self.models = {}
        for body in blocks("sh"):
            head = re.match(r"# (unittest|sh) model: (\S+)\n", body)
            if head:
                self.assertNotIn(head.group(1), self.models)
                self.models[head.group(1)] = head.group(2)
                self.add(head.group(2), body)
        self.assertEqual(sorted(self.models), ["sh", "unittest"])
        self.assertIn(self.models["unittest"], self.python["command"])
        self.assertIn(self.models["sh"], self.shell["command"])
        self.write_test_files(passing=2, skipped=0)

    def only(self, found):
        self.assertEqual(len(found), 1, found)
        return found[0]

    def write_test_files(self, passing, skipped, only=None):
        """Writes the two test files; "only" limits the change to one of them."""
        if only in (None, "python"):
            self.add(f"{self.python['folder']}/test_exemple.py", python_test(passing, skipped))
        if only in (None, "sh"):
            self.add(f"{self.shell['folder']}/test_exemple.sh", f'echo "{passing} passed, 0 failed, {skipped} skipped"\n')

    def run_one(self, kind, code, expected_skips=None):
        name = self.python["name"] if kind == "python" else self.shell["name"]
        self.environment.pop("EXPECTED_SKIPS", None)
        if expected_skips is not None:
            self.environment["EXPECTED_SKIPS"] = str(expected_skips)
        result = self.launch(name)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)

    def test_the_example_is_green_with_the_documented_command(self):
        self.assertRegex(GUIDE.read_text(encoding="utf-8"), r"/bin/bash \S*tools/run_suites\.sh")
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.splitlines()[-1].endswith("0 red: VERT"), result.stdout)

    def test_a_failing_test_is_red(self):
        self.add(f"{self.shell['folder']}/test_exemple.sh", 'echo "1 passed, 1 failed, 0 skipped"; exit 1\n')
        self.run_one("sh", 1)
        self.add(f"{self.python['folder']}/test_exemple.py", python_test(1, 0) + "    def test_bad(self):\n        self.fail()\n")
        self.run_one("python", 1)

    def test_the_model_refuses_by_default(self):
        for kind in ("python", "sh"):
            for label, (passing, skipped) in {"zero test": (0, 0), "all skipped": (0, 2), "one unexpected skip": (2, 1)}.items():
                with self.subTest(kind=kind, case=label):
                    self.write_test_files(passing, skipped, only=kind)
                    self.run_one(kind, 1)

    def test_an_expected_skip_is_accepted_and_one_more_is_not(self):
        for kind in ("python", "sh"):
            with self.subTest(kind=kind):
                self.write_test_files(2, 1, only=kind)
                self.run_one(kind, 0, expected_skips=1)
                self.write_test_files(2, 2, only=kind)
                self.run_one(kind, 1, expected_skips=1)
                self.write_test_files(0, 1, only=kind)
                self.run_one(kind, 1, expected_skips=1)

    def test_an_output_the_model_cannot_count_is_red(self):
        self.add(f"{self.shell['folder']}/test_exemple.sh", "echo done\n")
        self.run_one("sh", 1)

    def run_model(self, kind, script, expected_skips=None):
        """Calls the model as the guide says, "sh <path> <test command>", the command being the shell script given."""
        environment = dict(self.environment)
        environment.pop("EXPECTED_SKIPS", None)
        if expected_skips is not None:
            environment["EXPECTED_SKIPS"] = str(expected_skips)
        return subprocess.run(
            ["sh", self.models["unittest" if kind == "python" else "sh"], "sh", "-c", script],
            cwd=self.project, env=environment, capture_output=True, encoding="utf-8", errors="replace", timeout=90,
        )

    def runs(self, kind, counts, join):
        """One shell script chaining one test run per (passing, failing, skipped), each printing its own summary."""
        commands = []
        for index, (passing, failing, skipped) in enumerate(counts):
            if kind == "sh":
                commands.append(f'echo "{passing} passed, {failing} failed, {skipped} skipped"')
                continue
            body = python_test(passing, skipped)
            body += "".join(f"    def test_bad_{i}(self):\n        self.fail()\n" for i in range(failing))
            self.add(f"runs/run{index}/test_run{index}.py", body)
            commands.append(f"python3 -m unittest discover -s runs/run{index}")
        return join.join(commands)

    def test_every_summary_of_the_output_is_counted(self):
        good = (2, 0, 0)
        cases = {
            "first run all skipped": ([(0, 0, 4), (1, 0, 0)], " && ", None),
            "unexpected skip in a run that is not the last": ([(2, 0, 1), good], " && ", None),
            "unexpected skip in a middle run": ([good, (2, 0, 1), good], " && ", None),
            "one expected skip, two found over two runs": ([(2, 0, 1), (2, 0, 1)], " && ", 1),
            "no success in the first run, skips expected": ([(0, 0, 2), good], " && ", 2),
            "no success in a middle run, skips expected": ([good, (0, 0, 2), good], " && ", 2),
            "failure hidden by a later run": ([(1, 1, 0), good], " ; ", None),
        }
        for kind in ("python", "sh"):
            for label, (counts, join, expected_skips) in cases.items():
                with self.subTest(kind=kind, case=label):
                    result = self.run_model(kind, self.runs(kind, counts, join), expected_skips)
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_several_correct_summaries_are_accepted(self):
        cases = {
            "two runs without a skip": ([(2, 0, 0), (1, 0, 0)], None),
            "one expected skip in each of two runs": ([(2, 0, 1), (2, 0, 1)], 2),
        }
        for kind in ("python", "sh"):
            for label, (counts, expected_skips) in cases.items():
                with self.subTest(kind=kind, case=label):
                    result = self.run_model(kind, self.runs(kind, counts, " && "), expected_skips)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def add_javascript_example(self):
        """Adds the JavaScript example of the guide: its suite entry, its script and its test file."""
        entry = self.only([body for body in blocks("json") if '"name": "web"' in body and '"launcher"' not in body])
        settings = json.loads((self.project / "workshop.json").read_text(encoding="utf-8"))
        settings["launcher"]["suites"].append(json.loads(entry))
        self.add("workshop.json", json.dumps(settings))
        self.add("web/run_tests.sh", self.only(blocks("bash")))
        self.add("web/sum.test.js", self.only(blocks("javascript")))

    def run_javascript_example(self, report, node_code=0):
        """Runs the suite of the example with a fake "node" printing the given report: Node is not needed."""
        self.add("fake-bin/report.tap", report)
        self.add(
            "fake-bin/node",
            '#!/bin/sh\n[ "$*" = "--test --test-reporter=tap" ] || { echo "unexpected arguments: $*"; exit 9; }\n'
            f'cat "${{0%/*}}/report.tap"\nexit {node_code}\n',
        )
        (self.project / "fake-bin" / "node").chmod(0o755)
        return self.launch("web")

    def test_the_javascript_example_counts_the_report_of_node(self):
        self.add_javascript_example()
        self.environment["PATH"] = f"{self.project / 'fake-bin'}{os.pathsep}{self.environment['PATH']}"
        self.environment.pop("EXPECTED_SKIPS", None)
        cases = {
            "one success": ({"pass": 1}, 0, 0),
            "everything skipped": ({"skipped": 2}, 0, 1),
            "one skip beside a success": ({"pass": 1, "skipped": 1}, 0, 1),
            "one todo beside a success": ({"pass": 1, "todo": 1}, 0, 1),
            "a failure with a zero exit code": ({"pass": 1, "fail": 1}, 0, 1),
            "a cancelled test with a zero exit code": ({"pass": 1, "cancelled": 1}, 0, 1),
            "a non-zero exit code of node": ({"pass": 1}, 1, 1),
            "no report at all": (None, 0, 1),
        }
        for label, (counts, node_code, expected) in cases.items():
            with self.subTest(label):
                report = "nothing to report\n"
                if counts is not None:
                    keys = ("pass", "fail", "cancelled", "skipped", "todo")
                    report = "TAP version 13\n" + "".join(f"# {key} {counts.get(key, 0)}\n" for key in keys)
                result = self.run_javascript_example(report, node_code)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                if label == "one success":
                    self.assertIn("1 passed, 0 failed, 0 skipped", result.stdout)

    def test_the_javascript_example_refuses_a_file_without_any_test(self):
        # Node names a file that holds no test by its path, as if it were a passed test.
        self.add_javascript_example()
        self.environment["PATH"] = f"{self.project / 'fake-bin'}{os.pathsep}{self.environment['PATH']}"
        self.environment.pop("EXPECTED_SKIPS", None)
        summary = "# pass 1\n# fail 0\n# cancelled 0\n# skipped 0\n# todo 0\n"
        for name, expected in (("sum.test.js", 1), ("sum", 0)):
            with self.subTest(name):
                result = self.run_javascript_example(f"TAP version 13\nok 1 - {name}\n{summary}")
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def test_a_failure_counted_with_a_zero_exit_code_is_red(self):
        self.add(f"{self.shell['folder']}/test_exemple.sh", 'echo "1 passed, 1 failed, 0 skipped"\n')
        self.run_one("sh", 1)

    def test_a_python_output_without_a_summary_is_red(self):
        # "Ran" without its verdict line is the case only the "bilan introuvable" refusal turns red.
        for label, script in {"no summary": "echo done", "no verdict line": "echo 'Ran 3 tests in 0.001s'"}.items():
            with self.subTest(label):
                result = self.run_model("python", script)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_only_expected_failures_is_no_success(self):
        self.add(
            f"{self.python['folder']}/test_exemple.py",
            "import unittest\n\nclass Rental(unittest.TestCase):\n    @unittest.expectedFailure\n"
            "    def test_known(self):\n        self.fail()\n",
        )
        self.run_one("python", 1)

    def test_the_guide_says_who_counts(self):
        text = " ".join(GUIDE.read_text(encoding="utf-8").split())
        for words in ("exit code", "count", "1 tests", "EXPECTED_SKIPS", "## Test Oarcrew itself"):
            with self.subTest(words):
                self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
