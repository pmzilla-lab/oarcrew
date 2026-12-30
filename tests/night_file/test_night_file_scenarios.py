"""Companions, settings, and the values of the project shown by the night file.

    python3 -I -B -m unittest discover -s tests/night_file -q
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laid_night  # noqa: E402
from test_night_file import PLAGE, AvecDossier, git  # noqa: E402


class Laid(AvecDossier):
    def run_laid(self, *args, **options):
        tool = laid_night.lay(self.dossier / "laid", **options) / "night_file.py"
        return self.run_tool(tool, *args)

    def run_tool(self, tool, *args, language="fr"):
        if language and "--language" not in args:
            args = ("--language", language, *args)
        return subprocess.run([sys.executable, "-I", "-B", str(tool), *args], capture_output=True, text=True, env=self.env(), stdin=subprocess.DEVNULL, cwd=str(self.dossier))

    def assert_refused(self, done, error):
        self.assertEqual((done.returncode, done.stdout, done.stderr), (4, "", error + "\n"))


class Companions(Laid):
    def test_without_the_lane_companion(self):
        git(self.ws, "worktree", "add", "-q", "-b", "feature/bell", str(self.dossier / "wt-bell"), "main")
        (self.dossier / "wt-bell" / "x.txt").write_text("x", encoding="utf-8")
        git(self.dossier / "wt-bell", "add", "-A")
        git(self.dossier / "wt-bell", "commit", "-q", "-m", "x", date="2026-11-01T07:00:00-0500")
        done = self.run_laid(*PLAGE, companions=("echappements",))
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout)
        [line] = [text for text in done.stdout.splitlines() if text.startswith("- feature/bell : ")]
        self.assertIn("Voie non lue.", line)
        self.assertNotIn("Redécoupage proposé", line)

    def test_without_the_lines_companion(self):
        done = self.run_laid(*PLAGE, companions=("backlog",))
        self.assert_refused(done, "night_file : module requis absent ou illisible (echappements)")

    def test_in_english_and_before_the_settings(self):
        done = self.run_laid(*PLAGE, "--language", "en", companions=("backlog",), with_settings=False)
        self.assert_refused(done, "night_file: required module absent or unreadable (echappements)")

    def test_companion_that_cannot_be_read(self):
        folder = laid_night.lay(self.dossier / "laid")
        (folder / "backlog.py").write_text("def (:\n", encoding="utf-8")
        self.assert_refused(self.run_tool(folder / "night_file.py", *PLAGE), "night_file : module requis absent ou illisible (backlog)")

    def test_imported_by_another_module_it_still_raises(self):
        folder = laid_night.lay(self.dossier / "laid", companions=("backlog",))
        code = "import sys; sys.path.insert(0, sys.argv[1]); import night_file"
        done = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(folder)], capture_output=True, text=True, env=self.env(), stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("ModuleNotFoundError", done.stderr)

    def test_source_of_the_companion_unreadable_on_a_red_night(self):
        self.ecrire(self.lab / "ci" / "heavy.tsv", "fin\tverdict\tsuites_rouges\n2026-11-27T01:00:00\trouge\tbrakes\n")
        self.ecrire(self.donnees / "escapes.txt", "unreadable\n")
        done = self.dossier_de_nuit()
        self.assertEqual(done.code, 1, done.texte)
        section = done.sortie.split("## Nuit du trunk")[1].split("\n## ")[0]
        self.assertIn("suites rouges : brakes", section)
        self.assertIn("échappements : source illisible (links)", section)
        self.assertLess(section.index("suites rouges : brakes"), section.index("source illisible (links)"))


class Settings(Laid):
    def test_refused_before_the_other_arguments_are_judged(self):
        done = self.run_laid("--from", "tomorrow", with_settings=False)
        self.assert_refused(done, "night_file : réglages refusés (night_settings.json)")

    def test_refused_in_english(self):
        done = self.run_laid("--language", "en", with_settings=False)
        self.assert_refused(done, "night_file: settings refused (night_settings.json)")

    def test_wrong_language_counts_as_english(self):
        done = self.run_laid("--language", "xx", with_settings=False)
        self.assert_refused(done, "night_file: settings refused (night_settings.json)")

    def test_refused_in_english_by_default(self):
        folder = laid_night.lay(self.dossier / "laid", with_settings=False)
        done = self.run_tool(folder / "night_file.py", language=None)
        self.assert_refused(done, "night_file: settings refused (night_settings.json)")

    def test_help_without_settings_nor_companions(self):
        done = self.run_laid("--help", with_settings=False, companions=())
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("project time", " ".join(done.stdout.split()))
        self.assertNotIn("heure du projet", " ".join(done.stdout.split()))


class Values(AvecDossier):
    def test_values_of_the_project_shown(self):
        self.rapport_ci("rapport-20261127-010000-aaaaaaaaaaaa.txt", "2026-11-27 01:00:00")
        for number, seconds in enumerate((200, 250, 400), start=1):
            tree = f"{number:040x}"
            self.ecrire(self.donnees / "ci" / "before-push" / (tree + ".json"), json.dumps({"format": 1, "arbre": tree, "debut": "2026-11-25T12:00:00Z", "duree_s": seconds, "verdict": "vert"}))
        done = self.dossier_de_nuit()
        self.assertEqual(done.code, 0, done.texte)
        self.assertIn("| 2026-11-26 | 1 | 1 | 0 | 0 |", done.sortie)
        self.assertIn("\nPlage (heures de New York)", done.sortie)
        self.assertIn("chemin de poussée : 3 relevés, médiane 250 s, maximum 400 s, 1 au-delà de 300 s (33 %) ; cible médiane ≤ 300 s : tenue", done.sortie)

    def test_lane_older_than_its_limit(self):
        git(self.ws, "worktree", "add", "-q", "-b", "feature/bell", str(self.dossier / "wt-bell"), "main")
        (self.dossier / "wt-bell" / "x.txt").write_text("x", encoding="utf-8")
        git(self.dossier / "wt-bell", "add", "-A")
        git(self.dossier / "wt-bell", "commit", "-q", "-m", "x", date="2026-11-25T07:00:00-0500")
        for lane, proposed in (("A", True), ("B", False), (None, False)):
            with self.subTest(lane=lane):
                self.ecrire(self.ws / "lanes.tsv", "" if lane is None else f"feature/bell\t{lane}\n")
                done = self.dossier_de_nuit()
                [one] = [text for text in done.sortie.splitlines() if text.startswith("- feature/bell : ")]
                self.assertIn("2 jour(s)", one)
                self.assertEqual("Redécoupage proposé" in one, proposed, one)
                self.assertEqual("Voie non lue." in one, lane is None, one)

    def test_no_data_and_never_a_green_verdict(self):
        done = self.dossier_de_nuit()
        self.assertEqual(done.code, 0, done.texte)
        for source in ("rapports de passage du conteneur", "deliveries.tsv", "nuit du trunk", "chemin de poussée"):
            self.assertIn(f"aucune donnée ({source}).", done.sortie)
        self.assertNotIn("verdict de la nuit", done.sortie)


if __name__ == "__main__":
    unittest.main()
