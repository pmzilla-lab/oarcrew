"""A source found absent is "no data"; any other failure to read it is said unreadable in its section, with code 1, the other sections being produced.

    python3 -I -B -m unittest discover -s tests/night_file -q
"""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laid_night  # noqa: E402
from test_night_file import PLAGE, AvecDossier  # noqa: E402

HEADER = "debut\tfin\tsecondes\tsommet\tdernier_vert\tverdict\tetape\tsuites_rouges\tinstables\tlentes\tsuites_vertes"
TWELVE = HEADER + "\tphases"
UNREADABLE_HEAVY = "illisible : nuit du trunk (preuve lourde)."
NIGHT = ("--from", "2026-11-26 21:00", "--until", "2026-11-27 06:00")


def line(fin, verdict="vert", suites=""):
    return "\t".join(["2026-11-26T22:00:00", fin, "60", "e" * 40, "f" * 40, verdict, "", suites, "", "", ""])


class Sources(AvecDossier):
    def heavy(self, *lines, header=HEADER, end="\n"):
        self.ecrire(self.lab / "ci" / "heavy.tsv", header + "\n" + "\n".join(lines) + end)

    def night(self, *args):
        return self.dossier_de_nuit(*NIGHT, *args)

    def close(self, path):
        mode = path.stat().st_mode
        self.addCleanup(os.chmod, path, mode)
        os.chmod(path, 0)

    def assert_heavy_refused(self, result):
        self.assertEqual(result.code, 1, result.texte)
        self.assertIn(UNREADABLE_HEAVY, result.sortie)
        self.assertNotIn("verdict de la nuit", result.sortie)


class HeavyProof(Sources):
    def test_file_without_the_right_to_read_it(self):
        self.heavy(line("2026-11-26T23:00:00"))
        self.close(self.lab / "ci" / "heavy.tsv")
        result = self.night()
        self.assert_heavy_refused(result)
        section = result.sortie.split("## Nuit du trunk")[1].split("\n## ")[0]
        self.assertNotIn("aucune donnée", section)
        self.assertIn("## Chemin de poussée (7 jours)", result.sortie)

    def test_empty_file_then_no_verdict_column(self):
        for content in ("", HEADER.replace("verdict", "result") + "\n" + line("2026-11-26T23:00:00") + "\n"):
            with self.subTest(content=content[:20]):
                self.ecrire(self.lab / "ci" / "heavy.tsv", content)
                self.assert_heavy_refused(self.night())

    def test_refusal_in_english(self):
        self.ecrire(self.lab / "ci" / "heavy.tsv", "")
        result = self.night("--language", "en")
        self.assertEqual(result.code, 1, result.texte)
        self.assertIn("unreadable: trunk night (heavy proof).", result.sortie)

    def test_red_line_cut_after_a_green_one(self):
        green = line("2026-11-26T23:00:00")
        for cut in (line("x", "rouge", "brakes"), "\t".join(line("2026-11-27T02:00:00", "rouge").split("\t")[:4])):
            with self.subTest(cut=cut[-20:]):
                self.heavy(green, cut, end="")
                self.assert_heavy_refused(self.night())

    def test_lines_stuck_together(self):
        for day in ("2026-11-26", "2026-11-25"):
            with self.subTest(day=day):
                first = "\t".join(line(day + "T23:00:00").split("\t")[:6]) + "\t"
                self.heavy(first + line("2026-11-27T02:00:00", "rouge", "brakes") + "\t", header=TWELVE)
                self.assert_heavy_refused(self.night())

    def test_unknown_verdict(self):
        self.heavy(line("2026-11-26T23:00:00", "rou"))
        self.assert_heavy_refused(self.night())

    def test_wrong_line_before_a_line_that_ends_before_the_range(self):
        cut = "\t".join(line("2026-11-25T02:00:00").split("\t")[:4])
        self.heavy(cut, line("2026-11-25T23:00:00"), line("2026-11-26T23:00:00"))
        result = self.night()
        self.assertEqual(result.code, 0, result.texte)
        self.assertIn("verdict de la nuit : vert", result.sortie)

    def test_wrong_line_after_a_line_that_ends_after_the_range(self):
        self.heavy(line("2026-11-26T23:00:00"), line("2026-11-27T08:00:00"), line("2026-11-27T09:00:00", "rou"))
        result = self.night()
        self.assertEqual(result.code, 0, result.texte)
        self.assertIn("verdict de la nuit : vert", result.sortie)

    def test_fewer_columns_with_end_and_verdict_is_right(self):
        self.heavy("\t".join(line("2026-11-26T23:00:00").split("\t")[:6]))
        result = self.night()
        self.assertEqual(result.code, 0, result.texte)
        self.assertIn("verdict de la nuit : vert", result.sortie)


class ClosedFolders(Sources):
    """A closed folder above a source is never an absence."""

    def setUp(self):
        super().setUp()
        values = laid_night.settings()
        values["files"]["push_journal"] = "journal/push.jsonl"   # apart from the push records, so that one folder is closed at a time
        self.tool = laid_night.lay(self.dossier / "tools-apart", values=values) / "night_file.py"

    def run_apart(self):
        import subprocess
        done = subprocess.run([sys.executable, "-I", "-B", str(self.tool), "--language", "fr", *NIGHT], capture_output=True, text=True, env=self.env(), stdin=subprocess.DEVNULL, cwd=str(self.dossier))
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        return done.stdout

    def record(self):
        tree = "a" * 40
        self.ecrire(self.donnees / "ci" / "before-push" / (tree + ".json"), json.dumps({"format": 1, "arbre": tree, "debut": "2026-11-25T12:00:00Z", "duree_s": 100, "verdict": "vert"}))

    def test_measure_of_the_night(self):
        (self.donnees / "nuit").mkdir()
        self.close(self.donnees / "nuit")
        self.assertIn("illisible : nuit du trunk (mesure).", self.run_apart())

    def test_heavy_proof(self):
        self.heavy(line("2026-11-26T23:00:00"))
        self.close(self.lab / "ci")
        self.assertIn(UNREADABLE_HEAVY, self.run_apart())

    def test_deliveries(self):
        self.livraisons(["2026-11-27\tdev-code\tfeature/a\tfaite\n"])
        self.close(self.etapes)
        self.assertIn("illisible : deliveries.tsv (fichier).", self.run_apart())

    def test_pass_reports_and_push_records(self):
        self.record()
        self.close(self.donnees / "ci")
        text = self.run_apart()
        self.assertIn("illisible : rapports de passage du conteneur (fichier).", text)
        self.assertIn("illisible : chemin de poussée (fichier).", text)

    def test_push_journal(self):
        self.record()
        self.ecrire(self.donnees / "journal" / "push.jsonl", "")
        self.close(self.donnees / "journal")
        self.assertIn("journal des poussées : illisible, durée de l'enveloppe non comptée", self.run_apart())

    def test_report_folder_without_the_right_to_read_it_then_the_record_folder(self):
        for folder, expected in ((self.donnees / "ci", "illisible : rapports de passage du conteneur (fichier)."),
                                 (self.donnees / "ci" / "before-push", "illisible : chemin de poussée (fichier).")):
            with self.subTest(folder=folder.name):
                folder.mkdir(parents=True, exist_ok=True)
                os.chmod(folder, 0o300)
                try:
                    self.assertIn(expected, self.run_apart())
                finally:
                    os.chmod(folder, 0o700)


if __name__ == "__main__":
    unittest.main()
