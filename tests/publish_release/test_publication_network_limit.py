"""A hung connection cannot hold back the author's publication: one test per scenario of the spec, named after it.

    python3 -I -B -m unittest discover -s tests/publish_release -p test_publication_network_limit.py

Throwaway repositories, fake programs, invented data, no network. No real limit is waited for: it is read, or lowered to 3 seconds.
"""
import json
import os
import pty
import signal
import time
import unittest

from release_case import COMMAND, TAG
from test_scheduled_trigger import Triggered

# One command (argv[2]), with every time limit the tool gives to a git call shortened; a call without a limit stays without one.
IMPATIENT = '''import importlib.util, sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("publish_release", sys.argv[1])
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
real = tool.run

def run(command, limit=None, identity=None):
    if limit is not None and command[0].endswith("/git"):
        limit = min(limit, 3)
    return real(command, limit, identity)

tool.run = run
sys.exit(tool.main(sys.argv[2:]))
'''

# One command of the tool, keeping the time limit of each git call that uses the network, wherever git's own options stand.
LIMITS = '''import importlib.util, json, sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("publish_release", sys.argv[1])
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
real = tool.run

def run(command, limit=None, identity=None):
    if command[0].endswith("/git"):
        name = next(word for word in command[3:] if not word.startswith("-"))
        if name in ("push", "ls-remote"):
            with open(sys.argv[2], "a", encoding="utf-8") as sink:
                sink.write(json.dumps([name, limit, command[3:]]) + "\\n")
    return real(command, limit, identity)

tool.run = run
sys.exit(tool.main(sys.argv[3:]))
'''

SHORTENED_END = 15   # seconds: a 3 s limit, 5 s more at most, and the rest of the command; a hung fake sleeps 30 s


class NetworkLimit(Triggered):
    def impatient_trigger(self):
        """(result, seconds) of a trigger under shortened limits; like trigger(), it sends nothing."""
        script = self.fakes / "impatient_trigger.py"
        script.write_text(IMPATIENT, encoding="utf-8")
        outside, began = self.outside_state(), time.monotonic()
        done = self.python(script, self.installed / COMMAND, "trigger")
        seconds = time.monotonic() - began
        self.assertEqual(self.outside_state(), outside, done.all)
        self.assertEqual(self.public_pushes(), [])
        self.assertNotIn("Traceback", done.all)
        return done, seconds

    def limits_of(self, *args, **options):
        script, seen = self.fakes / "limits.py", self.fakes / "limits.jsonl"
        script.write_text(LIMITS, encoding="utf-8")
        seen.write_text("", encoding="utf-8")
        done = self.python(script, self.installed / COMMAND, seen, *args, **options)
        return done, [json.loads(line) for line in seen.read_text(encoding="utf-8").splitlines()]

    def kill_left_behind(self):
        """Stop the process the fake git left, so that none outlives the test."""
        try:
            os.kill(int((self.fakes / "left.pid").read_text(encoding="utf-8")), signal.SIGKILL)
        except (FileNotFoundError, ProcessLookupError):
            pass

    def public_repository_not_answering(self, mode):
        self.ready_now()
        before = self.departures.read_bytes()
        self.world(**{mode: "ls-remote"})
        done, seconds = self.impatient_trigger()
        self.assertLess(seconds, SHORTENED_END, done.all)
        self.expect(done, 78, "public repository not verified: the announcement stays")
        self.assertIn("public repository not verified: the announcement stays", self.journal_lines()[-1])
        self.assertEqual(self.departures.read_bytes(), before)

    # --- Each network call of the trigger has a time limit ---

    def test_each_git_network_call_is_limited(self):
        self.complete()
        done, calls = self.limits_of("trigger")
        self.expect(done, 0)
        self.assertEqual(len(self.facts("announced")), 1)
        self.assertEqual({name for name, _, _ in calls}, {"push", "ls-remote"})
        self.assertEqual([(words, limit) for _, limit, words in calls if limit != 120], [])
        pushes = [words for name, _, words in calls if name == "push"]
        self.assertEqual(len(pushes), 2, pushes)   # the private and the public repository
        for words in pushes:
            self.assertIn("--dry-run", words)

    def test_public_repository_hung_while_a_ready_version_is_judged(self):
        self.public_repository_not_answering("hang")
        self.world()
        self.expect(self.publish(), 0)
        self.assert_published(self.candidate, self.before)

    def test_process_left_behind(self):
        self.addCleanup(self.kill_left_behind)
        self.public_repository_not_answering("leave_behind")

    def test_commands_launched_by_hand(self):
        self.proven()
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        os.write(master, b"y\n")
        commands = {"announce": (("announce", "--audit", self.review_file, "--trial", self.trial_file), {}),
                    "stop": (("stop", TAG), {}), "publish": (("publish",), {"stdin": slave})}
        for name, (args, options) in commands.items():
            with self.subTest(name):
                done, calls = self.limits_of(*args, **options)
                self.expect(done, 0)
                self.assertTrue(calls)
                self.assertEqual([(words, limit) for _, limit, words in calls if limit is not None], [])

    def test_public_reading_ended_while_a_process_keeps_its_output(self):
        self.addCleanup(self.kill_left_behind)
        self.public_repository_not_answering("end_behind")

    def test_public_push_done_while_a_process_keeps_its_output(self):
        self.addCleanup(self.kill_left_behind)
        self.announced()
        self.world(succeed_behind="push")
        script = self.fakes / "impatient_depart.py"
        script.write_text(IMPATIENT, encoding="utf-8")
        done = self.python(script, self.installed / COMMAND, "depart")
        self.assertNotIn("Traceback", done.all)
        self.expect(done, 15, "may be public")
        self.assertEqual(self.git(self.public_remote, "tag", "-l"), TAG)
        self.assertEqual([line for line in self.journal_lines() if "aborted" in line], [])
        self.assertEqual(self.facts("ended"), [])
        self.world()
        self.expect(self.depart(), 0)
        self.assertEqual(len(self.public_pushes()), 1)   # neither undone nor sent again
        self.assert_published(self.candidate, self.before)

    # --- A call stopped at its limit is tried again ---

    def dry_push_not_answering(self, repository):
        self.complete()
        self.forget()
        self.world(hang_dry=repository)
        done, seconds = self.impatient_trigger()
        self.assertLess(seconds, SHORTENED_END, done.all)
        reason = f"not announced: pre-push guard of the {repository} repository not verified"
        self.expect(done, 78, reason)
        self.assertIn(reason, self.journal_lines()[-1])
        self.assertEqual((len(self.facts("started")), self.facts("not_ready"), self.facts("announced")), (1, [], []))
        self.assertEqual(self.told(), [])
        self.world()
        self.expect(self.trigger(), 0)
        self.assertEqual(len(self.facts("announced")), 1)
        self.assertEqual(self.prepared_commits(), [self.candidate])

    def test_dry_push_hung_during_the_preparation(self):
        self.dry_push_not_answering("public")

    def test_dry_push_to_the_private_repository_hung_during_the_preparation(self):
        self.dry_push_not_answering("private")

    def test_dry_push_hung_and_a_red_proof(self):
        self.complete()
        self.forget()
        self.world(hang_dry="public", prepare="red trial")
        done, seconds = self.impatient_trigger()
        self.assertLess(seconds, SHORTENED_END, done.all)
        self.expect(done, 78, "not ready: ")
        (line,), (message,) = self.facts("not_ready"), self.messages()
        self.assertEqual((line["commit"], message["kind"]), (self.candidate, "not_ready"))
        self.assertIn("trial", " | ".join(message["reasons"]))
        self.assertEqual(self.facts("announced"), [])


if __name__ == "__main__":
    unittest.main()
