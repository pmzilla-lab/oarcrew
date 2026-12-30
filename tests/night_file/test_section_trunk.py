"""The trunk night section of the night file, read from the throwaway data folder. Invented settings and companions only.

    python3 -I -B -m unittest discover -s tests/night_file -q
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_night_file import PLAGE, AvecDossier, HEX  # noqa: E402

JOUR = "2026-11-27"   # la fin de la plage de test_night_file.PLAGE
FAUTIF = "d" * 40   # seulement pour les vieux enregistrements : la mesure ne nomme plus aucun commit
INTERDITS = ("bissection", "revert", "retour au dernier vert", "suspension", "fautif", "drapeau", "ombre")


class AvecSection(AvecDossier):
    def nuit(self, jour=JOUR, verdict="rouge", suites=("alpha", "beta")):
        """The line of the heavy proof of the night, at the place of the settings; its end falls in the range."""
        entete = "debut\tfin\tsecondes\tsommet\tdernier_vert\tverdict\tetape\tsuites_rouges\tinstables\tlentes\tsuites_vertes"
        ligne = "\t".join([f"{jour}T01:00:04", f"{jour}T01:37:37", "2253", "e" * 40, "f" * 40, verdict, "conteneur" if verdict == "rouge" else "", ",".join(suites) if verdict == "rouge" else "", "", "", ""])
        self.ecrire(self.lab / "ci" / "heavy.tsv", entete + "\n" + ligne + "\n")

    def vieux_enregistrements(self, jour=JOUR):
        """Old records of the data folder that no tool reads."""
        self.ecrire(self.donnees / "nuit" / jour / "bissection.json", json.dumps({"format": 1, "sommet_rouge": "e" * 40, "dernier_vert": HEX, "suites_rouges": ["alpha"], "etapes": [], "fautif": FAUTIF, "raison": None}))
        self.ecrire(self.donnees / "nuit" / jour / "action.json", json.dumps({"format": 1, "action": "revert", "code": 0, "commit": FAUTIF, "drapeaux": None, "suspension": "levee"}))

    def trace(self, nom, jour=JOUR, **champs):
        base = {"complete": False, "duree_s": 10, "budget_s": 600, "verdict": "vert"}
        base.update(champs)
        self.ecrire(self.donnees / "juge" / jour / (nom + ".json"), json.dumps(base))

    def mesure(self, lignes):
        self.ecrire(self.donnees / "nuit" / "mesure.tsv", "".join("\t".join(map(str, l)) + "\n" for l in lignes))

    def section(self):
        r = self.dossier_de_nuit()
        self.assertIn(r.code, (0, 1), r.texte)
        bas = r.sortie.lower()
        debut = bas.find("nuit du trunk")
        self.assertGreaterEqual(debut, 0, "la section « nuit du trunk » est absente :\n" + r.sortie)
        suite = r.sortie[debut:]
        fin = suite.find("\n#", 1)
        return r, (suite if fin < 0 else suite[:fin])




class Contenu(AvecSection):
    def lignes(self, s):
        return [l.lstrip("- ").strip() for l in s.splitlines()]

    def test_plusieurs_suites_rouges_dans_l_ordre_de_la_ligne(self):
        self.nuit(suites=("alpha", "beta"))
        _, s = self.section()
        self.assertIn("suites rouges : alpha, beta", s)

    def test_trunk_lines_in_english(self):
        self.nuit(suites=("alpha", "beta"))
        self.mesure([(JOUR, "", 1, 0, 2, 3, 0, 0, 0, 0)])
        r = self.dossier_de_nuit(*PLAGE, "--language", "en")
        section = r.sortie.split("## Trunk night")[1].split("\n## ")[0]
        for expected in ("night verdict: rouge", "red suites: alpha, beta", "new reds: 1", "reds already known: 2", "unstable: 3"):
            self.assertIn(expected, section)
        for french in ("verdict de la nuit", "suites rouges", "rouges nouveaux", "rouges déjà connus", "instables :"):
            self.assertNotIn(french, section)

    def test_scenario_nuit_impossible_le_verdict_sans_suites_rouges(self):
        self.nuit(verdict="impossible")
        _, s = self.section()
        self.assertIn("verdict de la nuit : impossible", s)
        self.assertNotIn("suites rouges", s)

    def test_nuit_verte_le_verdict_vert(self):
        self.nuit(verdict="vert")
        _, s = self.section()
        self.assertIn("verdict de la nuit : vert", s)
        self.assertNotIn("suites rouges", s)

    def test_de_vieux_enregistrements_de_bissection_et_d_action_ne_sont_lus_par_personne(self):
        self.nuit()
        self.vieux_enregistrements()
        r, s = self.section()
        self.assertEqual(r.code, 0, r.texte)
        for ligne in self.lignes(s):
            for interdit in INTERDITS:
                self.assertFalse(ligne.lower().startswith(interdit), f"ligne de gel : {ligne}")
        self.assertNotIn(FAUTIF[:7], r.sortie)

class Sources(AvecSection):


    def test_sans_aucune_donnee_de_nuit_la_section_dit_qu_il_n_y_a_pas_de_donnee_et_le_code_reste_0(self):
        r, s = self.section()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("aucune donnée", s.lower())

    def test_la_section_n_ecrit_rien_dans_le_dossier_de_donnees(self):
        self.nuit()
        self.trace("a" * 40, verdict="absent")
        avant = self.instantane()
        self.section()
        self.assertEqual(self.instantane(), avant)

    def test_aucun_chemin_ni_nom_ne_sort_de_la_section(self):
        self.nuit()
        r, s = self.section()
        self.assertNotIn(str(self.donnees), s)
        self.assertNotIn(str(self.dossier), s)


if __name__ == "__main__":
    unittest.main()