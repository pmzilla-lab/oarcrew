"""Argus round 2 on the present check, carried: refusals for N1 to N9.

N1 goes through the laid hook. Invented names only, throwaway repositories.
"""

import base64
import hashlib
import json
import subprocess
import unittest
import zlib

import test_check_names as cn
import test_pre_push as hooktests
from nc_case import WORDS_FILE

HOOK_MARK = cn.MARK + "forbidden history: "


class Real(cn.CheckCase):


    def git_bytes(self, *args, data=None):
        done = subprocess.run(["git", "-C", str(self.repo)] + list(args), input=data,
                              capture_output=True, env=self.env, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def check_refused_commit(self, sha, ref="refs/heads/main"):
        done = self.refused_any(("finding", "push input"), stdin=self.line(sha, ref))
        self.assertIn(sha[:7], done.text)


class N1CheckThatDidNotRun(cn.CheckCase):
    """Through the laid hook: an exit 0 without a check admits nothing."""

    def install(self):
        done, self.folder = self.lay()
        self.assertEqual(done.returncode, 0, done.text)
        self.script = self.folder / "check_names.py"

    def assert_push_refused(self, done):
        self.assertEqual(done.returncode, 1, "admitted: " + done.text)
        self.assertNotIn(cn.NAME.lower(), done.text.lower())

    def test_the_installed_check_admits_a_clean_push(self):
        self.install()
        self.add()
        done = self.hook_push()
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_installed_check_refuses_a_listed_name(self):
        self.install()
        self.add({"a.txt": "about %s\n" % cn.NAME})
        done = self.hook_push()
        self.assert_push_refused(done)
        self.assertIn("check-names: refused: finding", done.stderr)

    def test_an_emptied_script_refuses_the_push(self):
        self.install()
        self.add({"a.txt": "about %s\n" % cn.NAME})
        self.script.write_text("")
        self.assert_push_refused(self.hook_push())

    def test_a_script_cut_before_it_starts_the_program_refuses_the_push(self):
        self.install()
        self.add({"a.txt": "about %s\n" % cn.NAME})
        whole = self.script.read_bytes()
        self.script.write_bytes(whole[:len(whole) // 2])
        self.assert_push_refused(self.hook_push())

    def test_a_hostile_python_start_up_that_exits_0_does_not_admit_the_push(self):
        self.install()
        self.add({"a.txt": "about %s\n" % cn.NAME})
        folder = self.root / "hostile"
        folder.mkdir()
        (folder / "sitecustomize.py").write_text("import os\nos._exit(0)\n")
        self.assert_push_refused(self.hook_push(env={"PYTHONPATH": str(folder)}))


class N2NotUtf8(Real):
    def test_a_clean_accented_utf8_file_and_path_are_admitted(self):
        self.add({"café.csv": "déjà vu\n"})
        self.admitted()

    def test_a_latin_1_line_is_refused(self):
        sha = self.add({"a.csv": ("about %s\n" % cn.ACCENT).encode("latin-1")})
        self.check_refused_commit(sha)

    def test_a_latin_1_file_path_is_refused(self):
        blob = self.git_bytes("hash-object", "-w", "--stdin", data=b"plain\n").decode().strip()
        name = (cn.ACCENT + ".txt").encode("latin-1").decode("utf-8", "surrogateescape")
        self.git_bytes("update-index", "--add", "--cacheinfo", "100644", blob, name)
        self.git_bytes("commit", "-q", "-m", "change")
        self.assertIn((cn.ACCENT + ".txt").encode("latin-1"),
                      self.git_bytes("ls-tree", "-r", "-z", "HEAD"),
                      "fixture: the path is not in Latin-1")
        self.check_refused_commit(self.git(self.repo, "rev-parse", "HEAD"))

    def test_a_compressed_file_without_a_nul_byte_is_refused(self):
        # a sentence chosen so that its compressed stream holds no NUL byte
        data = zlib.compress(("about %s fékaôpzzsrkwégcèfnpdsmèycôrézmoéèzibjia\n" % cn.NAME).encode())
        self.assertNotIn(b"\x00", data, "fixture: the stream holds a NUL byte")
        self.check_refused_commit(self.add({"a.z": data}))


class N3WholeRefName(Real):
    def test_a_listed_name_in_the_middle_of_a_ref_name_is_refused(self):
        sha = self.add()
        self.refused_any(("finding", "push input"),
                         stdin=self.line(sha, "refs/%s/main" % cn.NAME.lower()))


class N4NamesJoinedByHyphenOrUnderscore(Real):
    def test_a_team_name_joined_by_a_hyphen_in_a_branch_name_is_refused(self):
        sha = self.add()
        self.refused("finding", stdin=self.line(sha, "refs/heads/feat/grumlo-quibbles"))

    def test_a_listed_name_followed_by_an_underscore_in_a_branch_name_is_refused(self):
        sha = self.add()
        self.refused("finding",
                     stdin=self.line(sha, "refs/heads/%s_fix" % cn.NAME.lower()))

    def test_a_team_name_joined_by_a_hyphen_in_a_file_path_is_refused(self):
        self.add({"docs/grumlo-quibbles.md": "plain\n"})
        self.refused("finding")

    def test_a_team_name_joined_by_a_hyphen_in_the_name_inside_a_tag_is_refused(self):
        commit = self.add()
        data = self.tag_bytes(commit).replace(b"tag v9", b"tag grumlo-quibbles")
        tag = self.raw("tag", data)
        self.refused("finding", stdin=self.line(tag, "refs/tags/v9"))


class N5SignatureForms(cn.CheckCase):
    """The signed block holds a listed word in base64: it cannot be searched."""

    FORMS = ("SIGNED MESSAGE", "PGP MESSAGE")

    def message(self, form):
        packed = base64.b64encode(cn.NAME.encode()).decode()
        return "Version 9\n-----BEGIN %s-----\n%s\n-----END %s-----\n" % (form, packed, form)

    def test_each_signature_form_in_a_tag_message_is_refused(self):
        commit = self.add()
        for form in self.FORMS:
            with self.subTest(form=form):
                tag = self.raw("tag", self.tag_bytes(commit, message=self.message(form)))
                done = self.refused_any(("finding", "push input"),
                                        stdin=self.line(tag, "refs/tags/v9"))
                self.assertIn(commit[:7], done.text)

    def test_each_signature_form_in_a_merged_tag_is_refused(self):
        for form in self.FORMS:
            with self.subTest(form=form):
                head = self.git(self.repo, "rev-parse", "HEAD")
                tag = ["object " + head, "type commit", "tag v-side",
                       "tagger " + self.who(), ""] + self.message(form).rstrip("\n").split("\n")
                sha = self.raw_commit(extra=["mergetag " + "\n ".join(tag)])
                done = self.refused_any(("finding", "push input"), stdin=self.line(sha))
                self.assertIn(sha[:7], done.text)


class N6EmptyFolder(Real):
    def mktree(self, entries):
        return self.git_bytes("mktree", data=entries).decode().strip()

    def test_an_empty_folder_with_a_listed_name_is_refused(self):
        folder = b"040000 tree %s\t%s\n" % (self.mktree(b"").encode(), cn.NAME.encode())
        inside = b"040000 tree %s\tdocs\n" % self.mktree(folder).encode()
        head = self.git(self.repo, "rev-parse", "HEAD")
        for case, entry in (("at the top", folder), ("inside a folder", inside)):
            with self.subTest(case=case):
                tree = self.mktree(self.git_bytes("ls-tree", head) + entry)
                self.check_refused_commit(
                    self.git(self.repo, "commit-tree", tree, "-p", head, "-m", "change"))


class N7DeclaredExample(Real):
    def test_a_secret_declared_as_an_example_in_the_base_is_refused(self):
        secret = cn.RealScanner.SECRET
        fingerprint = hashlib.sha256(secret.encode()).hexdigest()
        base = self.add({"tools/secret_scan_exemples.txt":
                         "docs/guide.md %s  # invented example\n" % fingerprint})
        self.settings(base=base)
        sha = self.add({"docs/guide.md": "token %s\n" % secret})
        done = self.refused("finding", stdin=self.line(sha))
        self.assertIn(sha[:7], done.text)
        self.assertNotIn(secret, done.text)


class N8LfsPointer(Real):
    def test_a_git_lfs_pointer_is_refused(self):
        sha = self.add({"data.bin": "version https://git-lfs.github.com/spec/v1\n"
                                    "oid sha256:%s\nsize 12\n" % ("0123456789abcdef" * 4)})
        self.check_refused_commit(sha)


class N9WordFileByCopy(hooktests.HookCase):
    """Through pre-push: the content of the word file never leaves, under any name."""

    def copy_of_words(self):
        return self.git(self.repo, "show", "%s:%s" % (self.words_commit, WORDS_FILE)) + "\n"

    def push_copy(self, name, removed_later=False):
        head = self.commit(self.repo, {name: self.copy_of_words()}, "notes")
        self.assertEqual(
            self.git(self.repo, "rev-parse", "HEAD:" + name),
            self.git(self.repo, "rev-parse", "%s:%s" % (self.words_commit, WORDS_FILE)),
            "fixture: not the same content")
        if removed_later:
            self.git(self.repo, "rm", "-q", name)
            self.git(self.repo, "commit", "-q", "-m", "gone")
            head = self.git(self.repo, "rev-parse", "HEAD")
        self.install()
        return self.hook(sha=head)

    def assert_word_refusal(self, done):
        self.assertEqual(done.returncode, 1, "admitted: " + done.stderr)
        self.assertIn(HOOK_MARK, done.stderr)
        self.assertIn("release-words", done.stderr)

    def test_a_copy_of_the_word_file_on_main_is_refused(self):
        self.assert_word_refusal(self.push_copy("notes.txt"))

    def test_a_copy_in_a_folder_under_another_name_is_refused(self):
        self.assert_word_refusal(self.push_copy("docs/deep/list.md"))

    def test_a_copy_removed_by_a_later_commit_is_still_refused(self):
        self.assert_word_refusal(self.push_copy("notes.txt", removed_later=True))


class CheckSettingsChangedAfterInstall(cn.CheckCase):
    """The settings decide who is admitted: the laid hook holds them as laid."""

    def test_an_admitted_identity_added_after_install_refuses_the_push(self):
        done, folder = self.lay()
        self.assertEqual(done.returncode, 0, done.text)
        stranger = {"name": "Stranger", "email": "stranger@example.invalid"}
        self.git(self.repo, "commit", "-q", "--allow-empty", "-m", "change",
                 env={"GIT_%s_%s" % (role, key.upper()): value
                      for role in ("AUTHOR", "COMMITTER") for key, value in stranger.items()})
        before = self.hook_push()
        self.assertEqual(before.returncode, 1, before.text)
        self.assertIn("check-names: refused: identity", before.stderr)
        laid = folder / "names-check.json"
        data = json.loads(laid.read_text())
        data["identities"].append(stranger)
        laid.write_text(json.dumps(data))
        done = self.hook_push()
        self.assertEqual(done.returncode, 1, "admitted: " + done.text)
        self.assertIn(cn.MARK + "laid file altered: ", done.stderr)
        self.assertIn(laid.name, done.stderr)


if __name__ == "__main__":
    unittest.main()
