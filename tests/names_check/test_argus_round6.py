"""Argus round 6: refusals for N21 to N27 (hook-checks-argus-5.md and its triage).

Invented names only, throwaway repositories. The command "count" is
run from a throwaway laid folder, on invented lists only.

Interfaces assumed here:
- N25: a push without a recorded count is refused and the message names "count".
- N26: a refusal prints, on one line, the file and "line <n>", n being the line of the finding
  or of the start of the added block. A path that itself holds a finding is not printed.
- N27: "count" prints the previous and the new number when they differ, and the word
  "warning" when the new one is lower.
"""

import json
import re
import unittest

import test_argus_round2 as two
import test_argus_round5 as five
import test_check_names as cn

FIRST, SECOND = cn.TEAM.split()                   # Grumlo Quibbles
B = chr(92)                                       # one backslash
SIGNED_NAME = "Plonk & Tervi"                     # a listed name that holds a sign itself
OE_NAME = "B\N{LATIN SMALL LIGATURE OE}lvik"
AE_NAME = "Kr\N{LATIN SMALL LETTER AE}mor"
PLAIN_NAME = "Voelmar"                            # listed with two letters


def pair(before, between, after=""):
    """The two words of the team name with only this between them."""
    return before + FIRST + between + SECOND + after + "\n"


class N21LinkTargetOrHtmlAttribute(five.Forms):
    CASES = (
        ("link target", "[page](https://example.invalid/grumlo-quibbles)\n"),
        ("relative link", "[note](docs/grumlo_quibbles.md)\n"),
        ("address in angle brackets", "<https://example.invalid/grumlo-quibbles>\n"),
        ("html id", '<h2 id="grumlo-quibbles">Title</h2>\n'),
        ("html address, coded accent",
         '<a href="https://example.invalid/Qu%C3%A9blor">x</a>\n'),
        ("identifier in a link", "[x](docs/xq_local_ident.md)\n"))
    HIDDEN = ("grumlo-quibbles", "grumlo_quibbles", "Qu%C3%A9blor", "xq_local_ident")

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=self.HIDDEN)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=self.HIDDEN)

    def test_links_and_attributes_without_a_listed_name_are_admitted(self):
        self.add({"docs/note.md": "[page](https://example.invalid/user-guide) [n](docs/a_b.md)\n"
                                  "<https://example.invalid/g>\n"
                                  '<h2 id="first-steps">Title</h2> <a href="docs/x.md">x</a>\n'},
                 message="change\n\n[page](https://example.invalid/user-guide)")
        self.admitted()


class N22SignsBetweenTheWords(five.Forms):
    """One rule: a short run of signs that are neither letters nor digits hides nothing."""

    CASES = (
        ("escaped underscore", pair("", B + "_")),
        ("escaped hyphens", "xq" + B + "-local" + B + "-ident\n"),
        ("plus in a search address", pair("https://example.invalid/?q=", "+")),
        ("cut string", pair('("about ', ' "\n    "', ' today")')),
        ("nested quote", pair("> > about ", "\n> > ")),
        ("pasted diff", pair("+about ", "\n+")),
        ("dot in an address", pair("write to ", ".", "@example.invalid")),
        ("folders in a line", "see docs/grumlo/quibbles.md today\n"),
        ("comma separated", pair("", ",")),
        ("quoted comma separated", pair('"', '","', '"')),
        ("table cells", pair("| ", " | ", " |")),
        ("table rows", pair("| ", " |\n| ", " |")),
        ("arrow", pair("", " => ")),
        ("unicode arrow", pair("", " \N{RIGHTWARDS ARROW} ")),
        ("brackets and colons", pair("", "):: (")),
        ("apostrophe made a hyphen", "see brol-d-azur.md\n"),
        ("word cut at a line end", "about Grum-\nlo " + SECOND + " today\n"))
    HIDDEN = ("grumlo" + B + "_quibbles", "grumlo+quibbles", "grumlo.quibbles",
              "grumlo/quibbles", "brol-d-azur")

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=self.HIDDEN)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=self.HIDDEN)

    def test_clean_text_full_of_signs_is_admitted(self):
        text = ('("a long "\n    "text"), {"a": "b", "c": [1, 2]}\n'
                "> > quoted\n+added\n| one | two |\nx" + B + "_y ?q=one+two\n"
                "see docs/guide/setup.md, e.g. a.b.c => d :: e\nco-\noperate\n")
        self.add({"docs/note.md": text}, message="change\n\n" + text)
        self.admitted()

    def test_the_two_words_with_a_word_or_a_number_between_are_admitted(self):
        self.add({"docs/note.md": pair("", ", then ") + "\n" + pair("", " 42 ")})
        self.admitted()

    def test_the_two_words_in_two_paragraphs_are_admitted(self):
        self.add({"docs/note.md": pair("about ", ",\n\n- ")})
        self.admitted()


class N22SignInTheListedName(five.Forms):
    def setUp(self):
        super().setUp()
        names = self.sources["names list"]
        names.write_text(names.read_text(encoding="utf-8") + SIGNED_NAME + "\n",
                         encoding="utf-8")

    def test_the_name_written_with_other_signs_or_none_is_refused(self):
        self.each_file((("space only", "about Plonk Tervi\n"), ("plus", "?q=plonk+tervi\n"),
                        ("hyphen", "see plonk-tervi.md\n")),
                       hidden=("plonk tervi", "plonk+tervi", "plonk-tervi"))


class N23AccentWrittenByATool(five.Forms):
    CASES = (("git quoted path", "Qu" + B + "303" + B + "251blor\n"),
             ("python bytes", "Qu" + B + "xc3" + B + "xa9blor\n"),
             ("python text", "Qu" + B + "xe9blor\n"))

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=[text.strip() for _, text in self.CASES])

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=[text.strip() for _, text in self.CASES])

    def test_other_coded_text_is_admitted(self):
        self.add({"docs/note.md": "caf" + B + "303" + B + "251 caf" + B + "xc3" + B + "xa9 "
                                  "caf" + B + "xe9 C:" + B + "x " + B + "3 end\n"})
        self.admitted()


class N23JoinedLetters(five.Forms):
    def setUp(self):
        super().setUp()
        names = self.sources["names list"]
        names.write_text(names.read_text(encoding="utf-8")
                         + "".join(n + "\n" for n in (OE_NAME, AE_NAME, PLAIN_NAME)),
                         encoding="utf-8")

    CASES = (("oe typed as two letters", "about Boelvik\n"),
             ("ae typed as two letters", "about Kraemor\n"),
             ("two letters typed as one", "about V\N{LATIN SMALL LIGATURE OE}lmar\n"))
    HIDDEN = ("Boelvik", "Kraemor", "V\N{LATIN SMALL LIGATURE OE}lmar")

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=self.HIDDEN)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=self.HIDDEN)

    def test_other_words_with_joined_letters_are_admitted(self):
        self.add({"docs/note.md": "an \N{LATIN SMALL LIGATURE OE}uvre, c"
                                  "\N{LATIN SMALL LIGATURE OE}ur, encyclop"
                                  "\N{LATIN SMALL LETTER AE}dia, poem, aerial\n"})
        self.admitted()


class N25NoRecordedCountAtAPrivatePush(two.Real):
    def lines(self, done):
        return [l for l in done.text.splitlines() if re.search(r"\bcount\b", l)]

    def test_the_push_is_refused_and_names_count(self):
        self.settings(recorded_counts=None)
        self.add()
        done = self.run_check()
        self.assertEqual(done.returncode, 1, done.text)
        self.assertIn(cn.MARK, done.stderr)
        self.assertNotIn("check impossible", done.text)
        self.assertTrue(self.lines(done), done.text)

    def test_with_a_recorded_count_the_line_is_not_printed(self):
        self.settings(recorded_counts={"names list": 2})
        self.add()
        self.assertEqual(self.lines(self.admitted()), [])


class N26RefusalNamesTheFile(five.Forms):
    def assert_located(self, done, path, lines):
        found = [l for l in done.stderr.splitlines() if path in l]
        self.assertTrue(any(re.search(r"\bline (%s)\b" % lines, l) for l in found), done.text)

    def refusal(self, *hidden):
        done = self.refused_any(("finding", "push input"))
        for word in hidden:
            self.assertNotIn(word.lower(), done.text.lower())
        return done

    def test_a_listed_name_in_a_new_file(self):
        self.add({"docs/note.md": "about %s\n" % cn.NAME, "docs/other.md": "plain\n"})
        done = self.refusal()
        self.assert_located(done, "docs/note.md", "1")
        self.assertNotIn("docs/other.md", done.text)

    def test_a_folded_name_in_a_new_file(self):
        self.add({"docs/note.md": pair("about ", "\n")})
        self.assert_located(self.refusal(), "docs/note.md", "1")

    def test_a_folded_name_added_at_the_end_of_a_file(self):
        clean = "".join("line %d\n" % n for n in range(1, 6))
        self.add({"docs/note.md": clean})
        self.add({"docs/note.md": clean + "**%s** %s\n" % (FIRST, SECOND)})
        self.assert_located(self.refusal(), "docs/note.md", "5|6")

    def test_a_file_embedded_as_base64(self):
        self.add({"docs/note.md": "![x](data:image/png;base64,%s)\n" % five.PAYLOAD})
        self.assert_located(self.refusal(five.PAYLOAD), "docs/note.md", "1")

    def test_a_path_that_holds_a_name_is_never_printed(self):
        for path in ("docs/%s.md" % cn.NAME.lower(), "docs/grumlo_quibbles.md"):
            with self.subTest(path=path):
                self.fresh()
                self.add({path: "about %s\n" % cn.NAME})
                done = self.refusal("grumlo")
                self.assertNotIn(path.lower(), done.text.lower())


class N27RecordCounts(cn.CheckCase):
    """The command "count", run by the author in a terminal."""

    ENTRIES = ["Invented%dname" % n for n in range(1, 5)]

    def setUp(self):
        super().setUp()
        self.list_of(self.ENTRIES)

    def list_of(self, entries):
        self.sources["names list"].write_text(
            "\N{ZERO WIDTH NO-BREAK SPACE}# invented\n\n" + "".join(e + "\n" for e in entries)
            + "   \n  # end\n", encoding="utf-8")

    def record(self, arm=True):
        done = self.author(["count"], arm=arm)
        for entry in self.ENTRIES:
            self.assertNotIn(entry.lower(), done.text.lower())
        return done

    def test_it_records_the_entries_and_the_new_fingerprint_only(self):
        self.arm()
        laid = {p.name: p.read_bytes() for p in self.tool.iterdir() if p.is_file()}
        done = self.record(arm=False)
        self.assertEqual(done.returncode, 0, done.text)
        self.assertEqual(self.state()["counts"], {"names": 4, "labels": 1})
        self.assertEqual(self.state()["base"], self.base)
        self.assertEqual({p.name: p.read_bytes() for p in self.tool.iterdir() if p.is_file()}, laid)

    def test_settings_changed_since_their_fingerprint_stop_it(self):
        self.arm()
        self.settings_path.write_text(self.settings_path.read_text() + " ")
        before = self.state_path.read_bytes()
        done = self.record(arm=False)
        self.assertEqual(done.returncode, 2, done.text)
        self.assertIn(cn.MARK + "laid file altered: ", done.text)
        self.assertEqual(self.state_path.read_bytes(), before)

    def test_a_list_without_an_entry_stops_it(self):
        self.list_of([])
        before = self.state_path.read_bytes()
        done = self.record()
        self.assertEqual(done.returncode, 2, done.text)
        self.assertIn("names list", done.text)
        self.assertEqual(self.state_path.read_bytes(), before)

    def test_a_lower_count_shows_the_previous_one_and_warns(self):
        self.settings(recorded_counts={"names list": 17})
        done = self.record()
        self.assertEqual(done.returncode, 0, done.text)
        self.assertRegex(done.text, r"\b17\b")
        self.assertRegex(done.text, r"\b4\b")
        self.assertIn("warning", done.text.lower())

    def test_a_higher_count_shows_the_previous_one_without_a_warning(self):
        self.settings(recorded_counts={"names list": 3})
        done = self.record()
        self.assertEqual(done.returncode, 0, done.text)
        self.assertRegex(done.text, r"\b3\b")
        self.assertRegex(done.text, r"\b4\b")
        self.assertNotIn("warning", done.text.lower())


if __name__ == "__main__":
    unittest.main()
