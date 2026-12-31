"""The report counts the launches by family, from <steps folder>/launches.tsv, and `record` writes a bare command there.

    python3 -I -B -m unittest discover -s tests/author_measures -q
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from measures_helper import TOOLS, Depot, date, ma  # noqa: E402

DAY = "2026-12-05"
LINE = "scripts launched by the author: {} (reserved {}, frozen copies and settings {}, other {}), dry runs {} apart"


def row(day="05", name="lay-sheets", family="reserved", mode="real", code="0", time="10:00:00", offset="+0000"):
    return f"2026-12-{day}T{time}{offset}\t{name}\t{family}\t{mode}\t{code}\n"


YESTERDAY = row(day="04")


class LaunchCase(Depot):
    def setUp(self):
        super().setUp()
        self.commit("start", "a.txt", "a\n", date(2, 8))
        self.steps = ma.steps_folder(self.ws)
        self.steps.mkdir(parents=True, exist_ok=True)
        self.addCleanup(lambda: (self.ws / "workshop.json").unlink(missing_ok=True))

    def log(self, *rows):
        (self.steps / "launches.tsv").write_text("".join(rows), encoding="utf-8")

    def tool(self, *args):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.tmp), "BIKE_WORKSPACE": str(self.ws), "BIKE_DATA": str(self.donnees)}
        return subprocess.run([sys.executable, "-I", "-B", str(TOOLS / "author_measures.py"), *args], capture_output=True,
                              encoding="utf-8", env=env, stdin=subprocess.DEVNULL, timeout=60)

    def report(self, code=0):
        done = self.tool("bilan", "--jour", DAY, "--language", "en", "--json")
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return json.loads(done.stdout)

    def printed(self):
        return self.tool("bilan", "--jour", DAY, "--language", "en").stdout.splitlines()

    def counts(self, total, reserved, machine, other, dry):
        self.assertEqual(self.report()["launches"], {"state": "ok", "day": DAY, "total": total, "reserved": reserved,
                                                     "machine": machine, "other": other, "dry_runs": dry})
        self.assertIn(LINE.format(total, reserved, machine, other, dry), self.printed())

    def not_measured(self, state, code):
        found = self.report(code)["launches"]
        self.assertEqual(found["state"], state)
        lines = [line for line in self.printed() if line.startswith("scripts launched by the author")]
        self.assertEqual(len(lines), 1)
        self.assertIn("not measured", lines[0])
        self.assertNotRegex(lines[0], r"(total|reserved|other) 0")


class Count(LaunchCase):
    def test_four_launches_and_a_dry_run(self):
        self.log(YESTERDAY, row(), row(name="b"), row(name="c", family="machine"), row(name="d", family="other"),
                 row(name="e", mode="dry-run"))
        self.counts(4, 2, 1, 1, 1)

    def test_same_script_twice_counts_twice(self):
        self.log(YESTERDAY, row(), row(time="11:00:00"))
        self.counts(2, 2, 0, 0, 0)

    def test_day_is_the_one_of_the_time_zone_of_the_project(self):
        self.log(YESTERDAY, row(day="06", time="00:30:00", offset="+0100"))   # 23:30 on the 5th in Lisbon
        self.counts(1, 1, 0, 0, 0)

    def test_question_and_answer_files_are_not_scripts(self):
        (self.steps / "decisions").mkdir()
        for name in "abc":
            (self.steps / "decisions" / f"{DAY}-reponses-{name}.md").write_text("x", encoding="utf-8")
        self.log(YESTERDAY)
        self.counts(0, 0, 0, 0, 0)

    def test_day_without_a_launch_shows_zero(self):
        self.log(YESTERDAY)
        self.counts(0, 0, 0, 0, 0)

    def test_no_launch_log_is_not_measured(self):
        self.not_measured("none", 0)

    def test_log_that_begins_after_the_day_is_not_measured(self):
        self.log(row(day="06"))
        self.not_measured("none", 0)

    def test_damaged_line_is_not_measured(self):
        self.log(YESTERDAY, row(), "2026-12-05T10:00:00+0000\tx\treserved\treal\n")
        self.not_measured("unknown", 1)

    @unittest.skipIf(os.geteuid() == 0, "root reads a file without the right")
    def test_log_that_cannot_be_read_is_not_measured(self):
        self.log(YESTERDAY, row())
        path = self.steps / "launches.tsv"
        path.chmod(0)
        self.addCleanup(path.chmod, 0o600)
        self.not_measured("unknown", 1)
        self.assertNotIn("Traceback", self.tool("bilan", "--jour", DAY, "--language", "en").stderr)

    def test_unknown_family_counts_as_other(self):
        self.log(YESTERDAY, row(family="other"), row(family="misc"))
        self.counts(2, 0, 0, 2, 0)

    def test_added_reserved_subject_counts_as_reserved(self):
        (self.ws / "workshop.json").write_text(json.dumps({"launches": {"reserved_subjects": ["payroll"]}}), encoding="utf-8")
        self.log(YESTERDAY, row(family="payroll"))
        self.counts(1, 1, 0, 0, 0)

    def test_unknown_key_or_badly_written_subject_refuses_the_settings(self):
        self.log(YESTERDAY, row())
        for section in ({"removed_subjects": ["reserved"]}, {"reserved_subjects": ["Pay roll"]}):
            with self.subTest(section=section):
                (self.ws / "workshop.json").write_text(json.dumps({"launches": section}), encoding="utf-8")
                self.not_measured("unknown", 1)

    def test_former_key_answers_unknown_and_does_not_weigh_on_the_code(self):
        self.log(YESTERDAY, row())
        self.assertEqual(self.report(0)["gestures"], {"state": "unknown", "day": DAY})


class Record(LaunchCase):
    def rows(self):
        return [line.split("\t") for line in (self.steps / "launches.tsv").read_text(encoding="utf-8").splitlines()]

    def test_bare_command_recorded_by_the_session(self):
        done = self.tool("record", "--name", "git-push", "--family", "reserved", "--code", "0")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual([r[1:] for r in self.rows()], [["git-push", "reserved", "real", "0"]])
        self.assertRegex(self.rows()[0][0], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{4}$")
        done = self.tool("record", "--name", "git-push", "--family", "other", "--code", "3", "--dry-run")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.rows()[1][1:], ["git-push", "other", "dry-run", "3"])

    def test_log_that_cannot_be_written_gives_code_1(self):
        (self.steps / "launches.tsv").mkdir()
        done = self.tool("record", "--name", "a", "--family", "other", "--code", "0")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)

    def test_usage_gives_code_2_and_writes_nothing(self):
        for args in (["--name", "a b", "--family", "other", "--code", "0"], ["--name", "a", "--family", "x\ty", "--code", "0"],
                     ["--name", "a", "--family", "other", "--code", "ok"], ["--family", "other", "--code", "0"],
                     ["--name", "a", "--family", "other", "--code", "-1"]):
            with self.subTest(args=args):
                done = self.tool("record", *args)
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertFalse((self.steps / "launches.tsv").exists())


if __name__ == "__main__":
    unittest.main()
