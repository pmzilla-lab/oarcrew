"""Requirement: The check of main plays the suites of the guide (2-3-0-short-branches).

    python3.15 -I -B -m unittest discover -s tests/after_push -p test_guide_suites.py -q

Interface fixed here: tools/guide_suites.py, the command a project puts in ticket_life.suites_command. Run from the root of the
worktree of the checked commit, it plays every command of the section "Test Oarcrew itself" of docs/setup.md at that commit,
with the records of the workshop.json of the main clone (ignored by Git), and names each suite by its folder under tests/.
Synthetic data, temporary folders.
"""
import fcntl
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "test_runs"))
from record_case import WORKSHOP, RecordCase  # noqa: E402

TOOL = WORKSHOP / "tools" / "guide_suites.py"


class GuideSuites(RecordCase):
    def setUp(self):
        super().setUp()
        self.add(".gitignore", "workshop.json\n")
        self.place = self.tmp / "place"
        content = {"launcher": {"timeout": 60, "records": str(self.records), "project": "demo", "suites": [],
                                "heavy_lock": str(self.place)}}
        self.add("workshop.json", json.dumps(content) + "\n")

    def with_guide(self, *names, red=()):
        for name in names:
            self.add(f"tests/{name}/run.sh", "echo played\n" + ("exit 1\n" if name in red else ""))
        lines = "".join(f"    sh tests/{name}/run.sh\n" for name in names)
        self.add("docs/setup.md", f"# Setup\n\n## Test Oarcrew itself (from its clone)\n\n{lines}\n## Next\n\n    echo no\n")
        return self.commit("guide")

    def play(self, commit):
        """The command, as the check of main starts it: in a throwaway worktree that holds no workshop.json."""
        self.assertTrue(TOOL.is_file(), "not written yet: tools/guide_suites.py")
        tree = self.tmp / f"tree-{commit[:8]}"
        self.git("worktree", "add", "--quiet", "--detach", str(tree), commit)
        try:
            return subprocess.run([sys.executable, "-I", "-B", str(TOOL)], cwd=tree, env=self.env, stdin=subprocess.DEVNULL,
                                  capture_output=True, encoding="utf-8", timeout=120)
        finally:
            self.git("worktree", "remove", "--force", str(tree))

    def recorded(self, commit):
        return sorted((row["suite"], row["result"]) for row in self.rows(
            'SELECT r.suite, r.result FROM suite_run r JOIN "pass" p ON p.id = r.pass_id WHERE p.commit_id = ?', commit))

    def test_a_suite_added_to_the_guide_is_one_more_suite_in_the_record(self):
        before = self.with_guide("unit")
        done = self.play(before)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        after = self.with_guide("unit", "prices")
        done = self.play(after)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.recorded(before), [("unit", "green")])
        self.assertEqual(self.recorded(after), [("prices", "green"), ("unit", "green")])

    def test_one_red_command_of_the_guide_makes_the_run_not_green(self):
        commit = self.with_guide("unit", "prices", red=("prices",))
        done = self.play(commit)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(self.recorded(commit), [("prices", "red"), ("unit", "green")])

    def test_an_empty_section_of_the_guide_is_never_green(self):
        commit = self.with_guide()
        done = self.play(commit)
        self.assertNotIn(done.returncode, (0, 75), done.stdout + done.stderr)
        self.assertIn("guide", done.stdout + done.stderr)

    def guide_of(self, files):
        """A commit whose guide lists one command per entry of `files` (path of a script, its text)."""
        for path, text in files.items():
            self.add(path, text)
        lines = "".join(f"    sh {path}\n" for path in files)
        self.add("docs/setup.md", f"# Setup\n\n## Test Oarcrew itself (from its clone)\n\n{lines}\n## Next\n")
        return self.commit("guide")

    def test_a_run_that_could_not_be_proven_exits_2(self):
        # The suite moves HEAD of the checked tree while it runs: the launcher calls that result incomplete.
        commit = self.guide_of({"tests/unit/run.sh": "git commit --allow-empty -q -m moved\necho played\n"})
        done = self.play(commit)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        # The tool also exits 2 when it starts no suite: this code must come from the moved commit.
        self.assertIn("the commit changed during the run", done.stdout + done.stderr)

    def test_a_place_already_held_exits_75_and_starts_no_suite(self):
        mark = self.tmp / "started"
        commit = self.guide_of({"tests/unit/run.sh": f"touch '{mark}'\n"})
        self.place.mkdir(mode=0o700)
        held = os.open(self.place / "place.1", os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, held)
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        done = self.play(commit)
        self.assertEqual(done.returncode, 75, done.stdout + done.stderr)
        self.assertFalse(mark.exists())

    def test_two_commands_of_one_folder_are_two_suites_and_the_red_one_stays_red(self):
        commit = self.guide_of({"tests/prices/run.sh": "exit 1\n", "tests/prices/other.sh": "echo played\n"})
        done = self.play(commit)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        rows = self.recorded(commit)
        self.assertEqual(len({name for name, _ in rows}), 2, rows)
        self.assertEqual(sorted(result for _, result in rows), ["green", "red"])


if __name__ == "__main__":
    unittest.main()
