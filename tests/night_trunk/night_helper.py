"""
Common helper of the nuit_trunk suite: a throwaway Git repository with a linear history, a throwaway data folder, and tools/nuit_trunk.py laid in a throwaway tools/ folder with invented settings.
Nothing here touches a real repository or a real data folder: everything lives in a temporary folder.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "night_settings"))
import invented_settings  # noqa: E402

MACHINE_ZONE = "Pacific/Auckland"   # the zone of the machine is kept apart from the one of the settings
GIT_ENV = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_AUTHOR_NAME": "essai", "GIT_AUTHOR_EMAIL": "essai@example.invalid",
           "GIT_COMMITTER_NAME": "essai", "GIT_COMMITTER_EMAIL": "essai@example.invalid"}


def hexa(n):
    """Un identifiant de 40 caractères hexadécimaux, stable, pour les essais sans dépôt."""
    return ("%02x" % n) * 20


class Resultat:
    def __init__(self, p):
        self.code, self.sortie, self.erreur = p.returncode, p.stdout, p.stderr
        self.texte = self.sortie + self.erreur

    def json(self):
        return json.loads(self.sortie)


class Banc:
    """Un dépôt jetable (commit initial c0 puis c1..cn, chacun ajoutant un fichier tools/c<i>.txt) et un dossier de données jetable."""

    def __init__(self, test, n=0):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp(prefix="night-trunk-")))
        test.addCleanup(shutil.rmtree, self.tmp, True)
        self.test = test
        self.depot = self.tmp / "depot"
        self.donnees = self.tmp / "donnees"
        self.tool = invented_settings.lay(self.tmp / "tools", "nuit_trunk.py") / "nuit_trunk.py"
        self.depot.mkdir()
        self.donnees.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commits = []
        self.valider("tools/base.txt")   # c0, le dernier vert
        for i in range(1, n + 1):
            self.valider(f"tools/c{i}.txt")

    def git(self, *args):
        env = {**os.environ, **GIT_ENV}
        return subprocess.run(["git", "-C", str(self.depot), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()

    def valider(self, chemin):
        f = self.depot / chemin
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(chemin + "\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("-c", "commit.gpgsign=false", "commit", "-q", "-m", "change " + chemin)
        self.commits.append(self.git("rev-parse", "HEAD"))
        return self.commits[-1]

    def arbre(self, commit):
        return self.git("rev-parse", commit + "^{tree}")

    def ecrire(self, chemin, texte):
        chemin = Path(chemin)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(texte, encoding="utf-8")
        return chemin

    def ecrire_json(self, chemin, objet):
        return self.ecrire(chemin, json.dumps(objet))

    def poussees(self, lignes):
        """lignes : (date ISO, forme, main avant, main après, source du vert) ; <données>/trunk/poussees.tsv, tabulations, sans en-tête."""
        return self.ecrire(self.donnees / "trunk" / "poussees.tsv", "".join("\t".join(ligne) + "\n" for ligne in lignes))

    def nuit(self, *args):
        p = subprocess.run([sys.executable, "-I", str(self.tool), *map(str, args)], capture_output=True, text=True, stdin=subprocess.DEVNULL, cwd=str(self.tmp),
                           env={"PATH": os.environ.get("PATH", ""), "HOME": str(self.tmp), "LC_ALL": "C", "TZ": MACHINE_ZONE, **GIT_ENV})
        return Resultat(p)
