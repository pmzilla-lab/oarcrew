"""The push form of tools/check_names.py: ref lines on stdin, the pushed repository as cwd.

Tests of the present check, carried: same assertions, on the rules held in the tool.
Everything is throwaway, all names are invented.
"""

import getpass
import json
import unittest

from nc_case import (ACCENT, AGREED, AUTHOR_ID, BOM, DATE, FORBIDDEN_IN_OUTPUT, HELPER, IDENTITIES,
                     LOCAL_ID, MARK, NAME, SECRET, STRANGER, STRANGER_NAME, TEAM, ZERO, CheckCase)


class Findings(CheckCase):
    """Rule 1: every finding on what the push adds since the base."""

    def test_a_clean_push_is_admitted_and_the_scanner_really_ran(self):
        self.add()
        self.commits_read(self.admitted(), 1)

    def test_a_name_in_an_added_line_is_refused(self):
        self.add({"a.txt": "about %s\n" % NAME})
        self.refused("finding")

    def test_a_team_name_is_refused(self):
        self.add({"a.txt": "about %s\n" % TEAM})
        self.refused("finding")

    def test_a_local_identifier_is_refused(self):
        self.add({"a.txt": "by %s\n" % LOCAL_ID})
        self.refused("finding")

    def test_the_case_authors_identifier_is_refused(self):
        self.add({"a.txt": "by %s\n" % AUTHOR_ID})
        self.refused("finding")

    def test_a_name_in_a_commit_message_is_refused(self):
        self.add(message="for %s" % NAME)
        self.refused("finding")

    def test_a_name_in_the_branch_name_is_refused(self):
        sha = self.add()
        self.refused("finding", stdin=self.line(sha, "refs/heads/feat/" + NAME.lower()))

    def test_a_name_removed_by_a_later_commit_is_still_refused(self):
        self.add({"a.txt": NAME + "\n"})
        self.add({"a.txt": "gone\n"})
        self.refused("finding")

    def test_what_the_base_already_holds_is_not_read_again(self):
        self.settings(base=self.add({"a.txt": NAME + "\n"}))
        self.add()
        self.admitted()

    def test_an_unread_binary_file_is_refused(self):
        self.add({"image.bin": b"\x00\x01\x02"})
        self.refused("finding")

    def test_a_name_in_the_message_of_an_annotated_tag_is_refused(self):
        self.add()
        tag = self.tag("v9", "for %s" % NAME)
        self.refused("finding", stdin=self.line(tag, "refs/tags/v9"))

    def test_an_annotated_tag_with_a_clean_message_is_admitted(self):
        self.add()
        tag = self.tag("v9", "Version 9")
        self.admitted(stdin=self.line(tag, "refs/tags/v9"))

    def test_the_second_ref_of_a_push_is_read_too(self):
        clean = self.add()
        self.git(self.repo, "checkout", "-q", "-b", "other", self.base)
        bad = self.add({"b.txt": NAME + "\n"})
        self.refused("finding", cwd=self.repo,
                     stdin=self.line(clean) + self.line(bad, "refs/heads/other"))

    def test_a_push_from_a_linked_worktree_is_read(self):
        tree = self.root / "tree"
        self.git(self.repo, "worktree", "add", "-q", "-b", "side", str(tree))
        (tree / "a.txt").write_text(NAME + "\n")
        self.git(tree, "add", "-A")
        self.git(tree, "commit", "-q", "-m", "side")
        sha = self.git(tree, "rev-parse", "HEAD")
        self.refused("finding", cwd=tree, stdin=self.line(sha, "refs/heads/side"))

    def test_a_deletion_is_admitted(self):
        self.admitted(stdin="(delete) %s refs/heads/old %s\n" % (ZERO, self.base))


class Sources(CheckCase):
    """Rule 2: a list that cannot be searched refuses, whatever the other lists hold."""

    def check_each(self, spoil):
        self.add()
        for source, path in self.sources.items():
            with self.subTest(source=source):
                saved = path.read_text()
                spoil(source, path)
                try:
                    self.refused(source)
                finally:
                    if path.exists():
                        path.chmod(0o600)
                    path.write_text(saved)

    def test_a_missing_source_refuses(self):
        self.check_each(lambda source, path: path.unlink())

    def test_an_unreadable_source_refuses(self):
        self.check_each(lambda source, path: path.chmod(0))

    def test_an_empty_source_refuses(self):
        self.check_each(lambda source, path: path.write_text(""))

    def test_a_source_that_holds_nothing_to_search_refuses(self):
        nothing = {"names list": "# only a comment\n\n",
                   "team extract": "referential_teams: []\ncatalogue_teams: []\n",
                   "identifiers file": "# only a comment\n\n",
                   "case author": "author:\n"}
        self.check_each(lambda source, path: path.write_text(nothing[source]))

    def test_a_source_that_is_not_utf8_refuses(self):
        self.check_each(lambda source, path: path.write_bytes(b"\xff\xfe\xff\n"))


class Identities(CheckCase):
    """Rule 3: the short list of agreed addresses; the commit is named, never the person."""

    def stranger(self, *roles):
        env = {}
        for role in roles:
            env["GIT_%s_NAME" % role] = STRANGER_NAME
            env["GIT_%s_EMAIL" % role] = STRANGER
        return env

    def test_an_author_or_committer_outside_the_list_is_refused_and_the_commit_named(self):
        for role in ("AUTHOR", "COMMITTER"):
            with self.subTest(role=role):
                self.git(self.repo, "reset", "-q", "--hard", self.base)
                sha = self.add(env=self.stranger(role))
                self.assertIn(sha[:7], self.refused("identity").text)

    def test_an_earlier_commit_of_the_push_is_checked_too(self):
        bad = self.add(env=self.stranger("AUTHOR"))
        self.add()
        self.assertIn(bad[:7], self.refused("identity").text)

    def test_any_name_beginning_claude_is_admitted_with_the_second_address(self):
        self.add(message="x\n\nCo-Authored-By: Claude Invented 9 <%s>" % HELPER)
        self.admitted()

    def test_an_agreed_co_author_is_admitted(self):
        self.add(message="x\n\nCo-Authored-By: Claude Helper <%s>" % HELPER)
        self.admitted()

    def test_a_co_author_outside_the_list_is_refused_in_any_letter_case(self):
        for key in ("Co-Authored-By", "co-authored-by"):
            with self.subTest(key=key):
                self.git(self.repo, "reset", "-q", "--hard", self.base)
                sha = self.add(message="x\n\n%s: %s <%s>" % (key, STRANGER_NAME, STRANGER))
                self.assertIn(sha[:7], self.refused("identity").text)

    def test_a_second_co_author_outside_the_list_is_refused(self):
        self.add(message="x\n\nCo-Authored-By: Claude Helper <%s>\nCo-Authored-By: %s <%s>"
                 % (HELPER, STRANGER_NAME, STRANGER))
        self.refused("identity")

    def test_a_co_author_line_without_an_address_is_refused(self):
        self.add(message="x\n\nCo-Authored-By: %s" % STRANGER_NAME)
        self.refused("identity")

    def test_a_tagger_outside_the_list_is_refused_and_the_tagged_commit_named(self):
        sha = self.add()
        tag = self.tag("v9", "Version 9", env=self.stranger("COMMITTER"))
        done = self.refused("identity", stdin=self.line(tag, "refs/tags/v9"))
        self.assertIn(sha[:7], done.text)

    def test_a_co_author_outside_the_list_in_a_tag_message_is_refused(self):
        self.add()
        tag = self.tag("v9", "Version 9\n\nCo-Authored-By: %s <%s>"
                       % (STRANGER_NAME, STRANGER))
        self.refused("identity", stdin=self.line(tag, "refs/tags/v9"))

    def merge_tag(self, tag_message, tagger_env=None):
        """A merge commit that carries an unsigned copy of a tag in a mergetag header.

        Written by hand: git only copies signed tags, and a signature may itself be refused.
        """
        env = dict(self.identity, **(tagger_env or {}))
        self.git(self.repo, "checkout", "-q", "-b", "side")
        side = self.add({"side.txt": "plain\n"})
        self.git(self.repo, "checkout", "-q", "main")
        tag = ["object " + side, "type commit", "tag v-side", "tagger " + self.who(
            env["GIT_COMMITTER_NAME"], env["GIT_COMMITTER_EMAIL"]), ""]
        tag += tag_message.split("\n")
        head = self.git(self.repo, "rev-parse", "HEAD")
        sha = self.raw_commit(extra=["mergetag " + "\n ".join(tag)], message="merge side\n",
                              parents=[head, side])
        self.git(self.repo, "update-ref", "refs/heads/main", sha)
        self.assertIn("\nmergetag object ", self.git(self.repo, "cat-file", "commit", sha))
        return sha

    def test_a_merged_tag_by_the_agreed_identity_is_admitted(self):
        self.merge_tag("Side")
        self.admitted()

    def test_a_tagger_outside_the_list_in_a_mergetag_header_is_refused(self):
        sha = self.merge_tag("Side", tagger_env=self.stranger("COMMITTER"))
        self.assertIn(sha[:7], self.refused("identity").text)

    def test_a_co_author_outside_the_list_in_a_mergetag_header_is_refused(self):
        sha = self.merge_tag("Side\n\nCo-Authored-By: %s <%s>" % (STRANGER_NAME, STRANGER))
        self.assertIn(sha[:7], self.refused("identity").text)

    # -- rule 7: the name part of an identity is content too ----------
    # The address stays agreed, so only the name can cause the refusal.

    def identity_named(self, role, word):
        return {"GIT_%s_NAME" % role: word}

    def check_names_refused(self, publish):
        """publish(word) returns (commit to be named, ref lines or None for HEAD)."""
        for word_kind, word in (("sensitive name", NAME), ("case identifier", AUTHOR_ID)):
            with self.subTest(word=word_kind):
                self.git(self.repo, "checkout", "-q", "-f", "main")
                self.git(self.repo, "reset", "-q", "--hard", self.base)
                self.git(self.repo, "branch", "-q", "-D", "side", check=False)
                self.git(self.repo, "tag", "-d", "v-side", "v9", check=False)
                self.allow(word)
                sha, stdin = publish(word)
                self.assertIn(sha[:7], self.refused("finding", stdin=stdin).text)

    def test_a_listed_word_as_author_name_is_refused(self):
        self.check_names_refused(
            lambda word: (self.add(env=self.identity_named("AUTHOR", word)), None))

    def test_a_listed_word_as_committer_name_is_refused(self):
        self.check_names_refused(
            lambda word: (self.add(env=self.identity_named("COMMITTER", word)), None))

    def test_a_listed_word_in_an_earlier_commit_of_the_range_is_refused(self):
        def publish(word):
            sha = self.add(env=self.identity_named("AUTHOR", word))
            self.add()
            return sha, None
        self.check_names_refused(publish)

    def test_a_listed_word_as_co_author_name_is_refused(self):
        self.check_names_refused(lambda word: (
            self.add(message="x\n\nCo-Authored-By: %s <%s>" % (word, HELPER)), None))

    def test_a_listed_word_as_tagger_name_is_refused(self):
        def publish(word):
            sha = self.add()
            tag = self.tag("v9", "Version 9", env=self.identity_named("COMMITTER", word))
            return sha, self.line(tag, "refs/tags/v9")
        self.check_names_refused(publish)

    def test_a_listed_word_as_co_author_name_in_a_tag_message_is_refused(self):
        def publish(word):
            sha = self.add()
            tag = self.tag("v9", "Version 9\n\nCo-Authored-By: %s <%s>" % (word, HELPER))
            return sha, self.line(tag, "refs/tags/v9")
        self.check_names_refused(publish)

    def test_a_listed_word_as_tagger_name_in_a_mergetag_header_is_refused(self):
        self.check_names_refused(lambda word: (self.merge_tag(
            "Side", tagger_env=self.identity_named("COMMITTER", word)), None))

    def test_a_listed_word_as_co_author_name_in_a_mergetag_header_is_refused(self):
        self.check_names_refused(lambda word: (self.merge_tag(
            "Side\n\nCo-Authored-By: %s <%s>" % (word, HELPER)), None))

    def test_a_listed_word_in_an_identity_the_base_already_holds_is_admitted(self):
        self.settings(base=self.add(env=self.identity_named("AUTHOR", NAME)))
        self.add()
        self.admitted()


class Writes(CheckCase):
    """Rules 5 and 6: nothing kept, the base never moved, any doubt refuses."""


    def check_leaves_nothing(self, expected):
        before = self.state_path.read_bytes()
        done = self.run_check()
        self.assertEqual(done.returncode, expected, done.text)
        self.commits_read(done, 1)
        self.assertEqual(self.state_path.read_bytes(), before)
        self.assertEqual(list((self.root / "tmp").iterdir()), [])

    def test_an_admitted_push_leaves_nothing_and_does_not_move_the_base(self):
        self.add()
        self.check_leaves_nothing(0)

    def test_a_refused_push_leaves_nothing_and_does_not_move_the_base(self):
        self.add({"a.txt": NAME + "\n"})
        self.check_leaves_nothing(1)

    def test_an_admitted_push_is_read_again_from_the_same_base_next_time(self):
        self.add()
        self.admitted()
        self.add({"a.txt": NAME + "\n"})
        self.add({"a.txt": "gone\n"})
        self.refused("finding")


    def test_a_base_that_the_repository_does_not_hold_refuses(self):
        self.add()
        self.settings(base="2" * 40)
        self.refused("state")

    def test_an_unexpected_ref_line_or_an_unknown_object_refuses(self):
        self.add()
        for stdin in ("refs/heads/main only-three %s\n" % ZERO,
                      self.line("3" * 40)):
            with self.subTest(stdin=stdin):
                self.refused("push input", stdin=stdin)

    def test_a_tag_that_does_not_name_a_commit_refuses(self):
        tag = self.tag("tree", "a tree", target="HEAD^{tree}")
        self.refused("push input", stdin=self.line(tag, "refs/tags/tree"))

    def test_settings_missing_broken_or_incomplete_refuse(self):
        self.add()
        good = json.loads(self.settings_path.read_text())
        cases = {"broken": "{", "empty list": json.dumps(dict(good, identities=[]))}
        for key in good:
            cases["without " + key] = json.dumps({k: v for k, v in good.items() if k != key})
        for case, text in cases.items():
            with self.subTest(case=case):
                self.settings_path.write_text(text)
                self.refused("settings: identities" if case == "empty list" else "settings")
        self.settings_path.unlink()
        self.refused("settings")

    def test_settings_with_an_unknown_key_refuse(self):
        self.add()
        good = json.loads(self.settings_path.read_text())
        self.settings_path.write_text(json.dumps(dict(good, unknown_setting=["invented"])))
        self.refused("settings: unknown key unknown_setting")


class IdentityPairs(CheckCase):
    """Rule 8: a name and an address are admitted together or not at all."""

    WRONG = (("another name, first address", STRANGER_NAME, AGREED),
             ("longer name, first address", "Agreed Vex", AGREED),
             ("Claude name, first address", "Claude Invented", AGREED),
             ("another name, second address", STRANGER_NAME, HELPER),
             ("agreed name, second address", "Agreed", HELPER),
             ("Claude not at the start", "Vex Claude", HELPER))

    merge_tag = Identities.merge_tag

    def check_wrong_pairs(self, publish):
        for case, name, email in self.WRONG:
            with self.subTest(case=case):
                self.git(self.repo, "checkout", "-q", "-f", "main")
                self.git(self.repo, "reset", "-q", "--hard", self.base)
                self.git(self.repo, "branch", "-q", "-D", "side", check=False)
                sha, stdin = publish(name, email)
                self.assertIn(sha[:7], self.refused("identity", stdin=stdin).text)

    def moved(self, sha):
        self.git(self.repo, "update-ref", "refs/heads/main", sha)
        return sha, None

    def tagged(self, **fields):
        sha = self.add()
        tag = self.raw("tag", self.tag_bytes(sha, **fields))
        return sha, self.line(tag, "refs/tags/v9")

    def test_a_wrong_pair_as_author_is_refused(self):
        self.check_wrong_pairs(lambda n, e: self.moved(self.raw_commit(author=self.who(n, e))))

    def test_a_wrong_pair_as_committer_is_refused(self):
        self.check_wrong_pairs(
            lambda n, e: self.moved(self.raw_commit(committer=self.who(n, e))))

    def test_a_wrong_pair_as_tagger_is_refused(self):
        self.check_wrong_pairs(lambda n, e: self.tagged(tagger=self.who(n, e)))

    def test_a_wrong_pair_as_co_author_is_refused(self):
        self.check_wrong_pairs(lambda n, e: (
            self.add(message="x\n\nCo-Authored-By: %s <%s>" % (n, e)), None))

    def test_a_wrong_pair_as_co_author_in_a_tag_is_refused(self):
        self.check_wrong_pairs(lambda n, e: self.tagged(
            message="Version 9\n\nCo-Authored-By: %s <%s>\n" % (n, e)))

    def test_a_wrong_pair_in_a_merged_tag_is_refused(self):
        self.check_wrong_pairs(lambda n, e: (self.merge_tag(
            "Side", {"GIT_COMMITTER_NAME": n, "GIT_COMMITTER_EMAIL": e}), None))

    def check_claude_refused(self, publish):
        sha, stdin = publish("Claude Invented 9", HELPER)
        self.assertIn(sha[:7], self.refused("identity", stdin=stdin).text)

    def test_a_claude_identity_as_author_is_refused(self):
        self.check_claude_refused(
            lambda n, e: self.moved(self.raw_commit(author=self.who(n, e))))

    def test_a_claude_identity_as_committer_is_refused(self):
        self.check_claude_refused(
            lambda n, e: self.moved(self.raw_commit(committer=self.who(n, e))))

    def test_a_claude_identity_as_tagger_is_refused(self):
        self.check_claude_refused(lambda n, e: self.tagged(tagger=self.who(n, e)))

    def test_a_claude_identity_as_tagger_of_a_merged_tag_is_refused(self):
        self.check_claude_refused(lambda n, e: (self.merge_tag(
            "Side", {"GIT_COMMITTER_NAME": n, "GIT_COMMITTER_EMAIL": e}), None))

    def test_a_settings_entry_that_would_admit_any_name_or_none_is_refused(self):
        self.add()
        for case, entry in (
                ("address alone", {"email": AGREED}),
                ("empty prefix", {"name_prefix": "", "email": AGREED}),
                ("empty name", {"name": "", "email": AGREED}),
                ("both", {"name": "Agreed", "name_prefix": "A", "email": AGREED}),
                ("no address", {"name": "Agreed"}),
                ("bare text", AGREED)):
            with self.subTest(case=case):
                self.settings(allowed_identities=IDENTITIES + [entry])
                self.refused("settings")


class SourceAndTextCases:
    """Rules 10 and 11."""

    def check_marked_source(self, source, word):
        path = self.sources[source]
        path.write_text(BOM + path.read_text(encoding="utf-8"), encoding="utf-8")
        self.add({"a.txt": "by %s\n" % word})
        self.refused_any(("finding", source))

    def test_a_byte_order_mark_in_the_identifiers_file_refuses(self):
        self.check_marked_source("identifiers file", LOCAL_ID)

    def test_a_byte_order_mark_in_the_cases_file_refuses(self):
        self.check_marked_source("case author", AUTHOR_ID)

    def check_named(self, sha, commit, ref="refs/heads/main"):
        done = self.refused_any(stdin=self.line(sha, ref))
        self.assertIn(commit[:7], done.text)

    def test_a_latin_1_author_name_is_refused(self):
        self.allow(ACCENT)
        for case, extra in (("no header", ()), ("declared", ("encoding ISO-8859-1",))):
            with self.subTest(case=case):
                sha = self.raw_commit(author=self.who(ACCENT).encode("latin-1"), extra=extra)
                self.check_named(sha, sha)

    def test_a_latin_1_co_author_name_is_refused(self):
        self.allow("Claude " + ACCENT)
        message = "x\n\nCo-Authored-By: Claude %s <%s>\n" % (ACCENT, HELPER)
        sha = self.raw_commit(message=message.encode("latin-1"))
        self.check_named(sha, sha)

    def test_a_latin_1_tagger_name_is_refused(self):
        self.allow(ACCENT)
        commit = self.add()
        tag = self.raw("tag", self.tag_bytes(commit, tagger=self.who(ACCENT).encode("latin-1")))
        self.check_named(tag, commit, "refs/tags/v9")

    def test_a_latin_1_tag_message_is_refused(self):
        commit = self.add()
        message = ("for %s\n" % ACCENT).encode("latin-1")
        tag = self.raw("tag", self.tag_bytes(commit, message=message))
        self.check_named(tag, commit, "refs/tags/v9")

    def test_a_latin_1_ref_name_is_refused(self):
        commit = self.add()
        ref = "refs/heads/" + ACCENT.lower().encode("latin-1").decode("utf-8", "surrogateescape")
        self.check_named(commit, commit, ref)


class SourcesAndTexts(SourceAndTextCases, CheckCase):
    pass


class OtherHeaders(CheckCase):
    """Rule 12: what a header holds is searched or the object is refused."""

    SIGNATURE = ("gpgsig -----BEGIN PGP SIGNATURE-----\n Comment: %s\n \n invented\n"
                 " -----END PGP SIGNATURE-----") % NAME

    def check_commit(self, header):
        sha = self.raw_commit(extra=[header])
        self.assertIn(sha[:7], self.refused_any(stdin=self.line(sha)).text)

    def test_a_listed_word_in_a_commit_signature_is_refused(self):
        self.check_commit(self.SIGNATURE)

    def test_a_listed_word_in_an_unknown_commit_header_is_refused(self):
        self.check_commit("x-invented " + NAME)

    def test_a_listed_word_in_an_unknown_tag_header_is_refused(self):
        commit = self.add()
        tag = self.raw("tag", self.tag_bytes(commit, extra=["x-invented " + NAME]))
        done = self.refused_any(stdin=self.line(tag, "refs/tags/v9"))
        self.assertIn(commit[:7], done.text)

    def test_a_listed_word_in_an_unknown_header_of_a_merged_tag_is_refused(self):
        head = self.git(self.repo, "rev-parse", "HEAD")
        tag = ["object " + head, "type commit", "tag v-side", "tagger " + self.who(),
               "x-invented " + NAME, "", "Side"]
        sha = self.raw_commit(extra=["mergetag " + "\n ".join(tag)])
        self.assertIn(sha[:7], self.refused_any(stdin=self.line(sha)).text)


class TwoAddresses(CheckCase):
    """Rule 13: git shows the first address, so a second one must not decide."""

    def doubled(self):
        return "%s <%s> <%s> %s" % (STRANGER_NAME, STRANGER, AGREED, DATE)

    def test_a_hand_written_object_with_one_address_is_admitted(self):
        sha = self.raw_commit()
        self.admitted(stdin=self.line(sha))

    def test_two_addresses_on_an_author_or_committer_line_are_refused(self):
        for role in ("author", "committer"):
            with self.subTest(role=role):
                sha = self.raw_commit(**{role: self.doubled()})
                self.assertIn(sha[:7], self.refused("identity", stdin=self.line(sha)).text)

    def test_two_addresses_on_a_tagger_line_are_refused(self):
        commit = self.add()
        tag = self.raw("tag", self.tag_bytes(commit, tagger=self.doubled()))
        done = self.refused("identity", stdin=self.line(tag, "refs/tags/v9"))
        self.assertIn(commit[:7], done.text)


class RealScanner(CheckCase):
    """Cases first written for the scanner's own files."""


    def test_a_clean_push_is_admitted(self):
        self.add()
        self.admitted()

    def test_each_invented_word_in_an_added_line_is_found(self):
        for word in (NAME, TEAM, LOCAL_ID, AUTHOR_ID):
            with self.subTest(word=word):
                self.git(self.repo, "reset", "-q", "--hard", self.base)
                self.add({"a.txt": "about %s\n" % word})
                self.refused("finding")

    def test_a_team_extract_with_only_a_short_name_refuses(self):
        self.sources["team extract"].write_text("referential_teams:\n- name: Vxq\n")
        self.add({"a.txt": "about Vxq\n"})
        self.refused_any(("finding", "team extract"))

    def test_a_team_extract_whose_only_name_is_declared_generic_refuses(self):
        self.generic_path.write_text(TEAM + "\n")
        self.add({"a.txt": "about %s\n" % TEAM})
        self.refused_any(("finding", "team extract"))

    # -- an invented secret and an invented name, on any ref ------------

    SECRET = SECRET

    def side_commit(self, content="plain\n"):
        self.git(self.repo, "checkout", "-q", "-f", "main")
        self.git(self.repo, "reset", "-q", "--hard", self.base)
        self.git(self.repo, "branch", "-q", "-D", "feat/side", check=False)
        self.git(self.repo, "tag", "-d", "v9", check=False)
        self.git(self.repo, "checkout", "-q", "-b", "feat/side")
        return self.add({"a.txt": content})

    def check_real_refusal(self, stdin, finding):
        """finding is the scanner's own line: a crash of the scanner would not give it."""
        done = self.refused("finding", stdin=stdin)
        self.assertIn(finding, done.stderr)
        self.assertNotIn(self.SECRET, done.text)

    def test_clean_pushes_of_another_branch_and_of_tags_are_admitted(self):
        sha = self.side_commit()
        tag = self.tag("v9", "Version 9")
        for case, stdin in (
                ("branch", self.line(sha, "refs/heads/feat/side")),
                ("annotated tag", self.line(tag, "refs/tags/v9")),
                ("lightweight tag", self.line(sha, "refs/tags/v9"))):
            with self.subTest(case=case):
                self.admitted(stdin=stdin)

    def test_a_secret_on_a_branch_push_is_refused(self):
        sha = self.side_commit("token %s\n" % self.SECRET)
        self.check_real_refusal(self.line(sha, "refs/heads/feat/side"), "secret in a.txt, line 1")

    def test_a_secret_on_an_annotated_tag_push_is_refused(self):
        self.side_commit("token %s\n" % self.SECRET)
        tag = self.tag("v9", "Version 9")
        self.check_real_refusal(self.line(tag, "refs/tags/v9"), "secret in a.txt, line 1")

    def test_a_secret_on_a_lightweight_tag_push_is_refused(self):
        sha = self.side_commit("token %s\n" % self.SECRET)
        self.check_real_refusal(self.line(sha, "refs/tags/v9"), "secret in a.txt, line 1")

    def test_a_secret_in_a_commit_message_on_a_branch_push_is_refused(self):
        self.side_commit()
        sha = self.add(message="token %s" % self.SECRET)
        self.check_real_refusal(self.line(sha, "refs/heads/feat/side"), "secret in message")

    def test_a_secret_in_a_tag_message_is_refused(self):
        self.side_commit()
        tag = self.tag("v9", "token %s" % self.SECRET)
        self.check_real_refusal(self.line(tag, "refs/tags/v9"), "secret in message")

    def test_a_listed_name_on_a_branch_other_than_main_is_refused(self):
        sha = self.side_commit("about %s\n" % NAME)
        self.check_real_refusal(self.line(sha, "refs/heads/feat/side"), "name in a.txt, line 1")

    def test_a_listed_name_in_the_name_of_a_branch_is_refused(self):
        sha = self.side_commit()
        self.check_real_refusal(
            self.line(sha, "refs/heads/feat/" + NAME.lower()), "name in branch")

    def test_a_listed_name_on_a_tag_push_is_refused(self):
        sha = self.side_commit("about %s\n" % NAME)
        tag = self.tag("v9", "Version 9")
        for case, target in (("annotated", tag), ("lightweight", sha)):
            with self.subTest(case=case):
                self.check_real_refusal(self.line(target, "refs/tags/v9"), "name in a.txt, line 1")

    def test_a_listed_name_in_a_tag_message_is_refused(self):
        self.side_commit()
        tag = self.tag("v9", "for %s" % NAME)
        self.check_real_refusal(self.line(tag, "refs/tags/v9"), "name in message")

    def test_a_listed_name_in_the_name_of_a_tag_is_refused(self):
        sha = self.side_commit()
        self.check_real_refusal(self.line(sha, "refs/tags/" + NAME.lower()), "name in branch")

    def test_the_account_name_is_admitted_as_an_identity_and_refused_in_content(self):
        account = getpass.getuser()
        self.allow(account)
        self.add(env={"GIT_AUTHOR_NAME": account})
        self.admitted()
        self.add({"a.txt": "by %s\n" % account})
        self.assertEqual(self.run_check().returncode, 1)


if __name__ == "__main__":
    unittest.main()
