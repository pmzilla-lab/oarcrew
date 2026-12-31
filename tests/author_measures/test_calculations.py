"""Median, nearest-rank 90th percentile and key sentences of the three parts, in French and in English.

    python3 -I -B -m unittest discover -s tests/author_measures -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from measures_helper import ma  # noqa: E402
import author_measures_messages  # noqa: E402

BILAN = {
    "jour": "2026-12-05",
    "merges": {"state": "ok", "n": 3, "auto": 2, "author": 1,
               "items": [{"time": "02:15", "branch": "feature/a", "mode": "auto"}, {"time": "03:30", "branch": "repair/b", "mode": "auto"},
                         {"time": "04:45", "branch": "feature/c", "mode": "author"}]},
    "delay": {"state": "ok", "need": {"median": 20.0, "p90": 30.0, "n": 3}, "change": {"median": 40.0, "p90": 40.0, "n": 1}},
    "gestures": {"state": "unknown", "day": "2026-12-05"},
    "launches": {"state": "ok", "day": "2026-12-05", "total": 4, "reserved": 2, "machine": 1, "other": 1, "dry_runs": 1},
}


FRENCH = "Scripts lancés par l'auteur : 4 (réservés 2, copies figées et réglages 1, autres 1), essais à blanc 1 à part"
ENGLISH = "scripts launched by the author: 4 (reserved 2, frozen copies and settings 1, other 1), dry runs 1 apart"


class Statistiques(unittest.TestCase):
    def test_mediane_et_p90(self):
        self.assertEqual(ma.resume([30.0, 10.0, 20.0]), {"median": 20.0, "p90": 30.0, "n": 3})

    def test_une_valeur(self):
        self.assertEqual(ma.resume([40.0]), {"median": 40.0, "p90": 40.0, "n": 1})

    def test_rang_le_plus_proche(self):
        valeurs = [float(i) for i in range(1, 11)]       # dix valeurs : rang ceil(0,9 x 10) = 9
        self.assertEqual(ma.resume(valeurs), {"median": 5.5, "p90": 9.0, "n": 10})
        self.assertEqual(ma.resume([float(i) for i in range(1, 12)])["p90"], 10.0)    # onze valeurs : rang ceil(9,9) = 10

    def test_une_decimale(self):
        self.assertEqual(ma.resume([1.04, 1.05, 2.0])["median"], 1.1)

    def test_rien(self):
        self.assertIsNone(ma.resume([]))


class PhrasesCles(unittest.TestCase):
    def lignes(self, bilan=BILAN, langue="fr", notification=False):
        return ma.lignes_bilan(bilan, ma.Messages(ma.CATALOGS, langue), notification=notification)

    def test_francais(self):
        self.assertEqual(self.lignes(), [
            "Fusions depuis la veille d'hier : 3 (automatiques 2, de l'auteur 1)",
            "  02:15 feature/a (auto)", "  03:30 repair/b (auto)", "  04:45 feature/c (auteur)",
            "Délai spec → production sur 14 jours : besoin médiane 20.0 h, p90 30.0 h (3) ; change médiane 40.0 h, p90 40.0 h (1)",
            FRENCH])

    def test_anglais(self):
        self.assertEqual(self.lignes(langue="en"), [
            "Merges since yesterday's watch: 3 (automatic 2, by the author 1)",
            "  02:15 feature/a (auto)", "  03:30 repair/b (auto)", "  04:45 feature/c (author)",
            "Spec to production delay over 14 days: need median 20.0 h, p90 30.0 h (3); change median 40.0 h, p90 40.0 h (1)",
            ENGLISH])

    def test_notification_sans_nom_ni_commande(self):
        lignes = self.lignes(notification=True)
        self.assertEqual(lignes, [
            "Fusions depuis la veille d'hier : 3 (automatiques 2, de l'auteur 1)",
            "Délai spec → production sur 14 jours : besoin médiane 20.0 h, p90 30.0 h (3) ; change médiane 40.0 h, p90 40.0 h (1)",
            FRENCH])

    def test_aucune_fusion_mesuree(self):
        bilan = dict(BILAN, delay={"state": "none"},
                     merges={"state": "ok", "n": 0, "auto": 0, "author": 0, "items": []})
        self.assertEqual(self.lignes(bilan)[0], "Fusions depuis la veille d'hier : 0 (automatiques 0, de l'auteur 0)")
        self.assertIn("Délai spec → production sur 14 jours : aucune fusion mesurée", self.lignes(bilan))
        self.assertIn("Spec to production delay over 14 days: no measured merge", self.lignes(bilan, "en"))

    def test_inconnu(self):
        bilan = dict(BILAN, merges={"state": "unknown"}, delay={"state": "unknown"}, launches={"state": "unknown", "day": "2026-12-05"})
        self.assertEqual(self.lignes(bilan), [
            "Fusions depuis la veille d'hier : inconnu", "Délai spec → production sur 14 jours : inconnu",
            "Scripts lancés par l'auteur : non mesuré"])
        self.assertEqual(self.lignes(bilan, "en"), [
            "Merges since yesterday's watch: unknown", "Spec to production delay over 14 days: unknown",
            "scripts launched by the author: not measured"])

    def test_catalogues_coherents(self):
        self.assertEqual(ma.check_catalogs(author_measures_messages.CATALOGS), [])


if __name__ == "__main__":
    unittest.main()