"""Helper of the author_measures tests: the tools are laid in a throwaway tools/ folder with invented settings and the places of the example project.

Everything lives in temporary folders: data folder, throwaway Git repository (author and commit dates set by variables), steps folder. No network, no database.
"""
import atexit
import datetime as dt
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tests" / "night_settings"))
import invented_settings  # noqa: E402

NAMES = ("author_measures.py", "author_measures_messages.py", "delivery_lead_times.py", "lab_paths.py", "messages.py", "workshop_settings.py")
MACHINE_ZONE = "Etc/GMT-1"   # the zone of the machine is kept apart from the one of the settings


def lay(folder, **options):
    """The tools of the measures in folder; a tool not yet written is left out, the test then fails on what is missing."""
    present = [name for name in NAMES if (RACINE / "tools" / name).is_file()]
    folder = invented_settings.lay(folder, *present, **options)
    (folder / "hooks").mkdir(exist_ok=True)
    shutil.copyfile(RACINE / "tests" / "example_project" / "lab_paths.tsv", folder / "hooks" / "lab_paths.tsv")
    return folder


_LAID = tempfile.mkdtemp(prefix="measures-")
atexit.register(shutil.rmtree, _LAID, True)
TOOLS = lay(Path(_LAID) / "tools")
sys.path.insert(0, str(TOOLS))
import author_measures as ma  # noqa: E402

JOUR = dt.date(2026, 12, 5)


def date(jour, heure):
    """Une date Git en UTC : jour 1 = 2026-12-01."""
    return f"2026-12-{jour:02d}T{heure:02d}:00:00+0000"


class Depot(unittest.TestCase):
    """Un dépôt Git jetable sur main, un dossier de données et une variable d'environnement qui les désigne."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ws = self.tmp / "contenu"
        self.ws.mkdir()
        self.donnees = self.tmp / "donnees"
        self.donnees.mkdir()
        patch = mock.patch.dict(os.environ, {"BIKE_DATA": str(self.donnees), "BIKE_WORKSPACE": str(self.ws)})
        patch.start()
        self.addCleanup(patch.stop)
        self.git("init", "-q", "-b", "main")
        self.commit("base", "README", "x\n", date(1, 8))

    def git(self, *args, quand=None):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.tmp), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}
        if quand:
            env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = quand
        r = subprocess.run(["git", "-c", "commit.gpgsign=false", "-C", str(self.ws), *args], capture_output=True, text=True, env=env, check=True)
        return r.stdout.strip()

    def commit(self, message, chemin, contenu, quand):
        fichier = self.ws / chemin
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_text(contenu, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message, quand=quand)
        return self.git("rev-parse", "HEAD")

    def tete(self):
        return self.git("rev-parse", "refs/heads/main")

    def fusionner(self, branche, quand):
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", f"Merge branch '{branche}'", branche, quand=quand)
        return self.tete()

    def branche(self, nom):
        self.git("checkout", "-q", "-b", nom, "main")

    def journal(self):
        return self.donnees / "mesures" / "livraison.jsonl"