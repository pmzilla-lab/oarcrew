"""A non-empty default on a declared secret variable is refused (decision of 2026-12-31). Invented names and values.

The expansions are put together at run time, so that this file holds no line the rule refuses."""

import re
import unittest

from nc_case import MARK
from test_scanner_rules import NAME, PWVAR, TOKVAR, Scanner

VALUE = "Vq8r" + "Lm3Tz"
OTHER_VALUE = "Hn5w" + "Kd2Pb"
SUFFIXED = PWVAR + "_QZ_FLOW"
PLAIN = "QUILL_COLOR"
FILE = "tools/run.sh"
OPERATORS = (":-", "-", ":=", "=")


def expansion(name, operator, default):
    return "$" + "{" + name + operator + default + "}"


class DefaultCase(Scanner):
    def script(self, *lines):
        """Commits a script whose line 1 is harmless: the given lines start at line 2."""
        self.fresh()
        return self.add({FILE: "#!/bin/sh\n" + "".join(line + "\n" for line in lines)})

    def assert_named(self, done, name, line):
        """One refusal line gives the file, the line and the variable name."""
        said = [text for text in done.stderr.splitlines()
                if text.startswith(MARK) and FILE in text and re.search(r"line %d\b" % line, text)]
        self.assertTrue(any(re.search(r"(?<![A-Z0-9_])%s(?![A-Z0-9_])" % name, text) for text in said), done.text)

    def assert_line_refused(self, line, name=SUFFIXED, values=(VALUE,)):
        self.script(line)
        done = self.run_check()
        self.assertEqual(done.returncode, 1, done.text)
        self.assertNotIn("check impossible", done.text)
        self.assert_named(done, name, 2)
        for value in values:
            self.assertNotIn(value, done.text)

    def assert_line_admitted(self, line):
        self.script(line)
        self.admitted()


class RefusedDefaults(DefaultCase):
    def test_a_default_used_when_unset_or_empty_is_refused(self):
        self.assert_line_refused("psql " + expansion(SUFFIXED, ":-", VALUE))

    def test_a_default_used_when_unset_is_refused(self):
        self.assert_line_refused("psql " + expansion(SUFFIXED, "-", VALUE))

    def test_a_default_assigned_when_unset_or_empty_is_refused(self):
        self.assert_line_refused(": " + expansion(SUFFIXED, ":=", VALUE))

    def test_a_default_assigned_when_unset_is_refused(self):
        self.assert_line_refused(": " + expansion(SUFFIXED, "=", VALUE))

    def test_a_variable_declared_without_suffix_is_refused(self):
        for operator in OPERATORS:
            with self.subTest(operator=operator):
                self.assert_line_refused("run " + expansion(TOKVAR, operator, VALUE), name=TOKVAR)

    def test_a_declared_name_without_its_suffix_is_refused(self):
        self.assert_line_refused("run " + expansion(PWVAR, ":-", VALUE), name=PWVAR)

    def test_a_quoted_default_or_a_quoted_expansion_is_refused(self):
        writings = (expansion(SUFFIXED, ":-", '"%s"' % VALUE), expansion(SUFFIXED, ":-", "'%s'" % VALUE),
                    '"%s"' % expansion(SUFFIXED, ":-", VALUE))
        for number, writing in enumerate(writings):
            with self.subTest(case=number):
                self.assert_line_refused("psql " + writing)

    def test_a_default_that_begins_with_a_sign_or_a_space_is_refused(self):
        for number, sign in enumerate((" ", ";", "#", ",", ")", "&", "|")):
            with self.subTest(case=number):
                self.assert_line_refused("psql " + expansion(SUFFIXED, ":-", sign + VALUE))

    def test_a_default_nested_in_another_default_is_refused(self):
        self.assert_line_refused("psql " + expansion(PLAIN, ":-", expansion(SUFFIXED, ":-", VALUE)))

    def test_each_of_two_variables_of_a_line_is_named(self):
        self.script("run " + expansion(SUFFIXED, ":-", VALUE) + " " + expansion(TOKVAR, "-", OTHER_VALUE))
        done = self.run_check()
        self.assertEqual(done.returncode, 1, done.text)
        for name in (SUFFIXED, TOKVAR):
            self.assert_named(done, name, 2)
        for value in (VALUE, OTHER_VALUE):
            self.assertNotIn(value, done.text)

    def test_the_value_is_in_no_output_of_any_input(self):
        line = "psql " + expansion(SUFFIXED, ":-", VALUE)
        with self.subTest(input="text"):
            done = self.run_text("one\ntwo\n" + line + "\n")
            self.assertEqual(done.returncode, 1, done.text)
            self.assertRegex(done.stderr, r"line 3\b")
            self.assertIn(SUFFIXED, done.stderr)
            self.assertNotIn(VALUE, done.text)
        sha = self.script(line)
        with self.subTest(input="push"):
            done = self.run_check()
            self.assertEqual(done.returncode, 1, done.text)
            self.assertNotIn(VALUE, done.text)
        with self.subTest(input="range"):
            done, report = self.report()
            self.assertEqual(self.places(report), [(sha, FILE, 2)])
            self.assertNotIn(VALUE, done.text)
        with self.subTest(input="replay"):
            self.publish()
            done = self.run_replay()
            self.assertEqual(self.result()["status"], "findings", done.text)
            self.assertNotIn(VALUE, done.text)
            self.assertNotIn(VALUE, self.result_path.read_text())


class AdmittedDefaults(DefaultCase):
    def test_an_empty_default_is_admitted(self):
        for operator in OPERATORS:
            with self.subTest(operator=operator):
                self.assert_line_admitted('[ -z "%s" ] && exit 1' % expansion(SUFFIXED, operator, ""))

    def test_an_empty_quoted_default_is_admitted(self):
        for operator in OPERATORS:
            for quotes in ('""', "''"):
                with self.subTest(operator=operator, quotes=quotes):
                    self.assert_line_admitted("run " + expansion(SUFFIXED, operator, quotes))

    def test_a_name_that_is_not_secret_takes_a_default(self):
        for operator in OPERATORS:
            with self.subTest(operator=operator):
                self.assert_line_admitted("run " + expansion(PLAIN, operator, VALUE))

    def test_a_longer_name_than_one_declared_without_suffix_takes_a_default(self):
        self.assert_line_admitted("run " + expansion(TOKVAR + "_HINT", ":-", VALUE))

    def test_a_secret_variable_without_default_is_admitted(self):
        for number, writing in enumerate(("$" + SUFFIXED, "$" + "{" + SUFFIXED + "}",
                                          expansion(SUFFIXED, ":?", "not set"), expansion(SUFFIXED, "?", "not set"),
                                          expansion(SUFFIXED, ":+", "yes"), expansion(SUFFIXED, "+", "yes"))):
            with self.subTest(case=number):
                self.assert_line_admitted('run "%s"' % writing)


class NameInTheSuffix(DefaultCase):
    """The suffix of a variable name is free text: what a list holds there is never printed back."""

    IDENT = "vexident"

    def assert_withheld(self, listed):
        line = "psql " + expansion(PWVAR + "_" + listed.upper(), ":-", VALUE)
        with self.subTest(input="text"):
            done = self.run_text("one\ntwo\n" + line + "\n")
            self.assert_no_print(done, listed, r"default.*line 3\b")
        self.script(line)
        with self.subTest(input="push"):
            self.assert_no_print(self.run_check(), listed,
                                 r"default.*%s.*line 2\b" % re.escape(FILE))

    def assert_no_print(self, done, listed, place):
        self.assertEqual(done.returncode, 1, done.text)
        self.assertNotIn("check impossible", done.text)
        said = [text for text in done.stderr.splitlines() if text.startswith(MARK)]
        self.assertTrue(any(re.search(place, text) for text in said), done.text)
        self.assertNotIn(listed.lower(), done.text.lower())
        self.assertNotIn(VALUE, done.text)

    def test_a_listed_name_in_the_suffix_is_refused_and_not_printed(self):
        self.assert_withheld(NAME)

    def test_an_identifier_in_the_suffix_is_refused_and_not_printed(self):
        self.put_lists(idents=(self.IDENT,))
        self.assert_withheld(self.IDENT)


class OtherWritings(DefaultCase):
    """Writings where something stands between "${" and the declared name."""

    DEFAULTS = (":-", "-")

    @staticmethod
    def writings(operator, default):
        return (("prefix the assignment rule accepts", expansion("TEST_" + SUFFIXED, operator, default)),
                ("doubled braces of an f-string", 'f"%s"' % ("$" + "{{" + SUFFIXED + operator + default + "}}")),
                ("zsh expansion flag", expansion("(q)" + SUFFIXED, operator, default)),
                ("indirect expansion", expansion("!" + SUFFIXED, operator, default)))

    def assert_writing_refused(self, number):
        for operator in self.DEFAULTS:
            case, writing = self.writings(operator, VALUE)[number]
            with self.subTest(writing=case, operator=operator):
                self.script("run " + writing)
                done = self.run_check()
                self.assertEqual(done.returncode, 1, done.text)
                self.assertNotIn("check impossible", done.text)
                said = [text for text in done.stderr.splitlines()
                        if text.startswith(MARK) and FILE in text and re.search(r"line 2\b", text)]
                self.assertTrue(any(re.search(r"%s(?![A-Z0-9_])" % SUFFIXED, text) for text in said), done.text)
                self.assertNotIn(VALUE, done.text)

    def test_a_default_after_a_prefixed_name_is_refused(self):
        self.assert_writing_refused(0)

    def test_a_default_in_doubled_braces_is_refused(self):
        self.assert_writing_refused(1)

    def test_a_default_after_a_zsh_flag_is_refused(self):
        self.assert_writing_refused(2)

    def test_a_default_of_an_indirect_expansion_is_refused(self):
        self.assert_writing_refused(3)

    def test_an_empty_default_of_these_writings_is_admitted(self):
        for operator in self.DEFAULTS:
            for empty in ("", '""', "''"):
                for case, writing in self.writings(operator, empty):
                    with self.subTest(writing=case, operator=operator, empty=empty):
                        self.assert_line_admitted("run " + writing)


if __name__ == "__main__":
    unittest.main()
