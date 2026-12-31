"""
The measure of the night: new red suites, suites already known red and unstable suites apart, no commit named, no selection read. Uses no setting.

    uv run python -I -B -m unittest discover -s tests/night_trunk -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from night_helper import Banc  # noqa: E402

JOUR = "2026-12-14"


class AvecMesure(unittest.TestCase):
    def setUp(self):
        self.b = Banc(self, 2)

    def mesurer(self, *supplement, suites="hooks"):
        return self.b.nuit("mesure", "--donnees", self.b.donnees, "--jour", JOUR, "--suites", suites, *supplement)

    def lignes_mesure(self):
        chemin = self.b.donnees / "nuit" / "mesure.tsv"
        return [l.split("\t") for l in chemin.read_text(encoding="utf-8").splitlines() if l]


class Classes(AvecMesure):
    def test_scenario_rouge_nouveau(self):
        r = self.mesurer()
        self.assertEqual(r.code, 0, r.texte)
        for attendu in ("new reds: 1", "reds already known: 0", "unstable: 0"):
            self.assertIn(attendu, r.sortie)

    def test_scenario_rouge_deja_connu(self):
        r = self.mesurer("--connues", "hooks")
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("new reds: 0", r.sortie)
        self.assertIn("reds already known: 1", r.sortie)

    def test_scenario_suite_instable_comptee_a_part_et_dans_aucune_classe(self):
        r = self.mesurer("--instables", "hooks")
        self.assertEqual(r.code, 0, r.texte)
        for attendu in ("unstable: 1", "new reds: 0", "reds already known: 0"):
            self.assertIn(attendu, r.sortie)

    def test_chaque_suite_dans_une_seule_classe_json(self):
        r = self.mesurer("--connues", "gamma", "--instables", "delta", "--json", suites="alpha,gamma,delta")
        self.assertEqual(r.code, 0, r.texte)
        j = r.json()
        self.assertEqual((j["nouvelles"], j["deja_connues"], j["instables"]), (["alpha"], ["gamma"], 1))
        for ancien in ("echappees", "environnement", "poussees_du_jour", "fautif"):
            self.assertNotIn(ancien, j)

    def test_nuit_verte_aucune_classe(self):
        r = self.mesurer("--verte", suites="")
        self.assertEqual(r.code, 0, r.texte)
        for attendu in ("new reds: 0", "reds already known: 0", "unstable: 0"):
            self.assertIn(attendu, r.sortie)

    def test_la_mesure_ne_nomme_aucun_commit(self):
        r = self.mesurer()
        for commit in self.b.commits:
            self.assertNotIn(commit, r.texte)


class SansSelection(AvecMesure):
    def test_scenario_aucune_selection_ni_mode_large_n_est_ouvert(self):
        # des fichiers illisibles : une lecture planterait (code 4) ; la mesure les ignore
        self.b.ecrire(self.b.donnees / "selection" / (self.b.arbre(self.b.commits[2]) + ".json"), "{pas du json")
        self.b.ecrire(self.b.donnees / "juge" / "mode-large.json", "{pas du json")
        self.b.poussees([("2026-12-13T10:00:00Z", "poussee", self.b.commits[0], self.b.commits[2], "selection")])
        r = self.mesurer()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("new reds: 1", r.sortie)
        self.assertNotIn("juge", r.texte.lower())
        self.assertNotIn("judge", r.texte.lower())

    def test_la_sous_commande_taux_n_existe_plus(self):
        r = self.b.nuit("taux", "--donnees", self.b.donnees, "--fenetre", 10, "--seuil", 0.1, "--jour", JOUR)
        self.assertEqual(r.code, 2, r.texte)


class Ecriture(AvecMesure):
    def test_la_ligne_ecrite_garde_les_positions_et_les_anciennes_lignes(self):
        ancienne = "2026-12-08\t" + "d" * 40 + "\t1\t0\t0\t0\t1\t4\t0\t0"
        self.b.ecrire(self.b.donnees / "nuit" / "mesure.tsv", ancienne + "\n")
        r = self.mesurer("--ecrire", "--connues", "beta", suites="alpha,beta")
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn([JOUR, "", "1", "0", "1", "0", "0", "0", "0", "0"], self.lignes_mesure())
        self.assertIn(ancienne.split("\t"), self.lignes_mesure())

    def test_une_passe_verte_apres_une_passe_rouge_la_meme_nuit_n_efface_pas_les_rouges(self):
        # the red counts of the day stay, the other lines too
        autre = "2026-12-09\t\t1\t0\t0\t0\t0\t10\t0\t0"
        self.b.ecrire(self.b.donnees / "nuit" / "mesure.tsv", autre + "\n")
        self.assertEqual(self.mesurer("--ecrire", "--connues", "beta", "--instables", "gamma", suites="alpha,beta,gamma").code, 0)
        rouge = [JOUR, "", "1", "0", "1", "1", "0", "0", "0", "0"]
        self.assertIn(rouge, self.lignes_mesure())
        self.assertEqual(self.mesurer("--verte", "--ecrire", suites="").code, 0)
        self.assertEqual(self.lignes_mesure(), [autre.split("\t"), rouge], "la passe verte ne remet aucun compte rouge à 0")

    def test_une_passe_sans_suite_apres_une_passe_rouge_n_efface_pas_les_rouges(self):
        # la passe « impossible » (aucune suite lue, ni nuit verte déclarée) ne doit pas non plus effacer la ligne rouge du jour
        self.assertEqual(self.mesurer("--ecrire", suites="alpha").code, 0)
        rouge = [JOUR, "", "1", "0", "0", "0", "0", "0", "0", "0"]
        self.assertIn(rouge, self.lignes_mesure())
        self.mesurer("--ecrire", suites="")
        self.assertEqual([l for l in self.lignes_mesure() if l[0] == JOUR], [rouge])

    def test_un_second_passage_remplace_la_ligne_du_jour(self):
        self.mesurer("--ecrire")
        self.mesurer("--ecrire")
        self.assertEqual(sum(1 for l in self.lignes_mesure() if l[0] == JOUR), 1)

    def test_une_mesure_non_utf8_code_4_rien_d_ecrit(self):
        chemin = self.b.donnees / "nuit" / "mesure.tsv"
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(b"2026-12-08\t\t1\t0\t0\t0\t0\t\xff\xfe\t0\t0\n")
        avant = chemin.read_bytes()
        r = self.mesurer("--ecrire")
        self.assertEqual(r.code, 4, r.texte)
        self.assertIn("unreadable source (mesure)", r.erreur)
        self.assertNotIn("Traceback", r.erreur)
        self.assertEqual(chemin.read_bytes(), avant)

    def test_sans_ecrire_rien_n_est_ecrit(self):
        self.mesurer()
        self.assertFalse((self.b.donnees / "nuit" / "mesure.tsv").exists())
        self.assertFalse((self.b.donnees / "juge").exists())


if __name__ == "__main__":
    unittest.main()