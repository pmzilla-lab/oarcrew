"""
A question mark outside the column of the pushes, and digits that are not ASCII, make the measure file unreadable.

    uv run python -I -B -m unittest discover -s tests/night_trunk -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from night_helper import Banc  # noqa: E402
JOUR = "2026-12-10"
import nuit_trunk  # noqa: E402


class PousseesInconnues(unittest.TestCase):
    def setUp(self):
        self.b = Banc(self)

    def test_un_point_d_interrogation_ailleurs_que_dans_les_poussees_est_illisible(self):
        for ligne in (JOUR + "\t\t?\t0\t0\t0\t0\t5\t0\t0", JOUR + "\t\t0\t0\t?\t0\t0\t5\t0\t0", JOUR + "\t\t0\t0\t0\t0\t?\t5\t0\t0"):
            with self.subTest(ligne=ligne):
                self.b.ecrire(self.b.donnees / "nuit" / "mesure.tsv", ligne + "\n")
                r = self.b.nuit("ligne-matin", "--donnees", self.b.donnees, "--jour", JOUR)
                self.assertEqual(r.code, 4, r.texte)


class ChiffresNonAscii(unittest.TestCase):
    def setUp(self):
        self.b = Banc(self)

    def test_scenario_un_chiffre_non_ascii_est_une_source_illisible_jamais_une_trace(self):
        for chiffre in ("²", chr(0xFF11), chr(0x663)):
            for colonne in (2, 7, 8, 9):
                with self.subTest(chiffre=chiffre, colonne=colonne):
                    champs = [JOUR, "", "0", "0", "0", "0", "0", "5", "0", "0"]
                    champs[colonne] = chiffre
                    self.b.ecrire(self.b.donnees / "nuit" / "mesure.tsv", "\t".join(champs) + "\n")
                    for commande in (("ligne-matin", "--donnees", self.b.donnees, "--jour", JOUR),):
                        r = self.b.nuit(*commande)
                        self.assertEqual(r.code, 4, r.texte)
                        self.assertIn("unreadable source (mesure)", r.erreur)
                        self.assertNotIn("Traceback", r.erreur)

    def test_les_chiffres_ascii_restent_lus(self):
        self.b.ecrire(self.b.donnees / "nuit" / "mesure.tsv", JOUR + "\t\t0\t0\t0\t0\t0\t5\t0\t0\n")
        self.assertEqual(self.b.nuit("ligne-matin", "--donnees", self.b.donnees, "--jour", JOUR).code, 0)

    def test_la_fonction_leve_illisible_pas_valueerror(self):
        chemin = self.b.ecrire(self.b.donnees / "nuit" / "mesure.tsv", JOUR + "\t\t²\t0\t0\t0\t0\t5\t0\t0\n")
        with self.assertRaises(nuit_trunk.Illisible):
            nuit_trunk.lire_mesures(chemin)


if __name__ == "__main__":
    unittest.main()