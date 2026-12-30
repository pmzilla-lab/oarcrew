"""`pilot.py freeze --check` sur un verrou avec une liste de worktrees : la règle est celle du module du projet inventé.

    python3 -W ignore -m unittest discover -s tests/pilot -p test_freeze_from_pilot.py -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pilot_case as A  # noqa: E402


class ControlePilot(unittest.TestCase):
    """`pilot.py freeze --check` suit la règle du projet, sur un verrou avec une liste de worktrees."""

    def setUp(self):
        self.labo = A.Labo()

    def test_worktree_hors_liste_libre_avec_la_phrase_du_gel_cible(self):
        self.labo.poser_verrou()
        self.labo.lister_worktrees([str(self.labo.wt_sale), "/tmp/wt-train-x"])
        r = self.labo.pilot("freeze", "--check", cwd=self.labo.wt_propre)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("pilot : fin en cours : 2 worktree(s) gelé(s), main, dossier d'exécution et liste prête", r.stdout)

    def test_main_et_dossier_d_execution_gelent_hors_liste_meme_regle_stricte_que_le_projet(self):
        """`freeze --check` rend 4 dans l'espace de travail sur main et dans une tête détachée (dossier d'exécution) pendant un train,
        même hors de la liste, selon la règle du projet ; `--wait` attend tant que c'est 4."""
        self.labo.poser_verrou()
        self.labo.lister_worktrees([str(self.labo.wt_sale)])
        for cwd in (self.labo.ws, self.labo.run):
            r = self.labo.pilot("freeze", "--check", cwd=cwd)
            self.assertEqual(r.returncode, 4, f"{cwd} : {r.stdout}{r.stderr}")
        r = self.labo.pilot("freeze", "--wait", "1", cwd=self.labo.ws,
                            env=self.labo.env(PILOT_POLL_SECONDS="0.05", PILOT_WAIT_UNIT_SECONDS="0.3"))
        self.assertEqual(r.returncode, 4, "l'attente de main dure tant que le contrôle rend 4, puis rend 4 au délai")
        self.assertEqual(self.labo.pilot("freeze", "--check", cwd=self.labo.wt_propre).returncode, 0, "une branche hors liste reste libre")

    def test_worktree_liste_gele(self):
        self.labo.poser_verrou()
        self.labo.lister_worktrees([str(self.labo.wt_sale)])
        r = self.labo.pilot("freeze", "--check", cwd=self.labo.wt_sale)
        self.assertEqual(r.returncode, 4)
        self.assertIn("pilot : fin de branche en cours (feat/autre, depuis", r.stderr)

    def test_sans_liste_lisible_gele_tout_appelant(self):
        self.labo.poser_verrou()
        for cwd in (self.labo.wt_propre, self.labo.ws):
            self.assertEqual(self.labo.pilot("freeze", "--check", cwd=cwd).returncode, 4, str(cwd))

    def test_jeton_du_train_libre(self):
        self.labo.poser_verrou()
        self.labo.lister_worktrees([str(self.labo.wt_sale)])
        r = self.labo.pilot("freeze", "--check", cwd=self.labo.wt_sale, env=self.labo.env(FINISH_LOCK_TOKEN=A.JETON))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_attente_hors_liste_ne_boucle_pas(self):
        self.labo.poser_verrou()
        self.labo.lister_worktrees([str(self.labo.wt_sale)])
        r = self.labo.pilot("freeze", "--wait", "1", cwd=self.labo.wt_propre,
                            env=self.labo.env(PILOT_POLL_SECONDS="0.05", PILOT_WAIT_UNIT_SECONDS="0.3"))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_anglais(self):
        self.labo.poser_verrou()
        self.labo.lister_worktrees([str(self.labo.wt_sale)])
        r = self.labo.pilot("--language", "en", "freeze", "--check", cwd=self.labo.wt_propre)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("pilot: finish running: 1 worktree(s) frozen", r.stdout)

    def test_le_verrou_n_est_pas_modifie(self):
        self.labo.poser_verrou()
        self.labo.lister_worktrees([str(self.labo.wt_sale)])
        avant = self.labo.contenu_verrou()
        self.labo.pilot("freeze", "--check", cwd=self.labo.wt_propre)
        self.assertEqual(self.labo.contenu_verrou(), avant)


if __name__ == "__main__":
    unittest.main()