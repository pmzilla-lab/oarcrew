"""The start by the last delivered ticket and the kept "y" (R-1183): trigger, departure.wait_for_y, publish on a version told as ready.
One test per scenario of the four requirements of the spec, named after it.

    python3 -I -B -m unittest discover -s tests/publish_release -q

The ticket export has the form that ticket_life.py reads; the programs that print it and that prepare are fakes, the data invented.
"""
import datetime
import json
import os
import pty
import select
import subprocess
import sys
import time
import unittest
from pathlib import Path

from release_case import COMMAND, TAG
from test_scheduled_publication import Departing

LAST_PASS = "refs/ticket-life/last-green-pass"
READY = "ready, waits for your y"

# Prints the ticket export of the project.
TICKETS = '''import sys
from pathlib import Path
root = Path(sys.argv[0]).resolve().parent
with open(root / "read.jsonl", "a", encoding="utf-8") as sink:
    sink.write("read\\n")
path = root / "tickets.json"
if not path.exists():
    sys.exit(1)
print(path.read_text(encoding="utf-8"))
'''

# The preparation of the project: keeps each call, then writes the review of the audit and the result of the trial.
PREPARE = '''import json, os, signal, sys, time
from pathlib import Path
root = Path(sys.argv[0]).resolve().parent
commit, audit, trial = sys.argv[1:]
mode = json.loads((root / "world.json").read_text(encoding="utf-8")).get("prepare")
with open(root / "prepared.jsonl", "a", encoding="utf-8") as sink:
    sink.write(json.dumps({"commit": commit, "audit": audit, "trial": trial}) + "\\n")
if mode == "fails":
    sys.exit(1)
if mode == "slow":
    time.sleep(60)
if mode == "kill":
    os.kill(os.getppid(), signal.SIGKILL)
    sys.exit(1)
if mode == "writes nothing":
    sys.exit(0)
if mode == "wait":
    for _ in range(600):
        if (root / "go").exists():
            break
        time.sleep(0.1)
if mode == "reopens":
    path = root / "tickets.json"
    export = json.loads(path.read_text(encoding="utf-8"))
    for issue in export["issues"]:
        if issue["number"] == 7015:
            issue.update(state="open", status="Code", reopened_at="2026-12-30T10:00:00Z")
    path.write_text(json.dumps(export), encoding="utf-8")
editions = json.loads((root / "editions.json").read_text(encoding="utf-8"))
Path(audit).write_text(f"revue : forme=code ; sommet={commit} ; verdict=passe ; bloquants=0\\n", encoding="utf-8")
verdict = "red" if mode == "red trial" else "green"
Path(trial).write_text(json.dumps({"commit": commit, "edition": editions[commit], "verdict": verdict}), encoding="utf-8")
'''


def ticket(number, status="Delivered", state="closed", release="Alpha", parent=None, reopened=None, comments=()):
    """One ticket of the export. Ticket 7015 is the R-15 of the spec."""
    return {"number": number, "title": f"R-{number} Saddle height", "state": state, "status": status, "parent": parent,
            "milestone": {"title": release} if release else None, "rank": None, "expected": None, "comments": list(comments),
            "reopened_at": reopened, "status_changed_at": "2026-12-29T10:00:00Z", "blocked_by": []}


def done_tickets():
    return [ticket(7012), ticket(7015)]


def reopened(**changes):
    return ticket(7015, **{"status": "Code", "state": "open", "reopened": "2026-12-30T10:00:00Z", **changes})


def added(**changes):
    return ticket(7020, **{"status": "To do", "state": "open", **changes})


class Triggered(Departing):
    def world_up(self):
        super().world_up()
        for name, source in (("tickets", TICKETS), ("prepare", PREPARE)):
            program = self.fakes / name
            program.write_text(f"#!{sys.executable} -B\n" + source, encoding="utf-8")
            program.chmod(0o755)

    # --- Fixtures ---

    def trigger_block(self, time_limit=20, **changes):
        words = [str(self.fakes / "prepare"), "{commit}", "{audit}", "{trial}"]
        return {"read_command": [str(self.fakes / "tickets")], "prepare": {"command": words, "time_limit": time_limit}, **changes}

    def departure_block(self, wait=None, **changes):
        block = self.block(trigger=self.trigger_block(**changes))
        return block if wait is None else {**block, "wait_for_y": wait}

    def tickets(self, *issues, current="Alpha"):
        releases = [{"title": "Alpha", "current": current == "Alpha", "published": False},
                    {"title": "Beta", "current": current == "Beta", "published": False}]
        (self.fakes / "tickets.json").write_text(json.dumps({"issues": list(issues), "releases": releases}), encoding="utf-8")

    def tickets_down(self):
        (self.fakes / "tickets.json").unlink()

    def green_pass(self, commit):
        self.git(self.repo, "update-ref", LAST_PASS, commit)

    def editions(self, commit):
        path = self.fakes / "editions.json"
        known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        (record,) = self.records.glob(f"{commit}-*.json")
        known[commit] = json.loads(record.read_text(encoding="utf-8"))["edition"]["sha256"]
        path.write_text(json.dumps(known), encoding="utf-8")

    def complete(self, wait=None, block=None):
        """A candidate green everywhere, its green pass noted, and every ticket of the release delivered."""
        self.proven(block=self.departure_block(wait) if block is None else block)
        self.editions(self.candidate)
        self.green_pass(self.candidate)
        self.tickets(*done_tickets())

    def later_pass(self):
        """A more recent commit, publishable, with its green pass."""
        later = self.commit({"app/bikes.py": "BIKES = 5\n"})
        self.review(self.candidate, later)
        self.record(later)
        self.audit(later)
        self.editions(later)
        self.green_pass(later)
        return later

    def announced_by_trigger(self, wait=None):
        """Complete, announced by trigger, the delay passed."""
        self.complete(wait)
        self.expect(self.trigger(), 0)
        self.move_clock(hours=12)
        self.forget()

    def forget(self):
        self.forget_calls()
        (self.fakes / "told.jsonl").unlink(missing_ok=True)

    # --- Commands and what is seen ---

    def announced_by_hand_again(self):
        """announce by hand on a tag trigger announced: refused with nothing written, or accepted. True when accepted."""
        before, outside = self.facts("announced"), self.outside_state()
        done = self.announce()
        self.assertIn(done.returncode, (0, 78), done.all)
        self.assertNotIn("Traceback", done.all)
        self.assertEqual(self.outside_state(), outside)
        if done.returncode == 78:
            self.assertEqual(self.facts("announced"), before)
        return done.returncode == 0

    def changes_of_the_release(self):
        """(name, ticket that holds the version, what happens to the tickets)."""
        return (("added", 7020, lambda: self.tickets(*done_tickets(), added())),
                ("reopened", 7015, lambda: self.tickets(ticket(7012), reopened())),
                ("reopened and delivered again", 7015,
                 lambda: self.tickets(ticket(7012), ticket(7015, reopened="2026-12-30T10:00:00Z"))))

    def fresh_world(self):
        self.world_up()
        (self.fakes / "prepared.jsonl").unlink(missing_ok=True)
        self.forget()

    def trigger(self, **options):
        """trigger never sends anything, whatever it finds."""
        outside = self.outside_state()
        done = self.tool("trigger", **options)
        self.assertEqual(self.outside_state(), outside, done.all)
        self.assertEqual(self.public_pushes(), [])
        self.assertNotIn("Traceback", done.all)
        return done

    def prepared(self):
        path = self.fakes / "prepared.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def prepared_commits(self):
        return [call["commit"] for call in self.prepared()]

    def reads(self):
        path = self.fakes / "read.jsonl"
        return len(path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0

    def said(self):
        return json.dumps(self.messages())

    def assert_ticket_named(self, number, text):
        self.assertRegex(text, rf"(?<![0-9a-f]){number}(?![0-9a-f])")
        self.assertNotIn("Saddle height", text)   # ticket numbers, never titles

    def journal_gains_one_line(self, call, code):
        before = len(self.journal_lines())
        done = call()
        self.expect(done, code)
        lines = self.journal_lines()
        self.assertEqual(len(lines), before + 1, done.all)
        return lines[-1]

    def started(self, *args):
        """A command left running, its input a terminal for publish."""
        stdin, master = subprocess.DEVNULL, None
        if args == ("publish",):
            master, stdin = pty.openpty()
            self.addCleanup(os.close, master)
            self.addCleanup(os.close, stdin)
        process = subprocess.Popen([sys.executable, "-I", "-B", str(self.installed / COMMAND), *args], env=self.environment(),
                                   stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process, master

    def ready_now(self):
        """Told as ready by trigger."""
        self.complete(wait=True)
        self.expect(self.trigger(), 0)
        self.forget()

    def refused_before_the_question(self):
        outside = self.outside_state()
        done = self.publish()
        self.expect(done, 78)
        self.assertNotIn("Publish?", done.all)
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(self.public_pushes(), [])
        return done

    def sent_by_the_y(self):
        """(what is printed before the question) of a publish answered "y" that sends the announced commit."""
        done = self.publish()
        self.expect(done, 0)
        self.assertIn("Publish?", done.all)
        self.assert_published(self.candidate, self.before)
        return done.all.split("Publish?")[0]


class TheLastDeliveredTicket(Triggered):
    def test_last_ticket_delivered(self):
        self.complete()
        self.expect(self.trigger(), 0)
        self.assertEqual(self.prepared_commits(), [self.candidate])
        (line,), (message,) = self.facts("announced"), self.messages()
        self.assertEqual((line["tag"], line["commit"], message["kind"]), (TAG, self.candidate, "announcement"))
        gap = datetime.datetime.fromisoformat(message["departs_from"]) - datetime.datetime.fromisoformat(line["date"])
        self.assertLessEqual(abs(gap - datetime.timedelta(hours=12)), datetime.timedelta(seconds=5))

    def test_one_ticket_left(self):
        self.complete()
        left = {"in review": ("Review", "open"), "waiting": ("Waiting", "open"), "closed with neither": (None, "closed")}
        for name, (status, state) in left.items():
            with self.subTest(name):
                self.tickets(ticket(7012), ticket(7015, status=status, state=state))
                line = self.journal_gains_one_line(self.trigger, 78)
                self.assert_ticket_named(7015, line)
                self.assertEqual((self.prepared(), self.told()), ([], []))

    def test_ticket_dropped(self):
        self.complete()
        self.tickets(ticket(7012), ticket(7015, status="Dropped"))
        self.expect(self.trigger(), 0)
        self.assertEqual(self.prepared_commits(), [self.candidate])

    def test_status_names_of_the_settings_are_used(self):
        names = {"delivered": "Shipped", "dropped": "Given up"}
        self.complete(block=self.departure_block(statuses=names))
        self.tickets(ticket(7012), ticket(7015))   # "Delivered" is not the name of this project
        self.expect(self.trigger(), 78)
        self.assertEqual(self.prepared(), [])
        self.tickets(ticket(7012, status="Shipped"), ticket(7015, status="Given up"))
        self.expect(self.trigger(), 0)

    def test_open_sub_ticket(self):
        self.complete()
        self.tickets(*done_tickets(), ticket(7099, status="Code", state="open", release=None, parent=7015))
        self.expect(self.trigger(), 78)
        self.assertEqual(self.prepared(), [])

    def test_empty_release(self):
        self.complete()
        cases = {"no ticket": ([], "Alpha"), "only dropped": ([ticket(7012, status="Dropped")], "Alpha"),
                 "none current": (done_tickets(), None)}
        for name, (issues, current) in cases.items():
            with self.subTest(name):
                self.tickets(*issues, current=current)
                line = self.journal_gains_one_line(self.trigger, 78)
                self.assertRegex(line.lower(), r"release|ticket")
                self.assertEqual((self.prepared(), self.told()), ([], []))

    def test_trigger_run_again(self):
        self.complete()
        self.expect(self.trigger(), 0)
        first = self.facts("announced")
        for name, change in {"same pass": lambda: None, "a more recent pass": self.later_pass}.items():
            with self.subTest(name):
                change()
                self.expect(self.trigger(), 0)
                self.assertEqual(len(self.prepared()), 1)
                self.assertEqual(self.facts("announced"), first)
                self.assertEqual(len(self.told()), 1)

    def test_two_triggers_at_once(self):
        self.complete()
        self.world(prepare="wait")
        first, _ = self.started("trigger")
        until = time.monotonic() + 30
        while not self.prepared() and first.poll() is None and time.monotonic() < until:
            time.sleep(0.05)
        self.assertEqual(len(self.prepared()), 1, first.poll())
        reads = self.reads()
        self.journal_gains_one_line(self.trigger, 78)
        self.assertEqual((len(self.prepared()), self.told(), self.reads()), (1, [], reads))
        (self.fakes / "go").touch()
        out = first.communicate(timeout=60)[0]
        self.assertEqual(first.returncode, 0, out)
        self.assertEqual(len(self.facts("announced")), 1)

    def test_trigger_cut(self):
        self.complete()
        self.world(prepare="kill")
        self.assertEqual(self.trigger().returncode, -9)
        self.world()
        self.expect(self.trigger(), 0)
        self.assertEqual(self.prepared_commits(), [self.candidate, self.candidate])
        self.assertEqual(len(self.facts("announced")), 1)

    def test_preparation_red(self):
        cases = {"another code": ("fails", ()), "too slow": ("slow", ()), "trial red": ("red trial", ("trial",)),
                 "proofs missing": ("writes nothing", ("audit", "trial"))}
        for name, (mode, reasons) in cases.items():
            with self.subTest(name):
                self.world_up()
                self.forget()
                (self.fakes / "prepared.jsonl").unlink(missing_ok=True)
                self.complete(block=self.departure_block(time_limit=2 if mode == "slow" else 20))
                self.world(prepare=mode)
                self.expect(self.trigger(), 78)
                self.assertEqual((len(self.prepared()), self.facts("announced")), (1, []))
                (message,) = self.messages()
                self.assertEqual(message["kind"], "not_ready")
                self.assertTrue(message["reasons"])
                for reason in reasons:
                    self.assertIn(reason, " | ".join(message["reasons"]))

    def failed_preparation(self, tell=0):
        self.complete()
        self.world(prepare="fails", tell=tell)
        self.expect(self.trigger(), 78)

    def test_red_not_corrected(self):
        self.failed_preparation()
        told = len(self.told())
        self.assertEqual(told, 1)
        self.expect(self.trigger(), 78)
        self.assertEqual((len(self.prepared()), len(self.told())), (1, told))

    def test_red_corrected_by_a_new_pass(self):
        self.failed_preparation()
        later = self.later_pass()
        self.world()
        self.expect(self.trigger(), 0)
        self.assertEqual(self.prepared_commits(), [self.candidate, later])
        self.assertEqual([line["commit"] for line in self.facts("announced")], [later])

    def test_obstacle_at_the_announcement(self):
        for name, obstacle in {"public repository unreadable": {"github": "down"}, "tell fails": {"tell": 1}}.items():
            with self.subTest(name):
                self.world_up()
                (self.fakes / "prepared.jsonl").unlink(missing_ok=True)
                self.complete()
                self.world(**obstacle)
                self.expect(self.trigger(), 78)
                self.assertEqual(self.facts("announced"), [])
                self.world()
                self.expect(self.trigger(), 0)
                self.assertEqual((len(self.facts("announced")), len(self.prepared())), (1, 1))

    def test_failure_not_delivered(self):
        self.failed_preparation(tell=1)
        self.world()
        self.forget()
        self.trigger()
        (message,) = self.messages()
        self.assertEqual(message["kind"], "not_ready")
        self.assertTrue(message["reasons"])
        self.trigger()
        self.assertEqual((len(self.messages()), len(self.prepared())), (1, 1))

    def test_tickets_not_readable(self):
        self.complete()
        self.tickets_down()
        for _ in range(2):
            self.expect(self.trigger(), 78)
        self.assertEqual(self.prepared(), [])
        (message,) = self.messages()
        self.assertIn("ticket", " | ".join(message["reasons"]))

    def test_no_green_pass_known(self):
        self.complete()
        self.git(self.repo, "update-ref", "-d", LAST_PASS)
        for _ in range(2):
            self.expect(self.trigger(), 78)
        self.assertEqual(self.prepared(), [])
        (message,) = self.messages()
        self.assertIn("green pass", " | ".join(message["reasons"]))

    def test_stopped_version(self):
        self.complete()
        self.expect(self.stop(), 0)
        self.expect(self.trigger(), 78)
        self.assertEqual((self.prepared(), self.facts("announced")), ([], []))

    def test_trigger_in_a_session_or_from_a_terminal(self):
        self.complete()
        self.expect(self.trigger(CLAUDECODE="1"), 3)
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        self.expect(self.trigger(stdin=slave), 3)
        self.assertEqual((self.prepared(), self.facts("announced")), ([], []))

    def test_no_trigger_declared(self):
        self.proven()
        done = self.trigger()
        self.expect(done, 4)
        line, = done.all.strip().splitlines()
        self.assertIn("trigger", line)
        self.assertIn("not set", line)
        self.expect(self.announce(), 0)
        self.move_clock(hours=12)
        self.leaves()
        self.expect(self.stop(), 78)
        self.assertEqual(self.reads(), 0)

    def test_wrong_trigger_block(self):
        self.expect(self.try_lay(self.settings(departure=self.departure_block()), self.tmp / "right"), 0)
        whole = self.trigger_block()
        wrong = {"no-read-command": {"prepare": whole["prepare"]}, "no-prepare": {"read_command": whole["read_command"]},
                 "unknown-key": {**whole, "surprise": 1}}
        for name, block in wrong.items():
            with self.subTest(name):
                done = self.try_lay(self.settings(departure=self.block(trigger=block)), self.tmp / name)
                self.expect(done, 4, "departure.trigger")
                self.assertFalse((self.tmp / name).exists())


class NoLongerComplete(Triggered):
    def test_ticket_reopened_during_the_preparation(self):
        self.complete()
        self.world(prepare="reopens")
        self.expect(self.trigger(), 78)
        self.assertEqual(self.facts("announced"), [])
        self.assert_ticket_named(7015, self.said())

    def held_back(self):
        self.closed(78, "difference")
        self.assert_ticket_named(7015, self.reasons())

    def test_ticket_reopened_after_the_announcement(self):
        self.announced_by_trigger()
        self.tickets(ticket(7012), reopened())
        self.held_back()

    def test_ticket_added_after_the_announcement(self):
        for name, comments in {"no reason": (), "a reason written": ("Blocking: the brake fails.",)}.items():
            with self.subTest(name):
                self.world_up()
                self.forget()
                self.announced_by_trigger()
                self.tickets(*done_tickets(), added(comments=comments))
                self.closed(78, "difference")
                self.assert_ticket_named(7020, self.reasons())
                self.assertIn("added since the preparation started", self.reasons())

    def test_ticket_added_as_dropped(self):
        self.announced_by_trigger()
        self.tickets(*done_tickets(), ticket(7020, status="Dropped"))
        self.leaves()

    def test_reopened_and_delivered_again_unseen(self):
        self.announced_by_trigger()
        later = self.later_pass()
        self.tickets(ticket(7012), ticket(7015, reopened="2026-12-30T10:00:00Z"))
        self.forget_calls()
        self.held_back()
        self.expect(self.trigger(), 0)
        self.assertEqual(self.prepared_commits()[1:], [later])
        self.forget_calls()
        self.nothing_leaves(78)
        self.move_clock(hours=11, minutes=59)
        self.nothing_leaves(78)
        self.move_clock(hours=12)
        self.expect(self.depart(), 0)
        self.assert_published(later, self.before)

    def test_complete_again(self):
        again = {"delivered again": lambda: self.tickets(ticket(7012), ticket(7015, reopened="2026-12-30T10:00:00Z")),
                 "moved to another release": lambda: self.tickets(ticket(7012), reopened(release="Beta"))}
        for name, settle in again.items():
            with self.subTest(name):
                self.world_up()
                (self.fakes / "prepared.jsonl").unlink(missing_ok=True)
                self.forget()
                self.announced_by_trigger()
                self.tickets(ticket(7012), reopened())
                self.nothing_leaves(78)
                settle()
                self.expect(self.trigger(), 0)
                first, second = self.prepared()
                self.assertEqual((first["commit"], second["commit"]), (self.candidate, self.candidate))
                self.assertNotEqual((first["audit"], first["trial"]), (second["audit"], second["trial"]))
                self.assertNotIn(second["audit"], (first["audit"], first["trial"]))
                self.assertEqual(len(self.facts("announced")), 2)
                self.nothing_leaves(78)   # a whole new delay

    def test_complete_again_the_former_proofs_are_not_used(self):
        self.announced_by_trigger()
        self.tickets(ticket(7012), reopened())
        self.nothing_leaves(78)
        self.tickets(*done_tickets())
        self.world(prepare="writes nothing")
        self.expect(self.trigger(), 78)
        self.assertEqual((len(self.prepared()), len(self.facts("announced"))), (2, 1))

    def test_tickets_not_readable_at_the_departure(self):
        self.announced_by_trigger()
        self.tickets_down()
        self.kept_open(78, "ticket")

    def test_ticket_reopened_once_public(self):
        self.announced_by_trigger()
        self.world(github="create fails")
        self.expect(self.depart(), 15)
        self.world()
        self.tickets(ticket(7012), reopened())
        self.expect(self.depart(), 0)
        self.assertEqual(len(self.public_pushes()), 1)
        self.assert_published(self.candidate, self.before)
        self.assertEqual(self.ended(), ["sent"])

    def held_after_the_hand_announce(self, number):
        accepted = self.announced_by_hand_again()
        self.move_clock(hours=12)
        self.forget()
        self.nothing_leaves(78)
        if accepted:   # an accepted announcement is held by the same ticket, and the author is told which
            self.assert_ticket_named(number, self.reasons())

    def test_hand_announce_after_trigger_keeps_the_ticket_hold(self):
        for name, number, change in self.changes_of_the_release():
            with self.subTest(name):
                self.fresh_world()
                self.announced_by_trigger()
                change()
                self.held_after_the_hand_announce(number)

    def test_hand_announce_after_an_announcement_ended_for_a_ticket_keeps_the_hold(self):
        for name, number, change in self.changes_of_the_release()[:2]:
            with self.subTest(name):
                self.fresh_world()
                self.announced_by_trigger()
                change()
                self.nothing_leaves(78)
                self.assertEqual(self.ended(), ["difference"])
                self.held_after_the_hand_announce(number)

    def test_ticket_changed_after_a_hand_announce_that_follows_trigger_holds_the_version(self):
        for name, number, change in self.changes_of_the_release():
            with self.subTest(name):
                self.fresh_world()
                self.announced_by_trigger()
                accepted = self.announced_by_hand_again()
                change()
                self.move_clock(hours=12)
                self.forget()
                self.nothing_leaves(78)
                if accepted:
                    self.assert_ticket_named(number, self.reasons())

    def test_announced_by_hand(self):
        self.complete()
        self.expect(self.announce(), 0)
        self.move_clock(hours=12)
        self.tickets(ticket(7012), reopened())
        self.forget_calls()
        self.leaves()


class KeptY(Triggered):
    def assert_ready_message(self, output):
        (message,) = self.messages()
        self.assertEqual((message["kind"], message["tag"], message["departs_from"]), ("ready", TAG, None))
        self.assertTrue(self.candidate.startswith(message["commit"]) and len(message["commit"]) >= 7, message["commit"])
        self.assertIn(f"{COMMAND} publish", message["publish"])
        self.assertIn(f"stop {TAG}", message["stop"])
        self.assertIn(READY, output + json.dumps(message))
        self.assertEqual([line["commit"] for line in self.facts("announced")], [self.candidate])

    def test_ready_waits_for_the_y(self):
        self.complete(wait=True)
        done = self.trigger()
        self.expect(done, 0)
        self.assertEqual(self.prepared_commits(), [self.candidate])
        self.assert_ready_message(done.all)

    def test_ready_announced_by_hand(self):
        self.complete(wait=True)
        outside = self.outside_state()
        done = self.announce()
        self.expect(done, 0)
        self.assertEqual(self.outside_state(), outside)
        self.assert_ready_message(done.all)

    def test_departure_while_the_y_is_awaited(self):
        self.announced_by_trigger(wait=True)
        done = self.nothing_leaves(4)
        line, = done.all.strip().splitlines()
        self.assertRegex(line, r'\by\b')
        self.assertEqual((self.told(), self.ended(), len(self.facts("announced"))), ([], [], 1))

    def test_ready_version_published(self):
        for name, newer in {"same pass": False, "a more recent pass": True}.items():
            with self.subTest(name):
                self.world_up()
                (self.fakes / "prepared.jsonl").unlink(missing_ok=True)
                self.ready_now()
                self.expect(self.publish(), 0)
                if newer:
                    self.later_pass()
                self.forget()
                self.expect(self.trigger(), 0)
                self.assertEqual((self.ended(), len(self.prepared()), self.told()), (["sent"], 1, []))

    def no_longer_ready(self, number):
        self.expect(self.trigger(), 78)
        said = self.said()
        self.assert_ticket_named(number, said)
        self.assertIn("no longer ready", said)
        self.assertEqual((self.ended(), len(self.prepared())), (["difference"], 1))

    def test_ready_version_no_longer_complete(self):
        cases = {"reopened": (lambda: self.tickets(ticket(7012), reopened()), 7015),
                 "added": (lambda: self.tickets(*done_tickets(), added()), 7020)}
        for name, (change, number) in cases.items():
            with self.subTest(name):
                self.world_up()
                (self.fakes / "prepared.jsonl").unlink(missing_ok=True)
                self.ready_now()
                change()
                self.no_longer_ready(number)

    def test_ready_version_stopped(self):
        self.ready_now()
        self.expect(self.stop(), 0)
        self.expect(self.trigger(), 78)
        self.assertIn("stop", " | ".join(reason for m in self.messages() for reason in m["reasons"]))
        self.assertEqual((self.ended(), len(self.prepared())), (["stop"], 1))

    def test_ready_version_with_the_public_repository_unreadable(self):
        self.ready_now()
        away = self.tmp / "public.away"
        self.public_remote.rename(away)
        before = len(self.journal_lines())
        done = self.tool("trigger")
        away.rename(self.public_remote)
        self.expect(done, 78)
        self.assertEqual(len(self.journal_lines()), before + 1, done.all)
        self.assertEqual((self.ended(), len(self.prepared()), self.told()), ([], 1, []))

    def test_key_left_out(self):
        for name, wait in {"left out": None, "false": False}.items():
            with self.subTest(name):
                self.world_up()
                self.announced_by_trigger(wait=wait)
                self.leaves()

    def test_key_changed_after_the_announcement(self):
        for name, before, after in (("removed, then depart", True, None), ("added, then trigger", None, True)):
            with self.subTest(name):
                self.world_up()
                self.forget()
                self.announced_by_trigger(wait=before)
                self.lay(self.tmp / "installed-again", departure=self.departure_block(after))
                outside = self.outside_state()
                self.expect(self.trigger() if after else self.depart(), 78)
                self.assertEqual(self.outside_state(), outside)
                self.assertIn("laid", " | ".join(reason for m in self.messages() for reason in m["reasons"]))
                self.assertEqual(self.ended(), ["difference"])

    def test_wrong_value_of_the_key(self):
        self.expect(self.try_lay(self.settings(departure={**self.block(), "wait_for_y": True}), self.tmp / "right"), 0)
        for name, value in {"text": "true", "number": 1, "null": None}.items():
            with self.subTest(name):
                done = self.try_lay(self.settings(departure={**self.block(), "wait_for_y": value}), self.tmp / name)
                self.expect(done, 4, "departure.wait_for_y")
                self.assertFalse((self.tmp / name).exists())


class TheYSendsTheReadyVersion(Triggered):
    def test_the_y_sends_the_announced_commit(self):
        self.ready_now()
        self.assertIn(self.candidate[:7], self.sent_by_the_y())

    def test_later_green_commit_at_the_y(self):
        self.ready_now()
        later = self.later_pass()
        before_question = self.sent_by_the_y()
        (line,) = [line for line in before_question.splitlines() if later[:7] in line]
        self.assertIn("later", line)
        self.assertIn("not sent", line)

    def test_ready_version_changed_before_the_y(self):
        def record_written_again():
            (path,) = self.records.glob(f"{self.candidate}-*.json")
            path.unlink()
            self.record(self.candidate, e2e_green=13)

        def laid_again():
            self.lay(self.tmp / "installed-again", departure=self.departure_block(True), title="Bike rental, {tag}")

        def proof(key):
            return Path(self.prepared()[0][key])

        changes = {"notes": lambda: self.notes.write_text("Other notes\n\n## Known limits\n\n- None.\n", encoding="utf-8"),
                   "record": record_written_again,
                   "review": lambda: proof("audit").write_text(self.review_line(blockers=1), encoding="utf-8"),
                   "trial": lambda: proof("trial").unlink(),
                   "copy": laid_again}
        for name, change in changes.items():
            with self.subTest(name):
                self.world_up()
                (self.fakes / "prepared.jsonl").unlink(missing_ok=True)
                self.ready_now()
                change()
                self.forget_calls()
                said = self.refused_before_the_question().all
                self.assertIn(name, said)
                self.assertIn("new announcement", said)

    def test_ticket_reopened_before_the_y(self):
        for name, redelivered in {"reopened": False, "delivered again since": True}.items():
            with self.subTest(name):
                self.world_up()
                self.ready_now()
                if redelivered:
                    self.later_pass()
                    self.tickets(ticket(7012), ticket(7015, reopened="2026-12-30T10:00:00Z"))
                else:
                    self.tickets(ticket(7012), reopened())
                self.forget_calls()
                said = self.refused_before_the_question().all
                self.assert_ticket_named(7015, said)
                self.assertIn("preparation", said)

    def test_ticket_reopened_during_the_question(self):
        self.ready_now()
        outside = self.outside_state()
        process, master = self.started("publish")
        out, until = b"", time.monotonic() + 60
        while b"Publish?" not in out and time.monotonic() < until:
            if select.select([process.stdout], [], [], 1)[0]:
                part = os.read(process.stdout.fileno(), 4096)
                if not part:
                    break
                out += part
        self.assertIn(b"Publish?", out)
        self.tickets(ticket(7012), reopened())
        os.write(master, b"y\n")
        out += process.communicate(timeout=60)[0]
        self.assertEqual(process.returncode, 78, out)
        self.assert_ticket_named(7015, out.decode().split("Publish?")[1])
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(self.public_pushes(), [])

    def test_hand_announce_after_trigger_keeps_the_ticket_hold_on_the_y(self):
        for name, number, change in self.changes_of_the_release():
            with self.subTest(name):
                self.fresh_world()
                self.ready_now()
                change()
                self.announced_by_hand_again()
                self.forget_calls()
                self.assert_ticket_named(number, self.refused_before_the_question().all)

    def test_hand_announce_after_a_ready_version_ended_for_a_ticket_keeps_the_hold_on_the_y(self):
        for name, number, change in self.changes_of_the_release()[:2]:
            with self.subTest(name):
                self.fresh_world()
                self.ready_now()
                change()
                self.expect(self.trigger(), 78)
                self.assertEqual(self.ended(), ["difference"])
                self.announced_by_hand_again()
                self.forget_calls()
                self.assert_ticket_named(number, self.refused_before_the_question().all)

    def test_announcement_ended_not_yet_made_again(self):
        self.ready_now()
        self.tickets(ticket(7012), reopened())
        self.expect(self.trigger(), 78)
        later = self.later_pass()
        self.forget_calls()
        said = self.refused_before_the_question().all
        self.assert_ticket_named(7015, said)
        self.assertIn(later[:7], said)
        self.assertIn("not announced", said)

    def test_ready_version_stopped_sent_by_the_y(self):
        for name, ended in {"announcement open": False, "ended by trigger": True}.items():
            with self.subTest(name):
                self.world_up()
                self.ready_now()
                self.expect(self.stop(), 0)
                if ended:
                    self.expect(self.trigger(), 78)
                self.assertIn("stopped", self.sent_by_the_y().lower())

    def test_ready_version_not_verifiable(self):
        def damaged():
            with open(self.departures, "a", encoding="utf-8") as sink:
                sink.write("not a line\n")

        for name, spoil in {"tickets": self.tickets_down, "line": damaged}.items():
            with self.subTest(name):
                self.world_up()
                self.ready_now()
                number = len(self.departures.read_text(encoding="utf-8").splitlines()) + 1
                spoil()
                written = self.departures.read_bytes()
                said = self.refused_before_the_question().all
                self.assertIn(f"line {number}" if name == "line" else "ticket", said)
                self.assertEqual(self.departures.read_bytes(), written)

    def test_ready_version_public_release_missing(self):
        self.ready_now()
        self.world(github="create fails")
        self.expect(self.publish(), 15)
        self.world()
        self.tickets(ticket(7012), reopened())
        self.expect(self.publish(), 0)
        self.assertEqual(len(self.public_pushes()), 1)
        self.assert_published(self.candidate, self.before)

    def test_never_announced(self):
        self.complete(wait=True)
        self.tickets(ticket(7012), reopened())
        later = self.later_pass()
        self.forget_calls()
        self.expect(self.publish(), 0)
        self.assert_published(later, self.before)
        self.assertEqual((self.reads(), self.facts("announced")), (0, []))


if __name__ == "__main__":
    unittest.main()
