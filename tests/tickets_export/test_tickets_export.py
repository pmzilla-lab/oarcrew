"""tickets_export: every ticket of a fake source written to one file, then checked by counting. No ticket service is called."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSHOP = Path(__file__).resolve().parents[2]
# The fake source: prints the JSON laid beside it, and fails when there is none.
SOURCE = "import sys; from pathlib import Path; sys.stdout.buffer.write(Path(sys.argv[1]).read_bytes())"


def ticket(number, state="open", comments=None):
    value = {"number": number, "state": state, "title": f"Invented ticket {number} é", "body": "Invented."}
    if comments is not None:
        value["comments"] = comments
    return value


class TicketsExport(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tickets-export-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "tools").mkdir()
        for name in ("tickets_export.py", "workshop_settings.py"):
            shutil.copy(WORKSHOP / "tools" / name, self.tmp / "tools" / name)
        self.into = self.tmp / "export.json"
        self.settings()

    def settings(self):
        commands = {f"{name}_command": [sys.executable, "-I", "-c", SOURCE, f"{name}.json"] for name in ("list", "count")}
        (self.tmp / "workshop.json").write_text(json.dumps({"tickets_export": commands}), encoding="utf-8")

    def source(self, tickets, **counts):
        (self.tmp / "list.json").write_text(json.dumps({"issues": tickets}), encoding="utf-8")
        (self.tmp / "count.json").write_text(json.dumps(counts), encoding="utf-8")

    def run_tool(self, code, *args):
        args = args or ("export", "--into", str(self.into))
        result = subprocess.run([sys.executable, "-I", str(self.tmp / "tools" / "tickets_export.py"), *args],
                                capture_output=True, text=True, encoding="utf-8", env={"PYTHONIOENCODING": "utf-8"})
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def refused(self, expected):
        output = self.run_tool(1)
        self.assertIn(expected, output)
        self.assertNotIn("Invented", output)
        self.assertFalse(self.into.exists())

    def test_export_written_then_checked_again(self):
        self.source([ticket(1, comments=["a", "b"]), ticket(2, "closed", [])], total=2, open=1, closed=1, comments=2)
        self.assertIn("matches: 2 ticket(s): 1 open, 1 closed, 2 comment(s)", self.run_tool(0))
        self.assertEqual([t["number"] for t in json.loads(self.into.read_bytes())["issues"]], [1, 2])
        self.assertEqual(self.into.stat().st_mode & 0o077, 0)
        self.run_tool(0, "check", str(self.into))

    def test_comments_left_out_are_said(self):
        self.source([ticket(1)], total=1, open=1, closed=0)
        self.assertIn("comments not exported", self.run_tool(0))

    def test_truncated_list(self):
        self.source([ticket(1)], total=2, open=2, closed=0)
        self.refused('mismatch on "total": 1 in the file, 2 according to the source')

    def test_comment_missing(self):
        self.source([ticket(1, comments=["a"])], total=1, open=1, closed=0, comments=2)
        self.refused('mismatch on "comments"')

    def test_comment_count_that_is_not_a_number_is_never_shown(self):
        self.source([ticket(1, comments=["a"])], total=1, open=1, closed=0, comments=["Invented."])
        self.refused('number "comments" missing')

    def test_comments_counted_on_one_side_only(self):
        self.source([ticket(1)], total=1, open=1, closed=0, comments=3)
        self.refused("on one side only")

    def test_ticket_twice_in_place_of_another(self):
        self.source([ticket(1), ticket(1)], total=2, open=2, closed=0)
        self.refused("ticket 1 appears twice")

    def test_failing_source(self):
        self.refused("the command failed")

    def test_existing_file_is_kept(self):
        self.source([], total=0, open=0, closed=0)
        self.into.write_text("kept", encoding="utf-8")
        self.assertIn("already exists", self.run_tool(2))
        self.assertEqual(self.into.read_text(encoding="utf-8"), "kept")

    def test_setting_absent(self):
        (self.tmp / "workshop.json").write_text("{}", encoding="utf-8")
        self.assertIn("tickets_export.list_command", self.run_tool(2))

    def test_check_of_a_file_behind_the_source(self):
        self.source([ticket(1)], total=1, open=1, closed=0)
        self.run_tool(0)
        self.source([ticket(1)], total=2, open=2, closed=0)
        self.assertIn("mismatch", self.run_tool(1, "check", str(self.into)))

    def refused_in_repository(self, target):
        # No list.json: a launched list_command would fail, with exit 1 and "the command failed".
        output = self.run_tool(2, "export", "--into", str(target))
        self.assertIn("inside a Git repository", output)
        self.assertNotIn("the command failed", output)
        self.assertFalse(target.exists())

    def test_export_refused_below_a_git_folder(self):
        (self.tmp / "clone" / ".git").mkdir(parents=True)
        (self.tmp / "clone" / "sub" / "deeper").mkdir(parents=True)
        self.refused_in_repository(self.tmp / "clone" / "sub" / "deeper" / "export.json")

    def test_export_refused_in_a_worktree_with_a_git_file(self):
        (self.tmp / "worktree").mkdir()
        (self.tmp / "worktree" / ".git").write_text("gitdir: /invented/elsewhere\n", encoding="utf-8")
        self.refused_in_repository(self.tmp / "worktree" / "export.json")

    def test_export_refused_through_a_folder_linked_into_a_repository(self):
        (self.tmp / "clone" / ".git").mkdir(parents=True)
        (self.tmp / "clone" / "sub").mkdir()
        (self.tmp / "outside").mkdir()
        (self.tmp / "outside" / "link").symlink_to(self.tmp / "clone" / "sub", target_is_directory=True)
        self.refused_in_repository(self.tmp / "outside" / "link" / "export.json")
        self.assertEqual(list((self.tmp / "clone" / "sub").iterdir()), [])

    def test_check_of_a_file_placed_in_a_repository(self):
        self.source([ticket(1)], total=1, open=1, closed=0)
        self.run_tool(0)
        (self.tmp / "clone" / ".git").mkdir(parents=True)
        placed = shutil.copy(self.into, self.tmp / "clone" / "export.json")
        self.assertIn("matches: 1 ticket(s)", self.run_tool(0, "check", str(placed)))


if __name__ == "__main__":
    unittest.main()
