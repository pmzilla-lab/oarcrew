"""
The date of a night, and the next occurrence of the deadline after an instant. Invented settings: America/New_York, night from 21:00, deadline 05:00, late until 05:45.

    uv run python -I -B -m unittest discover -s tests/night_trunk -q
"""
import datetime as dt
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from night_helper import Banc, hexa  # noqa: E402
JOUR = "2026-12-10"   # the night of these cases
import nuit_trunk  # noqa: E402

UTC = dt.timezone.utc


def epoque(a, m, j, h, mi):
    return int(dt.datetime(a, m, j, h, mi, tzinfo=UTC).timestamp())


class JourDeNuit(unittest.TestCase):
    def setUp(self):
        self.b = Banc(self)

    def jour(self, a, m, j, h, mi):
        # h, mi: the wanted hour of the project; the instant does not depend on the zone of the machine
        from zoneinfo import ZoneInfo
        instant = dt.datetime(a, m, j, h, mi, tzinfo=ZoneInfo("America/New_York"))
        r = self.b.nuit("jour-de-nuit", "--instant", int(instant.timestamp()))
        self.assertEqual(r.code, 0, r.texte)
        return r.sortie.strip()

    def test_scenario_une_passe_finie_a_23_30_est_la_nuit_du_lendemain(self):
        self.assertEqual(self.jour(2026, 12, 10, 23, 30), "2026-12-11")

    def test_une_passe_de_04_30_est_la_nuit_du_jour(self):
        self.assertEqual(self.jour(2026, 12, 10, 4, 30), "2026-12-10")

    def test_the_night_starts_at_the_hour_of_the_project(self):
        self.assertEqual(self.jour(2026, 12, 10, 20, 59), "2026-12-10")
        self.assertEqual(self.jour(2026, 12, 10, 21, 0), "2026-12-11")

    def test_un_lancement_de_jour_garde_la_date_du_jour(self):
        self.assertEqual(self.jour(2026, 12, 10, 13, 0), "2026-12-10")

    def test_fin_de_mois_et_d_annee(self):
        self.assertEqual(self.jour(2026, 12, 31, 23, 0), "2027-01-01")
        self.assertEqual(self.jour(2026, 2, 28, 23, 0), "2026-03-01")

    def test_summer_time_and_the_date_of_the_project(self):
        # in New York, 2026-07-10 23:30 is the 11th at 03:30 UTC and 2026-07-10 00:30 is 04:30 UTC
        self.assertEqual(self.jour(2026, 7, 10, 23, 30), "2026-07-11")
        self.assertEqual(self.jour(2026, 7, 10, 0, 30), "2026-07-10")

    def test_instant_mal_forme_code_2(self):
        for valeur in ("demain", "-5", "1.5", ""):
            with self.subTest(valeur=valeur):
                r = self.b.nuit("jour-de-nuit", "--instant", valeur)
                self.assertEqual(r.code, 2)
                self.assertNotIn("invalid choice", r.erreur, "la sous-commande existe : seul l'instant est refusé")


class EcheanceApres(unittest.TestCase):
    def setUp(self):
        self.b = Banc(self)

    def conf(self, jour, apres, texte=None):
        args = ["configuration", "--jour", jour, "--apres", apres, "--json"]
        if texte is not None:
            args += ["--fichier", self.b.ecrire(self.b.tmp / "nuit-trunk.conf", texte)]
        r = self.b.nuit(*args)
        self.assertEqual(r.code, 0, r.texte)
        return r.json()["echeance_s"]

    def test_scenario_une_heure_deja_passee_donne_la_prochaine_occurrence(self):
        apres = epoque(2026, 12, 10, 15, 0)   # 10:00 in New York: 05:00 is gone
        self.assertEqual(self.conf("2026-12-10", apres), epoque(2026, 12, 11, 10, 0))

    def test_scenario_une_passe_dans_la_fenetre_d_indexation_a_son_echeance_tout_de_suite(self):
        apres = epoque(2026, 12, 10, 6, 0)   # 01:00, the key 00:55 is gone but the night is not over at 05:45
        self.assertEqual(self.conf("2026-12-10", apres, "trunk_echeance=00:55\n"), apres)

    def test_a_pass_after_late_until_keeps_la_prochaine_occurrence(self):
        apres = epoque(2026, 12, 10, 10, 47)   # 05:47, the key 05:42 is gone, after late_until
        self.assertEqual(self.conf("2026-12-10", apres, "trunk_echeance=05:42\n"), epoque(2026, 12, 11, 10, 42))

    def test_without_a_key_a_pass_between_the_deadline_and_late_until_a_son_echeance_tout_de_suite(self):
        apres = epoque(2026, 12, 10, 10, 20)   # 05:20
        self.assertEqual(self.conf("2026-12-10", apres), apres)

    def test_une_heure_a_venir_reste_celle_du_jour(self):
        apres = epoque(2026, 12, 10, 8, 0)   # 03:00
        self.assertEqual(self.conf("2026-12-10", apres), epoque(2026, 12, 10, 10, 0))

    def test_l_instant_exact_n_est_pas_apres_strictement(self):
        self.assertEqual(self.conf("2026-12-10", epoque(2026, 12, 10, 10, 0)), epoque(2026, 12, 11, 10, 0))

    def test_la_cle_ecrite_a_sa_valeur_par_defaut_vaut_la_cle_absente(self):
        apres = epoque(2026, 12, 10, 15, 0)
        self.assertEqual(self.conf("2026-12-10", apres, "trunk_echeance=05:00\n"), self.conf("2026-12-10", apres))
        self.assertEqual(self.conf("2026-12-10", apres, "trunk_echeance=05:00\n"), epoque(2026, 12, 11, 10, 0))

    def test_une_valeur_plus_basse_ecrite_passe_aussi_au_lendemain(self):
        apres = epoque(2026, 12, 10, 15, 0)
        self.assertEqual(self.conf("2026-12-10", apres, "trunk_echeance=04:15\n"), epoque(2026, 12, 11, 9, 15))

    def test_le_passage_a_l_heure_d_ete_n_ajoute_pas_86400_secondes(self):
        apres = epoque(2026, 3, 7, 13, 0)   # 7 March 2026 at 08:00; summer time starts in the night of the 8th
        attendu = epoque(2026, 3, 8, 9, 0)   # 05:00 summer time, 23 h after 05:00 winter time
        self.assertEqual(self.conf("2026-03-07", apres), attendu)
        self.assertNotEqual(attendu, epoque(2026, 3, 7, 10, 0) + 86400)

    def test_le_passage_a_l_heure_d_hiver(self):
        apres = epoque(2026, 10, 31, 13, 0)
        self.assertEqual(self.conf("2026-10-31", apres), epoque(2026, 11, 1, 10, 0))   # 05:00 winter time, 25 h after 05:00 summer time

    def test_apres_mal_forme_code_2(self):
        for valeur in ("hier", "-1", "1.5"):
            with self.subTest(valeur=valeur):
                r = self.b.nuit("configuration", "--jour", "2026-12-10", "--apres", valeur, "--json")
                self.assertEqual(r.code, 2)
                self.assertIn("--apres", r.erreur)


if __name__ == "__main__":
    unittest.main()