"""tools/workshop_key.py: the author's script that lists the keys, creates the write key and checks it. Fake gh, Keychain and remote.

    python3 -I -B -m unittest discover -s tests/push_workshop -q

    python3 -I -B tools/workshop_key.py [--dry-run] --settings <settings.json> --other <address of another repository>
"""
import base64
import json
import os
import signal
import subprocess
import sys
import time
import unittest

from test_push_workshop import PushCase, REMOTE, TOOLS
from fake_programs import FAKE_KEY

SCRIPT = TOOLS / "workshop_key.py"
OTHER = "ssh://fake/other.git"
BODY = "INVENTEDKEYBODY"


class KeyCase(PushCase):
    def setUp(self):
        super().setUp()
        self.world["remotes"][OTHER] = {"folder": str(self.remote)}
        self.world["writable"] = [REMOTE]
        self.world["deploy_keys"] = [{"id": 1, "title": "reader", "readOnly": True}]
        self.save_world()
        settings = self.settings()
        settings["programs"]["ssh_keygen"] = str(self.fakes / "ssh-keygen")
        self.file = self.tmp / "key-settings.json"
        self.file.write_text(json.dumps(settings), encoding="utf-8")

    def read_world(self):
        return json.loads((self.fakes / "world.json").read_text(encoding="utf-8"))

    def launch(self, *args, other=OTHER, **env):
        self.assertTrue(SCRIPT.is_file(), "tools/workshop_key.py is not written")
        done = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *args, "--settings", str(self.file), "--other", other],
                              env={**self.environment(), **env}, stdin=subprocess.DEVNULL, capture_output=True,
                              encoding="utf-8", timeout=60)
        done.all = done.stdout + done.stderr
        return done

    def titles(self):
        return [k["title"] for k in self.read_world()["deploy_keys"]]

    def stored(self):
        return [c for c in self.calls("security") if "add-generic-password" in " ".join(c["argv"]) + c["stdin"]]

    def private_part_nowhere(self, done):
        encoded = base64.b64encode(FAKE_KEY).decode()
        self.assertNotIn(BODY, done.all)
        self.assertNotIn(encoded, done.all)
        for call in self.calls():
            argv = " ".join(call.get("argv", []))
            self.assertNotIn(BODY, argv)
            self.assertNotIn(encoded, argv)
        for path in self.tmp.rglob("*"):
            if path.is_file() and path.parent != self.fakes:
                self.assertNotIn(BODY.encode(), path.read_bytes(), str(path))
                self.assertNotIn(encoded.encode(), path.read_bytes(), str(path))


class Creation(KeyCase):
    def test_no_write_key_one_is_created_stored_and_checked(self):
        refs = self.git(self.remote, "for-each-ref")
        done = self.launch()
        self.assertEqual(done.returncode, 0, done.all)
        self.assertIn("reader", done.all)
        self.assertIn("read-only", done.all)
        keys = self.read_world()["deploy_keys"]
        self.assertEqual(len(keys), 2)
        self.assertFalse(keys[1]["readOnly"])
        self.assertEqual(len(self.stored()), 1)
        self.assertIn(base64.b64encode(FAKE_KEY).decode(), self.stored()[0]["stdin"])
        self.assertIn("invented-service", " ".join(self.stored()[0]["argv"]) + self.stored()[0]["stdin"])
        tried = {c["address"] for c in self.calls("git", "push") if "--dry-run" in c["argv"]}
        self.assertEqual(tried, {REMOTE, OTHER})
        self.assertEqual([c for c in self.calls("git", "push") if "--dry-run" not in c["argv"]], [])
        self.assertEqual(self.git(self.remote, "for-each-ref"), refs)
        self.private_part_nowhere(done)

    def test_write_key_already_there_stops_before_anything_and_the_keychain_stays_closed(self):
        self.world["deploy_keys"].append({"id": 2, "title": "old-push", "readOnly": False})
        self.save_world()
        done = self.launch()
        self.assertNotEqual(done.returncode, 0, done.all)
        self.assertIn("old-push", done.all)
        self.assertEqual(self.titles(), ["reader", "old-push"])
        self.assertEqual(self.calls("security") + self.calls("ssh-keygen"), [])

    def test_keys_not_readable_nothing_is_created(self):
        self.world["gh"] = "keys unreadable"
        self.save_world()
        done = self.launch()
        self.assertNotEqual(done.returncode, 0, done.all)
        self.assertEqual(self.titles(), ["reader"])
        self.assertEqual(self.calls("security") + self.calls("ssh-keygen"), [])

    def test_key_that_opens_another_repository_or_not_the_private_one_is_withdrawn(self):
        for writable in ([REMOTE, OTHER], []):
            with self.subTest(writable=writable):
                self.world["writable"] = writable
                self.world["deploy_keys"] = [{"id": 1, "title": "reader", "readOnly": True}]
                self.save_world()
                done = self.launch()
                self.assertNotEqual(done.returncode, 0, done.all)
                self.assertEqual(self.titles(), ["reader"])
                self.assertIn("withdr", done.all)
                self.private_part_nowhere(done)

    def test_an_empty_answer_for_a_repository_without_keys_means_no_key(self):
        self.world["deploy_keys"], self.world["gh"] = [], "empty when none"
        self.save_world()
        done = self.launch()
        self.assertEqual(done.returncode, 0, done.all)
        self.assertEqual(self.titles(), ["workshop-publication"])

    def test_another_repository_that_fails_without_refusing_the_key_proves_nothing(self):
        self.world["rehearsal"] = "unreachable"
        self.save_world()
        done = self.launch()
        self.assertNotEqual(done.returncode, 0, done.all)
        self.assertEqual(self.titles(), ["reader"])

    def failed_key(self, behaviour):
        """A key that also opens the other repository, so it has to be withdrawn, with the service failing as `behaviour` says."""
        self.world["writable"] = [REMOTE, OTHER]
        self.world["gh"] = behaviour
        self.save_world()
        done = self.launch()
        self.assertNotEqual(done.returncode, 0, done.all)
        return done

    def told_it_may_remain(self, done):
        self.assertEqual(len(self.titles()), 2)   # the new write key is still on the repository
        self.assertIn("gh repo deploy-key delete", done.all)
        self.assertNotIn("nothing was created", done.all)
        self.assertNotIn("was withdrawn", done.all)
        self.assertNotIn(": withdrawn", done.all)

    def test_keys_unreadable_after_the_creation_says_the_key_may_remain(self):
        self.told_it_may_remain(self.failed_key("list down after add"))

    def test_withdrawal_refused_says_the_key_may_remain(self):
        self.told_it_may_remain(self.failed_key("delete refused"))

    def test_creation_answered_by_an_error_but_done_is_looked_at_again(self):
        self.world["gh"] = "add lost"
        self.save_world()
        done = self.launch()
        self.assertNotEqual(done.returncode, 0, done.all)
        self.assertNotIn("nothing was created", done.all)
        if len(self.titles()) == 1:   # withdrawn and seen gone
            self.assertIn("withdr", done.all)
        else:
            self.assertIn("gh repo deploy-key delete", done.all)

    def test_other_address_that_proves_nothing_stops_before_any_key(self):
        others = {"absent repository": "ssh://fake/absent.git", "https address": "https://fake/other.git",
                  "another host": "ssh://elsewhere/other.git", "the private repository itself": REMOTE}
        for name, address in others.items():
            with self.subTest(other=name):
                self.world["deploy_keys"] = [{"id": 1, "title": "reader", "readOnly": True}]
                self.save_world()
                (self.fakes / "calls.jsonl").unlink(missing_ok=True)
                done = self.launch(other=address)
                self.assertEqual(done.returncode, 95, done.all)
                self.assertEqual(self.titles(), ["reader"])
                self.assertEqual(self.calls("security") + self.calls("ssh-keygen"), [])

    def stopped_by(self, number, **world):
        """The script receives the signal while the fake program named by `world` hangs; only the script gets it."""
        self.world.update(world)
        self.save_world()
        (self.fakes / "hanging").unlink(missing_ok=True)
        child = subprocess.Popen([sys.executable, "-I", "-B", str(SCRIPT), "--settings", str(self.file), "--other", OTHER],
                                 env=self.environment(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 encoding="utf-8", start_new_session=True)
        self.addCleanup(self.kill_group, child.pid)
        for _ in range(600):
            if (self.fakes / "hanging").exists() or child.poll() is not None:
                break
            time.sleep(0.05)
        self.assertTrue((self.fakes / "hanging").exists(), "the moment to interrupt was never reached")
        child.send_signal(number)
        done = subprocess.CompletedProcess(child.args, None)
        done.all = child.communicate(timeout=30)[0]
        done.returncode = child.returncode
        return done

    @staticmethod
    def kill_group(pid):
        try:
            os.killpg(pid, signal.SIGKILL)   # what the test left: its hanging fake
        except (ProcessLookupError, PermissionError):
            pass

    def test_closed_terminal_or_kill_just_after_the_key_is_made_leaves_no_key_file(self):
        for number in (signal.SIGHUP, signal.SIGTERM):
            with self.subTest(signal=number.name):
                done = self.stopped_by(number, keygen="hang")
                self.assertNotEqual(done.returncode, 0, done.all)
                self.private_part_nowhere(done)
                self.assertEqual(self.titles(), ["reader"])

    def test_closed_terminal_or_kill_during_the_check_withdraws_the_key(self):
        for number in (signal.SIGHUP, signal.SIGTERM):
            with self.subTest(signal=number.name):
                self.world["deploy_keys"] = [{"id": 1, "title": "reader", "readOnly": True}]
                done = self.stopped_by(number, rehearsal="hang")
                self.assertNotEqual(done.returncode, 0, done.all)
                self.assertEqual(self.titles(), ["reader"])
                self.private_part_nowhere(done)

    def test_a_second_interruption_during_the_withdrawal_does_not_cut_it(self):
        self.world.update(rehearsal="hang", gh="slow delete")
        self.save_world()
        child = subprocess.Popen([sys.executable, "-I", "-B", str(SCRIPT), "--settings", str(self.file), "--other", OTHER],
                                 env=self.environment(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 encoding="utf-8", start_new_session=True)
        self.addCleanup(self.kill_group, child.pid)
        for marker in ("hanging", "deleting"):
            for _ in range(600):
                if (self.fakes / marker).exists() or child.poll() is not None:
                    break
                time.sleep(0.05)
            self.assertTrue((self.fakes / marker).exists(), f"never reached: {marker}")
            child.send_signal(signal.SIGINT)
        output = child.communicate(timeout=30)[0]
        self.assertEqual(self.titles(), ["reader"], output)

    def test_dry_run_lists_and_says_without_creating_or_storing(self):
        done = self.launch("--dry-run")
        self.assertEqual(done.returncode, 0, done.all)
        self.assertIn("reader", done.all)
        self.assertIn("would", done.all)
        self.assertEqual(self.titles(), ["reader"])
        self.assertEqual(self.calls("security") + self.calls("ssh-keygen"), [])

    def test_refused_in_a_session(self):
        done = self.launch(CLAUDECODE="1")
        self.assertEqual(done.returncode, 95, done.all)
        self.assertEqual(self.calls(), [])

    def test_key_replaced_after_withdrawal_overwrites_the_keychain_entry(self):
        self.assertEqual(self.launch().returncode, 0)
        self.world = self.read_world()
        self.world["deploy_keys"] = self.world["deploy_keys"][:1]
        self.save_world()
        done = self.launch()
        self.assertEqual(done.returncode, 0, done.all)
        self.assertEqual(len(self.titles()), 2)
        last = self.stored()[-1]
        self.assertRegex(" ".join(last["argv"]) + last["stdin"], r"(^|\s)-U(\s|$)")


if __name__ == "__main__":
    unittest.main()
