"""Requirements "Each suite run leaves one row" and "Another launcher records with one command".

    python3.15 -I -B -m unittest discover -s tests/test_runs -q

One test per scenario; the name of the test is the name of the scenario. "End of a push" is in
tests/after_push/test_ticket_life_push.py.
"""
import hashlib
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_case import FAILS, WORKSHOP, RecordCase, case  # noqa: E402

GUIDE = WORKSHOP / "docs" / "setup.md"
PAGE_TITLE = "Recording test runs from another launcher"
# Run ahead of the tool: notes whether the write lock is free when the text of the output is used and when its copy is opened.
SPY = """
import sqlite3, sys
def probe(what):
    other = sqlite3.connect({database!r}, timeout=0, isolation_level=None)
    try:
        other.execute("BEGIN IMMEDIATE")
        other.execute("ROLLBACK")
        state = "free"
    except sqlite3.OperationalError:
        state = "locked"
    other.close()
    with open({seen!r}, "a") as out:
        out.write(what + " " + state + "\\n")
def profile(frame, event, function):
    text = getattr(function, "__self__", None)
    if event == "c_call" and isinstance(text, (str, bytes)) and len(text) < 500:
        if ("MARK-OF-THE-OUTPUT" if isinstance(text, str) else b"MARK-OF-THE-OUTPUT") in text:
            probe("read")
def audit(event, args):
    if event == "open" and str(args[0]).startswith({outputs!r} + "/"):
        probe("copy")
sys.addaudithook(audit)
sys.setprofile(profile)
"""


class Rows(RecordCase):
    """Requirement: Each suite run leaves one row."""

    def test_a_green_a_red_and_a_timeout(self):
        self.declare(("good", "echo ok"), ("bad", "echo no; exit 1"), ("slow", "sleep 60"), timeout=2)
        commit = self.git("rev-parse", "HEAD")
        self.launch(code=1)
        passes = self.passes()
        self.assertEqual([(p["kind"], p["result"]) for p in passes], [("full", "red")])
        self.assertEqual((passes[0]["commit_id"], passes[0]["branch"], passes[0]["changes"]), (commit, "feature-a", "none"))
        runs = {row["suite"]: row for row in self.suite_runs()}
        self.assertEqual(sorted(runs), ["bad", "good", "slow"])
        self.assertEqual((runs["good"]["result"], runs["good"]["code"]), ("green", 0))
        self.assertEqual((runs["bad"]["result"], runs["bad"]["code"]), ("red", 1))
        self.assertEqual((runs["slow"]["result"], runs["slow"]["cause"], runs["slow"]["time_limit"]), ("red", "timeout", 2))
        self.assertEqual([row["attempt"] for row in runs.values()], [1, 1, 1])
        self.assertEqual({row["pass_id"] for row in runs.values()}, {passes[0]["id"]})

    def test_suites_that_run_nothing(self):
        self.declare(("empty", "echo never"), ("silent", "true"))
        (self.project / "tests" / "empty" / "present.txt").unlink()
        self.commit("empty folder")
        (self.project / "tests" / "empty").mkdir(exist_ok=True)
        self.launch(code=1)
        for name in ("empty", "silent"):
            with self.subTest(name):
                run = self.only_run(name)
                self.assertEqual((run["result"], run["cause"]), ("red", "error"))
                kept = self.records / "outputs" / Path(run["output_file"] or "missing").name
                self.assertEqual(kept.read_text(encoding="utf-8").strip(), "0 green, 0 red")

    def start_slow(self, timeout):
        """A full pass whose only suite `slow` has started: (launcher process, moment the suite was seen)."""
        marker = self.tmp / "slow.pid"
        self.declare(("slow", f"echo $$ > '{marker}'; sleep 60"), timeout=timeout)
        process = subprocess.Popen(self.launcher_args(), cwd=self.project, env=self.env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

        def clean():
            if marker.exists() and marker.read_text().strip():
                try:
                    os.killpg(os.getpgid(int(marker.read_text())), signal.SIGKILL)
                except (ProcessLookupError, PermissionError, ValueError):
                    pass
            if process.poll() is None:
                process.kill()
            process.wait()

        self.addCleanup(clean)
        deadline = time.monotonic() + 30
        while not (marker.exists() and marker.read_text().strip()):
            self.assertLess(time.monotonic(), deadline, "the suite did not start")
            time.sleep(0.05)
        return process

    def test_launcher_killed(self):
        process = self.start_slow(60)
        process.send_signal(signal.SIGKILL)
        process.wait(timeout=10)
        lines = self.summary()
        self.assertRegex("\n".join(lines), r"(?m)^lost: 0\.0 minutes, 1 red suite runs?, 1 of unknown duration$")
        self.assertIn("by cause: interrupted 0.0", lines)

    def test_launcher_interrupted(self):
        process = self.start_slow(60)
        time.sleep(1)   # the scenario: TERM 1 s after the suite started
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(timeout=30), -signal.SIGTERM)
        run = self.only_run("slow")
        self.assertEqual(run["cause"], "interrupted")
        self.assertGreaterEqual(run["seconds"], 1)
        self.assertLessEqual(run["seconds"], 5)

    def test_attempt_number(self):
        self.declare(("bad", "echo no; exit 1"))
        self.launch("bad", code=1)
        self.launch("bad", code=1)
        self.add("app.txt", "changed\n")
        self.launch("bad", code=1)
        self.commit("B")
        self.launch("bad", code=1)
        self.assertEqual([row["attempt"] for row in self.suite_runs("bad")], [1, 2, 1, 1])

    def test_file_not_tracked_and_no_git(self):
        self.declare(("bad", "echo no; exit 1"))
        self.launch("bad", code=1)
        self.add("new.txt", "not tracked\n")
        self.launch("bad", code=1)
        copy = self.tmp / "copy"
        shutil.copytree(self.project, copy, ignore=shutil.ignore_patterns(".git"))
        self.launch("bad", code=1, root=copy)
        first, second, third = self.passes()
        self.assertEqual(first["changes"], "none")
        self.assertNotIn(second["changes"], (None, "", "unknown", "none"))
        for field in ("changes", "commit_id", "branch"):
            with self.subTest(field):
                self.assert_unknown(third[field])
        attempts = [row["attempt"] for row in self.suite_runs("bad")]
        self.assertEqual(attempts[:2], [1, 1])
        self.assert_unknown(attempts[2])

    def test_hung_or_slow(self):
        self.declare(("talker", "while true; do echo line; sleep 1; done"), ("mute", "echo one; sleep 60"), timeout=6)
        self.launch(code=1)
        self.assertLessEqual(self.only_run("talker")["silent_seconds"], 2)
        self.assertGreaterEqual(self.only_run("mute")["silent_seconds"], 5)


class OtherLauncher(RecordCase):
    """Requirement: Another launcher records with one command."""

    def test_one_call_at_the_end(self):
        self.declare(("bad", "echo no; exit 1"))
        self.launch("bad", code=1)
        text = self.unittest_output({"test_a.py": case(("test_x", FAILS))})
        self.red("p1", "unit", text, seconds="73.4")
        run = self.only_run("unit")
        self.assertEqual((run["cause"], run["seconds"], run["code"]), ("assertion", 73.4, 1))
        lines = self.summary()
        self.assertRegex(lines[0], r"^lost: 1\.2 minutes, 2 red suite runs$")

    def test_a_call_at_the_start_and_one_at_the_end(self):
        number = self.record("p1", "--suite", "unit", "--open", "--pid", str(os.getpid()))
        self.record("p1", "--suite", "unit", "--run", str(number), "--result", "green", "--seconds", "5")
        run = self.only_run("unit")
        self.assertEqual((run["result"], run["seconds"]), ("green", 5))

        dead = subprocess.Popen(["/usr/bin/true"])
        dead.wait()
        self.records = self.tmp / "records-2"
        self.record("p2", "--suite", "unit", "--open", "--pid", str(dead.pid))
        lines = self.summary()
        self.assertRegex(lines[0], r"^lost: 0\.0 minutes, 1 red suite runs?, 1 of unknown duration$")
        self.assertIn("by cause: interrupted 0.0", lines)

    def test_pass_never_opened_nor_closed(self):
        self.record("earlier", "--suite", "unit", "--result", "green", "--seconds", "1")   # the record exists
        lock = sqlite3.connect(self.records / "runs.sqlite3", isolation_level=None)
        self.addCleanup(lock.close)
        lock.execute("BEGIN EXCLUSIVE")
        busy = self.tool(*self.base_args("p1"), "--suite", "a", "--result", "green", "--seconds", "1")
        lock.execute("ROLLBACK")
        self.assertEqual(busy.returncode, 0, busy.stderr)
        self.assertRegex(busy.stdout, r"^not recorded: ")
        second = self.commit("B")
        self.record("p1", "--suite", "b", "--result", "green", "--seconds", "1")
        self.commit("C")
        self.record("p1", "--suite", "c", "--result", "green", "--seconds", "1")
        found = [p for p in self.passes() if p["id"] == "p1"]
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0]["commit_id"], found[0]["project"], found[0]["launcher"]), (second, "demo", "other"))
        self.assert_unknown(found[0]["result"])
        self.assertEqual([r["suite"] for r in self.suite_runs() if r["pass_id"] == "p1"], ["b", "c"])

    def page_blocks(self):
        """The indented examples of the guide page, in order."""
        found, block = [], []
        for line in [*self.guide_page().splitlines(), "end"]:
            if line.startswith("    "):
                block.append(line[4:])
            elif block:
                found.append("\n".join(block) + "\n")
                block = []
        return found

    def page_block(self, mark):
        found = [block for block in self.page_blocks() if mark in block]
        self.assertEqual(len(found), 1, f"one example of the page with {mark!r}")
        return found[0]

    def filled(self, text, suite_command="", version=WORKSHOP):
        """The placeholders of the page replaced."""
        for placeholder, value in (("<your suite command, unchanged>", suite_command), ("<version>", str(version)),
                                   ("<folder>", str(self.records)), ("<tree>", str(self.project)),
                                   ("--project <name>", "--project demo"), ("--launcher <name>", "--launcher own-launcher"),
                                   ("<id>", "20261231-140502-4711"), ("<suite>", "unit")):
            text = text.replace(placeholder, value)
        return text

    def follow_the_page(self, suite_command, version, path=None):
        script = self.filled(self.page_block('cat "$out"'), suite_command, version) + 'exit "$status"\n'
        script = "set -e\n" + script   # the strictest shell a launcher may use: a call that fails must not stop it
        env = self.env if path is None else {**self.env, "PATH": path}
        return subprocess.run(["/bin/sh", "-c", script], cwd=self.project, env=env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=60)

    def test_waiting_time_given_by_another_launcher(self):
        with_wait = self.record("waited", "--open", "--pid", str(os.getpid()), "--waited", "42")
        without = self.record("direct", "--open", "--pid", str(os.getpid()))
        self.assertGreater(min(with_wait, without), 0)
        self.assertEqual({row["id"]: row["waited_seconds"] for row in self.passes()}, {"waited": 42, "direct": None})

    def test_the_example_of_the_page_run_by_a_plain_sh_launcher(self):
        result = self.follow_the_page("sh -c 'echo broke; exit 3'", WORKSHOP)
        self.assertEqual((result.returncode, result.stdout), (3, "broke\n"), result.stderr)
        run = self.only_run("unit")
        self.assertEqual((run["result"], run["code"], run["seconds"], run["time_limit"], run["started"], run["cause"]),
                         ("red", 3, 73.4, 600, 1798526428, "unknown"))

    def test_the_open_and_close_of_the_page_run_by_a_plain_sh_launcher(self):
        written = re.search(r"`\.\.\.` stands for `([^`]+)`", self.guide_page())
        self.assertIsNotNone(written, "the page does not say what ... stands for")
        common = written.group(1)

        def example(mark):
            return re.sub(r"(?m)(^\s*|\$\()\.\.\.(?= )", lambda found: found.group(1) + common, self.page_block(mark))

        open_pass, close_pass = example("--trigger night").splitlines()
        capture = self.page_block('cat "$out"').split('cat "$out"')[0]
        script = self.filled("\n".join(["set -e", open_pass, capture, example("line=$("), close_pass]) + "\n",
                             "sh -c 'echo broke; exit 3'")
        result = subprocess.run(["/bin/sh", "-c", script], cwd=self.project, env=self.env, capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, timeout=90)
        self.assertEqual((result.returncode, result.stdout), (0, ""), result.stderr)
        self.assertEqual([(r["suite"], r["result"], r["code"], r["seconds"]) for r in self.suite_runs()],
                         [("unit", "red", 3, 73.4)])
        self.assertEqual([(p["trigger"], p["result"], p["seconds"]) for p in self.passes()], [("night", "green", 2710)])

    def test_tool_or_interpreter_absent(self):
        """A property of the page: what the launcher prints and returns does not depend on the call."""
        commands = ("echo fine", "sh -c 'echo broke; exit 3'")
        cases = {"version absent": (self.tmp / "no-version", None), "interpreter absent": (WORKSHOP, "/usr/bin:/bin")}
        for label, (version, path) in cases.items():
            for command, expected in zip(commands, ((0, "fine\n"), (3, "broke\n"))):
                with self.subTest(label, command=command):
                    result = self.follow_the_page(command, version, path)
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (*expected, ""))
        self.assertFalse(self.records.exists())

    def test_a_call_that_lasts_too_long(self):
        fifo = self.tmp / "never-ends"
        os.mkfifo(fifo)
        started = time.monotonic()
        try:
            result = self.tool(*self.base_args("p1"), "--suite", "unit", "--result", "red", "--seconds", "1",
                               "--output", str(fifo), timeout=40)
        except subprocess.TimeoutExpired:
            self.fail("record did not stop by itself")
        self.assertLess(time.monotonic() - started, 25)
        self.assertEqual((result.returncode, result.stdout), (0, "not recorded: too long\n"), result.stderr)

    def test_an_opening_without_the_process_is_refused(self):
        self.record("p0", "--suite", "unit", "--result", "green", "--seconds", "1")
        for label, args in (("suite", ["--suite", "unit", "--open"]), ("pass", ["--open"])):
            with self.subTest(label):
                result = self.tool(*self.base_args("p1"), *args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertRegex(result.stdout, r"^not recorded: .*--pid.*\n\Z")
        self.assertEqual(([row["id"] for row in self.passes()], len(self.suite_runs())), (["p0"], 1))

    def test_the_output_is_read_and_copied_outside_the_write_lock(self):
        """At each use of the output's text and at the creation of its copy, another writer can take the lock."""
        self.record("p0", "--suite", "unit", "--result", "green", "--seconds", "1")
        seen = self.tmp / "lock-seen"
        spy = SPY.format(database=str(self.records / "runs.sqlite3"), seen=str(seen), outputs=str(self.records / "outputs"))
        output = self.output("test_hangs (test_b.Case.test_hangs) ... \nMARK-OF-THE-OUTPUT\n")
        result = self.tool(*self.base_args("p1"), "--suite", "slow", "--result", "timeout", "--seconds", "4", "--output",
                           output, before=spy)
        self.assertRegex(result.stdout, r"^recorded: \d+$", result.stderr)
        found = set(seen.read_text(encoding="utf-8").split("\n")[:-1])
        self.assertEqual(found, {"read free", "copy free"})

    def test_a_long_output_without_a_space_is_recorded_as_a_timeout(self):
        number = self.record("p1", "--suite", "json", "--open", "--pid", str(os.getpid()))
        started = time.monotonic()
        self.record("p1", "--suite", "json", "--run", str(number), "--result", "timeout", "--seconds", "4",
                    output="x" * 1_000_000)
        self.assertLess(time.monotonic() - started, 10)
        run = self.only_run("json")
        self.assertEqual((run["result"], run["cause"]), ("red", "timeout"))
        self.assert_unknown(run["test_in_progress"])

    def test_wrong_call(self):
        self.record("p0", "--suite", "unit", "--result", "green", "--seconds", "1")
        unwritable = self.tmp / "unwritable"
        unwritable.mkdir(mode=0o500)
        self.addCleanup(unwritable.chmod, 0o700)
        good = ["--suite", "unit", "--result", "green", "--seconds", "1"]
        no_pass = self.base_args("p1")[:-2]
        cases = {
            "purple": [*self.base_args("p1"), "--suite", "unit", "--result", "purple", "--seconds", "1"],
            "--colour": [*self.base_args("p1"), *good, "--colour", "blue"],
            "--pass": [*no_pass, *good],
            "unwritable": [*self.base_args("p1", records=unwritable), *good],
        }
        for fault, args in cases.items():
            with self.subTest(fault):
                result = self.tool(*args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                lines = (result.stdout + result.stderr).splitlines()
                self.assertEqual(len(lines), 1, lines)
                self.assertTrue(lines[0].startswith("not recorded: "), lines)
                self.assertIn(fault, lines[0])
        self.assertEqual(len(self.suite_runs()), 1)

    def test_two_launchers_at_once(self):
        printed = {"first": [], "second": []}

        def launcher(name):
            for number in range(50):
                result = self.tool(*self.base_args(f"p-{name}", launcher=name), "--suite", f"s{number}", "--result",
                                   "green", "--seconds", "1", timeout=120)
                printed[name].append(result.stdout.split(" ")[0])

        threads = [threading.Thread(target=launcher, args=(name,)) for name in printed]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(printed, {"first": ["recorded:"] * 50, "second": ["recorded:"] * 50})
        self.assertEqual(len(self.suite_runs()), 100)

    def test_later_format(self):
        self.record("p0", "--suite", "unit", "--result", "green", "--seconds", "1")
        database = self.records / "runs.sqlite3"
        connection = sqlite3.connect(database)
        connection.execute("PRAGMA journal_mode=DELETE")
        connection.execute("PRAGMA user_version=2")
        connection.commit()
        connection.close()
        before = hashlib.sha256(database.read_bytes()).hexdigest()
        result = self.tool(*self.base_args("p1"), "--suite", "unit", "--result", "green", "--seconds", "1")
        self.assertEqual((result.returncode, result.stdout), (0, "not recorded: later format\n"), result.stderr)
        self.assertEqual(hashlib.sha256(database.read_bytes()).hexdigest(), before)

    def guide_page(self):
        lines = GUIDE.read_text(encoding="utf-8").splitlines()
        start = next((i for i, line in enumerate(lines) if re.match(rf"#+ {PAGE_TITLE}$", line)), None)
        self.assertIsNotNone(start, f"docs/setup.md has no section \"{PAGE_TITLE}\"")
        level = len(lines[start].split(" ")[0])
        section, fenced = [], False
        for line in lines[start + 1:]:
            fenced ^= line.startswith("```")
            heading = re.match(r"(#+) ", line)
            if heading and not fenced and len(heading.group(1)) <= level:
                break
            section.append(line)
        return "\n".join(section)

    def test_the_page_holds_what_the_tool_does(self):
        page = self.guide_page()
        cells = [line.split("|")[1] for line in page.splitlines() if line.startswith("| `--")]
        listed = set(re.findall(r"`(--[a-z-]+)", " ".join(cells)))
        usage = self.tool("record", "--help").stdout
        offered = set(re.findall(r"(?<![\w-])--[a-z][a-z-]*", usage)) - {"--help"}
        self.assertEqual(listed, offered)
        self.record("p0", "--suite", "unit", "--result", "green", "--seconds", "1")
        for table in ("pass", "suite_run", "failing_test"):
            with self.subTest(table):
                paragraph = re.search(rf"(?m)^\*\*`{table}`\*\*: (.*)$", page)
                self.assertIsNotNone(paragraph, f"no list of the fields of {table}")
                fields = re.sub(r"\([^)]*\)", "", paragraph.group(1).split(". ")[0])
                self.assertEqual(sorted(re.findall(r"`([a-z_]+)`", fields)),
                                 sorted(row["name"] for row in self.rows(f'PRAGMA table_info("{table}")')))


if __name__ == "__main__":
    unittest.main()
