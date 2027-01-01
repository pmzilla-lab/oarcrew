"""Laying the check, putting the former hook back, and what surrounds a push once laid."""

import json
import os
import sys
import unittest

from nc_case import (MARK, NAME, PRIVATE_URL, WORDS_BRANCH, WORDS_FILE, CheckCase, executable)

FORMER = "#!/bin/sh\nexit 0\n"


class LayCase(CheckCase):
    def setUp(self):
        super().setUp()
        self.hooks = self.repo / ".git" / "hooks"
        self.hooks.mkdir(exist_ok=True)
        self.hook = self.hooks / "pre-push"
        self.former = self.root / "former-hook"

    def former_file(self):
        self.hook.write_text(FORMER)
        self.hook.chmod(0o755)

    def former_link(self):
        self.former.write_text(FORMER)
        self.former.chmod(0o755)
        self.hook.symlink_to(self.former)

    def laid(self, **kwargs):
        done, folder = self.lay(**kwargs)
        self.assertEqual(done.returncode, 0, done.text)
        return folder

    def restore(self, folder, code):
        source, _ = self.tool_repo()
        done = self.author(["restore", str(folder)], arm=False,
                           command=[sys.executable, "-B", str(source / "tools" / "check_names.py")])
        self.assertEqual(done.returncode, code, done.text)
        return done


class Laying(LayCase):
    def test_the_laid_tool_is_the_one_of_the_commit_and_the_former_hook_is_kept(self):
        self.former_file()
        folder = self.laid()
        source, _ = self.tool_repo()
        self.assertEqual((folder / "check_names.py").read_bytes(),
                         (source / "tools" / "check_names.py").read_bytes())
        self.assertFalse(self.hook.is_symlink())
        self.assertIn(FORMER.encode(), [p.read_bytes() for p in folder.iterdir() if p.is_file()])
        self.add({"a.txt": NAME + "\n"})
        done = self.hook_push()
        self.assertEqual(done.returncode, 1, done.text)
        self.assertIn(MARK + "finding", done.stderr)

    def test_the_commit_decides_not_the_working_tree(self):
        source, commit = self.tool_repo()
        committed = (source / "tools" / "check_names.py").read_bytes()
        (source / "tools" / "check_names.py").write_bytes(committed + b"\n# later\n")
        folder = self.laid(commit=commit)
        self.assertEqual((folder / "check_names.py").read_bytes(), committed)

    def laying_works(self):
        """The control: with its cause removed, the same laying is accepted."""
        self.settings()
        self.laid(folder=self.root / "laid-control")

    def refused_laying(self, **kwargs):
        done, folder = self.lay(**kwargs)
        self.assertEqual(done.returncode, 2, done.text)
        self.assertEqual(self.hook.read_text(), FORMER)
        return folder

    def test_refused_when_the_folder_exists(self):
        self.former_file()
        (self.root / "laid").mkdir()
        folder = self.refused_laying()
        self.assertEqual(list(folder.iterdir()), [])
        self.laying_works()

    def test_refused_for_a_shortened_commit(self):
        self.former_file()
        _, commit = self.tool_repo()
        self.assertFalse(self.refused_laying(commit=commit[:12]).exists())
        self.laying_works()

    def test_refused_for_an_incomplete_settings_file(self):
        self.former_file()
        self.settings(drop=("labels",))
        self.assertFalse(self.refused_laying().exists())
        self.laying_works()

    def test_refused_when_core_hooks_path_is_set_in_the_repository(self):
        self.former_file()
        self.git(self.repo, "config", "core.hooksPath", str(self.root / "bin"))
        self.assertFalse(self.refused_laying().exists())
        self.git(self.repo, "config", "--unset", "core.hooksPath")
        self.laying_works()

    def test_refused_when_core_hooks_path_is_set_for_the_account(self):
        self.former_file()
        with open(self.env["GIT_CONFIG_GLOBAL"], "a") as handle:
            handle.write("[core]\n\thooksPath = %s\n" % (self.root / "bin"))
        self.assertFalse(self.refused_laying().exists())
        self.git(self.repo, "config", "--global", "--unset", "core.hooksPath")
        self.laying_works()

    def test_refused_when_the_hooks_folder_is_a_link_and_nothing_is_written_behind_it(self):
        elsewhere = self.root / "elsewhere-hooks"
        for child in self.hooks.iterdir():
            child.unlink()
        self.hooks.rmdir()
        elsewhere.mkdir()
        self.hooks.symlink_to(elsewhere)
        done, folder = self.lay()
        self.assertEqual(done.returncode, 2, done.text)
        self.assertEqual(list(elsewhere.iterdir()), [])
        self.assertFalse(folder.exists())
        self.hooks.unlink()
        self.hooks.mkdir()
        self.laying_works()

    def test_laying_again_keeps_a_valid_state_file_as_it_is(self):
        self.laid()
        before = self.state_path.read_bytes()
        self.settings(labels="none")
        self.laid(folder=self.root / "laid-again")
        self.assertEqual(self.state_path.read_bytes(), before)


class TheProjectHookIsNotOurs(LayCase):
    """An other_hooks entry that is the repository's own pre-push would call itself once laid."""

    def refused_as_own_hook(self, entry, folder=None):
        self.settings(other_hooks=[str(entry)])
        done, folder = self.lay(folder=folder)
        self.assertEqual(done.returncode, 2, done.text)
        self.assertIn(MARK, done.stderr)
        self.assertIn("other_hooks", done.stderr)
        self.assertFalse(folder.exists())

    def test_refused_when_it_is_the_hook_that_is_there(self):
        self.former_file()
        self.refused_as_own_hook(self.hook)
        self.assertEqual(self.hook.read_text(), FORMER)

    def test_refused_when_no_hook_is_there_yet(self):
        self.refused_as_own_hook(self.hook)
        self.assertFalse(self.hook.exists())

    def test_refused_when_written_another_way(self):
        alias = self.root / "repo-alias"
        alias.symlink_to(self.repo)
        link = self.root / "hook-link"
        link.symlink_to(self.hook)
        for case, entry in (("dots", self.hooks / ".." / "hooks" / "pre-push"),
                            ("linked folder", alias / ".git" / "hooks" / "pre-push"),
                            ("link to it", link)):
            with self.subTest(case=case):
                self.former_file()
                self.refused_as_own_hook(entry, self.root / ("laid " + case))
                self.assertEqual(self.hook.read_text(), FORMER)

    def test_the_file_a_linked_hook_points_to_is_accepted(self):
        self.former_link()
        self.settings(other_hooks=[str(self.former)])
        self.laid()


class FirstBase(LayCase):
    def test_base_is_written_with_no_count_and_pushes_refuse_until_count(self):
        self.former_file()
        self.add()
        third = self.add()
        self.state_path.unlink()
        done, _ = self.lay(base=third)
        self.assertEqual(done.returncode, 0, done.text)
        self.assertIn("check-names: first base: %s, commits set aside: 3" % third[:12], done.text)
        self.assertEqual(self.state()["base"], third)
        self.assertFalse(self.state().get("counts"))
        self.add()
        push = self.hook_push()
        self.assertEqual(push.returncode, 1, push.text)
        self.assertIn(MARK, push.stderr)
        self.assertRegex(push.stderr, r"\bcount\b")

    def test_refused_and_nothing_written(self):
        self.former_file()
        valid = self.state_path.read_bytes()
        cut = valid[:len(valid) // 2]
        not_held = self.tool_repo()[1]
        for case, state, base in (("no state, no base", None, None),
                                  ("no state, shortened", None, self.base[:12]),
                                  ("no state, commit not held", None, not_held),
                                  ("valid state, base", valid, self.base),
                                  ("cut state, no base", cut, None),
                                  ("cut state, base", cut, self.base)):
            with self.subTest(case=case):
                if state is None:
                    self.state_path.unlink(missing_ok=True)
                else:
                    self.state_path.write_bytes(state)
                done, folder = self.lay(base=base)
                self.assertEqual(done.returncode, 2, done.text)
                self.assertFalse(folder.exists())
                self.assertEqual(self.hook.read_text(), FORMER)
                if state is None:
                    self.assertFalse(self.state_path.exists())
                else:
                    self.assertEqual(self.state_path.read_bytes(), state)
        self.state_path.unlink()
        self.assertEqual(self.lay(base=self.base)[0].returncode, 0)   # the control


class WayBack(LayCase):
    def test_puts_the_former_file_back_byte_for_byte(self):
        self.former_file()
        folder = self.laid()
        self.restore(folder, 0)
        self.assertEqual(self.hook.read_bytes(), FORMER.encode())
        self.assertFalse(self.hook.is_symlink())

    def test_puts_the_former_link_back(self):
        self.former_link()
        folder = self.laid()
        self.assertFalse(self.hook.is_symlink())
        self.assertEqual(self.former.read_text(), FORMER)
        self.restore(folder, 0)
        self.assertTrue(self.hook.is_symlink())
        self.assertEqual(os.readlink(self.hook), str(self.former))

    def test_works_when_the_laid_settings_were_altered(self):
        self.former_file()
        folder = self.laid()
        (folder / "names-check.json").write_text("altered")
        self.restore(folder, 0)
        self.assertEqual(self.hook.read_text(), FORMER)

    def test_refused_when_the_kept_hook_was_altered(self):
        self.former_file()
        folder = self.laid()
        kept, = [p for p in folder.iterdir() if p.is_file() and p.read_bytes() == FORMER.encode()]
        kept.write_text(FORMER + "# altered\n")
        laid = self.hook.read_bytes()
        self.restore(folder, 2)
        self.assertEqual(self.hook.read_bytes(), laid)

    def test_refused_when_the_hooks_folder_became_a_link(self):
        self.former_file()
        folder = self.laid()
        elsewhere = self.root / "elsewhere-hooks"
        self.hooks.rename(elsewhere)
        self.hooks.symlink_to(elsewhere)
        laid = self.hook.read_bytes()
        self.restore(folder, 2)
        self.assertEqual(self.hook.read_bytes(), laid)


class AroundAPush(CheckCase):
    def test_a_refused_address_is_named_with_its_mark(self):
        self.add()
        done = self.run_check(url="git@example.invalid:other.git")
        self.assertEqual(done.returncode, 1, done.text)
        self.assertIn(MARK + "address: git@example.invalid:other.git", done.stderr)

    def test_a_password_in_the_address_is_never_printed(self):
        self.add()
        hidden = "kv7Q" + "p2xw"
        done = self.run_check(url="https://agreed:" + hidden + "@example.invalid/other.git")
        self.assertEqual(done.returncode, 1, done.text)
        self.assertIn("https://...@example.invalid/other.git", done.stderr)
        self.assertNotIn(hidden, done.text)

    def test_a_token_as_user_of_an_https_address_is_never_printed(self):
        hidden = "kv7Q" + "p2xw"
        done = self.run_check(url="https://" + hidden + "@example.invalid/other.git")
        self.assertEqual(done.returncode, 1, done.text)
        self.assertIn("https://...@example.invalid/other.git", done.stderr)
        self.assertNotIn(hidden, done.text)

    def forbid(self):
        commit = self.words_branch(self.repo, words=["invented"])
        self.settings(forbidden_history={"branch": WORDS_BRANCH, "commit": commit})
        self.git(self.repo, "branch", "-q", "-D", WORDS_BRANCH)
        return commit

    def test_forbidden_history_names_the_declared_branch_even_once_it_is_gone(self):
        commit = self.forbid()
        done = self.run_check(stdin=self.line(commit, "refs/heads/innocent"))
        self.assertEqual(done.returncode, 1, done.text)
        self.assertIn(MARK + "forbidden history: " + WORDS_BRANCH, done.stderr)

    def test_an_exact_file_of_the_forbidden_branch_is_refused(self):
        commit = self.forbid()
        self.add({"copy.md": self.git(self.repo, "show", "%s:%s" % (commit, WORDS_FILE)) + "\n"})
        done = self.run_check()
        self.assertEqual(done.returncode, 1, done.text)
        self.assertIn(MARK + "forbidden history: " + WORDS_BRANCH, done.stderr)

    def recording_hook(self):
        self.seen = self.root / "logs" / "seen.json"
        return executable(self.root / "bin" / "recorder",
                          "import json, os, sys\n"
                          "json.dump([sys.argv[1:], sys.stdin.read(), os.environ.get('ZORBLAT_MARK')],\n"
                          "          open(%r, 'w'))\n" % str(self.seen))

    def test_the_other_hook_runs_first_with_the_arguments_ref_lines_and_environment(self):
        self.settings(other_hooks=[str(self.recording_hook())])
        sha = self.add()
        url = "git@example.invalid:other.git"
        done = self.run_check(url=url, env={"ZORBLAT_MARK": "1"})
        self.assertTrue(self.seen.exists(), done.text)
        self.assertEqual(json.loads(self.seen.read_text()),
                         [["origin", url], self.line(sha), "1"])
        self.assertEqual(done.returncode, 1, done.text)
        self.assertIn(MARK + "address: ", done.stderr)

    def test_an_absent_or_not_executable_other_hook_refuses_a_clean_push(self):
        hook = self.recording_hook()
        self.settings(other_hooks=[str(hook)])
        self.add()
        for case, spoil in (("not executable", lambda: hook.chmod(0o644)),
                            ("absent", hook.unlink)):
            with self.subTest(case=case):
                spoil()
                done = self.run_check()
                self.assertEqual(done.returncode, 1, done.text)
                self.assertIn(MARK, done.stderr)
                self.assertNotIn("check impossible", done.text)


if __name__ == "__main__":
    unittest.main()
