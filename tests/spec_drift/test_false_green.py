"""
Tests des verts à tort de tools/spec_drift.py : une écriture que « openspec archive » applique, et que l'outil ne surveillait pas.

    python3 -I -m unittest discover -s tests/spec_drift -q

Arbres jetables faits dans les tests. Chaque cas accepte les deux corrections : lire l'écriture (rouge, code 1) ou la refuser (code 3).
Les écritures de ces cas ont été essayées à part avec « openspec archive » ; les tests n'appellent aucune commande OpenSpec.
"""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_check import Arbre, lancer, modifie  # noqa: E402

BASE = "### Requirement: Vue\nTexte de base.\n"
CHANGE = "### Requirement: Vue\nTexte du change.\n"


class Cas(unittest.TestCase):
    def jamais_vert_apres_derive(self, base, delta, avant, apres):
        """stamp, puis le bloc de main change : check ne doit pas rendre vert."""
        arbre = Arbre(self)
        arbre.base("cap", base)
        arbre.delta("chg", "cap", delta)
        code, lignes = lancer(arbre.racine, ["stamp", "chg"])
        if code == 3:
            return
        self.assertEqual(code, 0, lignes)
        self.assertIn(avant, base)
        arbre.base("cap", base.replace(avant, apres))
        code, lignes = lancer(arbre.racine)
        self.assertIn(code, (1, 3), lignes)


class TestDeuxDiesesSansEspace(Cas):
    def test_dans_la_base_le_texte_qui_suit_reste_surveille(self):
        base = BASE + "\n##42\nSuite un.\n"
        self.jamais_vert_apres_derive(base, modifie(CHANGE), "Suite un.", "Suite deux.")

    def test_dans_un_delta_l_exigence_suivante_reste_surveillee(self):
        base = BASE + "\n### Requirement: Autre\nAutre un.\n"
        delta = modifie(CHANGE, "##42\n", "### Requirement: Autre\nAutre du change.\n")
        self.jamais_vert_apres_derive(base, delta, "Autre un.", "Autre deux.")


class TestMarqueDOrdreDesOctets(Cas):
    def test_en_tete_de_delta_la_section_reste_lue(self):
        self.jamais_vert_apres_derive(BASE, chr(0xFEFF) + modifie(CHANGE), "de base", "de main")


class TestTitresEcritsAutrement(Cas):
    def test_titre_de_section_dans_une_autre_casse(self):
        delta = modifie(CHANGE).replace("MODIFIED Requirements", "Modified Requirements")
        self.jamais_vert_apres_derive(BASE, delta, "de base", "de main")

    def test_mot_cle_d_exigence_dans_une_autre_casse(self):
        delta = modifie(CHANGE.replace("Requirement:", "requirement:"))
        self.jamais_vert_apres_derive(BASE, delta, "de base", "de main")

    def test_deux_espaces_avant_le_mot_cle(self):
        delta = modifie(CHANGE.replace("### Requirement:", "###  Requirement:"))
        self.jamais_vert_apres_derive(BASE, delta, "de base", "de main")


@unittest.skipIf(os.geteuid() == 0, "root lit un dossier sans droit de lecture")
class TestDossierSansDroitDeLecture(unittest.TestCase):
    def fermer(self, dossier):
        dossier.chmod(0)
        self.addCleanup(dossier.chmod, 0o755)

    def test_check_refuse_au_lieu_de_rendre_vert(self):
        arbre = Arbre(self)
        arbre.base("cap", BASE)
        arbre.delta("chg", "cap", modifie(CHANGE))
        self.fermer(arbre.racine / "openspec/changes/chg/specs")
        code, lignes = lancer(arbre.racine)
        self.assertEqual(code, 3, lignes)

    def test_stamp_refuse_et_garde_bases_txt(self):
        arbre = Arbre(self)
        arbre.change_estampille()
        avant = arbre.bases("chg").read_bytes()
        self.fermer(arbre.racine / "openspec/changes/chg/specs")
        code, lignes = lancer(arbre.racine, ["stamp", "chg"])
        self.assertTrue(arbre.bases("chg").is_file(), lignes)
        self.assertEqual(arbre.bases("chg").read_bytes(), avant)
        self.assertEqual(code, 3, lignes)

    def test_changes_listable_mais_non_traversable(self):
        arbre = Arbre(self)
        arbre.base("cap", BASE)
        arbre.delta("chg", "cap", modifie(CHANGE))
        dossier = arbre.racine / "openspec/changes"
        dossier.chmod(0o444)
        self.addCleanup(dossier.chmod, 0o755)
        code, lignes = lancer(arbre.racine)
        self.assertEqual(code, 3, lignes)
