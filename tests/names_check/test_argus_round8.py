"""Argus round 7: refusals for N35 to N39 (hook-checks-argus-7.md).

Written limit: the reverse order of a name with a hyphenated first name is not searched, so it has no
refusal test. Invented names only, throwaway repositories.

Written for round 8. Clean texts keep at least one other word, or a blank line, between the
two words of a listed name: a line break counts as a space, so neighbouring lines must not
form a listed name in either order.
"""

import re
import subprocess
import unittest

import test_argus_round7 as seven
import test_check_names as cn

A_UML = "\N{LATIN CAPITAL LETTER A WITH DIAERESIS}"
O_UML = "\N{LATIN CAPITAL LETTER O WITH DIAERESIS}"
U_UML = "\N{LATIN CAPITAL LETTER U WITH DIAERESIS}"
E_ACUTE = "\N{LATIN SMALL LETTER E WITH ACUTE}"
CURLY = "\N{RIGHT SINGLE QUOTATION MARK}"


class N35CapitalUmlaut(seven.Listed):
    LISTED = (O_UML + "zlor", A_UML + "rbel", U_UML + "vrik", "GR" + U_UML + "MLER")
    CASES = tuple(("written " + written, "about %s today\n" % written) for written in (
        "Oezlor", "Aerbel", "Uevrik", "Gruemler", "GRUEMLER"))
    HIDDEN = ("Oezlor", "Aerbel", "Uevrik", "Gruemler")

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=self.HIDDEN)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=self.HIDDEN)

    def test_near_words_are_admitted(self):
        self.clean("oezlo, erbel, uevri and gruemel are other words\n")


class N36SignsAndApostropheInAListedName(seven.Listed):
    LISTED = ("Plonk & Tervi", "Frim/Dask", "Wob.Nuzz", "Jean O'Brol")
    CASES = tuple((written, "about %s today\n" % written) for written in (
        # "&"
        "PlonkTervi", "TerviPlonk", "Tervi & Plonk", "Tervi Plonk",
        # "/"
        "frimdask", "daskfrim", "Dask/Frim", "dask-frim",
        # "."
        "wobnuzz", "nuzzwob", "Nuzz.Wob", "Nuzz Wob",
        # apostrophe
        "jeanobrol", "obroljean", "O'Brol Jean", "O" + CURLY + "Brol, Jean"))
    HIDDEN = ("plonktervi", "terviplonk", "frimdask", "daskfrim", "wobnuzz", "nuzzwob",
              "jeanobrol", "obroljean")

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=self.HIDDEN)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=self.HIDDEN)

    def test_the_words_apart_are_admitted(self):
        self.clean("Tervi met with Plonk.\n"
                   "Then dask ran before frim.\n"
                   "\n"
                   "A nuzz is not a wob.\n"
                   "\n"
                   "O'Brol wrote to Jean.\n")


class N36SixLettersCountLettersOnly(seven.Listed):
    # 4 and 5 letters: the sign and the apostrophe are not counted
    LISTED = ("Vo & Ta", "Mu'r Ta")

    def test_under_six_letters_the_joined_word_is_admitted(self):
        self.clean("about vota and then tavo, murta and then tamur\n")


class N36HyphenatedFirstName(seven.Listed):
    LISTED = ("Jean-Paul Quibbles",)
    def test_the_words_apart_are_admitted(self):
        self.clean("Quibbles wrote to Jean-Paul.\n"
                   "\n"
                   "Paul and Jean read the quibbles.\n")


class N37OldAddressCoding(seven.Listed):
    # the listed name is cn.ACCENT
    CASES = tuple((code, "https://example.invalid/Qu%sblor\n" % code)
                  for code in ("%E9", "%e9", "%C3%A9"))
    HIDDEN = ("qu%e9blor", "qu%c3%a9blor")

    def test_in_a_line_of_a_file(self):
        self.each_file(self.CASES, hidden=self.HIDDEN)

    def test_in_a_commit_message(self):
        self.each_message(self.CASES, hidden=self.HIDDEN)

    def test_the_same_codes_in_other_words_are_admitted(self):
        self.clean("https://example.invalid/caf%E9?t=%E9t%E9&u=caf%C3%A9 caf" + E_ACUTE + "\n")


class N38MergeCommitListing(seven.Listed):
    def merge(self, own_path):
        """A merge commit that adds own_path itself. Against either parent it changes, in
        order: b.md, c.md, own_path, e.md, so own_path (in docs/) is file number 3."""
        self.git(self.repo, "checkout", "-q", "-b", "side")
        self.add({"b.md": "plain\n", "e.md": "plain\n"}, message="side")
        self.git(self.repo, "checkout", "-q", "main")
        self.add({"c.md": "plain\n"}, message="main")
        self.git(self.repo, "merge", "-q", "--no-ff", "--no-commit", "side")
        sha = self.add({own_path: "plain\n"}, message="merge")
        self.assertEqual(len(self.git(self.repo, "rev-list", "--parents", "-n", "1",
                                      sha).split()), 3)
        return sha

    def test_the_printed_command_lists_the_file_at_its_rank(self):
        path = "docs/%s.md" % cn.NAME.lower()
        sha = self.merge(path)
        done = self.refused_any(("finding",))
        self.assertEqual(set(re.findall(r"\bfile number (\d+)", done.stderr)), {"3"}, done.text)
        self.assertNotIn(path, done.text.lower())
        commands = [line[line.index("git "):] for line in done.stderr.splitlines()
                    if "git " in line and "--name-only" in line]
        self.assertEqual(len(commands), 1, done.text)
        self.assertIn(sha[:12], commands[0])
        # run as the person who reads the refusal would, by a shell
        listed = subprocess.run(["/bin/sh", "-c", commands[0]], cwd=str(self.repo),
                                env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(listed.stdout.splitlines(), ["b.md", "c.md", path, "e.md"])

    def test_a_merge_commit_with_clean_paths_is_admitted(self):
        self.merge("docs/notes.md")
        self.admitted()


class N39GenericNameBesideATeamName(seven.Listed):
    TEAM_NAME = "ZorbHub"
    GENERIC = "Zorb Hub"

    def setUp(self):
        super().setUp()
        extract = self.sources["team extract"]
        extract.write_text(extract.read_text(encoding="utf-8")
                           + "- name: %s\n" % self.TEAM_NAME, encoding="utf-8")
        self.generic_path.write_text(
            self.GENERIC + "\n", encoding="utf-8")

    def test_the_team_name_is_still_searched(self):
        cases = [("team name", "about %s today\n" % self.TEAM_NAME)]
        self.each_file(cases, hidden=(self.TEAM_NAME,))
        self.each_message(cases, hidden=(self.TEAM_NAME,))

    def test_the_generic_name_as_written_is_admitted(self):
        self.clean("about %s today\n" % self.GENERIC)


if __name__ == "__main__":
    unittest.main()
