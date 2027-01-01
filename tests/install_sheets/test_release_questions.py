"""The release notes ask three questions and the next framing quotes the totals: read in the rendered sheets.

    python3.15 -I -B -m unittest discover -s tests/install_sheets -p test_release_questions.py
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_install_sheets as base  # noqa: E402

HEADING = "## Was it useful?"
QUESTIONS = ("I used it.", "It changed a decision.", "I would miss it.")


class SheetCase(unittest.TestCase):
    setUp = base.InstallSheets.setUp
    write = base.InstallSheets.write
    write_settings = base.InstallSheets.write_settings
    run_tool = base.InstallSheets.run_tool
    render = base.InstallSheets.render

    def sheet(self, name):
        self.settings["folders"]["workshop"] = "~/Workshop-Lab"
        self.write_settings()
        self.render()
        return (self.out / ".claude" / "agents" / f"{name}.md").read_text(encoding="utf-8")


class ReleaseNotes(SheetCase):
    def test_the_template_of_the_release_notes_ends_with_the_three_questions(self):
        sheet = self.sheet("calliope")
        template = re.search(r"\n## Release notes\n.*?\n```\n(.*?)\n```\n", sheet, re.DOTALL)
        self.assertIsNotNone(template, "no template of the release notes")
        headings = re.findall(r"^## .*$", template.group(1), re.MULTILINE)
        self.assertEqual(headings[-1], HEADING)
        section = template.group(1).split(HEADING, 1)[1]
        for words in ("After a few days of use", "Answering is optional.", *QUESTIONS):
            with self.subTest(words=words):
                self.assertIn(words, section)
        places = [section.index(question) for question in QUESTIONS]
        self.assertEqual(places, sorted(places))
        self.assertIsNone(re.search(r"\bname\b", section, re.IGNORECASE), "a name is asked")

    def test_the_sheet_says_that_the_section_is_in_the_notes_of_every_release(self):
        outside = re.sub(r"```.*?```", "", self.sheet("calliope"), flags=re.DOTALL)
        lines = [line for line in outside.splitlines() if "Was it useful?" in line]
        self.assertTrue(any("notes of every release" in line for line in lines), lines)


class NextFraming(SheetCase):
    def test_the_sheet_of_nestor_names_the_answers_file_among_his_own_files(self):
        own = [line for line in self.sheet("nestor").splitlines() if "Own files:" in line]
        self.assertEqual(len(own), 1)
        self.assertIn("~/Workshop-Lab/release-answers.json", own[0])

    def test_nestor_quotes_the_totals_or_unknown_without_naming_anyone_or_starting_anything(self):
        sheet = self.sheet("nestor")
        for said in (
            r"totals of the latest release",
            r"\bunknown\b",
            r"never says? or guess(es)? who answered",
            r"no ticket\b[^.]*\bno verdict",
            r"[Tt]he author decides",
        ):
            with self.subTest(said=said):
                self.assertRegex(sheet, said)

    def test_nestor_takes_the_latest_published_release_and_says_unknown_when_it_has_no_answer(self):
        self.assertRegex(self.sheet("nestor"), r"latest published one\b[^.]*\bunknown\b[^.]*\bno answer\b")


if __name__ == "__main__":
    unittest.main()
