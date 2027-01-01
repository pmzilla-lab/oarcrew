"""Plausible writings, lifted limits of the present check. Invented names only."""

import unittest

from nc_case import CheckCase

B = chr(92)
LISTED = ("Jean-Paul Quibbles", "R&D Quibbles", "N\N{LATIN SMALL LETTER E WITH ACUTE}rval Quibbles",
          "Ana Maria Quibbles")


class Lifted(CheckCase):
    def setUp(self):
        super().setUp()
        self.sources["names list"].write_text("".join(n + "\n" for n in LISTED),
                                              encoding="utf-8")
        self.sources["team extract"].write_text("referential_teams:\n- name: Ops/Data\n")

    def fresh(self):
        self.git(self.repo, "reset", "-q", "--hard", self.base)

    def refused_writing(self, stdin=None):
        done = self.refused("finding", **({} if stdin is None else {"stdin": stdin}))
        self.assertNotIn("quibbles", done.text.lower())

    def in_lines(self, writings):
        for writing in writings:
            with self.subTest(place="line", writing=writing):
                self.fresh()
                self.add({"a.txt": "about %s today\n" % writing})
                self.refused_writing()

    def in_messages(self, writings):
        for writing in writings:
            with self.subTest(place="message", writing=writing):
                self.fresh()
                self.add(message="change\n\nabout %s today" % writing)
                self.refused_writing()

    def in_paths(self, writings):
        for writing in writings:
            with self.subTest(place="path", writing=writing):
                self.fresh()
                self.add({"docs/%s.md" % writing: "plain\n"})
                self.refused_writing()

    def in_refs(self, writings):
        for writing in writings:
            with self.subTest(place="ref", writing=writing):
                self.fresh()
                sha = self.add()
                self.refused_writing(self.line(sha, "refs/heads/feat/" + writing))

    def admitted_lines(self, writings):
        for writing in writings:
            with self.subTest(writing=writing):
                self.fresh()
                self.add({"a.txt": "about %s today\n" % writing})
                self.admitted()


class TwoPartNames(Lifted):
    WRITINGS = ("Quibbles, Jean-Paul", "quibbles_jean_paul", "JeanPaulQuibbles", "Quibbles R&D",
                "RDQuibbles")

    def test_in_a_line(self):
        self.in_lines(self.WRITINGS)

    def test_in_a_message(self):
        self.in_messages(self.WRITINGS)

    def test_in_a_path(self):
        self.in_paths(("quibbles_jean_paul", "JeanPaulQuibbles", "RDQuibbles"))

    def test_in_a_ref(self):
        self.in_refs(("quibbles_jean_paul", "JeanPaulQuibbles", "RDQuibbles"))

    def test_one_part_alone_is_admitted(self):
        self.admitted_lines(("Jean-Paul", "Quibbles"))


class ThreeWordsLastWordFirst(Lifted):
    WRITINGS = ("Quibbles Ana Maria", "Quibbles, Ana Maria", "quibbles_ana_maria")

    def test_in_a_line(self):
        self.in_lines(self.WRITINGS)

    def test_in_a_message(self):
        self.in_messages(self.WRITINGS)

    def test_in_a_path_and_a_ref(self):
        self.in_paths(("quibbles_ana_maria",))
        self.in_refs(("quibbles_ana_maria",))

    def test_the_first_words_alone_are_admitted(self):
        self.admitted_lines(("Ana Maria",))


class LabelOfCommonWords(Lifted):
    WRITINGS = ("Ops/Data", "Ops-Data", "ops_data", "Ops & Data")

    def test_any_sign_between_the_words_is_refused_in_a_line(self):
        self.in_lines(self.WRITINGS)

    def test_any_sign_between_the_words_is_refused_in_a_message(self):
        self.in_messages(self.WRITINGS)

    def test_a_sign_between_the_words_is_refused_in_a_ref(self):
        self.in_refs(("ops-data", "ops_data"))

    def test_a_plain_space_is_admitted(self):
        self.admitted_lines(("ops data",))


class WindowsPathInsideJson(Lifted):
    """One part read as written (the backslash before "n"), another decoded (the accent)."""

    LINE = '"C:' + B * 2 + "n" + B + 'u00e9rval quibbles"'

    def test_in_a_line(self):
        self.add({"a.json": self.LINE + "\n"})
        self.refused_writing()

    def test_in_a_message(self):
        self.add(message="change\n\n" + self.LINE)
        self.refused_writing()

    def test_a_path_without_a_listed_name_is_admitted(self):
        self.add({"a.json": '"C:' + B * 2 + "notes" + B * 2 + 'report"\n'})
        self.admitted()


if __name__ == "__main__":
    unittest.main()
