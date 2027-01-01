"""Suites at once (launcher.parallel, 1 by default) and the suite field "serial".

    python3 -I -B -m unittest discover -s tests/run_suites -p test_parallel.py -q

Each suite is the probe below: it logs its start and its end, and can wait for named partners to start, so that running
together is proven by a meeting and not by a duration. A suite whose partners never start is red ("MARK-alone").
"""
import json
import os
import signal
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lock_case import LockCase  # noqa: E402

# probe.py EVENTS NAME [--meet a,b] [--say WORD] [--then ok|hang|CODE] [--more SECONDS]
PROBE = """import os
import sys
import time

events, name, *rest = sys.argv[1:]
options = dict(zip(rest[::2], rest[1::2]))


def log(line):
    handle = os.open(events, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    os.write(handle, (line + "\\n").encode())
    os.close(handle)


def started():
    with open(events, encoding="utf-8") as handle:
        return {line.split()[1] for line in handle if line.startswith("start ")}


log(f"start {name} {os.getpid()}")
if "--meet" in options:
    end = time.monotonic() + 10
    while not set(options["--meet"].split(",")) <= started():
        if time.monotonic() > end:
            print("MARK-" + "alone", flush=True)
            log(f"end {name}")
            sys.exit(9)
        time.sleep(0.02)
if "--say" in options:
    print("MARK-" + options["--say"], flush=True)
then = options.get("--then", "ok")
if then == "hang":
    time.sleep(60)
# Left open a moment, so that a suite started too early is seen in the log. A longer wait can only hide a fault, never make one.
time.sleep(0.5 + float(options.get("--more", 0)))
log(f"end {name}")
print("ok")
sys.exit(0 if then == "ok" else int(then))
"""


class Parallel(LockCase):
    def setUp(self):
        super().setUp()
        self.events = self.tmp / "events"

    def declare(self, suites, fields=None, project="demo", **launcher):
        """`suites`: name -> options of the probe; `fields`: name -> fields added to that suite."""
        commands = {name: f"python3 -I -B probe.py '{self.events}' {name} {options}" for name, options in suites.items()}
        folder = self.make_project(project, commands, **launcher)
        (folder / "probe.py").write_text(PROBE, encoding="utf-8")
        content = json.loads((folder / "workshop.json").read_text(encoding="utf-8"))
        for suite in content["launcher"]["suites"]:
            suite.update((fields or {}).get(suite["name"], {}))
        (folder / "workshop.json").write_text(json.dumps(content) + "\n", encoding="utf-8")
        return folder

    def log(self):
        """[("start" or "end", suite)] in the order written."""
        if not self.events.exists():
            return []
        return [tuple(line.split()[:2]) for line in self.events.read_text(encoding="utf-8").splitlines()]

    def most_at_once(self):
        running = most = 0
        for event, _ in self.log():
            running += 1 if event == "start" else -1
            most = max(most, running)
        return most

    def rows(self, query):
        connection = sqlite3.connect(self.records / "runs.sqlite3", timeout=10)
        try:
            return connection.execute(query).fetchall()
        finally:
            connection.close()

    def files_holding(self, marker):
        return sorted(str(path.relative_to(self.tmp)) for path in self.tmp.rglob("*")
                      if path.is_file() and marker.encode() in path.read_bytes())

    def block(self, output, suite, others):
        """The result line of `suite` and what follows it, up to the next result line."""
        lines = output.splitlines()
        results = {name: next(i for i, line in enumerate(lines) if line.startswith(name + " ") and " tests · " in line)
                   for name in (suite, *others)}
        end = min([i for i in results.values() if i > results[suite]], default=len(lines))
        return "\n".join(lines[results[suite]:end])

    def test_without_the_setting_suites_run_one_at_a_time_in_the_declared_order(self):
        code, output = self.run_pass(self.declare({"a": "", "b": "", "c": ""}))
        self.assertEqual(code, 0, output)
        self.assertEqual(self.log(), [(event, name) for name in "abc" for event in ("start", "end")])
        self.assertEqual(self.rows("SELECT DISTINCT parallel FROM suite_run"), [(1,)])

    def test_that_many_suites_run_at_once_and_never_more(self):
        for number in (2, 3):
            with self.subTest(parallel=number):
                self.events.unlink(missing_ok=True)
                names = [f"s{rank}" for rank in range(2 * number)]
                groups = (names[:number], names[number:])
                suites = {name: "--meet " + ",".join(group) for group in groups for name in group}
                code, output = self.run_pass(self.declare(suites, project=f"at{number}", parallel=number))
                self.assertEqual(code, 0, output)
                self.assertEqual(self.most_at_once(), number)
                self.assertEqual(sorted(name for event, name in self.log() if event == "start"), names)

    def test_a_serial_suite_runs_alone_after_all_the_others(self):
        meet = "--meet a,b,c,d"
        suites = {"first_serial": "", "a": meet, "b": meet, "c": meet, "last_serial": "", "d": meet + " --more 4"}
        # d outlasts the other ordinary suites: a serial suite allowed to overlap would start while it still runs.
        fields = {"first_serial": {"serial": True}, "last_serial": {"serial": True}, "a": {"serial": False}}
        code, output = self.run_pass(self.declare(suites, fields, parallel=4))
        self.assertEqual(code, 0, output)
        self.assertEqual(self.log()[8:], [("start", "first_serial"), ("end", "first_serial"),
                                          ("start", "last_serial"), ("end", "last_serial")], output)

    def test_a_wrong_number_of_suites_at_once_is_refused_before_any_suite(self):
        for value in (0, -1, 1.5, 2.0, "2", True, None, [2]):
            for names in ((), ("a",)):
                with self.subTest(value=value, names=names):
                    folder = self.declare({"a": "", "b": ""})
                    content = json.loads((folder / "workshop.json").read_text(encoding="utf-8"))
                    content["launcher"]["parallel"] = value   # written here: make_project leaves out a null
                    (folder / "workshop.json").write_text(json.dumps(content) + "\n", encoding="utf-8")
                    code, output = self.run_pass(folder, *names)
                    self.assertEqual(code, 2, output)
                    self.assertIn("launcher.parallel", output)
                    self.assertEqual(self.log(), [], "a suite started")

    def test_serial_that_is_not_true_or_false_is_refused_before_any_suite(self):
        for value in ("true", "false", 0, 1, None, []):
            with self.subTest(value=value):
                folder = self.declare({"a": "", "unit": ""}, {"unit": {"serial": value}}, parallel=2)
                code, output = self.run_pass(folder)
                self.assertEqual(code, 2, output)
                self.assertRegex(output, r"\(unit\): serial must be true or false")
                self.assertEqual(self.log(), [], "a suite started")

    def test_the_record_of_a_parallel_run_holds_each_suite_once(self):
        meet = "--meet a,b,c"
        code, output = self.run_pass(self.declare({"a": meet, "b": meet, "c": meet}, parallel=3))
        self.assertEqual(code, 0, output)
        self.assertNotIn("not recorded", output)
        self.assertEqual(self.rows("SELECT suite, result, code, parallel FROM suite_run ORDER BY suite"),
                         [("a", "green", 0, 3), ("b", "green", 0, 3), ("c", "green", 0, 3)])
        self.assertEqual(self.passes("result"), [("green",)])

    def test_a_red_and_a_timeout_in_parallel_keep_the_code_and_the_output_of_their_suite(self):
        meet = "--meet slow,red,fine"
        suites = {"slow": f"{meet} --say SLOW --then hang", "red": f"{meet} --say RED --then 3", "fine": f"{meet} --say FINE"}
        code, output = self.run_pass(self.declare(suites, {"slow": {"timeout": 12}}, parallel=3))
        self.assertEqual(code, 1, output)
        self.assertNotIn("MARK-alone", output)
        shown = {name: self.block(output, name, set(suites) - {name}) for name in suites}
        self.assertRegex(shown["slow"], r"\Aslow .*ÉCHEC: timeout exceeded \(12 s\)")
        self.assertRegex(shown["red"], r"\Ared .*ÉCHEC \(code 3")
        self.assertRegex(shown["fine"], r"\Afine .* OK ")
        self.assertIn("MARK-SLOW", shown["slow"])
        self.assertNotIn("MARK-RED", shown["slow"])
        self.assertIn("MARK-RED", shown["red"])
        self.assertNotIn("MARK-SLOW", shown["red"])
        # Shown in the declared order, although the first one finishes last.
        self.assertLess(output.index(shown["slow"]), output.index(shown["red"]))
        self.assertLess(output.index(shown["red"]), output.index(shown["fine"]))
        self.assertIn("3 shown, 2 red: ROUGE", output)
        self.assertEqual(self.rows("SELECT suite, result FROM suite_run ORDER BY suite"),
                         [("fine", "green"), ("red", "red"), ("slow", "red")])
        causes = dict(self.rows("SELECT suite, cause FROM suite_run"))
        self.assertEqual((causes["fine"], causes["slow"]), (None, "timeout"))
        self.assertIn(causes["red"], ("unknown", "machine"))   # "machine" when the computer is loaded
        self.assertEqual(self.rows("SELECT code FROM suite_run WHERE suite = 'red'"), [(3,)])
        kept = dict(self.rows("SELECT suite, output_file FROM suite_run"))
        self.assertIsNone(kept["fine"])
        for suite, own, other in (("slow", b"MARK-SLOW", b"MARK-RED"), ("red", b"MARK-RED", b"MARK-SLOW")):
            text = (self.records / kept[suite]).read_bytes()
            self.assertIn(own, text)
            self.assertNotIn(other, text)

    def test_an_output_not_kept_stays_silent_in_a_parallel_run(self):
        meet = "--meet secret,plain"
        suites = {"secret": f"{meet} --say HIDDEN --then 1", "plain": f"{meet} --say SEEN --then 1"}
        code, output = self.run_pass(self.declare(suites, {"secret": {"keep_output": False}}, parallel=2))
        self.assertEqual(code, 1, output)
        self.assertNotIn("MARK-alone", output)
        self.assertNotIn("MARK-HIDDEN", output)
        self.assertEqual(self.files_holding("MARK-HIDDEN"), [])
        self.assertIn("MARK-SEEN", output)
        self.assertEqual(len(self.files_holding("MARK-SEEN")), 1)
        # Code 1 for both, not the probe's 9: they did run together, the hidden one included.
        self.assertEqual(self.rows("SELECT suite, code, output_file IS NULL FROM suite_run ORDER BY suite"),
                         [("plain", 1, 0), ("secret", 1, 1)])

    def test_an_interruption_stops_every_running_suite_and_starts_no_other(self):
        hang = "--then hang"
        suites = {"a": hang, "b": hang, "c": hang, "after": ""}
        process = self.start(self.declare(suites, {"after": {"serial": True}}, parallel=3))

        def started():
            if not self.events.exists():
                return {}
            lines = [line.split() for line in self.events.read_text(encoding="utf-8").splitlines()]
            return {words[1]: int(words[2]) for words in lines if words[0] == "start"}

        def gone(pid):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            return False

        self.wait_for(lambda: len(started()) >= 3 or process.poll() is not None, "three suites at once", 15)
        self.assertEqual(sorted(started()), ["a", "b", "c"])
        process.send_signal(signal.SIGTERM)
        code, output = self.finish(process)
        self.assertEqual(code, -signal.SIGTERM, output)
        for name, pid in started().items():
            self.wait_for(lambda: gone(pid), f"the end of suite {name}", 10)
        self.assertEqual(sorted(started()), ["a", "b", "c"])
        self.assertEqual(self.rows("SELECT suite, cause FROM suite_run ORDER BY suite"),
                         [("a", "interrupted"), ("b", "interrupted"), ("c", "interrupted")])
        self.assertEqual(self.passes("result"), [("interrupted",)])


if __name__ == "__main__":
    unittest.main()
