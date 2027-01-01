"""Around a push, carried from the tests of the former pre-push hook: the command "push" as Git's
hook calls it, with the address, the forbidden history and the other hooks as settings."""

import json
import subprocess
import sys
import unittest

from nc_case import (GIT, MARK, PRIVATE_URL, PRIVATE_URLS, PUBLIC_SLUG, PUBLIC_URL, PRIVATE_SLUG,
                     WORDS_BRANCH, ZERO, CheckCase, executable)


class HookCase(CheckCase):
    def setUp(self):
        super().setUp()
        self.words_commit = self.words_branch(self.repo)
        self.head = self.base
        self.check_log = self.root / "logs" / "checks.log"
        self.names = self.check("names-check", 0)
        self.secrets = self.check("secrets-check", 0)

    def check(self, name, code):
        return executable(self.root / "bin" / name,
                          "import sys\nopen(%r, 'a').write(sys.argv[0] + '\\n')\n"
                          "sys.exit(%d)\n" % (str(self.check_log), code))

    def install(self, checks=None, conf=True):
        checks = [[str(self.names)], [str(self.secrets)]] if checks is None else checks
        self.settings(other_hooks=[argv[0] for argv in checks],
                      forbidden_history={"branch": WORDS_BRANCH, "commit": self.words_commit})
        if not conf:
            self.settings_path.unlink()

    def push_lines(self, lines, url=PRIVATE_URL):
        return self.tool_run(["push", "origin", url], stdin=lines, env={"GIT_DIR": ".git"})

    def hook(self, url=PRIVATE_URL, local="refs/heads/main", sha=None,
             remote="refs/heads/main"):
        return self.push_lines("%s %s %s %s\n" % (local, sha or self.head, remote, ZERO),
                               url)

    def checks_run(self):
        if not self.check_log.exists():
            return []
        return self.check_log.read_text().split()


class Addresses(HookCase):
    def test_every_form_of_the_private_address_is_admitted(self):
        self.install()
        for url in PRIVATE_URLS:
            with self.subTest(url=url):
                done = self.hook(url=url)
                self.assertEqual(done.returncode, 0, done.stderr)

    def test_any_other_address_is_refused_and_named(self):
        self.install()
        for url in ("https://github.com/%s" % PUBLIC_SLUG,
                    "https://github.com/%s.git" % PUBLIC_SLUG,
                    "git@github.com:%s" % PUBLIC_SLUG,
                    PUBLIC_URL,
                    "ssh://git@github.com/%s.git" % PUBLIC_SLUG,
                    "git@github.com:%s-copy.git" % PRIVATE_SLUG,
                    "git@github.com:someone/tool-dev.git",
                    "git@example.invalid:%s.git" % PRIVATE_SLUG,
                    "https://example.invalid/github.com/%s" % PRIVATE_SLUG,
                    "/tmp/%s" % PRIVATE_SLUG):
            with self.subTest(url=url):
                done = self.hook(url=url)
                self.assertEqual(done.returncode, 1)
                self.assertIn(url, done.stderr)

    def test_a_wrong_address_is_refused_after_the_other_hooks_ran(self):
        self.install()
        done = self.hook(url=PUBLIC_URL)
        self.assertEqual(done.returncode, 1)
        self.assertEqual(self.checks_run(), [str(self.names), str(self.secrets)])

    def test_git_itself_is_stopped_and_the_destination_receives_nothing(self):
        self.install()
        self.arm()
        hooks = self.repo / ".git" / "hooks"
        hooks.mkdir(exist_ok=True)
        (hooks / "pre-push").write_text('#!/bin/sh\nexec "%s" -B "%s" push "$@"\n'
                                        % (sys.executable, self.tool / "check_names.py"))
        (hooks / "pre-push").chmod(0o755)
        bare = self.bare("elsewhere.git")
        done = subprocess.run([GIT, "-C", str(self.repo), "push", str(bare), "main"],
                              capture_output=True, text=True, env=self.env, timeout=60)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn(MARK + "address: ", done.stderr)
        self.assertEqual(self.refs(bare), [])


class Checks(HookCase):
    def test_names_and_secrets_checks_both_run_by_full_path(self):
        self.install()
        done = self.hook()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.checks_run(), [str(self.names), str(self.secrets)])

    def test_a_check_gets_its_arguments_the_ref_lines_and_the_top_of_the_repo(self):
        seen = self.root / "logs" / "seen.json"
        spy = executable(self.root / "bin" / "spy-check",
                         "import json, os, sys\n"
                         "json.dump([sys.argv[1:], sys.stdin.read(), os.getcwd()],\n"
                         "          open(%r, 'w'))\n" % str(seen))
        self.install(checks=[[str(spy)], [str(self.names)]])
        done = self.hook()
        self.assertEqual(done.returncode, 0, done.stderr)
        arguments, stdin, folder = json.loads(seen.read_text())
        self.assertEqual(arguments, ["origin", PRIVATE_URL])
        self.assertEqual(stdin, "refs/heads/main %s refs/heads/main %s\n" % (self.head, ZERO))
        self.assertEqual(folder, str(self.repo))

    def test_a_failing_check_refuses_the_push(self):
        self.secrets = self.check("secrets-check", 7)
        self.install()
        done = self.hook()
        self.assertEqual(done.returncode, 1)
        self.assertNotIn("check impossible", done.stderr)

    def test_a_missing_tool_refuses_the_push(self):
        self.install()
        self.secrets.unlink()
        done = self.hook()
        self.assertEqual(done.returncode, 1)
        self.assertIn("secrets-check", done.stderr)

    def test_a_check_given_without_a_full_path_refuses_the_push(self):
        self.install(checks=[["names-check"]])
        done = self.hook()
        self.assertEqual(done.returncode, 1)
        self.assertNotIn("check impossible", done.stderr)
        self.assertEqual(self.checks_run(), [])

    def test_no_check_at_all_refuses_the_push(self):
        self.install(checks=[])
        done = self.hook()
        self.assertEqual(done.returncode, 1)
        self.assertNotIn("check impossible", done.stderr)

    def test_missing_settings_refuse_the_push(self):
        self.install(conf=False)
        done = self.hook()
        self.assertEqual(done.returncode, 1)
        self.assertNotIn("check impossible", done.stderr)


class WordList(HookCase):
    def assert_refused(self, **push):
        done = self.hook(**push)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("release-words", done.stderr)
        self.assertIn(MARK + "forbidden history: ", done.stderr)

    def test_the_word_branch_is_refused(self):
        self.install()
        name = "refs/heads/" + WORDS_BRANCH
        self.assert_refused(local=name, sha=self.words_commit, remote=name)

    def test_the_word_commit_is_refused_under_another_name(self):
        self.install()
        self.assert_refused(local=self.words_commit, sha=self.words_commit,
                            remote="refs/heads/innocent")

    def test_a_tag_on_the_word_commit_is_refused(self):
        self.install()
        self.git(self.repo, "tag", "-a", "-m", "x", "v9", self.words_commit)
        self.assert_refused(local="refs/tags/v9", remote="refs/tags/v9",
                            sha=self.git(self.repo, "rev-parse", "v9"))

    def test_a_main_that_merged_the_word_branch_is_refused(self):
        self.install()
        self.git(self.repo, "merge", "-q", "--allow-unrelated-histories", "--no-edit",
                 WORDS_BRANCH)
        self.assert_refused(sha=self.git(self.repo, "rev-parse", "HEAD"))

    def test_the_branch_name_is_refused_as_a_destination(self):
        self.install()
        self.assert_refused(remote="refs/heads/" + WORDS_BRANCH)

    def test_one_forbidden_ref_among_several_refuses_the_whole_push(self):
        self.install()
        done = self.push_lines(
            "refs/heads/main %s refs/heads/main %s\n"
            "refs/heads/x %s refs/heads/x %s\n"
            % (self.head, ZERO, self.words_commit, ZERO))
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertNotIn("check impossible", done.stderr)


class WordBranchGoneOrMoved(HookCase):
    """The settings hold the fixed word commit: the check does not depend on the branch."""

    def merge_the_words_into_main(self):
        self.git(self.repo, "merge", "-q", "--allow-unrelated-histories", "--no-edit",
                 WORDS_BRANCH)
        return self.git(self.repo, "rev-parse", "HEAD")

    def assert_refused(self, **push):
        done = self.hook(**push)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("release-words", done.stderr)
        self.assertIn(MARK + "forbidden history: ", done.stderr)

    def test_word_history_is_refused_when_the_branch_is_gone(self):
        self.install()
        merged = self.merge_the_words_into_main()
        self.git(self.repo, "branch", "-q", "-D", WORDS_BRANCH)
        self.assert_refused(sha=merged)
        self.assert_refused(local=self.words_commit, sha=self.words_commit,
                            remote="refs/heads/innocent")

    def test_word_history_is_refused_when_the_branch_is_created_again(self):
        self.install()
        merged = self.merge_the_words_into_main()
        self.git(self.repo, "branch", "-q", "-D", WORDS_BRANCH)
        self.words_branch(self.repo, words=["other"])
        self.assert_refused(sha=merged)

    def commit_on_the_words(self, files):
        self.git(self.repo, "checkout", "-q", WORDS_BRANCH)
        self.commit(self.repo, files, "more words")
        self.git(self.repo, "checkout", "-q", "main")

    def test_a_copy_of_a_file_the_word_branch_gained_after_laying_is_refused(self):
        self.install()
        self.commit_on_the_words({"later-words.txt": "blorptang\n"})
        self.assert_refused(sha=self.add({"copy.md": "blorptang\n"}))

    def test_a_word_branch_created_again_then_merged_is_refused(self):
        self.install()
        self.git(self.repo, "branch", "-q", "-D", WORDS_BRANCH)
        self.words_branch(self.repo, words=["vintrop"])
        self.assert_refused(sha=self.merge_the_words_into_main())

    def test_a_word_branch_that_cannot_be_read_refuses_the_push(self):
        self.install()
        ref = self.repo / ".git" / "refs" / "heads" / WORDS_BRANCH
        for case, content in (("missing commit", "1" * 40 + "\n"), ("not a commit name", "vintrop\n")):
            with self.subTest(case=case):
                ref.write_text(content)
                self.assert_refused()

    def test_a_clean_push_is_admitted_once_the_word_branch_is_gone(self):
        self.install()
        self.git(self.repo, "branch", "-q", "-D", WORDS_BRANCH)
        done = self.hook()
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_settings_without_the_word_commit_refuse_the_push(self):
        self.install()
        data = json.loads(self.settings_path.read_text())
        del data["forbidden_history"]["commit"]
        self.settings_path.write_text(json.dumps(data))
        done = self.hook()
        self.assertEqual(done.returncode, 1)
        self.assertNotIn("check impossible", done.stderr)


if __name__ == "__main__":
    unittest.main()
