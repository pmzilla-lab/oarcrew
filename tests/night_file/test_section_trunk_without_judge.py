"""The trunk night section holds no judge line: verdict, red suites of a red night and the three counts, then the lines of the companion.
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_section_trunk import JOUR, AvecSection  # noqa: E402

INTERDITS = ("juge", "taux", "bissection", "revert", "suspension", "mode large", "refusée")
# allowed only at the start of the lines of the companion
PERMIS_SEULEMENT = ("échappement", "sélection")
DEBUTS_PERMIS = ("échappements : ", "socle : ")


class SansJuge(AvecSection):
    def verifie_sans_juge(self, s):
        for ligne in s.splitlines():
            for interdit in INTERDITS:
                self.assertNotIn(interdit, ligne.lower(), f"ligne du juge : {ligne}")
            for mot in PERMIS_SEULEMENT:
                if mot in ligne.lower():
                    self.assertTrue(ligne.removeprefix("- ").startswith(DEBUTS_PERMIS), f"« {mot} » hors des lignes échappements/socle : {ligne}")

    def test_scenario_nuit_rouge_le_matin(self):
        self.nuit(suites=("hooks",))
        self.mesure([(JOUR, "", 1, 0, 0, 0, 0, 0, 0, 0)])
        _, s = self.section()
        self.assertIn("verdict de la nuit : rouge", s)
        self.assertIn("suites rouges : hooks", s)
        self.assertIn("rouges nouveaux : 1", s)
        self.verifie_sans_juge(s)

    def test_scenario_nuit_verte_le_matin(self):
        self.nuit(verdict="vert")
        self.mesure([(JOUR, "", 0, 0, 0, 0, 0, 0, 0, 0)])
        _, s = self.section()
        for attendu in ("verdict de la nuit : vert", "rouges nouveaux : 0", "rouges déjà connus : 0"):
            self.assertIn(attendu, s)
        self.verifie_sans_juge(s)

    def test_scenario_lignes_des_echappements_appris_apres_celles_de_la_nuit(self):
        self.nuit(suites=("manual",))
        self.mesure([(JOUR, "", 1, 0, 0, 0, 0, 0, 0, 0)])
        self.ecrire(self.donnees / "escapes.txt", f"échappements : 1 liens appris (nuit {JOUR})\n  tools/a.py → manual\n")
        _, s = self.section()
        self.assertIn("rouges nouveaux : 1", s)
        self.assertIn(f"échappements : 1 liens appris (nuit {JOUR})", s)
        self.assertIn("  tools/a.py → manual", s)
        self.assertLess(s.index("rouges nouveaux : 1"), s.index("échappements : 1 liens appris"))
        self.verifie_sans_juge(s)

    def test_aucun_lien_appris_la_ligne_aucun_et_rien_du_juge(self):
        self.nuit(suites=("hooks",))
        self.mesure([(JOUR, "", 1, 0, 0, 0, 0, 0, 0, 0)])
        self.ecrire(self.donnees / "escapes.txt", "échappements : aucun\n")
        _, s = self.section()
        self.assertIn("échappements : aucun", s)
        self.verifie_sans_juge(s)

    def test_le_mot_echappement_hors_des_lignes_permises_est_refuse(self):
        # garde du verificateur lui-meme : une ligne qui ne commence pas par les debuts permis est refusee
        with self.assertRaises(AssertionError):
            self.verifie_sans_juge("verdict de la nuit : rouge\n- un échappement du juge manqué\n")
        with self.assertRaises(AssertionError):
            self.verifie_sans_juge("verdict de la nuit : rouge\n  échappements : 1 liens appris\n")

    def test_les_trois_comptes(self):
        self.nuit()
        self.mesure([(JOUR, "", 2, 0, 4, 3, 0, 0, 0, 0)])
        _, s = self.section()
        for attendu in ("rouges nouveaux : 2", "rouges déjà connus : 4", "instables : 3"):
            self.assertIn(attendu, s)

    def test_une_ancienne_ligne_a_commit_est_lue_sans_afficher_le_commit(self):
        # old lines are still read, with the column of a commit
        fautif = "d" * 40
        self.nuit()
        self.mesure([(JOUR, fautif, 2, 1, 0, 3, 1, 12, 0, 0)])
        r, s = self.section()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("rouges nouveaux : 2", s)
        self.assertNotIn(fautif[:7], r.sortie)

    def test_aucune_ligne_du_juge_malgre_les_vieux_enregistrements(self):
        self.nuit()
        self.mesure([(JOUR, "", 1, 1, 0, 0, 0, 20, 0, 0)])
        self.ecrire(self.donnees / "juge" / "mode-large.json", json.dumps({"format": 1, "date": JOUR, "taux": 0.2}))
        self.trace("a" * 40, complete=True, duree_s=900, verdict="vert")
        self.vieux_enregistrements()
        _, s = self.section()
        self.verifie_sans_juge(s)


if __name__ == "__main__":
    unittest.main()