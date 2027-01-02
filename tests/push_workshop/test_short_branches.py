"""Requirement: A branch reaches main without the full suites (2-3-0-short-branches).

    python3.15 -I -B -m unittest discover -s tests/push_workshop -p test_short_branches.py -k ShortBranch -q

Interfaces fixed here: the review line holds "reviewer=Argus" for a protected file; the setting "protected_files" only adds to
the built-in list. A suite is touched when a file of its folder names a changed path. Throwaway repositories: see test_push_workshop.
"""
import unittest

from test_push_workshop import PushCase, guide

PROTECTED = ("tools/settings_assemble.py", "tools/hooks/pre-push", "tools/publish_release.py", "tools/push_workshop.py",
             "tools/install_sheets.py", "tools/release_install.py", "tools/edition_trial.py", "tools/open_announcement.py",
             "tools/workshop_key.py", "tools/loosened_tests.py", "tools/check_names.py")
# One test path per row of the table of design.md, "Protected files need a review by Argus".
PROTECTED_TESTS = ("tests/settings_assemble/test_example.py", "tests/publish_release/test_example.py",
                   "tests/push_workshop/test_example.py", "tests/names_check/test_example.py",
                   "tests/install_sheets/test_example.py")
SUITES = ("messages", "names_check", "settings_assemble", "other")
# The other files of the table of design.md, and the folders of their tests.
ALSO_PROTECTED = (".claude/settings.json", "tools/push_install.py", "tools/after_push.py", "tools/guide_suites.py",
                  "tools/run_suites.sh", "tools/suite_engine.sh", "tools/test_runs.py", "tools/models/names-check.json",
                  "tools/etapes/example.py", "tools/simulation_geste.py")
ALSO_PROTECTED_TESTS = ("tests/after_push/test_example.py", "tests/test_runs/test_example.py",
                        "tests/step_simulation/test_example.py")
# The suites played at every push are those of the list that the setting "required_suites" names, read on the remote main.
REQUIRED = "lists/required.txt"
ALWAYS = "names_check\nsettings_assemble\n"
REMOVED = "sh tests/other/run.sh"


class ShortBranch(PushCase):
    def on_remote(self, files):
        """A commit that main and the remote both hold; returns it."""
        commit = self.commit(files)
        self.git(self.remote, "fetch", "--quiet", "--no-tags", str(self.repo), "main")
        self.git(self.remote, "update-ref", "refs/heads/main", commit)
        return commit

    def line(self, commit, base, reviewer=None):
        more = "" if reviewer is None else f" ; reviewer={reviewer}"
        (self.reviews / "review.md").write_text(
            f"revue : push ; sha={commit} ; base={base} ; verdict=passe ; bloquants=0{more}\n", encoding="utf-8")

    def assert_nothing_left(self, done, base, *texts):
        self.assertEqual(done.returncode, 95, done.all)
        for text in texts:
            self.assertIn(text, done.all)
        self.assertEqual(self.remote_main(), base)
        self.assertEqual(self.main_pushes(), [])

    def test_only_the_touched_and_protective_suites_run(self):
        ran = self.tmp / "ran"
        suites = ("messages", "names_check", "settings_assemble", "other")
        files = {f"tests/{name}/run.sh": f"echo {name} >> '{ran}'\necho checked\n" for name in suites}
        files["tests/messages/run.sh"] += "# covers tools/messages.py\n"
        files["tests/other/run.sh"] += "exit 1\n"
        files["docs/setup.md"] = guide("sh tests/unit/run.sh", *(f"sh tests/{name}/run.sh" for name in suites))
        base = self.on_remote({**files, REQUIRED: ALWAYS, "tools/messages.py": "A = 1\n"})
        self.lay(required_suites=REQUIRED)
        tip = self.commit({"tools/messages.py": "A = 2\n"})
        self.line(tip, base)
        done = self.run_push(tip)
        self.assertEqual(done.returncode, 0, done.all)
        self.assertEqual(self.remote_main(), tip)
        played = set(ran.read_text(encoding="utf-8").split())
        self.assertEqual(played, {"messages", "names_check", "settings_assemble"})

    def test_a_commit_whose_version_is_new_makes_no_tag_page_or_installation(self):
        base = self.laid_suites()
        tip = self.commit({"tools/messages.py": "A = 2\n", "VERSION": "0.3.0\n"})
        self.line(tip, base)
        done = self.run_push(tip)
        self.assertEqual(done.returncode, 0, done.all)
        self.assertEqual(self.remote_main(), tip)
        self.assertEqual(self.remote_tags(), {})
        self.assertEqual([c for c in self.calls("gh") if "create" in c["argv"]], [])
        self.assertFalse((self.tmp / "versions" / tip).exists())

    def laid_suites(self, red=(), **more):
        """A base on the remote whose guide lists one suite per name of SUITES; a suite of `red` fails."""
        self.ran = self.tmp / "ran"
        files = {f"tests/{name}/run.sh": f"echo {name} >> '{self.ran}'\necho checked\n" for name in SUITES}
        files["tests/messages/run.sh"] += "# covers tools/messages.py\n"
        for name in red:
            files[f"tests/{name}/run.sh"] += "exit 1\n"
        files["docs/setup.md"] = guide("sh tests/unit/run.sh", *(f"sh tests/{name}/run.sh" for name in SUITES))
        base = self.on_remote({**files, REQUIRED: ALWAYS, "tools/messages.py": "A = 1\n", **more})
        self.lay(required_suites=REQUIRED)
        return base

    def played(self):
        return set(self.ran.read_text(encoding="utf-8").split()) if self.ran.exists() else set()

    def test_a_red_touched_suite_pushes_nothing(self):
        base = self.laid_suites(red=("messages",))
        tip = self.commit({"tools/messages.py": "A = 2\n"})
        self.line(tip, base)
        self.assert_nothing_left(self.run_push(tip), base, "suite red")

    def test_a_red_protective_suite_pushes_nothing(self):
        for name in ("names_check", "settings_assemble"):
            with self.subTest(suite=name):
                self.setUp()
                base = self.laid_suites(red=(name,))
                tip = self.commit({"tools/messages.py": "A = 2\n"})
                self.line(tip, base)
                self.assert_nothing_left(self.run_push(tip), base, "suite red")

    def test_a_change_inside_a_suite_folder_plays_that_suite(self):
        base = self.laid_suites()
        tip = self.commit({"tests/other/cases.txt": "one more\n"})
        self.line(tip, base)
        done = self.run_push(tip)
        self.assertEqual(done.returncode, 0, done.all)
        self.assertEqual(self.played(), {"other", "names_check", "settings_assemble"})

    def test_a_commit_that_removes_the_protective_suites_from_the_guide_does_not_skip_them(self):
        base = self.laid_suites()
        tip = self.commit({"tools/messages.py": "A = 2\n",
                           "docs/setup.md": guide("sh tests/unit/run.sh", "sh tests/messages/run.sh", "sh tests/other/run.sh")})
        self.line(tip, base)
        done = self.run_push(tip)
        if done.returncode == 95:
            self.assert_nothing_left(done, base)
        else:
            self.assertEqual(done.returncode, 0, done.all)
            self.assertLessEqual({"names_check", "settings_assemble"}, self.played())

    def test_a_protected_change_in_an_earlier_commit_of_the_range_needs_argus(self):
        base = self.on_remote({"app.txt": "0\n"})
        self.commit({"tools/publish_release.py": "changed = 1\n"})
        tip = self.commit({"app.txt": "1\n"})
        self.line(tip, base)
        self.assert_nothing_left(self.run_push(tip), base, "tools/publish_release.py", "review by Argus")

    def test_deleting_or_renaming_a_protected_file_needs_argus(self):
        for change in (("rm", "--quiet", "tools/publish_release.py"), ("mv", "tools/publish_release.py", "tools/old_publish.py")):
            with self.subTest(change=change[0]):
                self.setUp()
                base = self.on_remote({"tools/publish_release.py": "A = 1\n" * 20})
                self.git(self.repo, *change)
                self.git(self.repo, "commit", "--quiet", "-m", change[0])
                self.keep_on_branch()
                tip = self.git(self.repo, "rev-parse", "HEAD")
                self.line(tip, base)
                self.assert_nothing_left(self.run_push(tip), base, "tools/publish_release.py", "review by Argus")

    def test_a_review_by_argus_of_the_parent_does_not_cover_the_tip(self):
        base = self.on_remote({"app.txt": "0\n"})
        parent = self.commit({"tools/publish_release.py": "changed = 1\n"})
        (self.reviews / "parent.md").write_text(
            f"revue : push ; sha={parent} ; base={base} ; verdict=passe ; bloquants=0 ; reviewer=Argus\n", encoding="utf-8")
        tip = self.commit({"app.txt": "1\n"})
        self.line(tip, base)
        self.assert_nothing_left(self.run_push(tip), base, "review by Argus")

    def test_a_branch_that_brings_a_merge_commit_pushes_nothing(self):
        base = self.on_remote({"app.txt": "0\n"})
        self.git(self.repo, "checkout", "--quiet", "-b", "side")
        self.commit({"side.txt": "1\n"})
        self.git(self.repo, "checkout", "--quiet", "main")
        self.commit({"app.txt": "1\n"})
        self.git(self.repo, "merge", "--quiet", "--no-ff", "-m", "merge side", "side")
        self.keep_on_branch()
        tip = self.git(self.repo, "rev-parse", "HEAD")
        self.line(tip, base)
        self.assert_nothing_left(self.run_push(tip), base, "merge")

    def test_a_protected_file_needs_a_review_that_names_argus(self):
        base = self.on_remote({"app.txt": "0\n"})
        for path in PROTECTED:
            for reviewer in ("Athena", None):
                with self.subTest(path=path, reviewer=reviewer):
                    self.git(self.repo, "reset", "--quiet", "--hard", base)
                    tip = self.commit({path: "changed = 1\n"})
                    self.line(tip, base, reviewer)
                    self.assert_nothing_left(self.run_push(tip), base, path, "review by Argus")

    def test_the_test_of_a_protected_file_is_protected_too(self):
        for path in PROTECTED_TESTS:
            with self.subTest(path=path):
                self.setUp()
                base = self.on_remote({"app.txt": "0\n"})
                folder = path.rsplit("/", 1)[0]
                tip = self.commit({path: "# example\n",
                                   "docs/setup.md": guide("sh tests/unit/run.sh", f"sh {folder}/run.sh"),
                                   f"{folder}/run.sh": "echo ok\n"})
                self.line(tip, base)
                self.assert_nothing_left(self.run_push(tip), base, path, "review by Argus")

    def test_a_protected_file_reviewed_by_argus_is_pushed(self):
        base = self.on_remote({"app.txt": "0\n"})
        tip = self.commit({"tools/install_sheets.py": "changed = 1\n"})
        self.line(tip, base, "Argus")
        done = self.run_push(tip)
        self.assertEqual(done.returncode, 0, done.all)
        self.assertEqual(self.remote_main(), tip)

    def test_an_empty_list_of_protected_files_keeps_the_built_in_list(self):
        self.lay(protected_files=[])
        base = self.on_remote({"app.txt": "0\n"})
        tip = self.commit({"tools/publish_release.py": "changed = 1\n"})
        self.line(tip, base)
        self.assert_nothing_left(self.run_push(tip), base, "tools/publish_release.py", "review by Argus")

    def test_a_file_added_by_the_setting_is_protected(self):
        self.lay(protected_files=["app.txt"])
        base = self.on_remote({"app.txt": "0\n"})
        tip = self.commit({"app.txt": "1\n"})
        self.line(tip, base)
        self.assert_nothing_left(self.run_push(tip), base, "app.txt", "review by Argus")

    def test_every_other_file_of_the_table_of_the_design_needs_argus(self):
        for path in ALSO_PROTECTED:
            with self.subTest(path=path):
                self.setUp()
                base = self.on_remote({"app.txt": "0\n"})
                tip = self.commit({path: "changed = 1\n"})
                self.line(tip, base, "Athena")
                self.assert_nothing_left(self.run_push(tip), base, path, "review by Argus")

    def test_the_tests_of_the_other_protected_files_need_argus_too(self):
        for path in ALSO_PROTECTED_TESTS:
            with self.subTest(path=path):
                self.setUp()
                base = self.on_remote({"app.txt": "0\n"})
                folder = path.rsplit("/", 1)[0]
                tip = self.commit({path: "# example\n",
                                   "docs/setup.md": guide("sh tests/unit/run.sh", f"sh {folder}/run.sh"),
                                   f"{folder}/run.sh": "echo ok\n"})
                self.line(tip, base)
                self.assert_nothing_left(self.run_push(tip), base, path, "review by Argus")

    # --- A suite that leaves the guide ---

    def guide_change(self, *commands, reviewer=None, **more):
        """A reviewed commit whose guide lists `commands` instead of one per name of SUITES; returns (base, tip)."""
        base = self.laid_suites()
        tip = self.commit({"docs/setup.md": guide(*commands) + more.get("after", "")})
        self.line(tip, base, reviewer)
        return base, tip

    def listed(self, *without):
        return [c for c in ("sh tests/unit/run.sh", *(f"sh tests/{name}/run.sh" for name in SUITES)) if c not in without]

    def test_a_suite_removed_from_the_guide_needs_argus_and_the_command_is_named(self):
        for reviewer in ("Athena", None):
            with self.subTest(reviewer=reviewer):
                self.setUp()
                base, tip = self.guide_change(*self.listed(REMOVED), reviewer=reviewer)
                self.assert_nothing_left(self.run_push(tip), base, REMOVED, "review by Argus")

    def test_a_command_of_the_guide_that_changes_needs_argus(self):
        base, tip = self.guide_change(*self.listed(REMOVED), "sh tests/other/run.sh quick")
        self.assert_nothing_left(self.run_push(tip), base, REMOVED, "review by Argus")

    def test_a_suite_removed_from_the_guide_and_reviewed_by_argus_is_pushed(self):
        base, tip = self.guide_change(*self.listed(REMOVED), reviewer="Argus")
        done = self.run_push(tip)
        self.assertEqual(done.returncode, 0, done.all)
        self.assertEqual(self.remote_main(), tip)

    def test_a_suite_added_to_the_guide_or_other_text_needs_no_argus(self):
        for commands, after in ((self.listed() + ["sh tests/unit/run.sh again"], ""), (self.listed(), "\nMore words.\n")):
            with self.subTest(commands=len(commands), after=after):
                self.setUp()
                base, tip = self.guide_change(*commands, after=after)
                done = self.run_push(tip)
                self.assertEqual(done.returncode, 0, done.all)
                self.assertEqual(self.remote_main(), tip)


if __name__ == "__main__":
    unittest.main()
