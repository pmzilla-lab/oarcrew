"""
Blocs de code dans les specs : une ligne « ## » ou « ### » dans un bloc clos par des barrières ne coupe ni exigence ni section ;
un bloc jamais fermé n'est jamais un vert.

    python3 -I -m unittest discover -s tests/spec_drift

Arbres jetables faits dans les tests ; aucun fichier du dépôt n'est lu ni écrit.
"""
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
import spec_drift  # noqa: E402

# (cas, ligne d'ouverture, contenu du bloc de code, ligne de fermeture) ; chaque contenu porte une ligne qui ressemble à un titre.
CLOTURES = (
    ("accents graves", "```sh", "## étape 1", "```"),
    ("tildes", "~~~sh", "## étape 1", "~~~"),
    ("titre de niveau 3", "```", "### étape 1", "```"),
    ("clôture indentée", "  ```", "## étape 1", "  ```"),
    ("clôture plus longue, clôture courte à l'intérieur", "````", "```\n## étape 1\n```", "````"),
    ("tildes plus longs, tildes courts à l'intérieur", "~~~~", "~~~\n## étape 1\n~~~", "~~~~"),
    ("fermeture plus longue que l'ouverture", "```", "## étape 1", "`````"),
    ("accents graves dans des tildes", "~~~", "```\n## étape 1", "~~~"),
)

NON_FERMES = ("```sh", "~~~", "  ```", "````\n```")


def ecrire(chemin, texte):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(texte.encode("utf-8"))


def lancer(racine, *argv):
    """Lance main sur l'arbre jetable ; rend (code, lignes imprimées)."""
    lignes = []
    code = spec_drift.main(list(argv), root=racine, output=lignes.append)
    return code, lignes


def bloc(nom, *lignes):
    return "\n".join((f"### Requirement: {nom}",) + lignes) + "\n"


def modifie(*blocs):
    return "## MODIFIED Requirements\n\n" + "\n".join(blocs)


class Arbre:
    def __init__(self, testcase):
        self._d = tempfile.TemporaryDirectory()
        testcase.addCleanup(self._d.cleanup)
        self.racine = Path(self._d.name)
        (self.racine / "openspec/changes").mkdir(parents=True)

    def base(self, texte):
        ecrire(self.racine / "openspec/specs/cap/spec.md", "## Requirements\n\n" + texte)

    def delta(self, texte):
        ecrire(self.racine / "openspec/changes/chg/specs/cap/spec.md", texte)

    @property
    def bases(self):
        return self.racine / "openspec/changes/chg/bases.txt"


class TestBaseAvecBlocDeCode(unittest.TestCase):
    def test_base_changee_apres_le_bloc_de_code_est_rouge(self):
        for cas, ouvre, contenu, ferme in CLOTURES:
            with self.subTest(cas):
                arbre = Arbre(self)
                debut = ("Texte.", ouvre, contenu, ferme)
                arbre.base(bloc("Vue", *debut, "The system MUST faire X."))
                arbre.delta(modifie(bloc("Vue", "Texte du change.")))
                self.assertEqual(lancer(arbre.racine, "stamp", "chg")[0], 0)
                self.assertEqual(lancer(arbre.racine, "check"), (0, ["spec_drift: no difference in the parts read"]))
                arbre.base(bloc("Vue", *debut, "The system MUST faire Y."))
                code, lignes = lancer(arbre.racine, "check")
                self.assertEqual(code, 1, lignes)
                self.assertTrue(any("Vue" in ligne for ligne in lignes), lignes)

    def test_le_bloc_lu_garde_tout_son_texte(self):
        for cas, ouvre, contenu, ferme in CLOTURES:
            with self.subTest(cas):
                texte = bloc("Vue", "Texte.", ouvre, contenu, ferme, "The system MUST faire X.")
                self.assertEqual(spec_drift.lire_blocs(texte), [("Vue", texte.rstrip("\n"))])

    def test_titre_d_exigence_dans_un_bloc_de_code_n_est_pas_une_exigence(self):
        for cas, ouvre, contenu, ferme in CLOTURES:
            with self.subTest(cas):
                fantome = contenu.replace("### étape 1", "## étape 1").replace("## étape 1", "### Requirement: Fantôme")
                texte = bloc("Vue", ouvre, fantome, ferme, "Suite.")
                self.assertEqual([n for n, _ in spec_drift.lire_blocs(texte)], ["Vue"])


class TestDeltaAvecBlocDeCode(unittest.TestCase):
    def test_exigence_modifiee_apres_un_titre_en_bloc_de_code_reste_notee(self):
        for cas, ouvre, contenu, ferme in CLOTURES:
            with self.subTest(cas):
                arbre = Arbre(self)
                arbre.base(bloc("A", "a.") + "\n" + bloc("B", "b."))
                arbre.delta(modifie(bloc("A", ouvre, contenu, ferme), bloc("B", "b changé.")))
                code, lignes = lancer(arbre.racine, "stamp", "chg")
                self.assertEqual(code, 0, lignes)
                self.assertTrue(arbre.bases.is_file(), lignes)
                notees = [l.split("\t")[1] for l in arbre.bases.read_text(encoding="utf-8").splitlines() if "\t" in l]
                self.assertEqual(notees, ["A", "B"])
                arbre.base(bloc("A", "a.") + "\n" + bloc("B", "b déplacé."))
                self.assertEqual(lancer(arbre.racine, "check")[0], 1)

    def test_titre_de_section_dans_un_bloc_de_code_n_ouvre_pas_de_section(self):
        for cas, ouvre, contenu, ferme in CLOTURES:
            with self.subTest(cas):
                faux = contenu.replace("### étape 1", "## étape 1").replace("## étape 1", "## MODIFIED Requirements")
                delta = "## ADDED Requirements\n\n" + bloc("Neuve", ouvre, faux, "### Requirement: Fantôme", ferme)
                sections = spec_drift.lire_delta(delta)
                self.assertEqual(sections["MODIFIED"], [])
                self.assertEqual([n for n, _ in sections["ADDED"]], ["Neuve"])


class TestBlocDeCodeNonFerme(unittest.TestCase):
    """Jamais un vert : stamp refuse sans rien écrire, check rend un écart (1) ou une erreur (3)."""

    def verifier_jamais_vert(self, arbre):
        code, lignes = lancer(arbre.racine, "stamp", "chg")
        self.assertIn(code, (1, 3), lignes)
        self.assertFalse(arbre.bases.exists())
        code, lignes = lancer(arbre.racine, "check")
        self.assertIn(code, (1, 3), lignes)
        self.assertNotIn("spec_drift: no difference in the parts read", lignes)

    def test_dans_la_base(self):
        for ouvre in NON_FERMES:
            with self.subTest(ouvre):
                arbre = Arbre(self)
                arbre.base(bloc("Vue", "Texte.", ouvre, "## étape 1", "The system MUST faire X."))
                arbre.delta(modifie(bloc("Vue", "Texte du change.")))
                self.verifier_jamais_vert(arbre)

    def test_dans_le_delta_avant_la_section_modified(self):
        for ouvre in NON_FERMES:
            with self.subTest(ouvre):
                arbre = Arbre(self)
                arbre.base(bloc("Vue", "Texte."))
                arbre.delta(
                    "## ADDED Requirements\n\n" + bloc("Neuve", ouvre, "## étape 1") + "\n"
                    + modifie(bloc("Vue", "Texte du change."))
                )
                self.verifier_jamais_vert(arbre)


class TestHorsBlocDeCode(unittest.TestCase):
    """Témoins, verts avant le code : ce qui n'ouvre pas un bloc de code, ou l'a déjà fermé, ne masque aucun titre."""

    def test_un_titre_apres_un_bloc_ferme_termine_l_exigence(self):
        for cas, ouvre, contenu, ferme in CLOTURES:
            with self.subTest(cas):
                texte = bloc("Vue", ouvre, contenu, ferme) + "## Autre\nhors bloc.\n"
                blocs = spec_drift.lire_blocs(texte)
                self.assertEqual([n for n, _ in blocs], ["Vue"])
                self.assertNotIn("hors bloc", blocs[0][1])

    def test_accents_graves_en_ligne_n_ouvrent_pas_de_bloc(self):
        texte = bloc("Vue", "```code``` en ligne.") + "## Autre\nhors bloc.\n"
        self.assertNotIn("hors bloc", spec_drift.lire_blocs(texte)[0][1])


if __name__ == "__main__":
    unittest.main()
