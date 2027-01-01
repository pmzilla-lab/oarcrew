"""Settings outside Git, and a check that cannot run. Invented values only."""

import json
import os
import shutil
import signal
import subprocess
import time
import unittest

from nc_case import (COMMON, GIT, IDENTITIES, MARK, MODEL, NAME, PRIVATE_URL, ROOT, STRANGER,
                     STRANGER_NAME, TOOL, CheckCase, executable)

WORKSPACE = "/srv/blorvex-lab"         # does not exist
STARRED = ("labels", "identifiers", "workspace_paths", "secret_variables", "public_identity", "tolerated_line",
           "forbidden_history", "other_hooks")


class Refusals(CheckCase):
    def push_refused(self, reason, **kwargs):
        return self.refused(reason, **kwargs)

    def spy_hook(self):
        self.hook_log = self.root / "logs" / "hook.log"
        return str(executable(self.root / "bin" / "spy",
                              "open(%r, 'a').write('run\\n')\n" % str(self.hook_log)))


class KeysLeftOutOrNone(Refusals):
    def test_each_key_left_out_refuses_and_is_named(self):
        self.add()
        for key in self.default_settings():
            with self.subTest(key=key):
                self.settings(drop=(key,))
                self.push_refused("settings: " + key)

    def test_each_starred_key_takes_an_explicit_none(self):
        self.add()
        for key in STARRED:
            with self.subTest(key=key):
                self.settings(**{key: "none"})
                self.admitted()

    def test_labels_none_is_said(self):
        self.add()
        self.settings(labels="none")
        self.assertIn("labels: none", self.admitted().text)


class ValuesThatCannotBeUsed(Refusals):
    def cases(self):
        cases_entry = {"file": str(self.sources["case author"]), "key": "author"}
        return (("names", 4040), ("names", []), ("names", "none"),
                ("state_file", "state/names.json"), ("git", "~/bin/git"),
                ("identifiers", [cases_entry, cases_entry]),
                ("public_identity", {"name": "Vex Unlisted", "email": "vex@example.invalid"}),
                ("other_hooks", []), ("workspace_paths", ["/"]))

    def test_a_push_exits_1_naming_the_key_never_the_value_and_runs_no_other_hook(self):
        self.add()
        spy = self.spy_hook()
        for key, value in self.cases():
            with self.subTest(key=key, value=value):
                changes = {"other_hooks": [spy]}
                changes[key] = value
                self.settings(**changes)
                done = self.push_refused("settings: " + key)
                self.assertNotIn("4040", done.text)
                self.assertNotIn("state/names.json", done.text)
                self.assertNotIn("~/bin/git", done.text)
                self.assertFalse(self.hook_log.exists())

    def test_a_text_exits_2_naming_the_key(self):
        for key, value in self.cases():
            with self.subTest(key=key, value=value):
                self.settings(**{key: value})
                done = self.run_text("The queue is empty\n")
                self.assertEqual(done.returncode, 2, done.text)
                self.assertIn(MARK + "settings: " + key, done.stderr)


class WorkspacePaths(CheckCase):
    def fresh(self):
        self.git(self.repo, "reset", "-q", "--hard", self.base)

    def refused_unnamed(self, *paths):
        done = self.refused("finding")
        for path in paths:
            self.assertNotIn(path.lower(), done.text.lower())

    def test_a_workspace_path_is_refused_in_any_case_and_never_printed(self):
        self.settings(workspace_paths=[WORKSPACE])
        for case, files, message in (
                ("line", {"a.txt": "cd /SRV/blorvex-lab/tools\n"}, "change"),
                ("message", None, "change\n\nsee " + WORKSPACE)):
            with self.subTest(case=case):
                self.fresh()
                self.add(files, message=message)
                self.refused_unnamed(WORKSPACE)
        self.fresh()
        self.add({"a.txt": "cd /srv/other-lab\n"})
        self.admitted()

    def test_a_workspace_path_is_refused_in_an_identity(self):
        self.settings(workspace_paths=[WORKSPACE])
        self.allow(WORKSPACE)
        self.settings(workspace_paths=[WORKSPACE], identities=json.loads(
            self.settings_path.read_text())["identities"])
        self.add(env={"GIT_AUTHOR_NAME": WORKSPACE})
        self.refused_unnamed(WORKSPACE)

    def test_a_link_with_a_final_slash_is_searched_as_written_and_as_its_folder(self):
        real = self.root / "real-workspace"
        real.mkdir()
        link = self.root / "linked-workspace"
        link.symlink_to(real)
        self.settings(workspace_paths=[str(link) + "/"])
        for path in (link, real):
            with self.subTest(path=path.name):
                self.fresh()
                self.add({"a.txt": "cd %s\n" % path})
                self.refused_unnamed(str(path))

    def test_a_text_with_a_workspace_path_is_refused(self):
        self.settings(workspace_paths=[WORKSPACE])
        done = self.run_text("see %s/notes\n" % WORKSPACE)
        self.assertEqual(done.returncode, 1, done.text)
        self.assertNotIn(WORKSPACE, done.text.lower())


class TwoProjects(CheckCase):
    def test_each_project_refuses_only_its_own_list(self):
        self.settings(labels="none")
        self.add({"a.txt": NAME + "\n"})
        self.refused("finding")
        self.sources["names list"].write_text("Grumlo Quibbles\n")
        self.admitted()


class NothingRealInTheRepository(unittest.TestCase):
    def test_the_tool_the_model_and_the_tests_hold_no_real_value(self):
        self.assertTrue(TOOL.is_file(), "not written yet: %s" % TOOL)
        self.assertTrue(MODEL.is_file(), "not written yet: %s" % MODEL)
        files = [MODEL, *TOOL.parent.glob("check_names*.py"),
                 *(ROOT / "tests" / "names_check").glob("*.py")]
        # put together here so that this file does not hold them
        real = ("/Us" + "ers/", "PMZ" + "ILLA_", "PMZ" + "illa-Lab", "users.noreply." + "github.com")
        hits = [(f.name, word) for f in files for word in real
                if word in f.read_text(encoding="utf-8")]
        self.assertEqual(hits, [])


class ModelFile(CheckCase):
    def test_the_model_holds_every_key_of_the_settings(self):
        self.assertTrue(MODEL.is_file(), "not written yet: %s" % MODEL)
        model = json.loads(MODEL.read_text(encoding="utf-8"))
        self.assertEqual(sorted(model), sorted(self.default_settings()))


class SecretVariableWithASuffix(CheckCase):
    def test_the_name_with_and_without_suffix_is_searched_and_a_variable_reference_admitted(self):
        for case, text, code in (
                ("name", "ZORBLAT_DB_PASS" + "WORD=" + "kv7Q" + "p2xw", 1),
                ("suffix", 'ZORBLAT_DB_PASS' + 'WORD_READER: "kv7Q' + 'p2xw"', 1),
                ("reference", "ZORBLAT_DB_PASS" + "WORD_READER=" + "$REA" + "DER", 0)):
            with self.subTest(case=case):
                self.git(self.repo, "reset", "-q", "--hard", self.base)
                self.settings(names=[str(self.sources["names list"])], labels="none")
                self.sources["names list"].write_text("Vex Unlisted\n")
                self.add({"env.txt": text + "\n"})
                done = self.run_check()
                self.assertEqual(done.returncode, code, done.text)
                self.assertNotIn("kv7Q" + "p2xw", done.text)


class IdentifiersFromAFileAndFromAKey(CheckCase):
    def test_both_are_searched(self):
        self.sources["identifiers file"].write_text("blorvex-local\n")
        self.sources["case author"].write_text("author: Quillfox\n")
        for word in ("blorvex-local", "Quillfox"):
            with self.subTest(word=word):
                self.git(self.repo, "reset", "-q", "--hard", self.base)
                self.add({"a.txt": word + "\n"})
                self.refused("finding")


class SourcesThatCannotBeSearched(CheckCase):
    def test_identifiers_all_under_three_characters_refuse(self):
        self.add()
        self.sources["identifiers file"].write_text("zq\n")
        self.refused("identifiers file")

    def test_a_program_that_is_missing_refuses(self):
        self.add()
        self.admitted()
        self.settings(git=str(self.root / "absent-git"))
        done = self.run_check()
        self.assertEqual(done.returncode, 1, done.text)
        self.assertIn(MARK, done.stderr)

    def test_an_unforeseen_error_refuses_with_its_type_and_never_its_text(self):
        self.add()
        folder = self.root / "broken"
        folder.mkdir()
        (folder / "sitecustomize.py").write_text(
            "import subprocess\n"
            "def fail(*args, **kwargs):\n"
            "    raise ZeroDivisionError('hidden-text-4040')\n"
            "subprocess.Popen.__init__ = fail\n")
        done = self.run_check(env={"PYTHONPATH": str(folder)})
        self.assertEqual(done.returncode, 1, done.text)
        self.assertIn("ZeroDivisionError", done.text)
        self.assertNotIn("hidden-text-4040", done.text)


class AlteredLaidFiles(Refusals):
    def laid(self):
        return (("tool", self.tool / "check_names.py"), ("settings", self.settings_path),
                ("common words", self.common_path))

    def alter(self, path):
        saved = path.read_bytes()
        path.write_bytes(saved + (b"#" if path.suffix == ".py" else b" "))
        self.addCleanup(path.write_bytes, saved)
        return saved

    def test_a_push_names_the_file_and_runs_no_check(self):
        self.add()
        spy = self.spy_hook()
        self.settings(other_hooks=[spy])
        self.arm()
        for case, path in self.laid():
            with self.subTest(case=case):
                saved = self.alter(path)
                done = self.run_check(arm=False)
                path.write_bytes(saved)
                self.assertEqual(done.returncode, 1, done.text)
                self.assertIn(MARK + "laid file altered: ", done.stderr)
                self.assertIn(path.name, done.stderr)
                self.assertFalse(self.hook_log.exists())

    def test_every_other_command_exits_2_and_writes_nothing(self):
        tip = self.add()
        self.result_path.write_text('{"status": "clean"}')
        self.arm()
        for case, path in self.laid():
            saved = self.alter(path)
            before = (self.state_path.read_bytes(), self.result_path.read_bytes())
            runs = (
                ("count", lambda: self.author(["count"], arm=False)),
                ("unsearched", lambda: self.author(["unsearched"], arm=False)),
                ("accept", lambda: self.author(["accept", str(self.public), tip], arm=False)),
                ("replay", lambda: self.tool_run(["replay"], arm=False)),
                ("text", lambda: self.run_text("plain\n", arm=False)),
                ("range", lambda: self.tool_run(
                    [tip, "--repo", str(self.repo), "--json"], arm=False)))
            for command, run in runs:
                with self.subTest(case=case, command=command):
                    done = run()
                    self.assertEqual(done.returncode, 2, done.text)
                    self.assertIn(MARK + "laid file altered: ", done.text)
                    self.assertEqual(
                        (self.state_path.read_bytes(), self.result_path.read_bytes()), before)
            path.write_bytes(saved)


class MissingFingerprintsOrLaidFile(Refusals):
    """Missing is refused like altered: a check that trusts only the entries it finds is not one."""

    def forget(self, name):
        path = self.tool / "fingerprints.json"
        recorded = json.loads(path.read_text())
        entry = str(self.settings_path if name == "settings" else self.tool / name)
        del recorded["files"][entry]          # KeyError: the fixture, not the tool, is wrong
        path.write_text(json.dumps(recorded))

    def no_fingerprint_file(self):
        (self.tool / "fingerprints.json").unlink()

    def empty_fingerprints(self):
        (self.tool / "fingerprints.json").write_text('{"files": {}}')

    def settings_edited_and_forgotten(self):
        data = json.loads(self.settings_path.read_text())
        data["identities"] = IDENTITIES + [{"name": STRANGER_NAME, "email": STRANGER}]
        self.settings_path.write_text(json.dumps(data))
        self.forget("settings")

    def tool_edited_and_forgotten(self):
        path = self.tool / "check_names.py"
        path.write_bytes(path.read_bytes() + b"#")
        self.forget("check_names.py")

    def common_words_deleted(self):
        self.common_path.unlink()

    def damages(self):
        return (self.no_fingerprint_file, self.empty_fingerprints,
                self.settings_edited_and_forgotten, self.tool_edited_and_forgotten,
                self.common_words_deleted)

    def damage(self, how):
        self.settings(other_hooks=[self.spy])
        self.common_path.write_text(COMMON)
        self.arm()
        how()

    def test_a_push_exits_1_and_runs_no_hook(self):
        # by a stranger, whom only the edited settings would admit
        self.add(env={"GIT_AUTHOR_NAME": STRANGER_NAME, "GIT_AUTHOR_EMAIL": STRANGER})
        self.spy = self.spy_hook()
        for how in self.damages():
            with self.subTest(case=how.__name__):
                self.damage(how)
                before = self.state_path.read_bytes()
                done = self.run_check(arm=False)
                self.assertEqual(done.returncode, 1, done.text)
                self.assertIn(MARK, done.stderr)
                self.assertFalse(self.hook_log.exists())
                self.assertEqual(self.state_path.read_bytes(), before)

    def test_every_other_command_exits_2_and_writes_nothing(self):
        tip = self.add()
        self.spy = self.spy_hook()
        self.result_path.write_text('{"status": "clean"}')
        runs = (
            ("count", lambda: self.author(["count"], arm=False)),
            ("unsearched", lambda: self.author(["unsearched"], arm=False)),
            ("accept", lambda: self.author(["accept", str(self.public), tip], arm=False)),
            ("replay", lambda: self.tool_run(["replay"], arm=False)),
            ("text", lambda: self.run_text("plain\n", arm=False)),
            ("range", lambda: self.tool_run(
                [tip, "--repo", str(self.repo), "--json"], arm=False)))
        for how in self.damages():
            self.damage(how)
            before = (self.state_path.read_bytes(), self.result_path.read_bytes())
            for command, run in runs:
                with self.subTest(case=how.__name__, command=command):
                    done = run()
                    self.assertEqual(done.returncode, 2, done.text)
                    self.assertIn(MARK, done.text)
                    self.assertEqual(
                        (self.state_path.read_bytes(), self.result_path.read_bytes()), before)


class Interrupted(CheckCase):
    """The git of the settings waits, so that the signal arrives while the tool reads."""

    def slow_git(self):
        self.marker = self.root / "logs" / "reading"
        path = self.root / "bin" / "slow-git"
        path.write_text('#!/bin/sh\n: > "%s"\nexec /bin/sleep 20\n' % self.marker)
        path.chmod(0o755)
        self.settings(git=str(path))

    def interrupt(self, args, stdin, sent):
        self.arm()
        if self.marker.exists():
            self.marker.unlink()
        process = subprocess.Popen(
            self.command() + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, cwd=str(self.repo), env=self.env, start_new_session=True)
        try:
            process.stdin.write(stdin.encode())
            process.stdin.close()
            end = time.monotonic() + 15
            while not self.marker.exists():
                self.assertIsNone(process.poll(), "ended before it read")
                self.assertLess(time.monotonic(), end, "never read")
                time.sleep(0.02)
            process.send_signal(sent)
            return process.wait(timeout=15)
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.stdout.close()
            process.stderr.close()
            process.wait()

    def check(self, args, stdin, code):
        self.slow_git()
        for sent in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=sent.name):
                before = self.state_path.read_bytes()
                self.assertEqual(self.interrupt(args, stdin, sent), code)
                self.assertEqual(self.state_path.read_bytes(), before)
                self.assertEqual(list((self.root / "tmp").iterdir()), [])

    def test_a_push_exits_1(self):
        sha = self.add()
        self.check(["push", "origin", PRIVATE_URL], self.line(sha), 1)

    def test_a_text_exits_2(self):
        self.check(["text"], "plain\n", 2)

    def test_a_replay_exits_2(self):
        self.check(["replay"], "", 2)

    def test_a_range_exits_2(self):
        sha = self.add()
        self.git(self.repo, "update-ref", "refs/remotes/origin/main", self.base)
        self.check([sha, "--repo", str(self.repo), "--json"], "", 2)


if __name__ == "__main__":
    unittest.main()
