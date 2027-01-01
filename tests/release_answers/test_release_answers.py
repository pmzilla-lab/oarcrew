"""tools/release_answers.py: an answer is added to the totals of its release. Invented releases and folders only.

    python3.15 -I -B -m unittest discover -s tests/release_answers -q
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "tools" / "release_answers.py"
UNREADABLE = "release_answers: release-answers.json is unreadable"
NOT_WRITTEN = "release_answers: release-answers.json cannot be written"


def totals(release, answers, used, decision, miss):
    return (f"{release}: {answers}; used it {used}, changed a decision {decision}, "
            f"would miss it {miss}\n")


class ReleaseAnswersCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.home = self.tmp / "home"
        self.project = self.tmp / "project"
        self.workshop = self.home / "Workshop-Lab"
        self.answers = self.workshop / "release-answers.json"
        self.workshop.mkdir(parents=True)
        self.project.mkdir()
        self.settings({"folders": {"workshop": "~/Workshop-Lab"}})

    def settings(self, content):
        (self.project / "workshop.json").write_text(json.dumps(content), encoding="utf-8")

    def run_tool(self, *words):
        return subprocess.run(
            [sys.executable, "-I", "-B", str(TOOL), str(self.project), *words],
            cwd=self.tmp, env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
            capture_output=True, text=True, timeout=30,
        )

    def added(self, *words):
        result = self.run_tool(*words)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def stored(self):
        return json.loads(self.answers.read_text(encoding="utf-8"))

    def snapshot(self):
        return {
            str(path.relative_to(self.tmp)): path.read_bytes() if path.is_file() else None
            for path in sorted(self.tmp.rglob("*"))
        }

    def refused(self, words, code, line):
        """The return code, the exact line on stderr, nothing on stdout, nothing changed."""
        before = self.snapshot()
        result = self.run_tool(*words)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual((result.stdout, result.stderr), ("", line + "\n"))
        self.assertEqual(self.snapshot(), before)


class Added(ReleaseAnswersCase):
    def test_the_first_answer_creates_the_file_with_the_totals_alone_and_rights_0600(self):
        said = self.added("v2.2.0", "yes", "no", "yes")
        self.assertEqual(said, totals("v2.2.0", "1 answer", 1, 0, 1))
        self.assertEqual(self.stored(), {"v2.2.0": {"answers": 1, "used": 1, "decision": 0, "miss": 1}})
        self.assertEqual(stat.S_IMODE(self.answers.stat().st_mode), 0o600)

    def test_several_users_add_up_and_the_other_releases_do_not_move(self):
        self.added("v2.1.0", "no", "yes", "no")
        self.added("v2.2.0", "yes", "no", "yes")
        self.added("v2.2.0", "yes", "yes", "yes")
        said = self.added("v2.2.0", "no", "no", "yes")
        self.assertEqual(said, totals("v2.2.0", "3 answers", 2, 1, 3))
        self.assertEqual(self.stored(), {
            "v2.1.0": {"answers": 1, "used": 0, "decision": 1, "miss": 0},
            "v2.2.0": {"answers": 3, "used": 2, "decision": 1, "miss": 3},
        })
        self.assertEqual(stat.S_IMODE(self.answers.stat().st_mode), 0o600)

    def test_an_answer_of_three_no_is_counted_and_only_the_answers_file_is_written(self):
        before = self.snapshot()
        result = self.run_tool("v2.2.0", "no", "no", "no")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout + result.stderr, totals("v2.2.0", "1 answer", 0, 0, 0))
        after = self.snapshot()
        self.assertEqual(sorted(set(after) - set(before)), ["home/Workshop-Lab/release-answers.json"])
        self.assertEqual({name: after[name] for name in before}, before)

    def test_the_file_is_replaced_in_one_step_by_another_file(self):
        self.added("v2.2.0", "yes", "no", "yes")
        former = self.answers.stat().st_ino
        self.added("v2.2.0", "yes", "no", "yes")
        self.assertNotEqual(self.answers.stat().st_ino, former)
        self.assertEqual([path.name for path in self.workshop.iterdir()], ["release-answers.json"])

    def test_a_folder_written_in_full_is_accepted(self):
        self.settings({"folders": {"workshop": str(self.workshop)}})
        self.added("v2.2.0", "yes", "yes", "yes")
        self.assertEqual(self.stored(), {"v2.2.0": {"answers": 1, "used": 1, "decision": 1, "miss": 1}})

    def test_a_release_name_of_80_characters_is_accepted(self):
        name = "v" * 80
        self.assertEqual(self.added(name, "yes", "yes", "yes"), totals(name, "1 answer", 1, 1, 1))


class Shown(ReleaseAnswersCase):
    def test_the_totals_are_shown_without_adding_and_the_file_is_unchanged(self):
        self.added("v2.2.0", "yes", "no", "yes")
        self.added("v2.2.0", "yes", "yes", "yes")
        last = self.added("v2.2.0", "no", "no", "yes")
        before = self.snapshot()
        former = self.answers.stat().st_mtime_ns
        self.assertEqual(self.added("v2.2.0"), last)
        self.assertEqual(last, totals("v2.2.0", "3 answers", 2, 1, 3))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.answers.stat().st_mtime_ns, former)

    def test_without_a_file_the_use_is_unknown_and_nothing_is_written(self):
        before = self.snapshot()
        self.assertEqual(self.added("v2.3.0"), "v2.3.0: no answer, use unknown\n")
        self.assertEqual(self.snapshot(), before)

    def test_a_release_the_file_does_not_hold_is_unknown_and_nothing_is_written(self):
        self.added("v2.2.0", "yes", "yes", "yes")
        before = self.snapshot()
        self.assertEqual(self.added("v2.3.0"), "v2.3.0: no answer, use unknown\n")
        self.assertEqual(self.snapshot(), before)

    def test_with_the_folder_absent_a_reading_finds_no_answer_and_creates_none(self):
        self.workshop.rmdir()
        self.assertEqual(self.added("v2.3.0"), "v2.3.0: no answer, use unknown\n")
        self.assertFalse(self.workshop.exists())


class Refused(ReleaseAnswersCase):
    def test_a_wrong_answer_word_count_or_release_name_prints_the_usage_and_changes_nothing(self):
        self.added("v2.2.0", "yes", "no", "yes")
        cases = (
            ("v2.2.0", "yes", "maybe", "no"),
            ("v2.2.0", "yes", "no"),
            ("v2.2.0", "yes", "no", "yes", "no"),
            ("v2.2.0", "yes"),
            (),
            ("", "yes", "no", "yes"),
            ("v" * 81, "yes", "no", "yes"),
            ("v2\n2", "yes", "no", "yes"),
        )
        for words in cases:
            with self.subTest(words=words):
                before = self.snapshot()
                result = self.run_tool(*words)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, 2, output)
                self.assertIn("usage", output.lower())
                self.assertEqual(self.snapshot(), before)

    def test_a_damaged_answers_file_is_said_unreadable_and_left_as_it_is(self):
        good = {"answers": 3, "used": 2, "decision": 1, "miss": 2}
        cases = {
            "cut off": '{"v2.2.0": {"answers": 3, "used"',
            "used above answers": json.dumps({"v2.2.0": {**good, "used": 4}}),
            "below zero": json.dumps({"v2.2.0": {**good, "miss": -1}}),
            "not a whole number": json.dumps({"v2.2.0": {**good, "decision": 1.5}}),
            "another key": json.dumps({"v2.2.0": {**good, "comment": 1}}),
            # Written by hand: json.dumps never repeats a key. A plain reading keeps the last one alone.
            "release written twice": f'{{"v2.2.0": {json.dumps(good)}, "v2.2.0": {json.dumps(good)}}}',
            "count written twice": '{"v2.2.0": {"answers": 3, "used": 2, "used": 1, "decision": 1, "miss": 2}}',
        }
        for case, content in cases.items():
            for words in (("v2.2.0", "yes", "no", "yes"), ("v2.2.0",)):
                with self.subTest(case=case, words=words):
                    self.answers.write_text(content, encoding="utf-8")
                    self.refused(words, 3, UNREADABLE)

    def test_an_answer_with_the_folder_absent_creates_no_folder(self):
        self.workshop.rmdir()
        self.refused(("v2.2.0", "yes", "no", "yes"), 3, NOT_WRITTEN)
        self.assertFalse(self.workshop.exists())

    @unittest.skipIf(os.geteuid() == 0, "root writes in a read-only folder")
    def test_a_file_that_cannot_be_replaced_stays_whole(self):
        self.added("v2.2.0", "yes", "no", "yes")
        self.workshop.chmod(0o500)
        self.addCleanup(self.workshop.chmod, 0o700)
        self.refused(("v2.2.0", "yes", "yes", "yes"), 3, NOT_WRITTEN)

    def test_a_missing_folder_setting_ends_with_code_78_and_writes_nothing(self):
        for content in ({}, {"folders": {"data": "~/.data"}}):
            with self.subTest(content=content):
                self.settings(content)
                self.refused(("v2.2.0", "yes", "no", "yes"), 78,
                             "release_answers: workshop.json: setting folders.workshop is missing")

    def test_a_refused_folder_setting_ends_with_code_78_and_writes_nothing(self):
        self.settings({"folders": {"workshop": 3}})
        self.refused(("v2.2.0", "yes", "no", "yes"), 78,
                     "release_answers: workshop.json: setting folders.workshop has an unexpected type")


if __name__ == "__main__":
    unittest.main()
