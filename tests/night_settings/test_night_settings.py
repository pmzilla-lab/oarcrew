"""The night tools read their values in night_settings.json, in their own folder. Refusals are judged on tools/nuit_trunk.py. Invented settings only.

    uv run python -I -B -m unittest discover -s tests/night_settings -q
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracked_copy import copy_tracked  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
import invented_settings  # noqa: E402

INSTANT = "1796954400"   # 10 December 2026, 21:00 in New York
NAME = invented_settings.NAME


def environment(home, zone="Pacific/Auckland"):
    return {"PATH": os.environ.get("PATH", ""), "HOME": str(home), "LC_ALL": "C", "TZ": zone, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def make_writable(root):
    for folder, _, files in os.walk(root):
        for path in [folder] + [os.path.join(folder, name) for name in files]:
            if not os.path.islink(path):
                os.chmod(path, os.stat(path).st_mode | 0o200)


class Bench(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.tools = invented_settings.lay(self.tmp / "tools", "nuit_trunk.py")
        self.file = self.tools / NAME

    def run_tool(self, *args, tools=None, cwd=None):
        return subprocess.run([sys.executable, "-I", "-B", str((tools or self.tools) / "nuit_trunk.py"), *map(str, args)], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, cwd=str(cwd or self.tmp), env=environment(self.tmp), timeout=120)

    def night(self, **kwargs):
        return self.run_tool("jour-de-nuit", "--instant", INSTANT, **kwargs)

    def assert_refused(self, result, place=NAME):
        self.assertEqual((result.returncode, result.stdout, result.stderr), (4, "", "nuit_trunk: unreadable source (%s)\n" % place))

    def write(self, values):
        self.file.write_text(json.dumps(values), encoding="utf-8")


class File(Bench):
    def test_right_settings_are_read(self):
        result = self.night()
        self.assertEqual((result.returncode, result.stdout), (0, "2026-12-11\n"), result.stderr)

    def test_settings_file_missing(self):
        self.file.unlink()
        self.assert_refused(self.night())
        self.assert_refused(self.run_tool("configuration", "--jour", "2026-12-10"))

    def test_settings_file_without_the_right_to_read_it(self):
        self.file.chmod(0)
        self.addCleanup(self.file.chmod, 0o600)
        self.assert_refused(self.night())

    def test_settings_file_not_utf8_cut_or_a_list(self):
        for content in (b'{"place": "\xff"}', b"{", b"[]"):
            with self.subTest(content=content):
                self.file.write_bytes(content)
                self.assert_refused(self.night())

    def test_settings_file_that_is_a_link(self):
        right = self.tmp / "right.json"
        self.file.rename(right)
        self.file.symlink_to(right)
        self.assert_refused(self.night())

    def test_launched_from_a_folder_that_holds_other_settings(self):
        other = self.tmp / "other"
        other.mkdir()
        values = invented_settings.settings()
        values["night_start"] = 23
        (other / NAME).write_text(json.dumps(values), encoding="utf-8")
        result = self.night(cwd=other)
        self.assertEqual((result.returncode, result.stdout), (0, "2026-12-11\n"), result.stderr)

    def test_commands_that_use_no_setting(self):
        self.file.unlink()
        measure = self.run_tool("mesure", "--donnees", self.tmp / "data", "--jour", "2026-12-10", "--suites", "brakes", "--ecrire")
        self.assertEqual(measure.returncode, 0, measure.stderr)
        morning = self.run_tool("ligne-matin", "--donnees", self.tmp / "data", "--jour", "2026-12-10")
        self.assertEqual(morning.returncode, 0, morning.stderr)

    def test_settings_are_read_at_first_use_not_at_import(self):
        self.file.unlink()
        code = "import sys; sys.path.insert(0, sys.argv[1]); import night_settings, nuit_trunk"
        result = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(self.tools)], capture_output=True, text=True, env=environment(self.tmp), cwd=str(self.tmp))
        self.assertEqual(result.returncode, 0, result.stderr)


class Keys(Bench):
    def test_setting_missing(self):
        for key in ("deadline", "files.steps"):
            with self.subTest(key=key):
                values = invented_settings.settings()
                if key == "files.steps":
                    del values["files"]["steps"]
                else:
                    del values[key]
                self.write(values)
                self.assert_refused(self.night(), NAME + " : " + key)

    def test_setting_written_twice(self):
        text = json.dumps(invented_settings.settings())
        self.file.write_text('{"night_start": 21, ' + text[1:], encoding="utf-8")
        self.assert_refused(self.night(), NAME + " : night_start")

    def test_unknown_setting(self):
        values = invented_settings.settings()
        values["dead_line"] = "05:00"
        self.write(values)
        self.assert_refused(self.night(), NAME + " : dead_line")

    def test_order_of_the_faults(self):
        values = invented_settings.settings()
        values.update(zeta=1, beta=1)
        del values["time_zone"]
        self.write(values)
        self.assert_refused(self.night(), NAME + " : beta")
        del values["beta"], values["zeta"]
        values["place"] = ""
        self.write(values)
        self.assert_refused(self.night(), NAME + " : time_zone")

    def test_wrong_value_names_the_key_and_not_the_value(self):
        cases = [
            ("time_zone", "Europe/Nowhere"),
            ("place", ""), ("place", "{x}"), ("place", "two\nlines"),
            ("night_start", 0), ("night_start", 1), ("night_start", 11), ("night_start", 24), ("night_start", True),
            ("deadline", "5:00"), ("late_until", "24:00"), ("morning_hour", "4h"),
            ("code_branches", []), ("code_branches", ["feature"]),
            ("proof_phases", []), ("proof_phases", ["Unit"]),
            ("lane_days", {}), ("lane_days", {"A": 0}), ("lane_days", {"a": 1}),
            ("push_target", 0), ("push_target", True),
            ("files.steps", "../steps"), ("files.steps", "/tmp/steps"),
            ("notes.en.wt_lane", ""), ("notes.en.wt_lane", "Lane {A}"), ("notes.fr.proofs_note", "{x}"),
        ]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                values = invented_settings.settings()
                *path, last = key.split(".")
                holder = values
                for part in path:
                    holder = holder[part]
                holder[last] = value
                self.write(values)
                # the whole error line is compared: it cannot hold the value
                self.assert_refused(self.night(), NAME + " : " + key)


class InstalledVersion(Bench):
    def test_installed_version_finds_no_settings_and_the_tool_of_the_project_does(self):
        self.addCleanup(make_writable, self.tmp)
        workshop = self.tmp / "workshop"
        copy_tracked(invented_settings.WORKSHOP / "tools", workshop / "tools")

        def run(*command):
            result = subprocess.run([str(word) for word in command], capture_output=True, text=True, cwd=str(workshop), env=environment(self.tmp), timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result.stdout.strip()

        run("git", "init", "--quiet")
        run("git", "add", "--all")
        run("git", "-c", "user.name=Invented", "-c", "user.email=invented@example.invalid", "commit", "--quiet", "-m", "workshop")
        commit = run("git", "rev-parse", "HEAD")
        versions = self.tmp / "versions"
        run(sys.executable, "-I", "-B", workshop / "tools" / "install_version.py", commit, "--into", versions)
        self.assert_refused(self.night(tools=versions / commit / "tools"))
        result = self.night()
        self.assertEqual((result.returncode, result.stdout), (0, "2026-12-11\n"), result.stderr)


if __name__ == "__main__":
    unittest.main()
