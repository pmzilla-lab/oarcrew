"""
Relecture de la version 5 : une exigence relevée ne disparaît jamais sans le dire.

    python3 -I -m unittest discover -s tests/spec_drift

Arbres jetables faits dans les tests ; aucun fichier du dépôt n'est lu ni écrit.
"""
import itertools
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
import spec_drift  # noqa: E402

ENTETE = "### Requirement: "

# Fragments Markdown bien formés ; aucun ne porte de ligne « ### Requirement: » dans son code.
PUCE = ("- ```sh", "  echo a", "  ```")
LISTE_NUMEROTEE = ("1. ```sh", "   echo a", "   ```")
INTERNE_INDENTEE = ("```md", "1. exemple", "    ```sh", "    echo a", "    ```", "## étape 1", "```")
BARRIERE_SIMPLE = ("```sh", "echo b", "```")

FRAGMENTS = {
    "texte": ("Texte.",),
    "barrière": BARRIERE_SIMPLE,
    "tildes": ("~~~", "## titre en code", "~~~"),
    "barrière indentée": ("  ```", "  echo", "  ```"),
    "puce": PUCE,
    "puce étoile, tildes": ("* ~~~", "  echo", "  ~~~"),
    "puce avec titre en code": ("- ```md", "  ## titre en code", "  ```"),
    "liste numérotée": LISTE_NUMEROTEE,
    "citation": ("> ```", "> echo", "> ```"),
    "interne indentée de 4": INTERNE_INDENTEE,
    "interne tildes indentée de 4": ("~~~md", "    ~~~", "    ~~~", "## étape 1", "~~~"),
    "bloc indenté de 4": ("Exemple :", "", "    ```", "    echo"),
}


def ecrire(chemin, texte):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(texte.encode("utf-8"))


def lancer(racine, *argv):
    """Lance main sur l'arbre jetable ; rend (code, lignes imprimées)."""
    lignes = []
    code = spec_drift.main(list(argv), root=racine, output=lignes.append)
    return code, lignes


def bloc(nom, *lignes):
    return "\n".join((ENTETE + nom,) + lignes) + "\n"


def modifie(*blocs):
    return "## MODIFIED Requirements\n\n" + "\n".join(blocs)


class Arbre:
    def __init__(self, testcase):
        self._d = tempfile.TemporaryDirectory()
        testcase.addCleanup(self._d.cleanup)
        self.racine = Path(self._d.name)
        (self.racine / "openspec/changes").mkdir(parents=True)

    def base(self, *blocs):
        ecrire(self.racine / "openspec/specs/cap/spec.md", "## Requirements\n\n" + "\n".join(blocs))

    def delta(self, texte):
        ecrire(self.racine / "openspec/changes/chg/specs/cap/spec.md", texte)

    def notees(self):
        fichier = self.racine / "openspec/changes/chg/bases.txt"
        if not fichier.is_file():
            return []
        return [l.split("\t")[1] for l in fichier.read_text(encoding="utf-8").splitlines() if "\t" in l]


class Verifications(unittest.TestCase):
    def notees_ou_refusees(self, delta, attendues):
        """stamp note toutes les exigences attendues (code 0), ou refuse le fichier (code 3) sans rien écrire."""
        arbre = Arbre(self)
        arbre.base(*(bloc(nom, "base.") for nom in attendues))
        arbre.delta(delta)
        code, lignes = lancer(arbre.racine, "stamp", "chg")
        if code == 3:
            self.assertEqual(arbre.notees(), [], lignes)
        else:
            self.assertEqual((code, arbre.notees()), (0, attendues), lignes)


class TestEtatOuvertFerme(Verifications):
    def test_cloture_sur_la_ligne_d_une_puce_dans_le_delta(self):
        for cas, fragment in (("puce", PUCE), ("liste numérotée", LISTE_NUMEROTEE)):
            with self.subTest(cas):
                self.notees_ou_refusees(modifie(bloc("A", *fragment), bloc("B", *fragment)), ["A", "B"])

    def test_cloture_interne_indentee_de_4_dans_le_delta(self):
        self.notees_ou_refusees(modifie(bloc("A", *INTERNE_INDENTEE), bloc("B", *BARRIERE_SIMPLE)), ["A", "B"])

    def test_cloture_interne_indentee_de_4_dans_la_base(self):
        arbre = Arbre(self)
        b = bloc("B", *BARRIERE_SIMPLE)
        arbre.base(bloc("A", *INTERNE_INDENTEE, "The system MUST faire X."), b)
        arbre.delta(modifie(bloc("A", "Texte du change.")))
        lancer(arbre.racine, "stamp", "chg")
        arbre.base(bloc("A", *INTERNE_INDENTEE, "The system MUST faire Y."), b)
        code, lignes = lancer(arbre.racine, "check")
        self.assertNotEqual(code, 0, lignes)


class TestRenommageEnBlocDeCode(Verifications):
    def test_from_to_dans_un_bloc_de_code_de_renamed_ne_renomme_rien(self):
        for cas, ouvre in (("accents graves", "```"), ("tildes", "~~~")):
            with self.subTest(cas):
                arbre = Arbre(self)
                arbre.base(bloc("A", "a."), bloc("B", "b."))
                arbre.delta(
                    "## RENAMED Requirements\n\n" + ouvre + "\n"
                    "- FROM: `### Requirement: A`\n- TO: `### Requirement: B`\n" + ouvre + "\n\n"
                    + modifie(bloc("B", "b changé."))
                )
                code, lignes = lancer(arbre.racine, "stamp", "chg")
                self.assertEqual((code, arbre.notees()), (0, ["B"]), lignes)


class TestAucuneExigencePerdue(Verifications):
    """Invariant : toute ligne « ### Requirement: » que la version 4 relevait est notée, ou le résultat est le code 3.

    Les fragments n'en mettent aucune dans leur code : toute ligne qui commence ainsi est une vraie exigence. L'attendu couvre donc tout
    ce que la version 4 relevait, et davantage là où elle s'arrêtait à un titre « ## » écrit dans du code.
    """

    def test_chaque_paire_de_fragments(self):
        for (cas_a, a), (cas_b, b) in itertools.product(FRAGMENTS.items(), repeat=2):
            with self.subTest(a=cas_a, b=cas_b):
                delta = modifie(bloc("A", *a), bloc("B", *b), bloc("C", "c."))
                relevees = [l[len(ENTETE):] for l in delta.split("\n") if l.startswith(ENTETE)]
                self.notees_ou_refusees(delta, relevees)


if __name__ == "__main__":
    unittest.main()
