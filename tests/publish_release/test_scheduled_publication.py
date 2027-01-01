"""The scheduled departure: announce, stop, depart. One test per scenario of the spec, named after it.

    python3 -I -B -m unittest discover -s tests/publish_release -q

Throwaway repositories, fake programs, invented data, no network, no real publication. The clock is moved by writing the date of
the announcement line, as the design says.
"""
import datetime
import hashlib
import json
import os
import pty
import select
import subprocess
import sys
import time
import unittest

from release_case import BRANCH, COMMAND, NOTES, REAL_GIT, SCOPE, TAG
from test_publish_release import Published

# The program that reaches the author: keeps each message, and how many announcements were written when it was called.
TELL = '''import json, sys, time
from pathlib import Path
root = Path(sys.argv[0]).resolve().parent
world = json.loads((root / "world.json").read_text(encoding="utf-8"))
if world.get("tell") == "slow":
    time.sleep(60)
message = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
departures = root.parent / "outside/records/departures.jsonl"
written = departures.read_text(encoding="utf-8").count('"announced"') if departures.exists() else 0
with open(root / "told.jsonl", "a", encoding="utf-8") as sink:
    sink.write(json.dumps({"message": message, "announced": written}) + "\\n")
sys.exit(world.get("tell", 0))
'''

# depart, with every time limit the tool gives to a git call shortened, so that a hung call ends during the test.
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
sys.exit(tool.main(["depart"]))
'''

ALREADY_PUBLIC = "version already public, stop has no effect"

# One command of the tool, keeping the time limit it gives to each git call that uses the network.
LIMITS = '''import importlib.util, json, sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("publish_release", sys.argv[1])
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
real = tool.run

def run(command, limit=None, identity=None):
    if command[0].endswith("/git") and command[3] in ("push", "ls-remote"):
        with open(sys.argv[2], "a", encoding="utf-8") as sink:
            sink.write(json.dumps([command[3], limit]) + "\\n")
    return real(command, limit, identity)

tool.run = run
sys.exit(tool.main(sys.argv[3:]))
'''


class Departing(Published):
    def world_up(self):
        super().world_up()
        program = self.fakes / "tell"
        program.write_text(f"#!{sys.executable} -B\n" + TELL, encoding="utf-8")
        program.chmod(0o755)
        self.review_file, self.trial_file = self.tmp / "outside/review.md", self.tmp / "outside/trial.json"
        self.departures = self.records / "departures.jsonl"

    # --- Fixtures ---

    def block(self, **changes):
        return {"tell": {"command": [str(self.fakes / "tell"), "{file}"], "time_limit": 20}, **changes}

    def proven(self, files=None, exact_audit=True, reserves=(), block=None, **settings):
        """A candidate that is green everywhere, its audit on the exact commit, its review file and its trial result."""
        self.lay(departure=self.block() if block is None else block, **settings)
        self.audit(self.start)
        candidate = self.commit(files or {"app/bikes.py": "BIKES = 4\n"})
        self.review(self.start, candidate)
        self.record(candidate, reserves=list(reserves))
        if exact_audit:
            self.audit(candidate)
        self.candidate, self.before = candidate, self.former()
        self.write_review()
        self.write_trial()
        self.forget_calls()
        return candidate

    def review_line(self, commit=None, verdict="passe", blockers=0, key="sommet"):
        return f"revue : forme=code ; modele=opus ; {key}={commit or self.candidate} ; verdict={verdict} ; bloquants={blockers}\n"

    def write_review(self, text=None):
        self.review_file.write_text(self.review_line() if text is None else text, encoding="utf-8")

    def record_of(self, commit):
        (path,) = self.records.glob(f"{commit}-*.json")
        return path

    def edition_sha(self):
        return json.loads(self.record_of(self.candidate).read_text(encoding="utf-8"))["edition"]["sha256"]

    def write_trial(self, **changes):
        result = {"commit": self.candidate, "edition": self.edition_sha(), "verdict": "green", **changes}
        self.trial_file.write_text(json.dumps(result), encoding="utf-8")

    # --- Commands ---

    def announce(self, **env):
        return self.tool("announce", "--audit", self.review_file, "--trial", self.trial_file, **env)

    def stop(self, tag=TAG, **env):
        return self.tool("stop", tag, **env)

    def depart(self, **options):
        return self.tool("depart", **options)

    def announced(self, ago=12, minutes=0, **changes):
        """Proven, announced, and the announcement dated back."""
        self.proven(**changes)
        self.expect(self.announce(), 0)
        self.move_clock(hours=ago, minutes=minutes)
        self.forget_calls()

    # --- What is seen ---

    def facts(self, kind=None):
        if not self.departures.exists():
            return []
        rows = [json.loads(line) for line in self.departures.read_text(encoding="utf-8").splitlines()]
        return [row for row in rows if kind in (None, row["kind"])]

    def move_clock(self, hours=0, minutes=0):
        rows = self.facts()
        last = max(i for i, row in enumerate(rows) if row["kind"] == "announced")
        then = datetime.datetime.now().astimezone() - datetime.timedelta(hours=hours, minutes=minutes)
        rows[last]["date"] = then.isoformat(timespec="seconds")
        self.departures.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def told(self):
        path = self.fakes / "told.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def messages(self):
        return [row["message"] for row in self.told()]

    def refusals(self):
        return [m for m in self.messages() if m["kind"] == "refused"]

    def reasons(self):
        """The reasons of the one refusal told since the start of the test."""
        (message,) = self.refusals()
        return " | ".join(message["reasons"])

    def journal_lines(self):
        path = self.installed / "journal.tsv"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def ended(self):
        return [row["reason"] for row in self.facts("ended")]

    def nothing_leaves(self, code, call=None):
        outside = self.outside_state()
        done = (call or self.depart)()
        self.expect(done, code)
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(self.public_pushes(), [])
        return done

    def kept_open(self, code, *reasons):
        """Refused, the author told why, the announcement not ended."""
        self.nothing_leaves(code)
        for reason in reasons:
            self.assertIn(reason, self.reasons())
        self.assertEqual(self.ended(), [])

    def closed(self, code, why, *reasons):
        """Refused, the author told why, the announcement ended."""
        done = self.nothing_leaves(code)
        for reason in reasons:
            self.assertIn(reason, self.reasons())
        self.assertEqual(self.ended(), [why])
        return done

    def leaves(self):
        self.expect(self.depart(), 0)
        self.assert_published(self.candidate, self.before)
        self.assertEqual(self.ended(), ["sent"])

    def not_announced(self, *texts):
        done = self.nothing_leaves(78, self.announce)
        for text in texts:
            self.assertIn(text, done.all)
        self.assertEqual(self.facts("announced"), [])
        return done


class Settings(Departing):
    def test_no_departure_block(self):
        self.ready()
        self.candidate, self.before = self.git(self.repo, "rev-parse", "HEAD"), self.former()
        done = self.nothing_leaves(4)
        line, = done.all.strip().splitlines()
        self.assertIn("departure", line)
        self.assertIn("not set", line)
        for call in (lambda: self.tool("announce", "--audit", self.review_file, "--trial", self.trial_file), self.stop):
            self.nothing_leaves(4, call)
        self.assertEqual(self.facts(), [])
        self.expect(self.publish(), 0)
        self.assert_published(self.candidate, self.before)

    def test_wrong_departure_block(self):
        self.expect(self.try_lay(self.settings(departure=self.block()), self.tmp / "right"), 0)
        wrong = {"delay zero": self.block(delay_hours=0), "delay as text": self.block(delay_hours="12"),
                 "delay with a part": self.block(delay_hours=1.5), "no tell": {"delay_hours": 12},
                 "unknown key": self.block(surprise=1)}
        for name, block in wrong.items():
            with self.subTest(name):
                folder = self.tmp / name.replace(" ", "-")
                self.expect(self.try_lay(self.settings(departure=block), folder), 4, "departure")
                self.assertFalse(folder.exists())

    def test_default_delay(self):
        self.proven()
        self.expect(self.announce(), 0)
        (line,), (message,) = self.facts("announced"), self.messages()
        gap = datetime.datetime.fromisoformat(message["departs_from"]) - datetime.datetime.fromisoformat(line["date"])
        self.assertLessEqual(abs(gap - datetime.timedelta(hours=12)), datetime.timedelta(seconds=5))

    def test_delay_of_the_settings_is_used(self):
        self.announced(ago=1, minutes=59, block=self.block(delay_hours=2))
        self.nothing_leaves(78)
        self.move_clock(hours=2)
        self.leaves()


class Announcement(Departing):
    def test_everything_green(self):
        self.proven()
        self.expect_candidate(self.candidate)
        outside = self.outside_state()
        self.expect(self.announce(), 0)
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual([m["kind"] for m in self.messages()], ["announcement"])
        line, = self.facts()
        self.assertEqual((line["kind"], line["tag"], line["commit"]), ("announced", TAG, self.candidate))
        self.assertIsNotNone(datetime.datetime.fromisoformat(line["date"]).tzinfo)
        written = json.dumps(line)
        for path in (self.record_of(self.candidate), self.notes, self.release_file, self.review_file, self.trial_file):
            self.assertIn(hashlib.sha256(path.read_bytes()).hexdigest(), written, path.name)
        for part in (self.edition_sha(), str(self.review_file), str(self.trial_file)):
            self.assertIn(part, written)

    def test_review_naming_the_commit_as_sha_is_accepted(self):
        self.proven()
        self.write_review(self.review_line(key="sha"))
        self.expect(self.announce(), 0)

    def test_announce_and_stop_work_in_a_session(self):
        self.proven()
        self.expect(self.announce(CLAUDECODE="1"), 0)
        self.expect(self.stop(CLAUDECODE="1"), 0)
        self.assertEqual([row["kind"] for row in self.facts()], ["announced", "stopped"])

    def test_check_red(self):
        self.proven(files={"app/bikes.py": "OWNER = 'Zebulon'\n"})
        with open(self.fakes / "names.txt", "a", encoding="utf-8") as sink:
            sink.write("Zebulon\n")
        done = self.not_announced("whole-bike-check")
        self.assertNotIn("Zebulon", done.all)

    def test_something_not_verified(self):
        self.proven()
        self.world(github="down")
        self.not_announced("not verified")

    def test_reserve_on_the_record(self):
        self.proven(reserves=[{"text": "The proof is red", "visible": False}])
        self.not_announced("The proof is red")

    def test_no_audit_on_the_exact_commit(self):
        self.proven(exact_audit=False)
        self.expect(self.publish("n"), 17)   # the audit of the parent and the review are enough for publish
        self.forget_calls()
        self.not_announced("audit", "exact commit")
        self.audit(self.candidate, scope=("tree",))   # an audit of the exact commit that is not full
        self.not_announced("audit", "exact commit")

    def test_audit_with_a_blocker(self):
        self.proven()
        for text in (self.review_line(blockers=1), self.review_line(verdict="bloque")):
            with self.subTest(text=text):
                self.write_review(text)
                self.not_announced()

    def test_review_badly_written(self):
        self.proven()
        wrong = {"no line": "All is well.\n", "two lines": self.review_line() * 2,
                 "shortened commit": self.review_line(commit=self.candidate[:12]),
                 "another commit": self.review_line(commit=self.start), "missing": None}
        for name, text in wrong.items():
            with self.subTest(name):
                if text is None:
                    self.review_file.unlink()
                else:
                    self.write_review(text)
                self.not_announced()

    def test_trial_missing(self):
        self.proven()
        wrong = {"another commit": lambda: self.write_trial(commit=self.start),
                 "another edition": lambda: self.write_trial(edition="0" * 64),
                 "unreadable": lambda: self.trial_file.write_text("{", encoding="utf-8"),
                 "missing": self.trial_file.unlink}
        for name, spoil in wrong.items():
            with self.subTest(name):
                spoil()
                self.not_announced("trial")

    def test_trial_not_green(self):
        self.proven()
        for verdict in ("red", "broken"):
            with self.subTest(verdict):
                self.write_trial(verdict=verdict)
                self.not_announced()

    def test_notes_missing(self):
        self.proven()
        self.notes.unlink()
        self.not_announced()

    def test_announced_outside_the_sending_hours(self):
        self.proven(hours=self.closed_window())
        self.expect(self.announce(), 0)
        self.assertEqual(len(self.facts("announced")), 1)


class Message(Departing):
    def test_author_reached(self):
        self.proven()
        self.expect(self.announce(), 0)
        row, = self.told()
        message = row["message"]
        self.assertEqual(row["announced"], 0)   # written only once the author is reached
        self.assertEqual(len(self.facts("announced")), 1)
        self.assertEqual((message["kind"], message["tag"]), ("announcement", TAG))
        self.assertTrue(len(message["commit"]) >= 7 and self.candidate.startswith(message["commit"]), message["commit"])
        self.assertEqual(message["edition"], self.edition_sha())
        self.assertEqual((message["ships"], message["postponed"]), (["Baskets"], ["Child seats"]))
        for part in (str(self.notes), hashlib.sha256(NOTES.encode()).hexdigest()):
            self.assertIn(part, json.dumps(message["notes"]))
        self.assertIsNotNone(datetime.datetime.fromisoformat(message["departs_from"]).tzinfo)
        self.assertIn(f"stop {TAG}", message["stop"])

    def test_author_not_reached(self):
        absent = {"tell": {"command": ["/nonexistent/tell", "{file}"], "time_limit": 20}}
        for name in ("another code", "absent", "too slow"):
            with self.subTest(name):
                self.world_up()
                slow = {"tell": {"command": [str(self.fakes / "tell"), "{file}"], "time_limit": 2}}
                self.proven(block={"another code": self.block(), "absent": absent, "too slow": slow}[name])
                self.world(**{"another code": {"tell": 1}, "absent": {}, "too slow": {"tell": "slow"}}[name])
                self.not_announced("not reached")

    def test_announced_twice(self):
        self.announced(ago=13)
        self.expect(self.announce(), 0)
        self.assertEqual(len(self.facts("announced")), 2)
        self.forget_calls()
        self.nothing_leaves(78)
        second = self.facts("announced")[-1]["date"]
        gap = datetime.datetime.fromisoformat(self.messages()[1]["departs_from"]) - datetime.datetime.fromisoformat(second)
        self.assertLessEqual(abs(gap - datetime.timedelta(hours=12)), datetime.timedelta(seconds=5))


class SixConditions(Departing):
    def test_six_conditions_held(self):
        self.announced()
        read, write = os.pipe()
        self.addCleanup(os.close, read)
        os.write(write, b"n\n")
        os.close(write)
        self.expect(self.depart(stdin=read), 0)
        self.assertEqual(os.read(read, 10), b"n\n")   # nothing was read from the input
        self.assert_published(self.candidate, self.before)
        self.assertEqual(self.releases()[TAG]["body"], NOTES)
        self.assertEqual(self.ended(), ["sent"])

    def test_removing_any_one_condition_leaves_everything_unchanged(self):
        def red_check():
            (self.fakes / "names.txt").write_text("BIKES\n", encoding="utf-8")
        without = {"checks": (red_check, 13), "audit": (lambda: self.write_review(self.review_line(blockers=1)), 78),
                   "trial": (self.trial_file_removed, 78), "announcement": (lambda: self.departures.unlink(), 78),
                   "delay": (lambda: self.move_clock(hours=11), 78), "stop": (lambda: self.expect(self.stop(), 0), 78)}
        for name, (remove, code) in without.items():
            with self.subTest(without=name):
                self.world_up()
                self.announced()
                remove()
                self.nothing_leaves(code)

    def trial_file_removed(self):
        self.trial_file.unlink()

    def test_delay_not_passed(self):
        self.announced(ago=11, minutes=59)
        self.kept_open(78)
        (message,) = self.refusals()
        due = datetime.datetime.fromisoformat(message["departs_from"])
        self.assertLessEqual(abs(due - datetime.datetime.now().astimezone() - datetime.timedelta(minutes=1)),
                             datetime.timedelta(seconds=30))

    def test_clock_set_back(self):
        self.announced(ago=-1)
        self.kept_open(78)

    def test_nothing_announced(self):
        self.proven()
        lines = len(self.journal_lines())
        self.nothing_leaves(78)
        self.assertEqual(len(self.journal_lines()), lines + 1)
        self.assertEqual(self.told(), [])

    def test_check_red_at_the_departure(self):
        self.announced(files={"app/bikes.py": "OWNER = 'Zebulon'\n"})
        with open(self.fakes / "names.txt", "a", encoding="utf-8") as sink:
            sink.write("Zebulon\n")
        done = self.closed(13, "red", "whole-bike-check", "app/bikes.py:1")
        self.assertNotIn("Zebulon", done.all)
        self.assertNotIn("Zebulon", json.dumps(self.messages()))

    def test_defect_found_since(self):
        self.announced()
        self.note("defect", "--number", "1", "--point", "1", "--commit", self.candidate)
        self.closed(78, "red", "defect 1")

    def test_outside_the_sending_hours(self):
        hours = self.closed_window()
        self.announced(hours=hours)
        self.kept_open(78, hours["from"], hours["to"])

    def test_network_down_at_the_departure(self):
        self.announced()
        self.world(github="down")
        self.kept_open(78, "not verified")

    def test_machine_busy(self):
        self.announced()
        self.world(ready=1)
        self.kept_open(78, "bike-shed-open")

    def test_program_absent_or_slow(self):
        for name in ("absent", "slow"):
            with self.subTest(name):
                self.world_up()
                (self.fakes / "told.jsonl").unlink(missing_ok=True)
                check = [str(self.fakes / "check"), "{tree}"]
                states = {"0": "green", "7": "red", "8": "broken"}
                checks = [{"name": "whole-bike-check", "command": check, "codes": states, "time_limit": 5,
                           "finding": r"(?P<path>.+), line (?P<line>\d+)"}]
                self.announced(checks=checks)
                if name == "slow":
                    self.world(check="slow")
                else:
                    (self.fakes / "check").rename(self.fakes / "check.away")
                self.kept_open(13, "whole-bike-check")

    def test_damaged_line(self):
        self.announced()
        with open(self.departures, "a", encoding="utf-8") as sink:
            sink.write("not a line\n")
        written = self.departures.read_bytes()
        self.nothing_leaves(78)
        self.assertRegex(self.reasons(), r"line 2\b")
        self.assertEqual(self.departures.read_bytes(), written)


class AsAnnounced(Departing):
    def test_notes_changed(self):
        changes = {"notes": lambda: self.notes.write_text(NOTES + ".", encoding="utf-8"),
                   "what ships": lambda: self.write_release(ships=["Basket"])}
        for name, change in changes.items():
            with self.subTest(name):
                self.world_up()
                (self.fakes / "told.jsonl").unlink(missing_ok=True)
                self.announced()
                change()
                self.closed(78, "difference", str(self.notes if name == "notes" else self.release_file))

    def test_evidence_changed(self):
        for name in ("review changed", "review removed", "trial changed", "trial removed"):
            with self.subTest(name):
                self.world_up()
                (self.fakes / "told.jsonl").unlink(missing_ok=True)
                self.announced()
                which, what = name.split()
                path = self.review_file if which == "review" else self.trial_file
                if what == "removed":
                    path.unlink()
                else:
                    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
                self.closed(78, "difference", which)

    def test_record_written_again_with_a_reserve(self):
        self.announced()
        self.record_of(self.candidate).unlink()
        self.record(self.candidate, reserves=[{"text": "The proof is red", "visible": False}])
        self.forget_calls()
        self.closed(78, "difference", "record")

    def test_build_broken_at_the_departure(self):
        self.announced()
        self.world(build="fails")
        self.closed(13, "red", "edition build broken")

    def test_pass_no_longer_green(self):
        self.announced()
        with open(self.pass_journal, "a", encoding="utf-8") as sink:
            sink.write(f"2026-01-02T04:05:06\t{self.candidate}\tred\n")
        outside = self.outside_state()
        done = self.depart()
        self.assertIn(done.returncode, (12, 78), done.all)   # the code of publish for this refusal, or a missing condition
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(self.public_pushes(), [])
        self.assertIn("pass", self.reasons())
        self.assertEqual(self.ended(), ["red"])

    def test_more_recent_commit(self):
        self.announced()
        later = self.commit({"app/bikes.py": "BIKES = 5\n"})
        self.review(self.candidate, later)
        self.record(later)
        self.audit(later)
        self.expect_candidate(later)
        self.forget_calls()
        self.leaves()

    def test_new_laid_copy(self):
        self.announced()
        self.lay(self.tmp / "installed-again", departure=self.block(), title="Bike rental, {tag}")
        self.closed(78, "difference")

    def test_frozen_copy_changed(self):
        for name in (COMMAND, "settings.json"):
            with self.subTest(name):
                self.world_up()
                self.announced()
                path = self.installed / name
                path.chmod(0o644)
                path.write_bytes(path.read_bytes() + b"\n")
                done = self.nothing_leaves(12)
                line, = done.all.strip().splitlines()
                self.assertIn("frozen copy differs from its fingerprint", line)


class Stop(Departing):
    def test_stop_before_the_departure(self):
        self.announced()
        self.expect(self.stop(), 0)
        self.closed(78, "stop", "stop")

    def test_stop_during_the_build(self):
        self.announced()
        line = json.dumps({"date": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "kind": "stopped",
                           "tag": TAG}) + "\n"
        self.world(hooks=[{"program": "build", "command": "build", "nth": 1, "do": "append", "file": str(self.departures),
                           "text": line}])
        self.closed(78, "stop", "stop")
        self.assertEqual(len(self.calls("build")), 1)

    def test_stop_after_the_sending(self):
        self.announced()
        self.leaves()
        outside = self.outside_state()
        done = self.stop()
        self.expect(done, 78)
        line, = done.all.strip().splitlines()
        self.assertIn(ALREADY_PUBLIC, line)
        self.assertEqual(self.outside_state(), outside)

    def test_stop_with_the_public_repository_unreadable(self):
        self.announced()
        self.public_remote.rename(self.tmp / "public.away")
        done = self.stop()
        self.expect(done, 0)
        line, = done.all.strip().splitlines()
        self.assertIn("recorded", line)
        self.assertIn("not verified", line)
        self.assertEqual(len(self.facts("stopped")), 1)

    def test_stop_with_another_tag(self):
        self.announced()
        self.expect(self.stop("v7.7.6"), 2, TAG)
        self.assertEqual(self.facts("stopped"), [])
        self.leaves()

    def test_stop_given_twice(self):
        self.announced()
        self.expect(self.stop(), 0)
        self.expect(self.stop(), 0)
        self.nothing_leaves(78)

    def test_announced_after_a_stop(self):
        self.proven()
        self.expect(self.stop(), 0)   # a stop before any announcement holds too
        self.nothing_leaves(78, self.announce)
        self.lay(self.tmp / "installed-again", departure=self.block(), title="Bike rental, {tag}")
        self.record(self.candidate)
        self.write_trial_of(self.candidate)
        self.nothing_leaves(78, self.announce)
        self.assertEqual(self.facts("announced"), [])

    def write_trial_of(self, commit):
        newest = max(self.records.glob(f"{commit}-*.json"), key=lambda path: path.stat().st_mtime_ns)
        edition = json.loads(newest.read_text(encoding="utf-8"))["edition"]["sha256"]
        self.trial_file.write_text(json.dumps({"commit": commit, "edition": edition, "verdict": "green"}), encoding="utf-8")

    def test_next_version(self):
        self.proven()
        self.expect(self.stop(), 0)
        self.write_release(tag="v7.7.8")
        self.expect(self.announce(), 0)
        self.move_clock(hours=12)
        self.expect(self.depart(), 0)
        self.assertEqual(list(self.releases()), ["v7.7.8"])


class Told(Departing):
    def test_several_conditions_missing(self):
        self.announced()
        self.trial_file.unlink()
        self.expect(self.stop(), 0)
        self.nothing_leaves(78)
        reasons = self.reasons()
        self.assertIn("trial", reasons)
        self.assertIn("stop", reasons)
        self.assertEqual(len(self.ended()), 1)
        self.assertIn(self.ended()[0], ("stop", "difference"))

    def test_obstacle_gone_at_the_next_run(self):
        self.announced()
        self.world(github="down")
        self.nothing_leaves(78)
        self.world()
        self.leaves()
        self.assertEqual(len(self.facts("announced")), 1)
        self.assertEqual([m["kind"] for m in self.messages()], ["announcement", "refused"])

    def test_red_found_after_an_obstacle(self):
        self.announced()
        self.world(github="down")
        self.nothing_leaves(78)
        self.world()
        (self.fakes / "names.txt").write_text("BIKES\n", encoding="utf-8")
        self.nothing_leaves(13)
        self.assertIn("whole-bike-check", " | ".join(self.refusals()[-1]["reasons"]))
        self.assertEqual(self.ended(), ["red"])

    def test_red_corrected_afterwards(self):
        self.announced()
        (self.fakes / "names.txt").write_text("BIKES\n", encoding="utf-8")
        self.nothing_leaves(13)
        (self.fakes / "names.txt").write_text("Listedperson\n", encoding="utf-8")
        told, lines = len(self.told()), len(self.journal_lines())
        self.nothing_leaves(78)
        self.assertEqual((len(self.told()), len(self.journal_lines())), (told, lines + 1))

    def test_refusal_not_delivered(self):
        self.announced()
        self.world(github="down", tell=1)
        lines = len(self.journal_lines())
        self.nothing_leaves(78)
        new = "\n".join(self.journal_lines()[lines:])
        self.assertIn("not verified", new)
        self.assertIn("not reached", new)
        self.assertEqual(self.ended(), [])

    def test_cut_after_the_sending(self):
        self.announced()
        self.world(hooks=[{"program": "git", "command": "push", "nth": 2, "do": "kill"}])   # private tag, then public
        self.assertEqual(self.depart().returncode, -9)
        self.assertEqual(self.releases(), {})
        self.world()
        self.expect(self.depart(), 0)
        self.assertEqual(len(self.public_pushes()), 1)
        self.assert_published(self.candidate, self.before)


class ByHand(Departing):
    def test_by_hand(self):
        self.announced()
        self.nothing_leaves(17, lambda: self.publish("n"))

    def test_stopped_version_by_hand(self):
        self.announced()
        self.expect(self.stop(), 0)
        self.expect(self.publish("y"), 0)
        self.assert_published(self.candidate, self.before)

    def test_version_already_published_by_hand(self):
        self.announced()
        self.expect(self.publish("y"), 0)
        self.forget_calls()
        self.closed(78, "difference", "already published")

    def test_departure_in_a_session(self):
        self.announced()
        self.nothing_leaves(3, lambda: self.depart(CLAUDECODE="1"))
        self.assertEqual(self.ended(), [])

    def test_departure_from_a_terminal(self):
        self.announced()
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        done = self.nothing_leaves(3, lambda: self.depart(stdin=slave))
        line, = done.all.strip().splitlines()
        self.assertRegex(line, r"\bpublish\b(?!_release)")
        self.assertEqual(self.ended(), [])


class OneSending(Departing):
    def waiting_publish(self):
        """publish, stopped at its question."""
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        process = subprocess.Popen([sys.executable, "-I", "-B", str(self.installed / COMMAND), "publish"], stdin=slave,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.environment())
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        shown, limit = b"", time.monotonic() + 60
        while b"(y / n)" not in shown:
            self.assertTrue(select.select([process.stdout], [], [], max(0, limit - time.monotonic()))[0], shown)
            chunk = os.read(process.stdout.fileno(), 4096)
            self.assertTrue(chunk, shown)
            shown += chunk
        return process

    def test_two_sendings_at_once(self):
        self.announced()
        self.waiting_publish()
        self.forget_calls()
        self.kept_open(78, "another sending")

    def test_publish_while_publish_waits(self):
        self.announced()
        self.waiting_publish()
        self.forget_calls()
        done = self.nothing_leaves(78, lambda: self.publish("y"))
        self.assertIn("another sending", done.all)
        self.assertNotIn("(y / n)", done.stdout)

    def test_former_sending_killed(self):
        self.announced()
        process = self.waiting_publish()
        process.kill()
        process.wait()
        self.leaves()

class DuringTheDeparture(Departing):
    """Review of the scheduled departure, F1, F2 and F5: what leaves is still what was announced, at the moment it leaves."""

    def while_building(self, *argv):
        self.world(hooks=[{"program": "build", "command": "build", "nth": 1, "do": "run", "argv": [str(a) for a in argv]}])

    def writing(self, path, text):
        code = "import sys; open(sys.argv[1], 'w', encoding='utf-8').write(sys.argv[2])"
        return sys.executable, "-I", "-B", "-c", code, path, text

    def moving_the_branch(self):
        return REAL_GIT, "-C", self.repo, "update-ref", f"refs/heads/{BRANCH}", self.start

    def test_announced_commit_no_longer_on_the_branch(self):
        self.announced()
        subprocess.run([str(a) for a in self.moving_the_branch()], check=True)
        self.closed(78, "difference", "branch")

    def test_branch_moved_back_during_the_build(self):
        self.announced()
        self.while_building(*self.moving_the_branch())
        self.closed(78, "difference", "branch")

    def test_review_changed_during_the_build(self):
        self.announced()
        self.while_building(*self.writing(self.review_file, self.review_line(blockers=1)))
        self.closed(78, "difference", "review")

    def test_trial_turned_red_during_the_build(self):
        self.announced()
        red = json.dumps({"commit": self.candidate, "edition": self.edition_sha(), "verdict": "red"})
        self.while_building(*self.writing(self.trial_file, red))
        self.closed(78, "difference", "trial")

    def test_record_written_again_with_a_reserve_during_the_build(self):
        self.announced()
        results = self.tmp / "results-again.json"
        results.write_text(json.dumps({"commit": self.candidate, "verdict": "green", "e2e_green": 12, "mac_replay": "green",
                                       "reserves": [{"text": "The proof is red", "visible": False}]}), encoding="utf-8")
        code = ("import os, subprocess, sys; os.unlink(sys.argv[1]); "
                "subprocess.run([sys.executable, '-I', '-B', sys.argv[2], 'record', '--results', sys.argv[3], "
                "'--edition', sys.argv[4]], check=True)")
        edition = self.edition(self.candidate)
        self.while_building(sys.executable, "-I", "-B", "-c", code, self.record_of(self.candidate), self.installed / COMMAND,
                            results, edition)
        self.closed(78, "difference", "record")

    def test_announced_again_during_the_build(self):
        self.announced()
        again = dict(self.facts("announced")[0], date=datetime.datetime.now().astimezone().isoformat(timespec="seconds"))
        code = "import sys; open(sys.argv[1], 'a', encoding='utf-8').write(sys.argv[2])"
        self.while_building(sys.executable, "-I", "-B", "-c", code, self.departures, json.dumps(again) + "\n")
        self.nothing_leaves(78)   # the new announcement has its own delay
        self.assertEqual(len(self.facts("announced")), 2)
        self.assertEqual(self.ended(), [])

    def test_list_changed_during_the_announcement(self):
        self.proven()
        changed = json.loads(self.release_file.read_text(encoding="utf-8"))
        changed["ships"] = ["Baskets", "Bells"]
        self.while_building(*self.writing(self.release_file, json.dumps(changed)))
        done = self.announce()
        self.world()
        if not self.facts("announced"):
            self.expect(done, 78)
            return
        self.expect(done, 0)
        if self.messages()[-1]["ships"] != changed["ships"]:   # told another list than the file holds: it cannot leave
            self.move_clock(hours=12)
            self.forget_calls()
            self.closed(78, "difference")


class AlreadySent(Departing):
    """F3, F4 after the sending, and F7: what reached the public repository is never told as not having left."""

    def test_pushed_and_not_finished_is_said_and_finished(self):
        faults = {"release not created": ({"github": "create fails"}, 15), "release not read back": ({"github": "release vanishes"}, 16),
                  "answer of the push lost": ({"push": "lost answer"}, 15)}
        for name, (world, code) in faults.items():
            with self.subTest(name):
                self.world_up()
                self.announced()
                self.world(**world)
                done = self.depart()
                self.expect(done, code)
                self.assertEqual(self.git(self.public_remote, "tag", "-l"), TAG)
                told = " | ".join(self.messages()[-1]["reasons"])
                self.assertIn("run again to finish", told)
                for text in (done.all, told):
                    self.assertNotIn("nothing leaves", text)
                self.assertEqual(self.ended(), [])
                self.world()
                self.expect(self.depart(), 0)
                self.assertEqual(len(self.public_pushes()), 1)
                self.assert_published(self.candidate, self.before)
                self.assertEqual(self.ended(), ["sent"])

    def test_end_not_writable_after_the_sending(self):
        self.announced()
        code = "import os, sys; os.chmod(sys.argv[1], 0o444)"
        self.world(hooks=[{"program": "github", "command": "release create", "nth": 1, "do": "run",
                           "argv": [sys.executable, "-I", "-B", "-c", code, str(self.departures)]}])
        done = self.depart()
        self.expect(done, 0)
        self.assertNotIn("nothing leaves", done.all)
        self.assertEqual([m["kind"] for m in self.messages() if m["kind"] == "refused"], [])
        self.assert_published(self.candidate, self.before)

    def test_stop_between_the_public_push_and_the_release(self):
        self.announced()
        self.world(hooks=[{"program": "git", "command": "push", "nth": 2, "do": "kill"}])
        self.assertEqual(self.depart().returncode, -9)
        self.world()
        self.expect(self.stop(), 78, ALREADY_PUBLIC)
        told = len(self.told())
        self.finished()
        self.assertIn(ALREADY_PUBLIC, json.dumps(self.messages()[told:]))

    def test_stop_during_the_public_push(self):
        self.announced()
        # the first push of depart is the private label: the stops have been read, the public repository holds nothing yet
        stop = [sys.executable, "-I", "-B", str(self.installed / COMMAND), "stop", TAG]
        self.world(hooks=[{"program": "git", "command": "push", "nth": 1, "do": "run", "argv": stop}])
        told = len(self.told())
        self.finished()
        self.assertEqual(len(self.facts("stopped")), 1)
        self.assertIn(ALREADY_PUBLIC, json.dumps(self.messages()[told:]))

    def test_late_stop_not_delivered(self):
        self.public_without_release()
        self.expect(self.stop(), 78, ALREADY_PUBLIC)
        self.world(tell=1)
        self.finished()
        self.world()
        told = len(self.told())
        self.depart()
        self.assertIn(ALREADY_PUBLIC, json.dumps(self.messages()[told:]))
        told = len(self.told())
        self.depart()
        self.assertEqual(len(self.told()), told)
        self.assertEqual(len(self.public_pushes()), 1)
        self.assert_published(self.candidate, self.before)

    def public_without_release(self):
        """depart pushed to the public repository, then the release could not be created."""
        self.announced()
        self.world(github="create fails")
        self.expect(self.depart(), 15)
        self.assertEqual(self.git(self.public_remote, "tag", "-l"), TAG)
        self.assertEqual(self.releases(), {})
        self.world()

    def finished(self):
        self.expect(self.depart(), 0)
        self.assertEqual(len(self.public_pushes()), 1)
        self.assert_published(self.candidate, self.before)
        self.assertEqual(self.ended(), ["sent"])

    def test_red_found_once_public_does_not_prevent_the_release(self):
        def listed_name():
            (self.fakes / "names.txt").write_text("BIKES\n", encoding="utf-8")

        def defect():
            self.note("defect", "--number", "1", "--point", "1", "--commit", self.candidate)
        for name, spoil in {"a check turns red": listed_name, "a defect is noted": defect}.items():
            with self.subTest(name):
                self.world_up()
                self.public_without_release()
                spoil()
                self.finished()

    def test_evidence_changed_once_public_does_not_prevent_the_release(self):
        changes = {"review changed": lambda: self.write_review(self.review_line(blockers=1)),
                   "review removed": lambda: self.review_file.unlink(),
                   "trial turned red": lambda: self.write_trial(verdict="red"),
                   "trial removed": lambda: self.trial_file.unlink()}
        for name, change in changes.items():
            with self.subTest(name):
                self.world_up()
                self.public_without_release()
                change()
                self.finished()

    def test_release_file_changed_once_public_leaves_the_release_to_the_author(self):
        self.public_without_release()
        self.write_release(ships=["Baskets", "Bells"])
        (self.fakes / "told.jsonl").unlink()
        done = self.depart()
        self.assertNotEqual(done.returncode, 0, done.all)
        self.assertEqual(self.releases(), {})   # nothing is created from the changed text
        self.assertEqual(len(self.public_pushes()), 1)
        told = self.reasons().lower()
        for part in ("public", "release", "missing", "by hand"):
            self.assertIn(part, told)
        self.assertRegex(told, r"\bpublish\b(?!_release)")
        for text in (done.all, told):
            self.assertNotIn("nothing leaves", text)

    def test_end_not_written_is_recorded_at_the_next_run_without_a_refusal(self):
        self.announced()
        code = "import os, sys; os.chmod(sys.argv[1], 0o444)"
        self.world(hooks=[{"program": "github", "command": "release create", "nth": 1, "do": "run",
                           "argv": [sys.executable, "-I", "-B", "-c", code, str(self.departures)]}])
        self.expect(self.depart(), 0)
        self.assertEqual(self.ended(), [])   # the case under test: the end could not be written
        self.departures.chmod(0o644)
        self.world()
        outside = self.outside_state()
        done = self.depart()
        self.expect(done, 0)
        self.assertEqual(self.refusals(), [])
        self.assertNotIn("already published", done.all)
        self.assertEqual(self.ended(), ["sent"])
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(len(self.public_pushes()), 1)


class AlwaysTold(Departing):
    """F4, F6 and F8: the author is reached whatever fails."""

    def told_and_nothing_sent(self):
        outside = self.outside_state()
        done = self.depart()
        self.assertIn(done.returncode, (15, 78), done.all)
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(self.public_pushes(), [])
        self.assertNotIn("Traceback", done.all)
        self.assertEqual(len(self.refusals()), 1, done.all)
        self.assertTrue(self.refusals()[0]["reasons"])

    def test_journal_not_writable(self):
        self.announced()
        (self.installed / "journal.tsv").chmod(0o444)
        self.told_and_nothing_sent()

    def test_announcements_not_writable(self):
        self.announced()
        self.departures.chmod(0o444)
        self.told_and_nothing_sent()

    def test_end_of_an_announcement_is_told_until_it_is_delivered(self):
        def red():
            (self.fakes / "names.txt").write_text("BIKES\n", encoding="utf-8")

        def green_again():
            (self.fakes / "names.txt").write_text("Listedperson\n", encoding="utf-8")
        whole = self.review_line
        cases = {"red": (red, green_again, 13, "whole-bike-check"),
                 "stop": (lambda: self.expect(self.stop(), 0), lambda: None, 78, "stop"),
                 "difference": (lambda: self.write_review(whole(blockers=1)), self.write_review, 78, "review")}
        for name, (spoil, restore, code, reason) in cases.items():
            with self.subTest(name):
                self.world_up()
                self.announced()
                spoil()
                self.world(tell=1)
                self.nothing_leaves(code)
                restore()   # the version still does not leave
                for tell in (1, 0):
                    self.world(tell=tell)
                    told, outside = len(self.told()), self.outside_state()
                    self.assertNotEqual(self.depart().returncode, 0)
                    self.assertEqual(self.outside_state(), outside)
                    self.assertEqual(len(self.told()), told + 1)
                    self.assertIn(reason, " | ".join(self.messages()[-1]["reasons"]))
                told = len(self.told())
                self.nothing_leaves(78)
                self.assertEqual(len(self.told()), told)   # delivered once: nothing more

    def impatient_depart(self):
        script = self.fakes / "impatient.py"
        script.write_text(IMPATIENT, encoding="utf-8")
        return self.python(script, self.installed / COMMAND)

    def test_hung_reading_of_the_public_repository(self):
        self.announced()
        self.world(hang="ls-remote")
        self.nothing_leaves(78, self.impatient_depart)
        self.assertIn("not verified", self.reasons())
        self.assertEqual(self.ended(), [])
        self.world()
        self.leaves()   # not refused for a sending in progress

    def test_hung_push_to_the_public_repository(self):
        self.announced()
        self.world(hang="push")
        done = self.impatient_depart()
        self.expect(done, 15)
        self.assertEqual(self.git(self.public_remote, "tag", "-l"), "")
        told = self.reasons()
        self.assertIn("may be public", told)
        for text in (done.all, told):
            self.assertNotIn("nothing is public", text)
            self.assertNotIn("nothing leaves", text)
        self.assertEqual(self.ended(), [])
        self.world()
        self.leaves()
        self.assertEqual(len(self.facts("announced")), 1)

    def test_hung_push_received_by_the_public_repository(self):
        self.announced()
        self.world(hang_after="push")
        done = self.impatient_depart()
        self.expect(done, 15)
        self.assertEqual(self.git(self.public_remote, "tag", "-l"), TAG)
        self.assertIn("may be public", self.reasons())
        self.assertEqual(self.ended(), [])
        self.world()
        self.expect(self.depart(), 0)
        self.assertEqual(len(self.public_pushes()), 1)
        self.assert_published(self.candidate, self.before)
        self.assertEqual(self.ended(), ["sent"])

    def test_hung_push_to_the_private_repository(self):
        for received in ("before", "after"):
            with self.subTest(hung=received):
                self.world_up()
                (self.fakes / "told.jsonl").unlink(missing_ok=True)
                self.announced()
                self.world(hang_private=received)
                done = self.impatient_depart()
                self.expect(done, 15)
                self.assertEqual(self.public_pushes(), [])
                self.assertEqual(self.git(self.public_remote, "tag", "-l"), "")
                self.assertEqual(len(self.refusals()), 1, done.all)
                self.assertEqual(self.ended(), [])
                self.world()
                self.leaves()
                self.assertEqual(len(self.facts("announced")), 1)

    def test_hung_connection_before_the_release_is_finished(self):
        self.announced()
        self.world(github="create fails")
        self.expect(self.depart(), 15)
        self.world()
        self.expect(self.stop(), 78)
        (self.fakes / "told.jsonl").unlink()
        self.world(hang="ls-remote")
        self.expect(self.impatient_depart(), 78)
        self.assertEqual(self.releases(), {})
        (message,) = self.refusals()
        said = json.dumps(message)
        self.assertIn("not verified", said)
        self.assertIn("may be public", said)
        self.assertNotIn("stop is recorded", said)   # the stop is not judged
        self.assertNotIn(ALREADY_PUBLIC, said)
        self.assertEqual(self.ended(), [])

    def test_hung_connection_after_the_release(self):
        self.announced()
        silent = ("import json, sys; from pathlib import Path; path = Path(sys.argv[1]); "
                  "state = json.loads(path.read_text(encoding='utf-8')); state['hang'] = 'ls-remote'; "
                  "path.write_text(json.dumps(state), encoding='utf-8')")
        self.world(hooks=[{"program": "github", "command": "release create", "nth": 1, "do": "run",
                           "argv": [sys.executable, "-I", "-B", "-c", silent, str(self.fakes / "world.json")]}])
        self.expect(self.impatient_depart(), 16)
        self.assertIn("public reading fails", self.reasons())
        self.assertEqual(self.ended(), [])
        self.world()
        self.expect(self.depart(), 0)
        self.assertEqual(len(self.public_pushes()), 1)
        self.assertEqual(len(self.calls("github", "release create")), 1)
        self.assert_published(self.candidate, self.before)
        self.assertEqual(self.ended(), ["sent"])

    def limits_of(self, *args, **options):
        """The (git command, time limit) of each network call made by one command of the tool."""
        script, seen = self.fakes / "limits.py", self.fakes / "limits.jsonl"
        script.write_text(LIMITS, encoding="utf-8")
        seen.write_text("", encoding="utf-8")
        done = self.python(script, self.installed / COMMAND, seen, *args, **options)
        return done, [json.loads(line) for line in seen.read_text(encoding="utf-8").splitlines()]

    def test_the_departure_limits_each_network_git_call_to_120_seconds(self):
        self.announced()
        done, limits = self.limits_of("depart")
        self.expect(done, 0)
        self.assertEqual({command for command, _ in limits}, {"push", "ls-remote"})
        self.assertEqual({limit for _, limit in limits}, {120})

    def test_no_limit_outside_the_departure(self):
        self.proven()
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        os.write(master, b"y\n")
        commands = {"announce": (("announce", "--audit", self.review_file, "--trial", self.trial_file), {}),
                    "stop": (("stop", TAG), {}), "publish": (("publish",), {"stdin": slave})}
        for name, (args, options) in commands.items():
            with self.subTest(name):
                done, limits = self.limits_of(*args, **options)
                self.expect(done, 0)
                self.assertTrue(limits)
                self.assertEqual({limit for _, limit in limits}, {None})


if __name__ == "__main__":
    unittest.main()
