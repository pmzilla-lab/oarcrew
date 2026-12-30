"""
Verts à tort de tools/spec_drift.py : un titre de delta mal écrit fait ignorer une exigence sans message.

    python3 -I -m unittest discover -s tests/spec_drift -q

Arbres jetables faits dans les tests.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_check import BLOC_CHANGE, Arbre, lancer, modifie  # noqa: E402

DOUTEUX = {
    "section sans s": modifie(BLOC_CHANGE).replace("## MODIFIED Requirements", "## MODIFIED Requirement"),
    "exigence à deux dièses": modifie(BLOC_CHANGE.replace("### Requirement:", "## Requirement:")),
}


class TestTitreQuiCacheUneExigence(unittest.TestCase):
    def arbre(self, delta):
        arbre = Arbre(self)
        arbre.change_estampille()
        arbre.delta("chg", "cap", delta)
        return arbre

    def test_check_sans_bases_txt_refuse(self):
        for nom, delta in DOUTEUX.items():
            with self.subTest(nom):
                arbre = self.arbre(delta)
                arbre.bases("chg").unlink()
                code, lignes = lancer(arbre.racine)
                self.assertEqual(code, 3, lignes)

    def test_check_avec_bases_txt_refuse(self):
        for nom, delta in DOUTEUX.items():
            with self.subTest(nom):
                code, lignes = lancer(self.arbre(delta).racine)
                self.assertEqual(code, 3, lignes)

    def test_stamp_refuse_et_garde_bases_txt(self):
        for nom, delta in DOUTEUX.items():
            with self.subTest(nom):
                arbre = self.arbre(delta)
                avant = arbre.bases("chg").read_bytes()
                code, lignes = lancer(arbre.racine, ["stamp", "chg"])
                self.assertTrue(arbre.bases("chg").is_file(), lignes)
                self.assertEqual(arbre.bases("chg").read_bytes(), avant)
                self.assertEqual(code, 3, lignes)


if __name__ == "__main__":
    unittest.main()
