"""The publication command after the push of main: installed version, tag, release page, local main, second call.

    python3 -I -B -m unittest discover -s tests/push_workshop -q

Throwaway repositories with their hooks left in place, a fake remote, a fake gh and a fake Keychain: see fake_programs.py.
"""
import datetime
import signal
import subprocess
import sys
import time
import unittest
from unittest import mock

from test_push_workshop import PushCase, REAL_GIT, REMOTE, guide, versions
import push_workshop  # noqa: E402  (tools/ is on the path once the module above is imported)


class Publication(PushCase):
    def setUp(self):
        super().setUp()
        self.tag = "v0.2.0"

    def releases(self):
        return self.read_world().get("releases", {})

    def read_world(self):
        import json
        return json.loads((self.fakes / "world.json").read_text(encoding="utf-8"))

    def change_world(self, **changes):
        self.world = dict(self.read_world(), **changes)
        self.save_world()

    def installed_version(self, commit):
        return self.tmp / "versions" / commit

    def expected_tag(self, commit, number):
        """The annotated tag that depends only on the commit: its name as message, its committer as tagger."""
        who = self.git(self.repo, "log", "-1", "--date=raw", "--format=%cn <%ce> %cd", commit)
        body = f"object {commit}\ntype commit\ntag v{number}\ntagger {who}\n\nv{number}\n"
        done = subprocess.run([REAL_GIT, "-C", str(self.repo), "hash-object", "-t", "tag", "--stdin"], input=body,
                              capture_output=True, encoding="utf-8", check=True)
        return done.stdout.strip()

    def target(self, repository, tag):
        return self.git(repository, "rev-parse", f"refs/tags/{tag}^{{commit}}")

    def nothing_after_main(self, commit):
        self.assertEqual(self.remote_tags(), {})
        self.assertEqual(self.releases(), {})

    def publish(self, commit=None, code=0, *texts):
        done = self.run_push(commit or self.tip)
        self.expect(done, code, *texts)
        return done

    def refused_before_push(self, *texts, commit=None):
        done = self.run_push(commit or self.tip)
        self.refused(done, *texts)
        self.assertEqual(self.remote_main(), self.base)
        self.assertEqual(self.releases(), self.world.get("releases", {}))
        return done


class Tag(Publication):
    def test_new_version_main_read_back_then_installed_then_tagged(self):
        self.publish()
        self.assertEqual(self.remote_main(), self.tip)
        self.assertEqual((self.installed_version(self.tip) / "VERSION").read_text(), "0.2.0\n")
        listed = self.git(self.repo, "ls-tree", "-r", "--name-only", self.tip).splitlines()
        found = sorted(str(p.relative_to(self.installed_version(self.tip)))
                       for p in self.installed_version(self.tip).rglob("*") if p.is_file())
        self.assertEqual(found, sorted(listed))
        self.assertEqual(self.remote_tags(), {self.tag: self.expected_tag(self.tip, "0.2.0")})
        self.assertEqual(self.target(self.remote, self.tag), self.tip)
        pushed = [c["argv"][-1] for c in self.calls("git", "push") if "--dry-run" not in c["argv"]]
        self.assertEqual(len(pushed), 2)
        self.assertTrue(pushed[0].endswith(":refs/heads/main") and pushed[1].endswith("refs/tags/v0.2.0"), pushed)
        for call in self.calls("git", "push"):
            self.assertFalse([a for a in call["argv"] if a.startswith("--force") or a == "-f" or a.startswith("+")])
        self.assertEqual(self.git(self.repo, "for-each-ref", "refs/tags"), "")   # not created in the workshop repository

    def test_installation_failed_no_tag_and_code_99(self):
        (self.tmp / "versions").write_text("a file in place of the folder", encoding="utf-8")
        self.publish(None, 99, "published, incomplete", "missing", "(code 99)")
        self.assertEqual(self.remote_main(), self.tip)
        self.nothing_after_main(self.tip)

    def test_key_is_unloaded_while_the_installation_runs_a_file_of_the_commit(self):
        mark = self.tmp / "installation-saw"
        probe = ("import json, os\n"
                 "from pathlib import Path\n"
                 f"_alive = []\nfor _line in Path({str(self.fakes / 'calls.jsonl')!r}).read_text().splitlines():\n"
                 "    _call = json.loads(_line)\n"
                 "    if _call['program'] == 'ssh-agent':\n"
                 "        try:\n"
                 "            os.kill(_call['pid'], 0)\n"
                 "            _alive.append(_call['pid'])\n"
                 "        except ProcessLookupError:\n"
                 "            pass\n"
                 f"Path({str(mark)!r}).write_text(json.dumps([\n"
                 "    'SSH_AUTH_SOCK' in os.environ or 'GIT_SSH_COMMAND' in os.environ, bool(_alive)]))\n")
        future = "from __future__ import annotations\n"
        source = (self.repo / "tools" / "install_version.py").read_text(encoding="utf-8")
        self.assertIn(future, source)
        tip = self.commit({"tools/install_version.py": source.replace(future, future + probe, 1)})
        self.review(tip, self.base)
        self.publish(tip)
        self.assertEqual(mark.read_text(), "[false, false]")

    def test_installed_version_that_differs_from_the_commit_stops_before_the_tag(self):
        folder = self.installed_version(self.tip)
        folder.mkdir(parents=True)
        (folder / "VERSION").write_text("another content\n", encoding="utf-8")
        self.publish(None, 99, "published, incomplete")
        self.nothing_after_main(self.tip)

    def test_tag_on_another_commit_on_the_remote_pushes_nothing(self):
        self.git(self.remote, "update-ref", f"refs/tags/{self.tag}", self.base)
        done = self.refused_before_push(self.tag, self.base[:7], self.tip[:7])
        self.assertEqual(self.remote_tags(), {self.tag: self.base}, done.all)

    def test_tag_on_another_commit_in_the_workshop_repository_pushes_nothing(self):
        self.git(self.repo, "tag", self.tag, self.base)
        self.refused_before_push(self.tag, self.base[:7], self.tip[:7])

    def test_tag_already_on_this_commit_with_the_same_object_is_kept(self):
        self.publish()
        before = self.remote_tags()
        self.publish()
        self.assertEqual(self.remote_tags(), before)
        self.assertEqual(len([c for c in self.calls("git", "push") if c["argv"][-1].endswith(f"refs/tags/{self.tag}")]), 1)

    def test_tag_on_this_commit_with_another_object_is_kept_and_warned(self):
        self.git(self.repo, "update-ref", "refs/heads/release", self.tip)
        self.git(self.remote, "fetch", "--quiet", "--no-tags", str(self.repo), "release")
        self.git(self.remote, "tag", "-a", "-m", "made by hand", self.tag, self.tip)
        before = self.remote_tags()
        done = self.publish()
        self.assertEqual(self.remote_tags(), before)
        self.assertEqual(len([line for line in done.all.splitlines() if self.tag in line and "admit" in line]), 1, done.all)

    def test_tag_push_reported_as_successful_but_absent_on_the_remote_gives_99_and_no_page(self):
        self.change_world(tag_push="lie")
        self.publish(None, 99, "the tag was not read back on the remote")
        self.assertEqual(self.remote_main(), self.tip)
        self.nothing_after_main(self.tip)
        self.assertEqual([c for c in self.calls("gh") if "create" in c["argv"]], [])

    def test_version_badly_written_is_refused_before_any_push(self):
        tip = self.commit({"VERSION": "2.4\n"})
        self.review(tip, self.base)
        self.refused_before_push("VERSION", commit=tip)

    def test_remote_main_moved_no_tag_and_no_page(self):
        self.change_world(push="lie")
        done = self.run_push(self.tip)
        self.assertNotEqual(done.returncode, 0, done.all)
        self.nothing_after_main(self.tip)
        self.assertEqual([c for c in self.calls("gh") if "create" in c["argv"]], [])

    def test_trial_says_the_three_effects_and_changes_none(self):
        self.git(self.repo, "update-ref", "refs/heads/release", self.tip)
        self.git(self.repo, "reset", "--quiet", "--hard", self.base)
        done = self.run_push("--check", self.tip)
        self.expect(done, 0, self.tag, "release", "main", "CHECK OK")
        self.assertEqual(self.remote_main(), self.base)
        self.nothing_after_main(self.tip)
        self.assertEqual(self.git(self.repo, "rev-parse", "main"), self.base)
        self.assertFalse(self.installed_version(self.tip).exists())
        self.assertTrue([c for c in self.calls("git", "push") if "--dry-run" in c["argv"]], "no push rehearsal")


class ReleasePage(Publication):
    def test_page_created_with_the_entry_of_that_version_only(self):
        self.publish()
        self.assertEqual(list(self.releases()), [self.tag])
        page = self.releases()[self.tag]
        self.assertEqual((page["title"], page["repo"], page["verified"]), (self.tag, "fake/private", True))
        self.assertIn("note of 0.2.0", page["notes"])
        self.assertNotIn("note of 0.1.0", page["notes"])
        self.assertNotIn("note of 0.3.0", page["notes"])

    def test_page_already_there_is_unchanged(self):
        page = {self.tag: {"title": "mine", "notes": "mine", "repo": "fake/private", "verified": True}}
        self.change_world(releases=page)
        self.publish()
        self.assertEqual(self.releases(), page)

    def page(self, **changes):
        """The page of v0.2.0 as the command would have created it, with changes, already there before the publication."""
        page = {self.tag: {"title": "v0.2.0", "notes": "## Version 0.2.0 (invented)\n\n- note of 0.2.0\n", "draft": False,
                           "repo": "fake/private", "verified": True, **changes}}
        self.change_world(releases=page)
        return page

    def page_warnings(self, done):
        return [line for line in done.all.splitlines() if "warning" in line and "release page" in line]

    def test_page_already_there_with_other_notes_is_warned_and_unchanged(self):
        page = self.page(notes="mine")
        done = self.publish()
        self.assertEqual(self.page_warnings(done), ["push_workshop: warning: release page v0.2.0 differs: notes"], done.all)
        self.assertEqual(self.releases(), page)

    def test_draft_with_another_title_is_warned_by_the_trial_and_unchanged(self):
        page = self.page(title="mine", draft=True)
        done = self.run_push("--check", self.tip)
        self.expect(done, 0, "CHECK OK")
        self.assertEqual(self.page_warnings(done), ["push_workshop: warning: release page v0.2.0 differs: draft, title"], done.all)
        self.assertEqual(self.releases(), page)
        self.assertEqual(self.remote_main(), self.base)

    def test_page_that_differs_only_by_line_ends_and_a_final_blank_line_is_not_warned(self):
        page = self.page(notes="## Version 0.2.0 (invented)\r\n\r\n- note of 0.2.0\r\n\r\n")
        done = self.publish()
        self.assertEqual(self.page_warnings(done), [], done.all)
        self.assertEqual(self.releases(), page)

    def test_page_absent_is_created_without_a_warning(self):
        done = self.publish()
        self.assertEqual(self.page_warnings(done), [], done.all)
        self.assertEqual(self.releases()[self.tag]["notes"], "## Version 0.2.0 (invented)\n\n- note of 0.2.0\n")

    def test_version_without_notes_is_refused_before_any_push(self):
        tip = self.commit({"docs/versions.md": versions("0.1.0")})
        self.review(tip, self.base)
        self.refused_before_push("versions.md", commit=tip)

    def test_release_service_down_at_creation_leaves_main_install_and_tag(self):
        self.change_world(gh="no create")
        self.publish(None, 99, "published, incomplete", "(code 99)")
        self.assertEqual(self.remote_main(), self.tip)
        self.assertTrue(self.installed_version(self.tip).is_dir())
        self.assertEqual(list(self.remote_tags()), [self.tag])
        self.assertEqual(self.releases(), {})

    def test_interruption_after_the_read_back_of_main_gives_99(self):
        self.change_world(gh="hang create")
        child = subprocess.Popen([sys.executable, "-I", "-B", str(self.installed / "push_workshop.py"), self.tip],
                                 env=self.environment(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8")
        self.addCleanup(child.kill)
        for _ in range(600):
            if (self.fakes / "hanging").exists():
                break
            time.sleep(0.05)
        self.assertTrue((self.fakes / "hanging").exists(), "the page was never being created")
        child.send_signal(signal.SIGTERM)
        output = child.communicate(timeout=90)[0]
        self.assertEqual(child.returncode, 99, output)
        self.assertEqual(self.remote_main(), self.tip)
        self.assert_agent_stopped()

    def test_git_never_receives_the_gh_login(self):
        self.expect(self.run_push(self.tip, env={"GH_TOKEN": "INVENTEDTOKEN", "GITHUB_TOKEN": "INVENTEDTOKEN"}), 0)
        calls = self.calls("git")
        self.assertTrue(calls)
        self.assertEqual([c["argv"] for c in calls if c["token"]], [])
        self.assertEqual([c["argv"] for c in calls
                          if any("git-credential" in a or "gh auth" in a or "INVENTEDTOKEN" in a for a in c["argv"])], [])

    def test_release_service_unreadable_before_the_push(self):
        self.change_world(gh="down")
        self.refused_before_push()
        self.nothing_after_main(self.tip)

    def test_gh_gets_neither_the_key_nor_an_agent_and_git_no_gh_login(self):
        self.publish()
        calls = self.calls("gh")
        self.assertTrue(calls)
        self.assertEqual({(c["agent"], c["agent_alive"]) for c in calls}, {(False, False)})
        self.assertNotIn("auth", [c["argv"][0] for c in calls])
        self.assertEqual([c for c in calls if "token" in c["argv"]], [])
        self.assert_agent_stopped()


class LocalFolder(Publication):
    """The workshop folder is on main, two commits behind the published one, which changes README.md and adds notes/draft.md.

    `start` is the commit in between: it holds README.md, tracked, as the published commit then changes it."""

    def setUp(self):
        super().setUp()
        self.start = self.commit({"README.md": "first\n"})
        self.published = self.commit({"README.md": "published\n", "notes/draft.md": "published draft\n"})
        self.review(self.published, self.base)
        self.git(self.repo, "update-ref", "refs/heads/release", self.published)
        self.git(self.repo, "reset", "--quiet", "--hard", self.tip)

    def head(self, ref="main"):
        return self.git(self.repo, "rev-parse", ref)

    def status(self):
        done = subprocess.run([REAL_GIT, "-C", str(self.repo), "status", "--porcelain"], capture_output=True, encoding="utf-8")
        return done.stdout.splitlines()

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def read(self, name):
        return (self.repo / name).read_text(encoding="utf-8")

    def stopped(self, *texts):
        """Published, but the local main stays: code 99, nothing undone."""
        before = self.head()
        done = self.publish(self.published, 99, "published, incomplete", *texts)
        self.assertEqual(self.head(), before)
        self.assertEqual(self.remote_main(), self.published)
        self.assertEqual(list(self.releases()), [self.tag])
        return done

    def hook(self, name, body):
        path = self.repo / ".git" / "hooks" / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        path.chmod(0o755)


class LocalMain(LocalFolder):
    def test_clean_folder_behind_moves_forward(self):
        self.publish(self.published)
        self.assertEqual(self.head(), self.published)
        self.assertEqual(self.read("README.md"), "published\n")
        self.assertEqual(self.status(), [])

    def test_local_main_already_there(self):
        self.git(self.repo, "reset", "--quiet", "--hard", self.published)
        self.publish(self.published)
        self.assertEqual(self.head(), self.published)

    def test_local_main_ahead_is_unchanged_and_the_command_succeeds(self):
        self.git(self.repo, "reset", "--quiet", "--hard", self.published)
        self.write("local.txt", "local\n")
        self.git(self.repo, "add", "local.txt")
        self.git(self.repo, "commit", "--quiet", "-m", "one commit more")
        ahead = self.head()
        self.publish(self.published)
        self.assertEqual(self.head(), ahead)
        self.assertEqual(self.status(), [])
        self.assertEqual(self.remote_main(), self.published)
        self.assertEqual(list(self.releases()), [self.tag])

    def test_uncommitted_work_on_a_file_of_the_commit_stops_the_advance(self):
        self.git(self.repo, "reset", "--quiet", "--hard", self.start)
        self.write("README.md", "my work\n")
        self.stopped()
        self.assertEqual(self.read("README.md"), "my work\n")

    def test_staged_work_on_a_file_of_the_commit_stops_the_advance(self):
        self.git(self.repo, "reset", "--quiet", "--hard", self.start)
        self.write("README.md", "my work\n")
        self.git(self.repo, "add", "README.md")
        self.stopped()
        self.assertEqual(self.status(), ["M  README.md"])

    def behind_with_readme(self):
        """The folder holds a tracked README.md that the published commit does not touch."""
        start = self.published
        self.git(self.repo, "reset", "--quiet", "--hard", start)
        self.published = self.commit({"other.txt": "new\n"})
        self.review(self.published, self.base)
        self.git(self.repo, "update-ref", "refs/heads/release", self.published)
        self.git(self.repo, "reset", "--quiet", "--hard", start)

    def test_changed_file_outside_the_commit_moves_main_and_keeps_the_change(self):
        self.behind_with_readme()
        self.write("README.md", "my work\n")
        self.publish(self.published)
        self.assertEqual(self.head(), self.published)
        self.assertEqual(self.status(), [" M README.md"])
        self.assertEqual(self.read("README.md"), "my work\n")

    def test_staged_file_outside_the_commit_moves_main_and_keeps_it_staged(self):
        self.behind_with_readme()
        self.write("README.md", "my work\n")
        self.git(self.repo, "add", "README.md")
        self.publish(self.published)
        self.assertEqual(self.head(), self.published)
        self.assertEqual(self.status(), ["M  README.md"])

    def test_untracked_file_is_left_as_it_is(self):
        self.write("mine/draft.md", "my draft\n")
        self.publish(self.published)
        self.assertEqual(self.head(), self.published)
        self.assertEqual(self.read("mine/draft.md"), "my draft\n")

    def test_untracked_file_in_the_way_stops_the_advance(self):
        self.write("notes/draft.md", "my draft\n")
        self.stopped()
        self.assertEqual(self.read("notes/draft.md"), "my draft\n")

    def test_hook_of_the_folder_that_refuses_is_named_and_not_bypassed(self):
        self.hook("reference-transaction", 'if [ "$1" = prepared ] && grep -q " refs/heads/main$"; then\n'
                                           '  echo "invented hook refusal" >&2\n  exit 1\nfi\n')
        self.stopped("hook")

    def test_hook_of_the_folder_runs_and_sees_the_session(self):
        mark = self.tmp / "hook-saw"
        self.hook("post-merge", f"printf %s \"${{CLAUDECODE:-unset}}\" > '{mark}'\n")
        self.expect(self.run_push(self.published, env={"CLAUDECODE": "1"}), 0)
        self.assertEqual(mark.read_text(), "1")

    def test_diverged_local_main_is_unchanged_and_both_commits_named(self):
        self.write("local.txt", "local\n")
        self.git(self.repo, "add", "local.txt")
        self.git(self.repo, "commit", "--quiet", "-m", "local only")
        local = self.head()
        self.stopped(local[:7], self.published[:7])

    def test_folder_on_another_branch_moves_neither_branch(self):
        self.git(self.repo, "checkout", "--quiet", "-b", "feat/labels")
        self.stopped("branch")
        self.assertEqual(self.head("feat/labels"), self.tip)

    def test_no_reference_disappears_and_no_commit_leaves_the_local_main(self):
        """The property, over the states of the folder above."""
        states = {"clean": lambda: None, "dirty": lambda: self.write("README.md", "x\n"),
                  "diverged": lambda: (self.write("local.txt", "x\n"), self.git(self.repo, "add", "local.txt"),
                                       self.git(self.repo, "commit", "--quiet", "-m", "local")),
                  "another branch": lambda: self.git(self.repo, "checkout", "--quiet", "-b", "feat/x")}
        self.git(self.repo, "tag", "v0.0.1", self.base)
        for name, prepare in states.items():
            with self.subTest(state=name):
                self.git(self.repo, "checkout", "--quiet", "-f", "main")
                self.git(self.repo, "reset", "--quiet", "--hard", self.start)
                prepare()
                main = self.head()
                names = set(self.git(self.repo, "for-each-ref", "--format=%(refname)").split())
                self.run_push(self.published)
                self.assertLessEqual(names, set(self.git(self.repo, "for-each-ref", "--format=%(refname)").split()))
                self.git(self.repo, "merge-base", "--is-ancestor", main, "main")   # fails the test unless true
                self.assertEqual(self.head("v0.0.1"), self.base)


class MergeSettings(LocalFolder):
    """The advance alone, in this process: the home of the account is a throwaway one (the real one is never read or written)."""

    def test_autostash_of_the_account_does_not_replace_the_refusal_of_git(self):
        self.git(self.repo, "reset", "--quiet", "--hard", self.start)
        self.write("README.md", "my work\n")
        home, work = self.tmp / "account", self.tmp / "advance"
        home.mkdir()
        work.mkdir()
        (home / ".gitconfig").write_text("[merge]\n\tautoStash = true\n[user]\n\tname = Author\n\temail = masked@example.invalid\n",
                                         encoding="utf-8")
        run = push_workshop.Run(work, self.settings(programs={"git": REAL_GIT}), work)
        with mock.patch.object(push_workshop, "account_home", return_value=str(home)):
            with self.assertRaises(push_workshop.Stop) as stopped:
                run.advance(self.published)
        self.assertEqual(stopped.exception.code, 99)
        self.assertEqual(self.head(), self.start)
        self.assertEqual(self.read("README.md"), "my work\n")
        self.assertEqual(self.git(self.repo, "stash", "list"), "")


class Trial(LocalFolder):
    def said_of_local_main(self):
        done = self.run_push("--check", self.published)
        self.expect(done, 0, "CHECK OK")
        lines = [line for line in done.all.splitlines() if "local main" in line]
        self.assertEqual(len(lines), 1, done.all)
        return lines[0]

    def test_trial_does_not_announce_an_advance_that_would_not_happen(self):
        states = {
            "already on the commit": lambda: self.git(self.repo, "reset", "--quiet", "--hard", self.published),
            "diverged": lambda: (self.write("local.txt", "x\n"), self.git(self.repo, "add", "local.txt"),
                                 self.git(self.repo, "commit", "--quiet", "-m", "local")),
            "another branch": lambda: self.git(self.repo, "checkout", "--quiet", "-b", "feat/x"),
        }
        for name, prepare in states.items():
            with self.subTest(state=name):
                self.git(self.repo, "checkout", "--quiet", "-f", "main")
                self.git(self.repo, "reset", "--quiet", "--hard", self.tip)
                prepare()
                self.assertNotIn("would move forward", self.said_of_local_main())


class OwnTags(Publication):
    def next_version(self, number="0.3.0"):
        later = self.commit({"VERSION": f"{number}\n"})
        self.review(later, self.remote_main(), name="later.md")
        return later

    def test_next_version_accepts_the_tag_of_the_previous_one_with_the_same_copy(self):
        self.publish()
        later = self.next_version()
        self.publish(later)
        self.assertEqual(sorted(self.remote_tags()), ["v0.2.0", "v0.3.0"])

    def test_tag_created_by_someone_else_pushes_nothing(self):
        self.publish()
        self.git(self.remote, "tag", "-a", "-m", "not ours", "v0.2.1", self.tip)
        later = self.next_version()
        done = self.run_push(later)
        self.expect(done, 95, "v0.2.1")
        self.assertEqual(self.remote_main(), self.tip)

    def test_tag_of_the_command_moved_since_pushes_nothing(self):
        self.publish()
        self.git(self.remote, "tag", "-f", "-a", "-m", "v0.2.0", "v0.2.0", self.base)
        later = self.next_version()
        self.expect(self.run_push(later), 95, "v0.2.0")
        self.assertEqual(self.remote_main(), self.tip)

    def test_address_of_another_repository_is_an_argument_refused_and_contacts_nothing(self):
        for args in ([REMOTE.replace("private", "other"), self.tip], ["https://fake/other.git"]):
            with self.subTest(args=args):
                self.refused(self.run_push(*args), "argument refused", code=96)
        self.assertEqual(self.calls(), [])

    def test_key_missing_nothing_pushed_and_the_account_login_is_not_tried(self):
        self.change_world(key="absent")
        self.refused_before_push("access missing or withdrawn")
        self.assertEqual([c for c in self.calls("gh") if "create" in c["argv"] or "auth" in c["argv"]], [])
        self.assertEqual(self.calls("git", "push"), [])


class Suites(Publication):
    def test_suite_removed_from_the_guide_still_runs_and_refuses(self):
        self.lay(command="echo labels red; exit 1")
        tip = self.commit({"docs/setup.md": guide("sh tests/other/run.sh"), "tests/other/run.sh": "echo ok\n"})
        self.review(tip, self.base)
        self.refused_before_push("labels red", commit=tip)

    def test_suite_added_by_the_version_runs_without_a_new_laying(self):
        tip = self.commit({"docs/setup.md": guide("sh tests/unit/run.sh", "sh tests/prices/run.sh"),
                           "tests/prices/run.sh": "echo prices red\nexit 1\n"})
        self.review(tip, self.base)
        self.refused_before_push("prices red", commit=tip)

    def test_empty_section_or_command_without_a_folder_under_tests_is_refused(self):
        empty = "# Setup\n\n## Test Oarcrew itself (from its clone)\n\n## Next\n"
        for text in (empty, guide("echo hello")):
            with self.subTest(text=text):
                tip = self.commit({"docs/setup.md": text})
                self.review(tip, self.base)
                self.refused_before_push(commit=tip)


class LoosenedTests(Publication):
    TEST = ("import unittest\n\n\nclass Price(unittest.TestCase):\n    def test_zero_is_refused(self):\n"
            "        self.assertTrue(True)\n")

    def test_removed_test_that_no_review_names_refuses_and_named_it_is_published(self):
        base = self.commit({"tests/unit/test_price.py": self.TEST})
        self.git(self.remote, "fetch", "--quiet", "--no-tags", str(self.repo), "main")
        self.git(self.remote, "update-ref", "refs/heads/main", base)
        (self.repo / "tests" / "unit" / "test_price.py").unlink()
        tip = self.commit({})
        self.review(tip, base)
        done = self.run_push(tip)
        self.refused(done, "tests/unit/test_price.py::Price.test_zero_is_refused")
        self.assertEqual(self.remote_main(), base)
        with open(self.reviews / "review.md", "a", encoding="utf-8") as review:
            review.write("tests/unit/test_price.py::Price.test_zero_is_refused : accepted, invented reason\n")
        self.publish(tip)
        self.assertEqual(self.remote_main(), tip)


class SecondCall(Publication):
    def test_cut_after_the_push_of_main_completes_without_pushing_main_again(self):
        blocker = self.tmp / "versions"
        blocker.write_text("in the way", encoding="utf-8")
        self.git(self.repo, "update-ref", "refs/heads/release", self.tip)
        self.git(self.repo, "reset", "--quiet", "--hard", self.base)
        self.publish(None, 99)
        blocker.unlink()
        self.publish()
        self.assertEqual(len(self.main_pushes()), 1)
        self.assertTrue(self.installed_version(self.tip).is_dir())
        self.assertEqual(list(self.remote_tags()), [self.tag])
        self.assertEqual(list(self.releases()), [self.tag])
        self.assertEqual(self.git(self.repo, "rev-parse", "main"), self.tip)

    def test_cut_after_the_tag_keeps_the_tag_and_does_the_rest(self):
        self.change_world(gh="no create")
        self.publish(None, 99)
        before = self.remote_tags()
        self.change_world(gh="ok")
        self.publish()
        self.assertEqual(self.remote_tags(), before)
        self.assertEqual(list(self.releases()), [self.tag])
        self.assertEqual(len([c for c in self.calls("git", "push") if c["argv"][-1].endswith(f"refs/tags/{self.tag}")]), 1)

    def test_everything_already_done_says_so_and_changes_nothing(self):
        self.publish()
        pushes = len(self.calls("git", "push"))
        done = self.publish()
        self.assertIn("already", done.all)
        self.assertEqual(len(self.calls("git", "push")), pushes)
        self.assertEqual(len([c for c in self.calls("gh") if "create" in c["argv"]]), 1)


class LaidSettings(Publication):
    """What the replaced scripts guaranteed, turned into settings (design, "Settings")."""

    def test_quiet_hours_refuse_the_publication(self):
        hour = datetime.datetime.now().hour
        self.lay(quiet_hours={"from": f"{(hour - 1) % 24:02d}:00", "to": f"{(hour + 2) % 24:02d}:00"})
        self.refused_before_push("quiet")

    def test_machine_not_free_refuses_and_absent_command_says_not_checked(self):
        self.lay(free_command=["/usr/bin/false"], controls=[self.fakes / "scan", "/usr/bin/false"])
        self.refused_before_push("machine")
        self.lay()
        self.assertIn("machine not checked", self.publish().all)

    def test_quiet_hours_that_begin_while_the_suites_run_push_nothing(self):
        while not 46 <= datetime.datetime.now().second <= 50:   # the next minute boundary is then about 12 s away
            time.sleep(0.2)
        start = datetime.datetime.now().replace(second=0, microsecond=0) + datetime.timedelta(minutes=1)
        ran = self.tmp / "suite-ran"
        self.lay(command=f"touch '{ran}'; while [ \"$(date +%H:%M)\" != {start:%H:%M} ]; do sleep 1; done; echo done",
                 quiet_hours={"from": f"{start:%H:%M}", "to": f"{start + datetime.timedelta(hours=2):%H:%M}"})
        self.refused_before_push("quiet")
        self.assertTrue(ran.exists(), "refused before the suites: the case was not exercised")

    def test_required_file_absent_from_the_commit_refuses(self):
        self.lay(required_files=["LICENSE"])
        self.refused_before_push("LICENSE")


if __name__ == "__main__":
    unittest.main()
