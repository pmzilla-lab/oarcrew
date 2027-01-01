"""The log of the measures, the sources that cannot be read and the refused settings, through the command line on throwaway folders.

Dates are relative to today: the log drops the lines of more than a year against the clock of the machine.

    python3 -I -B -m unittest discover -s tests/author_measures -q
"""
import datetime as dt
import json
import os
import shutil
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from measures_helper import MACHINE_ZONE, Depot, lay, ma  # noqa: E402

TODAY = dt.date.today()
DAY = TODAY - dt.timedelta(days=3)
NEXT = DAY + dt.timedelta(days=1)


def at(day, hour):
    """A Git date at that hour of the invented zone of the settings, with the offset of the day."""
    return dt.datetime(day.year, day.month, day.day, hour, tzinfo=ZoneInfo("America/New_York")).isoformat()


class Bench(Depot):
    def setUp(self):
        super().setUp()
        self.steps = self.tmp / "steps"
        self.steps.mkdir()
        self.tool = lay(self.tmp / "tools") / "author_measures.py"

    def merge(self, branch, when):
        self.branche(branch)
        name = branch.split("/")[1]
        self.commit("work " + name, name + ".txt", "x\n", when)
        return self.fusionner(branch, when)

    def merge_of_the_night(self):
        self.branche("spec/bell")
        self.commit("spec bell", "openspec/changes/bell/proposal.md", "# bell\n", at(DAY - dt.timedelta(days=2), 9))
        self.fusionner("spec/bell", at(DAY - dt.timedelta(days=2), 9))
        return self.merge("feature/bell", at(DAY, 12))

    def close(self, path):
        mode = path.stat().st_mode
        self.addCleanup(os.chmod, path, mode)
        os.chmod(path, 0)

    def bilan(self, *args, day=True, path=None, language="fr"):
        """The French texts are asked for explicitly; language=None leaves the default of the tool."""
        if language and "--language" not in args:
            args = ("--language", language, *args)
        env = {"PATH": os.environ["PATH"] if path is None else path, "HOME": str(self.tmp), "TZ": MACHINE_ZONE, "BIKE_WORKSPACE": str(self.ws), "BIKE_DATA": str(self.donnees),
               "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}
        command = [sys.executable, "-I", "-B", str(self.tool), "bilan", *(["--jour", DAY.isoformat()] if day else []), *args]
        return subprocess.run(command, capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, cwd=str(self.tmp))

    def git_that_fails(self, argument, code):
        """A PATH whose git gives `code` for a command that holds `argument`, and is the real git otherwise."""
        folder = self.tmp / "bin"
        folder.mkdir(exist_ok=True)
        fake = folder / "git"
        fake.write_text(f'#!/bin/sh\ncase " $* " in *" {argument} "*) exit {code};; esac\nexec "{shutil.which("git")}" "$@"\n', encoding="utf-8")
        fake.chmod(0o755)
        return str(folder) + os.pathsep + os.environ["PATH"]

    def log_lines(self):
        return self.journal().read_text(encoding="utf-8").splitlines()


class Log(Bench):
    def test_merges_of_the_night(self):
        self.merge("feature/bell", at(NEXT, 2))
        self.merge("feature/lamp", at(NEXT, 6))
        done = self.bilan()
        lines = done.stdout.splitlines()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(lines[0], "Fusions depuis la veille d'hier : 1 (automatiques 0, de l'auteur 1)")
        self.assertIn("feature/bell", done.stdout)
        self.assertNotIn("feature/lamp", done.stdout)

    def test_merge_already_measured(self):
        tip = self.merge_of_the_night()
        for _ in range(2):
            done = self.bilan()
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        [one] = self.log_lines()
        self.assertEqual(json.loads(one)["sommet"], tip)
        self.assertNotIn("feature/bell", one)
        self.assertEqual(stat.S_IMODE(self.journal().stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.journal().parent.stat().st_mode), 0o700)

    def test_line_older_than_a_year(self):
        def old(days, letter):
            when = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
            return {"format": 1, "sommet": letter * 40, "heure": when.strftime("%Y-%m-%dT%H:%M:%SZ"), "type": "feature", "change": None, "besoin_h": None, "change_archive": None, "change_h": None}

        self.journal().parent.mkdir()
        self.journal().write_text("".join(json.dumps(x) + "\n" for x in (old(366, "a"), old(364, "b"))), encoding="utf-8")
        tip = self.merge_of_the_night()
        done = self.bilan()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(sorted(json.loads(x)["sommet"] for x in self.log_lines()), sorted(["b" * 40, tip]))

    def test_unreadable_log(self):
        self.merge_of_the_night()
        self.journal().parent.mkdir()
        self.journal().write_text("{\n", encoding="utf-8")
        done = self.bilan()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("Délai spec → production sur 14 jours : inconnu", done.stdout.splitlines())
        self.assertEqual(self.journal().read_text(encoding="utf-8"), "{\n")

    def test_closed_folder_of_the_log(self):
        self.merge_of_the_night()
        self.journal().parent.mkdir()
        self.close(self.journal().parent)
        done = self.bilan()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("Délai spec → production sur 14 jours : inconnu", done.stdout.splitlines())
        self.assertNotIn("Traceback", done.stderr)


class Sources(Bench):
    def report(self, before="1" * 12, after="2" * 12):
        (self.steps / "fusions-auto.md").write_text(f"| {DAY.isoformat()} 13:00 | 0 | {before} -> {after} |\n", encoding="utf-8")

    def assert_merges_unknown(self, done):
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(done.stdout.splitlines()[0], "Fusions depuis la veille d'hier : inconnu")
        self.assertNotIn("Traceback", done.stderr)

    def test_git_fails_during_the_catch_up(self):
        self.merge_of_the_night()
        (self.steps / "launches.tsv").write_text(f"{DAY.isoformat()}T12:00:00+0000\tlay-sheets\treserved\treal\t0\n", encoding="utf-8")
        done = self.bilan(path=self.git_that_fails("--diff-filter=A", 1))
        lines = done.stdout.splitlines()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(lines[0], "Fusions depuis la veille d'hier : 1 (automatiques 0, de l'auteur 1)")
        self.assertIn("Délai spec → production sur 14 jours : inconnu", lines)
        self.assertEqual(lines[-1], "Scripts lancés par l'auteur : 1 (réservés 1, copies figées et réglages 0, autres 0), essais à blanc 0 à part", lines)

    def test_automatic_report_without_the_right_to_read_it(self):
        self.merge_of_the_night()
        self.report()
        self.close(self.steps / "fusions-auto.md")
        self.assert_merges_unknown(self.bilan())

    def test_git_too_slow_or_failing_for_the_automatic_merges(self):
        self.merge_of_the_night()
        self.report()
        for code in (127, 1):
            with self.subTest(code=code):
                self.assert_merges_unknown(self.bilan(path=self.git_that_fails("rev-list", code)))

    def test_range_unknown_to_git_counts_as_the_author(self):
        self.merge_of_the_night()
        self.report()
        done = self.bilan()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout.splitlines()[0], "Fusions depuis la veille d'hier : 1 (automatiques 0, de l'auteur 1)")

    def test_closed_folder_of_the_steps(self):
        self.merge_of_the_night()
        self.close(self.steps)
        done = self.bilan()
        self.assert_merges_unknown(done)
        self.assertIn("Scripts lancés par l'auteur : non mesuré", done.stdout.splitlines())


class Settings(Bench):
    def setUp(self):
        super().setUp()
        (self.tool.parent / "night_settings.json").unlink()

    def test_refused(self):
        self.merge_of_the_night()
        done = self.bilan()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(done.stderr, "mesures_auteur : réglages refusés (night_settings.json)\n")
        self.assertEqual((done.stdout.count("inconnu"), done.stdout.count("non mesuré")), (2, 1), done.stdout)
        self.assertEqual(list(self.donnees.iterdir()), [])

    def test_refused_in_english(self):
        done = self.bilan("--language", "en")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(done.stderr, "mesures_auteur: settings refused (night_settings.json)\n")

    def test_refused_in_english_by_default(self):
        done = self.bilan(language=None)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(done.stderr, "mesures_auteur: settings refused (night_settings.json)\n")
        self.assertIn("scripts launched by the author: not measured", done.stdout)
        self.assertNotIn("inconnu", done.stdout)

    def test_day_not_given(self):
        done = self.bilan(day=False)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("Scripts lancés par l'auteur : non mesuré", done.stdout.splitlines())
        done = self.bilan("--json", day=False)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        found = json.loads(done.stdout)
        self.assertEqual([found[part]["state"] for part in ("merges", "delay", "gestures", "launches")], ["unknown"] * 4)
        self.assertIsNone(found["gestures"]["day"])
        self.assertIsNone(found["launches"]["day"])

    def test_called_by_another_tool(self):
        found = self.called(DAY)
        self.assertEqual([found[part]["state"] for part in ("merges", "delay", "gestures", "launches")], ["unknown"] * 4)
        self.assertEqual(found["jour"], DAY.isoformat())

    def called(self, day):
        code = "import datetime, json, sys; sys.path.insert(0, sys.argv[1]); import author_measures as m; print(json.dumps(m.bilan_matin(datetime.date.fromisoformat(sys.argv[2]))))"
        env = {"PATH": os.environ["PATH"], "HOME": str(self.tmp), "BIKE_WORKSPACE": str(self.ws), "BIKE_DATA": str(self.donnees)}
        done = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(self.tool.parent), day.isoformat()], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return json.loads(done.stdout)


if __name__ == "__main__":
    unittest.main()
