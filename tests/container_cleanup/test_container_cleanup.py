"""tools/container_cleanup.py, against a fake docker that records every call. No container engine is ever reached: the PATH of the
tool holds the fake folder only.

    python3 -I -B -m unittest discover -s tests/container_cleanup -q
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "tools"

FAKE = '''#!%s
import json, sys, time
from pathlib import Path
folder = Path(__file__).resolve().parent
arguments = sys.argv[1:]
with open(folder / "calls.jsonl", "a", encoding="utf-8") as log:
    log.write(json.dumps(arguments) + "\\n")
state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
if " ".join(arguments[:2]) in state.get("slow", []):
    time.sleep(30)
if " ".join(arguments[:2]) in state.get("failing", []):
    sys.exit(1)
if arguments == ["ps", "-a", "-q", "--no-trunc"]:
    print("\\n".join(item["Id"] for item in state["containers"]))
elif arguments == ["images", "-q", "--no-trunc"]:
    print("\\n".join(item["Id"] for item in state["images"]))
elif arguments[:2] in (["container", "inspect"], ["image", "inspect"]):
    found = {item["Id"]: item for item in state[arguments[0] + "s"]}
    print(json.dumps([found[identifier] for identifier in arguments[2:]]))
elif arguments[:1] == ["rm"] or arguments[:3] == ["image", "rm", "--no-prune"] or arguments == ["builder", "prune", "-f"]:
    pass
else:
    sys.exit(1)
'''


def hours_ago(hours):
    moment = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=hours)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.123456789Z")


def container(identifier, name, image, status="exited", hours=48, labels=(), mounts=()):
    return {"Id": identifier, "Name": "/" + name, "Image": image, "Mounts": list(mounts),
            "Config": {"Image": "unlisted", "Labels": {label: "1" for label in labels}},
            "State": {"Status": status, "FinishedAt": hours_ago(hours)}}


def image(identifier, tags=(), digests=(), labels=None):
    return {"Id": identifier, "RepoTags": list(tags), "RepoDigests": list(digests), "Size": 1024 ** 3,
            "Config": {"Labels": labels}}


def ci_image(identifier, key):
    return image(identifier, tags=[f"shop-ci:{key}"], labels={"shop.ci.key": key})


class Machine(unittest.TestCase):
    """An invented machine: a stopped secret store, a database in service and its older images, a stopped rehearsal copy, CI debris."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.fake = self.tmp / "bin"
        self.fake.mkdir()
        self.root = self.tmp / "root"
        self.root.mkdir()
        self.store = self.tmp / "vault-data"
        self.store.mkdir()
        (self.store / "sealed.db").write_text("x", encoding="utf-8")
        self.script(self.fake / "docker", FAKE % sys.executable)
        self.script(self.fake / "keys", f"#!{sys.executable}\nprint('open')\n")
        self.script(self.fake / "df", f"#!{sys.executable}\nprint('head')\nprint('disk 100 50 {30 * 1024 * 1024} 50% /d')\n")
        self.settings = {
            "disposable_labels": ["shop-ci", "shop-test"],
            "image_label": "shop.ci.key",
            "open_keys_command": [str(self.fake / "keys")],
            "protected_names": ["vault", "shop-db", "shop-rehearsal"],
            "protected_images": ["vendor/vault", "vendor/db:2@sha256:new", "vendor/db@sha256:old"],
            "free_space_command": [str(self.fake / "df")],
            "min_stopped_hours": 24,
            "alert_free_gib": 20,
        }
        self.state = {
            "containers": [
                container("c-vault", "vault", "i-vault",
                          mounts=[{"Type": "volume", "Name": "vault-volume"}, {"Type": "bind", "Source": str(self.store)}]),
                container("c-db", "shop-db", "i-db-new", status="running"),
                container("c-rehearsal", "shop-rehearsal", "i-db-new"),
                container("c-old", "ci-old", "i-ci-only-old", labels=["shop-ci"]),
                container("c-test", "test-old", "i-db-new", labels=["shop-test"]),
                container("c-recent", "ci-recent", "i-ci-recent", hours=1, labels=["shop-ci"]),
                container("c-created", "ci-created", "i-db-new", status="created", labels=["shop-ci"]),
                container("c-running", "ci-running", "i-ci-used", status="running", labels=["shop-ci"]),
            ],
            "images": [
                image("i-vault", tags=["vendor/vault:2"], digests=["vendor/vault@sha256:v"]),
                image("i-db-new", digests=["vendor/db@sha256:new"]),
                image("i-db-old", digests=["vendor/db@sha256:old"]),
                image("i-unrelated", tags=["other/tool:1"]),
                ci_image("i-ci-closed", "closed"),
                ci_image("i-ci-only-old", "gone"),
                ci_image("i-ci-open", "open"),
                ci_image("i-ci-used", "used"),
                ci_image("i-ci-recent", "recent"),
                ci_image("i-ci-blank", ""),
            ],
        }

    def script(self, path, text):
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def run_tool(self, *options, tool=TOOLS / "container_cleanup.py"):
        (self.fake / "state.json").write_text(json.dumps(self.state), encoding="utf-8")
        (self.fake / "calls.jsonl").write_text("", encoding="utf-8")
        (self.root / "workshop.json").write_text(json.dumps({"container_cleanup": self.settings}), encoding="utf-8")
        done = subprocess.run([sys.executable, "-I", "-B", str(tool), "--root", str(self.root), *options], capture_output=True,
                              text=True, env={"PATH": str(self.fake)}, stdin=subprocess.DEVNULL, timeout=60)
        self.calls = [json.loads(line) for line in (self.fake / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
        return done

    def removals(self):
        reading = (["ps"], ["images"], ["container", "inspect"], ["image", "inspect"])
        return sorted(" ".join(call) for call in self.calls if call[:1] not in reading and call[:2] not in reading)

    EXPECTED = sorted(["rm c-old", "rm c-test", "image rm --no-prune i-ci-closed", "image rm --no-prune i-ci-only-old",
                       "builder prune -f"])

    def test_only_the_debris_and_the_build_cache_go(self):
        done = self.run_tool("--apply")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.removals(), self.EXPECTED)
        self.assertEqual((self.store / "sealed.db").read_text(encoding="utf-8"), "x")

    def test_no_call_on_volumes_nor_forced_nor_wide_prune(self):
        self.run_tool("--apply")
        for call in self.calls:
            self.assertNotIn("volume", call)
            self.assertNotIn("--force", call)
            self.assertNotIn("-v", call)
            if "prune" in call:
                self.assertEqual(call, ["builder", "prune", "-f"])
            else:
                self.assertNotIn("-f", call)

    def test_default_mode_lists_and_removes_nothing(self):
        done = self.run_tool()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.removals(), [])
        for title in ("container ci-old", "container test-old", "image shop-ci:closed", "build cache"):
            self.assertIn(f"to remove: {title}", done.stdout)

    def assert_barrier_stops_everything(self):
        done = self.run_tool("--apply")
        self.assertEqual(self.removals(), [])
        self.assertIn("protected item", done.stdout)

    def test_disposable_label_on_the_secret_store_removes_nothing(self):
        self.state["containers"][0]["Config"]["Labels"] = {"shop-ci": "1"}
        self.assert_barrier_stops_everything()

    def test_protected_image_under_the_image_label_removes_nothing(self):
        for index in (0, 2):
            with self.subTest(image=self.state["images"][index]["Id"]):
                before = self.state["images"][index]["Config"]["Labels"]
                self.state["images"][index]["Config"]["Labels"] = {"shop.ci.key": "closed"}
                if index == 0:
                    vault = self.state["containers"].pop(0)
                self.assert_barrier_stops_everything()
                self.state["images"][index]["Config"]["Labels"] = before
                if index == 0:
                    self.state["containers"].insert(0, vault)

    def mutant(self, line, replacement):
        tools = self.tmp / "mutant"
        tools.mkdir()
        shutil.copy(TOOLS / "workshop_settings.py", tools)
        source = (TOOLS / "container_cleanup.py").read_text(encoding="utf-8")
        self.assertEqual(source.count(line), 1)
        (tools / "container_cleanup.py").write_text(source.replace(line, replacement), encoding="utf-8")
        return tools / "container_cleanup.py"

    def test_without_the_second_barrier_the_labelled_secret_store_would_go(self):
        self.state["containers"][0]["Config"]["Labels"] = {"shop-ci": "1"}
        # Without its volume and folder: a container that holds one is kept whatever its name.
        self.state["containers"][0]["Mounts"] = []
        self.run_tool("--apply", tool=self.mutant("    if hits:\n", "    if False:\n"))
        self.assertIn("rm c-vault", self.removals())

    def test_without_the_image_label_filter_an_unlabelled_image_would_go(self):
        # Without the old database image, which is protected: the second barrier would stop everything before the filter shows.
        self.state["images"] = [item for item in self.state["images"] if item["Id"] != "i-db-old"]
        self.run_tool("--apply")
        self.assertNotIn("image rm --no-prune i-unrelated", self.removals())
        self.run_tool("--apply", tool=self.mutant("        if image_label not in labels:\n", "        if False:\n"))
        self.assertIn("image rm --no-prune i-unrelated", self.removals())

    def test_disposable_container_on_a_protected_image_goes_and_the_image_stays(self):
        self.state["containers"] = [container("c-test", "test-old", "i-db-new", labels=["shop-test"])]
        self.run_tool("--apply")
        self.assertIn("rm c-test", self.removals())
        self.assertNotIn("image rm --no-prune i-db-new", self.removals())

    def test_a_disposable_container_with_a_mount_is_kept_with_its_image_and_reported(self):
        for mount in ({"Type": "volume", "Name": "debris-volume"}, {"Type": "bind", "Source": str(self.store)}):
            with self.subTest(mount=mount["Type"]):
                self.state["containers"][3]["Mounts"] = [mount]
                done = self.run_tool("--apply")
                self.assertEqual(self.removals(), ["builder prune -f", "image rm --no-prune i-ci-closed", "rm c-test"])
                self.assertIn("kept, holds a volume or a folder: container ci-old", done.stdout)

    def test_a_container_protected_by_its_name_only_removes_nothing(self):
        self.state["containers"].append(container("c-keeper", "keeper", "i-ci-recent", labels=["shop-ci"]))
        self.settings["protected_names"] = ["keeper"]
        self.assert_barrier_stops_everything()

    def test_each_form_of_a_protected_image_removes_nothing(self):
        self.state["images"].append(image("i-kept", tags=["keep/tool:3"], digests=["keep/tool@sha256:k"],
                                          labels={"shop.ci.key": "closed"}))
        for entry in ("i-kept", "keep/tool", "keep/tool:3", "keep/tool@sha256:k", "keep/tool:3@sha256:k"):
            with self.subTest(entry=entry):
                self.settings["protected_images"] = [entry]
                self.assert_barrier_stops_everything()

    def test_a_protection_that_matches_nothing_is_reported(self):
        self.settings["protected_names"] = ["vault", "/shop-db"]
        self.settings["protected_images"] = ["vendor/vault", "docker.io/vendor/db"]
        done = self.run_tool()
        self.assertIn('with no match on the machine: protected_names "/shop-db"', done.stdout)
        self.assertIn('with no match on the machine: protected_images "docker.io/vendor/db"', done.stdout)
        self.assertNotIn('"vault"', done.stdout)
        self.assertNotIn('"vendor/vault"', done.stdout)

    def test_open_keys_that_match_no_image_keep_every_image(self):
        self.script(self.fake / "keys", f"#!{sys.executable}\nprint('ope')\n")
        done = self.run_tool("--apply")
        self.assertEqual(self.removals(), ["builder prune -f", "rm c-old", "rm c-test"])
        self.assertIn("no image removed", done.stdout)

    def test_a_removal_without_answer_is_not_reported_as_refused(self):
        self.state["slow"] = ["rm c-old"]
        done = self.run_tool("--apply", tool=self.mutant("COMMAND_TIMEOUT = 600\n", "COMMAND_TIMEOUT = 5\n"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("outcome unknown: container ci-old", done.stdout)
        self.assertNotIn("removal refused", done.stdout)
        self.assertNotIn("image rm --no-prune i-ci-only-old", self.removals())

    def test_unreadable_open_keys_keep_every_image(self):
        for text in ("raise SystemExit(1)", "pass", "print('not a key')"):
            with self.subTest(text=text):
                self.script(self.fake / "keys", f"#!{sys.executable}\n{text}\n")
                done = self.run_tool("--apply")
                self.assertEqual(self.removals(), ["builder prune -f", "rm c-old", "rm c-test"])
                self.assertIn("no image removed", done.stdout)

    def test_refused_container_removal_keeps_its_image_and_the_exit_code(self):
        self.state["failing"] = ["rm c-old"]
        done = self.run_tool("--apply")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("image rm --no-prune i-ci-only-old", self.removals())
        self.assertIn("removal refused", done.stdout)

    def test_unread_engine_removes_no_object(self):
        self.state["failing"] = ["ps -a"]
        done = self.run_tool("--apply")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.removals(), ["builder prune -f"])

    def test_free_space_and_alert(self):
        self.assertNotIn("ALERT", self.run_tool().stdout)
        self.settings["alert_free_gib"] = 40
        done = self.run_tool()
        self.assertIn("free space before: 30.0 GiB", done.stdout)
        self.assertIn("ALERT: less than 40 GiB free", done.stdout)

    def test_wrong_setting_runs_nothing(self):
        for key, value in (("protected_names", []), ("protected_names", [""]), ("protected_images", ["vendor/db", " "]),
                           ("protected_images", [1]), ("image_label", ""), ("min_stopped_hours", "24")):
            with self.subTest(key=key):
                before = self.settings[key]
                self.settings[key] = value
                done = self.run_tool("--apply")
                self.assertEqual(done.returncode, 2)
                self.assertEqual(self.calls, [])
                self.settings[key] = before


if __name__ == "__main__":
    unittest.main()
