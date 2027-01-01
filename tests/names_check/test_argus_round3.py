"""Argus round 3 on the present check, carried: refusals for N11 to N13. Invented names only,
throwaway repositories.
"""

import json
import os
import unittest

import test_argus_round2 as two
import test_check_names as cn

TWO_PART_TEAM = "Grumlo-Nord Quibbles"   # team extract, with a hyphen of its own
HYPHEN_NAME = "Grumlo-Nord"              # names list


class N11JoinedNames(two.Real):
    def setUp(self):
        super().setUp()
        self.sources["team extract"].write_text(
            "referential_teams:\n- name: %s\n- name: %s\n" % (cn.TEAM, TWO_PART_TEAM))

    def refuse(self, hidden, **kwargs):
        done = self.refused("finding", **kwargs)
        self.assertNotIn(hidden.lower(), done.text.lower())

    def link(self, name, target):
        os.symlink(target, self.repo / name)
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "change")
        return self.git(self.repo, "rev-parse", "HEAD")

    def test_a_clean_path_link_and_branch_with_hyphens_are_admitted(self):
        self.add({"docs/release-notes_v2.md": "plain\n"})
        sha = self.link("latest-notes", "docs/release-notes_v2.md")
        self.admitted(stdin=self.line(sha, "refs/heads/feat/release-notes_v2"))

    def test_a_team_with_its_own_hyphen_written_as_a_slug_in_a_branch_is_refused(self):
        sha = self.add()
        self.refuse("grumlo-nord-quibbles",
                    stdin=self.line(sha, "refs/heads/feat/grumlo-nord-quibbles"))

    def test_a_team_with_its_own_hyphen_written_as_a_slug_in_a_file_path_is_refused(self):
        self.add({"docs/grumlo-nord-quibbles.md": "plain\n"})
        self.refuse("grumlo-nord-quibbles")

    def test_a_team_with_its_own_hyphen_written_as_a_slug_in_a_tag_name_is_refused(self):
        commit = self.add()
        data = self.tag_bytes(commit).replace(b"tag v9", b"tag grumlo-nord-quibbles")
        tag = self.raw("tag", data)
        self.refuse("grumlo-nord-quibbles", stdin=self.line(tag, "refs/tags/v9"))

    def test_a_listed_hyphen_name_written_with_an_underscore_is_refused(self):
        self.sources["names list"].write_text("%s\n%s\n" % (cn.NAME, HYPHEN_NAME))
        self.add({"docs/grumlo_nord.md": "plain\n"})
        self.refuse("grumlo_nord")

    def test_a_team_slug_in_the_target_of_a_symbolic_link_is_refused(self):
        self.link("latest", "../grumlo-quibbles/x")
        self.refuse("grumlo-quibbles")


class N12SubmoduleName(two.Real):
    def add_submodule(self):
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.git(self.repo, "update-index", "--add", "--cacheinfo",
                 "160000,%s,%s" % (head, cn.NAME))
        self.git(self.repo, "commit", "-q", "-m", "change")
        return self.git(self.repo, "rev-parse", "HEAD")

    def test_a_submodule_with_a_listed_name_is_refused(self):
        self.check_refused_commit(self.add_submodule())

    def test_an_account_setting_that_ignores_submodules_does_not_hide_the_name(self):
        sha = self.add_submodule()
        # the account's file of the throwaway HOME, written as the sandbox writes it
        account = self.root / "home" / ".gitconfig"
        account.write_text(account.read_text() + "[diff]\n\tignoreSubmodules = all\n")
        self.check_refused_commit(sha)


class N13OldLfsPointers(two.Real):
    OID = "oid sha256:%s\nsize 12\n" % ("0123456789abcdef" * 4)

    def test_a_pointer_with_the_git_media_address_is_refused(self):
        self.check_refused_commit(self.add(
            {"data.bin": "version http://git-media.io/v/2\n" + self.OID}))

    def test_a_pointer_after_blank_lines_is_refused(self):
        self.check_refused_commit(self.add(
            {"data.bin": "\n\nversion https://git-lfs.github.com/spec/v1\n" + self.OID}))


if __name__ == "__main__":
    unittest.main()
