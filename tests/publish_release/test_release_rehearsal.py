"""The dry run plays everything the real command plays, by the same code, except the sending; .git is never a text to check.

    python3 -I -B -m unittest discover -s tests/publish_release -q

Throwaway repositories, a fake GitHub tool, invented data, no network.
"""
import json
import unittest

from release_case import IDENTITY, TAG, ReleaseCase


class Rehearsal(ReleaseCase):
    def refused_alike(self, code, *texts):
        """The dry run and then the real command refuse with the same message; nothing moves and no real push is made.

        A guard of git push answers the dry push of the rehearsal, so its refusal stops the command before any real push."""
        outside = self.outside_state()
        self.expect_not_ready(*texts)
        self.assertEqual(self.outside_state(), outside)
        self.expect(self.publish(), code, *texts)
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual(self.public_pushes(), [])
        self.assertEqual([call["argv"] for call in self.calls("git", "push") if "--dry-run" not in call["argv"]], [])

    def hook_of_git(self):
        path = self.copy / ".git/hooks/commit-msg"
        path.parent.mkdir(exist_ok=True)
        path.write_text('#!/bin/sh\necho "Added by a hook" >> "$1"\n', encoding="utf-8")
        path.chmod(0o755)

    def test_message_completed_by_a_git_hook(self):
        self.ready()
        self.hook_of_git()
        self.refused_alike(12, "the message of the commit to send differs from the settings")

    def test_executable_bit_lost_in_the_public_commit(self):
        self.ready()
        self.git(self.copy, "config", "core.fileMode", "false")
        self.refused_alike(12, "the tree of the commit to send differs from the edition")

    def test_build_that_fails(self):
        self.ready()
        self.world(build="fails")
        self.refused_alike(13, "edition build broken")

    def test_a_late_refusal_is_listed_with_the_other_gaps(self):
        candidate = self.ready()
        self.hook_of_git()
        self.note("defect", "--number", 7, "--point", 2, "--commit", candidate)
        self.expect_not_ready("2 gaps", "defect 7 not fixed", "the message of the commit to send differs")

    def test_git_bytes_are_never_checked_for_names(self):
        self.ready()
        self.world(build="git folder", check="every file")
        self.expect(self.dry_run(), 0)
        self.expect(self.publish(), 0)

    def test_refused_record_of_the_most_recent_commit(self):
        candidate = self.ready()
        self.record(self.start)   # an older commit that could be published
        with open(self.pass_journal, "a", encoding="utf-8") as sink:
            sink.write(f"2026-01-02T04:00:00\t{candidate}\tred\n")
        self.refused_alike(12, "the pass journal does not hold the verdict of the record")

    def test_guard_before_sending_that_refuses(self):
        for folder, code, message in (("repo", 15, "git push failed"), ("copy", 15, "sending refused by the public repository")):
            with self.subTest(folder=folder):
                self.world_up()
                self.ready()
                path = getattr(self, folder) / ".git/hooks/pre-push"
                path.parent.mkdir(exist_ok=True)
                path.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
                path.chmod(0o755)
                self.refused_alike(code, message)
                # both guards were asked, dry, by the dry run and again by publish: private push, then the atomic public one
                self.assertEqual(["--atomic" in call["argv"] for call in self.calls("git", "push")], [False, True] * 2)

    def test_settings_of_the_private_repository(self):
        self.ready()
        self.git(self.repo, "config", "tag.gpgSign", "true")   # forceSignAnnotated is ignored by the tool's "tag -a"
        self.git(self.repo, "config", "gpg.program", "/usr/bin/false")
        self.refused_alike(15, "git tag failed")

    def test_label_of_somebody_else_after_a_cut(self):
        self.ready()
        self.world(hooks=[{"program": "git", "command": "push", "nth": 1, "do": "kill"}])
        self.assertNotEqual(self.publish().returncode, 0)
        self.world()
        self.git(self.repo, "tag", "-d", TAG)
        self.git(self.repo, "tag", TAG, self.start)
        self.expect_not_ready("git tag failed")
        self.expect(self.publish(), 15, "git tag failed")
        self.assertEqual(self.public_pushes(), [])

    def test_name_in_the_author_of_the_new_commit(self):
        for key, value in (("name", "Listedperson"), ("email", "Listedperson@example.invalid")):
            with self.subTest(key=key):
                self.world_up()
                self.identity_file.write_text(json.dumps({**IDENTITY, key: value}), encoding="utf-8")
                self.ready()
                self.refused_alike(13, "bike-text-check")


if __name__ == "__main__":
    unittest.main()
