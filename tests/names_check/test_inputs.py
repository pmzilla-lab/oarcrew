"""The three inputs: a push, a range of commits, a free text. Invented values only."""

import json
import unittest

from nc_case import AUTHOR_ID, LOCAL_ID, MARK, NAME, SECRET, CheckCase

LISTED = "Grumlo Quibbles"
REGISTER = "decided in R-20261231-16"
REPORT = "check-names: register number: "


class Inputs(CheckCase):
    def setUp(self):
        super().setUp()
        self.sources["names list"].write_text(
            "%s\n%s\nJean-Paul Quibbles\n" % (NAME, LISTED), encoding="utf-8")

    def no_name(self, done):
        for word in ("grumlo", "quibbles"):
            self.assertNotIn(word, done.text.lower())

    def report_of(self, done):
        report = json.loads(done.stdout)
        self.assertEqual(set(report["not_examined"]), {"binary", "size", "files"}, done.text)
        return report


class TheSameNameInTheThreeInputs(Inputs):
    def test_an_added_line_of_a_push_is_refused(self):
        self.add({"a.txt": "about %s\n" % LISTED})
        self.no_name(self.refused("finding"))

    def test_a_commit_of_a_range_is_refused(self):
        self.add({"a.txt": "about %s\n" % LISTED})
        done = self.run_range()
        self.assertEqual(done.returncode, 1, done.text)
        self.assertTrue(self.report_of(done)["findings"], done.text)
        self.no_name(done)

    def test_a_text_is_refused(self):
        done = self.run_text("about %s\n" % LISTED)
        self.assertEqual(done.returncode, 1, done.text)
        self.no_name(done)


class NoProductRepository(Inputs):
    def test_a_clean_push_is_admitted_with_the_laid_settings_and_lists_alone(self):
        self.add()
        self.admitted()

    def test_a_listed_name_is_refused_with_the_laid_settings_and_lists_alone(self):
        self.add({"a.txt": NAME + "\n"})
        self.refused("finding")


class ThePublicationContract(Inputs):
    def test_a_clean_range_reports_tip_base_findings_warnings_and_what_was_not_read(self):
        tip = self.add()
        done = self.run_range(extra=["--branch", "main"])
        self.assertEqual(done.returncode, 0, done.text)
        report = self.report_of(done)
        self.assertEqual(report["tip"], tip)
        self.assertEqual(report["base"]["sha"], self.base)
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["warnings"], [])
        self.assertEqual([report["not_examined"][k] for k in ("binary", "size", "files")],
                         [0, 0, []])

    def test_the_range_starts_at_origin_main_and_not_at_the_recorded_base(self):
        middle = self.add({"a.txt": NAME + "\n"})
        self.add({"b.txt": "plain\n"})
        done = self.run_range(base=middle)
        self.assertEqual(done.returncode, 0, done.text)
        self.assertEqual(self.report_of(done)["base"]["sha"], middle)

    def test_a_branch_name_given_with_the_range_is_searched(self):
        self.add()
        done = self.run_range(extra=["--branch", "feat/" + NAME.lower()])
        self.assertEqual(done.returncode, 1, done.text)
        self.assertNotIn(NAME.lower(), done.text.lower())


class TheSameKindsInARangeAndAText(Inputs):
    """A label, both identifiers and a token: refused by the range and the text, not by push only."""

    LABEL = "Mirvale Stack"

    def setUp(self):
        super().setUp()
        self.sources["team extract"].write_text("referential_teams:\n- name: %s\n" % self.LABEL)

    def refused_unprinted(self, done, value):
        self.assertEqual(done.returncode, 1, done.text)
        self.assertNotIn(value.lower(), done.text.lower())

    def test_a_range_refuses_a_label_both_identifiers_and_a_token(self):
        for case, value in (("label", self.LABEL), ("identifiers file", LOCAL_ID),
                            ("case author", AUTHOR_ID), ("token", SECRET)):
            with self.subTest(case=case):
                self.git(self.repo, "reset", "-q", "--hard", self.base)
                self.add({"a.txt": "about %s\n" % value})
                done = self.run_range()
                self.refused_unprinted(done, value)
                self.assertTrue(self.report_of(done)["findings"], done.text)

    def test_a_text_refuses_a_label_and_both_identifiers(self):
        for case, value in (("label", self.LABEL), ("identifiers file", LOCAL_ID),
                            ("case author", AUTHOR_ID)):
            with self.subTest(case=case):
                self.refused_unprinted(self.run_text("about %s\n" % value), value)

    def test_a_range_with_a_binary_file_is_never_clean_and_silent(self):
        self.add({"blob.bin": b"\x00\x01\x02 plain \x00\xff"})
        done = self.run_range()
        self.assertIn(done.returncode, (0, 1, 2), done.text)
        if done.returncode == 0:
            self.assertGreaterEqual(self.report_of(done)["not_examined"]["binary"], 1, done.text)


class RegisterNumbers(Inputs):
    def add_line_four(self, text):
        return self.add({"notes.md": "one\ntwo\nthree\n%s\n" % text})

    def reports(self, done):
        return [l for l in done.stderr.splitlines() if l.startswith(REPORT)]

    def test_in_a_push_it_is_reported_and_admitted(self):
        self.add_line_four(REGISTER)
        self.assertEqual(self.reports(self.admitted()), [REPORT + "notes.md, line 4"])

    def test_in_a_range_it_is_reported_and_is_no_finding_and_no_warning(self):
        self.add_line_four(REGISTER)
        done = self.run_range()
        self.assertEqual(done.returncode, 0, done.text)
        self.assertEqual(self.reports(done), [REPORT + "notes.md, line 4"])
        report = self.report_of(done)
        self.assertEqual((report["findings"], report["warnings"]), ([], []))

    def test_in_a_text_it_gives_the_line_of_the_text(self):
        done = self.run_text("The queue is empty\n%s\n" % REGISTER)
        self.assertEqual(done.returncode, 0, done.text)
        self.assertEqual(self.reports(done), [REPORT + "text, line 2"])

    def test_in_a_commit_message(self):
        self.add(message="change\n\n" + REGISTER)
        self.assertEqual(self.reports(self.admitted()), [REPORT + "message, line 3"])

    def test_in_a_file_path(self):
        self.add({"docs/R-12.md": "plain\n"})
        self.assertEqual(self.reports(self.admitted()), [REPORT + "path, file number 1"])

    def test_in_a_branch_name(self):
        sha = self.add()
        done = self.admitted(stdin=self.line(sha, "refs/heads/feat/R-12"))
        self.assertEqual(self.reports(done), [REPORT + "ref"])

    def test_the_path_of_a_finding_is_given_as_its_file_number(self):
        self.add({"docs/%s.md" % NAME.lower(): "plain\n%s\n" % REGISTER})
        done = self.refused("finding")
        self.assertEqual(self.reports(done), [REPORT + "file number 1, line 2"])

    def test_near_writings_are_not_reported(self):
        self.add_line_four("PR-12 r-12 XR-12 _R-12 R-next")
        self.assertEqual(self.reports(self.admitted()), [])


class TicketText(Inputs):
    """ticket_life.py writes nothing on 1 or 2: covered by tests/ticket_life/test_text_check.py."""

    def answer(self, text, code, **kwargs):
        done = self.run_text(text, **kwargs)
        self.assertEqual(done.returncode, code, done.text)
        self.no_name(done)
        self.assertNotIn(SECRET, done.text)
        return done

    def test_a_clean_text_is_admitted(self):
        self.answer("The queue is empty\n", 0)

    def test_an_empty_text_is_admitted(self):
        self.answer("", 0)

    def test_a_listed_name_in_reverse_order_is_refused(self):
        self.answer("ask Quibbles Jean-Paul\n", 1)

    def test_a_token_is_refused(self):
        self.answer("use %s\n" % SECRET, 1)

    def test_bytes_that_are_not_utf8_cannot_be_checked(self):
        self.answer("The queue is empty\n", 0)
        done = self.answer(b"\xff\xfe\xff\n", 2)
        self.assertIn(MARK, done.stderr)

    def test_a_clean_text_cannot_be_checked_without_the_names_list(self):
        self.arm()
        self.sources["names list"].unlink()
        done = self.answer("The queue is empty\n", 2, arm=False)
        self.assertIn(MARK + "names list", done.stderr)


if __name__ == "__main__":
    unittest.main()
