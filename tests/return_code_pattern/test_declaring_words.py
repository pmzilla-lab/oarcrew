"""
tools/return_code_pattern.py : local, export, declare et readonly rendent 0 et perdent le code du test, comme une affectation.

    python3 -m unittest discover -s tests/return_code_pattern -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import return_code_pattern as mcr  # noqa: E402

FONCTION = "controle"


class TestMotDeclarant(unittest.TestCase):
    def signalee(self, ligne):
        self.assertEqual(mcr.occurrences(ligne + "\n", FONCTION), [(1, ligne)])

    def chacun(self, valeur, avant="[ -f a ]; "):
        for mot in ("local", "export", "declare", "readonly"):
            with self.subTest(mot):
                self.signalee(f'{avant}{mot} X={valeur}; controle "a" $?')

    def test_valeur_simple(self):
        self.chacun('"x"')

    def test_substitution_apres_un_test(self):
        self.chacun('"$(cat f)"')

    def test_substitution_sans_commande_avant(self):
        """Le mot déclarant masque aussi le code de la commande substituée."""
        self.chacun('"$(cat f)"', avant="")


if __name__ == "__main__":
    unittest.main()
