"""queue_check.py on invented tickets: each check has a case that reports and a case that stays quiet."""
import contextlib
import datetime
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import queue_check  # noqa: E402

TODAY = datetime.date.today()


def ticket(number, status="Todo", state="open", blocked_by=(), release="Alpha", parent=None, title=None):
    return {"number": number, "title": title or f"R-{number} · invented subject {number}", "state": state, "status": status,
            "blocked_by": list(blocked_by), "milestone": None if release is None else {"title": release}, "parent": parent}


class QueueCheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        self.settings = {"file": "queue.md", "tickets": "tickets.json", "statuses": ["Todo", "Doing", "Done"],
                         "ready": ["Todo"], "started": ["Doing"], "max_age_days": 0}
        self.date = TODAY

    def run_on(self, queue, tickets, *options):
        (self.project / "workshop.json").write_text(json.dumps({"queue": self.settings}), encoding="utf-8")
        if queue is not None:
            (self.project / "queue.md").write_text(queue, encoding="utf-8")
        if tickets is not None:
            export = {"date": self.date.isoformat(), "issues": tickets}
            text = tickets if isinstance(tickets, str) else json.dumps(export)
            (self.project / "tickets.json").write_text(text, encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = queue_check.main([str(self.project), *options])
        return code, out.getvalue(), err.getvalue()

    def assert_gap(self, queue, tickets, line):
        code, out, _ = self.run_on(queue, tickets)
        self.assertEqual((code, out.splitlines()), (1, [line]))

    def assert_quiet(self, queue, tickets):
        self.assertEqual(self.run_on(queue, tickets, "--short"), (0, "", ""))

    def test_order_against_dependencies(self):
        tickets = [ticket(1), ticket(2, blocked_by=[1])]
        self.assert_gap("## Alpha\nR-2\nR-1\n", tickets, "placed before its dependency: R-2 needs R-1")
        self.assert_quiet("## Alpha\nR-1\nR-2\n", tickets)

    def test_dependency_outside_the_queue(self):
        tickets = [ticket(2, blocked_by=[1]), ticket(1, release=None)]
        self.assert_gap("## Alpha\nR-2\n", tickets, "placed before its dependency: R-2 needs R-1")
        tickets[1]["state"] = "closed"
        self.assert_quiet("## Alpha\nR-2\n", tickets)

    def test_closed_ticket(self):
        self.assert_gap("## Alpha\nR-1\n", [ticket(1, state="closed")], "closed but still queued: R-1")
        self.assert_quiet("## Alpha\nR-2\n", [ticket(1, state="closed"), ticket(2)])

    def test_started_ahead(self):
        tickets = [ticket(1), ticket(2, status="Doing")]
        self.assert_gap("## Alpha\nR-1\nR-2\n", tickets, "started ahead without a reason: R-2 passed R-1")
        self.assert_quiet("## Alpha\nR-1\nR-2 | ahead: urgent fix\n", tickets)
        self.assert_quiet("## Alpha\nR-2\nR-1\n", tickets)

    def test_a_blocked_subject_is_not_ready(self):
        tickets = [ticket(3, status="Doing"), ticket(1, blocked_by=[3]), ticket(2, status="Doing")]
        self.assert_quiet("## Alpha\nR-3\nR-1\nR-2\n", tickets)

    def test_release_ticket_missing(self):
        self.assert_gap("## Alpha\nR-1\n", [ticket(1), ticket(2)], "in a release but not in the queue: R-2 (Alpha)")
        others = [ticket(2, release="Beta"), ticket(3, state="closed"), ticket(4, parent=1), ticket(5, release=None)]
        self.assert_quiet("## Alpha\nR-1\n", [ticket(1), *others])

    def test_release_composition(self):
        tickets = [ticket(1), ticket(2, release="Beta")]
        self.assert_gap("## Alpha\nR-1\nR-2\n## Beta\n", tickets, "queued under another release: R-2 (Beta)")
        self.assert_quiet("## Alpha\nR-1\n## Beta\nR-2\n", tickets)

    def test_listed_twice(self):
        self.assert_gap("## Alpha\nR-1\n#1\n", [ticket(1)], "listed twice: #1")
        self.assert_quiet("# a comment\n\n## Alpha\n- R-1\n#2\n", [ticket(1), ticket(2, title="invented idea")])

    def test_unknown_reference(self):
        self.assert_gap("## Alpha\nR-1\nR-9\n", [ticket(1)], "unknown reference: R-9")
        self.assert_gap("## Alpha\nR-1\n", [ticket(1, blocked_by=[9])], "unknown reference: #9 (dependency of R-1)")
        self.assert_quiet("## Alpha\nR-1\n", [ticket(1)])

    def test_unknown_release(self):
        self.assert_gap("## Alpha\nR-1\n## Alhpa\n", [ticket(1)], "unknown reference: release Alhpa")

    def test_short_mode_is_one_line(self):
        code, out, _ = self.run_on("## Alpha\nR-9\n", [ticket(n) for n in range(1, 8)], "--short")
        self.assertEqual(code, 1)
        self.assertEqual(out.count("\n"), 1)
        self.assertIn("unknown reference: R-9", out)
        self.assertIn("(+2)", out)

    def test_read_errors_are_never_quiet(self):
        good = [ticket(1)]
        incomplete = [{key: value for key, value in ticket(1).items() if key != "blocked_by"}]
        cases = [(None, good), ("## Alpha\nR-1\n", None), ("## Alpha\nR-1\n", "not json"), ("## Alpha\nR-1\n", []),
                 ("## Alpha\nR-1\n", incomplete), ("## Alpha\nR-1 later\n", good), ("## Alpha\n", good),
                 ("## Alpha\nR-1 | ahead:\n", good), ("R-1\n", good)]
        for queue, tickets in cases:
            with self.subTest(queue=queue, tickets=tickets):
                for name in ("queue.md", "tickets.json"):
                    (self.project / name).unlink(missing_ok=True)
                code, out, err = self.run_on(queue, tickets, "--short")
                self.assertEqual((code, out), (3, ""))
                self.assertTrue(err.startswith("queue_check: "))

    def test_missing_setting_is_refused(self):
        del self.settings["started"]
        code, out, err = self.run_on("## Alpha\nR-1\n", [ticket(1)], "--short")
        self.assertEqual((code, out), (78, ""))
        self.assertIn("queue.started", err)

    def test_empty_or_misspelled_setting_is_refused(self):
        for name, value in (("ready", []), ("ready", ["Tood"]), ("started", ["Doign"]), ("max_age_days", -1)):
            with self.subTest(name=name, value=value):
                with mock.patch.dict(self.settings, {name: value}):
                    code, out, err = self.run_on("## Alpha\nR-1\n", [ticket(1)], "--short")
                self.assertEqual((code, out), (78, ""))
                self.assertIn(f"queue.{name}", err)

    def test_status_of_the_export_unknown_to_the_settings(self):
        code, out, err = self.run_on("## Alpha\nR-1\n", [ticket(1, status="To do")], "--short")
        self.assertEqual((code, out), (3, ""))
        self.assertIn("To do", err)

    def test_sub_tickets_do_not_take_the_key_of_their_subject(self):
        def parts(state):
            return [ticket(2, parent=1, state=state, title="R-1 · 1. invented group of steps"),
                    ticket(3, parent=1, state="closed", title="R-1 · 1.2 (user step)")]
        self.assert_quiet("## Alpha\nR-1\n", [ticket(1), *parts("open")])
        for state in ("open", "closed"):
            with self.subTest(sub_ticket=state):
                self.assert_gap("## Alpha\nR-1\n", [ticket(1, state="closed"), *parts(state)], "closed but still queued: R-1")

    def test_two_subjects_with_one_key(self):
        code, out, _ = self.run_on("## Alpha\nR-1\n", [ticket(1), ticket(2, title="R-1 · another invented subject")])
        self.assertEqual(code, 1)
        self.assertIn("unknown reference: R-1", out.splitlines())

    def test_dependency_on_a_sub_ticket_is_judged_on_its_parent(self):
        tickets = [ticket(1), ticket(2, blocked_by=[3]), ticket(3, parent=1, title="R-1 · 1. invented group")]
        self.assert_quiet("## Alpha\nR-1\nR-2\n", tickets)
        self.assert_gap("## Alpha\nR-2\nR-1\n", tickets, "placed before its dependency: R-2 needs R-1")

    def test_dependency_on_a_sub_ticket_two_levels_down(self):
        tickets = [ticket(1), ticket(2, blocked_by=[4]), ticket(3, parent=1, title="R-1 · 1. invented group"),
                   ticket(4, parent=3, title="R-1 · 1.1 invented step")]
        self.assert_quiet("## Alpha\nR-1\nR-2\n", tickets)
        self.assert_gap("## Alpha\nR-2\nR-1\n", tickets, "placed before its dependency: R-2 needs R-1")

    def test_parents_that_loop_do_not_hang(self):
        tickets = [ticket(2, blocked_by=[3]), ticket(3, parent=4), ticket(4, parent=3)]
        code, out, _ = self.run_on("## Alpha\nR-2\n", tickets)
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("placed before its dependency: R-2 needs "))

    def test_ticket_without_status(self):
        self.assert_quiet("## Alpha\nR-1\n", [ticket(1), ticket(2, status=None, state="closed")])
        missing = ticket(1)
        del missing["status"]
        self.assertEqual(self.run_on("## Alpha\nR-1\n", [missing], "--short")[:2], (3, ""))

    def test_started_outside_the_queue(self):
        for release in (None, "Alpha", "Gamma"):
            with self.subTest(release=release):
                tickets = [ticket(1), ticket(2, status="Doing", release=release)]
                self.assert_gap("## Alpha\nR-1\n", tickets, "started but not in the queue: R-2")
        self.assert_quiet("## Alpha\nR-1\n", [ticket(1), ticket(2, release=None)])

    def test_entry_of_a_ticket_without_that_release(self):
        for release, said in ((None, "no release"), ("Gamma", "Gamma")):
            with self.subTest(release=release):
                tickets = [ticket(1, release=release), ticket(2)]
                self.assert_gap("## Alpha\nR-1\nR-2\n", tickets, f"queued under another release: R-1 ({said})")

    def test_old_export_is_never_quiet(self):
        for days, code in ((0, 0), (1, 3), (-1, 3)):
            with self.subTest(days=days):
                self.date = TODAY - datetime.timedelta(days=days)
                got, out, err = self.run_on("## Alpha\nR-1\n", [ticket(1)], "--short")
                self.assertEqual((got, out), (code, ""))
                self.assertEqual("make a new one" in err, code == 3)

    def test_export_without_a_readable_date(self):
        for extra in ({}, {"date": None}, {"date": "28/12/2026"}):
            with self.subTest(export=extra):
                text = json.dumps({**extra, "issues": [ticket(1)]})
                code, out, err = self.run_on("## Alpha\nR-1\n", text, "--short")
                self.assertEqual((code, out), (3, ""))
                self.assertTrue(err.startswith("queue_check: "))

    def test_accepted_age_of_the_export(self):
        self.settings["max_age_days"] = 1
        for days, code in ((0, 0), (1, 0), (2, 3)):
            with self.subTest(days=days):
                self.date = TODAY - datetime.timedelta(days=days)
                self.assertEqual(self.run_on("## Alpha\nR-1\n", [ticket(1)], "--short")[:2], (code, ""))

    def test_absolute_and_home_paths(self):
        self.settings.update(file=str(self.project / "queue.md"), tickets="~/tickets.json")
        with mock.patch.dict(os.environ, {"HOME": str(self.project)}):
            self.assert_quiet("## Alpha\nR-1\n", [ticket(1)])


if __name__ == "__main__":
    unittest.main()
