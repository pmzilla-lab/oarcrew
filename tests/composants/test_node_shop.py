"""Node of the shop : genre `node-runtime` et version lue dans `shop/.node-version`. Fichiers
de version inventés sous des dossiers temporaires, aucun réseau.

    uv run --with pyyaml python -m unittest discover -s tests/composants -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from component_case import AvecDepot  # noqa: E402
from node_case import with_shop_node  # noqa: E402


class Inventaire(AvecDepot):
    def test_genre_accepte_et_version_lue_dans_le_fichier(self):
        with_shop_node(self.depot, "90.1.0\n")
        code, sortie, _ = self.inventaire("--verify")
        self.assertEqual(code, 0, sortie)
        self.assertIn("node-shop · node-runtime · 90.1.0 · shop/.node-version", sortie)
        self.assertIn("Inventory up to date: 22 component(s)", sortie)

    def test_le_node_de_bmad_reste_non_epingle(self):
        with_shop_node(self.depot)
        _, sortie, _ = self.inventaire()
        self.assertIn("node · tool · not pinned · not pinned (fnm)", sortie)

    def test_contenu_invalide_refuse(self):
        for contenu in ("lts/*", "v90.1.0", "90.1", "latest", "90.x.0", "", "Iron"):
            with self.subTest(contenu=contenu):
                with_shop_node(self.depot, contenu)
                code, sortie, _ = self.inventaire()
                self.assertEqual(code, 1, sortie)
                self.assertIn(f"invalid Node of the shop version: {contenu.strip()} (expected MAJOR.MINOR.PATCH)", sortie)

    def test_contenu_invalide_jamais_affiche_en_entier(self):
        longue = "x" * 200
        for contenu, apercu in (("90.1.0 \n90.2.0", "90.1.0 …"), (longue, "x" * 40 + " …"),
                                ("lts/*\nligne-secrete-a-ne-pas-afficher\n", "lts/* …")):
            with self.subTest(contenu=contenu[:20]):
                with_shop_node(self.depot, contenu)
                code, sortie, _ = self.inventaire()
                self.assertEqual(code, 1, sortie)
                self.assertIn(f"invalid Node of the shop version: {apercu} (expected MAJOR.MINOR.PATCH)", sortie)
                self.assertNotIn("90.2.0", sortie)
                self.assertNotIn("x" * 41, sortie)
                self.assertNotIn("ligne-secrete", sortie)

    def test_fichier_sans_entree(self):
        with_shop_node(self.depot, entree_presente=False)
        code, sortie, _ = self.inventaire("--verify")
        self.assertEqual(code, 1)
        self.assertIn("Component to add to the inventory: node-shop (declared in shop/.node-version)", sortie)

    def test_entree_sans_fichier(self):
        with_shop_node(self.depot, version=None)
        code, sortie, _ = self.inventaire("--verify")
        self.assertEqual(code, 1)
        self.assertIn("Component to remove from the inventory: node-shop", sortie)

    def test_sans_fichier_ni_entree_rien_ne_change(self):
        code, sortie, _ = self.inventaire("--verify")
        self.assertEqual(code, 0, sortie)
        self.assertNotIn("node-shop", sortie)

    def test_aucun_fichier_ecrit(self):
        with_shop_node(self.depot)
        self.depot.fichiers_initiaux = {p: p.read_bytes() for p in self.depot.racine.rglob("*") if p.is_file()}
        self.inventaire("--verify")
        self.assertEqual(self.depot.inchange(), [])


if __name__ == "__main__":
    unittest.main()