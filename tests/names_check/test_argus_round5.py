"""Argus round 5: refusals for the plausible forms left open (author's decision of 30/12).

D1 (two lines, no accent, "_" or "-", letter case), O1 to O5, O7, D2, D4, D5, through
the command "push". Invented names only, throwaway repositories.
O6 and O8 are written limits and are not tested.

Interfaces assumed here:
- D4: an admitted push prints one line "check-names: not searched: <n>" (stdout or stderr),
  n being the team names of the extract that the check does not search (short, made of
  common words, or listed as generic). No name. With n = 0 the line may be absent.
- D5: optional settings key "recorded_counts": {"names list": <n>}, n being the entries
  (neither blank nor "#") counted when the list was reviewed. Fewer than half of n left
  refuses, reason "names list". Exactly half lost is admitted.
"""

import base64
import re
import unittest

import test_argus_round2 as two
import test_check_names as cn

FIRST, SECOND = cn.TEAM.split()                   # Grumlo Quibbles
PLAIN = "Queblor"                                 # cn.ACCENT without its accent
APOSTROPHE_NAME = "Brol d'Azur"
SHORT_NAME = "Oru"                                # 3 letters: compared with its case
CAPS_NAME = "BRIMVOX"                             # all capitals: compared with its case
CURLY_MARK = "\N{RIGHT SINGLE QUOTATION MARK}"
BACKSLASH = chr(92)

# built here so that this file holds nothing a secret scanner would refuse
TOKEN = "gh" + "p_" + "Ab3x" * 9
CLOUD_KEY = "AK" + "IA" + "Q7ZK" * 4
PASSWORD = "$" + "Tr0ub4dor9x"
ADDRESS = "postgres:" + "//app:" + PASSWORD + "@db.example.invalid/main"
JSON_BREAK = BACKSLASH + "n"
JSON_ACCENT = "Qu" + BACKSLASH + "u00e9blor"

PAYLOAD = base64.b64encode(bytes(range(1, 97))).decode()


class Forms(two.Real):
    def setUp(self):
        super().setUp()
        names = self.sources["names list"]
        names.write_text(names.read_text(encoding="utf-8") + "%s\n%s\n%s\n" % (
            APOSTROPHE_NAME, SHORT_NAME, CAPS_NAME), encoding="utf-8")

    def fresh(self):
        """Back to the base, so that one form cannot refuse for the next."""
        self.git(self.repo, "reset", "-q", "--hard", self.base)

    def assert_refused(self, stdin=None, hidden=(), reasons=("finding",)):
        done = self.refused_any(reasons, **({} if stdin is None else {"stdin": stdin}))
        for word in tuple(hidden) + cn.FORBIDDEN_IN_OUTPUT:
            self.assertNotIn(word.lower(), done.text.lower())

    def each_file(self, cases, name="docs/note.md", **kwargs):
        for case, text in cases:
            with self.subTest(case=case):
                self.fresh()
                self.add({name: text})
                self.assert_refused(**kwargs)

    def each_message(self, cases, **kwargs):
        for case, message in cases:
            with self.subTest(case=case):
                self.fresh()
                self.add(message="change\n\n" + message)
                self.assert_refused(**kwargs)

    def each_path(self, paths, **kwargs):
        for path in paths:
            with self.subTest(path=path):
                self.fresh()
                self.add({path: "plain\n"})
                self.assert_refused(**kwargs)

    def each_ref(self, refs, **kwargs):
        for ref in refs:
            with self.subTest(ref=ref):
                self.fresh()
                sha = self.add()
                self.assert_refused(stdin=self.line(sha, ref), **kwargs)


class D1SplitOverTwoLines(Forms):
    CASES = (("wrapped", "about %s\n%s today\n" % (FIRST, SECOND)),
             ("indented", "- about %s\n  %s today\n" % (FIRST, SECOND)),
             ("windows line ends", "about %s\r\n%s today\r\n" % (FIRST, SECOND)))

    def test_a_team_name_split_over_two_lines_of_a_file_is_refused(self):
        self.each_file(self.CASES)

    def test_a_team_name_split_over_two_lines_of_a_commit_message_is_refused(self):
        self.each_message(self.CASES[:2])

    def test_the_two_words_far_apart_are_admitted(self):
        self.add({"docs/note.md": "%s rode away.\nThe other %s stayed.\n" % (FIRST, SECOND)})
        self.admitted()


class D1WithoutAccent(Forms):
    def test_in_a_file_and_in_a_message(self):
        self.each_file([("line", "about %s\n" % PLAIN)], hidden=(PLAIN,))
        self.each_message([("message", "about %s\n" % PLAIN.lower())], hidden=(PLAIN,))

    def test_in_a_path_and_in_a_branch(self):
        self.each_path(["docs/%s.md" % PLAIN.lower()], hidden=(PLAIN,))
        self.each_ref(["refs/heads/feat/%s" % PLAIN.lower()], hidden=(PLAIN,))


class D1Glued(Forms):
    CASES = (("underscore", "key grumlo_quibbles = 1\n"),
             ("hyphen", "see https://example.invalid/grumlo-quibbles\n"),
             ("name then underscore", "%s_export\n" % cn.NAME.lower()),
             ("underscore then name", "old_%s\n" % cn.NAME))

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=("grumlo_quibbles", "grumlo-quibbles"))

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=("grumlo_quibbles", "grumlo-quibbles"))


class D1AnyLetterCase(Forms):
    def test_a_short_or_all_capital_name_in_another_case_is_refused(self):
        self.each_file([(w, "about %s here\n" % w) for w in (
            SHORT_NAME.lower(), SHORT_NAME.upper(), CAPS_NAME.lower(), CAPS_NAME.title())],
            hidden=(CAPS_NAME,))

    def test_in_a_path_and_in_a_message(self):
        self.each_path(["docs/%s.md" % CAPS_NAME.lower()], hidden=(CAPS_NAME,))
        self.each_message([("short", "for %s\n" % SHORT_NAME.lower())])

    def test_a_short_name_inside_a_longer_word_is_admitted(self):
        self.add({"docs/corundum.md": "corundum and forums\n"})
        self.admitted()


class O1CurlyApostrophe(Forms):
    CURLY = APOSTROPHE_NAME.replace("'", CURLY_MARK)

    def test_in_a_file_and_in_a_message(self):
        self.each_file([("line", "about %s\n" % self.CURLY)], hidden=(self.CURLY,))
        self.each_message([("message", "about %s\n" % self.CURLY)], hidden=(self.CURLY,))

    def test_other_words_with_a_curly_apostrophe_are_admitted(self):
        self.add({"docs/note.md": "the author%ss l%sazur notes\n" % (CURLY_MARK, CURLY_MARK)})
        self.admitted()


class O2InvisibleOrSpecialHyphen(Forms):
    CASES = (
        ("zero width space", cn.LOCAL_ID.replace("-", "-\N{ZERO WIDTH SPACE}", 1)),
        ("soft hyphen", cn.LOCAL_ID.replace("local", "lo\N{SOFT HYPHEN}cal")),
        ("non breaking hyphen", cn.LOCAL_ID.replace("-", "\N{NON-BREAKING HYPHEN}")),
        ("unicode hyphen", cn.LOCAL_ID.replace("-", "\N{HYPHEN}")),
        ("case author", cn.AUTHOR_ID.replace("-", "\N{NON-BREAKING HYPHEN}")))

    def test_in_a_line_of_a_file(self):
        self.each_file([(c, "id %s\n" % v) for c, v in self.CASES])

    def test_in_a_commit_message(self):
        self.each_message([(c, "id %s\n" % v) for c, v in self.CASES])


class O3MarkupBetweenTheWords(Forms):
    CASES = (("bold", "**%s** %s\n" % (FIRST, SECOND)),
             ("underscores", "_%s_ _%s_\n" % (FIRST, SECOND)),
             ("code", "`%s` `%s`\n" % (FIRST, SECOND)),
             ("html", "<b>%s</b> <i>%s</i>\n" % (FIRST, SECOND)),
             ("link", "[%s](https://example.invalid/g) %s\n" % (FIRST, SECOND)))

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES[:2])

    def test_formatted_text_without_a_listed_name_is_admitted(self):
        self.add({"docs/note.md": "**Read** the <b>guide</b>, [here](https://example.invalid/g), "
                                  "_then_ `run` it.\n"})
        self.admitted()


class O4AccentWrittenAsACode(Forms):
    CASES = (("json escape", '{"team": "%s"}\n' % JSON_ACCENT),
             ("html name", "Qu&eacute;blor\n"),
             ("html decimal", "Qu&#233;blor\n"),
             ("html hexadecimal", "Qu&#xE9;blor\n"),
             ("address", "https://example.invalid/Qu%C3%A9blor\n"))
    HIDDEN = (JSON_ACCENT, "Qu&eacute;blor", "Qu%C3%A9blor")

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=self.HIDDEN)

    def test_in_a_commit_message(self):
        self.each_message([self.CASES[1], self.CASES[4]], hidden=self.HIDDEN)

    def test_other_coded_text_is_admitted(self):
        self.add({"docs/note.md": '{"a": "caf' + BACKSLASH + 'u00e9"} &eacute;t&#233; &amp; '
                                  "a%20b 100%\n"})
        self.admitted()


class O5DotOrFolder(Forms):
    def test_in_a_file_path(self):
        self.each_path(["docs/grumlo.quibbles.md", "docs/grumlo/quibbles.md"],
                       hidden=("grumlo.quibbles", "grumlo/quibbles"))

    def test_in_a_branch_name(self):
        self.each_ref(["refs/heads/feat/grumlo.quibbles", "refs/heads/grumlo/quibbles"],
                      hidden=("grumlo.quibbles", "grumlo/quibbles"))

    def test_the_two_words_in_folders_apart_are_admitted(self):
        sha = self.add({"docs/grumlo/notes/quibbles.md": "plain\n"})
        self.admitted(stdin=self.line(sha, "refs/heads/feat/notes.v2/draft"))


class O7EmbeddedAsBase64(Forms):
    def refuse(self, name, text):
        self.add({name: text})
        self.assert_refused(reasons=("finding", "push input"), hidden=(PAYLOAD,))

    def test_an_image_in_a_markdown_file(self):
        self.refuse("docs/note.md", "![x](data:image/png;base64,%s)\n" % PAYLOAD)

    def test_an_image_in_an_svg_export(self):
        self.refuse("docs/drawing.svg", '<svg><image xlink:href="data:image/jpeg;base64,%s"/>'
                                        "</svg>\n" % PAYLOAD)

    def test_a_file_in_a_web_page(self):
        self.refuse("docs/page.html", '<a href="data:application/pdf;base64,%s">x</a>\n'
                    % PAYLOAD)

    def test_an_image_output_of_a_notebook(self):
        self.refuse("demo.ipynb", '{"cells": [{"cell_type": "code", "outputs": [\n'
                    ' {"output_type": "display_data", "data": {\n'
                    '  "image/png": "%s"}}]}]}\n' % PAYLOAD)

    def test_text_about_base64_and_digests_is_admitted(self):
        self.add({"docs/note.md": "Encode the data: use base64.\nsha256:%s\n" % ("0a1b" * 16),
                  "demo.ipynb": '{"cells": [{"outputs": [{"data": {"text/plain": "42"}}]}]}\n'})
        self.admitted()


class D2SecretGlued(Forms):
    def cases(self):
        return (("after a JSON line break", '{"log": "first%s%s"}\n' % (JSON_BREAK, TOKEN)),
                ("after %3D in an address", "https://example.invalid/?t%3D" + TOKEN + "\n"),
                ("after a letter", "key" + TOKEN + "\n"),
                ("after a digit", "1" + TOKEN + "\n"),
                ("cloud key after a JSON line break", '"a%s%s"\n' % (JSON_BREAK, CLOUD_KEY)))

    def test_in_a_line_of_a_file(self):
        self.each_file(self.cases(), hidden=(TOKEN, CLOUD_KEY))

    def test_in_a_commit_message(self):
        self.each_message(self.cases()[:2], hidden=(TOKEN,))

    def test_an_address_whose_password_begins_with_a_dollar_is_refused(self):
        self.each_file([("line", "url = %s\n" % ADDRESS)], hidden=(PASSWORD,))
        self.each_message([("message", "uses %s\n" % ADDRESS)], hidden=(PASSWORD,))

    def test_addresses_without_a_password_and_a_bare_prefix_are_admitted(self):
        self.add({"docs/note.md": "postgres://app@db.example.invalid/main\n"
                                  "https://app:" + "<pass" + "word>" + "@example.invalid/\n"
                                  "a graph_paper file, the gh" + "p_ prefix alone\n"})
        self.admitted()


class D4NamesNeverSearched(two.Real):
    NEVER = ("Qzo", "Data Platform", "Vellum Kestrel")   # short, common words, generic

    def extract(self, *names):
        self.sources["team extract"].write_text(
            "referential_teams:\n" + "".join("- name: %s\n" % n for n in names))
        self.generic_path.write_text("Vellum Kestrel\n")

    def counts(self, done):
        return re.findall(r"(?m)^check-names: not searched: (\d+)\b", done.text)

    def test_the_number_is_printed_and_no_name(self):
        self.extract(cn.TEAM, *self.NEVER)
        self.add()
        done = self.admitted()
        self.assertEqual(self.counts(done), ["3"], done.text)
        for name in self.NEVER + (cn.TEAM,):
            self.assertNotIn(name.lower(), done.text.lower())

    def test_every_searched_team_name_gives_no_count_above_zero(self):
        self.extract(cn.TEAM)
        self.add()
        self.assertIn(self.counts(self.admitted()), ([], ["0"]))


class D5NamesListThatLostItsLines(two.Real):
    RECORDED = 10

    def names(self, kept, comments=0):
        entries = [cn.NAME] + ["Invented%dname" % n for n in range(1, kept)]
        self.sources["names list"].write_text(
            "".join("# line %d\n\n" % n for n in range(comments))
            + "".join(e + "\n" for e in entries), encoding="utf-8")
        self.settings(recorded_counts={"names list": self.RECORDED})
        self.add()

    def test_a_whole_or_longer_list_is_admitted(self):
        self.names(12)
        self.admitted()

    def test_a_list_that_lost_exactly_half_is_admitted(self):
        self.names(5)
        self.admitted()

    def test_a_list_that_lost_more_than_half_is_refused(self):
        self.names(4)
        self.refused("names list")

    def test_a_list_cut_to_one_line_is_refused(self):
        self.names(1)
        self.refused("names list")

    def test_comments_and_blank_lines_do_not_count(self):
        self.names(4, comments=20)
        self.refused("names list")


if __name__ == "__main__":
    unittest.main()
