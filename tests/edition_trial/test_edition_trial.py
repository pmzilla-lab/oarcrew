"""The edition trial (R-1184), one test or more per scenario of the spec; invented data, no network.

    python3.15 -I -B -m unittest discover -s tests/edition_trial -q
"""
import json
import os
import signal
import stat
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from trial_case import COMMIT, DONE, GREEN, TOOL, TrialCase, alive  # noqa: E402


class StartFromNothing(TrialCase):
    def test_only_the_edition_is_there_and_the_given_one_is_unchanged(self):
        (self.edition / ".git").mkdir()
        (self.edition / ".git/HEAD").write_text("ref: refs/heads/trunk\n", encoding="utf-8")
        self.configure(install=["/bin/sh", "-c", 'echo "--folder--"; ls -A; echo "--home--"; ls -A "$HOME"; echo "--end--"'])
        before = self.snapshot()
        done = self.trial()
        self.expect(done, 0, GREEN, "green")
        lines = done.stdout.splitlines()
        start = lines.index("--folder--")
        self.assertEqual(lines[start:lines.index("--end--") + 1], ["--folder--", "README.md", "install.sh", "--home--", "--end--"])
        self.assertEqual(self.snapshot(), before)

    def test_what_the_commands_write_stays_in_the_copy(self):
        self.behave(install={"change_copy": True})
        before = self.snapshot()
        done = self.trial()
        self.expect(done, 0, GREEN, "green")   # the fingerprint written is the one of the given edition
        self.assertEqual(self.snapshot(), before)

    def test_both_commands_run_from_the_root_of_the_same_new_copy(self):
        self.expect(self.trial(), 0, GREEN, "green")
        [install], [demo] = self.seen("install"), self.seen("demo")
        self.assertEqual(install["cwd"], demo["cwd"])
        self.assertNotEqual(Path(install["cwd"]), self.edition)
        self.assertFalse(Path(install["cwd"]).exists())
        self.assertFalse(Path(install["home"]).exists())

    def test_program_of_the_edition_and_program_found_on_path(self):
        self.configure(install=["./install.sh"], demo=["step", "demo"])
        done = self.trial()
        self.expect(done, 0, GREEN, "green")
        self.assertIn("installed kites", done.stdout)


class NobodyAtTheKeyboard(TrialCase):
    def test_commands_see_only_path_home_and_tmpdir(self):
        self.configure(install=["/usr/bin/env"])
        done = self.trial()
        self.expect(done, 0, GREEN, "green")
        lines = done.stdout.splitlines()
        variables = dict(line.split("=", 1) for line in lines if "=" in line and line.split("=", 1)[0].isidentifier())
        self.assertEqual(sorted(variables), ["HOME", "PATH", "TMPDIR"])
        self.assertEqual(variables["PATH"], f"{self.bin}:/usr/bin:/bin")
        self.assertNotEqual(variables["HOME"], str(self.world / "caller-home"))

    def test_standard_input_is_empty_whatever_the_caller_types(self):
        done = self.trial(input="typed by the caller\n")
        self.expect(done, 0, GREEN, "green")
        self.assertEqual([self.seen("install")[0]["stdin"], self.seen("demo")[0]["stdin"]], ["", ""])

    def test_demo_that_asks_for_a_password_is_red_without_waiting(self):
        self.behave(demo={"tty": True, "say": [DONE]})
        start = time.monotonic()
        done = self.trial_from_a_terminal()
        self.expect(done, 1, "edition_trial: red: install green, demo red (code 1)", "red")
        self.assertLess(time.monotonic() - start, 15)


class VerdictOfTheTwoSteps(TrialCase):
    def test_both_succeed_and_their_output_comes_before_the_last_line(self):
        done = self.trial()
        self.expect(done, 0, GREEN, "green")
        order = [done.stdout.index(text) for text in ("output of install", "output of demo", DONE, GREEN)]
        self.assertEqual(order, sorted(order))
        self.assertIn("warning of install", done.all)
        self.assertIn("warning of demo", done.all)

    def test_install_fails_and_the_demo_is_not_run(self):
        self.behave(install={"code": 7})
        done = self.trial()
        self.expect(done, 1, "edition_trial: red: install red (code 7), demo not run", "red")
        self.assertIn("output of install", done.stdout)
        self.assertEqual(self.seen("demo"), [])

    def test_demo_stops_halfway(self):
        self.behave(demo={"say": ["demo: 1 step played"]})
        self.expect(self.trial(), 1, "edition_trial: red: install green, demo red (last line missing)", "red")

    def test_the_line_demo_done_must_be_exact(self):
        self.behave(demo={"say": [DONE + ", 2 failed"]})
        self.expect(self.trial(), 1, "edition_trial: red: install green, demo red (last line missing)", "red")

    def test_the_line_printed_by_the_install_does_not_count_for_the_demo(self):
        self.behave(install={"say": [DONE]}, demo={})
        self.expect(self.trial(), 1, "edition_trial: red: install green, demo red (last line missing)", "red")

    def test_demo_that_prints_its_line_and_fails_is_red(self):
        self.behave(demo={"say": [DONE], "code": 1})
        self.expect(self.trial(), 1, "edition_trial: red: install green, demo red (code 1)", "red")

    def test_demo_that_hangs_is_stopped_at_the_time_limit(self):
        self.configure(time_limit=2)
        self.behave(demo={"hang": True})
        start = time.monotonic()
        done = self.trial()
        elapsed = time.monotonic() - start
        self.expect(done, 1, "edition_trial: red: install green, demo red (time limit)", "red")
        self.assertGreaterEqual(elapsed, 2)
        self.assertLess(elapsed, 20)
        self.assertFalse(alive(int((self.world / "demo.hanging").read_text())))

    def test_program_absent_is_broken_and_nothing_is_cleaned(self):
        self.with_clean(install=["no-such-program-r1184"])
        done = self.trial()
        self.expect(done, 3, "edition_trial: broken: install not started, demo not run", "broken")
        self.assertEqual((self.seen("demo"), self.seen("clean")), ([], []))


class ResultFile(TrialCase):
    def test_former_result_is_removed_before_the_trial_starts(self):
        self.former_result()
        self.expect(self.trial(), 0, GREEN, "green")
        self.assertEqual([self.seen("install")[0]["result_present"], self.seen("demo")[0]["result_present"]], [False, False])

    def interrupted_by(self, number):
        self.with_clean()
        self.behave(install={"server": True}, demo={"hang": True})
        self.former_result()
        process = self.interrupted(number)
        self.assertEqual(process.returncode, 3)
        self.assertFalse(self.result.exists())
        self.assertFalse(alive(int((self.world / "server.pid").read_text())))
        self.assertFalse(alive(int((self.world / "demo.hanging").read_text())))
        self.assertEqual(len(self.seen("clean")), 1)
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_interrupted_by_sigterm(self):
        self.interrupted_by(signal.SIGTERM)

    def test_interrupted_by_sigint(self):
        self.interrupted_by(signal.SIGINT)


class NothingLeftBehind(TrialCase):
    def test_server_started_by_the_install_runs_during_the_demo_then_stops(self):
        self.behave(install={"server": True}, demo={"say": [DONE]})
        self.expect(self.trial(), 0, GREEN, "green")
        self.assertIs(self.seen("demo")[0]["server_alive"], True)
        self.assertFalse(alive(int((self.world / "server.pid").read_text())))

    def test_server_is_stopped_after_a_red(self):
        self.behave(install={"server": True}, demo={"code": 1})
        self.expect(self.trial(), 1, "edition_trial: red: install green, demo red (code 1)", "red")
        self.assertFalse(alive(int((self.world / "server.pid").read_text())))

    def test_clean_runs_once_after_a_green(self):
        self.with_clean()
        self.expect(self.trial(), 0, GREEN, "green")
        self.assertEqual(len(self.seen("clean")), 1)

    def test_clean_runs_after_a_failed_install(self):
        self.with_clean()
        self.behave(install={"code": 7})
        self.expect(self.trial(), 1, "edition_trial: red: install red (code 7), demo not run", "red")
        self.assertEqual(len(self.seen("clean")), 1)

    def test_cleaning_fails(self):
        self.with_clean()
        self.behave(clean={"code": 1})
        self.expect(self.trial(), 3, "edition_trial: broken: install green, demo green, clean failed", "broken")

    def test_cleaning_fails_after_a_red(self):
        self.with_clean()
        self.behave(demo={"code": 1}, clean={"code": 1})
        self.expect(self.trial(), 1, "edition_trial: red: install green, demo red (code 1), clean failed", "red")

    def test_cleaning_that_hangs_has_failed(self):
        self.with_clean(time_limit=2)
        self.behave(clean={"hang": True})
        self.expect(self.trial(), 3, "edition_trial: broken: install green, demo green, clean failed", "broken")


class Refused(TrialCase):
    def nothing_ran(self, done, code):
        self.assertEqual(done.returncode, code, done.all)
        self.assertEqual((self.seen("install"), self.seen("demo"), self.seen("clean")), ([], [], []))
        self.assertFalse(self.result.exists())
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_wrong_setting_names_the_key_never_its_value(self):
        hidden = "VALUE-R1184"
        cases = [("demo_done", None), ("demo_done", ""), ("demo_done", [hidden]), ("colour", hidden), ("time_limit", 0),
                 ("time_limit", hidden), ("install", None), ("install", hidden + " now"), ("install", []), ("demo", None),
                 ("demo", [hidden, 3]), ("path", None), ("path", [hidden]), ("clean", hidden)]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                self.configure(**{key: value})
                self.former_result()
                done = self.trial()
                self.nothing_ran(done, 4)
                self.assertIn(key, done.all)
                self.assertNotIn(hidden, done.all)

    def test_settings_absent_or_unreadable(self):
        for name, content in (("no section", "{}"), ("not json", "{"), ("no file", None)):
            with self.subTest(name=name):
                path = self.project / "workshop.json"
                path.unlink(missing_ok=True)
                if content is not None:
                    path.write_text(content, encoding="utf-8")
                self.former_result()
                self.nothing_ran(self.trial(), 4)

    def refused_argument(self, name, value=None, **changes):
        self.former_result()
        done = self.trial(*self.arguments(**changes))
        self.nothing_ran(done, 2)
        self.assertIn(name, done.all)
        if value is not None:
            self.assertNotIn(str(value), done.all)

    def test_commit_that_is_not_40_hexadecimal_characters(self):
        for value in (COMMIT[:39], COMMIT + "8", "g" * 40, "trunk-r1184"):
            with self.subTest(value=value):
                self.refused_argument("commit", value, commit=value)

    def test_argument_left_out(self):
        for name in ("root", "commit", "edition"):
            with self.subTest(name=name):
                self.refused_argument(name, **{name: None})

    def test_edition_absent_or_empty(self):
        empty = self.world / "empty-r1184"
        empty.mkdir()
        for path in (self.world / "absent-r1184", empty):
            with self.subTest(path=path.name):
                self.refused_argument("edition", path, edition=path)

    def test_edition_that_holds_a_link(self):
        for target in ("README.md", "."):
            with self.subTest(target=target):
                link = self.edition / "linked"
                link.unlink(missing_ok=True)
                link.symlink_to(target)
                self.refused_argument("edition", self.edition, edition=self.edition)

    def test_result_inside_the_edition_is_neither_written_nor_removed(self):
        through = self.world / "way-in"
        through.symlink_to(self.edition)
        before = self.snapshot()
        for result in (self.edition / "new.json", self.edition / "README.md", through / "README.md",
                       self.world / "project/../edition/README.md"):
            with self.subTest(result=str(result)):
                done = self.trial(*self.arguments(result=result))
                self.assertEqual(done.returncode, 2, done.all)
                self.assertIn("result", done.all)
                self.assertEqual((self.snapshot(), self.seen("install")), (before, []))

    def test_wrong_setting_with_a_result_inside_the_edition_removes_nothing(self):
        self.configure(time_limit=0)
        before = self.snapshot()
        done = self.trial(*self.arguments(result=self.edition / "README.md"))
        self.assertIn(done.returncode, (2, 4), done.all)
        self.assertEqual(self.snapshot(), before)


class ResultNamesSomethingElse(TrialCase):
    """--result names an existing file that is not a trial result: it is refused and kept."""
    OTHERS = {"notes": b"kite notes\n", "empty": b"", "binary": b"\xff\xfe\x00kite", "a JSON list": b"[]\n",
              "another JSON object": b'{"name": "kites"}\n', "two keys of the three": b'{"commit": "0", "verdict": "green"}\n',
              "one key too many": b'{"commit": "0", "edition": "0", "verdict": "green", "name": "kites"}\n'}

    def test_it_is_refused_and_kept_and_nothing_runs(self):
        other = self.world / "other-file"
        for name, content in self.OTHERS.items():
            with self.subTest(name):
                other.write_bytes(content)
                done = self.trial(*self.arguments(result=other))
                self.assertEqual(done.returncode, 2, done.all)
                self.assertIn("result", done.all)
                self.assertTrue(other.is_file(), "the file was removed")
                self.assertEqual(other.read_bytes(), content)
                self.assertEqual((self.seen("install"), self.seen("demo")), ([], []))

    def test_the_settings_file_given_as_result_is_kept(self):
        settings = self.project / "workshop.json"
        before = settings.read_bytes()
        done = self.trial(*self.arguments(result=settings))
        self.assertEqual(done.returncode, 2, done.all)
        self.assertTrue(settings.is_file(), "the file was removed")
        self.assertEqual(settings.read_bytes(), before)

    def test_it_is_kept_when_another_argument_is_wrong_too(self):
        other = self.world / "other-file"
        for name, value in (("commit", "abc"), ("commit", None), ("root", None), ("edition", None),
                            ("edition", self.world / "absent-r1184")):
            with self.subTest(argument=name, value=str(value)):
                other.write_bytes(self.OTHERS["notes"])
                done = self.trial(*self.arguments(result=other, **{name: value}))
                self.assertEqual(done.returncode, 2, done.all)
                self.assertTrue(other.is_file(), "the file was removed")

    def test_it_is_kept_when_a_setting_is_wrong_too(self):
        self.configure(time_limit=0)
        other = self.world / "other-file"
        other.write_bytes(self.OTHERS["notes"])
        done = self.trial(*self.arguments(result=other))
        self.assertIn(done.returncode, (2, 4), done.all)
        self.assertTrue(other.is_file(), "the file was removed")


class OutputThatCannotBeWritten(TrialCase):
    """The caller's output is gone: every clean-up step still happens."""

    def cleaned_up(self, errors, **options):
        self.with_clean()
        self.behave(install={"server": True}, demo={"say": [DONE]})
        done = subprocess.run(self.command(*self.arguments()), env=self.environment(), stdin=subprocess.DEVNULL,
                              stderr=errors, timeout=90, **options)
        report = (done.stderr or b"").decode(errors="replace")
        self.assertEqual(len(self.seen("install")), 1, report)
        self.assertEqual(len(self.seen("clean")), 1, "clean did not run\n" + report)
        self.assertFalse(alive(int((self.world / "server.pid").read_text())), "the server still runs")
        self.assertEqual(list(self.scratch.iterdir()), [], "the folder of the trial remains\n" + report)

    def broken_pipe(self):
        read, write = os.pipe()
        os.close(read)
        self.addCleanup(os.close, write)
        return write

    def test_standard_output_is_a_pipe_nobody_reads(self):
        self.cleaned_up(subprocess.PIPE, stdout=self.broken_pipe())

    def test_standard_output_and_error_are_pipes_nobody_reads(self):
        gone = self.broken_pipe()
        self.cleaned_up(gone, stdout=gone)

    def test_standard_output_is_closed(self):
        self.cleaned_up(subprocess.PIPE, preexec_fn=lambda: os.close(1))


class RemovalOfTheFolder(TrialCase):
    def test_folder_that_cannot_be_removed_is_not_green(self):
        self.behave(demo={"lock_scratch": True, "say": [DONE]})
        self.addCleanup(self.scratch.chmod, 0o700)
        done = self.trial()
        self.assertNotEqual(list(self.scratch.iterdir()), [], "the fixture did not keep the folder")
        self.assertNotEqual(done.returncode, 0, done.all)
        self.assertNotIn("edition_trial: green", done.all)
        if self.result.exists():
            self.assertNotEqual(self.written()["verdict"], "green")

    def test_read_only_folders_left_by_a_command_are_removed(self):
        self.behave(install={"read_only": True})
        self.expect(self.trial(), 0, GREEN, "green")   # expect() checks that the folder of the trial is gone

    def test_link_to_an_outside_folder_leaves_it_untouched(self):
        outside = self.world / "outside"
        inner = outside / "inner"
        inner.mkdir(parents=True)
        (inner / "kept").write_text("kept\n", encoding="utf-8")
        for path, mode in ((inner / "kept", 0o400), (inner, 0o500), (outside, 0o500)):
            path.chmod(mode)
            self.addCleanup(path.chmod, 0o700)   # the last added runs first: the outer folder is opened first
        self.behave(install={"link_out": True})
        self.expect(self.trial(), 0, GREEN, "green")
        modes = [stat.S_IMODE(path.stat().st_mode) for path in (outside, inner, inner / "kept")]
        self.assertEqual(modes, [0o500, 0o500, 0o400])
        self.assertEqual((inner / "kept").read_text(encoding="utf-8"), "kept\n")


# Runs the tool unchanged and notes, in order, each command it starts and each signal it sends to a process group.
WATCHED = '''import importlib.util, json, os, subprocess, sys
tool, journal, events = sys.argv[1], sys.argv[2], []
real_killpg, real_kill, real_popen = os.killpg, os.kill, subprocess.Popen
def send(real, group, number, target):
    try:
        real(target, number)
    except ProcessLookupError:
        events.append(["signal", group, int(number), "no such group"])
        raise
    except PermissionError:
        events.append(["signal", group, int(number), "refused"])
        raise
    events.append(["signal", group, int(number), "sent"])
def killpg(group, number):
    send(real_killpg, group, number, group)
def kill(pid, number):
    if pid < 0:
        send(real_kill, -pid, number, pid)
    else:
        real_kill(pid, number)
class Popen(real_popen):
    def __init__(self, args, *rest, **options):
        super().__init__(args, *rest, **options)
        events.append(["start", self.pid, args[-1]])
os.killpg, os.kill, subprocess.Popen = killpg, kill, Popen
spec = importlib.util.spec_from_file_location("edition_trial_watched", tool)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
try:
    code = module.main(sys.argv[3:])
finally:
    with open(journal, "w", encoding="utf-8") as sink:
        json.dump(events, sink)
sys.exit(code)
'''


class GroupNumberThatMayBeReused(TrialCase):
    """A group found empty frees its number: another program may get it, so no signal may follow."""

    def watched(self):
        journal = self.world / "journal.json"
        done = subprocess.run([sys.executable, "-I", "-B", "-c", WATCHED, str(TOOL), str(journal), *self.arguments()],
                              env=self.environment(), capture_output=True, encoding="utf-8", timeout=90)
        events = json.loads(journal.read_text(encoding="utf-8"))
        return done, events, {event[2]: event[1] for event in events if event[0] == "start"}

    def test_no_signal_to_a_group_already_found_empty(self):
        self.configure(time_limit=2)
        self.behave(demo={"hang": True})
        done, events, groups = self.watched()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        sent = [event for event in events if event[0] == "signal" and event[1] == groups["demo"]]
        self.assertIn([signal.SIGKILL, "sent"], [event[2:] for event in sent])
        empty = [event[3] for event in sent].index("no such group")
        self.assertEqual([event for event in sent[empty + 1:] if event[2] != 0], [])

    def test_group_that_ended_alone_is_not_signalled_after_the_next_command_started(self):
        done, events, groups = self.watched()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        demo = events.index(["start", groups["demo"], "demo"])
        late = [event for event in events[demo:]
                if event[0] == "signal" and event[1] == groups["install"] and event[3] == "no such group"]
        self.assertEqual(late, [], "the number of the install's group was free while the demo ran")


if __name__ == "__main__":
    unittest.main()
