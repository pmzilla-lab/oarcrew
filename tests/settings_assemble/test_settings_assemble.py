"""Suite de tools/settings_assemble.py : l'assemblage des fragments du dépôt rend, octet pour octet, .claude/settings.json.

Le dépôt réel est lu en lecture seule ; les refus et le mode --write s'essaient sur des racines temporaires.
"""
import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
import settings_assemble as sa  # noqa: E402

BASE = {
    "permissions": {"deny": [], "allow": ["Bash(ls*)"]},
    "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo \"x\""}]}]},
}
IDENTICAL_4 = "settings_assemble : identique (4 règles deny)\n"
UNDER_4 = "settings_assemble : 3 deny rules, fewer than the minimum 4 (settings_assemble.minimum_rules)\n"


def lancer(*arguments) -> tuple[int, str]:
    sortie = io.StringIO()
    with contextlib.redirect_stdout(sortie):
        code = sa.principal(list(arguments))
    return code, sortie.getvalue()


def is_linked_worktree(root):
    """.git is a file naming an entry of a worktrees folder of a git directory, not a separate one or a submodule."""
    try:
        line = (root / ".git").read_text(encoding="utf-8").strip()
        gitdir = root / line.removeprefix("gitdir: ")
        return line.startswith("gitdir: ") and gitdir.parent.name == "worktrees" and (gitdir / "commondir").is_file()
    except (OSError, ValueError):
        return False


class RacineTemporaire(unittest.TestCase):
    def setUp(self):
        self._dossier = tempfile.TemporaryDirectory()
        self.addCleanup(self._dossier.cleanup)
        self.racine = Path(self._dossier.name)
        (self.racine / ".claude" / "deny").mkdir(parents=True)
        self.base(BASE)

    def base(self, contenu):
        (self.racine / ".claude" / "settings.base.json").write_text(json.dumps(contenu, indent=2) + "\n", encoding="utf-8")

    def ordre(self, *noms):
        (self.racine / ".claude" / "deny" / "ORDRE").write_text("".join(f"{n}\n" for n in noms), encoding="utf-8")

    def fragment(self, nom, *regles, brut=None):
        texte = brut if brut is not None else "".join(f"{r}\n" for r in regles)
        (self.racine / ".claude" / "deny" / nom).write_text(texte, encoding="utf-8")

    def deux_fragments(self):
        self.fragment("01-a.txt", "Read(./a/**)", "Bash(cat *a*)")
        self.fragment("02-b.txt", "Bash(rm *b*)", "Edit(./b)")
        self.ordre("01-a.txt", "02-b.txt")

    def git_file(self, folder, *, commondir=False):
        """A .git file naming `folder`, laid as Git lays it; only a linked worktree's folder holds commondir."""
        gitdir = self.racine / folder
        gitdir.mkdir(parents=True)
        (gitdir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        if commondir:
            (gitdir / "commondir").write_text("../..\n", encoding="utf-8")
        (self.racine / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")

    def instantane(self) -> dict:
        return {str(p.relative_to(self.racine)): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in sorted(self.racine.rglob("*")) if p.is_file()}

    def refus(self, attendu: str):
        code, sortie = lancer("--check", "--root", str(self.racine))
        self.assertEqual(code, 2, sortie)
        self.assertIn(attendu, sortie)
        self.assertFalse((self.racine / ".claude" / "settings.json").exists())
        return sortie


class DepotReel(unittest.TestCase):
    def setUp(self):
        if os.path.lexists(RACINE / ".claude"):
            return
        if is_linked_worktree(RACINE):
            self.skipTest("new working copy (linked git worktree): .claude/ is not installed here")
        self.fail(".claude/ is missing: only a new working copy (a linked git worktree) may skip these tests")

    def test_assemblage_identique_au_fichier_actuel_octet_pour_octet(self):
        texte, regles, _ = sa.assembler(RACINE)
        actuel = (RACINE / ".claude" / "settings.json").read_bytes()
        self.assertEqual(texte.encode("utf-8"), actuel)
        self.assertGreater(len(regles), 2000)

    def test_check_du_depot_rend_zero(self):
        code, sortie = lancer("--check", "--root", str(RACINE))
        self.assertEqual(code, 0, sortie)
        self.assertEqual(lancer("--root", str(RACINE))[0], 0)  # --check est le défaut

    def test_lancement_en_ligne_de_commande(self):
        resultat = subprocess.run([sys.executable, str(RACINE / "tools" / "settings_assemble.py"), "--check"],
                                  capture_output=True, text=True, cwd=RACINE)
        self.assertEqual(resultat.returncode, 0, resultat.stdout + resultat.stderr)

    def test_chaque_fragment_est_liste_non_vide_sans_doublon(self):
        noms = sa.lire_ordre(RACINE)
        self.assertEqual(len(noms), len(set(noms)))
        for nom in noms:
            self.assertTrue(sa.lire_fragment(RACINE, nom), nom)
        sur_disque = {p.name for p in (RACINE / ".claude" / "deny").iterdir()
                      if p.is_file() and not p.name.startswith(".") and p.name != "ORDRE"}
        self.assertEqual(sur_disque, set(noms))

    def test_les_fragments_gardent_l_ordre_des_reglages(self):
        reglages = json.loads((RACINE / ".claude" / "settings.json").read_text(encoding="utf-8"))
        a_la_suite = [r for nom in sa.lire_ordre(RACINE) for r in sa.lire_fragment(RACINE, nom)]
        self.assertEqual(a_la_suite, reglages["permissions"]["deny"])


class Assemblage(RacineTemporaire):
    def test_ordre_stable_et_json_standard(self):
        self.deux_fragments()
        premier, regles, origines = sa.assembler(self.racine)
        second, _, _ = sa.assembler(self.racine)
        self.assertEqual(premier, second)
        self.assertEqual(regles, ["Read(./a/**)", "Bash(cat *a*)", "Bash(rm *b*)", "Edit(./b)"])
        self.assertEqual(origines[2], ("02-b.txt", 1))
        self.assertTrue(premier.endswith("}\n"))
        self.assertIn('\n  "permissions": {\n    "deny": [\n      "Read(./a/**)"', premier)
        self.assertEqual(json.loads(premier)["permissions"]["allow"], ["Bash(ls*)"])

    def test_l_ordre_du_fichier_ordre_commande_l_assemblage(self):
        self.deux_fragments()
        self.ordre("02-b.txt", "01-a.txt")
        _, regles, _ = sa.assembler(self.racine)
        self.assertEqual(regles[:2], ["Bash(rm *b*)", "Edit(./b)"])

    def test_les_guillemets_sont_echappes_comme_dans_le_json_du_depot(self):
        self.fragment("01-a.txt", 'Bash(cp *.git"*)', "Bash(cp *.git'*)")
        self.ordre("01-a.txt")
        texte, _, _ = sa.assembler(self.racine)
        self.assertIn('"Bash(cp *.git\\"*)"', texte)

    def test_write_ecrit_puis_check_rend_zero(self):
        self.deux_fragments()
        code, _ = lancer("--write", "--root", str(self.racine))
        self.assertEqual(code, 0)
        self.assertEqual(lancer("--check", "--root", str(self.racine))[0], 0)
        self.assertEqual((self.racine / ".claude" / "settings.json").read_text(encoding="utf-8"),
                         sa.assembler(self.racine)[0])


class ModeWrite(RacineTemporaire):
    def reglages(self) -> Path:
        return self.racine / ".claude" / "settings.json"

    def temporaires(self) -> list[str]:
        return sorted(p.name for p in (self.racine / ".claude").iterdir() if p.name not in ("settings.json", "settings.base.json", "deny"))

    def test_ecriture_atomique_echec_du_temporaire_laisse_le_fichier_intact(self):
        self.deux_fragments()
        self.reglages().write_text(json.dumps({"permissions": {"deny": ["Read(./x)"]}}) + "\n", encoding="utf-8")
        avant = self.reglages().read_bytes()
        with mock.patch.object(sa.os, "fsync", side_effect=OSError("disque plein")):
            code, sortie = lancer("--write", "--root", str(self.racine), "--allow-fewer")
        self.assertEqual(code, 2, sortie)
        self.assertEqual(self.reglages().read_bytes(), avant)
        self.assertEqual(self.temporaires(), [])

    def test_ecriture_atomique_echec_du_remplacement(self):
        self.deux_fragments()
        lancer("--write", "--root", str(self.racine))
        avant = self.reglages().read_bytes()
        self.fragment("02-b.txt", "Bash(rm *b*)", "Edit(./b)", "Edit(./c)")
        with mock.patch.object(sa.os, "replace", side_effect=OSError("refus")):
            code, _ = lancer("--write", "--root", str(self.racine))
        self.assertEqual(code, 2)
        self.assertEqual(self.reglages().read_bytes(), avant)
        self.assertEqual(self.temporaires(), [])

    def test_ecriture_garde_le_mode_du_fichier_existant(self):
        self.deux_fragments()
        self.reglages().write_text("{}\n", encoding="utf-8")
        os.chmod(self.reglages(), 0o640)
        code, _ = lancer("--write", "--root", str(self.racine), "--allow-fewer")
        self.assertEqual(code, 0)
        self.assertEqual(stat.S_IMODE(self.reglages().stat().st_mode), 0o640)
        self.assertEqual(self.temporaires(), [])

    def test_ecriture_sans_fichier_existant(self):
        self.deux_fragments()
        self.assertEqual(lancer("--write", "--root", str(self.racine))[0], 0)
        self.assertEqual(self.temporaires(), [])

    def test_baisse_du_nombre_de_regles_refusee_sans_option(self):
        self.deux_fragments()
        lancer("--write", "--root", str(self.racine))
        self.fragment("02-b.txt", "Bash(rm *b*)")
        avant = self.reglages().read_bytes()
        code, sortie = lancer("--write", "--root", str(self.racine))
        self.assertEqual(code, 2, sortie)
        self.assertIn("--allow-fewer", sortie)
        self.assertEqual(self.reglages().read_bytes(), avant)
        self.assertNotIn("Edit(./b)", sortie)

    def test_baisse_acceptee_avec_l_option(self):
        self.deux_fragments()
        lancer("--write", "--root", str(self.racine))
        self.fragment("02-b.txt", "Bash(rm *b*)")
        code, _ = lancer("--write", "--allow-fewer", "--root", str(self.racine))
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(self.reglages().read_text(encoding="utf-8"))["permissions"]["deny"]), 3)

    def test_nombre_de_regles_apres_write_egal_a_l_assemblage(self):
        self.deux_fragments()
        lancer("--write", "--root", str(self.racine))
        self.fragment("02-b.txt", "Bash(rm *b*)", "Edit(./b)", "Edit(./c)")
        code, _ = lancer("--write", "--root", str(self.racine))
        self.assertEqual(code, 0)
        ecrites = json.loads(self.reglages().read_text(encoding="utf-8"))["permissions"]["deny"]
        self.assertEqual(len(ecrites), len(sa.assembler(self.racine)[1]))

    def test_write_affiche_le_diff_court_avant_d_ecrire_sans_texte_de_regle(self):
        self.deux_fragments()
        lancer("--write", "--root", str(self.racine))
        self.fragment("02-b.txt", "Bash(rm *b*)", "Edit(./b)", "Edit(./secret-ajoutee)")
        code, sortie = lancer("--write", "--root", str(self.racine))
        self.assertEqual(code, 0)
        self.assertIn("positions", sortie)
        self.assertIn("02-b.txt", sortie)
        self.assertNotIn("secret-ajoutee", sortie)
        self.assertLess(sortie.index("positions"), sortie.index("written ("))


class ModeCheck(RacineTemporaire):
    def test_check_n_ecrit_rien_identique_ou_different(self):
        self.deux_fragments()
        avant = self.instantane()
        code, _ = lancer("--check", "--root", str(self.racine))
        self.assertEqual(code, 1)  # settings.json absent
        self.assertEqual(self.instantane(), avant)
        lancer("--write", "--root", str(self.racine))
        avant = self.instantane()
        self.assertEqual(lancer("--check", "--root", str(self.racine))[0], 0)
        self.assertEqual(self.instantane(), avant)
        self.fragment("02-b.txt", "Bash(rm *b*)", "Edit(./c)", "Edit(./d)")
        avant = self.instantane()
        self.assertEqual(lancer("--check", "--root", str(self.racine))[0], 1)
        self.assertEqual(self.instantane(), avant)

    def test_check_refuse_sans_rien_ecrire(self):
        self.deux_fragments()
        self.fragment("02-b.txt", "Write(./b)")
        avant = self.instantane()
        self.assertEqual(lancer("--check", "--root", str(self.racine))[0], 2)
        self.assertEqual(self.instantane(), avant)

    def program(self, *arguments, tool=RACINE / "tools" / "settings_assemble.py"):
        """The tool run as a program, in a process of its own: its code and everything it printed."""
        done = subprocess.run([sys.executable, "-I", "-B", str(tool), *arguments, "--root", str(self.racine)],
                              capture_output=True, text=True, encoding="utf-8", cwd=self.racine)
        return done.returncode, done.stdout + done.stderr

    def assembled(self):
        """Two fragments of 4 rules in all, and the settings assembled from them."""
        self.deux_fragments()
        self.assertEqual(lancer("--write", "--root", str(self.racine))[0], 0)

    def remove_one_rule_from_settings(self):
        path = self.racine / ".claude" / "settings.json"
        settings = json.loads(path.read_text(encoding="utf-8"))
        settings["permissions"]["deny"].pop()
        path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")

    def workshop(self, text):
        (self.racine / "workshop.json").write_text(text, encoding="utf-8")

    def minimum(self, value):
        self.workshop(json.dumps({"settings_assemble": {"minimum_rules": value}}))

    def test_the_program_returns_the_code_of_its_check_on_identical_settings(self):
        self.assembled()
        self.assertEqual(self.program("--check"), (0, IDENTICAL_4))

    def test_the_program_returns_1_on_different_settings_and_changes_no_file(self):
        self.assembled()
        self.remove_one_rule_from_settings()
        before = self.instantane()
        code, output = self.program("--check")
        self.assertEqual(code, 1, output)
        self.assertEqual(self.instantane(), before)

    def test_no_flag_is_check_on_identical_then_different_settings(self):
        self.assembled()
        for name, expected in (("identical", 0), ("different", 1)):
            with self.subTest(settings=name):
                if name == "different":
                    self.remove_one_rule_from_settings()
                before = self.instantane()
                checked = self.program("--check")
                self.assertEqual(checked[0], expected, checked[1])
                self.assertEqual(self.program(), checked)
                self.assertEqual(self.instantane(), before)

    def test_exactly_the_minimum_is_green(self):
        self.assembled()
        self.minimum(4)
        self.assertEqual(self.program("--check"), (0, IDENTICAL_4))

    def test_one_rule_under_the_minimum_is_red(self):
        self.assembled()
        self.fragment("02-b.txt", "Bash(rm *b*)")
        self.assertEqual(lancer("--write", "--allow-fewer", "--root", str(self.racine))[0], 0)
        self.minimum(4)
        before = self.instantane()
        self.assertEqual(self.program("--check"), (1, "settings_assemble : identique (3 règles deny)\n" + UNDER_4))
        self.assertEqual(self.instantane(), before)

    def test_different_and_under_the_minimum_shows_both(self):
        self.assembled()
        self.fragment("02-b.txt", "Bash(rm *b*)")
        self.minimum(4)
        code, output = self.program("--check")
        self.assertEqual(code, 1, output)
        self.assertIn("settings positions", output)
        self.assertIn(UNDER_4, output)
        for rule in ("Read(./a/**)", "Bash(cat *a*)", "Bash(rm *b*)", "Edit(./b)"):
            self.assertNotIn(rule, output)

    def test_no_minimum_set_leaves_the_check_as_before(self):
        self.assembled()
        for name, text in (("no file", None), ("empty object", "{}"), ("no key", '{"settings_assemble": {"guard_marks": ["08"]}}')):
            with self.subTest(workshop=name):
                if text is not None:
                    self.workshop(text)
                self.assertEqual(self.program("--check"), (0, IDENTICAL_4))

    def test_a_badly_written_minimum_is_refused_and_nothing_is_written(self):
        self.assembled()
        values = {name: json.dumps({"settings_assemble": {"minimum_rules": value}})
                  for name, value in (("zero", 0), ("negative", -1), ("text", "4"), ("true", True), ("decimal", 4.5))}
        for name, text in {**values, "not JSON": "{not json"}.items():
            with self.subTest(minimum=name):
                self.workshop(text)
                before = self.instantane()
                code, output = self.program("--check")
                self.assertEqual(code, 2, output)
                self.assertTrue(output.startswith("settings_assemble : refused: "), output)
                self.assertNotIn("Read(./a/**)", output)
                self.assertEqual(self.instantane(), before)

    def test_write_does_not_read_the_minimum(self):
        self.deux_fragments()
        self.minimum("4")
        self.assertEqual(lancer("--write", "--root", str(self.racine))[0], 0)

    def lay_tools(self, *names):
        (self.racine / "tools").mkdir()
        for name in names:
            shutil.copyfile(RACINE / "tools" / name, self.racine / "tools" / name)

    def test_a_missing_settings_reader_is_refused(self):
        self.assembled()
        self.minimum(4)
        self.lay_tools("settings_assemble.py")
        self.assertEqual(self.program("--check", tool=self.racine / "tools" / "settings_assemble.py"),
                         (2, "settings_assemble : refused: tools/workshop_settings.py is missing\n"))

    def full_pass(self):
        """The test of the full pass, laid with the tools in the temporary tree and run there."""
        self.lay_tools("settings_assemble.py", "workshop_settings.py")
        suite = self.racine / "tests" / "settings_assemble"
        suite.mkdir(parents=True)
        shutil.copyfile(Path(__file__).with_name("test_installed_settings.py"), suite / "test_installed_settings.py")
        done = subprocess.run([sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "tests/settings_assemble",
                               "-p", "test_installed_settings.py", "-v"],
                              capture_output=True, text=True, encoding="utf-8", cwd=self.racine)
        self.assertIn("Ran 1 test", done.stderr)
        return done.returncode, done.stdout + done.stderr

    def test_full_pass_green_installation_runs_and_passes(self):
        self.assembled()
        self.minimum(4)
        code, output = self.full_pass()
        self.assertEqual(code, 0, output)
        self.assertNotIn("skipped", output)

    def test_full_pass_without_claude_folder_is_skipped_in_a_linked_worktree(self):
        shutil.rmtree(self.racine / ".claude")
        self.git_file("main.git/worktrees/copy", commondir=True)
        code, output = self.full_pass()
        self.assertEqual(code, 0, output)
        self.assertIn("skipped 'new working copy (linked git worktree): .claude/ is not installed here'", output)

    def assert_full_pass_fails_without_claude_folder(self):
        code, output = self.full_pass()
        self.assertEqual(code, 1, output)
        self.assertIn("AssertionError: .claude/ is missing: only a new working copy (a linked git worktree) "
                      "may skip this test", output)
        self.assertNotIn("skipped", output)

    def test_full_pass_without_claude_folder_fails_in_the_main_clone(self):
        shutil.rmtree(self.racine / ".claude")
        (self.racine / ".git").mkdir()
        self.assert_full_pass_fails_without_claude_folder()

    def test_full_pass_without_claude_folder_fails_in_a_clone_with_a_separate_git_dir(self):
        shutil.rmtree(self.racine / ".claude")
        self.git_file("separate.git")
        self.assert_full_pass_fails_without_claude_folder()

    def test_full_pass_without_claude_folder_fails_in_a_submodule(self):
        shutil.rmtree(self.racine / ".claude")
        self.git_file("main.git/modules/worktrees/sub")
        self.assert_full_pass_fails_without_claude_folder()

    def test_full_pass_without_claude_folder_fails_in_a_tree_without_git(self):
        shutil.rmtree(self.racine / ".claude")
        self.assert_full_pass_fails_without_claude_folder()

    def test_full_pass_fails_when_the_fragments_were_removed(self):
        self.assembled()
        self.minimum(4)
        shutil.rmtree(self.racine / ".claude" / "deny")
        code, output = self.full_pass()
        self.assertEqual(code, 1, output)
        self.assertIn("settings_assemble : refused: unreadable ordered list", output)

    def test_full_pass_fails_without_a_minimum(self):
        self.assembled()
        code, output = self.full_pass()
        self.assertEqual(code, 1, output)
        self.assertIn("settings_assemble.minimum_rules", output)

    def test_diff_court_en_positions_sans_texte_de_regle(self):
        self.deux_fragments()
        lancer("--write", "--root", str(self.racine))
        self.fragment("02-b.txt", "Bash(rm *secret-nouveau*)", "Edit(./b)", "Edit(./ajoutee)")
        code, sortie = lancer("--check", "--root", str(self.racine))
        self.assertEqual(code, 1)
        self.assertIn("differs from the assembly", sortie)
        self.assertIn("positions", sortie)
        self.assertIn("02-b.txt", sortie)
        for regle in ("secret-nouveau", "ajoutee", "Read(./a/**)", "Bash(cat"):
            self.assertNotIn(regle, sortie)

    def test_diff_reste_du_fichier(self):
        self.deux_fragments()
        lancer("--write", "--root", str(self.racine))
        self.base({**BASE, "permissions": {"deny": [], "allow": ["Bash(ls*)", "Bash(pwd)"]}})
        code, sortie = lancer("--check", "--root", str(self.racine))
        self.assertEqual(code, 1)
        self.assertIn("rest of the file", sortie)

    def test_diff_court_est_borne(self):
        self.deux_fragments()
        lancer("--write", "--root", str(self.racine))
        reglages = json.loads((self.racine / ".claude" / "settings.json").read_text(encoding="utf-8"))
        reglages["permissions"]["deny"] = [f"Bash(x{i})" for i in range(60)]
        (self.racine / ".claude" / "settings.json").write_text(json.dumps(reglages, indent=2) + "\n", encoding="utf-8")
        _, sortie = lancer("--check", "--root", str(self.racine))
        self.assertLessEqual(len(sortie.splitlines()), sa.MAX_LIGNES_DIFF + 4)


class Refus(RacineTemporaire):
    def test_fragment_en_double_dans_ordre(self):
        self.deux_fragments()
        self.ordre("01-a.txt", "02-b.txt", "01-a.txt")
        self.refus("duplicate fragment in ORDRE")

    def test_regle_en_double_dans_un_fragment(self):
        self.fragment("01-a.txt", "Read(./a)", "Bash(ls *)", "Read(./a)")
        self.ordre("01-a.txt")
        sortie = self.refus("duplicate rule: 01-a.txt line 3, already in 01-a.txt line 1")
        self.assertNotIn("Read(./a)", sortie)

    def test_regle_en_double_entre_deux_fragments(self):
        self.fragment("01-a.txt", "Read(./a)")
        self.fragment("02-b.txt", "Bash(ls *)", "Read(./a)")
        self.ordre("01-a.txt", "02-b.txt")
        self.refus("duplicate rule: 02-b.txt line 2, already in 01-a.txt line 1")

    def test_regle_write_et_notebook_edit(self):
        for regle in ("Write(./x)", "NotebookEdit(./x)"):
            with self.subTest(regle=regle):
                self.fragment("01-a.txt", "Read(./a)", regle)
                self.ordre("01-a.txt")
                self.refus("01-a.txt, line 2: Write or NotebookEdit rule")

    def test_fragment_vide(self):
        self.fragment("01-a.txt", brut="")
        self.ordre("01-a.txt")
        self.refus("empty fragment: 01-a.txt")

    def test_fragment_qui_ne_contient_qu_un_saut_de_ligne(self):
        self.fragment("01-a.txt", brut="\n")
        self.ordre("01-a.txt")
        self.refus("01-a.txt, line 1: empty line")

    def test_ligne_vide_au_milieu(self):
        self.fragment("01-a.txt", brut="Read(./a)\n\nRead(./b)\n")
        self.ordre("01-a.txt")
        self.refus("01-a.txt, line 2: empty line")

    def test_regle_mal_formee(self):
        self.fragment("01-a.txt", "pas une regle")
        self.ordre("01-a.txt")
        self.refus("malformed rule")

    def test_fragment_inconnu_de_la_liste_ordonnee(self):
        self.deux_fragments()
        self.fragment("03-orphelin.txt", "Read(./z)")
        self.refus("fragment unknown to the ordered list: 03-orphelin.txt")

    def test_fragment_liste_et_absent(self):
        self.deux_fragments()
        self.ordre("01-a.txt", "02-b.txt", "03-absent.txt")
        self.refus("listed fragment is missing: 03-absent.txt")

    def test_liste_ordonnee_vide_ou_absente(self):
        self.deux_fragments()
        self.ordre()
        self.refus("empty ordered list")
        (self.racine / ".claude" / "deny" / "ORDRE").unlink()
        self.refus("unreadable ordered list")

    def test_deny_non_vide_dans_la_base(self):
        self.deux_fragments()
        self.base({"permissions": {"deny": ["Read(./x)"]}})
        self.refus("permissions.deny must exist and be empty")

    def test_base_invalide(self):
        self.deux_fragments()
        (self.racine / ".claude" / "settings.base.json").write_text("{pas du json", encoding="utf-8")
        self.refus("unreadable base or invalid JSON")

    def test_write_refuse_n_ecrit_pas(self):
        self.fragment("01-a.txt", "Read(./a)", "Read(./a)")
        self.ordre("01-a.txt")
        (self.racine / ".claude" / "settings.json").write_text("ancien\n", encoding="utf-8")
        code, _ = lancer("--write", "--root", str(self.racine))
        self.assertEqual(code, 2)
        self.assertEqual((self.racine / ".claude" / "settings.json").read_text(encoding="utf-8"), "ancien\n")

    def test_fragment_non_utf8(self):
        (self.racine / ".claude" / "deny" / "01-a.txt").write_bytes(b"Read(./caf\xe9)\n")
        self.ordre("01-a.txt")
        self.refus("unreadable fragment: 01-a.txt")

    def test_ordre_non_utf8(self):
        self.fragment("01-a.txt", "Read(./a)")
        (self.racine / ".claude" / "deny" / "ORDRE").write_bytes(b"01-a.txt\n\xff\xfe\n")
        self.refus("unreadable ordered list")

    def test_ordre_nom_invalide_sans_recopier_la_ligne(self):
        self.fragment("01-a.txt", "Read(./a)")
        for nom in ("../x.txt", "01-A.txt", "a.txt", "01-a.json", "01-a/b.txt", "01-a.txt.bak"):
            with self.subTest(nom=nom):
                self.ordre("01-a.txt", nom)
                sortie = self.refus("ORDRE, line 2")
                self.assertNotIn(nom, sortie)

    def test_ordre_avec_espaces(self):
        self.fragment("01-a.txt", "Read(./a)")
        for contenu in (" 01-a.txt\n", "01-a.txt \n", "01-a.txt\n\n02-b.txt\n"):
            with self.subTest(contenu=contenu):
                (self.racine / ".claude" / "deny" / "ORDRE").write_text(contenu, encoding="utf-8")
                self.refus("ORDRE, line")

    def test_regle_avec_espaces_autour(self):
        for brut in (" Read(./a)\n", "Read(./a) \n", "\tRead(./a)\n"):
            with self.subTest(brut=brut):
                self.fragment("01-a.txt", brut=brut)
                self.ordre("01-a.txt")
                sortie = self.refus("01-a.txt, line 1: empty line or line with surrounding spaces")
                self.assertNotIn("Read(./a)", sortie)

    def test_fins_de_ligne_crlf_refusees(self):
        self.fragment("01-a.txt", brut="Read(./a)\r\nRead(./b)\r\n")
        self.ordre("01-a.txt")
        self.refus("01-a.txt, line 1")
        self.fragment("01-a.txt", "Read(./a)")
        (self.racine / ".claude" / "deny" / "ORDRE").write_bytes(b"01-a.txt\r\n")
        self.refus("ORDRE, line 1")

    def test_formes_admises(self):
        regles = ["WebFetch", "mcp__serveur__outil", "mcp__serveur__outil(*)", "Bash(rm *)", "Read(./a/**)"]
        self.fragment("01-a.txt", *regles)
        self.ordre("01-a.txt")
        self.assertEqual(sa.assembler(self.racine)[1], regles)

    def test_formes_refusees(self):
        for regle in ("Write", "NotebookEdit", "Write(./x)", "mcp__serveur", "Bash()", "Bash(", "(x)", "pas une regle",
                      "Web Fetch", "mcp__a__b c", "Bash(x) y"):
            with self.subTest(regle=regle):
                self.fragment("01-a.txt", regle)
                self.ordre("01-a.txt")
                self.refus("01-a.txt, line 1")

    def test_fichiers_caches_ignores_dans_le_dossier(self):
        self.deux_fragments()
        (self.racine / ".claude" / "deny" / ".DS_Store").write_bytes(b"\x00\x01binaire")
        (self.racine / ".claude" / "deny" / ".cache").write_text("x", encoding="utf-8")
        (self.racine / ".claude" / "deny" / "sous-dossier").mkdir()
        self.assertEqual(len(sa.assembler(self.racine)[1]), 4)

    def test_usage_check_et_write_ensemble(self):
        sortie = io.StringIO()
        with contextlib.redirect_stderr(sortie):
            self.assertEqual(lancer("--check", "--write")[0], 2)


class RealRepositoryTestsNeedClaudeFolder(RacineTemporaire):
    """The DepotReel tests, laid with the tools in a temporary tree and run there."""

    def depot_reel(self):
        for folder, source, name in (("tools", RACINE / "tools", "settings_assemble.py"),
                                     ("tools", RACINE / "tools", "workshop_settings.py"),
                                     ("tests/settings_assemble", Path(__file__).parent, Path(__file__).name)):
            (self.racine / folder).mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, self.racine / folder / name)
        done = subprocess.run([sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "tests/settings_assemble",
                               "-p", Path(__file__).name, "-k", "DepotReel", "-v"],
                              capture_output=True, text=True, encoding="utf-8", cwd=self.racine)
        self.assertIn("Ran 5 tests", done.stderr)
        return done.returncode, done.stdout + done.stderr

    def without_claude_folder(self):
        shutil.rmtree(self.racine / ".claude")
        return self.depot_reel()

    def assert_all_five_fail(self):
        code, output = self.without_claude_folder()
        self.assertEqual(code, 1, output)
        self.assertIn("FAILED (failures=5)", output)
        self.assertEqual(output.count("AssertionError: .claude/ is missing: only a new working copy (a linked git worktree) "
                                      "may skip these tests"), 5, output)
        self.assertNotIn("skipped", output)

    def test_in_a_linked_worktree_without_claude_folder_they_are_skipped_and_say_why(self):
        self.git_file("main.git/worktrees/copy", commondir=True)
        code, output = self.without_claude_folder()
        self.assertEqual(code, 0, output)
        self.assertEqual(output.count("skipped 'new working copy (linked git worktree): .claude/ is not installed here'"),
                         5, output)

    def test_in_the_main_clone_without_claude_folder_they_fail(self):
        (self.racine / ".git").mkdir()
        self.assert_all_five_fail()

    def test_in_a_clone_with_a_separate_git_dir_without_claude_folder_they_fail(self):
        self.git_file("separate.git")
        self.assert_all_five_fail()

    def test_in_a_submodule_without_claude_folder_they_fail(self):
        self.git_file("main.git/modules/worktrees/sub")
        self.assert_all_five_fail()

    def test_in_a_tree_without_git_and_without_claude_folder_they_fail(self):
        self.assert_all_five_fail()

    def test_with_a_complete_claude_folder_all_of_them_are_played(self):
        self.fragment("01-a.txt", *(f"Bash(x{i})" for i in range(2001)))
        self.ordre("01-a.txt")
        self.assertEqual(lancer("--write", "--root", str(self.racine))[0], 0)
        code, output = self.depot_reel()
        self.assertEqual(code, 0, output)
        self.assertNotIn("skipped", output)

    def test_with_settings_but_no_ordered_list_they_stay_red(self):
        (self.racine / ".claude" / "settings.json").write_text(json.dumps(BASE, indent=2) + "\n", encoding="utf-8")
        code, output = self.depot_reel()
        self.assertEqual(code, 1, output)
        self.assertIn("unreadable ordered list", output)
        self.assertNotIn("skipped", output)

    def test_with_an_empty_claude_folder_they_stay_red(self):
        shutil.rmtree(self.racine / ".claude")
        (self.racine / ".claude").mkdir()
        code, output = self.depot_reel()
        self.assertEqual(code, 1, output)
        self.assertNotIn("skipped", output)


if __name__ == "__main__":
    unittest.main()
