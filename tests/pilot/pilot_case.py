"""Fixture commun de la suite tests/pilot, sur un projet inventé de location de vélos.

Un faux laboratoire dans un dossier temporaire : un dépôt « ws » (l'espace de travail) avec un dépôt distant nu, trois worktrees liés
(propre, sale, fusionné), un dossier d'exécution détaché, un faux instantané du lecteur de la file, une fausse liste de noms,
un faux fichier d'identifiants, une fausse liste de processus (PILOT_LSOF), une horloge (PILOT_NOW) et un intervalle de sondage
(PILOT_POLL_SECONDS) imposés. Un faux `gh` en tête du PATH note chaque appel dans $GH_LOG (aucun appel attendu).
Rien n'est lu ni écrit hors du dossier temporaire : jamais le vrai espace de travail, le vrai dossier Git commun, le vrai instantané
ni la vraie liste de noms sensibles.
"""
import atexit
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
SOURCES = (RACINE / "tools" / "pilot.py", RACINE / "tools" / "pilot_messages.py")
INVENTED = Path(__file__).resolve().parent / "invented_pilot_project.py"
# Les outils de l'atelier posés à côté du module du projet inventé, dans le dossier temporaire.
TOOLS = ("pilot.py", "pilot_messages.py", "messages.py", "lab_paths.py")
LAB_SETTINGS = RACINE / "tests" / "example_project" / "lab_paths.tsv"

NOM_SENSIBLE = "Zorglub"                  # nom de la fausse liste
IDENTIFIANT = "identifiant-fictif-7q"      # identifiant du faux fichier d'identifiants
CLE_TICKET = "ABCD-123"
BRANCHE_PROPRE = "chore/spec-r12"
BRANCHE_SALE = "feat/demo-change"
BRANCHE_FUSIONNEE = "chore/r7-fini"
NOM_LOCK = "bike-finish.json"             # même nom que dans le module du projet inventé
NOTES = "bike-notes"
JETON = "jeton-de-test-0123456789abcdef"

_TMP = []
atexit.register(lambda: [shutil.rmtree(d, ignore_errors=True) for d in _TMP])


def git(dossier, *args, env=None, check=True):
    e = dict(os.environ)
    e.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
              "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
              "GIT_COMMITTER_EMAIL": "t@example.org", "GIT_TERMINAL_PROMPT": "0"})
    for v in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        e.pop(v, None)
    if env:
        e.update(env)
    r = subprocess.run(["git", "-C", str(dossier), *args], capture_output=True, text=True, env=e, stdin=subprocess.DEVNULL)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} : {r.stderr}")
    return r.stdout.strip()


def processus_mort():
    """Numéro d'un processus qui n'existe plus."""
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


class Labo:
    def __init__(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp(prefix="pilot-test-")))
        _TMP.append(str(self.tmp))
        self.lab = self.tmp / "lab"
        self.ws = self.lab / "ws"
        self.run = self.lab / "run"
        self.distant = self.tmp / "distant.git"
        self.donnees = self.tmp / "donnees"
        self.contenu_factice = self.tmp / "contenu"
        self.noms = self.tmp / "noms.txt"
        self.bin = self.tmp / "bin"
        self.gh_log = self.tmp / "gh.log"
        self.lsof = self.tmp / "lsof.txt"
        for d in (self.lab, self.donnees, self.contenu_factice / ".bike", self.bin):
            d.mkdir(parents=True, exist_ok=True)
        self.noms.write_text(f"# fausse liste\n{NOM_SENSIBLE}\n", encoding="utf-8")
        (self.contenu_factice / ".bike" / "identifiers.txt").write_text(IDENTIFIANT + "\n", encoding="utf-8")
        self.tools = self.tmp / "tools"
        (self.tools / "hooks").mkdir(parents=True)
        for nom in TOOLS:
            shutil.copyfile(RACINE / "tools" / nom, self.tools / nom)
        shutil.copyfile(LAB_SETTINGS, self.tools / "hooks" / "lab_paths.tsv")
        shutil.copyfile(INVENTED, self.tools / "pilot_project.py")
        faux_gh = self.bin / "gh"
        faux_gh.write_text(f'#!/bin/sh\necho "gh $*" >> "{self.gh_log}"\nexit 1\n', encoding="utf-8")
        faux_gh.chmod(0o755)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.distant)], check=True, capture_output=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.ws)], check=True, capture_output=True)
        (self.ws / "base.txt").write_text("base\n", encoding="utf-8")
        git(self.ws, "add", ".")
        git(self.ws, "commit", "-q", "-m", "base")
        git(self.ws, "remote", "add", "origin", str(self.distant))
        git(self.ws, "push", "-q", "origin", "main")
        self.commun = Path(git(self.ws, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        self.wt_propre = self.lab / "wt-propre"
        self.wt_sale = self.lab / "wt-sale"
        self.wt_fusionne = self.lab / "wt-fusionne"
        git(self.ws, "worktree", "add", "-q", "-b", BRANCHE_PROPRE, str(self.wt_propre))
        (self.wt_propre / "propre.txt").write_text("p\n", encoding="utf-8")
        git(self.wt_propre, "add", ".")
        git(self.wt_propre, "commit", "-q", "-m", "travail propre")
        git(self.ws, "worktree", "add", "-q", "-b", BRANCHE_SALE, str(self.wt_sale))
        (self.wt_sale / "sale-un.txt").write_text("1\n", encoding="utf-8")
        (self.wt_sale / "sale-deux.txt").write_text("2\n", encoding="utf-8")
        git(self.ws, "worktree", "add", "-q", "-b", BRANCHE_FUSIONNEE, str(self.wt_fusionne))
        (self.wt_fusionne / "fini.txt").write_text("f\n", encoding="utf-8")
        git(self.wt_fusionne, "add", ".")
        git(self.wt_fusionne, "commit", "-q", "-m", "travail fini")
        git(self.ws, "merge", "-q", "--no-ff", "-m", "fusion", BRANCHE_FUSIONNEE)
        git(self.ws, "worktree", "add", "-q", "--detach", str(self.run), "main")
        self.ecrire_instantane()
        self.ecrire_lsof("")

    # --- décor -------------------------------------------------------------------------------------------------------------
    def ecrire_instantane(self, change="demo-change", numero=30):
        corps = f"```yaml\nid: R-{numero}\nchange: {change}\n```\n"
        issues = [{"number": 300 + numero, "title": f"R-{numero} · Démonstration", "body": corps, "state": "open", "labels": [],
                   "milestone": None, "parent": None, "blocked_by": [], "status": "In progress", "reason": ""}]
        (self.donnees / "queue.json").write_text(
            json.dumps({"date": "2026-10-18", "issues": issues, "milestones": {}}), encoding="utf-8")

    def retirer_instantane(self):
        (self.donnees / "queue.json").unlink()

    def ecrire_lsof(self, contenu):
        """Contenu imprimé par la fausse liste de processus (lignes p… et n… de lsof -F pn)."""
        self.lsof.write_text(contenu, encoding="utf-8")

    @property
    def gestes(self):
        """Fausse file des gestes : toujours dans le dossier temporaire, jamais le vrai fichier."""
        return self.tmp / "gestes.md"

    def ecrire_gestes(self, contenu):
        self.gestes.write_text(contenu, encoding="utf-8")

    def retirer_gestes(self):
        self.gestes.unlink(missing_ok=True)

    def lsof_commande(self):
        return f"cat {self.lsof}"

    def poser_verrou(self, pid=None, branche="feat/autre", debut=None, jeton=JETON, racine=None):
        fichier = (racine or self.commun) / NOM_LOCK
        fichier.write_text(json.dumps({"pid": os.getpid() if pid is None else pid, "start": int(time.time()) if debut is None else debut,
                                       "branch": branche, "token": jeton, "worktrees": None}), encoding="utf-8")
        return fichier

    def lister_worktrees(self, worktrees):
        """La liste des worktrees gelés du verrou (absente à la pose : tout appelant est gelé)."""
        fichier = self.commun / NOM_LOCK
        verrou = json.loads(fichier.read_text(encoding="utf-8"))
        verrou["worktrees"] = list(worktrees)
        fichier.write_text(json.dumps(verrou), encoding="utf-8")

    def retirer_verrou(self):
        (self.commun / NOM_LOCK).unlink(missing_ok=True)

    def contenu_verrou(self):
        fichier = self.commun / NOM_LOCK
        return fichier.read_text(encoding="utf-8") if fichier.is_file() else None

    # --- lancement -----------------------------------------------------------------------------------------------------------
    def env(self, **extra):
        e = dict(os.environ)
        for v in ("FINISH_LOCK_TOKEN", "BIKE_LOCK_MAX_AGE", "PILOT_NOW", "PILOT_LSOF", "PILOT_POLL_SECONDS",
                  "PILOT_WAIT_UNIT_SECONDS", "BIKE_RUN", "BIKE_BACKUPS", "BIKE_CONTEXT", "BIKE_WORKTREES", "BIKE_PINNED", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            e.pop(v, None)
        e.update({
            "PATH": f"{self.bin}:{e.get('PATH', '')}",
            "BIKE_DATA": str(self.donnees),
            "BIKE_NAMES": str(self.noms),
            "BIKE_WORKSPACE": str(self.contenu_factice),
            "PILOT_LSOF": self.lsof_commande(),
            "PILOT_GESTES": str(self.gestes),
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_TERMINAL_PROMPT": "0",
            "HOME": str(self.tmp / "maison"),
        })
        e.update(extra)
        return {k: v for k, v in e.items() if v is not None}

    @staticmethod
    def with_language(args, language):
        """The French texts are asked for explicitly; language=None leaves the default of the tool."""
        if language and "--language" not in args:
            return ("--language", language, *args)
        return args

    def pilot(self, *args, cwd=None, env=None, timeout=60, language="fr"):
        r = subprocess.run([sys.executable, "-I", str(self.tools / "pilot.py"), *self.with_language(args, language)], cwd=str(cwd or self.ws), capture_output=True, text=True,
                           env=env if env is not None else self.env(), stdin=subprocess.DEVNULL, timeout=timeout)
        return r

    def popen(self, *args, cwd=None, env=None, language="fr"):
        return subprocess.Popen([sys.executable, "-I", str(self.tools / "pilot.py"), *self.with_language(args, language)], cwd=str(cwd or self.ws), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, env=env if env is not None else self.env(), stdin=subprocess.DEVNULL)

    # --- empreintes ------------------------------------------------------------------------------------------------------------
    def etat_git(self):
        """Condensé de tout ce que le dépôt commun garde (références, index, configuration, empreintes), notes et verrou exclus."""
        h = hashlib.sha256()
        for racine, dossiers, fichiers in os.walk(self.commun):
            dossiers[:] = sorted(d for d in dossiers if d not in (NOTES,))
            for f in sorted(fichiers):
                chemin = Path(racine) / f
                h.update(str(chemin.relative_to(self.commun)).encode())
                try:
                    h.update(chemin.read_bytes())
                except OSError:
                    pass
        for wt in (self.ws, self.wt_propre, self.wt_sale, self.wt_fusionne):
            gitfile = wt / ".git"
            if gitfile.is_file():
                h.update(gitfile.read_bytes())
        return h.hexdigest()

    def appels_gh(self):
        return self.gh_log.read_text(encoding="utf-8") if self.gh_log.exists() else ""

    def fichiers_notes(self):
        d = self.commun / NOTES
        return sorted(p.name for p in d.iterdir()) if d.is_dir() else []

    def heure(self, debut):
        return time.strftime("%H:%M", time.localtime(debut))