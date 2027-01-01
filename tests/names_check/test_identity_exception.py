"""The one exception of the check: the name of the setting public_identity, which must also be
an exact entry of identities, is not compared with the case author identifier when name and
address are exactly that pair, for author, committer and tagger. With "none" there is no
exception. Nothing else is relaxed. Invented values only, throwaway repositories.
"""

import unittest

import test_argus_round2 as two
import test_check_names as cn

PUBLIC = "Quillfox"                   # agreed public name, also the case author
ADDRESS = "12345+quillfoxworld@users.noreply.example.invalid"
OTHER = "Agreed"                      # a second exact identity, not the case author
LONGER = PUBLIC + " Junior"
PAIR = {"name": PUBLIC, "email": ADDRESS}

IDENTITIES = [PAIR,
              {"name": OTHER, "email": cn.AGREED},
              {"name_prefix": "Quill", "email": cn.HELPER},
              {"name_prefix": "Quill", "email": ADDRESS},
              {"name_prefix": "Claude", "email": cn.HELPER}]


def pair(role, name=PUBLIC, email=ADDRESS):
    return {"GIT_%s_NAME" % role: name, "GIT_%s_EMAIL" % role: email}


AUTHOR = pair("AUTHOR")
COMMITTER = pair("COMMITTER")         # also the tagger of an annotated tag
BOTH = dict(AUTHOR, **COMMITTER)


class Case(two.Real):
    def setUp(self):
        super().setUp()
        self.sources["case author"].write_text("author: %s\n" % PUBLIC)
        self.settings()

    def settings(self, **changes):
        """public_identity=None writes "none"."""
        values = dict({"allowed_identities": IDENTITIES, "public_identity": PAIR}, **changes)
        if values["public_identity"] is None:
            values["public_identity"] = "none"
        super().settings(**values)

    def assert_refused(self, stdin=None, line=None):
        done = self.refused("finding", **({} if stdin is None else {"stdin": stdin}))
        self.assertNotIn(PUBLIC.lower(), done.text.lower())
        if line:
            self.assertIn(line, done.stderr)


class TheExactPairPasses(Case):
    def test_as_author_and_committer(self):
        self.add(env=BOTH)
        self.admitted()

    def test_as_author_alone(self):
        self.add(env=AUTHOR)
        self.admitted()

    def test_as_committer_alone(self):
        self.add(env=COMMITTER)
        self.admitted()

    def test_as_tagger_of_an_annotated_tag(self):
        self.add()
        tag = self.tag("v9", "Version 9", env=COMMITTER)
        self.admitted(stdin=self.line(tag, "refs/tags/v9"))

    def test_as_author_committer_and_tagger_of_an_annotated_tag(self):
        self.add(env=BOTH)
        tag = self.tag("v9", "Version 9", env=COMMITTER)
        self.admitted(stdin=self.line(tag, "refs/tags/v9"))

    def test_when_everything_is_read_from_an_empty_base(self):
        self.add(env=BOTH)
        self.publish()
        done = self.run_replay()
        self.assertEqual(done.returncode, 0, done.text)


class AnotherPairIsStillCompared(Case):
    """Only a co-author can be admitted by a prefix entry, so it is the role used here."""

    def co_authored(self, name, email):
        self.add(env=BOTH, message="change\n\nCo-Authored-By: %s <%s>" % (name, email))
        self.assert_refused()

    def test_the_same_name_with_another_address(self):
        self.co_authored(PUBLIC, cn.HELPER)

    def test_another_name_holding_the_identifier_with_the_same_address(self):
        self.co_authored(LONGER, ADDRESS)

    def test_the_exact_pair_as_a_co_author_line_stays_in_a_message(self):
        self.co_authored(PUBLIC, ADDRESS)


class AMergedTagIsNotExcepted(Case):
    """Only the merged tag's tagger holds the identifier: no message or file does."""

    merge_tag = cn.Identities.merge_tag

    def test_the_exact_pair_as_tagger_of_a_merged_tag(self):
        self.merge_tag("Side", COMMITTER)
        self.assert_refused()


class AnotherExactEntryIsStillCompared(Case):
    """Both pairs are admitted identities; neither is the public one."""

    OTHERS = (("same name, another address", PUBLIC, cn.HELPER),
              ("longer name, same address", LONGER, ADDRESS))

    def setUp(self):
        super().setUp()
        self.settings(allowed_identities=IDENTITIES + [
            {"name": n, "email": e} for _, n, e in self.OTHERS])

    def check_others(self, publish):
        for case, name, email in self.OTHERS:
            with self.subTest(case=case):
                self.git(self.repo, "reset", "-q", "--hard", self.base)
                self.git(self.repo, "tag", "-d", "v9", check=False)
                self.assert_refused(publish(name, email))

    def test_as_author(self):
        def publish(name, email):
            self.add(env=pair("AUTHOR", name, email))
        self.check_others(publish)

    def test_as_committer(self):
        def publish(name, email):
            self.add(env=pair("COMMITTER", name, email))
        self.check_others(publish)

    def test_as_tagger_of_an_annotated_tag(self):
        def publish(name, email):
            self.add()
            tag = self.tag("v9", "Version 9", env=pair("COMMITTER", name, email))
            return self.line(tag, "refs/tags/v9")
        self.check_others(publish)


class WithoutTheKeyThereIsNoException(Case):
    def setUp(self):
        super().setUp()
        self.settings(public_identity=None)

    def test_as_author(self):
        self.add(env=AUTHOR)
        self.assert_refused()

    def test_as_committer(self):
        self.add(env=COMMITTER)
        self.assert_refused()

    def test_as_tagger_of_an_annotated_tag(self):
        self.add()
        tag = self.tag("v9", "Version 9", env=COMMITTER)
        self.assert_refused(self.line(tag, "refs/tags/v9"))


class TheKeyMustBeAnExactEntry(Case):
    def test_a_pair_that_is_no_exact_entry_refuses_the_settings(self):
        self.add()
        for case, value in (
                ("another address", {"name": PUBLIC, "email": cn.STRANGER}),
                ("another name", {"name": LONGER, "email": ADDRESS}),
                ("admitted by a prefix entry only", {"name": PUBLIC, "email": cn.HELPER}),
                ("a prefix entry itself", {"name_prefix": "Quill", "email": ADDRESS}),
                ("bare text", PUBLIC)):
            with self.subTest(case=case):
                self.settings(public_identity=value)
                self.refused("settings")


class TheIdentifierIsStillRefusedElsewhere(Case):
    """Each push is made by the exact pair, so the exception applies and nothing more."""

    def test_in_a_commit_message(self):
        self.add(env=BOTH, message="by %s" % PUBLIC)
        self.assert_refused(line="in message")

    def test_in_a_tag_message(self):
        self.add(env=BOTH)
        tag = self.tag("v9", "by %s" % PUBLIC, env=COMMITTER)
        self.assert_refused(self.line(tag, "refs/tags/v9"), "in message")

    def test_in_a_file(self):
        self.add({"a.txt": "by %s\n" % PUBLIC}, env=BOTH)
        self.assert_refused(line="in a.txt, line 1")

    def test_in_a_file_path(self):
        self.add({"docs/%s.md" % PUBLIC.lower(): "plain\n"}, env=BOTH)
        self.assert_refused()

    def test_in_a_branch_name(self):
        sha = self.add(env=BOTH)
        self.assert_refused(self.line(sha, "refs/heads/" + PUBLIC.lower()), "in branch")

    def test_in_a_tag_name(self):
        sha = self.add(env=BOTH)
        self.assert_refused(self.line(sha, "refs/tags/" + PUBLIC.lower()), "in branch")


class TheOtherListsStillApplyToTheAgreedName(Case):
    def check_listed(self, source, text):
        self.sources[source].write_text(text)
        self.add(env=BOTH)
        self.assert_refused()

    def test_in_the_names_list(self):
        self.check_listed("names list", "%s\n%s\n" % (cn.NAME, PUBLIC))

    def test_in_the_identifiers_file(self):
        self.check_listed("identifiers file", "%s\n%s\n" % (cn.LOCAL_ID, PUBLIC))

    def test_in_the_team_extract(self):
        self.check_listed("team extract", "referential_teams:\n- name: %s\n- name: %s\n"
                          % (cn.TEAM, PUBLIC))


class AgreedRoles(Case):
    """One push by an agreed name, in each role that holds a person."""

    AGREED_NAME = "Quill Fenwick"
    ROLES = ("author", "committer", "tagger")

    def agree(self, name):
        self.settings(public_identity=None, allowed_identities=IDENTITIES + [
            {"name": name, "email": cn.AGREED}])

    def publish_as(self, role, name=None):
        self.git(self.repo, "reset", "-q", "--hard", self.base)
        self.git(self.repo, "tag", "-d", "v9", check=False)
        env = pair("AUTHOR" if role == "author" else "COMMITTER", name or self.AGREED_NAME, cn.AGREED)
        if role != "tagger":
            return self.line(self.add(env=env))
        self.add()
        return self.line(self.tag("v9", "Version 9", env=env), "refs/tags/v9")


class AnAgreedNameIsComparedAsWritten(AgreedRoles):
    """Against the listed identifiers, an agreed author, committer or tagger name is read as written,
    raw and normalised, never in its rewritten forms: the listed "quill-fenwick" is not "Quill Fenwick"."""

    def setUp(self):
        super().setUp()
        self.agree(self.AGREED_NAME)

    def test_another_spelling_listed_admits_the_agreed_name(self):
        self.sources["identifiers file"].write_text("%s\nquill-fenwick\n" % cn.LOCAL_ID)
        for role in self.ROLES:
            with self.subTest(role=role):
                self.admitted(stdin=self.publish_as(role))

    def test_the_name_as_written_listed_refuses_it(self):
        self.sources["identifiers file"].write_text("%s\n%s\n" % (cn.LOCAL_ID, self.AGREED_NAME))
        for role in self.ROLES:
            with self.subTest(role=role):
                done = self.refused("finding", stdin=self.publish_as(role))
                self.assertNotIn(self.AGREED_NAME.lower(), done.text.lower())


class AnAgreedNameKeepsTheFullReadingOfTheNamesList(AgreedRoles):
    def check_refused(self, listed, agreed):
        self.sources["names list"].write_text("%s\n%s\n" % (cn.NAME, listed), encoding="utf-8")
        self.agree(agreed)
        for role in self.ROLES:
            with self.subTest(role=role):
                done = self.refused("finding", stdin=self.publish_as(role, agreed))
                for value in (listed, agreed):
                    self.assertNotIn(value.lower(), done.text.lower())

    def test_an_accent_left_out_of_a_listed_name_is_refused(self):
        self.check_refused("Québlor", "Queblor")

    def test_an_accent_added_to_a_listed_name_is_refused(self):
        self.check_refused("Queblor", "Québlor")

    def test_the_words_of_a_listed_name_in_the_other_order_are_refused(self):
        self.check_refused("Quill Fenwick", "Fenwick Quill")

    def test_a_listed_hyphenated_name_written_with_spaces_is_refused(self):
        self.check_refused("Jean-Quill Fenwick", "Jean Quill Fenwick")


class AnAgreedNameKeepsTheFullReadingOfTheTeamLabels(AgreedRoles):
    def check(self, label, agreed, admitted):
        self.sources["team extract"].write_text(
            "referential_teams:\n- name: %s\n- name: %s\n" % (cn.TEAM, label), encoding="utf-8")
        self.agree(agreed)
        for role in self.ROLES:
            with self.subTest(role=role):
                stdin = self.publish_as(role, agreed)
                if admitted:
                    self.admitted(stdin=stdin)
                else:
                    done = self.refused("finding", stdin=stdin)
                    self.assertNotIn(label.lower(), done.text.lower())

    def test_the_words_of_a_team_label_in_the_other_order_are_refused(self):
        self.check(cn.TEAM, "Quibbles Grumlo", admitted=False)

    def test_a_label_of_two_common_words_in_plain_writing_is_admitted(self):
        self.check("Data Platform", "Data Platform Bot", admitted=True)

    def test_a_label_of_two_common_words_inside_a_longer_word_is_admitted(self):
        self.check("Shared Tech", "Shared Technology", admitted=True)


if __name__ == "__main__":
    unittest.main()
