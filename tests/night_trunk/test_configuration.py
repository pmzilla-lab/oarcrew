"""
The configuration file of the night and its default, the deadline of the project in its own time zone. Invented settings: America/New_York, deadline 05:00.

    uv run python -I -B -m unittest discover -s tests/night_trunk -q
"""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from night_helper import Banc  # noqa: E402

UTC = dt.timezone.utc


def epoque(annee, mois, jour, heure, minute):
    return int(dt.datetime(annee, mois, jour, heure, minute, tzinfo=UTC).timestamp())


class AvecConfiguration(unittest.TestCase):
    def setUp(self):
        self.b = Banc(self)

    def lire(self, texte=None, jour="2026-12-10"):
        args = ["configuration", "--jour", jour, "--json"]
        if texte is not None:
            args += ["--fichier", self.b.ecrire(self.b.tmp / "nuit-trunk.conf", texte)]
        return self.b.nuit(*args)


class Defauts(AvecConfiguration):
    def test_without_a_file_the_deadline_of_the_project(self):
        r = self.lire()
        self.assertEqual(r.code, 0, r.texte)
        j = r.json()
        self.assertEqual(j["echeance"], "05:00")

    def test_fichier_absent_les_defauts(self):
        r = self.b.nuit("configuration", "--jour", "2026-12-10", "--fichier", self.b.tmp / "absent.conf", "--json")
        self.assertEqual(r.code, 0, r.texte)
        self.assertEqual(r.json()["echeance"], "05:00")

    def test_fichier_de_commentaires_les_defauts(self):
        r = self.lire("# rien\n\n# trunk_fenetre=3\n")
        self.assertEqual(r.code, 0, r.texte)
        self.assertEqual(r.json()["echeance"], "05:00")

    def test_default_deadline_in_winter(self):
        self.assertEqual(self.lire(jour="2026-12-10").json()["echeance_s"], epoque(2026, 12, 10, 10, 0))

    def test_default_deadline_in_summer(self):
        self.assertEqual(self.lire(jour="2026-07-10").json()["echeance_s"], epoque(2026, 7, 10, 9, 0))

    def test_l_echeance_ne_depend_pas_du_fuseau_de_la_machine(self):
        # the machine is in Pacific/Auckland: 05:00 there would be 16:00 UTC of the day before
        instant = self.lire(jour="2026-12-10").json()["echeance_s"]
        self.assertNotEqual(instant, epoque(2026, 12, 9, 16, 0))
        self.assertEqual(instant, epoque(2026, 12, 10, 10, 0))


class Cles(AvecConfiguration):
    def test_chaque_cle_change_sa_valeur_et_laisse_les_autres_aux_defauts(self):
        r = self.lire("trunk_echeance=05:15\n")
        self.assertEqual(r.json()["echeance"], "05:15")
        self.assertEqual(r.json()["echeance_s"], epoque(2026, 12, 10, 10, 15))

    def test_les_trois_cles_ensemble_avec_commentaires_lignes_vides_et_cle_inconnue(self):
        r = self.lire("# la nuit du trunk\n\nune_autre_cle=1\ntrunk_echeance=06:00\n")
        self.assertEqual(r.code, 0, r.texte)
        j = r.json()
        self.assertEqual((j["echeance"], j["echeance_s"]), ("06:00", epoque(2026, 12, 10, 11, 0)))

    def test_une_valeur_mal_formee_code_4_et_la_valeur_n_est_jamais_repetee(self):
        for ligne in ("trunk_echeance=25:00", "trunk_echeance=06:60", "trunk_echeance=6h30", "trunk_echeance=", "trunk_echeance=06:30:00"):
            with self.subTest(ligne=ligne):
                r = self.lire(ligne + "\n")
                self.assertEqual(r.code, 4, r.texte)
                self.assertEqual(r.sortie, "")
                self.assertIn("unreadable source (configuration)", r.erreur)
                valeur = ligne.split("=", 1)[1]
                if valeur:
                    self.assertNotIn(valeur, r.erreur.replace("unreadable source (configuration)", ""))

    def test_un_fichier_non_utf8_code_4(self):
        chemin = self.b.tmp / "nuit-trunk.conf"
        chemin.write_bytes(b"trunk_fenetre=\xff\xfe\n")
        r = self.b.nuit("configuration", "--jour", "2026-12-10", "--fichier", chemin, "--json")
        self.assertEqual((r.code, r.sortie), (4, ""), r.texte)

    def test_un_dossier_a_la_place_du_fichier_code_4(self):
        (self.b.tmp / "nuit-trunk.conf").mkdir()
        r = self.b.nuit("configuration", "--jour", "2026-12-10", "--fichier", self.b.tmp / "nuit-trunk.conf", "--json")
        self.assertEqual((r.code, r.sortie), (4, ""), r.texte)

    def test_un_jour_mal_forme_est_un_usage_code_2(self):
        r = self.b.nuit("configuration", "--jour", "demain", "--json")
        self.assertEqual(r.code, 2, r.texte)
        self.assertIn("expected day", r.erreur)

    def test_la_lecture_n_ecrit_rien(self):
        self.assertEqual(self.lire("trunk_fenetre=5\n").code, 0)
        avant = sorted(p.name for p in self.b.tmp.rglob("*"))
        self.lire("trunk_fenetre=5\n")
        self.assertEqual(sorted(p.name for p in self.b.tmp.rglob("*")), avant)


if __name__ == "__main__":
    unittest.main()