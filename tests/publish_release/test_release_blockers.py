"""Findings of the review of lot 1: what leaves is what was checked, the last record counts, a review reopens a defect.

    python3 -I -B -m unittest discover -s tests/publish_release -q

Throwaway repositories, a fake GitHub tool, invented data, no network.
"""
import hashlib
import json
import unittest

from release_case import TAG, ReleaseCase


class Sent(ReleaseCase):
    """What leaves is what was checked."""

    def setUp(self):
        super().setUp()
        self.candidate = self.ready()

    def hooks(self, *hooks):
        self.world(hooks=[{"nth": 1, **hook} for hook in hooks])

    def stranger_commits(self, program, command):
        return {"program": program, "command": command, "do": "commit", "folder": str(self.copy), "name": "stranger.md"}

    def nothing_sent(self, code=None):
        public = self.refs(self.public_remote)
        done = self.publish()
        if code is None:
            self.assertNotEqual(done.returncode, 0, done.all)
        else:
            self.expect(done, code)
        self.assertEqual(self.public_pushes(), [], done.all)
        self.assertEqual((self.refs(self.public_remote), self.releases()), (public, {}))
        return done

    def assert_stranger_kept(self):
        self.assertIn("elsewhere", self.git(self.copy, "log", "--format=%s"))
        self.assertTrue((self.copy / "stranger.md").exists())

    def test_commit_arriving_in_the_public_copy_during_the_build(self):
        self.hooks(self.stranger_commits("build", "build"))
        self.nothing_sent(78)
        self.assert_stranger_kept()

    def test_file_arriving_in_the_public_copy_during_the_build(self):
        self.hooks({"program": "build", "command": "build", "do": "add", "file": str(self.copy / "stray.md"), "text": "x\n"})
        self.nothing_sent(78)
        self.assertTrue((self.copy / "stray.md").exists())

    def test_commit_arriving_during_the_build_after_a_cut(self):
        self.hooks({"program": "git", "command": "add", "do": "kill"})
        self.assertEqual(self.publish().returncode, -9)
        self.forget_calls()
        self.hooks(self.stranger_commits("build", "build"))
        self.nothing_sent(78)
        self.assert_stranger_kept()

    def test_commit_left_in_the_public_copy_before_the_relaunch(self):
        self.hooks({"program": "git", "command": "add", "do": "kill"})
        self.assertEqual(self.publish().returncode, -9)
        self.world()
        self.git(self.copy, "commit", "--quiet", "-m", "elsewhere")   # takes what the cut left staged
        head = self.git(self.copy, "rev-parse", "HEAD")
        self.forget_calls()
        self.nothing_sent(78)
        self.assertEqual(self.git(self.copy, "rev-parse", "HEAD"), head)

    def test_commit_slipped_under_the_public_commit(self):
        self.hooks(self.stranger_commits("git", "add"))
        self.nothing_sent()
        self.assertIn("elsewhere", self.git(self.copy, "log", "--all", "--reflog", "--format=%s"))

    def hook_of_git(self, name, script):
        path = self.copy / ".git/hooks" / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("#!/bin/sh\n" + script, encoding="utf-8")
        path.chmod(0o755)

    def test_message_completed_by_a_git_hook(self):
        self.hook_of_git("commit-msg", 'echo "Added by a hook" >> "$1"\n')
        outside = self.outside_state()
        self.nothing_sent(12)
        self.assertEqual(self.outside_state(), outside)

    def test_executable_bit_lost_in_the_commit(self):
        self.git(self.copy, "config", "core.fileMode", "false")
        outside = self.outside_state()
        self.nothing_sent(12)
        self.assertEqual(self.outside_state(), outside)

    def test_the_verified_objects_are_the_ones_pushed(self):
        self.expect(self.publish(), 0)
        push, = self.public_pushes()
        public = self.git(self.public_remote, "rev-parse", "main")
        label = self.git(self.public_remote, "rev-parse", "refs/tags/" + TAG)
        self.assertIn(public + ":refs/heads/main", push["argv"])
        self.assertIn(f"{label}:refs/tags/{TAG}", push["argv"])

    def test_private_label_that_cannot_be_removed_keeps_the_sending_open(self):
        gone = self.tmp / "gone.git"
        self.world(push="moved", hooks=[{"program": "git", "command": "push", "nth": 1, "do": "add",
                                         "file": str(self.repo / ".git/config"),
                                         "text": f'[url "{gone}"]\n\tinsteadOf = {self.private_remote}\n'}])
        config = (self.repo / ".git/config").read_text(encoding="utf-8")
        self.expect(self.publish(), 15)
        journal = (self.installed / "journal.tsv").read_text(encoding="utf-8")
        self.assertNotIn("\taborted\t", journal)
        self.assertEqual(self.git(self.repo, "tag", "-l"), TAG)
        (self.repo / ".git/config").write_text(config, encoding="utf-8")

    def test_draft_release_is_not_published(self):
        self.world(github="draft")
        done = self.publish()
        self.expect(done, 16)
        self.assertNotIn("Published", done.stdout)


class LastRecord(ReleaseCase):
    """A new copy starts from the last record of the commit."""

    def title_sorting(self, other, before):
        """A title whose laid settings put the record name before, or after, those of another title."""
        def name(title):
            return hashlib.sha256(json.dumps(self.settings(title=title)).encode()).hexdigest()
        return next(t for t in (f"Copy {n} {{tag}}" for n in range(1000)) if (name(t) < name(other)) == before)

    def two_contradictory_records(self, older_sorts_first):
        first = "Green copy {tag}"
        self.lay(title=first)
        self.audit(self.start)
        self.record(self.start)
        self.lay(self.tmp / "second", title=self.title_sorting(first, not older_sorts_first))
        self.record(self.start, mac_replay="red")
        return first

    def test_third_copy_never_falls_back_on_an_older_green_record(self):
        for older_sorts_first in (True, False):
            with self.subTest(older_sorts_first=older_sorts_first):
                self.world_up()
                self.two_contradictory_records(older_sorts_first)
                self.lay(self.tmp / "third", title="Third copy {tag}")
                self.expect_not_ready("Mac replay")

    def test_last_record_missing_refuses(self):
        self.two_contradictory_records(True)
        last = list(self.record_files())
        last = max(last, key=lambda p: p.stat().st_mtime_ns)
        last.chmod(0o644)
        last.unlink()
        self.lay(self.tmp / "third", title="Third copy {tag}")
        self.expect_not_ready("no record from this copy")

    def test_first_copy_laid_again_does_not_reuse_its_older_record(self):
        first = self.two_contradictory_records(True)
        self.lay(self.tmp / "first-again", title=first)
        self.expect_not_ready("a newer record")

    def test_record_cut_before_its_registry_line(self):
        self.lay()
        self.audit(self.start)
        before = self.registry.read_bytes()
        self.record(self.start)
        self.registry.write_bytes(before)   # the file is written, the line is not
        self.expect_not_ready("no record")
        self.record(self.start)
        self.expect_candidate(self.start)

    def test_renewal_cut_before_its_registry_line(self):
        self.lay()
        self.audit(self.start)
        self.record(self.start)
        before = self.registry.read_bytes()
        self.lay(self.tmp / "second", title="Second copy {tag}")
        self.expect_candidate(self.start)
        self.registry.write_bytes(before)
        self.expect_candidate(self.start)


class Reviewed(ReleaseCase):
    def test_review_naming_a_fixed_defect_reopens_it(self):
        self.lay()
        self.audit(self.start)
        fixed = self.commit({"app/bikes.py": "BIKES = 4\n"})
        self.note("defect", "--number", 7, "--point", 2, "--commit", self.start)
        self.note("fix", "--number", 7, "--commit", fixed)
        self.review(self.start, fixed, "--defect", 7)
        self.record(fixed)
        self.expect_not_ready("defect 7 not fixed")


if __name__ == "__main__":
    unittest.main()
