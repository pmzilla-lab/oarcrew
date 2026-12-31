"""The process rules in one place: one list, "to be carried", the count, the common order, sheets without it.

    python3 -I -m unittest discover -s tests/install_sheets -p 'test_process_rules.py' -q

The expected texts are those of design.md of the change process-rules-one-place, checked in the templates and in the
render on the invented settings of test_install_sheets.py.
"""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_install_sheets as base  # noqa: E402

ONE_LIST = "This file is the only list of the process rules. A sheet, a command, a skill or a brief cites a rule and never changes it; where one differs, this file prevails and the gap goes to Ulysses, but the stricter text holds for a protection. `CLAUDE.md`, the settings and the guards stay above this file."

C5_LINE = "each decision adds its line, and afterwards only its status changes;"
C5_PROCESS = "Process decision (it changes how every subject is worked; a decision on one subject is not one): its row enters with the status \"to be carried\" and names the rule or the row it replaces, or \"none\". It applies only once all of it is written on `main`, in the rule or the tool it changes (a sheet, a command or a skill counts as a tool); its status then becomes \"carried by\" followed by the number of the rule, or of the ticket when only a tool carries it. One exception applies at once, and still waits to be carried: a decision that protects real data or a secret; never one that lowers a protection. The status words are written in the language of the register (\"à porter\", \"portée par\" when it is `fr`); a status that begins with \"carried by\" or \"replaced\", in that language, moves its row to the archive as \"portée\" and \"remplacée\" do."
A1_ADDITION = " (a process decision is not applied then: its row is \"to be carried, déléguée\", C5)"

REGISTER_LINE = "The last line in force wins, with two exceptions: on a process rule, the rules file prevails and a row \"to be carried\" changes nothing yet, except as C5 says; on a stop, C1 prevails."
RULE_4_ADDITION = " (a row \"to be carried\" is not a contradiction)"
READ_FIRST = "the rules the sheet names, and C1, C5, B3, and \"Common order\" in section 1, which says when your step comes (section absent: say so and follow the brief)."

THEMIS_CARRIED = "A process decision enters \"to be carried\"; it becomes \"carried by\" and its number when Ulysses gives the commit of `main` that holds it, after you have read the text there (C5)."
THEMIS_REWRITE = "rewriting or deleting a register line, its status excepted (C5)."
THEMIS_EXCEPTION_ROLE = "write nothing, report it; one exception to the contradiction only (C5): a process decision that names the row it replaces is entered \"to be carried\"."
THEMIS_EXCEPTION_FORBIDDEN = "report it to Ulysses. One exception to the contradiction only (C5): a process decision that names the row it replaces is entered \"to be carried\"."

PROC_7 = "| PROC-7 | Process decisions still to be carried: their number | C5; register, rows in force whose status begins with \"to be carried\", in the language of the register | none | none; always printed, one line in section 4, 0 included | read by hand |"

COMMON_ORDER = "### Common order\n\nThe steps of a need, in order. The session chains them; a sheet does not repeat them. Ada opens the change (W1); the other roles add their sections when the subject calls for them.\n\n| Step | What | Who | If something goes wrong |\n|---|---|---|---|\n| 1 | Problem, scope, measure, stop threshold | Nestor | Not worth it: said when the release is composed |\n| 2 | Place in the queue | Ulysses | |\n| 3 | Journey and screen | Nausicaa | |\n| | **Direction validated, when the screen is new** | **The author** | |\n| 4 | Design, interfaces, errors | Epeios | A real limit: back to Nausicaa |\n| 5 | Assembly, requirements, tasks, self-check | Ada | A contradiction: back to its authors, once |\n| 6 | Review, one round (T3) | Athena (the whole), Penelope (the cases), Argus (when the session asks) | Ada corrects and quotes the line |\n| | **Spec validated** | **The author** | |\n| 7 | Tests, seen red | Penelope | |\n| 8 | Test check, one pass | Athena | Penelope corrects |\n| 9 | Code | Eumaeus | Three failures: stop; Ulysses sends it back to the one whose work is at fault |\n| 10 | Final opinion | Penelope | \"Not ready\": back to work. Reservations: in the report |\n| 11 | Archive (`/close`) | Janus | |\n| 12 | Review before the push, for a sensitive path (TD3) | Argus | Two rounds at most |\n| 13 | Push | Janus | |\n| 14 | Ordinary reading of `main`, with the complete pass the project sets | Argus | Blocking: head of the queue. The rest: backlog |\n\nSteps 1, 3, 4 and 10 are only for a new feature or a new screen; step 8 is only for a feature, a new screen or a sensitive path. For a fix, a touch-up or tooling, Ada writes the whole folder."

# Sheet, sentence withdrawn, sentence that takes its place.
SHEETS = (
    ("nestor.md", "You join only for a new feature or a new screen. Your sections of the proposal:", "Your sections of the proposal:"),
    ("nausicaa.md", "You join for a new feature or a new screen only. The UX content", "The UX content"),
    ("epeios.md", "You join a spec only for a new feature or a new screen. You write its `design.md`,", "For a new feature or a new screen, you write the `design.md` of the change,"),
    ("penelope.md", "Before validation of a new spec, in the same turn as Athena's review: walk", "Before validation of a new spec: walk"),
    ("penelope.md", "Athena then checks the tests once, before the code, for a feature, a new screen or a sensitive path; you correct what she finds.", "You correct what Athena's test check finds."),
    ("penelope.md", "Final opinion, for a new feature or screen (`test-strategy`): \"not ready\" returns the work; reservations go to the morning report.", "Final opinion (`test-strategy`): ready or \"not ready\", with your reservations."),
    ("janus.md", "One rule for a need: spec and code in the same branch, pushed once; no spec written ahead.", "Branch of a need: W24."),
)


def read(path):
    return path.read_text(encoding="utf-8")


def rule_row(text, number):
    rows = [line for line in text.splitlines() if line.startswith(f"| {number} |")]
    assert len(rows) == 1, f"{number}: {len(rows)} rows"
    return rows[0]


class Rules(unittest.TestCase):
    """docs/process/rules.md, which is not rendered."""

    def setUp(self):
        self.text = read(base.WORKSHOP / "docs" / "process" / "rules.md")

    def section_1(self):
        return self.text.split("\n## 1. Workflow\n", 1)[1].split("\n## 2. ", 1)[0].strip()

    def test_the_opening_paragraph_says_the_file_is_the_only_list(self):
        opening = self.text.split("\n## ", 1)[0].strip().split("\n\n")[1]
        self.assertTrue(opening.endswith(" " + ONE_LIST), opening)

    def test_c5_gives_a_process_decision_its_two_states_in_both_languages(self):
        row = rule_row(self.text, "C5")
        self.assertIn(C5_LINE, row)
        self.assertNotIn("each applied decision adds its line", row)
        self.assertIn(C5_PROCESS, row)

    def test_a1_does_not_apply_a_process_decision_settled_by_the_session(self):
        self.assertIn("with the option kept" + A1_ADDITION, rule_row(self.text, "A1"))

    def test_section_1_ends_with_the_common_order(self):
        section = self.section_1()
        self.assertTrue(section.endswith(COMMON_ORDER), section[-600:])

    def test_no_other_text_holds_the_table_of_the_order(self):
        header = "| Step | What | Who | If something goes wrong |"
        self.assertEqual(self.text.count(header), 1)
        others = [str(t) for t in base.templates() if header in read(base.WORKSHOP / t)]
        self.assertEqual(others, [])


class TextsFollowTheTools(unittest.TestCase):
    """What the texts say about a tool is what the tool does."""

    def test_section_12_gives_the_ticket_life_of_rule_w34(self):
        text = read(base.WORKSHOP / "docs" / "process" / "orchestration.md")
        section = text.split("\n## 12. Life of a ticket\n", 1)[1].split("\n## ", 1)[0]
        for expected in ("`Spec`", "`Code`", "green pass"):
            with self.subTest(expected=expected):
                self.assertIn(expected, section)
        self.assertNotIn("In progress", section)

    def test_c6_names_the_record_subcommand(self):
        text = read(base.WORKSHOP / "docs" / "process" / "rules.md")
        rows = [line for line in text.splitlines() if line.startswith("| C6 |") and "author_measures.py" in line]
        self.assertEqual(len(rows), 1, "one row of C6 cites the measures tool")
        self.assertIn("record", rows[0])
        self.assertFalse("consigner" in rows[0], "C6 still names the subcommand consigner")

    def test_the_guide_lists_only_the_step_files_that_are_read(self):
        (line,) = [line for line in read(base.WORKSHOP / "docs" / "setup.md").splitlines() if line.startswith("| `steps` |")]
        for read_file in ("fusions-auto.md", "launches.tsv"):
            self.assertIn(read_file, line)
        for gone in ("train-fin", ".zsh", "decisions/"):
            with self.subTest(gone=gone):
                self.assertNotIn(gone, line)


class SheetTexts:
    """The same texts, read in the templates and in the render. `sheet(folder, ...)` and `common_block()` find them."""

    def test_the_common_block_gives_the_rules_the_last_word_on_a_process_rule(self):
        text = self.common_block()
        self.assertIn(REGISTER_LINE, text)
        self.assertNotIn("The last line in force wins, except for a stop", text)
        self.assertIn("between a line and a rule" + RULE_4_ADDITION, text)

    def test_the_common_block_sends_every_agent_to_the_common_order(self):
        self.assertIn(READ_FIRST, self.common_block())

    def test_themis_changes_only_the_status_of_a_register_line(self):
        text = self.file("agents", "themis.md")
        self.assertIn("lines handed by Janus. " + THEMIS_CARRIED, text)
        self.assertIn(THEMIS_REWRITE, text)
        self.assertIn(THEMIS_EXCEPTION_ROLE, text)
        self.assertIn(THEMIS_EXCEPTION_FORBIDDEN, text)
        self.assertNotIn("rewriting or deleting a register line.", text)

    def test_the_report_counts_the_decisions_to_be_carried_in_one_row_after_proc_6(self):
        lines = self.file("skills", "morning-report", "SKILL.md").splitlines()
        self.assertIn(PROC_7, lines)
        self.assertTrue(lines[lines.index(PROC_7) - 1].startswith("| PROC-6 |"))
        self.assertEqual([line for line in lines if "to be carried" in line], [PROC_7])

    def test_the_sheets_no_longer_hold_the_sentences_on_the_order(self):
        for name, withdrawn, added in SHEETS:
            with self.subTest(sheet=name, withdrawn=withdrawn):
                text = self.file("agents", name)
                self.assertNotIn(withdrawn, text)
                self.assertIn(added, text)


class Templates(SheetTexts, unittest.TestCase):
    def file(self, *parts):
        return read(base.WORKSHOP.joinpath(*parts))

    def common_block(self):
        return read(base.WORKSHOP / base.COMMON_BLOCK)


class Render(SheetTexts, unittest.TestCase):
    """The render on the invented settings."""

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        tmp = Path(folder.name).resolve()
        project, cls.out = tmp / "project", tmp / "rendered"
        settings = copy.deepcopy(base.SETTINGS)
        project.mkdir()
        (project / "workshop.json").write_text(json.dumps(settings), encoding="utf-8")
        cited = [("rules", settings["process"]["rules"]), *settings["documents"].items()]
        for key, name in cited:
            if key not in ("common_block", "consumer_section"):
                (project / name).parent.mkdir(parents=True, exist_ok=True)
                (project / name).write_text(f"invented {key}\n", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "-I", str(base.SCRIPT), str(project), "--into", str(cls.out)],
            cwd=tmp, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr

    def file(self, *parts):
        return read(self.out.joinpath(".claude", *parts))

    def common_block(self):
        return read(self.out / base.SETTINGS["documents"]["common_block"])


if __name__ == "__main__":
    unittest.main()
