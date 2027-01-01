"""Search rules of the real scanner, rows S1 to G2 of design.md: its tests carried to the tool.

Same cases and same verdicts, on the command: "text" for one value, "push" for the places of a commit,
the range form where the source test fixed file, line and commit. Invented values only; every secret shape
is put together at run time.

Interface fixed here: the account name is the one getpass.getuser() gives (LOGNAME first), the home folder
name the one of HOME.
"""

import json
import os
import unittest

from nc_case import MARK, CheckCase

NAME = "Quasarix"                       # names list
LONG_NAMES = ("Zorglub Martin", "A&B", "abc", "XYZW", "+plus", "Durand")
TEAM = "Vortexia Labs"                  # team extract
IDENT = "zorglub-test"                  # identifiers file
ACCOUNT = "quillfox-account"
HOMEDIR = "vexley-homedir"
COMMON = "data\nplatform\nops\nshared\ntech\nteam\nproduct\ndelivery\nsupport\nequipe\nquality\n"

BODY = "aB3dE5gH7jK9mN2pQ4rS6tU8vW1xY0zC"
PW = "Zx9Qw" + "2Er7"
PWVAR = "ZORBLAT_DB" + "_PASSWORD"
TOKVAR = "ZORBLAT_API" + "_TOKEN"


def key_header(kind="RSA ", tail=""):
    return "-----" + "BEGIN " + kind + "PRIVATE" + " KEY" + tail + "-----"


def github(suffix="AbCd"):
    return "gh" + "p_" + BODY + suffix


SLACK = "xo" + "xb-" + "1234567890-" + "AbCdEfGhIj"


def address(password=PW, scheme="postgres" + "ql"):
    return scheme + "://" + "role" + ":" + password + "@" + "db.example.invalid:5432/base"


def assigned(value=PW, suffix="_QZ_FLOW", sign="="):
    return PWVAR + suffix + sign + value


SHAPES = (
    ("RSA key header", key_header()), ("OPENSSH key header", key_header("OPENSSH ")),
    ("bare key header", key_header("")), ("EC key header", key_header("EC ")),
    ("PGP key block", key_header("PGP ", " BLOCK")),
    *(("cloud key " + first + last, first + last + "QWERTY1234567890")
      for first, last in (("AK", "IA"), ("AS", "IA"), ("AG", "PA"), ("AI", "DA"), ("AR", "OA"), ("AN", "PA"),
                          ("AN", "VA"), ("AI", "PA"))),
    *(("GitHub gh%s" % letter, "gh" + letter + "_" + BODY + "AbCd") for letter in "pousr"),
    ("GitHub fine-grained", "github" + "_pat_" + BODY + "_AbCd"),
    ("Anthropic", "sk" + "-ant-" + "api03-" + BODY),
    ("Atlassian first prefix", "AT" + "ATT" + "3xFpAbCdEf" + BODY),
    ("Atlassian second prefix", "AT" + "CTT" + "3xFpAbCdEf" + BODY),
    ("Slack", SLACK), ("Slack application", "xa" + "pp-1-" + "AbCdEfGhIj12"),
    ("address with a password", address()), ("another scheme", address(scheme="zz+quill.v2")),
)

ASSIGNMENTS = (
    assigned(), assigned(suffix=""), assigned('"%s"' % PW, ""), assigned("'%s'" % PW, ""),
    '{"%s": "%s"}' % (PWVAR, PW), 'env["%s"] = "%s"' % (PWVAR, PW), "export " + assigned(suffix=""),
    TOKVAR + "=" + PW, TOKVAR + ": " + PW,
)

PLACEHOLDER_PASSWORDS = ("<password>", "<pass-word>", "x" * 8, "*" * 8, "$PGPASSWORD", "\${PGPASSWORD}",
                         "{{ pw }}", "%(pw)s", "{X}", "{THE_PASSWORD}")
NOT_LITERAL_VALUES = ('"$PW"', "\${PW}", '"\${PW}"', "$(zorblat find)", "<pass-word>", "{X}", "FAKE_PASS_WORD",
                      "FAKE_PASS_WORD,", "FAKE_PASS_WORD}", "FAKE_PASS_WORD)", '""', "%(pw)s")


class Scanner(CheckCase):
    def setUp(self):
        super().setUp()
        (self.root / HOMEDIR).mkdir()
        self.env.update(HOME=str(self.root / HOMEDIR), LOGNAME=ACCOUNT, USER=ACCOUNT)
        self.put_lists()

    def put_lists(self, names=None, teams=(TEAM,), idents=(IDENT,), generic=()):
        names = (NAME,) + LONG_NAMES if names is None else names
        self.sources["names list"].write_text("# invented\n\n" + "".join("  %s  \n" % n for n in names),
                                              encoding="utf-8")
        self.sources["team extract"].write_text(
            "referential_teams:\n" + "".join("- name: %s\n" % json.dumps(t) for t in teams), encoding="utf-8")
        self.sources["identifiers file"].write_text("".join(i + "\n" for i in idents), encoding="utf-8")
        self.generic_path.write_text("Unused Generic Entry\n" + "".join(g + "\n" for g in generic),
                                     encoding="utf-8")
        self.common_path.write_text(COMMON, encoding="utf-8")
        self.settings(secret_variables=[{"name": PWVAR, "suffix": True}, {"name": TOKVAR, "suffix": False}])
        self.write_state(self.base, {"names": len(names), "labels": len(teams)})

    def fresh(self):
        self.git(self.repo, "reset", "-q", "--hard", self.base)

    # -- one value, through "text" ----------------------------------------
    def text_refused(self, value, hidden=None):
        done = self.run_text("before " + value + " after\n")
        self.assertEqual(done.returncode, 1, done.text)
        self.assertIn(MARK + "finding", done.stderr)
        self.assertNotIn(value if hidden is None else hidden, done.text)

    def text_admitted(self, value):
        done = self.run_text("before " + value + " after\n")
        self.assertEqual(done.returncode, 0, done.text)

    def each_refused(self, values):
        for number, value in enumerate(values):
            with self.subTest(case=number):
                self.text_refused(value)

    def each_admitted(self, values):
        for number, value in enumerate(values):
            with self.subTest(case=number):
                self.text_admitted(value)

    # -- the range form and the push ---------------------------------------
    def report(self, code=1, **kwargs):
        done = self.run_range(**kwargs)
        self.assertEqual(done.returncode, code, done.text)
        return done, json.loads(done.stdout)

    @staticmethod
    def places(report):
        return sorted(((f["commit"], f["file"], f["line"]) for f in report["findings"]
                       if isinstance(f.get("line"), int)), key=str)

    def push_refused(self, **kwargs):
        done = self.refused("", **kwargs)
        self.assertNotIn(PW, done.text)
        return done


class S1PrivateKeyAndS2Tokens(Scanner):
    def test_each_shape_is_refused(self):
        for case, value in SHAPES:
            with self.subTest(shape=case):
                self.text_refused(value)

    def test_the_line_of_each_shape_is_given(self):
        sha = self.add({"docs/k.txt": "before\n%s\nQUJDREVG\n\n%s\n" % (key_header(), SLACK)})
        done, report = self.report()
        self.assertEqual(self.places(report), [(sha, "docs/k.txt", 2), (sha, "docs/k.txt", 5)])
        self.assertNotIn(SLACK, done.text)

    def test_a_secret_added_then_removed_is_still_found_at_its_commit(self):
        first = self.add({"docs/a.txt": "intro\ntoken = %s\n" % github()})
        os.unlink(self.repo / "docs" / "a.txt")
        self.add({"other.txt": "clean\n"})
        done, report = self.report()
        self.assertEqual(self.places(report), [(first, "docs/a.txt", 2)])
        self.assertNotIn(github(), done.text)

    def test_very_long_lines_are_read_to_the_end(self):
        for number, line in enumerate(("x" * 2_000_000, "a1" * 1_000_000, "a:" * 1_000_000)):
            with self.subTest(case=number):
                self.text_refused(line + " " + SLACK, hidden=SLACK)

    def test_a_file_over_one_megabyte_is_read_in_full(self):
        lines = ["x" * 99] * 10_100 + ["token " + github(), "about " + NAME]
        sha = self.add({"docs/big.txt": "\n".join(lines) + "\n"})
        _, report = self.report()
        self.assertEqual(self.places(report), [(sha, "docs/big.txt", 10_101), (sha, "docs/big.txt", 10_102)])
        self.assertEqual(report["not_examined"]["size"], 0)


    def test_a_public_key_or_certificate_header_is_admitted(self):
        self.each_admitted(("-----BEGIN PUBLIC KEY-----", "-----BEGIN CERTIFICATE-----"))


class S3AddressAndS4Variables(Scanner):
    def test_an_assigned_secret_variable_is_refused_in_each_writing(self):
        for number, line in enumerate(ASSIGNMENTS):
            with self.subTest(case=number):
                self.text_refused(line, hidden=PW)


class S5Admitted(Scanner):
    def test_an_address_with_a_placeholder_password(self):
        self.each_admitted([address(p) for p in PLACEHOLDER_PASSWORDS])

    def test_an_address_without_a_password_or_made_of_placeholders(self):
        self.each_admitted(("postgresql://postgres@127.0.0.1:1/quill",
                            "<scheme>://<user>:<password>@<host>"))

    def test_a_brace_value_that_is_not_a_capital_name_is_refused(self):
        self.text_refused(address("{Zx9Qw2Er7}"), hidden=PW)

    def test_a_variable_given_a_reference_or_a_constant_name(self):
        self.each_admitted([assigned(v) for v in NOT_LITERAL_VALUES])

    def test_a_variable_only_read_or_compared(self):
        self.each_admitted(("unset " + PWVAR, 'echo "\${#%s}"' % PWVAR, '[ -z "\${%s:-}" ]' % PWVAR,
                            'os.environ.get("%s")' % PWVAR, 'k != "%s"' % PWVAR))

    def test_hashes_digests_and_fingerprints(self):
        hexa = "0123456789abcdef" * 4
        self.each_admitted(('hash = "sha256:%s"' % hexa, "image: postgres@sha256:" + hexa,
                            "commit " + hexa[:40], "SHA-256 fingerprint: " + hexa,
                            "integrity sha512-" + "A" * 20 + "b" * 60 + "=="))

    def test_a_body_of_one_repeated_character(self):
        self.each_admitted(("gh" + "p_" + "x" * 36, "AK" + "IA" + "X" * 16))


class N1WholeWordAndN2Case(Scanner):
    def test_a_name_alone_or_beside_punctuation_is_refused(self):
        for text, hidden in (("seen with Zorglub Martin yesterday", "Zorglub"), ("(Durand), then", "Durand"),
                             ("team A&B.", "A&B"), ("the +plus of", "+plus")):
            with self.subTest(text=text):
                self.text_refused(text, hidden=hidden)

    def test_a_name_glued_to_letters_or_digits_is_admitted(self):
        self.each_admitted(("xDurand", "Durandx", "Durand1", "xA&Bx", "MyNameAbcis"))

    def test_a_name_beside_an_underscore_is_refused(self):
        self.each_refused(("_Durand", "Durand_"))

    def test_any_case(self):
        self.each_refused(("DURAND and durand", "zorglub martin"))

    def test_a_short_or_all_capital_name_in_its_case_and_in_another(self):
        self.each_refused(("the abc here", "the ABC here", "the Abc here", "the XYZW here", "the xyzw here"))

    def test_the_longest_of_two_names_that_overlap(self):
        self.put_lists(names=("A&B", "A&B Team"))
        self.text_refused("A&B Team", hidden="A&B")


    def test_a_byte_order_mark_in_the_names_list_is_ignored(self):
        self.put_lists(names=("Quarkonaut", "Zorglubian Squad"))
        self.sources["names list"].write_bytes(b"\xef\xbb\xbfQuarkonaut\nZorglubian Squad\n")
        self.text_refused("see Quarkonaut soon", hidden="Quarkonaut")


class N3RawAndNormalised(Scanner):
    def test_full_width_invisible_characters_spaces_and_dashes(self):
        wide = "".join(chr(ord(c) + 0xFEE0) for c in NAME)
        self.each_refused((wide, NAME[:4] + "\N{ZERO WIDTH SPACE}" + NAME[4:],
                           "Zorglub\N{NO-BREAK SPACE}Martin", "x\N{ZERO WIDTH SPACE}" + NAME))


    def test_other_words_written_the_same_ways_are_admitted(self):
        wide = "".join(chr(ord(c) + 0xFEE0) for c in "Lantern")
        self.each_admitted((wide, "Lan\N{ZERO WIDTH SPACE}tern", "Blue\N{NO-BREAK SPACE}Lantern"))


class N4Labels(Scanner):
    SEARCHED = ("Zorblx", "api zorblax", "Quarkonaut", "Vexilloide Nord")
    NOT_SEARCHED = ("Zorbl", "Abc", "Platform Team", "Support Platform", "Delivery Platform")

    def test_a_distinctive_label_is_searched(self):
        self.put_lists(names=(NAME,), teams=self.SEARCHED + self.NOT_SEARCHED)
        self.each_refused(self.SEARCHED)

    def test_a_short_label_or_one_of_common_words_is_not_searched_case_and_accents_ignored(self):
        accented = "Pl\N{LATIN SMALL LETTER A WITH ACUTE}tform Team"
        self.put_lists(names=(NAME,), teams=self.SEARCHED + self.NOT_SEARCHED + (accented,))
        self.each_admitted(self.NOT_SEARCHED + (accented,))

    def test_a_label_of_the_generic_file_is_not_searched_in_any_case(self):
        self.put_lists(teams=("Quarkonaut", "Zorglubian Squad"), generic=("# comment", "", "   QUARKONAUT   "))
        self.text_admitted("Quarkonaut")
        self.text_refused("Zorglubian Squad")

    def test_a_part_of_a_label_or_a_comment_in_the_generic_file_removes_nothing(self):
        self.put_lists(teams=("Zorglubian Squad",), generic=("Zorglubian", "Squad", "# Zorglubian Squad"))
        self.text_refused("Zorglubian Squad")

    def test_the_generic_file_does_not_fold_accents(self):
        accented = "Vexillo\N{LATIN SMALL LETTER I WITH DIAERESIS}de Nord"
        self.put_lists(teams=(accented,), generic=("Vexilloide Nord",))
        self.text_refused(accented)

    def test_a_byte_order_mark_in_the_generic_file_is_ignored(self):
        self.put_lists(teams=("Quarkonaut", "Zorglubian Squad"))
        self.generic_path.write_bytes(b"\xef\xbb\xbfQuarkonaut\n")
        self.text_admitted("Quarkonaut")

    def unreadable_generic_file_refuses(self):
        done = self.refused("team extract")
        self.assertNotIn("Quarkonaut", done.text)

    def test_a_folder_in_place_of_the_generic_file_refuses(self):
        self.put_lists(teams=("Quarkonaut",))
        self.add()
        self.generic_path.unlink()
        self.generic_path.mkdir()
        self.unreadable_generic_file_refuses()

    def test_a_generic_file_that_is_not_utf8_refuses(self):
        self.put_lists(teams=("Quarkonaut",))
        self.add()
        self.generic_path.write_bytes(b"Quarkonaut\n\xff\xfe\n")
        self.unreadable_generic_file_refuses()

    def test_the_names_list_is_never_filtered(self):
        self.put_lists(names=("Quarkonaut", "Abc", "Platform Team"), teams=("Quarkonaut",),
                       generic=("Quarkonaut",))
        self.each_refused(("Quarkonaut", "Abc", "Platform Team"))

    def test_a_label_written_twice_with_spaces_around(self):
        self.put_lists(teams=("Quarkonaut", " Quarkonaut "))
        self.text_refused("see Quarkonaut soon", hidden="Quarkonaut")

    def test_a_label_that_two_readings_give_differently_is_searched_both_ways(self):
        def labels(*lines):
            self.fresh()
            self.sources["team extract"].write_text(
                "referential_teams:\n" + "".join(line + "\n" for line in lines), encoding="utf-8")

        cases = (
            ("folded on two lines", ("- name: Zorblat", "    Quillfox")),
            ("no space after the colon", ("- name:Zorblat",)),
            ("a comment on the line", ("- name: Zorblat # old",)),
            ("a deeper name in the entry", ("- name: Quillfox", "  group:", "    name: Zorblat")),
            ("an escape read by YAML", ('- name: "Zor\\x62lat"',)),
        )
        for case, lines in cases:
            with self.subTest(case=case):
                labels(*lines)
                self.add({"docs/a.txt": "seen by Zorblat\n"})
                self.refused("finding")
                labels(*lines)
                self.add({"docs/a.txt": "nothing here\n"})
                self.admitted()
        with self.subTest(case="a key written twice"):
            labels("- name: Zorblat", "  name: Quillfox")
            self.add({"docs/a.txt": "nothing here\n"})
            self.assertNotIn("quillfox", self.refused("team extract").text.lower())


class I1Identifiers(Scanner):
    def test_in_any_case_and_inside_a_word(self):
        for number, value in enumerate(("cd /srv/%s/work" % IDENT, IDENT.upper(), "xx" + IDENT + "yy")):
            with self.subTest(case=number):
                self.text_refused(value, hidden=IDENT)

    def test_an_entry_under_three_characters_is_not_searched(self):
        self.put_lists(idents=("zq", IDENT))
        self.text_admitted("a zq here")
        self.text_refused(IDENT)

    def test_the_key_of_the_settings_file_in_each_writing(self):
        for number, line in enumerate(("author: x-vexid", 'author: "x-vexid"', "author: 'x-vexid'",
                                       "author:   x-vexid   # comment", "author:\tx-vexid\t#\tcomment")):
            with self.subTest(case=number):
                self.sources["case author"].write_text("other: y\n%s\n" % line)
                self.text_refused("seen by X-VEXID on monday", hidden="X-VEXID")

    def test_a_key_indented_absent_or_empty_refuses_the_source(self):
        for number, content in enumerate(("  author: x-vexid\n", "other: x-vexid\n", "author:\n",
                                          'author: ""\n', "author:   # comment\n")):
            with self.subTest(case=number):
                self.sources["case author"].write_text(content)
                done = self.run_text("nothing\n")
                self.assertEqual(done.returncode, 2, done.text)
                self.assertIn("case author", done.stderr)

    def test_an_environment_variable_gives_no_identifier(self):
        self.env["ZORBLAT_CASES_AUTHOR"] = "lead-vexid"
        self.text_admitted("lead-vexid")


    def test_a_key_whose_value_is_not_certain_refuses_the_source(self):
        writings = ["author: Quillfox\nauthor: Quillfox\n", "author: Quillfox\n  Blorvex\n",
                    "author: |\n  Quillfox\n", "author: &a Quillfox\n", 'author: "Quillfox\n',
                    'author: "Quill\\x66ox"\n', "author: 'Quill''fox'\n", "  author: Quillfox\n"]
        # the other opening characters of design.md, point 13
        writings += ["author: %sQuillfox\n" % sign for sign in (">", "*", "!", "[", "{", "%", "@", "`")]
        self.add()
        for number, content in enumerate(writings):
            with self.subTest(case=number):
                self.sources["case author"].write_text(content)
                done = self.refused("case author")
                self.assertNotIn("quill", done.text.lower())


class I2AccountAndHome(Scanner):
    def test_the_account_and_home_folder_names_are_searched(self):
        self.each_refused((ACCOUNT, HOMEDIR.upper()))

    def test_a_generic_account_of_a_container_is_not_searched(self):
        for account in ("node", "root", "runner"):
            with self.subTest(account=account):
                self.env.update(LOGNAME=account, USER=account)
                self.text_admitted("the %s of it" % account)

    def test_only_these_exact_names_are_left_out(self):
        for account in ("nodeauthor", "root-vex", "runner42", "jnode", "node.vex"):
            with self.subTest(account=account):
                self.env.update(LOGNAME=account, USER=account)
                self.text_refused(account)

    def test_a_generic_account_written_in_the_identifiers_file_is_searched(self):
        self.put_lists(idents=(IDENT, "node"))
        self.env.update(LOGNAME="node", USER="node")
        self.text_refused("node")


class I3ToleratedLine(Scanner):
    HOLDER = "quillfox"
    SENTENCE = "(c) 2026 Quillfox. All rights reserved."
    HEAD = "# Title\n\ntext\n\n"                  # the sentence is then line 5

    def tolerate(self, sentence=SENTENCE, names=None):
        self.put_lists(names=names, idents=(IDENT, self.HOLDER))
        self.settings(tolerated_line={"file": "README.md", "sentence": sentence},
                      secret_variables=[{"name": PWVAR, "suffix": True}])

    def readme(self, line, end="\n"):
        return self.add({"README.md": self.HEAD + line + end})

    def only(self, sha, name="README.md", line=5):
        _, report = self.report()
        self.assertEqual(self.places(report), [(sha, name, line)])

    def test_the_exact_sentence_as_last_line_is_admitted_by_range_and_push(self):
        self.tolerate()
        for end in ("\n", ""):
            with self.subTest(final_newline=end):
                self.fresh()
                self.readme(self.SENTENCE, end)
                self.report(code=0)
                self.admitted()

    def test_a_modified_sentence_is_refused(self):
        self.tolerate()
        said = self.SENTENCE
        for case, line in (("word changed", said.replace("reserved", "kept")), ("text before", "Note: " + said),
                           ("text after", said + " Contact us."), ("trailing space", said + " "),
                           ("other year", said.replace("2026", "2027")),
                           ("other case", said.replace("Quillfox", "QUILLFOX")),
                           ("final dot removed", said[:-1])):
            with self.subTest(case=case):
                self.fresh()
                self.only(self.readme(line))

    def test_the_sentence_on_another_line_is_refused(self):
        self.tolerate()
        sha = self.add({"README.md": "# Title\n\n%s\n\nmore text\n" % self.SENTENCE})
        self.only(sha, line=3)

    def test_a_second_copy_is_refused(self):
        self.tolerate()
        sha = self.add({"README.md": "%s\n\ntext\n\n%s\n" % (self.SENTENCE, self.SENTENCE)})
        self.only(sha, line=1)

    def test_another_identifier_line_of_the_file_is_still_refused(self):
        self.tolerate()
        sha = self.add({"README.md": "by %s\n\n%s\n" % (self.HOLDER, self.SENTENCE)})
        self.only(sha, line=1)

    def test_the_sentence_in_another_file_is_refused(self):
        self.tolerate()
        for name in ("docs/README.md", "NOTICE.md", "readme.md.txt"):
            with self.subTest(name=name):
                self.fresh()
                sha = self.add({name: self.HEAD + self.SENTENCE + "\n"})
                self.only(sha, name=name)

    def test_a_commit_where_it_was_not_last_is_refused(self):
        self.tolerate()
        first = self.readme(self.SENTENCE, "\nafter\n")
        self.readme(self.SENTENCE)
        self.only(first)

    def test_last_at_the_commit_that_adds_it_is_enough(self):
        self.tolerate()
        self.readme(self.SENTENCE)
        self.readme(self.SENTENCE, "\nafter\n")
        self.report(code=0)

    def test_the_sentence_in_a_message_a_branch_a_path_or_a_text_is_refused(self):
        self.tolerate()
        with self.subTest(place="message"):
            self.add(message=self.SENTENCE)
            self.push_refused()
        with self.subTest(place="branch"):
            self.fresh()
            sha = self.add()
            self.push_refused(stdin=self.line(sha, "refs/heads/feat/" + self.HOLDER))
        with self.subTest(place="path"):
            self.fresh()
            self.add({self.SENTENCE: "nothing\n"})
            self.push_refused()
        with self.subTest(place="text"):
            self.text_refused(self.SENTENCE, hidden="Quillfox")

    def test_a_listed_name_on_the_tolerated_line_is_still_found(self):
        self.tolerate(names=("reserved",))
        self.only(self.readme(self.SENTENCE))

    def test_a_secret_on_the_tolerated_line_is_still_found(self):
        line = self.SENTENCE + " " + github()
        self.tolerate(sentence=line)
        self.only(self.readme(line))


class G1EveryCommit(Scanner):
    def test_a_name_a_team_and_an_identifier_added_then_removed(self):
        for case, value in (("name", NAME), ("team", TEAM), ("identifier", IDENT.upper())):
            with self.subTest(case=case):
                self.fresh()
                first = self.add({"docs/b.txt": "one\ntwo\nat %s here\n" % value})
                self.add({"docs/b.txt": "one\ntwo\n"})
                done, report = self.report()
                self.assertEqual(self.places(report), [(first, "docs/b.txt", 3)])
                self.assertNotIn(value.lower(), done.text.lower())

    def test_a_removed_line_is_no_finding(self):
        old = self.add({"docs/d.txt": NAME + "\nrest\n"})
        self.add({"docs/d.txt": "rest\n"})
        _, report = self.report(code=0, base=old)
        self.assertEqual(report["findings"], [])

    def test_the_line_number_is_the_one_of_the_file_after_the_commit(self):
        self.add({"docs/e.txt": "1\n2\n3\n4\n5\n"})
        sha = self.add({"docs/e.txt": "1\n2\nnew\n3\n4\n%s\n5\n" % NAME})
        _, report = self.report()
        self.assertEqual(self.places(report), [(sha, "docs/e.txt", 6)])

    def test_an_empty_range_is_admitted(self):
        _, report = self.report(code=0)
        self.assertEqual(report["findings"], [])

    def test_a_line_injected_by_a_merge(self):
        self.add({"f.txt": "one\ntwo\nthree\n"})
        self.git(self.repo, "checkout", "-q", "-b", "side")
        self.add({"g.txt": "g\n"})
        self.git(self.repo, "checkout", "-q", "main")
        self.add({"f.txt": "one\ntwo changed\nthree\n"})
        self.git(self.repo, "merge", "-q", "--no-ff", "--no-commit", "side")
        merge = self.add({"f.txt": "one\ntwo changed\nthree\nadded %s\n" % NAME})
        _, report = self.report()
        self.assertEqual(self.places(report), [(merge, "f.txt", 4)])

    def both_sides(self, side_line, here_line):
        text = "one\ntwo\nthree\nfour\nfive\nsix\n"
        self.add({"f.txt": text})
        self.git(self.repo, "checkout", "-q", "-b", "side")
        side = self.add({"f.txt": text.replace("one\n", side_line + "\n", 1)})
        self.git(self.repo, "checkout", "-q", "main")
        self.add({"f.txt": text.replace("six\n", here_line + "\n")})
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "merge", "side")
        return side

    def test_a_clean_merge_of_two_lines_of_one_file_is_admitted(self):
        self.both_sides("ONE", "SIX")
        self.report(code=0)

    def test_a_merge_that_only_brings_a_parent_line_is_not_counted_again(self):
        side = self.both_sides("at " + NAME, "SIX")
        _, report = self.report()
        self.assertEqual(self.places(report), [(side, "f.txt", 1)])

    def test_a_secret_injected_in_the_resolution_of_a_merge(self):
        self.both_sides("ONE", "SIX")
        (self.repo / "f.txt").write_text("ONE\ntwo\nthree\nfour\nfive\nSIX\ntoken = %s\n" % github())
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "--amend", "--no-edit")
        merge = self.git(self.repo, "rev-parse", "HEAD")
        _, report = self.report()
        self.assertEqual(self.places(report), [(merge, "f.txt", 7)])

    def test_each_list_in_a_message(self):
        for case, value in (("name", NAME), ("identifier", IDENT), ("token", github())):
            with self.subTest(case=case):
                self.fresh()
                sha = self.add(message="about %s today" % value)
                done = self.push_refused()
                self.assertIn("message", done.stderr)
                self.assertIn(sha[:12], done.stderr)
                self.assertNotIn(value, done.text)

    def test_each_list_in_a_path_that_is_never_printed(self):
        for case, value in (("name", NAME.lower()), ("identifier", IDENT), ("token", github())):
            with self.subTest(case=case):
                self.fresh()
                self.add({"docs/%s.md" % value: "plain\n"})
                self.assertNotIn(value, self.push_refused().text)
                done, report = self.report()
                self.assertTrue(report["findings"])
                self.assertNotIn(value.lower(), done.text.lower())

    def test_a_line_finding_in_a_file_whose_path_holds_a_name(self):
        self.add({"docs/%s.md" % NAME.lower(): NAME + "\n"})
        done, report = self.report()
        self.assertEqual([f["line"] for f in report["findings"] if isinstance(f.get("line"), int)], [1])
        self.assertNotIn(NAME.lower(), done.text.lower())

    def test_a_non_ascii_path_is_given_as_written(self):
        name = "docs/\N{LATIN SMALL LETTER E WITH ACUTE}t\N{LATIN SMALL LETTER E WITH ACUTE}.md"
        sha = self.add({name: NAME + "\n"})
        _, report = self.report()
        self.assertEqual(self.places(report), [(sha, name, 1)])

    def test_each_branch_name_given_with_a_range_is_searched(self):
        self.add()
        for case, branch, hidden in (("name", "feat/" + NAME.lower(), NAME.lower()),
                                     ("token", "s/" + github(), github()), ("identifier", IDENT, IDENT)):
            with self.subTest(case=case):
                done, report = self.report(extra=["--branch", branch])
                self.assertTrue(report["findings"])
                self.assertNotIn(hidden, done.text)

    def test_a_submodule_whose_path_holds_a_name(self):
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.git(self.repo, "update-index", "--add", "--cacheinfo",
                 "160000,%s,docs/%s-sub" % (head, NAME.lower()))
        self.git(self.repo, "commit", "-q", "-m", "submodule")
        done, report = self.report()
        self.assertTrue(report["findings"])
        self.assertNotIn(NAME.lower(), done.text.lower())

    def test_a_replaced_object_does_not_hide_the_commit(self):
        self.git(self.repo, "checkout", "-q", "-b", "other")
        clean = self.add({"docs/a.md": "clean\n"})
        self.git(self.repo, "checkout", "-q", "main")
        dirty = self.add({"docs/a.md": "token = %s\n" % github()})
        self.git(self.repo, "replace", dirty, clean)
        _, report = self.report(sha=dirty)
        self.assertEqual(self.places(report), [(dirty, "docs/a.md", 1)])
        self.git(self.repo, "update-ref", "refs/elsewhere/" + dirty, clean)
        self.env["GIT_REPLACE_REF_BASE"] = "refs/elsewhere/"
        done = self.tool_run([dirty, "--repo", str(self.repo), "--json"], cwd=self.root)
        self.assertEqual(done.returncode, 1, done.text)

    def test_inherited_git_variables_do_not_blind_the_range(self):
        sha = self.add({"docs/a.md": "token = %s\n" % github()})
        other = self.new_repo("other")
        self.git(self.repo, "update-ref", "refs/remotes/origin/main", self.base)
        cases = [{v: "1"} for v in ("GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS",
                                    "GIT_ICASE_PATHSPECS")]
        cases.append({"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other),
                      "GIT_INDEX_FILE": str(other / ".git" / "index"), "GIT_COMMON_DIR": str(other / ".git"),
                      "GIT_OBJECT_DIRECTORY": str(other / ".git" / "objects")})
        for case in cases:
            with self.subTest(case=sorted(case)):
                done = self.tool_run([sha, "--repo", str(self.repo), "--json"], cwd=self.root, env=case)
                self.assertEqual(done.returncode, 1, done.text)
                self.assertEqual(self.places(json.loads(done.stdout)), [(sha, "docs/a.md", 1)])

    def test_attributes_do_not_blind_the_range(self):
        (self.repo / ".git" / "info").mkdir(exist_ok=True)
        (self.repo / ".git" / "info" / "attributes").write_text("*.md binary\n")
        sha = self.add({".gitattributes": "* -diff\n*.txt binary\n", "docs/a.md": "token = %s\n" % github(),
                        "docs/b.txt": "at %s\n" % NAME})
        _, report = self.report()
        self.assertEqual(self.places(report), [(sha, "docs/a.md", 1), (sha, "docs/b.txt", 1)])

    def test_a_folder_inside_the_repository_is_read_as_the_repository(self):
        sha = self.add({"docs/a.md": "token = %s\n" % github()})
        self.git(self.repo, "update-ref", "refs/remotes/origin/main", self.base)
        done = self.tool_run([sha, "--repo", str(self.repo / "docs"), "--json"], cwd=self.root)
        self.assertEqual(done.returncode, 1, done.text)
        self.assertEqual(self.places(json.loads(done.stdout)), [(sha, "docs/a.md", 1)])

    def test_a_message_read_in_spite_of_log_show_signature(self):
        self.git(self.repo, "config", "log.showSignature", "true")
        self.add(message="at %s today" % NAME)
        self.assertIn("message", self.push_refused().stderr)

    def test_a_refusal_prints_no_value_in_either_form(self):
        token, other = github("Msg1"), github("Br01")
        self.add({"docs/%s-p.md" % NAME.lower(): "token %s\nat %s\ncd /%s/x\n" % (github(), NAME, IDENT)},
                 message="about %s %s %s" % (NAME, IDENT, token))
        ranged, _ = self.report(extra=["--branch", "feat/" + NAME.lower(), "--branch", "s/" + other])
        for done in (ranged, self.push_refused()):
            for value in (NAME, IDENT, github(), token, other):
                self.assertNotIn(value.lower(), done.text.lower())

    def test_a_check_changes_nothing_in_the_repository(self):
        self.add({"docs/a.md": "at %s\n" % NAME})
        self.git(self.repo, "update-ref", "refs/remotes/origin/main", self.base)

        def snapshot():
            return (self.git(self.repo, "for-each-ref"), self.git(self.repo, "count-objects", "-v"),
                    (self.repo / ".git" / "index").read_bytes(), self.git(self.repo, "status", "--porcelain"),
                    sorted(str(p) for p in self.repo.rglob("*") if ".git" not in p.parts))

        before = snapshot()
        self.report()
        self.push_refused()
        self.assertEqual(snapshot(), before)


class G2Refused(Scanner):
    def test_a_plain_text_push_of_a_full_repository_is_admitted(self):
        self.add({"docs/a.md": "clean\n"})
        self.admitted()

    def test_an_inherited_shallow_file_is_ignored(self):
        first = self.add({"docs/a.md": "token = %s\n" % github()})
        os.unlink(self.repo / "docs" / "a.md")
        self.add({"x.md": "plain\n"})
        last = self.add({"docs/b.md": "clean\n"})
        shallow = self.root / "shallow"
        shallow.write_text(last + "\n")
        self.git(self.repo, "update-ref", "refs/remotes/origin/main", self.base)
        done = self.tool_run([last, "--repo", str(self.repo), "--json"], cwd=self.root,
                             env={"GIT_SHALLOW_FILE": str(shallow)})
        self.assertEqual(done.returncode, 1, done.text)
        self.assertEqual(self.places(json.loads(done.stdout)), [(first, "docs/a.md", 1)])

    def test_a_shallow_repository(self):
        self.add({"docs/b.md": "clean\n"})
        last = self.add({"docs/c.md": "clean\n"})
        (self.repo / ".git" / "shallow").write_text(last + "\n")
        self.push_refused()

    def test_a_binary_file_holding_a_name(self):
        self.add({"bin/x.dat": b"\x00\x01\x02 " + NAME.encode() + b"\x00"})
        self.assertNotIn(NAME, self.push_refused().text)

    def test_an_utf16_file_is_never_admitted(self):
        self.add({"a.txt": IDENT.encode("utf-16")})
        self.push_refused()

    def test_a_latin_1_file_holding_an_identifier(self):
        self.add({"latin.txt": ("caf\N{LATIN SMALL LETTER E WITH ACUTE} " + IDENT + "\n").encode("latin-1")})
        self.assertNotIn(IDENT, self.push_refused().text)

    def test_a_link_replaced_by_a_file_that_holds_a_secret(self):
        os.symlink("elsewhere", self.repo / "note.md")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "link")
        os.unlink(self.repo / "note.md")
        self.add({"note.md": github() + "\n"})
        self.assertNotIn(github(), self.push_refused().text)

    def raw_push(self, extra, message):
        sha = self.raw_commit(extra=extra, message=message)
        return self.push_refused(stdin=self.line(sha))

    def test_a_message_in_its_declared_encoding(self):
        done = self.raw_push(["encoding UTF-16LE"], ("at %s\n" % NAME).encode("utf-16-le"))
        self.assertNotIn(NAME, done.text)

    def test_a_message_declared_utf16_but_written_in_utf8(self):
        for case, body in (("even length", b"at Quasarix  \n"), ("odd length", b"at Quasarix \n")):
            with self.subTest(case=case):
                self.assertNotIn(NAME, self.raw_push(["encoding UTF-16LE"], body).text)

    def test_a_clean_message_that_its_declared_encoding_cannot_read(self):
        self.raw_push(["encoding UTF-16LE"], b"cleanly\n")

    def test_an_unknown_encoding_or_bytes_it_cannot_read(self):
        for case, header, body in (("unknown", "encoding no-such-codec", b"clean\n"),
                                   ("unreadable", "encoding UTF-16LE", b"\xff\xfe\xfd")):
            with self.subTest(case=case):
                self.raw_push([header], body)


if __name__ == "__main__":
    unittest.main()
