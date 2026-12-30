"""
Le relais de session, `tools/relais_session.py`, sur un projet inventé : ses réglages sont dans `hooks/session_relay.json`, ses chemins dans `hooks/lab_paths.tsv`.

 - la décision du rappel (seuil lu dans le fichier `seuil`, repère unique de PostToolUse, rien pour un sous-agent) sur des textes ;
 - `rappel --hook` : l'entrée du crochet sur l'entrée standard, la sortie JSON `additionalContext`, toujours le code 0 ;
 - `ecrire --notes` : les quatre sections, le fichier du relais hors Git, jamais écrasé, codes 0, 2, 4, 78 ;
 - `reprendre` et `reprendre --hook` : le dernier relais non lu, lus.txt ;
 - le nettoyage des fichiers de sessions de plus de sept jours (jamais `seuil`).

L'outil et `lab_paths.py` sont posés dans un dossier temporaire. Un dossier de lab temporaire (dépôt Git jetable pour l'espace de travail) ; aucun vrai dossier de données. Bibliothèque standard seule.

    python3 -I -m unittest discover -s tests/relais_session -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
LAB_SETTINGS = RACINE / "tests" / "example_project" / "lab_paths.tsv"
REGLAGES = {"folder": "drafts/relays", "time_zone": "Asia/Tokyo"}
sys.path.insert(0, str(RACINE / "tools"))
import relais_session  # noqa: E402

NOTES = ("## Travail en cours\nle change 5, groupe 4\n\n## File\n- groupe 5\n\n## Questions en attente\naucune\n\n## Prochaine étape\nécrire le test du groupe 5\n")
SID = "session-essai_1"


class AvecLab(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(os.path.realpath(self._tmp.name))
        self.lab = self.base / "lab"
        self.espace = self.lab / "workspace"
        self.espace.mkdir(parents=True)
        for commande in (["init", "-q", "-b", "main"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "x"]):
            subprocess.run(["git", "-C", str(self.espace), *commande], check=True, capture_output=True)
        self.donnees = self.base / "donnees"
        self.tools = self.base / "tools"
        (self.tools / "hooks").mkdir(parents=True)
        for nom in ("relais_session.py", "lab_paths.py"):
            shutil.copyfile(RACINE / "tools" / nom, self.tools / nom)
        shutil.copyfile(LAB_SETTINGS, self.tools / "hooks" / "lab_paths.tsv")
        self.reglages = self.tools / "hooks" / "session_relay.json"
        self.reglages.write_text(json.dumps(REGLAGES), encoding="utf-8")
        self.sessions = self.donnees / "sessions"
        self.relais = self.lab / "drafts" / "relays"
        self.notes = self.base / "notes.md"
        self.notes.write_text(NOTES, encoding="utf-8")

    def lancer(self, *arguments, entree="", workspace="par défaut", **variables):
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.base / "maison"), "BIKE_DATA": str(self.donnees), "LANG": "C.UTF-8"}
        if workspace == "par défaut":
            env["BIKE_WORKSPACE"] = str(self.espace)
        elif workspace is not None:
            env["BIKE_WORKSPACE"] = workspace
        env.update(variables)
        return subprocess.run([sys.executable, "-I", str(self.tools / "relais_session.py"), *arguments], input=entree, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)

    def pourcentage(self, valeur, sid=SID):
        self.sessions.mkdir(parents=True, exist_ok=True)
        (self.sessions / f"contexte-{sid}").write_text(f"{valeur}\n", encoding="utf-8")

    def entree(self, evenement, sid=SID, **plus):
        return json.dumps({"session_id": sid, "hook_event_name": evenement, **plus})


class DecisionDuRappel(unittest.TestCase):
    def test_seuil_atteint_a_chaque_message_et_une_fois_apres_un_outil(self):
        d = relais_session.decision_rappel
        self.assertTrue(d("UserPromptSubmit", 60, 60, False))
        self.assertTrue(d("UserPromptSubmit", 90, 60, True))
        self.assertFalse(d("UserPromptSubmit", 59, 60, False))
        self.assertTrue(d("PostToolUse", 60, 60, False))
        self.assertFalse(d("PostToolUse", 80, 60, True))
        self.assertFalse(d("PostToolUse", 59, 60, False))

    def test_autres_evenements_et_valeurs_illisibles(self):
        d = relais_session.decision_rappel
        for evenement in ("SessionStart", "Stop", "", None, 3):
            self.assertFalse(d(evenement, 99, 60, False), evenement)
        self.assertFalse(d("UserPromptSubmit", None, 60, False))

    def test_la_ligne_du_rappel(self):
        ligne = relais_session.ligne_rappel(72, 80)
        self.assertEqual(ligne, "relay: context at 72 % (threshold 80 %): finish the current point, write the relay as a safety net (relais_session.py ecrire), then carry on with your work: the automatic compaction of the session follows; do not stop")

    def test_identifiant_de_session(self):
        v = relais_session.session_valide
        for bon in ("a", "A-b_9", "x" * 128):
            self.assertTrue(v(bon), bon)
        for mauvais in ("", "x" * 129, "a/b", "a b", "..", "é", "a.b", None, 5):
            self.assertFalse(v(mauvais), mauvais)

    def test_sections_absentes(self):
        s = relais_session.sections_absentes
        self.assertEqual(s(NOTES), [])
        self.assertEqual(s(NOTES.replace("## Prochaine étape", "## Suite")), ["Prochaine étape"])
        self.assertEqual(s(""), ["Travail en cours", "File", "Questions en attente", "Prochaine étape"])
        self.assertEqual(s(NOTES.replace("## File", "### File")), ["File"])

    def test_choix_du_dernier_relais_non_lu(self):
        c = relais_session.relais_a_reprendre
        noms = ["2026-12-05-0900.md", "2026-12-05-1423.md", "2026-12-05-1423-2.md", "2026-12-04-2359.md", "lus.txt", "autre.md"]
        self.assertEqual(c(noms, set()), "2026-12-05-1423-2.md")
        self.assertEqual(c(noms, {"2026-12-05-1423-2.md"}), "2026-12-05-1423.md")
        self.assertEqual(c(noms, {"2026-12-05-1423-2.md", "2026-12-05-1423.md", "2026-12-05-0900.md"}), "2026-12-04-2359.md")
        self.assertIsNone(c(noms, {n for n in noms}))
        self.assertIsNone(c([], set()))


class RappelEnCrochet(AvecLab):
    def test_au_dessus_du_seuil_a_un_message(self):
        self.pourcentage(85)
        r = self.lancer("rappel", "--hook", entree=self.entree("UserPromptSubmit"))
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        sortie = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(sortie["hookEventName"], "UserPromptSubmit")
        self.assertIn("relay: context at 85 %", sortie["additionalContext"])
        self.assertIn("automatic compaction", sortie["additionalContext"])
        self.assertNotIn("relancer", sortie["additionalContext"])
        self.assertNotIn("relaunch", sortie["additionalContext"])
        self.assertNotIn("restart", sortie["additionalContext"])
        self.assertIn("threshold 80 %", sortie["additionalContext"])

    def test_seuil_par_defaut_80_sans_fichier(self):
        self.pourcentage(79)
        self.assertEqual(self.lancer("rappel", "--hook", entree=self.entree("UserPromptSubmit")).stdout, "")
        self.pourcentage(80)
        self.assertIn("threshold 80 %", self.lancer("rappel", "--hook", entree=self.entree("UserPromptSubmit")).stdout)
        self.assertEqual(relais_session.SEUIL_DEFAUT, 80)

    def test_une_seule_fois_apres_un_outil(self):
        self.pourcentage(80)
        premier = self.lancer("rappel", "--hook", entree=self.entree("PostToolUse", tool_name="Bash"))
        second = self.lancer("rappel", "--hook", entree=self.entree("PostToolUse", tool_name="Bash"))
        self.assertEqual(json.loads(premier.stdout)["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertEqual((second.returncode, second.stdout), (0, ""))
        self.assertTrue((self.sessions / f"rappel-{SID}").exists())
        autre = self.lancer("rappel", "--hook", entree=self.entree("UserPromptSubmit"))
        self.assertIn("relay", autre.stdout, "le message à l'utilisateur rappelle à chaque fois")

    def test_seuil_lu_dans_le_fichier_et_valeurs_invalides(self):
        self.pourcentage(50)
        self.assertEqual(self.lancer("rappel", "--hook", entree=self.entree("UserPromptSubmit")).stdout, "")
        for texte, attendu in (("40\n", True), ("50\n", True), ("51\n", False), ("0\n", False), ("100\n", False), ("abc\n", False), ("", False), ("-3\n", False)):
            (self.sessions / "seuil").write_text(texte, encoding="utf-8")
            r = self.lancer("rappel", "--hook", entree=self.entree("UserPromptSubmit"))
            self.assertEqual(bool(r.stdout), attendu, texte)   # une valeur invalide : 80, donc 50 reste en dessous

    def test_sous_agent_fichier_absent_session_invalide_entree_illisible(self):
        self.pourcentage(90)
        self.assertEqual(self.lancer("rappel", "--hook", entree=self.entree("UserPromptSubmit", agent_id="a1")).stdout, "")
        self.assertEqual(self.lancer("rappel", "--hook", entree=self.entree("UserPromptSubmit", sid="autre") .replace(SID, "autre")).stdout, "")
        for entree in (self.entree("UserPromptSubmit", sid="../x"), self.entree("UserPromptSubmit", sid=""), "pas du json", "", "[]", "null", '{"session_id": 5}'):
            r = self.lancer("rappel", "--hook", entree=entree)
            self.assertEqual((r.returncode, r.stdout), (0, ""), entree)

    def test_valeur_du_pourcentage_invalide(self):
        for texte in ("abc", "101", "-1", "", "7.5"):
            self.sessions.mkdir(parents=True, exist_ok=True)
            (self.sessions / f"contexte-{SID}").write_text(texte, encoding="utf-8")
            r = self.lancer("rappel", "--hook", entree=self.entree("UserPromptSubmit"))
            self.assertEqual((r.returncode, r.stdout), (0, ""), texte)

    def test_jamais_de_blocage_meme_sans_dossier_ni_variables(self):
        r = self.lancer("rappel", "--hook", entree=self.entree("UserPromptSubmit"), workspace=None, BIKE_DATA=str(self.base / "absent"))
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        r = self.lancer("rappel", "--hook", entree=self.entree("PostToolUse"), BIKE_DATA="/proc/interdit/x")
        self.assertEqual(r.returncode, 0)


class Ecrire(AvecLab):
    def test_relais_ecrit_avec_worktrees_et_sections(self):
        r = self.lancer("ecrire", "--notes", str(self.notes))
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout)
        lignes = r.stdout.rstrip("\n").split("\n")
        self.assertTrue(lignes[0].startswith("relay written: "))
        self.assertEqual(lignes[-1], "line to paste into a new session: resume the relay")
        fichiers = sorted(self.relais.glob("*.md"))
        self.assertEqual(len(fichiers), 1)
        self.assertEqual(lignes[0], f"relay written: {fichiers[0]}")
        texte = fichiers[0].read_text(encoding="utf-8")
        self.assertRegex(fichiers[0].name, r"^\d{4}-\d{2}-\d{2}-\d{4}\.md$")
        self.assertIn("## Worktrees", texte)
        self.assertIn("- main: workspace", texte)
        for titre in ("Travail en cours", "File", "Questions en attente", "Prochaine étape"):
            self.assertIn(f"## {titre}", texte)
        self.assertIn("écrire le test du groupe 5", texte)
        self.assertLess(texte.index("## Worktrees"), texte.index("## Travail en cours"))
        self.assertEqual(list(self.relais.glob("*.tmp")) + list(self.relais.glob(".*")), [])

    def test_section_absente_code_2_et_aucun_fichier(self):
        self.notes.write_text(NOTES.replace("## Prochaine étape", "## Suite"), encoding="utf-8")
        r = self.lancer("ecrire", "--notes", str(self.notes))
        self.assertEqual(r.returncode, 2)
        self.assertIn("relay refused: missing section: Prochaine étape", r.stdout + r.stderr)
        self.assertFalse(self.relais.exists() and list(self.relais.iterdir()))

    def test_notes_illisibles_ou_usage(self):
        self.assertEqual(self.lancer("ecrire", "--notes", str(self.base / "absent.md")).returncode, 2)
        self.assertEqual(self.lancer("ecrire").returncode, 2)
        self.assertEqual(self.lancer("ecrire", "--notes").returncode, 2)
        self.assertEqual(self.lancer("inconnu").returncode, 2)
        self.assertEqual(self.lancer().returncode, 2)

    def test_meme_minute_nom_distinct_et_premier_intact(self):
        horloge = {"SESSION_RELAY_CLOCK": "2026-12-05T14:23:10"}
        premier = self.lancer("ecrire", "--notes", str(self.notes), **horloge)
        contenu = (self.relais / "2026-12-05-1423.md").read_text(encoding="utf-8")
        self.notes.write_text(NOTES.replace("groupe 4", "groupe 7"), encoding="utf-8")
        second = self.lancer("ecrire", "--notes", str(self.notes), **horloge)
        troisieme = self.lancer("ecrire", "--notes", str(self.notes), **horloge)
        self.assertEqual((premier.returncode, second.returncode, troisieme.returncode), (0, 0, 0))
        self.assertEqual(sorted(p.name for p in self.relais.glob("*.md")), ["2026-12-05-1423-2.md", "2026-12-05-1423-3.md", "2026-12-05-1423.md"])
        self.assertEqual((self.relais / "2026-12-05-1423.md").read_text(encoding="utf-8"), contenu)
        self.assertIn("groupe 7", (self.relais / "2026-12-05-1423-2.md").read_text(encoding="utf-8"))

    def test_ecriture_impossible_code_4_sans_fichier_a_moitie_ecrit(self):
        (self.lab / "drafts").mkdir()
        (self.lab / "drafts" / "relays").write_text("un fichier à la place du dossier", encoding="utf-8")
        r = self.lancer("ecrire", "--notes", str(self.notes))
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("relay not written", r.stdout + r.stderr)

    def test_dossiers_du_lab_inconnus_code_78(self):
        r = self.lancer("ecrire", "--notes", str(self.notes), workspace=str(self.base / "absent"))
        self.assertEqual(r.returncode, 78, r.stdout + r.stderr)
        r = self.lancer("reprendre", workspace=str(self.base / "absent"))
        self.assertEqual(r.returncode, 78, r.stdout + r.stderr)

    def test_nettoyage_des_fichiers_de_sessions_de_plus_de_sept_jours(self):
        self.sessions.mkdir(parents=True)
        vieux, recent, seuil = self.sessions / f"contexte-{SID}", self.sessions / "contexte-recent", self.sessions / "seuil"
        for chemin in (vieux, recent, seuil, self.sessions / "rappel-vieux"):
            chemin.write_text("50\n", encoding="utf-8")
        ancien = time.time() - 8 * 86400
        for chemin in (vieux, seuil, self.sessions / "rappel-vieux"):
            os.utime(chemin, (ancien, ancien))
        self.assertEqual(self.lancer("ecrire", "--notes", str(self.notes)).returncode, 0)
        self.assertEqual(sorted(p.name for p in self.sessions.iterdir()), ["contexte-recent", "seuil"])
        (self.sessions / "contexte-vieux2").write_text("1\n", encoding="utf-8")
        os.utime(self.sessions / "contexte-vieux2", (ancien, ancien))
        self.lancer("reprendre")
        self.assertFalse((self.sessions / "contexte-vieux2").exists())
        self.assertTrue(seuil.exists())


class Reprendre(AvecLab):
    def poser(self, *noms):
        self.relais.mkdir(parents=True, exist_ok=True)
        for nom in noms:
            (self.relais / nom).write_text("# relais\n", encoding="utf-8")

    def test_reprise_puis_plus_rien(self):
        self.poser("2026-12-05-0900.md", "2026-12-05-1423.md")
        (self.relais / "lus.txt").write_text("2026-12-05-0900.md\n", encoding="utf-8")
        r = self.lancer("reprendre")
        self.assertEqual((r.returncode, r.stdout), (0, f"relay to resume: {self.relais / '2026-12-05-1423.md'}\n"))
        self.assertIn("2026-12-05-1423.md", (self.relais / "lus.txt").read_text(encoding="utf-8").split())
        r = self.lancer("reprendre")
        self.assertEqual((r.returncode, r.stdout), (1, "no relay to resume\n"))

    def test_aucun_dossier_de_relais(self):
        r = self.lancer("reprendre")
        self.assertEqual((r.returncode, r.stdout), (1, "no relay to resume\n"))

    def test_le_mode_crochet_ne_marque_rien_et_sort_toujours_0(self):
        self.poser("2026-12-05-1423.md")
        for _ in range(2):
            r = self.lancer("reprendre", "--hook")
            self.assertEqual((r.returncode, r.stdout), (0, f"relay to resume: {self.relais / '2026-12-05-1423.md'}\n"))
        self.assertFalse((self.relais / "lus.txt").exists())
        (self.relais / "lus.txt").write_text("2026-12-05-1423.md\n", encoding="utf-8")
        r = self.lancer("reprendre", "--hook")
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        r = self.lancer("reprendre", "--hook", workspace=str(self.base / "absent"))
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_ecrire_puis_reprendre(self):
        self.assertEqual(self.lancer("ecrire", "--notes", str(self.notes)).returncode, 0)
        r = self.lancer("reprendre")
        self.assertEqual(r.returncode, 0)
        self.assertTrue(r.stdout.startswith("relay to resume: "))
        self.assertEqual(self.lancer("reprendre").returncode, 1)


class Reglages(AvecLab):
    """« The relay reads its two settings » : chaque refus arrête `ecrire` et `reprendre` avec le code 78, avant toute écriture."""

    def presents(self):
        return sorted(str(p.relative_to(self.lab)) for p in self.lab.rglob("*") if ".git" not in p.parts)

    def refus(self, fin):
        avant = self.presents()
        ligne = f"relay: settings refused (session_relay.json): {fin}\n"
        for arguments in (("ecrire", "--notes", str(self.notes)), ("reprendre",)):
            r = self.lancer(*arguments)
            self.assertEqual((r.returncode, r.stdout), (78, ligne), r.stderr)
        self.assertEqual(self.presents(), avant)

    def ecrire_reglages(self, texte):
        self.reglages.write_text(texte, encoding="utf-8")

    def test_relais_ecrit_au_dossier_des_reglages(self):
        r = self.lancer("ecrire", "--notes", str(self.notes), SESSION_RELAY_CLOCK="2026-12-05T14:23:10")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.lab / "drafts" / "relays" / "2026-12-05-1423.md").is_file())

    def test_reglages_absents(self):
        self.reglages.unlink()
        self.refus("missing")

    def test_reglages_qui_sont_un_lien_puis_illisibles(self):
        ailleurs = self.base / "ailleurs.json"
        ailleurs.write_text(json.dumps(REGLAGES), encoding="utf-8")
        self.reglages.unlink()
        self.reglages.symlink_to(ailleurs)
        self.refus("link")
        self.reglages.unlink()
        for texte in ("{folder", "[]"):
            self.ecrire_reglages(texte)
            self.refus("unreadable")

    def test_reglage_ecrit_deux_fois(self):
        self.ecrire_reglages('{"folder": "a", "folder": "b", "time_zone": "Asia/Tokyo"}')
        self.refus("duplicate key folder")

    def test_reglage_inconnu_puis_absent(self):
        self.ecrire_reglages(json.dumps({**REGLAGES, "zone": "x"}))
        self.refus("setting zone unknown")
        self.ecrire_reglages(json.dumps({"folder": "drafts/relays"}))
        self.refus("setting time_zone missing")

    def test_dossier_qui_sort_du_lab(self):
        for dossier in ("../relays", "/tmp/relays", "a//b", ".git/relays", ""):
            with self.subTest(dossier):
                self.ecrire_reglages(json.dumps({**REGLAGES, "folder": dossier}))
                self.refus("setting folder unexpected")

    def test_dossier_dans_le_depot(self):
        self.ecrire_reglages(json.dumps({**REGLAGES, "folder": "workspace/relays"}))
        self.refus("setting folder unexpected")

    def test_dossier_qui_est_un_lien_vers_le_depot(self):
        (self.lab / "drafts").symlink_to(self.espace)
        self.refus("setting folder unexpected")
        self.assertFalse((self.espace / "relays").exists())


class CrochetJamaisGene(AvecLab):
    """« The relay hook never disturbs a session »."""

    def test_rappel_sans_reglages(self):
        self.reglages.unlink()
        self.pourcentage(85)
        r = self.lancer("rappel", "--hook", entree=self.entree("UserPromptSubmit"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("relay: context at 85 % (threshold 80 %)", json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])

    def test_reprise_en_crochet_sans_reglages(self):
        self.relais.mkdir(parents=True)
        (self.relais / "2026-12-05-1423.md").write_text("# relais\n", encoding="utf-8")
        self.reglages.unlink()
        r = self.lancer("reprendre", "--hook")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_module_des_chemins_qui_s_arrete(self):
        (self.tools / "lab_paths.py").write_text(
            "def __getattr__(name):\n    def stop(*args, **kwargs):\n        raise SystemExit(78)\n    return stop\n", encoding="utf-8")
        self.pourcentage(85)
        for arguments, entree in ((("rappel", "--hook"), self.entree("UserPromptSubmit")), (("reprendre", "--hook"), "")):
            with self.subTest(arguments):
                r = self.lancer(*arguments, entree=entree)
                self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)


if __name__ == "__main__":
    unittest.main()