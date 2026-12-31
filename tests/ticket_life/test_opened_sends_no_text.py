"""Ticket life (R-1064, point N2): the event "opened" changes the status of a ticket and sends no text.

Decision of the author, 2026-12-29: the call of "opened" by the script of the project that opens a worktree is accepted without a
confirmation (that script is pre-approved by /start and /batch), only to change the status of the ticket, with no free text. Every other
event keeps its rules.

    python3 -I -B -m unittest discover -s tests/ticket_life -q
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402

TEXT = "invented free words"
BRANCH = "feat/r12-invented-free-words"
SPEC_BRANCH = "spec/r12-invented-free-words"
# Stands in front of the write command: keeps everything it receives, a write that the tracker would refuse included.
RECORDER = """import subprocess, sys
data = sys.stdin.buffer.read()
with open(sys.argv[1], "ab") as stream:
    stream.write(repr((sys.argv[3:], data)).encode() + b"\\n")
sys.exit(subprocess.run([sys.executable, sys.argv[2], *sys.argv[3:]], input=data).returncode)
"""
# The command line that main() builds, taken before it is read: a hidden option is listed too.
PARSER = """import argparse, importlib.util, json, sys
spec = importlib.util.spec_from_file_location("ticket_life", sys.argv[1])
module = sys.modules["ticket_life"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def shape(parser):
    return [[action.option_strings, action.dest] for action in parser._actions]

def capture(parser, *args, **kwargs):
    events = next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction))
    opened = events.choices["opened"]
    print(json.dumps({"before": shape(parser), "opened": shape(opened),
                      "files": [parser.fromfile_prefix_chars, opened.fromfile_prefix_chars]}))
    raise SystemExit(0)

argparse.ArgumentParser.parse_args = capture
module.main([])
"""


class OpenedSendsNoText(harness.Project):
    """"opened" sends the number of the ticket and its new status, nothing else.

    If a test of this class turns red because "opened" is to accept or send a text, do not adapt the test: adding a text to this event
    means asking the author again (decision of 2026-12-29, point N2).
    """

    def setUp(self):
        super().setUp()
        recorder = self.base / "recorder.py"
        recorder.write_text(RECORDER, encoding="utf-8")
        self.received = self.base / "received"
        write = [sys.executable, str(recorder), str(self.received), str(harness.TRACKER), str(self.tracker), "write"]
        # Every text that the settings can hold is filled: none of them belongs to this event.
        self.write_words = write[4:]   # the words after the fake tracker's script: its folder and "write", nothing else
        self.ticket_setting(write_command=write, comments={name: TEXT for name in ("on_main", "reverted", "no_reason", "withdrawn")})

    def ticket_with_text(self, key, status):
        """A ticket whose every text field holds free words."""
        self.releases(current="Beta", published=("Alpha",))
        self.ticket(key, status, release="Alpha", rank=3)
        data = self.data()
        item = data["issues"][-1]
        item.update(title=f"{key} {TEXT}", expected=TEXT, comments=[TEXT, f"<!-- ticket-life: question -->\n{TEXT}"])
        self.save(data)

    def sent(self):
        """[(arguments after the settings, object received)] of each call of the write command."""
        if not self.received.exists():
            return []
        calls = [eval(line, {"__builtins__": {}}) for line in self.received.read_text(encoding="utf-8").splitlines()]
        return [(args, json.loads(data)) for args, data in calls]

    def assert_only_status(self, number, status):
        self.assertEqual(self.sent(), [(self.write_words, {"number": number, "status": status})])

    def test_text_of_the_ticket_and_of_the_commits_is_not_sent(self):
        for status in ("To do", "Backlog"):
            with self.subTest(status):
                number = 12 if status == "To do" else 13
                key, branch = f"R-{number}", f"feat/r{number}-invented-free-words"
                self.ticket_with_text(key, status)
                self.worktree(branch, f"{key} {TEXT}\n\n{TEXT}\n\nTickets: {key} {TEXT}")
                self.received.unlink(missing_ok=True)
                self.opened(branch, key)
                self.assert_only_status(number, "Code")

    def test_ticket_found_from_the_branch_alone(self):
        self.ticket_with_text("R-12", "To do")
        self.worktree(BRANCH, f"R-12 {TEXT}")
        self.opened(BRANCH)
        self.assert_only_status(12, "Code")

    def test_text_of_the_specification_and_of_the_log_is_not_sent(self):
        self.ticket_with_text("R-12", "To do")
        self.on_main(f"R-12 {TEXT}", {"openspec/changes/export/proposal.md": f"# {TEXT}\n\n{TEXT}\n\nTickets: R-12\n"})
        (self.repo / ".git" / "ticket-life.log").write_text(
            f"2026-03-01T09:00:00Z | R-12 | question | {TEXT}\n2026-03-01T10:00:00Z | R-12 | answered\n", encoding="utf-8")
        self.worktree(SPEC_BRANCH)
        self.opened(SPEC_BRANCH, "R-12")
        self.assert_only_status(12, "Spec")

    def test_reverted_work_and_its_reason_are_not_sent(self):
        self.ticket_with_text("R-12", "To do")
        sha = self.on_main(f"R-12 {TEXT}")
        self.on_main(f"Revert \"R-12 {TEXT}\"\n\nThis reverts commit {sha}.\n\n{TEXT}", day="2026-03-02")
        self.worktree(BRANCH)
        self.opened(BRANCH, "R-12")
        self.assert_only_status(12, "Code")

    def test_opened_played_again_sends_nothing_more(self):
        self.ticket_with_text("R-12", "To do")
        self.worktree(BRANCH)
        self.opened(BRANCH, "R-12")
        self.opened(BRANCH, "R-12")
        self.assert_only_status(12, "Code")

    def test_the_command_line_of_opened_takes_a_branch_and_keys_only(self):
        """A new argument of "opened", visible or hidden, is a way in for a text: ask the author again before adding one."""
        run = subprocess.run([sys.executable, "-I", "-B", "-c", PARSER, str(self.repo / "tools" / "ticket_life.py")], env=self.env,
                             cwd=self.base, capture_output=True, text=True, timeout=90)
        self.assertEqual(run.returncode, 0, run.stderr)
        line = json.loads(run.stdout)
        help_option = [["-h", "--help"], "help"]
        self.assertEqual(line["before"], [help_option, [[], "event"]])
        self.assertEqual(line["opened"], [help_option, [["--branch"], "branch"], [["--ticket"], "ticket"]])
        self.assertEqual(line["files"], [None, None])   # no argument read from a file

    def test_opened_run_by_the_opening_script(self):
        self.ticket("R-12", "To do")
        self.worktree("feat/r12-export")
        self.opened("feat/r12-export", "R-12")
        self.assert_only_status(12, "Code")
        output = self.event("opened", "--branch", "feat/r12-export", "--ticket", "R-12", "--text-file", self.text("invented note"), code=2)
        self.assertIn("--text-file", output)
        self.assert_only_status(12, "Code")   # still the first call alone

    def test_a_text_given_as_a_key_is_refused(self):
        self.ticket_with_text("R-12", "To do")
        self.worktree(BRANCH)
        self.event("opened", "--branch", BRANCH, "--ticket", f"R-12 {TEXT}", code=2)
        self.assertEqual(self.sent(), [])


if __name__ == "__main__":
    unittest.main()
