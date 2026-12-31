"""
The measure file has exactly ten columns, the last two whole numbers; no migration.

    uv run python -I -B -m unittest discover -s tests/night_trunk -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from night_helper import Banc  # noqa: E402
import nuit_trunk  # noqa: E402

class LectureDixColonnes(unittest.TestCase):
    def setUp(self):
        self.b = Banc(self)

    def test_a_reviewer_column_that_is_not_an_integer_makes_the_source_unreadable(self):
        self.b.ecrire(self.b.donnees / "nuit" / "mesure.tsv", "2026-12-10\t\t1\t0\t0\t0\t1\t5\tx\t3\n")
        r = self.b.nuit("ligne-matin", "--donnees", self.b.donnees, "--jour", "2026-12-10")
        self.assertEqual(r.code, 4, r.texte)

    def test_une_ligne_a_huit_colonnes_rend_mesure_tsv_illisible(self):
        # strict reader of ten columns, no migration: a line of eight columns is an unreadable source
        contenus = {"toutes_a_huit": "2026-12-09\t\t1\t0\t0\t0\t1\t5\n2026-12-10\t\t1\t0\t0\t0\t1\t5\n",
                    "une_seule_a_huit": "2026-12-09\t\t1\t0\t0\t0\t1\t5\t0\t3\n2026-12-10\t\t1\t0\t0\t0\t1\t5\n"}
        for nom, contenu in contenus.items():
            self.b.ecrire(self.b.donnees / "nuit" / "mesure.tsv", contenu)
            for commande in (("ligne-matin", "--donnees", self.b.donnees, "--jour", "2026-12-10"),):
                with self.subTest(contenu=nom, commande=commande[0]):
                    r = self.b.nuit(*commande)
                    self.assertEqual(r.code, 4, r.texte)
                    self.assertIn("unreadable source (mesure)", r.erreur)
                    self.assertNotIn("Traceback", r.erreur)

    def test_un_fichier_entierement_a_huit_colonnes_est_illisible_pour_la_fonction(self):
        chemin = self.b.ecrire(self.b.donnees / "nuit" / "mesure.tsv", "2026-12-10\t\t1\t0\t0\t0\t1\t5\n")
        with self.assertRaises(nuit_trunk.Illisible):
            nuit_trunk.lire_mesures(chemin)

    def test_neuf_colonnes_sont_aussi_illisibles(self):
        chemin = self.b.ecrire(self.b.donnees / "nuit" / "mesure.tsv", "2026-12-10\t\t1\t0\t0\t0\t1\t5\t0\n")
        with self.assertRaises(nuit_trunk.Illisible):
            nuit_trunk.lire_mesures(chemin)

if __name__ == "__main__":
    unittest.main()