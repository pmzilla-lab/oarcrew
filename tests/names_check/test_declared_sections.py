"""A labels section the settings declare must be in the labels file."""

import unittest

from nc_case import MARK, TEAM, CheckCase

BOTH = ["referential_teams", "catalogue_teams"]
ONE_MISSPELT = "referential_teams:\n- name: %s\ncatalog_teams:\n- name: Vortexia Labs\n" % TEAM
ONE_ABSENT = "referential_teams:\n- name: %s\n" % TEAM


class DeclaredSections(CheckCase):
    def extract(self, text):
        self.settings(labels=self.labels(sections=BOTH))
        self.sources["team extract"].write_text(text)
        self.add()

    def test_a_declared_section_absent_from_the_labels_file_refuses_a_push(self):
        for case, text in (("misspelt", ONE_MISSPELT), ("absent", ONE_ABSENT)):
            with self.subTest(case=case):
                self.extract(text)
                self.refused("team extract")

    def test_a_declared_section_absent_from_the_labels_file_refuses_count(self):
        for case, text in (("misspelt", ONE_MISSPELT), ("absent", ONE_ABSENT)):
            with self.subTest(case=case):
                self.extract(text)
                before = self.state_path.read_bytes()
                done = self.author(["count"])
                self.assertEqual(done.returncode, 2, done.text)
                self.assertIn(MARK + "team extract", done.stderr)
                self.assertEqual(self.state_path.read_bytes(), before)

    def test_a_present_but_empty_section_is_admitted_when_another_holds_labels(self):
        # as the present check: it refuses only when the sections give no label at all
        for case, empty in (("empty list", "catalogue_teams: []\n"), ("no value", "catalogue_teams:\n")):
            with self.subTest(case=case):
                self.extract(ONE_ABSENT + empty)
                self.admitted()
                done = self.author(["count"])
                self.assertEqual(done.returncode, 0, done.text)


if __name__ == "__main__":
    unittest.main()
