"""The trunk night section reads the last line of the heavy proof by name: a twelfth column changes neither verdict nor red suites.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_section_trunk import JOUR, AvecSection  # noqa: E402


class DouzeColonnes(AvecSection):
    def nuit_douze(self, jour=JOUR, suites=("alpha", "beta")):
        entete = "debut\tfin\tsecondes\tsommet\tdernier_vert\tverdict\tetape\tsuites_rouges\tinstables\tlentes\tsuites_vertes\tphases"
        ligne = "\t".join([f"{jour}T01:00:04", f"{jour}T01:37:37", "2253", "e" * 40, "f" * 40, "rouge", "conteneur", ",".join(suites), "", "", "", "attente=1,conteneur=2000,autre=252"])
        self.ecrire(self.lab / "ci" / "heavy.tsv", entete + "\n" + ligne + "\n")

    def test_la_section_est_la_meme_avec_la_douzieme_colonne(self):
        self.nuit()
        _, onze = self.section()
        self.nuit_douze()
        _, douze = self.section()
        self.assertIn("suites rouges : alpha, beta", douze)
        self.assertEqual(douze, onze)


if __name__ == "__main__":
    unittest.main()