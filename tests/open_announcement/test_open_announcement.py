"""The announcement left open (#447): one test per scenario of the spec, then the cases the design adds.

    python3 -I -B -m unittest discover -s tests/open_announcement -q

Temporary folders, invented data, no network. The clock of the tool is replaced by a launcher that fixes datetime.datetime.now().
"""
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
TOOL = WORKSHOP / "tools" / "open_announcement.py"
sys.path.insert(0, str(WORKSHOP / "tools"))
import publish_release  # noqa: E402

ZONE, OFFSET = "Etc/GMT+5", "-05:00"
# Runs the tool as if the local time were argv[1]. -I keeps the folder of the tool out of sys.path, as in a real call.
CLOCK = """
import datetime, runpy, sys
NOW = sys.argv[1]
class Clock(datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        moment = cls.fromisoformat(NOW)
        return moment.astimezone(tz) if tz else moment.astimezone().replace(tzinfo=None)
datetime.datetime = Clock
sys.argv = sys.argv[2:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
LINE = "publication: v2.2.0 announced, still open {} after its scheduled time ({})"
EVENING = LINE.format("9 h", "2027-01-05 22:00")
ABSENT = object()


def stamp(day, hour="10:00:00"):
    return f"{day}T{hour}{OFFSET}"


def announced(tag="v2.2.0", date=stamp("2027-01-05")):
    proof = {"path": "invented/notes.md", "sha256": "a" * 64}
    return {"kind": "announced", "date": date, "tag": tag, "commit": "b" * 40, "record": "invented/record.json",
            "edition": "c" * 64, "copy": [], "notes": proof, "release_file": proof, "review": proof, "trial": proof,
            "ships": [], "postponed": []}


def ended(tag, reason, date=stamp("2027-01-05", "12:00:00")):
    return {"kind": "ended", "date": date, "tag": tag, "reason": reason, "reasons": []}


def stop(tag="v2.2.0"):
    return {"kind": "stopped", "date": stamp("2027-01-05", "11:00:00"), "tag": tag}


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() if p.is_file() else None for p in sorted(root.rglob("*"))}


class OpenAnnouncementCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.project, self.laid, self.records = self.tmp / "project", self.tmp / "laid", self.tmp / "records"
        for path in (self.project, self.laid, self.records):
            path.mkdir()
        self.environment = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp), "TZ": ZONE}
        self.project_setting(str(self.laid))
        self.laid_settings()
        self.lines(announced())

    def project_setting(self, laid_copy):
        content = {} if laid_copy is ABSENT else {"publication": {"laid_copy": laid_copy}}
        (self.project / "workshop.json").write_text(json.dumps(content), encoding="utf-8")

    def laid_settings(self, start="08:00", end="23:00", departure=None):
        settings = {"records_folder": str(self.records), "hours": {"from": start, "to": end},
                    "added_by_another_version": True}
        if departure is not ABSENT:
            tell = {"command": ["invented-program", "{file}"], "time_limit": 5}
            settings["departure"] = {"tell": tell, "delay_hours": 12, **(departure or {})}
        (self.laid / "settings.json").write_text(json.dumps(settings), encoding="utf-8")

    def lines(self, *rows):
        for row in rows:
            self.assertIsNotNone(publish_release.departure_line(json.dumps(row)), row)
        text = "".join(json.dumps(row) + "\n" for row in rows)
        (self.records / "departures.jsonl").write_text(text, encoding="utf-8")

    def run_at(self, day, hour):
        before = snapshot(self.tmp)
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c", CLOCK, stamp(day, hour), str(TOOL), str(self.project)],
            cwd=self.tmp, env=self.environment, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(snapshot(self.tmp), before, "the tool changed a file")
        return result

    def expect(self, result, code, out=None, error=None):
        self.assertEqual(
            (result.returncode, result.stdout, result.stderr),
            (code, out + "\n" if out else "", error + "\n" if error else ""),
        )


class AnnouncementOpenAfterItsScheduledTime(OpenAnnouncementCase):
    def test_open_since_the_evening(self):
        self.expect(self.run_at("2027-01-06", "07:30:00"), 1, EVENING)

    def test_exactly_at_the_scheduled_time(self):
        self.expect(self.run_at("2027-01-05", "22:00:00"), 0)
        self.expect(self.run_at("2027-01-05", "22:20:00"), 1, LINE.format("less than 1 h", "2027-01-05 22:00"))

    def test_delay_passed_outside_the_sending_hours(self):
        self.laid_settings(end="20:00")
        self.expect(self.run_at("2027-01-06", "07:30:00"), 0)
        self.expect(self.run_at("2027-01-06", "09:30:00"), 1, LINE.format("1 h", "2027-01-06 08:00"))

    def test_stop_recorded_announcement_not_ended(self):
        self.lines(announced(), stop())
        self.expect(self.run_at("2027-01-06", "07:30:00"), 1, EVENING + ", stop recorded")

    def test_an_ended_announcement_then_an_open_one(self):
        self.lines(announced("v2.1.0", stamp("2027-01-02")), ended("v2.1.0", "sent", stamp("2027-01-02", "22:00:00")),
                   announced())
        self.expect(self.run_at("2027-01-06", "07:30:00"), 1, EVENING)

    def test_nothing_to_show(self):
        for reason in ("sent", "stop", "red", "difference"):
            with self.subTest(ended=reason):
                self.lines(announced(), ended("v2.2.0", reason))
                self.expect(self.run_at("2027-01-06", "07:30:00"), 0)
        self.lines(announced())
        with self.subTest("wait_for_y"):
            self.laid_settings(departure={"wait_for_y": True})
            self.expect(self.run_at("2027-01-06", "07:30:00"), 0)
        with self.subTest("no departure"):
            self.laid_settings(departure=ABSENT)
            self.expect(self.run_at("2027-01-06", "07:30:00"), 0)
        self.laid_settings()
        with self.subTest("no departures.jsonl"):
            (self.records / "departures.jsonl").unlink()
            self.expect(self.run_at("2027-01-06", "07:30:00"), 0)
        self.lines(announced())
        with self.subTest("no publication.laid_copy"):
            self.project_setting(ABSENT)
            self.expect(self.run_at("2027-01-06", "07:30:00"), 0)

    def test_announcements_unreadable(self):
        self.lines(announced(), stop())
        with (self.records / "departures.jsonl").open("a", encoding="utf-8") as journal:
            journal.write('{"kind": "ended", "da')
        self.expect(self.run_at("2027-01-06", "07:30:00"), 3,
                    error="open_announcement: line 3 of the announcements and stops cannot be read")

    def test_setting_refused(self):
        self.project_setting("copies/publication")
        self.expect(self.run_at("2027-01-06", "07:30:00"), 78,
                    error="open_announcement: workshop.json: publication.laid_copy is not an absolute path")
        self.project_setting(str(self.tmp / "nowhere"))
        self.expect(self.run_at("2027-01-06", "07:30:00"), 3,
                    error="open_announcement: settings of the laid copy missing or unreadable")


class CasesOfTheDesign(OpenAnnouncementCase):
    def test_a_laid_copy_written_from_the_home_folder_is_found(self):
        self.project_setting("~/laid")
        self.expect(self.run_at("2027-01-06", "07:30:00"), 1, EVENING)

    def test_a_delay_left_out_is_12_hours(self):
        tell = {"command": ["invented-program", "{file}"], "time_limit": 5}
        settings = {"records_folder": str(self.records), "hours": {"from": "08:00", "to": "23:00"},
                    "departure": {"tell": tell}}
        (self.laid / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
        self.expect(self.run_at("2027-01-06", "07:30:00"), 1, EVENING)

    def test_the_last_minute_of_the_sending_hours_is_inside_them(self):
        self.laid_settings(end="22:00")
        self.expect(self.run_at("2027-01-06", "07:30:00"), 1, EVENING)

    def test_a_delay_passed_before_the_sending_hours_waits_for_them_the_same_day(self):
        self.lines(announced(date=stamp("2027-01-04", "18:00:00")))
        self.expect(self.run_at("2027-01-05", "09:00:00"), 1, LINE.format("1 h", "2027-01-05 08:00"))

    def test_hours_that_never_allow_a_sending_leave_the_delay_alone(self):
        self.laid_settings(start="20:00", end="08:00")
        self.expect(self.run_at("2027-01-06", "07:30:00"), 1, EVENING)

    def test_an_announcements_file_that_cannot_be_read_is_an_error(self):
        (self.records / "departures.jsonl").unlink()
        (self.records / "departures.jsonl").mkdir()
        self.expect(self.run_at("2027-01-06", "07:30:00"), 3,
                    error="open_announcement: announcements and stops unreadable")

    def test_a_refused_workshop_file_gives_the_text_of_the_settings_reader(self):
        (self.project / "workshop.json").unlink()
        self.expect(self.run_at("2027-01-06", "07:30:00"), 78, error="open_announcement: workshop.json is missing")

    def test_a_records_folder_that_is_not_absolute_or_is_absent_is_an_error(self):
        for name, written in (("not absolute", "records"), ("absent", str(self.tmp / "nowhere"))):
            with self.subTest(name):
                settings = json.loads((self.laid / "settings.json").read_text(encoding="utf-8"))
                settings["records_folder"] = written
                (self.laid / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
                result = self.run_at("2027-01-06", "07:30:00")
                self.assertEqual((result.returncode, result.stdout), (3, ""), result.stderr)
                self.assertRegex(result.stderr, r"^open_announcement: [^\n]+\n$")

    def test_a_settings_file_that_holds_a_list_or_a_text_is_an_error(self):
        for content in ([], ["invented"], "invented", ""):
            with self.subTest(content=content):
                (self.laid / "settings.json").write_text(json.dumps(content), encoding="utf-8")
                self.expect(self.run_at("2027-01-06", "07:30:00"), 3,
                            error="open_announcement: settings of the laid copy missing or unreadable")

    def test_called_as_the_report_calls_it_the_tool_reads_the_real_clock(self):
        self.lines(announced(date=stamp("2020-01-05")))
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(TOOL), str(self.project)],
            cwd=self.tmp, env=self.environment, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual((result.returncode, result.stderr), (1, ""), result.stdout)
        self.assertRegex(result.stdout, "^" + re.escape("publication: v2.2.0 announced, still open ")
                         + r"\d+ h after its scheduled time \(2020-01-05 22:00\)\n$")

    def test_called_without_a_project_it_gives_the_usage(self):
        result = subprocess.run([sys.executable, "-I", "-B", str(TOOL)], cwd=self.tmp, env=self.environment,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("usage", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
