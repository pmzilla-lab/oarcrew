"""A pre-push guard that the rehearsal could not play stops the real publication, not only the dry run.

    python3 -I -B -m unittest discover -s tests/publish_release -q

Throwaway repositories, a fake GitHub tool, invented data, no network.
"""
import unittest

from release_case import TAG, ReleaseCase
from test_publish_release import Published
from test_scheduled_publication import Departing


class UnverifiedGuard(ReleaseCase):
    def refused_for(self, which):
        guard = f"pre-push guard of the {which} repository"
        self.ready()
        self.world(unanswered=which)
        self.expect(self.dry_run(), 78, f"not verified: {guard}")   # the rehearsal does lose this guard, and only this one
        other = "public" if which == "private" else "private"
        self.assertNotIn(f"pre-push guard of the {other} repository", self.dry_run().stdout)
        self.forget_calls()
        outside = self.outside_state()
        done = self.publish()
        self.expect(done, 78, guard, "not verified")
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual([call["argv"] for call in self.calls("git", "push") if "--dry-run" not in call["argv"]], [])

    def test_publish_is_refused_when_the_private_guard_cannot_be_played(self):
        self.refused_for("private")

    def test_publish_is_refused_when_the_public_guard_cannot_be_played(self):
        self.refused_for("public")

    def nothing_leaves(self, code, *texts):
        """publish refuses, no real push, nothing moved, no sending opened in the journal."""
        self.forget_calls()
        outside = self.outside_state()
        done = self.publish()
        self.expect(done, code, *texts)
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual([call["argv"] for call in self.calls("git", "push") if "--dry-run" not in call["argv"]], [])
        journal = (self.installed / "journal.tsv").read_text(encoding="utf-8")
        self.assertEqual([line for line in journal.splitlines() if "\tstart\t" in line], [])

    def test_publish_is_refused_when_the_public_copy_works_elsewhere_and_no_guard_is_played(self):
        self.ready()
        self.git(self.copy, "config", "core.worktree", str(self.copy))
        self.expect(self.dry_run(), 78, "not verified: pre-push guard and push rights")
        self.nothing_leaves(78, "pre-push guard and push rights not verified")

    def test_publish_is_refused_when_the_rehearsal_cannot_be_prepared(self):
        self.ready()
        unreadable = self.copy / ".git/unreadable"   # git ignores it, the copy of the rehearsal cannot read it
        unreadable.write_text("x\n", encoding="utf-8")
        unreadable.chmod(0)
        self.expect(self.dry_run(), 78, "not verified: pre-push guard and push rights")
        self.nothing_leaves(78, "pre-push guard and push rights not verified")

    def test_nothing_real_is_pushed_when_a_dry_push_fails(self):
        for which, message in (("private", "git push failed"), ("public", "sending refused by the public repository")):
            with self.subTest(which=which):
                self.world_up()
                self.ready()
                self.world(dry_lost=which)
                self.expect(self.dry_run(), 78, message)
                self.nothing_leaves(15, message)

    def test_a_file_added_to_the_public_copy_during_the_rehearsal_is_refused_and_kept(self):
        self.ready()
        added = self.copy / "stray.md"
        self.world(hooks=[{"program": "git", "command": "push", "nth": 1, "rehearsal": True, "do": "add",
                           "file": str(added), "text": "x\n"}])
        public, private = self.refs(self.public_remote), self.refs(self.private_remote)
        self.expect(self.publish(), 78, "not publishable after the build")
        self.assertEqual(added.read_text(encoding="utf-8"), "x\n")
        self.assertEqual((self.refs(self.public_remote), self.refs(self.private_remote), self.releases()), (public, private, {}))
        self.assertEqual([call["argv"] for call in self.calls("git", "push") if "--dry-run" not in call["argv"]], [])

    def test_publish_sends_when_both_guards_play(self):
        self.ready()
        for folder in (self.repo, self.copy):
            hook = folder / ".git/hooks/pre-push"
            hook.parent.mkdir(exist_ok=True)
            hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            hook.chmod(0o755)
        self.expect(self.publish(), 0, f"Published: {TAG}")
        self.assertEqual(len(self.public_pushes()), 1)

    def test_a_sent_version_gets_its_release_although_a_guard_cannot_be_played(self):
        self.ready()
        self.world(github="create fails")
        self.expect(self.publish(), 15, "run again to finish")
        self.world(unanswered="private")
        self.forget_calls()
        self.expect(self.publish(), 0, f"Published: {TAG}")
        self.assertEqual(self.calls("git", "push"), [])
        self.assertIn(TAG, self.releases())


class UnverifiedGuardOnResume(Published):
    def resumed_is_refused_for(self, which, cut, label_left):
        """publish is cut after the first real "git <cut>", before anything is public, then launched again."""
        guard = f"pre-push guard of the {which} repository"
        self.ready()
        self.world(hooks=[{"program": "git", "command": cut, "nth": 1, "do": "kill"}])
        self.assertEqual(self.publish().returncode, -9)
        self.assertEqual(TAG in self.refs(self.private_remote), label_left)
        self.assertNotIn(TAG, self.refs(self.public_remote))
        journal = self.installed / "journal.tsv"
        opened = journal.read_text(encoding="utf-8")
        self.assertIn("\tstart\t", opened)
        self.world(unanswered=which)
        self.forget_calls()
        outside = self.outside_state()
        done = self.publish()
        self.expect(done, 78, f"{guard} not verified")
        other = "public" if which == "private" else "private"
        self.assertNotIn(f"pre-push guard of the {other} repository", done.all)
        self.assertEqual(self.outside_state(), outside)   # the interrupted sending is not even undone
        self.assertEqual([call["argv"] for call in self.calls("git", "push") if "--dry-run" not in call["argv"]], [])
        added = journal.read_text(encoding="utf-8").removeprefix(opened)
        self.assertEqual([line.split("\t")[1] for line in added.splitlines()], ["refused"])   # the sending stays open

    def test_a_resumed_sending_is_refused_when_the_private_guard_cannot_be_played(self):
        self.resumed_is_refused_for("private", cut="commit", label_left=False)   # the private label is still to send

    def test_a_resumed_sending_is_refused_when_the_public_guard_cannot_be_played(self):
        self.resumed_is_refused_for("public", cut="push", label_left=True)   # the first real push is the private label


class UnverifiedGuardAtDeparture(Departing):
    def departure_is_refused_for(self, which):
        guard = f"pre-push guard of the {which} repository"
        self.announced()
        self.world(unanswered=which)
        outside = self.outside_state()
        done = self.depart()
        self.expect(done, 78)
        self.assertIn(f"{guard} not verified", self.reasons())
        other = "public" if which == "private" else "private"
        self.assertNotIn(f"pre-push guard of the {other} repository", self.reasons())
        self.assertEqual(self.outside_state(), outside)
        self.assertEqual([call["argv"] for call in self.calls("git", "push") if "--dry-run" not in call["argv"]], [])
        self.assertEqual([line for line in self.journal_lines() if "\tstart\t" in line], [])
        self.assertEqual(self.ended(), [])   # the announcement stays open

    def test_depart_is_refused_when_the_private_guard_cannot_be_played(self):
        self.departure_is_refused_for("private")

    def test_depart_is_refused_when_the_public_guard_cannot_be_played(self):
        self.departure_is_refused_for("public")


if __name__ == "__main__":
    unittest.main()
