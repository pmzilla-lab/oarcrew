"""Argus round 6: refusals for N28 to N31, N33 and N34 (hook-checks-argus-6.md), with the
author's decisions on N31. Invented names only, throwaway repositories.

N31: a two-word listed name is searched in both orders, separated by a space, a comma, "_" or
"-", and written as one word in both orders when it has 6 letters or more once joined.
Written limits, with no refusal test: a spelling absent from the list, a name split over two
numbered lines, a tag or a link between the two words, and any writing that no written rule
describes.

Interfaces assumed here:
- N33: when a finding is in a path alone, the refusal prints "file number <n>", n being the
  1-based rank of the file among the files of the commit (git's order), never the path, never
  "line None", and a git command with --name-only that lists the files in that order.
"""

import unittest

import test_argus_round5 as five
import test_check_names as cn

FIRST, SECOND = cn.TEAM.split()                   # Grumlo Quibbles
B = chr(92)                                       # one backslash


class Listed(five.Forms):
    """Forms with more invented names in the sensitive-names list."""

    LISTED = ()

    def setUp(self):
        super().setUp()
        names = self.sources["names list"]
        names.write_text(names.read_text(encoding="utf-8")
                         + "".join(n + "\n" for n in self.LISTED), encoding="utf-8")

    def clean(self, text):
        self.add({"docs/note.md": text}, message="change\n\n" + text)
        self.admitted()


class N28DecodingKeepsTheLetters(Listed):
    LISTED = ("Team Rocket", "Nordic Quibbles", "Data Quibbles")
    CASES = (
        ("windows path", "docs" + B + "team-rocket.md\n"),
        ("windows path with a drive", "C:" + B + "work" + B + "nordic_quibbles.md\n"),
        ("database search", "LIKE '%data_quibbles%'\n"))
    HIDDEN = ("team-rocket", "nordic_quibbles", "data_quibbles")

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=self.HIDDEN)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=self.HIDDEN)

    def test_windows_paths_and_searches_without_a_listed_name_are_admitted(self):
        self.clean("docs" + B + "test-run.md C:" + B + "work" + B + "new_notes.md\n"
                   "LIKE '%data_table%' 50%de reste\n")


class N29TextCodedTwice(Listed):
    CASES = (
        ("login page address",
         "?os_destination=%2Fdisplay%2F" + FIRST + "%2520" + SECOND + "\n"),
        ("json inside json", "Qu" + B * 2 + "u00e9blor\n"),
        ("log inside json", "Qu" + B * 2 + "303" + B * 2 + "251blor\n"),
        ("html source in a page", "Qu&amp;eacute;blor\n"),
        ("html coded three times", "Qu&amp;amp;eacute;blor\n"))
    HIDDEN = ("%2520", "u00e9blor", "251blor", "eacute;blor")

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=self.HIDDEN)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=self.HIDDEN)

    def test_the_same_codes_without_a_listed_name_are_admitted(self):
        self.clean("?to=%2Fdisplay%2Fuser%2520guide caf" + B * 2 + "u00e9 caf"
                   + B * 2 + "303" + B * 2 + "251 &amp;eacute;t&amp;amp;#233; 100%25\n")


O_STROKE = "V\N{LATIN SMALL LETTER O WITH STROKE}lzan"
L_STROKE = "K\N{LATIN SMALL LETTER L WITH STROKE}imbo"
D_STROKE = "\N{LATIN CAPITAL LETTER D WITH STROKE}revik"
UMLAUT = "Gr\N{LATIN SMALL LETTER U WITH DIAERESIS}mler"


def misread(text):
    """UTF-8 bytes opened as Windows text, as a spreadsheet does with a CSV file."""
    return text.encode("utf-8").decode("cp1252")


class N30AccentedLetterSpelledOtherwise(Listed):
    LISTED = (O_STROKE, L_STROKE, D_STROKE, UMLAUT)
    CASES = (
        ("accent read in the wrong encoding", "about %s\n" % misread(cn.ACCENT)),
        ("umlaut read in the wrong encoding", "about %s\n" % misread(UMLAUT)),
        ("umlaut typed as two letters", "about Gruemler\n"),
        ("o with stroke typed o", "about Volzan\n"),
        ("l with stroke typed l", "about Klimbo\n"),
        ("d with stroke typed d", "about Drevik\n"))
    HIDDEN = (misread(cn.ACCENT), misread(UMLAUT), "Gruemler", "Volzan", "Klimbo", "Drevik")

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=self.HIDDEN)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=self.HIDDEN)

    def test_ordinary_words_are_admitted(self):
        self.clean("a blue poem, the true value does rise; %s\n"
                   % misread("caf\N{LATIN SMALL LETTER E WITH ACUTE}"))


class N31TwoWordsInBothOrders(Listed):
    CASES = tuple(
        ("%s, %r" % (order, between), "about %s%s%s today\n" % (one, between, two))
        for order, one, two in (("listed order", FIRST, SECOND),
                                ("reverse order", SECOND, FIRST))
        for between in (" ", ",", ", ", "_", "-"))
    HIDDEN = tuple((SECOND + s + FIRST).lower() for s in (",", "_", "-"))

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=self.HIDDEN)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=self.HIDDEN)

    def test_the_reverse_order_with_a_word_between_is_admitted(self):
        self.clean("%s and %s\n" % (SECOND, FIRST))


class N31TwoWordsWrittenAsOne(Listed):
    # joined, "Vor Tak" has 6 letters, "Vor Ta" 5
    LISTED = ("Vor Tak", "Vor Ta", "Al Bo")
    CASES = (
        ("code name", "class %s%s:\n" % (FIRST, SECOND)),
        ("hashtag", "#%s%s\n" % (FIRST.lower(), SECOND.lower())),
        ("address", "%s%s.example.invalid\n" % (FIRST.lower(), SECOND.lower())),
        ("reverse order", "see %s%s today\n" % (SECOND, FIRST)),
        ("six letters", "about vortak\n"),
        ("six letters, reverse order", "about TakVor\n"))
    HIDDEN = ((FIRST + SECOND).lower(), (SECOND + FIRST).lower(), "vortak", "takvor")

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=self.HIDDEN)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=self.HIDDEN)

    def test_under_six_letters_the_joined_word_is_admitted(self):
        self.clean("about vorta and TaVor, albo and BoAl\n")


class N33NameInAPathAlone(Listed):
    PATHS = ("docs/%s.md" % cn.NAME.lower(), "docs/grumlo_quibbles.md")

    def test_the_rank_of_the_file_is_printed_and_never_the_path(self):
        for path in self.PATHS:
            with self.subTest(path=path):
                self.fresh()
                # two files sort before it, one after: its rank is 3
                self.add({"b.md": "plain\n", "c.md": "plain\n", path: "plain\n",
                          "e.md": "plain\n"})
                done = self.refused_any(("finding",))
                self.assertRegex(done.stderr, r"\bfile number 3\b")
                self.assertNotIn("None", done.stderr)
                self.assertRegex(done.stderr, r"\bgit\b[^\n]*--name-only")
                for hidden in (path, cn.NAME, "grumlo"):
                    self.assertNotIn(hidden.lower(), done.text.lower())

    def test_the_same_files_with_clean_paths_are_admitted(self):
        self.add({"b.md": "plain\n", "c.md": "plain\n", "docs/notes.md": "plain\n"})
        self.admitted()


class N34SpecialHyphenAtALineEnd(Listed):
    CASES = tuple(
        (case, "about Grum%s\nlo %s today\n" % (hyphen, SECOND)) for case, hyphen in (
            ("soft hyphen", "\N{SOFT HYPHEN}"),
            ("unicode hyphen", "\N{HYPHEN}"),
            ("non breaking hyphen", "\N{NON-BREAKING HYPHEN}")))

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES)

    def test_other_words_cut_by_these_hyphens_are_admitted(self):
        self.clean("to co\N{SOFT HYPHEN}\noperate and re\N{HYPHEN}\nuse it\n")


if __name__ == "__main__":
    unittest.main()
