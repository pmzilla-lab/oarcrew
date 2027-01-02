"""Requirement: A local bare repository for trials only (2-3-0-short-branches).

    python3.15 -I -B -m unittest discover -s tests/push_workshop -p test_project_local.py -q

Interfaces fixed here: the call is "--local-trial <commit>"; the output of a trial holds "local trial"; the refusal of the option
with an SSH remote names "--local-trial" and "SSH"; "push_install.py lay" takes "--local-trial" and refuses a local path without
it (code 95). The local bare repository is laid that way. The other remotes, which laying may refuse, are written in the settings
after laying: throwaway repositories, see test_push_workshop.
"""
import json
import unittest

from test_push_workshop import ANONYMOUS, CONTROL, REMOTE, PushCase
import push_install  # noqa: E402  (tools/ is on the path once the module above is imported)

OPTION = "--local-trial"


class LocalCase(PushCase):
    lay_options = ()

    def installer(self, *args, **kwargs):
        if args[0] != "lay":
            return super().installer(*args, **kwargs)
        done = super().installer(*args, *self.lay_options, **kwargs)
        self.command_laid = (self.installed / "push_workshop.py").exists()
        return done

    def lay_local(self, **changes):
        """Lays the command with the local bare repository as remote, as the owner does for a trial."""
        self.lay_options = (OPTION,)
        self.lay(remote_url=str(self.remote), **changes)
        self.serve(str(self.remote))

    def serve(self, url, folder=None):
        self.world["remotes"][url] = {"folder": str(folder or self.remote)}
        self.save_world()

    def point_to(self, url, folder=None):
        """Names `url` as the remote of the laid command; the fake git would serve it, so that only its form can refuse it."""
        path = self.installed / "settings.json"
        path.write_text(json.dumps(dict(json.loads(path.read_text(encoding="utf-8")), remote_url=url)), encoding="utf-8")
        push_install.write_fingerprints(self.installed, self.controls)
        self.serve(url, folder)

    def no_key_and_no_network(self):
        self.assertEqual([self.calls(name) for name in ("security", "ssh-agent", "ssh-add", "gh")], [[], [], [], []])
        self.assertEqual([c["argv"] for c in self.calls("git") if c["address"] in (ANONYMOUS, CONTROL, REMOTE)], [])

    def nothing_pushed(self, done, code):
        self.assertEqual(done.returncode, code, done.all)
        self.assertEqual(self.remote_main(), self.base)
        self.assertEqual(self.main_pushes(), [])


class Trial(LocalCase):
    def test_a_reviewed_branch_is_pushed_to_a_local_bare_repository_without_key_or_network(self):
        self.lay_local()
        done = self.run_push(OPTION, self.tip)
        self.assertEqual(done.returncode, 0, done.all)
        self.assertEqual(self.remote_main(), self.tip)
        self.assertIn("local trial", done.all.lower())
        self.no_key_and_no_network()
        pushes = [c for c in self.calls("git", "push") if "--dry-run" not in c["argv"]]
        self.assertEqual(len(pushes), 1)
        argv = pushes[0]["argv"]
        self.assertEqual(argv[argv.index("push"):],
                         ["push", "--no-follow-tags", str(self.remote), f"{self.tip}:refs/heads/main"])
        self.assertIn(f"core.hooksPath={self.installed / 'hooks'}", argv)

    def test_a_trial_without_review_with_a_red_suite_or_another_reference_pushes_nothing(self):
        cases = (("no review", "review missing or not valid"), ("red suite", "suite"), ("other reference", "other than main"))
        for label, text in cases:
            with self.subTest(case=label):
                self.doCleanups()
                self.setUp()
                if label == "no review":
                    (self.reviews / "review.md").unlink()
                if label == "other reference":
                    self.git(self.remote, "update-ref", "refs/heads/other", self.base)
                self.lay_local(**({"command": "exit 1"} if label == "red suite" else {}))
                done = self.run_push(OPTION, self.tip)
                self.nothing_pushed(done, 95)
                self.assertIn(text, done.all)


class NeverByDefault(LocalCase):
    def test_without_the_option_a_local_bare_repository_is_refused(self):
        self.lay_local()
        self.nothing_pushed(self.run_push(self.tip), 97)
        self.no_key_and_no_network()


class LayingForATrial(LocalCase):
    def test_a_local_path_is_laid_only_with_the_local_trial_option_given_to_lay(self):
        with self.subTest(option="absent"):
            self.lay(remote_url=str(self.remote), laid=95)
            self.assertFalse(self.command_laid)
        with self.subTest(option="given"):
            self.lay_options = (OPTION,)
            self.lay(remote_url=str(self.remote))
            self.assertTrue(self.command_laid)


class OtherRemotes(LocalCase):
    def others(self):
        """(label, remote_url) of each remote that is neither SSH nor the absolute path of a bare repository."""
        plain = self.tmp / "plain"
        self.git(self.tmp, "init", "--quiet", "-b", "main", str(plain))
        self.git(plain, "fetch", "--quiet", str(self.repo), self.base)
        return (("https", "https://fake/private.git"), ("git", "git://fake/private.git"), ("file", f"file://{self.remote}"),
                ("relative", "../remote.git"), ("not bare", str(plain)))

    def refuses_each(self, *options):
        for label, url in self.others():
            with self.subTest(remote=label):
                self.point_to(url)
                self.nothing_pushed(self.run_push(*options, self.tip), 97)
                self.assertEqual(self.calls("security") + self.calls("ssh-add"), [])

    def test_every_other_remote_is_refused_without_the_option(self):
        self.refuses_each()

    def test_every_other_remote_is_refused_with_the_option(self):
        self.refuses_each(OPTION)


class OptionWithSsh(LocalCase):
    def test_the_option_with_an_ssh_remote_is_an_argument_refused(self):
        done = self.run_push(OPTION, self.tip)
        self.nothing_pushed(done, 96)
        self.assertIn(OPTION, done.all)
        self.assertIn("SSH", done.all)
        self.assertEqual(self.calls("security") + self.calls("ssh-add"), [])


if __name__ == "__main__":
    unittest.main()
