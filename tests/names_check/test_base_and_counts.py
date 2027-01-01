"""The base, a published finding and its acceptance, shortened lists, the author's commands."""

import unittest

from nc_case import MARK, NAME, CheckCase

OTHER = "Blorvex"


class BaseCase(CheckCase):
    def publish_and_replay(self, code):
        self.publish()
        done = self.run_replay()
        self.assertEqual(done.returncode, code, done.text)
        return done

    def clean_push(self):
        self.add()
        return self.run_check()

    def accept(self, sha, *extra, address=None):
        return self.author(["accept", address or str(self.public), sha, *extra])

    def accept_ok(self, sha, *extra):
        done = self.accept(sha, *extra)
        self.assertEqual(done.returncode, 0, done.text)
        self.assertNotIn(NAME.lower(), done.text.lower())
        return done


class ThePushReadsFromTheBase(BaseCase):
    def test_every_commit_since_the_base_is_read(self):
        for _ in range(3):
            self.add()
        self.commits_read(self.admitted(), 3)


class TheBaseMoves(BaseCase):
    def test_to_the_published_main_after_a_clean_replay(self):
        self.add()
        tip = self.add()
        self.publish_and_replay(0)
        self.assertEqual(self.state()["base"], tip)

    def unchanged(self, code):
        self.publish_done = self.run_replay()
        self.assertEqual(self.publish_done.returncode, code, self.publish_done.text)
        self.assertEqual(self.state()["base"], self.base)
        return self.publish_done

    def test_not_after_a_clean_replay_outside_a_repository(self):
        elsewhere = self.root / "elsewhere"
        self.git(self.root, "clone", "-q", str(self.repo), str(elsewhere))
        self.commit(elsewhere, {"b.txt": "plain\n"}, "published from elsewhere")
        self.git(elsewhere, "push", "-q", str(self.public), "main")
        done = self.run_replay(cwd=self.root)
        self.assertEqual(done.returncode, 0, done.text)
        self.assertEqual(self.result()["status"], "clean")
        self.assertEqual(self.state()["base"], self.base)
        self.assertIn("check-names: base unchanged: the current folder is not in a repository",
                      done.text)
        self.add()
        self.admitted()

    def test_not_after_a_finding(self):
        self.add({"a.txt": NAME + "\n"})
        self.publish()
        self.assertIn("base unchanged", self.unchanged(1).text)

    def test_not_when_the_repository_cannot_be_read(self):
        self.settings(replay_url=str(self.root / "absent.git"))
        self.assertIn("base unchanged", self.unchanged(2).text)

    def test_not_to_a_main_that_does_not_descend_from_it(self):
        self.settings(base=self.add())
        self.base = self.state()["base"]
        self.git(self.repo, "checkout", "-q", "-b", "aside", "HEAD~1")
        self.add({"aside.txt": "plain\n"})
        self.publish("aside:main")
        self.assertIn("base unchanged", self.unchanged(0).text)

    def test_not_to_a_commit_that_this_repository_does_not_hold(self):
        elsewhere = self.new_repo("elsewhere")
        self.git(elsewhere, "push", "-q", str(self.public), "main")
        self.assertIn("base unchanged", self.unchanged(0).text)


class ACheckWritesNothing(BaseCase):
    def test_an_admitted_push_a_refused_push_a_range_and_a_text_leave_the_state_as_it_is(self):
        self.add()
        before = self.state_path.read_bytes()
        self.admitted()
        self.assertEqual(self.run_range().returncode, 0)
        self.assertEqual(self.run_text("plain\n").returncode, 0)
        self.add({"a.txt": NAME + "\n"})
        self.refused("finding")
        self.assertEqual(self.state_path.read_bytes(), before)


class ADamagedState(BaseCase):
    def test_absent_cut_or_without_a_full_commit_of_this_repository_refuses(self):
        self.add()
        whole = self.state_path.read_text()
        for case, text in (
                ("absent", None), ("cut in the middle", whole[:len(whole) // 2]),
                ("short base", whole.replace(self.base, self.base[:12])),
                ("name as base", whole.replace(self.base, "main")),
                ("unknown commit", whole.replace(self.base, "2" * 40))):
            with self.subTest(case=case):
                if text is None:
                    self.state_path.unlink()
                else:
                    self.state_path.write_text(text)
                self.refused("state")


class PublishedFinding(BaseCase):
    def publish_finding(self, files=None, message="change", env=None):
        sha = self.add(files or {"a.txt": NAME + "\n"}, message=message, env=env)
        self.publish_and_replay(1)
        return sha

    def test_not_accepted_the_next_push_names_the_commit_and_accept(self):
        bad = self.publish_finding()
        self.add()
        done = self.refused("published finding")
        self.assertIn(bad[:12], done.text)
        self.assertIn("accept", done.text)

    def test_once_accepted_the_push_and_the_replay_pass_and_the_base_moves(self):
        bad = self.publish_finding()
        self.accept_ok(bad)
        tip = self.add()
        self.assertIn("accepted: 1", self.admitted().text)
        self.publish_and_replay(0)
        self.assertEqual(self.result()["accepted"], 1)
        self.assertEqual(self.state()["base"], tip)

    def test_an_acceptance_does_not_admit_the_name_in_a_new_commit(self):
        bad = self.publish_finding({"a.txt": NAME + "\n"})
        self.accept_ok(bad)
        removed = self.add({"a.txt": "plain\n"})
        self.admitted()
        before = self.state_path.read_bytes()
        for case, path in (("same file and line", "a.txt"), ("another file", "other.txt")):
            with self.subTest(case=case):
                self.git(self.repo, "reset", "-q", "--hard", removed)
                self.add({path: NAME + "\n"})
                done = self.refused("finding")
                self.assertNotIn("published finding", done.stderr)
                self.assertEqual(self.state_path.read_bytes(), before)

    def test_two_findings_are_accepted_one_number_at_a_time(self):
        bad = self.publish_finding({"a.txt": "%s\n%s\n" % (NAME, NAME)})
        for extra, code, push in (((), 2, 1), (("--finding", "1"), 0, 1),
                                  (("--finding", "2"), 0, 0)):
            with self.subTest(extra=extra):
                done = self.accept(bad, *extra)
                self.assertEqual(done.returncode, code, done.text)
                self.assertEqual(self.clean_push().returncode, push)

    def accepted_as(self, place, **finding):
        bad = self.publish_finding(**finding)
        self.accept_ok(bad)
        entry, = self.state()["accepted"]
        self.assertEqual((entry["address"], entry["commit"], entry["hits"], entry["place"]),
                         (str(self.public), bad, 1, place))
        self.assertTrue(entry["kind"])
        self.assertNotIn(NAME.lower(), self.state_path.read_text().lower())
        done = self.clean_push()
        self.assertEqual(done.returncode, 0, done.text)

    def test_in_a_message_the_place_is_its_line(self):
        self.accepted_as("message, line 3", files={"a.txt": "plain\n"}, message="change\n\nabout " + NAME)

    def test_in_a_path_the_place_is_the_file_number(self):
        self.accepted_as("path, file number 2",
                         files={"a.txt": "plain\n", "b/%s.txt" % NAME.lower(): "plain\n"})

    def test_in_an_identity_the_place_is_the_role(self):
        self.allow(NAME)
        sha = self.add(env={"GIT_AUTHOR_NAME": NAME})
        self.publish_and_replay(1)
        self.accept_ok(sha)
        self.assertEqual([e["place"] for e in self.state()["accepted"]], ["author"])
        done = self.clean_push()
        self.assertEqual(done.returncode, 0, done.text)

    def test_numbers_are_never_reassigned(self):
        bad = self.add({"a.txt": "%s\n%s\nZimwat\n" % (OTHER, NAME)})
        names = self.sources["names list"]
        names.write_text("%s\nZimwat\n" % NAME)
        self.publish_and_replay(1)
        first = {f["line"]: f["number"] for f in self.result()["findings"]}
        self.assertEqual(sorted(first), [2, 3])
        self.assertEqual(sorted(first.values()), [1, 2])

        names.write_text("%s\nZimwat\n%s\n" % (NAME, OTHER))
        self.assertEqual(self.run_replay().returncode, 1)
        second = {f["line"]: f["number"] for f in self.result()["findings"]}
        self.assertEqual(second, {**first, 1: 3})

        gone, kept = (NAME, "Zimwat") if first[2] == 1 else ("Zimwat", NAME)
        names.write_text("%s\n%s\n" % (kept, OTHER))
        self.assertEqual(self.run_replay().returncode, 1)
        third = {f["line"]: f["number"] for f in self.result()["findings"]}
        self.assertEqual(sorted(third.values()), [2, 3])
        self.assertEqual({f["commit"] for f in self.result()["findings"]}, {bad})

    def check_another(self, content):
        bad = self.add({"a.txt": content})
        self.sources["names list"].write_text(NAME + "\n")
        self.publish_and_replay(1)
        self.accept_ok(bad)
        self.sources["names list"].write_text("%s\n%s\n" % (NAME, OTHER))
        done = self.run_replay()
        self.assertEqual(done.returncode, 1, done.text)

    def test_another_name_on_the_accepted_line_refuses_again(self):
        self.check_another("%s %s\n" % (NAME, OTHER))

    def test_another_name_on_another_line_refuses_again(self):
        self.check_another("%s\n%s\n" % (NAME, OTHER))


class NothingToAccept(BaseCase):
    def test_wrong_or_missing_address_short_commit_or_clean_commit_exit_2(self):
        clean = self.add()
        bad = self.add({"a.txt": NAME + "\n"})
        self.publish_and_replay(1)
        before = self.state_path.read_bytes()
        for case, args in (("other address", [str(self.root / "other.git"), bad]),
                           ("no address", [bad]),
                           ("short commit", [str(self.public), bad[:12]]),
                           ("no finding", [str(self.public), clean])):
            with self.subTest(case=case):
                done = self.author(["accept", *args])
                self.assertEqual(done.returncode, 2, done.text)
                self.assertEqual(self.state_path.read_bytes(), before)


class ShortenedList(BaseCase):
    def names(self, kept):
        self.sources["names list"].write_text(
            "".join("Invented%dname\n" % n for n in range(kept)))
        self.add()

    def test_five_of_ten_is_admitted(self):
        self.settings(recorded_counts={"names list": 10})
        self.names(5)
        self.admitted()

    def test_four_of_ten_is_refused(self):
        self.settings(recorded_counts={"names list": 10})
        self.names(4)
        self.refused("names list")

    def test_no_recorded_count_is_refused_and_names_count(self):
        self.settings(recorded_counts=None)
        self.names(4)
        self.assertRegex(self.run_check().stderr, r"(?m)^check-names: refused: .*\bcount\b")

    def test_a_shortened_label_list_is_refused(self):
        self.write_state(self.base, {"names": 1, "labels": 10})
        self.add()
        self.refused("team extract")

    def test_count_records_and_warns_without_a_name(self):
        self.settings(recorded_counts={"names list": 10})
        self.names(7)
        done = self.author(["count"])
        self.assertEqual(done.returncode, 0, done.text)
        self.assertRegex(done.text, r"\b10\b")
        self.assertRegex(done.text, r"\b7\b")
        self.assertIn("warning", done.text.lower())
        self.assertNotIn("invented", done.text.lower())
        self.assertEqual(self.state()["counts"]["names"], 7)


class LabelsNotSearched(BaseCase):
    def setUp(self):
        super().setUp()
        self.sources["names list"].write_text("Vex Unlisted\n")
        self.sources["team extract"].write_text(
            "referential_teams:\n" + "".join(
                "- name: %s\n" % n for n in ("Zorblat", "Ops/Data", "Data Platform", "Qzo")))
        self.write_state(self.base, {"names": 1, "labels": 4})

    def test_their_number_is_printed_by_a_push(self):
        self.add()
        self.assertRegex(self.admitted().text, r"(?m)^check-names: not searched: 2\b")

    def test_unsearched_lists_them_in_a_terminal(self):
        done = self.author(["unsearched"])
        self.assertEqual(done.returncode, 0, done.text)
        self.assertIn("Data Platform", done.text)
        self.assertIn("Qzo", done.text)
        self.assertNotIn("Zorblat", done.text)

    def test_unsearched_prints_nothing_when_its_output_is_redirected(self):
        self.assertEqual(self.author(["unsearched"]).returncode, 0)
        done = self.author(["unsearched"], redirected=True)
        self.assertEqual(done.returncode, 2, done.text)
        self.assertNotIn("Data Platform", done.text)
        self.assertNotIn("Qzo", done.text)

    def test_a_sign_is_refused_and_a_space_admitted(self):
        self.add({"a.txt": "Data-Platform\n"})
        self.refused("finding")
        self.git(self.repo, "reset", "-q", "--hard", self.base)
        self.add({"a.txt": "Data Platform\n"})
        self.admitted()


class InsideASession(BaseCase):
    def test_each_author_command_exits_2_and_changes_nothing(self):
        self.add()
        control = self.author(["count"])   # outside a session the command works
        self.assertEqual(control.returncode, 0, control.text)
        self.sources["names list"].unlink()

        def snapshot():
            return {str(p): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

        before = snapshot()
        for command in (["count"], ["unsearched"], ["accept", str(self.public), self.base],
                        ["lay", str(self.root / "laid"), "--commit", self.base,
                         "--settings", str(self.settings_path)],
                        ["restore", str(self.root / "laid")]):
            with self.subTest(command=command[0]):
                done = self.author(command, env={"CLAUDECODE": "1"}, arm=False)
                self.assertEqual(done.returncode, 2, done.text)
                self.assertNotIn("names list", done.text)
                self.assertEqual(snapshot(), before)


if __name__ == "__main__":
    unittest.main()
