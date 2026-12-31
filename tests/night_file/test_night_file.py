"""tools/night_file.py assembles, read-only, the night file in Markdown. Throwaway data only: a throwaway Git repository, invented settings and companions, a throwaway home folder.

    python3 -I -B -m unittest discover -s tests/night_file -q
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from laid_night import MACHINE_ZONE, TOOLS  # noqa: E402
sys.path.insert(0, str(TOOLS))
import messages  # noqa: E402

SOURCE = RACINE / "tools" / "night_file.py"
OUTIL = TOOLS / "night_file.py"
PLAGE = ("--from", "2026-11-26 22:00", "--until", "2026-11-27 07:00")   # heures de New York
GIT_ENV = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_AUTHOR_NAME": "essai", "GIT_AUTHOR_EMAIL": "essai@example.invalid",
           "GIT_COMMITTER_NAME": "essai", "GIT_COMMITTER_EMAIL": "essai@example.invalid"}
HEX = "a" * 40


class Resultat:
    def __init__(self, p):
        self.code, self.sortie, self.erreur = p.returncode, p.stdout, p.stderr
        self.texte = self.sortie + self.erreur


def git(dossier, *args, date=None):
    env = {**os.environ, **GIT_ENV}
    if date:
        env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = date
    subprocess.run(["git", "-C", str(dossier), *args], check=True, capture_output=True, env=env)


class AvecDossier(unittest.TestCase):
    """Un faux lab : lab/workspace (dépôt sur main), lab/steps, un dossier de données et un dossier personnel jetables."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dossier = Path(self._tmp.name).resolve()
        self.lab = self.dossier / "lab"
        self.ws = self.lab / "workspace"
        self.etapes = self.lab / "steps"
        self.donnees = self.dossier / "donnees"
        self.home = self.dossier / "home"
        self.sortie_dir = self.dossier / "hors-depot"
        for d in (self.ws, self.etapes, self.donnees, self.home / "Library" / "Logs", self.sortie_dir):
            d.mkdir(parents=True)
        git(self.ws, "init", "-q", "-b", "main")
        self.commit_initial()

    def commit_initial(self):
        (self.ws / "base.txt").write_text("base\n", encoding="utf-8")
        git(self.ws, "add", "-A")
        git(self.ws, "commit", "-q", "-m", "initial", date="2026-11-20T10:00:00-0500")

    def fusion(self, branche, date):
        """Une fusion --no-ff de la branche sur main, à la date de New York donnée."""
        git(self.ws, "checkout", "-q", "-b", branche)
        (self.ws / (branche.replace("/", "-") + ".txt")).write_text(branche + "\n", encoding="utf-8")
        git(self.ws, "add", "-A")
        git(self.ws, "commit", "-q", "-m", "travail " + branche, date=date)
        git(self.ws, "checkout", "-q", "main")
        git(self.ws, "merge", "-q", "--no-ff", "-m", f"Merge branch '{branche}'", branche, date=date)

    def env(self, extra=None):
        base = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.home), "BIKE_WORKSPACE": str(self.ws), "BIKE_DATA": str(self.donnees), "TZ": MACHINE_ZONE,
                "DOSSIER_NUIT_NOW": "1795783800", **GIT_ENV}   # 2026-11-27 07:50 de New York
        base.update(extra or {})
        return base

    def lancer(self, *args, extra=None, language="fr"):
        """The French texts are asked for explicitly; language=None leaves the default of the tool."""
        if language and not any(a == "--language" or a.startswith("--language=") for a in args):
            args = ("--language", language, *args)
        p = subprocess.run([sys.executable, "-I", "-B", str(OUTIL), *args], capture_output=True, text=True, env=self.env(extra), stdin=subprocess.DEVNULL, cwd=str(self.dossier))
        return Resultat(p)

    def dossier_de_nuit(self, *args, extra=None):
        return self.lancer(*(args or PLAGE), extra=extra)

    def ecrire(self, chemin, texte):
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(texte, encoding="utf-8")

    def livraisons(self, lignes, entete=True):
        self.ecrire(self.etapes / "deliveries.tsv", ("# deliveries format 1\n" if entete else "") + "".join(lignes))

    def rapport_ci(self, nom, debut, code=0, phases=("unit", "web"), etats=None):
        """Un rapport de passage tel que le lanceur des preuves l'écrit : arbre, image, début, code, ... puis « --- passage » et les lignes de phase."""
        etats = etats or {}
        lignes = ["arbre : " + "a" * 40, "image : " + "b" * 64, "début : " + debut, "code : " + str(code), "--- lanceur", "TOTAL : 10 tests dans 2 suites · tous réussis · durée totale 1,0 s", "--- passage"]
        lignes += [f"phase {p} : {etats.get(p, 'verte')} · 10 s" for p in phases]
        self.ecrire(self.donnees / "ci" / nom, "\n".join(lignes) + "\nattente en file : 0 s\n")

    def instantane(self):
        return sorted((str(p.relative_to(self.dossier)), p.read_bytes() if p.is_file() else b"") for p in self.dossier.rglob("*") if ".git" not in p.parts)


class Fusions(AvecDossier):
    def test_les_fusions_de_la_plage_seulement(self):
        self.fusion("feature/avant", "2026-11-26T20:00:00-0500")    # avant la plage
        self.fusion("feature/dans-un", "2026-11-26T23:30:00-0500")
        self.fusion("feature/dans-deux", "2026-11-27T06:59:00-0500")
        self.fusion("feature/apres", "2026-11-27T07:30:00-0500")    # après la plage
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("feature/dans-un", r.sortie)
        self.assertIn("feature/dans-deux", r.sortie)
        self.assertNotIn("feature/avant", r.sortie)
        self.assertNotIn("feature/apres", r.sortie)
        self.assertIn("2026-11-26 23:30", r.sortie)

    def test_bornes_depuis_inclus_jusqu_a_exclu(self):
        self.fusion("feature/pile-debut", "2026-11-26T22:00:00-0500")
        self.fusion("feature/pile-fin", "2026-11-27T07:00:00-0500")
        r = self.dossier_de_nuit()
        self.assertIn("feature/pile-debut", r.sortie)
        self.assertNotIn("feature/pile-fin", r.sortie)

    def test_aucune_fusion(self):
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("aucune fusion", r.sortie)

    def test_les_commits_simples_ne_comptent_pas(self):
        (self.ws / "x.txt").write_text("x\n", encoding="utf-8")
        git(self.ws, "add", "-A")
        git(self.ws, "commit", "-q", "-m", "direct sur main", date="2026-11-27T01:00:00-0500")
        r = self.dossier_de_nuit()
        self.assertNotIn("direct sur main", r.sortie)

    def test_summer_time_read_in_the_time_zone_of_the_project(self):
        self.fusion("feature/ete", "2026-07-15T01:30:00-0400")   # 05:30 UTC, hors de la plage lue en UTC : l'heure de New York est celle de la plage, pas l'UTC
        r = self.dossier_de_nuit("--from", "2026-07-15 01:00", "--until", "2026-07-15 02:00")
        self.assertIn("feature/ete", r.sortie)
        self.assertIn("2026-07-15 01:30", r.sortie)


class PreuvesCompletes(AvecDossier):
    """The full proofs of each night, read from the pass reports of the data folder."""

    def test_comptes_par_nuit_et_par_verdict(self):
        self.rapport_ci("rapport-20261126-205500-aaaaaaaaaaaa.txt", "2026-11-26 20:50:00")            # avant la plage
        self.rapport_ci("rapport-20261126-230000-bbbbbbbbbbbb.txt", "2026-11-26 22:30:00")            # vert
        self.rapport_ci("rapport-20261127-010000-cccccccccccc.txt", "2026-11-27 01:00:00", code=1, etats={"web": "rouge"}, phases=("unit", "web"))   # rouge
        self.rapport_ci("rapport-20261127-030000-dddddddddddd.txt", "2026-11-27 03:00:00", phases=("unit",))   # code 0 without web: other
        self.rapport_ci("rapport-20261127-073000-eeeeeeeeeeee.txt", "2026-11-27 07:30:00")            # après la plage
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("### Preuves complètes du conteneur", r.sortie)
        self.assertIn("| 2026-11-26 | 3 | 1 | 1 | 1 |", r.sortie)
        self.assertIn("Preuves du projet.", r.sortie)

    def test_two_separate_nights(self):
        self.rapport_ci("rapport-20261126-233000-aaaaaaaaaaaa.txt", "2026-11-26 23:30:00")
        self.rapport_ci("rapport-20261127-233000-bbbbbbbbbbbb.txt", "2026-11-27 23:30:00")
        r = self.dossier_de_nuit("--from", "2026-11-26 22:00", "--until", "2026-11-28 07:00")
        self.assertIn("| 2026-11-26 | 1 | 1 | 0 | 0 |", r.sortie)
        self.assertIn("| 2026-11-27 | 1 | 1 | 0 | 0 |", r.sortie)

    def test_le_fichier_de_sortie_complete_n_est_pas_un_rapport(self):
        self.rapport_ci("rapport-20261127-010000-aaaaaaaaaaaa.txt", "2026-11-27 01:00:00")
        self.ecrire(self.donnees / "ci" / "rapport-20261127-010000-aaaaaaaaaaaa-sortie.txt", "some_suite 7 tests · OK · 0,3 s\n")
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("| 2026-11-26 | 1 | 1 | 0 | 0 |", r.sortie)

    def test_dossier_ci_absent_aucune_donnee(self):
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertRegex(r.sortie, r"(?s)### Preuves complètes du conteneur.*aucune donnée \(rapports de passage du conteneur\)")

    def test_aucun_rapport_dans_la_plage(self):
        self.rapport_ci("rapport-20261120-233000-aaaaaaaaaaaa.txt", "2026-11-20 23:30:00")
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("aucun rapport de passage dans la plage", r.sortie)

    def test_rapport_illisible_signale_par_son_nombre_code_1(self):
        self.rapport_ci("rapport-20261127-010000-aaaaaaaaaaaa.txt", "2026-11-27 01:00:00")
        self.ecrire(self.donnees / "ci" / "rapport-20261127-020000-bbbbbbbbbbbb.txt", "n'importe quoi\n")
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 1, r.texte)
        self.assertIn("rapports de passage du conteneur (1 rapport(s))", r.sortie)
        self.assertNotIn("n'importe quoi", r.sortie)
        self.assertIn("| 2026-11-26 | 1 | 1 | 0 | 0 |", r.sortie)


class LivraisonsAgents(AvecDossier):
    def test_part_reprise_par_agent(self):
        self.livraisons(["2026-11-27\tdev-code\tfeature/a\tfaite\n", "2026-11-27\tdev-code\tfeature/b\treprise\n", "2026-11-27\tdev-code\tfeature/c\tfaite\n",
                         "2026-11-27\tdev-code\tfeature/d\treprise\n", "2026-11-27\tdev-notes\tfeature/e\tfaite\n"])
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertRegex(r.sortie, r"\| dev-code \| 4 \| 2 \| 50 % \|")
        self.assertRegex(r.sortie, r"\| dev-notes \| 1 \| 0 \| 0 % \|")

    def test_half_open_filter_on_the_dates_of_the_project(self):
        self.livraisons(["2026-11-25\tdev-code\tfeature/a\treprise\n",   # avant le jour de depuis
                         "2026-11-26\tdev-code\tfeature/b\treprise\n",    # jour de depuis : exclu (counted by the file before)
                         "2026-11-27\tdev-code\tfeature/c\treprise\n",    # jour de jusqu-a : inclus
                         "2026-11-27\tdev-code\tfeature/d\tfaite\n",
                         "2026-11-28\tdev-code\tfeature/e\treprise\n"])   # après
        r = self.dossier_de_nuit()
        self.assertRegex(r.sortie, r"\| dev-code \| 2 \| 1 \| 50 % \|")

    def test_two_consecutive_night_files_never_count_a_day_twice(self):
        self.livraisons(["2026-11-27\tdev-code\tfeature/a\treprise\n"])
        veille = self.dossier_de_nuit("--from", "2026-11-25 22:00", "--until", "2026-11-26 07:00")
        nuit = self.dossier_de_nuit("--from", "2026-11-26 22:00", "--until", "2026-11-27 07:00")
        suivante = self.dossier_de_nuit("--from", "2026-11-27 22:00", "--until", "2026-11-28 07:00")
        total = sum(r.sortie.count("| dev-code |") for r in (veille, nuit, suivante))
        self.assertEqual(total, 1)
        self.assertEqual(nuit.sortie.count("| dev-code |"), 1)

    def test_until_exactly_midnight_counts_the_day_of_until(self):
        self.livraisons(["2026-11-26\tdev-code\tfeature/a\tfaite\n", "2026-11-27\tdev-code\tfeature/b\treprise\n"])
        r = self.dossier_de_nuit("--from", "2026-11-26 22:00", "--until", "2026-11-27 00:00")
        self.assertRegex(r.sortie, r"\| dev-code \| 1 \| 1 \| 100 % \|")

    def test_fichier_absent_aucune_donnee(self):
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertRegex(r.sortie, r"(?s)## Livraisons des agents.*aucune donnée")

    def test_fichier_vide_ou_sans_ligne_dans_la_plage(self):
        self.livraisons([])
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertRegex(r.sortie, r"(?s)## Livraisons des agents.*aucune donnée")

    def test_ligne_malformee_signalee_par_son_numero_code_1(self):
        self.livraisons(["2026-11-27\tdev-code\tfeature/a\tfaite\n", "pas une ligne\n", "2026-11-27\tdev-code\tfeature/b\tpeut-etre\n",
                         "2026-11-27\tdev-code\tfeature/c\treprise\n"])
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 1, r.texte)
        self.assertIn("ligne 3 illisible", r.sortie)    # le numéro de ligne compte l'en-tête (ligne 1)
        self.assertIn("ligne 4 illisible", r.sortie)
        self.assertNotIn("pas une ligne", r.sortie)     # jamais le contenu d'une ligne illisible
        self.assertRegex(r.sortie, r"\| dev-code \| 2 \| 1 \| 50 % \|")   # les lignes valides comptent quand même

    def test_en_tete_facultatif_et_lignes_vides_ignorees(self):
        self.livraisons(["\n", "2026-11-27\tdev-code\tfeature/a\treprise\n", "\n"], entete=False)
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertRegex(r.sortie, r"\| dev-code \| 1 \| 1 \| 100 % \|")

    def test_une_branche_n_entre_pas_dans_la_part(self):
        self.livraisons(["2026-11-27\tdev-code\tfeature/secrete\tfaite\n"])
        r = self.dossier_de_nuit()
        self.assertNotRegex(r.sortie, r"(?s)## Livraisons des agents.*feature/secrete")   # la section dit le compte par agent, jamais les branches


class MesuresDuWorkflow(AvecDossier):
    """Open worktrees and their age, gap between the first and the last commit, baseline."""

    def fusion_en_deux_commits(self, branche, premier, dernier, fusion):
        git(self.ws, "checkout", "-q", "-b", branche)
        for i, date in enumerate((premier, dernier)):
            (self.ws / f"{branche.replace('/', '-')}-{i}.txt").write_text(str(i), encoding="utf-8")
            git(self.ws, "add", "-A")
            git(self.ws, "commit", "-q", "-m", f"travail {i}", date=date)
        git(self.ws, "checkout", "-q", "main")
        git(self.ws, "merge", "-q", "--no-ff", "-m", f"Merge branch '{branche}'", branche, date=fusion)

    def test_ecart_premier_dernier_commit_par_fusion_avec_sa_limite(self):
        self.fusion_en_deux_commits("feature/ecart", "2026-11-25T10:00:00-0500", "2026-11-26T14:00:00-0500", "2026-11-26T23:30:00-0500")
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("1 j 4 h entre le premier et le dernier commit de la branche", r.sortie)
        self.assertIn("temps écoulé", r.sortie)
        self.assertIn("pas une charge", r.sortie)

    def test_worktree_ouvert_et_son_age_voie_non_lisible(self):
        self.fusion("feature/fusionnee", "2026-11-26T23:30:00-0500")
        git(self.ws, "worktree", "add", "-q", "-b", "feature/ouverte", str(self.dossier / "wt-ouverte"), "main")
        (self.dossier / "wt-ouverte" / "x.txt").write_text("x", encoding="utf-8")
        git(self.dossier / "wt-ouverte", "add", "-A")
        git(self.dossier / "wt-ouverte", "commit", "-q", "-m", "x", date="2026-11-24T07:00:00-0500")
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("1 worktree(s) ouvert(s) hors main", r.sortie)
        self.assertIn("- feature/ouverte : 3 jour(s) depuis son premier commit propre", r.sortie)   # du 24/11 07:00 au 27/11 07:00, heure de New York
        self.assertIn("Voie du projet.", r.sortie)

    def test_sans_aucune_donnee_les_sections_existent(self):
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("## Mesures du workflow", r.sortie)
        self.assertIn("aucun worktree ouvert hors main", r.sortie)

    def test_langue_anglaise_des_mesures(self):
        r = self.dossier_de_nuit(*PLAGE, "--language", "en")
        self.assertIn("## Workflow measures", r.sortie)
        self.assertIn("## Baseline (last 7 days)", r.sortie)

    # --- corrections de la revue (mesures) ---

    def test_mediane_d_un_nombre_pair_d_ecarts(self):
        self.fusion_en_deux_commits("feature/un", "2026-11-25T10:00:00-0500", "2026-11-25T11:00:00-0500", "2026-11-25T12:00:00-0500")
        self.fusion_en_deux_commits("feature/deux", "2026-11-26T10:00:00-0500", "2026-11-26T13:00:00-0500", "2026-11-26T14:00:00-0500")
        base = self.dossier_de_nuit().sortie.split("## Mesure de départ")[1]
        self.assertIn("écart médian 0 j 2 h, maximal 0 j 3 h", base)

    def test_commit_direct_sur_main_n_est_pas_une_fusion(self):
        (self.ws / "direct.txt").write_text("d", encoding="utf-8")
        git(self.ws, "add", "-A")
        git(self.ws, "commit", "-q", "-m", "direct", date="2026-11-26T23:00:00-0500")
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        bloc = r.sortie.split("### Écart")[1].split("Limite")[0]
        self.assertNotIn("entre le premier et le dernier", bloc)
        self.assertNotIn("direct", bloc)

    def test_branche_d_un_seul_commit_ecart_nul(self):
        self.fusion("feature/seul", "2026-11-26T23:30:00-0500")
        self.assertIn("0 j 0 h entre le premier et le dernier commit", self.dossier_de_nuit().sortie)

    def test_age_never_negative_for_a_past_range(self):
        git(self.ws, "worktree", "add", "-q", "-b", "feature/apres", str(self.dossier / "wt-apres"), "main")
        (self.dossier / "wt-apres" / "x.txt").write_text("x", encoding="utf-8")
        git(self.dossier / "wt-apres", "add", "-A")
        git(self.dossier / "wt-apres", "commit", "-q", "-m", "x", date="2026-11-24T07:00:00-0500")
        r = self.dossier_de_nuit("--from", "2026-11-20 22:00", "--until", "2026-11-21 07:00")
        self.assertNotIn("-1 jour(s)", r.sortie)
        self.assertIn("feature/apres : premier commit propre après la fin de la plage, sans âge", r.sortie)

    def test_l_arbre_run_n_est_pas_un_worktree_ouvert(self):
        git(self.ws, "worktree", "add", "-q", "-b", "run-detache", str(self.lab / "run"), "main")
        r = self.dossier_de_nuit()
        self.assertIn("aucun worktree ouvert hors main", r.sortie)
        self.assertNotIn("run-detache", r.sortie)

    def test_voie_non_lue_par_worktree_sans_proposition(self):
        git(self.ws, "worktree", "add", "-q", "-b", "feature/vieille", str(self.dossier / "wt-vieille"), "main")
        (self.dossier / "wt-vieille" / "x.txt").write_text("x", encoding="utf-8")
        git(self.dossier / "wt-vieille", "add", "-A")
        git(self.dossier / "wt-vieille", "commit", "-q", "-m", "x", date="2026-11-01T07:00:00-0500")
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertRegex(r.sortie, r"- feature/vieille : \d+ jour\(s\) depuis son premier commit propre \(date d'auteur\)\. Voie non lue\.")
        self.assertNotIn("Redécoupage proposé", r.sortie)

    def lane_of_the_double(self, lane):
        """The double of the companion reads lanes.tsv in the throwaway repository."""
        self.ecrire(self.ws / "lanes.tsv", f"feature/vieille\t{lane}\n")

    def test_voie_lue_dans_l_arbre_et_redecoupage_propose_au_dela_du_seuil(self):
        self.lane_of_the_double("A")
        git(self.ws, "worktree", "add", "-q", "-b", "feature/vieille", str(self.dossier / "wt-vieille"), "main")
        (self.dossier / "wt-vieille" / "x.txt").write_text("x", encoding="utf-8")
        git(self.dossier / "wt-vieille", "add", "-A")
        git(self.dossier / "wt-vieille", "commit", "-q", "-m", "x", date="2026-11-01T07:00:00-0500")
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertRegex(r.sortie, r"- feature/vieille : \d+ jour\(s\) depuis son premier commit propre \(date d'auteur\)\. Voie A\.")
        self.assertIn("Redécoupage proposé : plus vieux que le seuil de la voie A (1 jours), sans blocage.", r.sortie)
        self.assertNotIn("Voie non lue", r.sortie)

    def test_voie_fausse_dans_l_arbre_reste_non_lue(self):
        self.lane_of_the_double("XL")
        git(self.ws, "worktree", "add", "-q", "-b", "feature/vieille", str(self.dossier / "wt-vieille"), "main")
        (self.dossier / "wt-vieille" / "x.txt").write_text("x", encoding="utf-8")
        git(self.dossier / "wt-vieille", "add", "-A")
        git(self.dossier / "wt-vieille", "commit", "-q", "-m", "x", date="2026-11-01T07:00:00-0500")
        r = self.dossier_de_nuit()
        self.assertIn("Voie non lue.", r.sortie)
        self.assertNotIn("Redécoupage proposé", r.sortie)


class ProposerRedecoupage(unittest.TestCase):
    """Limits of the invented lanes: A 1 day, B 4 days, C 9 days; display only."""

    @classmethod
    def setUpClass(cls):
        import importlib
        cls.outil = importlib.import_module("night_file")

    def test_seuils_depasses_strictement(self):
        p = self.outil.redecoupage_propose
        self.assertFalse(p("A", 1))
        self.assertTrue(p("A", 2))
        self.assertFalse(p("B", 4))
        self.assertTrue(p("B", 5))
        self.assertFalse(p("C", 9))
        self.assertTrue(p("C", 10))

    def test_voie_inconnue_ou_non_lue_jamais_de_proposition(self):
        self.assertFalse(self.outil.redecoupage_propose(None, 99))
        self.assertFalse(self.outil.redecoupage_propose("XL", 99))


class DelaisDeBoutEnBout(AvecDossier):
    """Merge of the specification, first commit, merge of the code, on a throwaway Git repository."""

    TITRE = "## Délais de bout en bout"

    def fusion_de_spec(self, change, date):
        branche = "spec/" + change
        git(self.ws, "checkout", "-q", "-b", branche)
        self.ecrire(self.ws / "openspec" / "changes" / change / "proposal.md", "# " + change + "\n")
        git(self.ws, "add", "-A")
        git(self.ws, "commit", "-q", "-m", "spec " + change, date=date)
        git(self.ws, "checkout", "-q", "main")
        git(self.ws, "merge", "-q", "--no-ff", "-m", f"Merge branch '{branche}'", branche, date=date)

    def travail(self, branche, premier, fichiers=()):
        """Une branche partie de main avec un commit de travail daté (date d'auteur) ; on revient sur main."""
        git(self.ws, "checkout", "-q", "-b", branche)
        for f in fichiers or (branche.replace("/", "-") + ".txt",):
            self.ecrire(self.ws / f, branche + "\n")
        git(self.ws, "add", "-A")
        git(self.ws, "commit", "-q", "-m", "travail " + branche, date=premier)
        git(self.ws, "checkout", "-q", "main")

    def fusionner(self, branche, date):
        git(self.ws, "merge", "-q", "--no-ff", "-m", f"Merge branch '{branche}'", branche, date=date)

    def fusion_de_code(self, branche, premier, fusion, fichiers=()):
        self.travail(branche, premier, fichiers)
        self.fusionner(branche, fusion)

    def mesures(self):
        sys.path.insert(0, str(TOOLS))
        import delivery_lead_times
        import night_file
        plage = (night_file.lire_heure("2026-11-26 22:00"), night_file.lire_heure("2026-11-27 07:00"))
        return delivery_lead_times.delais(self.ws, plage)

    def test_appariement_par_nom_de_branche(self):
        self.fusion_de_spec("alpha", "2026-11-25T10:00:00-0500")
        self.fusion_de_code("feature/alpha", "2026-11-26T12:00:00-0500", "2026-11-27T00:00:00-0500")
        d = self.mesures()
        self.assertEqual(d["sans_change"], 0)
        self.assertEqual(len(d["fusions"]), 1)
        f = d["fusions"][0]
        self.assertEqual((f["change"], f["branche"]), ("alpha", "feature/alpha"))
        self.assertEqual((f["spec_premier"], f["premier_fusion"], f["spec_fusion"]), (26.0, 12.0, 38.0))
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        bloc = r.sortie.split(self.TITRE)[1].split("\n## ")[0]
        self.assertIn("alpha", bloc)
        self.assertIn("26.0 h", bloc)
        self.assertIn("12.0 h", bloc)
        self.assertIn("38.0 h", bloc)
        self.assertIn("issue : non mesurée (aucune date lisible en session)", bloc)
        self.assertIn("fusions de code sans change rattaché : 0", bloc)

    def test_branche_t2_apparie_au_change_sans_le_suffixe(self):
        self.fusion_de_spec("beta", "2026-11-26T08:00:00-0500")
        self.fusion_de_code("feature/beta-t2", "2026-11-26T10:00:00-0500", "2026-11-26T23:00:00-0500")
        d = self.mesures()
        self.assertEqual([f["change"] for f in d["fusions"]], ["beta"])
        self.assertEqual(d["fusions"][0]["spec_fusion"], 15.0)

    def test_appariement_par_le_dossier_du_change_et_archive_exclu(self):
        self.fusion_de_spec("delta", "2026-11-25T22:00:00-0500")
        self.fusion_de_code("repair/nom-sans-rapport", "2026-11-26T22:00:00-0500", "2026-11-27T01:00:00-0500", fichiers=("openspec/changes/delta/tasks.md",))
        self.fusion_de_spec("epsilon", "2026-11-25T22:00:00-0500")
        self.fusion_de_code("feature/epsilon", "2026-11-26T22:30:00-0500", "2026-11-27T02:00:00-0500", fichiers=("openspec/changes/archive/2026-01-01-autre/x.md",))
        d = self.mesures()
        self.assertEqual(sorted(f["change"] for f in d["fusions"]), ["delta", "epsilon"])
        self.assertEqual(d["sans_change"], 0)

    def test_fusion_sans_change_comptee_et_fusions_hors_code_ignorees(self):
        self.fusion_de_code("feature/zeta", "2026-11-26T22:30:00-0500", "2026-11-27T02:00:00-0500")
        self.fusion_de_spec("eta", "2026-11-27T03:00:00-0500")   # fusion « spec/ » : pas une fusion de code
        d = self.mesures()
        self.assertEqual((d["fusions"], d["sans_change"]), ([], 1))
        r = self.dossier_de_nuit()
        self.assertIn("fusions de code sans change rattaché : 1", r.sortie)

    def test_branche_rebasee_garde_son_premier_temps_d_auteur(self):
        self.fusion_de_spec("theta", "2026-11-24T09:00:00-0500")
        self.travail("feature/theta", "2026-11-25T10:00:00-0500")
        self.fusion_de_code("feature/autre", "2026-11-26T20:00:00-0500", "2026-11-26T20:30:00-0500")
        git(self.ws, "checkout", "-q", "feature/theta")
        git(self.ws, "rebase", "-q", "main", date="2026-11-26T21:00:00-0500")
        git(self.ws, "checkout", "-q", "main")
        self.fusionner("feature/theta", "2026-11-27T00:00:00-0500")
        f = [x for x in self.mesures()["fusions"] if x["change"] == "theta"][0]
        self.assertEqual((f["spec_premier"], f["premier_fusion"]), (25.0, 38.0))

    def test_delai_negatif_garde_son_signe(self):
        self.travail("feature/iota", "2026-11-24T10:00:00-0500")
        self.fusion_de_spec("iota", "2026-11-25T10:00:00-0500")
        self.fusionner("feature/iota", "2026-11-27T00:00:00-0500")
        f = self.mesures()["fusions"][0]
        self.assertEqual((f["spec_premier"], f["spec_fusion"]), (-24.0, 38.0))
        r = self.dossier_de_nuit()
        self.assertIn("-24.0 h", r.sortie)

    def test_medianes_et_fusion_hors_plage_ignoree(self):
        self.fusion_de_spec("kappa", "2026-11-25T10:00:00-0500")
        self.fusion_de_code("feature/kappa", "2026-11-26T12:00:00-0500", "2026-11-27T00:00:00-0500")   # 26,0 / 12,0 / 38,0
        self.fusion_de_spec("lambda", "2026-11-26T10:00:00-0500")
        self.fusion_de_code("feature/lambda", "2026-11-26T14:00:00-0500", "2026-11-27T06:00:00-0500")   # 4,0 / 16,0 / 20,0
        self.fusion_de_spec("mu", "2026-11-20T10:00:00-0500")
        self.fusion_de_code("feature/mu", "2026-11-20T12:00:00-0500", "2026-11-20T14:00:00-0500")   # hors plage
        d = self.mesures()
        self.assertEqual(sorted(f["change"] for f in d["fusions"]), ["kappa", "lambda"])
        self.assertEqual(d["medianes"], {"spec_premier": 15.0, "premier_fusion": 14.0, "spec_fusion": 29.0, "n": 2})
        r = self.dossier_de_nuit()
        self.assertIn("médianes : spec → 1er commit 15.0 h ; 1er commit → fusion 14.0 h ; spec → fusion 29.0 h (2 fusions)", r.sortie)

    def test_dossier_de_change_sans_proposal_sur_main_compte_sans_change(self):
        """Choix de la tranche : la règle (1) trouve un dossier unique dont proposal.md n'a jamais été ajouté à main : fusion sans change, sans repli sur le nom."""
        self.fusion_de_code("feature/omega", "2026-11-26T22:30:00-0500", "2026-11-27T01:00:00-0500", fichiers=("openspec/changes/omega/tasks.md",))
        d = self.mesures()
        self.assertEqual((d["fusions"], d["sans_change"]), ([], 1))

    def test_merge_without_own_commit_medians_without_none(self):
        """Médianes à None (aucun commit propre sur toutes les fusions appariées) : la ligne imprime un tiret, jamais « None » ; un vrai Git ne produit pas ce cas, d'où le dictionnaire fourni."""
        sys.path.insert(0, str(TOOLS))
        import delivery_lead_times
        import night_file
        from messages import Messages
        plage = (night_file.lire_heure("2026-11-26 22:00"), night_file.lire_heure("2026-11-27 07:00"))
        heure = plage[0].timestamp()
        fusion = {"fusion": heure, "sommet": "0123456789ab", "change": "sigma", "branche": "feature/sigma", "spec": heure, "premier": None, "spec_premier": None, "premier_fusion": None, "spec_fusion": 38.0}
        faux = {"fusions": [fusion], "sans_change": 0, "medianes": {"spec_premier": None, "premier_fusion": None, "spec_fusion": 38.0, "n": 1}}
        original = delivery_lead_times.delais
        delivery_lead_times.delais = lambda ws, p: faux
        try:
            bloc, problemes = night_file.section_delais(self.ws, plage, Messages(night_file.CATALOGS, "fr"))
        finally:
            delivery_lead_times.delais = original
        texte = "\n".join(bloc)
        self.assertFalse(problemes)
        self.assertIn("aucun commit propre", texte)
        self.assertNotIn("None", texte)
        self.assertIn("médianes : spec → 1er commit — h ; 1er commit → fusion — h ; spec → fusion 38.0 h (1 fusions)", texte)

    def test_aucune_fusion_de_code(self):
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn(self.TITRE, r.sortie)
        self.assertIn("aucune fusion de code dans la plage", r.sortie.split(self.TITRE)[1])

    def test_git_failing_section_impossible_and_code_1(self):
        sys.path.insert(0, str(TOOLS))
        import delivery_lead_times
        import night_file
        from messages import Messages
        absent = self.dossier / "absent"
        plage = (night_file.lire_heure("2026-11-26 22:00"), night_file.lire_heure("2026-11-27 07:00"))
        with self.assertRaises(delivery_lead_times.DelaisImpossible):
            delivery_lead_times.delais(absent, plage)
        bloc, problemes = night_file.section_delais(absent, plage, Messages(night_file.CATALOGS, "fr"))
        self.assertTrue(problemes)
        self.assertIn(self.TITRE, bloc)
        self.assertIn("calcul impossible : délais", "\n".join(bloc))

    def test_langue_anglaise_et_sections_existantes_inchangees(self):
        self.fusion_de_spec("nu", "2026-11-25T10:00:00-0500")
        self.fusion_de_code("feature/nu", "2026-11-26T12:00:00-0500", "2026-11-27T00:00:00-0500")
        fr = self.dossier_de_nuit()
        en = self.dossier_de_nuit(*PLAGE, "--language", "en")
        self.assertEqual((fr.code, en.code), (0, 0), fr.texte + en.texte)
        self.assertIn("## End-to-end delays", en.sortie)
        self.assertIn("medians: spec → first commit 26.0 h; first commit → merge 12.0 h; spec → merge 38.0 h (1 merges)", en.sortie)
        self.assertIn("issue: not measured (no date readable in a session)", en.sortie)
        for titre in ("## Fusions de la nuit (main)", "## Mesures du workflow", "## Mesure de départ (7 derniers jours)"):
            self.assertIn(titre, fr.sortie)


class Appel(AvecDossier):
    def test_english_by_default(self):
        r = self.lancer(*PLAGE, language=None)
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("# Night file", r.sortie)
        self.assertNotIn("# Dossier de nuit", r.sortie)
        self.assertIn("no data", r.sortie)
        self.assertNotIn("aucune donnée", r.sortie)

    def test_former_option_names_are_refused(self):
        for args in (("--depuis", "2026-11-26 22:00"), ("--jusqu-a", "2026-11-27 07:00"), ("--sortie", str(self.sortie_dir / "night.md"))):
            r = self.lancer(*args)
            self.assertEqual(r.code, 2, (args, r.texte))
        self.assertFalse((self.sortie_dir / "night.md").exists())

    def test_usage_codes(self):
        for args in (("--from", "demain"), ("--from", "2026-11-27 07:00", "--until", "2026-11-27 07:00"), ("--from", "2026-11-27 08:00", "--until", "2026-11-27 07:00"),
                     ("--nimporte",), ("--until", "2026-13-40 99:00")):
            r = self.lancer(*args)
            self.assertEqual(r.code, 2, (args, r.texte))

    def test_plage_par_defaut_la_derniere_nuit(self):
        self.fusion("feature/cette-nuit", "2026-11-27T03:00:00-0500")
        self.fusion("feature/avant-hier", "2026-11-25T23:00:00-0500")
        r = self.lancer()   # now = 2026-11-27 07:50: from the start of the night to now
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("feature/cette-nuit", r.sortie)
        self.assertNotIn("feature/avant-hier", r.sortie)
        self.assertIn("2026-11-26 21:00", r.sortie)

    def test_dossiers_du_lab_introuvables_code_4(self):
        r = self.dossier_de_nuit(extra={"BIKE_WORKSPACE": str(self.dossier / "absent")})
        self.assertEqual(r.code, 4, r.texte)
        self.assertEqual(r.sortie, "")

    def test_langue_anglaise(self):
        r = self.dossier_de_nuit(*PLAGE, "--language", "en")
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("# Night file", r.sortie)
        self.assertNotIn("# Dossier de nuit", r.sortie)
        self.assertIn("no data", r.sortie)

    def test_output_writes_the_file_and_nothing_else(self):
        self.fusion("feature/dans", "2026-11-27T02:00:00-0500")
        cible = self.sortie_dir / "dossier.md"
        avant = self.instantane()
        r = self.dossier_de_nuit(*PLAGE, "--output", str(cible))
        self.assertEqual(r.code, 0, r.texte)
        self.assertEqual(r.sortie, "")
        self.assertIn("feature/dans", cible.read_text(encoding="utf-8"))
        apres = self.instantane()
        self.assertEqual([x for x in apres if x not in avant], [(str(cible.relative_to(self.dossier)), cible.read_bytes())])
        self.assertEqual([x for x in avant if x not in apres], [])

    def test_output_inside_a_git_repository_refused(self):
        cible = self.ws / "dossier.md"
        r = self.dossier_de_nuit(*PLAGE, "--output", str(cible))
        self.assertEqual(r.code, 2, r.texte)
        self.assertFalse(cible.exists())

    def test_output_with_a_missing_parent_folder_refused(self):
        r = self.dossier_de_nuit(*PLAGE, "--output", str(self.dossier / "nulle" / "part" / "d.md"))
        self.assertEqual(r.code, 2, r.texte)

    def test_output_symlink_into_a_repository_refused(self):
        lien = self.sortie_dir / "lien.md"
        lien.symlink_to(self.ws / "cible.md")
        r = self.dossier_de_nuit(*PLAGE, "--output", str(lien))
        self.assertEqual(r.code, 2, r.texte)
        self.assertFalse((self.ws / "cible.md").exists())

    def test_sans_sortie_rien_n_est_ecrit(self):
        self.fusion("feature/dans", "2026-11-27T02:00:00-0500")
        self.livraisons(["2026-11-26\tdev-code\tfeature/a\treprise\n"])
        self.ecrire(self.home / "Library" / "Logs" / "other.log", "nothing to do\n")
        avant = self.instantane()
        r = self.dossier_de_nuit()
        self.assertEqual(r.code, 0, r.texte)
        self.assertEqual(avant, self.instantane())


class Outil(unittest.TestCase):
    def test_catalogs_consistent(self):
        sys.path.insert(0, str(TOOLS))
        import night_file_messages
        self.assertEqual(messages.check_catalogs(night_file_messages.CATALOGS), [])

    def test_no_write_besides_output_and_no_network(self):
        code = "\n".join(l for l in SOURCE.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#"))
        for interdit in (r"\.write_bytes\(", r"open\([^)]*[\"'][wax]", r"\.mkdir\(", r"os\.remove|os\.unlink|shutil\.", r"\bsocket\b|urllib|requests|http\.client", r"\"(add|drop|prune|append|purge)\"",
                         r"\bsubprocess\b[^\n]*\"(commit|merge|push|checkout|reset|rebase)\""):
            self.assertIsNone(re.search(interdit, code), interdit)
        self.assertEqual(len(re.findall(r"\.write_text\(", code)), 1, "une seule écriture : le fichier --output")

    def test_no_closed_path_nor_database_tool(self):
        texte = SOURCE.read_text(encoding="utf-8") + (RACINE / "tools" / "night_file_messages.py").read_text(encoding="utf-8")
        for ferme in ("psycopg", "sqlite3", "socket", "urllib"):
            self.assertNotIn(ferme, texte)

    def test_no_other_tool_imports_it(self):
        importeurs = []
        for folder in ("tools", "tests"):
            for path in sorted((RACINE / folder).rglob("*")):
                f = path.relative_to(RACINE).as_posix()
                if path.suffix not in (".py", ".sh") or f in ("tools/night_file.py", "tools/night_file_messages.py") or f.startswith(("tests/night_file/", "tests/example_project/")):
                    continue
                if re.search(r"\b(import|from)\s+night_file\b|night_file\.py", path.read_text(encoding="utf-8", errors="replace")):
                    importeurs.append(f)
        self.assertEqual(importeurs, [])


class CheminDePoussee(AvecDossier):
    """The push path section sits after the trunk night, in both languages."""

    def releves(self):
        for n, d in enumerate((0, 200, 700), start=1):
            a = f"{n:012x}" + "0123456789abcdef" * 4
            a = a[:40]
            self.ecrire(self.donnees / "ci" / "before-push" / (a + ".json"), json.dumps({"format": 1, "arbre": a, "debut": "2026-11-25T12:00:00Z", "duree_s": d, "verdict": "vert"}))

    def test_section_placee_juste_apres_la_nuit_du_trunk(self):
        self.releves()
        r = self.dossier_de_nuit()
        titres = [l for l in r.sortie.splitlines() if l.startswith("## ")]
        self.assertIn("## Nuit du trunk", titres, r.sortie)
        self.assertIn("## Chemin de poussée (7 jours)", titres, r.sortie)
        self.assertEqual(titres.index("## Chemin de poussée (7 jours)"), titres.index("## Nuit du trunk") + 1, titres)

    def test_lignes_en_anglais_via_le_dossier_complet(self):
        self.releves()
        r = self.dossier_de_nuit("--language", "en", *PLAGE)
        self.assertIn("push path: 3 records, median 200 s, maximum 700 s, 1 over 300 s (33 %); median target ≤ 300 s: met", r.sortie)
        titres = [l for l in r.sortie.splitlines() if l.startswith("## ")]
        self.assertEqual(titres.index("## Push path (7 days)"), titres.index("## Trunk night") + 1, titres)


if __name__ == "__main__":
    unittest.main()
