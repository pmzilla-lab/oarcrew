"""Une seule lecture du verrou dans `freeze --check` : la décision et le message viennent de la même lecture.
Le faux `freeze_scope` du module du projet rend « tenu » au premier appel puis « libre » aux suivants, et compte ses appels.

    python3 -W ignore -m unittest discover -s tests/pilot -p test_pilot_single_read.py -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pilot_case as A  # noqa: E402


class UneSeuleLecture(unittest.TestCase):
    def test_verrou_disparu_entre_deux_lectures(self):
        labo = A.Labo()
        appels = labo.tmp / "calls.txt"
        module = labo.tools / "pilot_project.py"
        module.write_text(module.read_text(encoding="utf-8") + f'''

def freeze_scope(common, now=None):
    with open({str(appels)!r}, "a", encoding="utf-8") as log:
        log.write("x")
    held = len(Path({str(appels)!r}).read_text(encoding="utf-8")) == 1
    return {{"branch": "feat/bikes", "start": 1000, "token": "t", "worktrees": [str({str(labo.ws)!r})] if held else [],
            "stale": False, "held": held, "readable": True}}
''', encoding="utf-8")
        r = labo.pilot("freeze", "--check")
        self.assertEqual(appels.read_text(encoding="utf-8"), "x", "le verrou n'est lu qu'une fois")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertEqual(r.stdout, "", "aucun message « fin en cours » d'un autre worktree")
        self.assertIn("feat/bikes", r.stderr)


if __name__ == "__main__":
    unittest.main()
