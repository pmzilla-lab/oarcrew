#!/usr/bin/env python3
"""Assemblage de .claude/settings.json à partir des fragments de règles deny par sujet.

    python3 tools/settings_assemble.py [--check] [--root DOSSIER]
    python3 tools/settings_assemble.py --write [--allow-fewer] [--root DOSSIER]

Sources : .claude/settings.base.json (tout le fichier de réglages, la liste permissions.deny y est vide), .claude/deny/ORDRE (la liste
ordonnée des fragments, un nom de fichier par ligne) et les fragments .claude/deny/<nn>-<sujet>.txt (une règle par ligne, dans l'ordre où
elle apparaît dans les réglages). L'assemblage met les règles des fragments, dans l'ordre de ORDRE, dans permissions.deny, et écrit le
JSON standard (indentation de 2, caractères non ASCII conservés, saut de ligne final).

--check (défaut) : compare l'assemblage au fichier de réglages actuel, sans rien écrire, avec un diff court en positions (jamais le texte
d'une règle : seulement le rang dans les réglages, le fragment et la ligne).
--write : affiche ce diff court, puis écrit .claude/settings.json de façon atomique (fichier temporaire dans .claude/, fsync, mode du
fichier existant conservé, remplacement). C'est le seul geste d'écriture de l'outil ; il est lancé par l'auteur, jamais par une session.
--allow-fewer : sans cette option, --write refuse d'écrire quand le nombre de règles deny baisse par rapport au fichier actuel.
--list [--json] : liste chaque règle assemblée avec son fragment source, sa ligne, les chemins qu'elle nomme et sa marque de protection ;
outil de lecture, rien n'est écrit, aucune règle ajoutée. Avec --json : un tableau JSON d'objets
{regle, source, ligne, chemins, marques} dans l'ordre de ORDRE ; sans : une ligne par règle. Marque `donnees-reelles` : protège la base réelle, une
commande que l'auteur seul lance, un chemin fermé, un secret ou le projet interdit ; marque `gardes` : garde bloquante de la session. Fermé par défaut :
un fragment que la table ne connaît pas est marqué `donnees-reelles`. La table est la clé `settings_assemble.guard_marks` du fichier `workshop.json` de
la racine (`--root`), lu par tools/workshop_settings.py : liste non vide d'entrées `NN` (tout le fragment est `gardes`), `NN except <texte>` (`gardes`, sauf une
règle qui contient le texte) ou `NN only <texte>` (`donnees-reelles`, sauf une règle qui contient le texte), NN étant les deux chiffres du fragment. Sans elle,
refus sur la sortie d'erreur, sortie standard vide, code 2. --check et --write n'en dépendent pas.

Si le projet traité a workshop.version, --check et --write écrivent d'abord « settings_assemble : version <commit> » quand c'est prouvé, sinon
« settings_assemble : version NON PROUVÉE (…) ». Sans --root, le projet traité est celui qui porte l'outil, et la preuve est la copie notée dans
tests/laid_copies/laid_files.tsv pour ce commit. Avec --root, le projet traité est ce dossier, et la preuve est l'une des deux : la copie de ce projet notée
dans sa liste, ou l'outil lancé depuis la version installée de ce commit (le dossier porte son nom, l'outil est en lecture seule). Sans workshop.version,
pas de ligne ; --list ne l'écrit jamais, sa sortie est lue par des programmes. Le code de retour ne change jamais.

Minimum (--check only): the key `settings_assemble.minimum_rules` of `workshop.json`, a whole number of 1 or more, with no default. When it is set
and the assembly holds fewer rules, --check prints both numbers and exits with 1. A wrong value, an unreadable file or a missing reader is a refusal.

Codes de sortie
0 : identique, ou fichier écrit (--write).
1 : différent (--check), avec le diff court, ou moins de règles que le minimum.
2 : usage ou refus, rien n'est écrit.

Refus (code 2, jamais d'écriture) : un fragment en double dans ORDRE, un nom d'ORDRE qui n'a pas la forme nn-sujet.txt, un fragment listé
et absent, un fragment présent dans le dossier (hors fichiers cachés) et inconnu de ORDRE, un fragment vide ou illisible, une ligne vide,
une règle en double (dans un fragment ou entre deux), une règle Write ou NotebookEdit, seule ou avec motif (Claude Code les ignore :
utiliser Edit(...)), une règle sans la forme Outil(motif), nom d'outil seul ou mcp__serveur__outil, une liste permissions.deny non vide
dans la base, une baisse du nombre de règles sans --allow-fewer. Le message nomme le fragment et la ligne, jamais la règle.

Exemple :
    python3 tools/settings_assemble.py --check
"""
import argparse
import difflib
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
CHEMIN_REGLAGES = ".claude/settings.json"
CHEMIN_BASE = ".claude/settings.base.json"
DOSSIER_FRAGMENTS = ".claude/deny"
NOM_ORDRE = "ORDRE"
PREFIXE = "settings_assemble : "
FORME = re.compile(r"^(?:[A-Za-z]+\(.+\)|[A-Za-z]+|mcp__[A-Za-z0-9-]+__[A-Za-z0-9_-]+(?:\(.+\))?)$")
NOM_FRAGMENT = re.compile(r"^\d{2}-[a-z0-9-]+\.txt$")
ECRITURES_IGNOREES = ("Write", "NotebookEdit")
MAX_LIGNES_DIFF = 10
MARQUE_DONNEES = "donnees-reelles"
MARQUE_GARDES = "gardes"
LAID_COPIES = "tests/laid_copies/laid_files.tsv"  # one line per laid file: path, commit of the version, Git identifier
SETTINGS_READER = Path(__file__).resolve().parent / "workshop_settings.py"
SETTINGS_SECTION, SETTINGS_KEY = "settings_assemble", "guard_marks"
MINIMUM_KEY = "minimum_rules"
GUARD_MARK = re.compile(r"([0-9]{2})(?: (except|only) (\S(?:.*\S)?))?")
JETON_CHEMIN = re.compile(r"[A-Za-z0-9_.~/-]+")
EXTENSIONS_CHEMIN = (".sh", ".py", ".txt", ".yaml", ".yml", ".md", ".json", ".tsv", ".toml", ".conf")


class Refus(Exception):
    """Une source que l'assemblage refuse (code 2) : le message nomme le fragment et la ligne, jamais la règle."""


class SettingsRefusal(Refus):
    """Le réglage des marques est absent ou faux (code 2, sur la sortie d'erreur)."""


def settings_reader():
    """The module tools/workshop_settings.py, loaded from beside this file."""
    if not SETTINGS_READER.is_file():
        raise SettingsRefusal("tools/workshop_settings.py is missing")
    spec = importlib.util.spec_from_file_location("workshop_settings", SETTINGS_READER)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    return reader


def load_minimum_rules(root: Path) -> int | None:
    """The setting settings_assemble.minimum_rules, or None when there is no settings file or no such key."""
    if not os.path.lexists(root / "workshop.json"):
        return None
    reader = settings_reader()
    try:
        minimum = reader.read_optional(root, SETTINGS_SECTION, MINIMUM_KEY, int, None)
    except reader.SettingsError as error:
        raise SettingsRefusal(str(error))
    if minimum is not None and minimum < 1:
        raise SettingsRefusal(f"{reader.NAME}: setting {SETTINGS_SECTION}.{MINIMUM_KEY}: a whole number of 1 or more is expected")
    return minimum


def load_guard_marks(root: Path) -> dict[str, tuple[str | None, str | None]]:
    """{numéro de fragment : (forme, texte)} du réglage, forme valant None, « except » ou « only »."""
    reader = settings_reader()
    unreadable = f"{reader.NAME} is unreadable"
    try:
        entries = reader.read(root, SETTINGS_SECTION, SETTINGS_KEY, list)
    except reader.SettingsError as error:
        raise SettingsRefusal(f"{reader.NAME} is missing" if str(error) == f"{reader.NAME} is missing" else unreadable)
    marks = {}
    for entry in entries:
        match = GUARD_MARK.fullmatch(entry)
        if entry != entry.strip() or not entry.isprintable() or not match or match.group(1) in marks:
            raise SettingsRefusal(unreadable)
        marks[match.group(1)] = (match.group(2), match.group(3))
    if not marks:
        raise SettingsRefusal(unreadable)
    return marks


def lire_ordre(racine: Path) -> list[str]:
    chemin = racine / DOSSIER_FRAGMENTS / NOM_ORDRE
    try:
        texte = chemin.read_bytes().decode("utf-8")  # octets : read_text normaliserait les fins de ligne CRLF
    except (OSError, UnicodeDecodeError):
        raise Refus(f"unreadable ordered list ({DOSSIER_FRAGMENTS}/{NOM_ORDRE})")
    noms, vus = [], set()
    for numero, ligne in enumerate(texte.split("\n"), 1):
        if ligne == "" and numero == len(texte.split("\n")):
            continue  # dernier saut de ligne
        if ligne.strip() == "" or ligne != ligne.strip():
            raise Refus(f"{NOM_ORDRE}, line {numero}: empty line or line with spaces")
        if not NOM_FRAGMENT.match(ligne):
            raise Refus(f"{NOM_ORDRE}, line {numero}: invalid fragment name (expected nn-subject.txt)")
        if ligne in vus:
            raise Refus(f"duplicate fragment in {NOM_ORDRE}: {ligne} (line {numero})")
        vus.add(ligne)
        noms.append(ligne)
    if not noms:
        raise Refus(f"empty ordered list ({NOM_ORDRE})")
    return noms


def controle_dossier(racine: Path, noms: list[str]) -> None:
    dossier = racine / DOSSIER_FRAGMENTS
    presents = sorted(p.name for p in dossier.iterdir() if p.is_file() and p.name != NOM_ORDRE and not p.name.startswith("."))
    for nom in presents:
        if nom not in noms:
            raise Refus(f"fragment unknown to the ordered list: {nom}")
    for nom in noms:
        if not (dossier / nom).is_file():
            raise Refus(f"listed fragment is missing: {nom}")


def lire_fragment(racine: Path, nom: str) -> list[str]:
    try:
        texte = (racine / DOSSIER_FRAGMENTS / nom).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise Refus(f"unreadable fragment: {nom}")
    lignes = texte.split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    if not lignes:
        raise Refus(f"empty fragment: {nom}")
    for numero, ligne in enumerate(lignes, 1):
        if ligne.strip() == "" or ligne != ligne.strip():
            raise Refus(f"{nom}, line {numero}: empty line or line with surrounding spaces")
        if ligne in ECRITURES_IGNOREES or ligne.startswith(tuple(f"{o}(" for o in ECRITURES_IGNOREES)):
            raise Refus(f"{nom}, line {numero}: Write or NotebookEdit rule, ignored by Claude Code (use Edit)")
        if not FORME.match(ligne):
            raise Refus(f"{nom}, line {numero}: malformed rule (expected Tool(pattern))")
    return lignes


def regles_ordonnees(racine: Path) -> tuple[list[str], list[tuple[str, int]]]:
    """Les règles dans l'ordre de ORDRE, et pour chacune son origine (fragment, ligne)."""
    noms = lire_ordre(racine)
    controle_dossier(racine, noms)
    regles, origines, vues = [], [], {}
    for nom in noms:
        for numero, regle in enumerate(lire_fragment(racine, nom), 1):
            if regle in vues:
                autre_nom, autre_ligne = vues[regle]
                raise Refus(f"duplicate rule: {nom} line {numero}, already in {autre_nom} line {autre_ligne}")
            vues[regle] = (nom, numero)
            regles.append(regle)
            origines.append((nom, numero))
    return regles, origines


def marques_de_la_regle(nom_fragment: str, regle: str, guard_marks: dict) -> list[str]:
    """La marque d'une règle : sa famille de protection. Un fragment mixte est scindé règle par règle ; un fragment non nommé est de données réelles."""
    entry = guard_marks.get(nom_fragment[:2])
    if entry is None:
        return [MARQUE_DONNEES]
    form, text = entry
    guard = form is None or (text not in regle if form == "except" else text in regle)
    return [MARQUE_GARDES] if guard else [MARQUE_DONNEES]


def chemins_de_la_regle(regle: str) -> list[str]:
    """Les chemins que la règle nomme : jetons à barre oblique ou à extension de fichier, sans jokers (un dossier garde sa barre finale)."""
    interieur = regle.partition("(")[2].rpartition(")")[0] if "(" in regle else regle
    chemins = []
    for jeton in JETON_CHEMIN.findall(interieur):
        propre = jeton[2:] if jeton.startswith("./") else jeton
        if propre.strip("~/.-") == "":
            continue
        if "/" in propre or propre.endswith(EXTENSIONS_CHEMIN):
            chemins.append(propre)
    return chemins


def lister(racine: Path) -> list[dict]:
    """Une entrée par règle assemblée, dans l'ordre de ORDRE : règle, fragment source, ligne, chemins nommés, marques."""
    guard_marks = load_guard_marks(racine)
    regles, origines = regles_ordonnees(racine)
    return [{"regle": regle, "source": f"{DOSSIER_FRAGMENTS}/{nom}", "ligne": numero, "chemins": chemins_de_la_regle(regle), "marques": marques_de_la_regle(nom, regle, guard_marks)}
            for regle, (nom, numero) in zip(regles, origines)]


def assembler(racine: Path) -> tuple[str, list[str], list[tuple[str, int]]]:
    regles, origines = regles_ordonnees(racine)
    try:
        base = json.loads((racine / CHEMIN_BASE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Refus(f"unreadable base or invalid JSON ({CHEMIN_BASE})")
    permissions = base.get("permissions") if isinstance(base, dict) else None
    if not isinstance(permissions, dict) or permissions.get("deny") != []:
        raise Refus(f"{CHEMIN_BASE}: permissions.deny must exist and be empty (the rules come from the fragments)")
    permissions["deny"] = regles
    texte = json.dumps(base, indent=2, ensure_ascii=False) + "\n"
    return texte, regles, origines


def diff_court(actuel: str, regles: list[str], origines: list[tuple[str, int]]) -> list[str]:
    """Quelques lignes de positions, sans jamais citer une règle."""
    try:
        reglages = json.loads(actuel)
        anciennes = list(reglages["permissions"]["deny"])
    except (ValueError, KeyError, TypeError):
        return ["the settings file is not a JSON with permissions.deny"]
    lignes = [f"rules in the settings: {len(anciennes)}; in the assembly: {len(regles)}"]
    for etiquette, i1, i2, j1, j2 in difflib.SequenceMatcher(None, anciennes, regles, autojunk=False).get_opcodes():
        if etiquette == "equal":
            continue
        debut = origines[j1] if j1 < len(origines) else None
        lieu = f", assembly {debut[0]} line {debut[1]}" if debut else ""
        lignes.append(f"{etiquette}: settings positions {i1 + 1} to {i2}, assembly positions {j1 + 1} to {j2}{lieu}")
    if len(lignes) == 1:
        lignes.append("same rules in the same order: the difference is in the rest of the file or its formatting")
    if len(lignes) > MAX_LIGNES_DIFF:
        reste = len(lignes) - MAX_LIGNES_DIFF
        lignes = lignes[:MAX_LIGNES_DIFF] + [f"... {reste} other difference(s)"]
    return lignes


def ecrire(chemin: Path, texte: str, regles: list[str], origines: list[tuple[str, int]], allow_fewer: bool) -> int:
    """--write : diff court, garde sur la baisse du nombre de règles, puis écriture atomique."""
    mode = 0o644
    actuel = None
    try:
        if chemin.exists():
            mode = stat.S_IMODE(chemin.stat().st_mode)
            actuel = chemin.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        actuel = None
    if actuel == texte:
        print(f"{PREFIXE}identique ({len(regles)} règles deny), rien à écrire")
        return 0
    if actuel is not None:
        for ligne in diff_court(actuel, regles, origines):
            print(f"  {ligne}")
        try:
            anciennes = len(json.loads(actuel)["permissions"]["deny"])
        except (ValueError, KeyError, TypeError):
            anciennes = None
        if anciennes is not None and len(regles) < anciennes and not allow_fewer:
            print(f"{PREFIXE}refused: the number of deny rules drops ({anciennes} in the settings, {len(regles)} in the assembly); "
                  "--allow-fewer if the removal is wanted")
            return 2
    temporaire = None
    try:
        descripteur, temporaire = tempfile.mkstemp(dir=chemin.parent, prefix=".settings-", suffix=".tmp")
        with os.fdopen(descripteur, "w", encoding="utf-8", newline="\n") as sortie:
            sortie.write(texte)
            sortie.flush()
            os.fsync(sortie.fileno())
        os.chmod(temporaire, mode)
        os.replace(temporaire, chemin)
        temporaire = None
    except OSError as erreur:
        print(f"{PREFIXE}cannot write, {CHEMIN_REGLAGES} unchanged ({type(erreur).__name__})")
        return 2
    finally:
        if temporaire is not None:
            try:
                os.unlink(temporaire)
            except OSError:
                pass
    print(f"{PREFIXE}{CHEMIN_REGLAGES} written ({len(regles)} deny rules)")
    return 0


def version_line(project=None):
    """The version of this very file, or None. In a treated project that names its version (workshop.version), the commit, given only when it is proved:
    the file is the copy of that project and its list of laid copies holds it with that commit and its present Git identifier; or, for a project given by
    --root, the file is in the installed version of that commit (the folder has its name) and still read-only. Else the line says that nothing is proved.
    Without `project`, the project is the one that holds the file. A VERSION file is never read: a number does not say which files ran, and the one of a
    project is its own."""
    tool = Path(__file__).resolve()
    root = tool.parents[1] if project is None else Path(project).resolve()
    copied = tool.parents[1] == root
    if not os.path.lexists(root / "workshop.version"):
        return None
    try:
        commit = (root / "workshop.version").read_text(encoding="utf-8").strip()
        sealed = not tool.stat().st_mode & 0o222
    except (OSError, UnicodeError):
        commit, sealed = "", False
    try:
        content = tool.read_bytes()
        blob = hashlib.sha1(b"blob %d\0" % len(content) + content, usedforsecurity=False).hexdigest()
        rows = [row for row in (root / LAID_COPIES).read_text(encoding="utf-8").splitlines() if row.startswith(f"tools/{tool.name}\t")]
    except (OSError, UnicodeError):
        blob, rows = "", []
    if re.fullmatch(r"[0-9a-f]{40}", commit):
        listed = copied and rows == [f"tools/{tool.name}\t{commit}\t{blob}"]
        installed = project is not None and tool.parents[1].name == commit and sealed
        if listed or installed:
            return f"settings_assemble : version {commit}"
    if copied:
        return f"settings_assemble : version NON PROUVÉE (copie différente de {LAID_COPIES} ou de workshop.version)"
    return "settings_assemble : version NON PROUVÉE (outil hors de la version installée que nomme workshop.version, ou modifiable)"


def comparer(chemin: Path, texte: str, regles: list[str], origines: list[tuple[str, int]]) -> int:
    """--check: the assembly against the settings file, nothing written."""
    try:
        actuel = chemin.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        print(f"{PREFIXE}{CHEMIN_REGLAGES} missing or unreadable")
        return 1
    if actuel == texte:
        print(f"{PREFIXE}identique ({len(regles)} règles deny)")
        return 0
    print(f"{PREFIXE}{CHEMIN_REGLAGES} differs from the assembly")
    for ligne in diff_court(actuel, regles, origines):
        print(f"  {ligne}")
    return 1


def principal(argv: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(prog="settings_assemble.py", add_help=True)
    mode = parseur.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="compare the assembly with the current file (default)")
    mode.add_argument("--write", action="store_true", help="write .claude/settings.json (run by the author only)")
    parseur.add_argument("--list", action="store_true", dest="lister", help="list each rule with its fragment, line, paths and mark (read only)")
    parseur.add_argument("--json", action="store_true", help="--list: a JSON array")
    parseur.add_argument("--allow-fewer", action="store_true", help="--write: accept a drop in the number of deny rules")
    parseur.add_argument("--root", help="root of the treated project (default: the one that holds the tool)")
    try:
        options = parseur.parse_args(argv)
    except SystemExit as sortie:
        return 2 if sortie.code else 0
    racine = RACINE if options.root is None else Path(options.root)
    if options.json and not options.lister:
        print(f"{PREFIXE}refused: --json needs --list")
        return 2
    if options.lister:
        if options.write or options.check:
            print(f"{PREFIXE}refused: --list runs alone")
            return 2
        try:
            entrees = lister(racine)
        except SettingsRefusal as refus:
            print(f"{PREFIXE}refused: {refus}", file=sys.stderr)
            return 2
        except Refus as refus:
            print(f"{PREFIXE}refused: {refus}")
            return 2
        if options.json:
            print(json.dumps(entrees, ensure_ascii=False))
        else:
            for e in entrees:
                print(f"{e['source']}:{e['ligne']}\t{','.join(e['marques'])}\t{e['regle']}")
        return 0
    line = version_line(options.root)
    if line:
        print(line)
    try:
        minimum = None if options.write else load_minimum_rules(racine)
        texte, regles, origines = assembler(racine)
    except Refus as refus:
        print(f"{PREFIXE}refused: {refus}")
        return 2
    chemin = racine / CHEMIN_REGLAGES
    if options.write:
        return ecrire(chemin, texte, regles, origines, options.allow_fewer)
    code = comparer(chemin, texte, regles, origines)
    if minimum is not None and len(regles) < minimum:
        print(f"{PREFIXE}{len(regles)} deny rules, fewer than the minimum {minimum} ({SETTINGS_SECTION}.{MINIMUM_KEY})")
        return 1
    return code


if __name__ == "__main__":
    sys.exit(principal())
