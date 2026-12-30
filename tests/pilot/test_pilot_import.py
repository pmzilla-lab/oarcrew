"""Le pilote importé sans passer par `main()` : `freeze_state` avec le seul dossier Git commun et `guard_finds` chargent eux-mêmes le module
du projet. L'import se fait dans un processus neuf.

    python3 -W ignore -m unittest discover -s tests/pilot -p test_pilot_import.py -q
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pilot_case as A  # noqa: E402

CALLS = """
import json, sys
sys.path.insert(0, sys.argv[1])
import pilot
state, lock = pilot.freeze_state(sys.argv[2])
found = [pilot.guard_finds("see %s first"), pilot.guard_finds("nothing to report")]
print(json.dumps([state, lock["branch"], found]))
""" % A.NOM_SENSIBLE


class SimpleImport(unittest.TestCase):
    def test_the_two_calls_after_a_simple_import(self):
        labo = A.Labo()
        labo.poser_verrou(branche="feat/bikes")
        r = subprocess.run([sys.executable, "-I", "-B", "-c", CALLS, str(labo.tools), str(labo.commun)], cwd=labo.wt_propre, env=labo.env(),
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), ["tenu", "feat/bikes", [True, False]])


if __name__ == "__main__":
    unittest.main()
