"""The night replay of the public repository, on a bare repository on disk."""

import os
import signal
import subprocess
import time
import unittest

from nc_case import GIT, NAME, CheckCase

OTHER = "Blorvex"


class ReplayCase(CheckCase):
    def replay(self, code):
        done = self.run_replay()
        self.assertEqual(done.returncode, code, done.text)
        return done

    def found(self):
        done = self.replay(1)
        self.assertEqual(self.result()["status"], "findings")
        self.assertEqual(self.state()["base"], self.base)
        self.assertNotIn(NAME.lower(), (done.text + self.result_path.read_text()).lower())
        return self.result()["findings"]


class Findings(ReplayCase):
    def place(self):
        finding, = self.found()
        return finding["file"], finding["line"], finding["commit"], finding["number"]

    def test_in_a_message_the_file_is_message_and_the_line_its_line(self):
        sha = self.add(message="change\n\nabout " + NAME)
        self.publish()
        self.assertEqual(self.place(), ("message", 3, sha, 1))

    def test_in_an_author_name_the_file_is_author_and_there_is_no_line(self):
        self.allow(NAME)
        sha = self.add(env={"GIT_AUTHOR_NAME": NAME})
        self.publish()
        self.assertEqual(self.place(), ("author", None, sha, 1))

    def test_in_a_committer_name_the_file_is_committer(self):
        self.allow(NAME)
        sha = self.add(env={"GIT_COMMITTER_NAME": NAME})
        self.publish()
        self.assertEqual(self.place(), ("committer", None, sha, 1))

    def test_in_a_path_the_file_is_its_number(self):
        sha = self.add({"a.txt": "plain\n", "b/%s.txt" % NAME.lower(): "plain\n"})
        self.publish()
        self.assertEqual(self.place(), ("path, file number 2", None, sha, 1))

    def test_a_line_of_a_file_whose_path_holds_a_finding_names_its_number(self):
        sha = self.add({"%s.txt" % NAME.lower(): "plain\n%s\n" % NAME})
        self.publish()
        self.assertEqual(sorted((f["file"], f["line"], f["commit"]) for f in self.found()),
                         [("file number 1", 2, sha), ("path, file number 1", None, sha)])

    def test_a_name_added_to_the_list_afterwards_is_found(self):
        sha = self.add({"a.txt": "plain\n%s\n" % OTHER})
        self.publish()
        self.sources["names list"].write_text("%s\n%s\n" % (NAME, OTHER))
        done = self.replay(1)
        finding, = self.result()["findings"]
        self.assertEqual((finding["file"], finding["line"], finding["commit"], finding["number"]),
                         ("a.txt", 2, sha, 1))
        self.assertTrue(finding["kind"])
        self.assertNotIn(OTHER.lower(), (done.text + self.result_path.read_text()).lower())

    def test_a_name_sent_without_the_hook_is_found(self):
        self.add({"a.txt": NAME + "\n"})
        self.publish()
        self.assertEqual(len(self.found()), 1)


class NothingFound(ReplayCase):
    def test_the_result_holds_the_date_main_the_counts_and_the_duration(self):
        for _ in range(11):
            tip = self.add()
        self.tag("v1", "Version 1")
        self.tag("v2", "Version 2")
        self.publish("main", "refs/tags/v1", "refs/tags/v2")
        refs = self.refs(self.public)
        self.replay(0)
        result = self.result()
        self.assertEqual((result["status"], result["main"], result["commits"], result["tags"]),
                         ("clean", tip, 12, 2))
        self.assertRegex(result["date"], r"^\d{4}-\d{2}-\d{2}")
        self.assertGreaterEqual(result["seconds"], 0)
        self.assertEqual(self.refs(self.public), refs)

    def test_register_numbers_are_counted_and_change_neither_the_code_nor_the_base(self):
        tip = self.add({"a.txt": "decided in R-20261231-16\n"})
        self.publish()
        self.replay(0)
        self.assertEqual(self.result()["register_numbers"], 1)
        self.assertEqual(self.state()["base"], tip)


class NameOutsideTheFilesOfMain(ReplayCase):
    def test_on_a_side_branch_only(self):
        self.git(self.repo, "checkout", "-q", "-b", "side")
        self.add({"a.txt": NAME + "\n"})
        self.publish("main", "side")
        self.found()

    def test_in_the_message_of_a_tag_only(self):
        self.tag("v1", "about " + NAME)
        self.publish("main", "refs/tags/v1")
        finding, = self.found()
        self.assertEqual((finding["file"], finding["commit"], finding["number"]),
                         ("tag message", None, None))

    def test_in_a_commit_whose_name_a_later_commit_removed(self):
        self.add({"a.txt": NAME + "\n"})
        self.add({"a.txt": "gone\n"})
        self.publish()
        self.found()

    def test_in_a_branch_name_only(self):
        self.publish("main", "main:refs/heads/feat/" + NAME.lower())
        finding, = self.found()
        self.assertEqual((finding["file"], finding["commit"], finding["number"]),
                         ("ref", None, None))
        self.assertIsNone(finding["line"])

    def test_in_a_tag_name_only(self):
        self.publish("main", "main:refs/tags/" + NAME.lower())
        finding, = self.found()
        self.assertEqual((finding["file"], finding["commit"], finding["number"]),
                         ("ref", None, None))
        self.assertIsNone(finding["line"])

    def test_below_the_recorded_base(self):
        self.base = self.add({"a.txt": NAME + "\n"})
        self.settings(base=self.base)
        self.publish()
        self.found()


class NotChecked(ReplayCase):
    def not_checked(self):
        self.replay(2)
        self.assertEqual(self.result()["status"], "not checked")
        self.assertEqual(self.state()["base"], self.base)

    def test_a_repository_out_of_reach(self):
        self.settings(replay_url=str(self.root / "absent.git"))
        self.not_checked()

    def test_a_shallow_copy_is_never_read_as_clean(self):
        self.add()
        self.add()
        self.publish()
        shallow = self.root / "shallow.git"
        subprocess.run([GIT, "clone", "-q", "--bare", "--depth", "1",
                        "file://" + str(self.public), str(shallow)],
                       check=True, env=self.env, timeout=60)
        self.settings(replay_url=str(shallow))
        self.not_checked()

    def interrupted(self, sent):
        self.publish()
        self.replay(0)
        before = self.result()
        self.base = self.state()["base"]
        marker = self.root / "logs" / "reading"
        slow = self.root / "bin" / "slow-git"
        slow.write_text('#!/bin/sh\n: > "%s"\nexec /bin/sleep 20\n' % marker)
        slow.chmod(0o755)
        self.settings(git=str(slow))
        self.arm()
        time.sleep(1.1)   # so that the two dates differ
        process = subprocess.Popen(
            self.command() + ["replay"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, env=self.env, cwd=str(self.root), start_new_session=True)
        try:
            end = time.monotonic() + 15
            while not marker.exists():
                self.assertIsNone(process.poll(), "ended before it read")
                self.assertLess(time.monotonic(), end, "never read")
                time.sleep(0.02)
            process.send_signal(sent)
            process.wait(timeout=15)
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        self.assertEqual(self.result()["status"], "not checked")
        self.assertNotEqual(self.result()["date"], before["date"])
        self.assertEqual(self.state()["base"], self.base)

    def test_after_a_clean_result_a_terminated_replay_leaves_not_checked(self):
        self.interrupted(signal.SIGTERM)

    def test_after_a_clean_result_a_killed_replay_leaves_not_checked(self):
        self.interrupted(signal.SIGKILL)


if __name__ == "__main__":
    unittest.main()
