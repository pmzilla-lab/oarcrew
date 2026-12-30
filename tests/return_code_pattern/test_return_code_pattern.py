"""
Tests de tools/return_code_pattern.py : garde-fou contre le motif `$?` des tests shell.

Motif fautif : `[ condition ]; SORTIE="..."; <fonction> "description" $?`.
Le `$?` transmis à la fonction de test est celui de l'affectation, pas celui du test.
Le nom de cette fonction est un argument obligatoire ; ceux utilisés ici sont fictifs.
Les textes fautifs sont fabriqués dans les tests ; aucun fichier réel n'est modifié.

    python3 -m unittest discover -s tests/return_code_pattern -v
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
import return_code_pattern as mcr  # noqa: E402

FONCTION = "controle"


class TestOccurrencesFautives(unittest.TestCase):
    """Cas fautifs : chacun doit être signalé avec son numéro de ligne."""

    def test_test_crochets_puis_affectation_puis_controle(self):
        """`[ condition ]; SORTIE="..."; controle "description" $?`."""
        ligne = '[ -f "$FICHIER" ]; SORTIE="$(cat "$FICHIER")"; controle "le fichier existe" $?'
        self.assertEqual(mcr.occurrences(ligne + "\n", FONCTION), [(1, ligne)])

    def test_commande_niee_puis_affectation_puis_controle(self):
        """`! commande; SORTIE=...; controle ... $?`."""
        ligne = '! grep -q interdit "$FICHIER"; SORTIE="$(cat "$FICHIER")"; controle "rien d interdit" $?'
        self.assertEqual(mcr.occurrences(ligne + "\n", FONCTION), [(1, ligne)])

    def test_numero_de_ligne_compte_depuis_un(self):
        """Interface : numéro de ligne à partir de 1, parmi des lignes sans motif."""
        fautive = '[ -d "$DOSSIER" ]; SORTIE="ok"; controle "le dossier existe" $?'
        texte = "#!/bin/bash\nset -u\n\n" + fautive + "\necho fin\n"
        self.assertEqual(mcr.occurrences(texte, FONCTION), [(4, fautive)])

    def test_plusieurs_occurrences_dans_l_ordre(self):
        """Plusieurs dans un même fichier : toutes doivent sortir, dans l'ordre des lignes."""
        a = '[ -f a ]; SORTIE="x"; controle "a" $?'
        b = '! test -f b; SORTIE="y"; controle "b" $?'
        texte = a + "\nsafe=1\n" + b + "\n"
        self.assertEqual(mcr.occurrences(texte, FONCTION), [(1, a), (3, b)])

    def test_ligne_rendue_telle_quelle_avec_indentation(self):
        """Interface : la ligne est rendue « telle quelle », indentation comprise."""
        ligne = '    [ -x "$OUTIL" ]; SORTIE="1"; controle "outil executable" $?'
        self.assertEqual(mcr.occurrences("f() {\n" + ligne + "\n}\n", FONCTION), [(2, ligne)])

    def test_texte_sans_retour_final(self):
        """Interface : un texte sans saut de ligne final est lu de la même façon."""
        ligne = '[ -f a ]; SORTIE="x"; controle "a" $?'
        self.assertEqual(mcr.occurrences(ligne, FONCTION), [(1, ligne)])


class TestFormesSures(unittest.TestCase):
    """Formes sûres : aucune occurrence attendue."""

    def test_code_garde_juste_apres_le_test(self):
        """`[ condition ]; rc=$?; SORTIE="..."; controle "..." $rc`."""
        texte = '[ -f "$F" ]; rc=$?; SORTIE="$(cat "$F")"; controle "le fichier existe" $rc\n'
        self.assertEqual(mcr.occurrences(texte, FONCTION), [])

    def test_code_garde_apres_commande_niee(self):
        """La forme sûre vaut aussi pour `! commande`."""
        texte = '! grep -q interdit "$F"; rc=$?; SORTIE="x"; controle "rien d interdit" $rc\n'
        self.assertEqual(mcr.occurrences(texte, FONCTION), [])

    def test_affectation_faite_avant_le_test(self):
        """« affecter SORTIE avant le test »."""
        texte = 'SORTIE="$(cat "$F")"; [ -f "$F" ]; controle "le fichier existe" $?\n'
        self.assertEqual(mcr.occurrences(texte, FONCTION), [])

    def test_affectation_avant_le_test_sur_deux_lignes(self):
        """Même forme sûre, l'affectation étant sur sa propre ligne."""
        texte = 'SORTIE="$(cat "$F")"\n[ -f "$F" ]; controle "le fichier existe" $?\n'
        self.assertEqual(mcr.occurrences(texte, FONCTION), [])

    def test_controle_directement_apres_le_test(self):
        """Le `$?` fautif est « celui de l'affectation » ; sans affectation, c'est celui du test."""
        texte = '[ -f "$F" ]; controle "le fichier existe" $?\n'
        self.assertEqual(mcr.occurrences(texte, FONCTION), [])

    def test_texte_vide_et_sans_motif(self):
        """Un script sans le motif n'a aucune occurrence."""
        self.assertEqual(mcr.occurrences("", FONCTION), [])
        self.assertEqual(mcr.occurrences("#!/bin/bash\necho bonjour\n", FONCTION), [])

    def test_forme_sure_ne_masque_pas_la_fautive_voisine(self):
        """Chaque occurrence compte ; une forme sûre voisine ne doit pas absorber la fautive."""
        sure = '[ -f a ]; rc=$?; SORTIE="x"; controle "a" $rc'
        fautive = '[ -f b ]; SORTIE="y"; controle "b" $?'
        self.assertEqual(mcr.occurrences(sure + "\n" + fautive + "\n", FONCTION), [(2, fautive)])


class TestNomDeLaFonction(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.racine = Path(self._tmp.name)

    def test_un_autre_nom_est_seul_signale(self):
        """Seule la fonction nommée par l'appelant compte, dans un texte comme dans un arbre."""
        controle = '[ -f a ]; SORTIE="x"; controle "a" $?'
        affirme = '[ -f b ]; SORTIE="y"; affirme "b" $?'
        texte = controle + "\n" + affirme + "\n"
        self.assertEqual(mcr.occurrences(texte, "affirme"), [(2, affirme)])
        chemin = self.racine / "tests" / "alpha" / "test_alpha.sh"
        chemin.parent.mkdir(parents=True)
        chemin.write_text(texte, encoding="utf-8")
        self.assertEqual(mcr.fichiers_fautifs(self.racine, "affirme"), ["tests/alpha/test_alpha.sh:2"])

    def test_sans_nom_erreur(self):
        """Aucun nom par défaut : l'appel sans nom lève TypeError."""
        with self.assertRaises(TypeError):
            mcr.occurrences("")
        with self.assertRaises(TypeError):
            mcr.fichiers_fautifs(self.racine)


class TestFichiersFautifsRacineFactice(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.racine = Path(self._tmp.name)

    def _ecrire(self, relatif, contenu):
        chemin = self.racine / relatif
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(contenu, encoding="utf-8")

    def test_chemin_relatif_et_numero_de_ligne(self):
        """Interface : `<chemin relatif>:<ligne>` pour chaque occurrence."""
        self._ecrire("tests/alpha/test_alpha.sh", '#!/bin/bash\n[ -f a ]; SORTIE="x"; controle "a" $?\n')
        self.assertEqual(mcr.fichiers_fautifs(self.racine, FONCTION), ["tests/alpha/test_alpha.sh:2"])

    def test_fichier_sain_non_signale(self):
        """Les fichiers qui gardent le code ne sont pas fautifs."""
        self._ecrire("tests/beta/test_beta.sh", '[ -f a ]; rc=$?; SORTIE="x"; controle "a" $rc\n')
        self.assertEqual(mcr.fichiers_fautifs(self.racine, FONCTION), [])

    def test_resultat_trie_et_une_entree_par_occurrence(self):
        """Interface : liste triée ; une entrée par occurrence, plusieurs par fichier possibles."""
        fautive = '[ -f a ]; SORTIE="x"; controle "a" $?\n'
        self._ecrire("tests/zeta/test_zeta.sh", fautive)
        self._ecrire("tests/alpha/test_alpha.sh", "echo debut\n" + fautive + fautive)
        self.assertEqual(
            mcr.fichiers_fautifs(self.racine, FONCTION),
            ["tests/alpha/test_alpha.sh:2", "tests/alpha/test_alpha.sh:3", "tests/zeta/test_zeta.sh:1"],
        )

    def test_seuls_les_sh_sous_tests_sont_lus(self):
        """Interface : « les `*.sh` sous `racine/tests/` » ; ni les autres extensions ni les autres dossiers."""
        fautive = '[ -f a ]; SORTIE="x"; controle "a" $?\n'
        self._ecrire("tests/gamma/notes.txt", fautive)
        self._ecrire("tests/gamma/test_gamma.py", fautive)
        self._ecrire("tools/outil.sh", fautive)
        self._ecrire("tests/gamma/test_gamma.sh", "echo propre\n")
        self.assertEqual(mcr.fichiers_fautifs(self.racine, FONCTION), [])

    def test_sous_dossiers_profonds_parcourus(self):
        """Interface : `*.sh` « sous » tests/, à toute profondeur."""
        self._ecrire("tests/a/b/c/test_profond.sh", '[ -f a ]; SORTIE="x"; controle "a" $?\n')
        self.assertEqual(mcr.fichiers_fautifs(self.racine, FONCTION), ["tests/a/b/c/test_profond.sh:1"])


class TestRacineOuTestsAbsents(unittest.TestCase):
    """Une racine fausse ne doit pas se lire comme un projet sain : erreur, pas liste vide."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.racine = Path(self._tmp.name)

    def test_racine_inexistante_erreur(self):
        with self.assertRaises(OSError):
            mcr.fichiers_fautifs(self.racine / "absente", FONCTION)

    def test_dossier_tests_absent_erreur(self):
        with self.assertRaises(OSError):
            mcr.fichiers_fautifs(self.racine, FONCTION)

    def test_tests_est_un_fichier_erreur(self):
        (self.racine / "tests").write_text("x", encoding="utf-8")
        with self.assertRaises(OSError):
            mcr.fichiers_fautifs(self.racine, FONCTION)


class TestMotifSurPlusieursLignes(unittest.TestCase):
    """Le code transmis reste celui de l'affectation quand le contrôle est à la ligne suivante."""

    def test_controle_a_la_ligne_suivante(self):
        controle = 'controle "a" $?'
        texte = '[ -f a ]; SORTIE="x"\n' + controle + "\n"
        self.assertEqual(mcr.occurrences(texte, FONCTION), [(2, controle)])

    def test_test_affectation_commentaire_controle(self):
        """Trois commandes sur trois lignes, un commentaire et une ligne vide entre elles."""
        controle = 'controle "a" $?'
        texte = '[ -f a ]\nSORTIE="x"\n# commentaire\n\n' + controle + "\n"
        self.assertEqual(mcr.occurrences(texte, FONCTION), [(5, controle)])


class TestCasJustesNonSignales(unittest.TestCase):
    """Ici le `$?` est bien celui de la commande à contrôler."""

    def test_substitution_seule_dont_le_code_est_controle(self):
        texte = 'SORTIE="$(commande)"; controle "la commande reussit" $?\n'
        self.assertEqual(mcr.occurrences(texte, FONCTION), [])

    def test_variable_d_environnement_devant_une_commande(self):
        texte = 'VAR=x commande; controle "la commande reussit" $?\n'
        self.assertEqual(mcr.occurrences(texte, FONCTION), [])


class TestCodeLuDansUneSubstitution(unittest.TestCase):
    """Un `$?` écrit dans une substitution est celui de sa commande interne : ligne juste."""

    def _sans_occurrence(self, texte):
        self.assertEqual(mcr.occurrences(texte, FONCTION), [])

    def test_affectation_puis_substitution_a_la_ligne_suivante(self):
        self._sans_occurrence(
            'copie="${source%.log}-copie.log"\n'
            'controle "la copie existe" "$([ -f "$copie" ] && [ -s "$copie" ]; echo $?)"\n'
        )

    def test_affectation_et_substitution_sur_la_meme_ligne(self):
        self._sans_occurrence('attendu=3; controle "le compte" "$(grep -c x "$f" >/dev/null; echo $?)"\n')

    def test_affectation_puis_accents_graves(self):
        self._sans_occurrence('copie="a.log"\ncontrole "la copie" "`test -f "$copie"; echo $?`"\n')

    def test_code_nu_entre_guillemets_doubles_toujours_signale(self):
        controle = 'controle "la copie existe" "$?"'
        texte = '[ -f a ]\ncopie="b"\n' + controle + "\n"
        self.assertEqual(mcr.occurrences(texte, FONCTION), [(3, controle)])


class TestFormesFautivesVuesAvant(unittest.TestCase):
    """Fautives déjà signalées par la lecture ligne par ligne : elles doivent le rester."""

    def _signalee(self, ligne):
        self.assertEqual(mcr.occurrences(ligne + "\n", FONCTION), [(1, ligne)])

    def test_affectation_par_accents_graves(self):
        self._signalee('[ -f a ]; X=`cat f`; controle "a" $?')

    def test_affectation_suivie_d_une_redirection(self):
        self._signalee('[ -f a ]; X=$(cat f) 2>/dev/null; controle "a" $?')

    def test_affectation_suivie_de_ou_vrai(self):
        self._signalee('[ -f a ]; X="$(cat f)" || true; controle "a" $?')


class TestEcrituresRaresVuesAvant(unittest.TestCase):
    """Sans espace autour de `||`, ou avec une espace dans `${...}` : l'affectation reste signalée."""

    def _signalee(self, ligne):
        self.assertEqual(mcr.occurrences(ligne + "\n", FONCTION), [(1, ligne)])

    def test_ou_colle_a_vrai(self):
        self._signalee('[ -f a ]; X="$(cat f)" ||true; controle "a" $?')

    def test_ou_colle_a_la_substitution(self):
        self._signalee('[ -f a ]; X=$(cat f)|| true; controle "a" $?')

    def test_espace_dans_une_valeur_par_defaut(self):
        self._signalee('[ -f a ]; X=${Y:-a b}; controle "a" $?')


@unittest.skipIf(os.geteuid() == 0, "root lit un dossier sans droit de lecture")
class TestDossierTestsSansDroitDeLecture(unittest.TestCase):
    def test_tests_illisible_erreur(self):
        with tempfile.TemporaryDirectory() as racine:
            dossier = Path(racine) / "tests"
            dossier.mkdir()
            (dossier / "test_a.sh").write_text('[ -f a ]; X="x"; controle "a" $?\n', encoding="utf-8")
            dossier.chmod(0)
            try:
                with self.assertRaises(OSError):
                    mcr.fichiers_fautifs(racine, FONCTION)
            finally:
                dossier.chmod(0o755)

    def test_tests_listable_mais_non_traversable_erreur(self):
        with tempfile.TemporaryDirectory() as racine:
            dossier = Path(racine) / "tests"
            dossier.mkdir()
            (dossier / "test_a.sh").write_text('[ -f a ]; X="x"; controle "a" $?\n', encoding="utf-8")
            dossier.chmod(0o444)
            try:
                with self.assertRaises(OSError):
                    mcr.fichiers_fautifs(racine, FONCTION)
            finally:
                dossier.chmod(0o755)


class TestAffectationDevantUneCommande(unittest.TestCase):
    """`X=1` devant une commande n'est pas une affectation, même quand `&&` ou un tube suit."""

    def _sans_occurrence(self, ligne):
        self.assertEqual(mcr.occurrences(ligne + "\n", FONCTION), [])

    def test_redirection_puis_commande_et_suite(self):
        self._sans_occurrence('X=1 2>&1 commande && autre; controle "a" $?')

    def test_tube_puis_commande_et_suite(self):
        self._sans_occurrence('X=1 | commande && autre; controle "a" $?')

    def test_tube_avec_erreurs(self):
        self._sans_occurrence('X=1 |& commande; controle "a" $?')


if __name__ == "__main__":
    unittest.main()
