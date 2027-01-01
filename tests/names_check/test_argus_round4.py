"""Argus round 4 on the present check, carried: refusals for N17 and N18. Invented names only,
throwaway repositories.
"""

import json
import unittest

import test_argus_round2 as two
import test_check_names as cn


class N17HiddenSubmodule(two.Real):
    def add_real_submodule(self, path, ignore="all"):
        """git submodule add, then ignore in .gitmodules; returns the submodule's commit."""
        source = self.new_repo("sub-source")
        self.git(self.repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q",
                 str(source), path)
        if ignore:
            self.git(self.repo, "config", "-f", ".gitmodules",
                     "submodule.%s.ignore" % path, ignore)
        self.git(self.repo, "add", ".gitmodules")
        return self.git(source, "rev-parse", "HEAD")

    def side_branch_with_only_the_entry(self, path):
        """.gitmodules (ignore=all) stays on the checked-out branch wip; the pushed branch
        side, made from the base, adds the submodule entry alone."""
        self.git(self.repo, "checkout", "-q", "-b", "wip")
        head = self.add_real_submodule(path)
        self.git(self.repo, "commit", "-q", "-m", "wip")
        self.git(self.repo, "checkout", "-q", "-b", "side", self.base)
        self.git(self.repo, "update-index", "--add", "--cacheinfo",
                 "160000,%s,%s" % (head, path))
        self.git(self.repo, "commit", "-q", "-m", "change")
        sha = self.git(self.repo, "rev-parse", "HEAD")
        self.git(self.repo, "checkout", "-q", "-f", "wip")
        return sha

    def test_ignore_all_on_the_checked_out_branch_does_not_hide_a_listed_name(self):
        sha = self.side_branch_with_only_the_entry(cn.NAME)
        self.check_refused_commit(sha, "refs/heads/side")

    def entry_only_commit(self, path, ignore):
        """.gitmodules is already in the base; the pushed commit adds the submodule entry alone."""
        head = self.add_real_submodule(path, ignore=ignore)
        self.git(self.repo, "rm", "-q", "--cached", path)
        self.git(self.repo, "commit", "-q", "-m", "modules")
        base = self.git(self.repo, "rev-parse", "HEAD")
        self.settings(base=base)
        self.git(self.repo, "update-index", "--add", "--cacheinfo", "160000,%s,%s" % (head, path))
        self.git(self.repo, "commit", "-q", "-m", "change")
        sha = self.git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(self.git(self.repo, "diff-tree", "--no-commit-id", "--name-only", "-r",
                                  "--ignore-submodules=none", sha), path,
                         "fixture: the commit must hold the entry alone")
        return sha

    def test_ignore_all_in_the_pushed_commit_does_not_hide_a_listed_name(self):
        self.check_refused_commit(self.entry_only_commit(cn.NAME, "all"))

    def test_an_account_setting_for_one_submodule_does_not_hide_a_listed_name(self):
        sha = self.entry_only_commit(cn.NAME, None)
        account = self.root / "home" / ".gitconfig"
        account.write_text(account.read_text()
                           + '[submodule "%s"]\n\tignore = all\n' % cn.NAME)
        self.check_refused_commit(sha)

    def test_a_submodule_with_a_clean_name_is_refused_too(self):
        self.add_real_submodule("vendor/plain", ignore=None)
        self.git(self.repo, "commit", "-q", "-m", "change")
        self.check_refused_commit(self.git(self.repo, "rev-parse", "HEAD"))


class N18JoinedIdentifiers(two.Real):
    SPACED_ID = "qx spaced ident"

    def refuse(self, hidden, **kwargs):
        done = self.refused("finding", **kwargs)
        self.assertNotIn(hidden.lower(), done.text.lower())

    def test_an_identifier_written_with_underscores_in_a_file_path_is_refused(self):
        self.add({"docs/xq_local_ident.md": "plain\n"})
        self.refuse("xq_local_ident")

    def test_the_case_author_written_with_underscores_in_a_branch_is_refused(self):
        sha = self.add()
        self.refuse("case_author_vvox",
                    stdin=self.line(sha, "refs/heads/feat/case_author_vvox"))

    def test_an_identifier_written_with_spaces_is_found_as_a_slug(self):
        self.sources["identifiers file"].write_text(
            "%s\n%s\n" % (cn.LOCAL_ID, self.SPACED_ID))
        self.add({"docs/qx-spaced-ident.md": "plain\n"})
        self.refuse("qx-spaced-ident")

    def test_a_clean_path_and_branch_with_hyphens_are_admitted(self):
        sha = self.add({"docs/local-notes_on-authors.md": "plain\n"})
        self.admitted(stdin=self.line(sha, "refs/heads/feat/case_study-notes"))


if __name__ == "__main__":
    unittest.main()
