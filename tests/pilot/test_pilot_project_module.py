"""Le pilote prend la part du projet d'un module posé à côté de lui : ce qu'il fait quand ce module manque, est faux ou s'arrête.
Spec : « The pilot takes the project's part from one module », « The freeze check never says free without a judgement »,
« A note is kept only after the check of the project ».

    python3 -W ignore -m unittest discover -s tests/pilot -p test_pilot_project_module.py -q
"""
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pilot_case as A  # noqa: E402

REFUSED = "pilot : module du projet refusé (pilot_project.py)"
STOPPED = "pilot : arrêt du module du projet (pilot_project.py)"
ANSWER = "pilot : réponse du module du projet refusée (pilot_project.py)"


class WithLab(unittest.TestCase):
    def setUp(self):
        self.labo = A.Labo()
        self.module = self.labo.tools / "pilot_project.py"
        self.original = self.module.read_text(encoding="utf-8")

    def override(self, code):
        """The invented module with some names redefined or removed at its end."""
        self.module.write_text(self.original + "\n\n" + code + "\n", encoding="utf-8")

    def assert_refused(self, result, code, line):
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, line + "\n")

    def held(self, **more):
        self.labo.poser_verrou(branche="feat/bikes", **more)


class ProjectModule(WithLab):
    def test_module_absent_in_french_then_english(self):
        self.module.unlink()
        self.assert_refused(self.labo.pilot("status"), 78, f"{REFUSED} : absent")
        self.assert_refused(self.labo.pilot("--language", "en", "status"), 78, "pilot: project module refused (pilot_project.py): missing")

    def test_name_missing(self):
        self.override("del freezes")
        self.assert_refused(self.labo.pilot("freeze", "--check"), 78, f"{REFUSED} : freezes absent")

    def test_module_that_cannot_be_loaded(self):
        self.override("import bike_file_that_does_not_exist")
        self.assert_refused(self.labo.pilot("freeze", "--check"), 78, f"{REFUSED} : illisible")

    def test_module_that_stops_while_loading_even_with_code_0(self):
        self.override("raise SystemExit(0)")
        self.assert_refused(self.labo.pilot("freeze", "--check"), 78, f"{REFUSED} : illisible")

    def test_module_looked_for_beside_the_tool_only(self):
        marker = self.labo.tmp / "executed.txt"
        other = self.labo.tmp / "elsewhere"
        other.mkdir()
        for folder in (other, self.labo.ws):
            (folder / "pilot_project.py").write_text(f"open({str(marker)!r}, 'w').close()\n" + self.original, encoding="utf-8")
        self.module.unlink()
        for cwd, env in ((self.labo.ws, self.labo.env()), (self.labo.wt_propre, self.labo.env(PYTHONPATH=str(other)))):
            r = subprocess.run([sys.executable, str(self.labo.tools / "pilot.py"), "--language", "fr", "freeze", "--check"], cwd=cwd, env=env,
                               capture_output=True, text=True, timeout=60)
            self.assert_refused(r, 78, f"{REFUSED} : absent")
        self.assertFalse(marker.exists(), "le module trouvé ailleurs n'est pas exécuté")


class FreezeCheck(WithLab):
    def test_finish_running_that_covers_the_caller(self):
        start = int(time.mktime(time.strptime(time.strftime("%Y-%m-%d") + " 09:05", "%Y-%m-%d %H:%M")))
        self.held(debut=start)
        self.labo.lister_worktrees([str(self.labo.wt_propre)])
        r = self.labo.pilot("freeze", "--check", cwd=self.labo.wt_propre, env=self.labo.env(PILOT_NOW=str(start + 600)))
        self.assert_refused(r, 4, "pilot : fin de branche en cours (feat/bikes, depuis 09:05)")

    def test_caller_outside_the_list(self):
        third = self.labo.lab / "wt-helmets"
        A.git(self.labo.ws, "worktree", "add", "-q", "-b", "feat/helmets", str(third))
        self.held()
        self.labo.lister_worktrees([str(self.labo.wt_propre), str(self.labo.wt_sale)])
        r = self.labo.pilot("freeze", "--check", cwd=third)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "pilot : fin en cours : 2 worktree(s) gelé(s), main, dossier d'exécution et liste prête\n")

    def test_lock_that_cannot_be_judged(self):
        self.override("def freeze_scope(common, now=None):\n    raise RuntimeError('broken')")
        r = self.labo.pilot("freeze", "--check")
        self.assertEqual((r.returncode, r.stdout), (1, ""), r.stderr)

    def test_lock_of_the_project_that_stops(self):
        for name, signature in (("freeze_scope", "common, now=None"), ("freezes", "*args, **kwargs")):
            with self.subTest(name):
                self.held()
                self.override(f"def {name}({signature}):\n    raise SystemExit(0)")
                self.assert_refused(self.labo.pilot("freeze", "--check"), 1, f"{STOPPED} : {name}")

    def test_answer_of_the_lock_that_is_not_a_judgement(self):
        base = "'branch': 'feat/bikes', 'start': 1000, 'token': 't', 'worktrees': [], 'readable': True"
        answers = {"held None": "{%s, 'stale': False, 'held': None}", "no held": "{%s, 'stale': False}", "stale 0": "{%s, 'stale': 0, 'held': True}"}
        for label, answer in answers.items():
            with self.subTest(label):
                self.override("def freeze_scope(common, now=None):\n    return " + answer % base)
                self.assert_refused(self.labo.pilot("freeze", "--check"), 1, f"{ANSWER} : freeze_scope")
                self.assert_refused(self.labo.pilot("--language", "en", "freeze", "--check"), 1,
                                    "pilot: answer of the project module refused (pilot_project.py): freeze_scope")

    def test_answer_of_the_freeze_rule_that_is_not_a_judgement(self):
        self.held()
        self.override("def freezes(*args, **kwargs):\n    return False")
        for arguments in (("--check",), ("--wait", "1")):
            with self.subTest(arguments):
                r = self.labo.pilot("freeze", *arguments, env=self.labo.env(PILOT_POLL_SECONDS="0.05", PILOT_WAIT_UNIT_SECONDS="0.3"))
                self.assert_refused(r, 1, f"{ANSWER} : freezes")

    def test_time_of_the_lock_that_cannot_be_shown(self):
        self.held()
        for label, body in (("raises", "raise RuntimeError('no clock')"), ("stops", "raise SystemExit(0)"), ("None", "return None")):
            with self.subTest(label):
                self.override(f"def clock_text(start):\n    {body}")
                self.assert_refused(self.labo.pilot("freeze", "--check"), 4, "pilot : fin de branche en cours (feat/bikes, depuis heure inconnue)")

    def test_interruption_by_the_keyboard_is_not_caught(self):
        self.override("def freeze_scope(common, now=None):\n    raise KeyboardInterrupt")
        r = self.labo.pilot("freeze", "--check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("KeyboardInterrupt", r.stderr)

    def test_freeze_without_the_settings_of_the_paths(self):
        (self.labo.tools / "hooks" / "lab_paths.tsv").unlink()
        r = self.labo.pilot("freeze", "--check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "pilot : aucune fin de branche en cours\n")


class NoteCheck(WithLab):
    def assert_note_refused(self, result, code, line):
        self.assert_refused(result, code, line)
        self.assertEqual(self.labo.fichiers_notes(), [])

    def test_note_with_a_name(self):
        r = self.labo.pilot("note", A.BRANCHE_PROPRE, "see Zorglub first")
        self.assert_note_refused(r, 5, "pilot : note refusée (nom sensible, identifiant ou clé de ticket)")
        self.assertNotIn("Zorglub", r.stderr)

    def test_note_with_a_ticket_key_when_the_project_finds_no_name(self):
        self.override("def note_has_name(text):\n    return False")
        r = self.labo.pilot("note", A.BRANCHE_PROPRE, "fix ABCD-123 first")
        self.assert_note_refused(r, 5, "pilot : note refusée (nom sensible, identifiant ou clé de ticket)")

    def test_check_impossible(self):
        for body in ("raise RuntimeError('no list')", "raise SystemExit(2)", "raise SystemExit(0)"):
            with self.subTest(body):
                self.override(f"def note_has_name(text):\n    {body}")
                self.assert_note_refused(self.labo.pilot("note", A.BRANCHE_PROPRE, "waiting"), 6, "pilot : contrôle de la note impossible")

    def test_answer_that_is_neither_yes_nor_no(self):
        self.override("def note_has_name(text):\n    return None")
        self.assert_note_refused(self.labo.pilot("note", A.BRANCHE_PROPRE, "waiting"), 6, "pilot : contrôle de la note impossible")


if __name__ == "__main__":
    unittest.main()
