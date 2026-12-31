#!/usr/bin/env python3
"""la simulation d'un fichier d'étape de l'auteur avant remise.

    python3 -I tools/simulation_geste.py exemple-etape.zsh

où le fichier est un fichier d'étape zsh bâti sur le gabarit.

Dans l'ordre :
  1. le marqueur « # modele-geste v1 » du gabarit tools/etapes/modele-geste.zsh et son marqueur « CORPS DU FICHIER » : sinon code 3
     « simulation : script hors gabarit (…) » ; le bloc (de « DEBUT DU BLOC » à « CORPS DU FICHIER ») est celui du gabarit suivi et le corps ne redéfinit aucune de ses
     fonctions : même refus, avant tout essai ;
  2. `zsh -n` : sinon code 3 « simulation : syntaxe zsh refusée : <ligne de zsh> » ;
  3. la vérification statique du corps (après « CORPS DU FICHIER ») : chaque commande simple hors d'une ligne `faire` (chaque commande d'un tube ou d'une liste
     `&&`, `||`, `;`, et chaque commande dans `$(…)`, des apostrophes inverses, `<(…)` ou `>(…)`, n'importe où dans la ligne, affectations comprises) commence par un mot de la liste
     fermée de lectures (mots-clés et affectations du shell, [[, [, test, print, echo, printf, local, return, exit, sortir, cd, command -v, date, basename, dirname, ls, true, false, « : »,
     et git avec status, diff, log, rev-parse, show ou worktree list) : sinon code 3 « simulation : commande hors faire, ligne <n> : <mot> » ; git est refusé avec --output ou -o, et
     avec toute option générale autre que -C <dossier>, --no-pager et --no-optional-locks ; une redirection de sortie, sur une ligne `faire` comme ailleurs (elle s'appliquerait à `faire` même
     à blanc), n'est admise que vers /dev/null ou un chemin sous $ETAPE_DIR (ou une duplication de descripteur), sinon code 3 « simulation : redirection hors faire, ligne <n> » ; un
     document intégré (<<) est refusé de même ;
  3 bis. la liste des étapes, si le corps écrit STEPS : forme, fonctions, aucun A_BLANC dans une étape, étapes appelées par la seule boucle, play_steps nommé par sa seule ligne, empreintes seules dans la dernière : sinon code 3 « simulation : liste d'étapes refusée : <raison> » ;
     après l'essai, les étapes jouées sont comparées à la liste (rouge sinon) ; sans liste, la ligne « liste : absente » ;
  3 ter. après le 3 bis, les formes : chaque structure et chaque mot du corps s'écrit dans une forme admise (tableau dans docs/setup.md) : sinon code 3
     « simulation : forme non admise, ligne <n> : <mot> » ; ce lecteur contrôle en outre lui-même chaque commande, chaque cible de redirection, les écritures de A_BLANC et de ETAPE_DIR et la définition de chaque fonction avant son appel ;
  3 quater. les écritures sur main d'une ligne `faire` (git push vers main ou sans destination lisible, git fetch vers main, git merge, git pull, même hors de main) : le geste doit avoir pris le verrou de fin avant, et une
     poussée nomme son commit (40 caractères, ou une variable posée une seule fois à 40 caractères dans le corps) : sinon code 3 (voir `check_main_writes`) ;
  4. l'essai à blanc : `zsh -f <fichier>` (aucun fichier de démarrage lu) avec un environnement construit ici : HOME, PATH, LANG, ETAPE_A_BLANC=1 et ETAPE_DIR (un dossier
     temporaire), aucune variable de base de données, borne de deux minutes.
  5. les quatre contrôles, après l'essai à blanc, quel qu'en soit le résultat, une ligne chacun dans cet ordre :
     « contrôle agents : <verdict> » (aucun processus `launcher_process` ni conteneur `container_filters` en cours : pgrep et docker ps), « contrôle revue : <verdict> » (BR et TIP littéraux
     du corps ; si la plage main...TIP touche un chemin de masquage, la clearance du registre : `clearance_tool`, lecture seule), « contrôle mot de passe : <verdict> » (chaque ligne
     `faire … <rehearsal_script> up` pose en préfixe les variables `password_variables`, valeur non vide ; statique, aucune valeur lue ni imprimée) et « contrôle requête :
     <verdict> » (chaque variable REQ_* littérale du corps est planifiée par EXPLAIN dans un serveur PostgreSQL jetable vide `throwaway_server` : image de `image_file`, étiquette propre, ni port ni
     volume, retiré à tout arrêt, interruption comprise ; jamais la vraie base ni la copie de répétition). <verdict> : vert, vert (<précision>), rouge (<raison>) ou sans objet (<raison>).
     Un contrôle rouge rend la simulation rouge : « simulation : rouge (<k> contrôle(s) rouge(s)) », code 1. Limites : les contrôles lisent l'instant de la simulation (un run lancé après n'est
     vu que par le prérequis du geste) ; le mot de passe est prouvé passé, pas non vide à l'exécution ; un serveur jetable vide ne connaît ni les rôles ni les tables du produit.
Réglages : les neuf clés de la section `simulation_geste` du fichier `workshop.json` à la racine qui porte l'outil, toutes obligatoires (et `fingerprint_command`, lue pour un fichier à liste d'étapes), lues par tools/workshop_settings.py après
le contrôle d'usage et avant le fichier d'étape ; une clé absente ou fausse : « simulation : réglage absent ou illisible : <clé> », code 2. `lock_tool` (chemin relatif de l'outil de verrou du projet)
n'est exigée que d'un geste qui écrit sur main ; absente alors, le même refus. Les noms des mots de passe sont aussi portés par
la ligne d'en-tête STEP_PASSWORD_* du fichier d'étape, comparée au réglage (code 3).
Première ligne, sauf erreur d'usage, quand l'outil est copié dans un projet qui a workshop.version : « simulation_geste : version <commit> » si la copie est celle notée dans
tests/laid_copies/laid_files.tsv pour ce commit, sinon « simulation_geste : version NON PROUVÉE (…) ». Sans workshop.version, elle manque. Le code de sortie ne change jamais.
Sorties : 0 « simulation : verte (<k> commande(s) en écho) » ; 1 « simulation : rouge (code <n> à blanc) » ou « simulation : rouge (délai dépassé) » ; 2 usage ; 3 refus avant l'essai ;
4 « simulation : zsh introuvable ». Limite : l'essai prouve les chemins, les variables et l'ordre, pas le résultat des vraies commandes. Les fonctions pures (corps_du_script,
verifier_corps) décident ; la sortie ne fait que les imprimer. Bibliothèque standard seule, sans bloc de script uv ; python3 -I.
Remplace : la seule relecture Opus pour ce qui se simule (elle reste). Retrait : permanent tant que les gestes de l'auteur passent par des fichiers d'étape.
"""
from __future__ import annotations

import fnmatch
import hashlib
import importlib.util
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MARQUEUR = "# modele-geste v1"
MARQUEUR_CORPS = "# ===== CORPS DU FICHIER ====="
MARQUEUR_BLOC = "# ===== DEBUT DU BLOC ====="
FONCTIONS_DU_BLOC = frozenset({"faire", "masquer", "masquer_ou_arreter", "arreter", "connues", "ecrire", "fin", "record_launch", "step_list_ok", "play_steps"})   # le corps ne les redéfinit pas
_NOM_DU_BLOC = r"(?<![\w-])(?:" + "|".join(sorted(FONCTIONS_DU_BLOC)) + r")(?![\w-])"
REDEFINITION = re.compile(   # où que ce soit dans la ligne : « nom() », « a nom () », « function nom », « functions[nom]= »
    _NOM_DU_BLOC + r"(?:\s+[\w-]+)*\s*\(\s*\)" + r"|(?<![\w-])function\s[^{;]*?" + _NOM_DU_BLOC + r"|functions\[\s*[\"']?" + _NOM_DU_BLOC + r"[\"']?\s*\]\+?=")
DELAI_ESSAI = 120
GABARIT = Path(__file__).resolve().parent / "etapes" / "modele-geste.zsh"
MOTS_LIBRES = frozenset({"[[", "[", "test", "print", "echo", "printf", "local", "return", "exit", "sortir", "cd", "date", "basename", "dirname", "ls", "true", "false", ":", "faire", "masquer_ou_arreter", "play_steps"})
MOTS_CLES_DEBUT = frozenset({"if", "then", "elif", "else", "while", "until", "do", "!", "{", "(", "time"})
MOTS_CLES_SANS_COMMANDE = frozenset({"fi", "done", "esac", "}", ")", "for", "case", "select", "function", "in", ";;", "foreach", "end"})
GIT_SOUS_COMMANDES = frozenset({"status", "diff", "log", "rev-parse", "show"})
GIT_OPTIONS_GENERALES = frozenset({"--no-pager", "--no-optional-locks"})
AFFECTATION = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\[[^\]]*\])?\+?=")
REDIRECTION = re.compile(r"^([0-9]*)(>>|>\||>|&>>|&>|<<<|<<|<)(.*)$", re.S)
DEFINITION = re.compile(r"^\s*(?:function\s+([A-Za-z_][A-Za-z0-9_-]*)|([A-Za-z_][A-Za-z0-9_-]*)\s*\(\))")
FUNCTION_MARK = re.compile(r"""[^\s()$="']*\(\)""")   # « name() » as one word
PREFIX_WORDS = frozenset({"command", "builtin", "noglob", "nocorrect", "exec", "-"})
SHORT_FORM_WORDS = frozenset({"if", "elif", "while", "until", "for", "foreach", "select", "repeat"})
BLOCK_CLOSERS = {"if": "fi", "case": "esac", "for": "done", "while": "done", "until": "done", "select": "done", "foreach": "end"}
DUPLICATION = re.compile(r"^[0-9]*>&[0-9-]+$")
SETTINGS_SECTION = "simulation_geste"
# Read in this order: the first one in fault is the one named. `password_prefix` comes before the names it constrains.
SETTINGS_KEYS = {"password_prefix": str, "password_variables": list, "launcher_process": str, "container_filters": list, "container_label": str,
                 "rehearsal_script": str, "clearance_tool": str, "image_file": str, "throwaway_server": str}
OPTIONAL_SETTINGS_KEYS = {"lock_tool": str}   # needed only by a gesture that writes main
LOCK_ACQUIRE = "finish_lock_acquire"
LOCK_RELEASE = "finish_lock_release"
FILE_COMMANDS = frozenset({"cp", "mv", "ln", "ls", "rm", "mkdir", "chmod", "install", "rsync", "cat", "test", "[", "cd", "print", "echo", "printf", "basename", "dirname", "which"})
INLINE_SCRIPT_OPTION = re.compile(r"eval|-[A-Za-z]*c[A-Za-z]*")   # -c alone or grouped: -lc, -ec, -fc
PLAIN_REF = re.compile(r"[A-Za-z0-9._/][A-Za-z0-9._/-]*")
LITERAL_ARGUMENT = re.compile(r"[A-Za-z0-9._/:+=@,%^~*-]*")   # what zsh passes as written: no expansion, no brace, no escape
EXIT_FUNCTION = "avant_fin"
DEFINITION_HEADER = re.compile(r"(?:function\s+([A-Za-z_][A-Za-z0-9_-]*)(?![\w-])(?:\s*\(\s*\))?|([A-Za-z_][A-Za-z0-9_-]*)\s*\(\s*\))")
GIT_VALUE_OPTIONS = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"})
PUSH_VALUE_OPTIONS = frozenset({"-o", "--push-option", "--receive-pack", "--exec", "--repo"})
MAIN_DESTINATIONS = frozenset({"main", "heads/main", "refs/heads/main"})
VARIABLE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
SERVER_NAME = re.compile(r"[a-z0-9][a-z0-9_.-]*")
STEP_PREFIX_MARK = "STEP_PASSWORD_"
DELAI_LECTURE = 60
LAID_COPIES = "tests/laid_copies/laid_files.tsv"   # one line per laid file: path, commit of the version, Git identifier
SHA_LITTERAL = re.compile(r"^[0-9a-f]{40}$")
# The single list of steps of a body; the loop that plays it, `play_steps`, lives in the block of the template.
FINGERPRINT_KEY = "fingerprint_command"   # read only for a file with a list; empty: the project records no fingerprint
END_HOOK = "avant_fin"
STEP_LIST_LINE = re.compile(r"STEPS=\(([^()]*)\)\s*(#.*)?")
STEP_LIST_WRITE = re.compile(r"(?<![\w$\{])STEPS(\[[^\]]*\])?\+?=")
STEP_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
FUNCTION_HEADER = re.compile(r"\s*(?:function\s+([A-Za-z_][A-Za-z0-9_-]*)(?:\s*\(\s*\))?|([A-Za-z_][A-Za-z0-9_-]*)\s*\(\s*\))\s*(?=\{)")
PLAYED_STEP = re.compile(r"^étape (\S+) : début \d\d:\d\d:\d\d$", re.M)


# --- Les réglages ------------------------------------------------------------------------------------------------------------------------

class SettingRefused(Exception):
    """A missing or wrong setting: the text is what the refusal names."""


def _is_acceptable(key: str, value, settings: dict) -> bool:
    items = value if isinstance(value, list) else [value]
    if not items or any(not item.strip() or item != item.strip() or not item.isprintable() or item.startswith("-") for item in items):
        return False
    if key == "password_prefix":
        return VARIABLE_NAME.fullmatch(value) is not None
    if key == "password_variables":
        return len(set(value)) == len(value) and all(VARIABLE_NAME.fullmatch(name) and name.startswith(settings["password_prefix"]) for name in value)
    if key in ("clearance_tool", "image_file", "lock_tool"):
        return not value.startswith("/") and ".." not in value.split("/")
    if key == "throwaway_server":
        return SERVER_NAME.fullmatch(value) is not None
    return True


def load_settings(root: Path) -> dict:
    """The nine settings of the tree `root`, plus the optional ones it declares; the reader is loaded from the folder of the tool (python3 -I does not add it to the path)."""
    path = Path(__file__).resolve().parent / "workshop_settings.py"
    if not path.is_file():
        raise SettingRefused("tools/workshop_settings.py")
    spec = importlib.util.spec_from_file_location("workshop_settings", path)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    settings = {}
    for key, kind in {**SETTINGS_KEYS, **OPTIONAL_SETTINGS_KEYS}.items():
        try:
            value = reader.read(root, SETTINGS_SECTION, key, kind)
        except reader.SettingsError as error:
            if key in OPTIONAL_SETTINGS_KEYS and str(error) == f"{reader.NAME}: setting {SETTINGS_SECTION}.{key} is missing":
                continue
            raise SettingRefused(key if f"{SETTINGS_SECTION}.{key}" in str(error) else reader.NAME)
        if not _is_acceptable(key, value, settings):
            raise SettingRefused(key)
        settings[key] = value
    return settings


def load_fingerprint_command(root: Path) -> str:
    """The command that records the fingerprints, or "" when the project has none; the reader is the one `load_settings` used."""
    spec = importlib.util.spec_from_file_location("workshop_settings", Path(__file__).resolve().parent / "workshop_settings.py")
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    try:
        value = reader.read(root, SETTINGS_SECTION, FINGERPRINT_KEY, str)
    except reader.SettingsError:
        raise SettingRefused(FINGERPRINT_KEY)
    if value and not _is_acceptable(FINGERPRINT_KEY, value, {}):
        raise SettingRefused(FINGERPRINT_KEY)
    return value


def expected_step_header(settings: dict) -> str:
    return f"{STEP_PREFIX_MARK}PREFIX=({settings['password_prefix']}); {STEP_PREFIX_MARK}NAMES=({' '.join(settings['password_variables'])})"


def step_header_matches(texte: str, settings: dict) -> bool:
    """Outside the block and the comments, the password names appear on one line only, before the block, the one built from the settings."""
    lines = texte.split("\n")
    start = next(i for i, line in enumerate(lines) if line.startswith(MARQUEUR_BLOC))
    body = next(i for i, line in enumerate(lines) if line.strip() == MARQUEUR_CORPS)
    found = [(i, line) for i, line in enumerate(lines) if not start <= i < body and STEP_PREFIX_MARK in line and not line.lstrip().startswith("#")]
    return len(found) == 1 and found[0][0] < start and found[0][1] == expected_step_header(settings)


# --- Lecture d'une ligne : mots, opérateurs, sous-commandes -----------------------------------------------------------------------------------

def _fin_parenthese(texte: str, debut: int) -> int:
    """Indice de la parenthèse fermante qui répond à celle de `debut - 1` (guillemets et apostrophes respectés), ou len(texte) si elle manque."""
    profondeur, i, apostrophe, guillemet = 1, debut, False, False
    while i < len(texte):
        c = texte[i]
        if c == "\\" and not apostrophe:
            i += 2
            continue
        if c == "'" and not guillemet:
            apostrophe = not apostrophe
        elif c == '"' and not apostrophe:
            guillemet = not guillemet
        elif not apostrophe and not guillemet:
            if c == "(":
                profondeur += 1
            elif c == ")":
                profondeur -= 1
                if profondeur == 0:
                    return i
        i += 1
    return len(texte)


def decouper(ligne: str):
    """(éléments, sous-commandes) d'une ligne : éléments = [("w", mot brut) | ("op", opérateur)] ; sous-commandes = les textes de $(…), `…`, <(…) et >(…) hors apostrophes."""
    elements, sous, mot, i, n = [], [], "", 0, len(ligne)
    apostrophe = guillemet = False

    def finir():
        nonlocal mot
        if mot != "":
            elements.append(("w", mot))
            mot = ""

    while i < n:
        c = ligne[i]
        if apostrophe:
            mot += c
            apostrophe = c != "'"
            i += 1
            continue
        if c == "\\":
            mot += ligne[i:i + 2]
            i += 2
            continue
        if c == "'" and not guillemet:
            apostrophe = True
            mot += c
            i += 1
            continue
        if c == '"':
            guillemet = not guillemet
            mot += c
            i += 1
            continue
        if c == "`":
            fin = ligne.find("`", i + 1)
            fin = n if fin < 0 else fin
            sous.append(ligne[i + 1:fin])
            mot += ligne[i:fin + 1]
            i = fin + 1
            continue
        if ligne.startswith("$(", i) or (not guillemet and ligne[i:i + 2] in ("<(", ">(")):
            fin = _fin_parenthese(ligne, i + 2)
            sous.append(ligne[i + 2:fin])
            mot += ligne[i:fin + 1]
            i = fin + 1
            continue
        if guillemet:
            mot += c
            i += 1
            continue
        if c == "#" and mot == "":
            break   # un commentaire
        if c in " \t":
            finir()
            i += 1
            continue
        if c in "|&;" and not (c == "&" and (ligne[i + 1:i + 2] == ">" or ligne[i - 1:i] in (">", "<"))):
            finir()
            double = ligne[i:i + 2]
            operateur = double if double in ("&&", "||", ";;") else c
            elements.append(("op", operateur))
            i += len(operateur)
            continue
        if c == "(" and mot.endswith("=") and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*\+?=", mot):   # une affectation de tableau : NOM=(a b c) est un seul mot
            fin = _fin_parenthese(ligne, i + 1)
            sous.extend(decouper(ligne[i + 1:fin])[1])
            mot += ligne[i:fin + 1]
            i = fin + 1
            continue
        if c in "()" and mot == "" :
            elements.append(("w", c))
            i += 1
            continue
        mot += c
        i += 1
    finir()
    return elements, sous


def _sans_guillemets(mot: str) -> str:
    return re.sub(r"^[\"']|[\"']$", "", mot).replace('"', "").replace("'", "")


def _cible_admise(cible: str) -> bool:
    cible = _sans_guillemets(cible)
    return cible == "/dev/null" or cible.startswith(("$ETAPE_DIR/", "${ETAPE_DIR}/"))


def _after_function_header(words: list) -> list:
    """What follows the header of a function in a simple command, else the words unchanged: a body written on the header line runs, so it is checked."""
    for i, word in enumerate(words):
        if FUNCTION_MARK.fullmatch(word):
            return words[i + 1:]
        if word == "(" and words[i + 1:i + 2] == [")"]:
            return words[i + 2:]
    if words[:1] == ["function"]:
        return words[words.index("{"):] if "{" in words else []
    return words


def _verifier_segment(mots: list, fonctions=frozenset()):
    """None si le segment est admis, sinon ("commande", mot) ou ("redirection", mot). La lecture des en-têtes de fonction ajoute des refus, elle n'en retire aucun."""
    return _check_reading(mots, fonctions, False) or _check_reading(mots, fonctions, True)


def _check_reading(mots: list, fonctions, headers: bool):
    """Une lecture du segment ; `headers` : ce qui suit un en-tête de fonction est lu comme une commande."""
    restants, i = [], 0
    while i < len(mots):
        m = mots[i]
        if DUPLICATION.match(m):
            i += 1
            continue
        r = REDIRECTION.match(m)
        if r:
            if r.group(2) in ("<<", "<<<"):
                return ("redirection", m)
            cible = r.group(3)
            i += 1
            if cible == "":
                if i >= len(mots):
                    return ("redirection", m)
                cible = mots[i]
                i += 1
            if r.group(2) != "<" and not _cible_admise(cible):
                return ("redirection", cible)
            continue
        restants.append(m)
        i += 1
    while True:
        body = _after_function_header(restants) if headers else restants   # before the keywords: « () { » is the header of an anonymous function
        if body != restants:
            restants = body
        elif restants and (AFFECTATION.match(restants[0]) or restants[0] in MOTS_CLES_DEBUT):
            restants = restants[1:]
        else:
            break
    if restants and re.fullmatch(r"[^()\s]*\)", restants[0]) and restants[0] != ")":   # motif d'un case : « a) » ou « *) »
        restants = restants[1:]
    if not restants:
        return None
    premier = restants[0]
    if premier in MOTS_CLES_SANS_COMMANDE or (not headers and premier.endswith("()")):
        return None
    if premier == "command":
        return None if restants[1:2] == ["-v"] else ("commande", premier)
    if premier == "git":
        return _verifier_git(restants[1:])
    return None if premier in MOTS_LIBRES or premier in fonctions else ("commande", premier)


def _verifier_git(args: list):
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-C" and i + 1 < len(args):
            i += 2
        elif a in GIT_OPTIONS_GENERALES:
            i += 1
        else:
            break
    if i >= len(args):
        return ("commande", "git")
    sous, suite = args[i], args[i + 1:]
    if any(a == "-o" or a == "--output" or a.startswith("--output=") for a in suite):
        return ("commande", "git")
    if sous in GIT_SOUS_COMMANDES or (sous == "worktree" and suite[:1] == ["list"]):
        return None
    return ("commande", "git")


def _segments(elements: list):
    """[(words, operator that follows or None)] of one logical line; inside [[ … ]], && and || do not separate commands."""
    segments, words, in_brackets = [], [], False
    for kind, value in elements:
        if kind == "w":
            if value == "[[":
                in_brackets = True
            elif value == "]]":
                in_brackets = False
        if kind == "op" and not (in_brackets and value in ("&&", "||")):
            segments.append((words, value))
            words = []
        else:
            words.append(value)
    segments.append((words, None))
    return segments


def verifier_ligne(ligne: str, fonctions=frozenset()):
    """None ou (genre, mot) pour une ligne logique : toutes les commandes simples, celles des sous-commandes comprises. `fonctions` : les noms que le corps définit lui-même."""
    elements, sous = decouper(ligne)
    for mots, _ in _segments(elements):
        refus = _verifier_segment(mots, fonctions)
        if refus:
            return refus
    for interieur in sous:
        refus = verifier_ligne(interieur, fonctions)
        if refus:
            return refus
    return None


# --- The admitted forms (#337): a closed list of shapes, everything else is refused -----------------------------------------------------------

class FormRefused(Exception):
    """(line number, offending text) of the first shape outside the admitted ones."""

    def __init__(self, line: int, word: str):
        super().__init__(line, word)
        self.line, self.word = line, word


REDIRECTION_OPERATOR = re.compile(r"&>>|&>|>>|>\||>&|<<<|<<|<&|<>|>|<")
CONTROL_OPERATOR = re.compile(r"&&|\|\||;;|;&|;\||\|&|&\||&!|;|&|\|")
ARRAY_HEAD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\[[^\]]*\])?\+?=")
PARAMETER_FLAG = re.compile(r"[@fFLUkvwqQP#oOnaiuM0]|[jsZ](.)(?:(?!\1).)*\1")   # flags without « e » (eval); j and s carry a delimited text
FUNCTION_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
# A switch of the dry run and the folder of the journal: a body only reads them, as « $NAME » or « ${NAME… ».
PROTECTED_NAME = re.compile(r"(?<![A-Za-z0-9_])(?:A_BLANC|ETAPE_DIR)(?![A-Za-z0-9_])")
READ_PREFIX = re.compile(r"\$(?:#|\{(?:\([^)]*\))?[#=^]*)?$")
ASSIGNING_EXPANSION = re.compile(r"[#+^=~]*(?:[A-Za-z0-9_]+|\$\{[^}]*\})(?:\[[^\]]*\])?(?:::=|:=|=)")
GLOB_SUBSTITUTION = re.compile(r"\$(?:\{(?:\([^)]*\))?)?[#+^=]*~")
HIDDEN_SUBSTITUTION = re.compile(r"'[^']*\[[^\]']*(?:\$\(|`)[^']*'")   # an arithmetic subscript runs what it holds
SPECIAL_TABLES = re.compile(r"(?:functions|aliases|galiases|saliases|commands)\b")
LOCAL_ARGUMENT = re.compile(r"[-+][A-Za-z]+|[A-Za-z_][A-Za-z0-9_]*(?:\+?=.*)?", re.S)
WRITING_OPTION = re.compile(r"-[A-Za-z]*v")   # print -v NAME, printf -v NAME
CONDITIONAL_OPERATORS = frozenset({"&&", "||", "|", "|&"})
SUBSHELL_OPERATORS = frozenset({"|", "|&", "&", "&|", "&!"})
END_OF_BODY = float("inf")
REFUSED_WORDS = frozenset({"always", "repeat", "select", "foreach", "coproc", "end", "nocorrect"})


def _check_flags(text: str, start: int, line: int) -> None:
    """« ${(…)… » : the flags between the parentheses hold no « e »."""
    if not text.startswith("${(", start):
        return
    i = start + 3
    while i < len(text) and text[i] != ")":
        flag = PARAMETER_FLAG.match(text, i)
        if not flag:
            raise FormRefused(line, text[start:i + 1])
        i = flag.end()


def _closing_brace(text: str, start: int) -> int:
    """Index of the « } » answering the « ${ » opened at `start`, or -1."""
    depth, i, single, double = 0, start + 1, False, False
    while i < len(text):
        c = text[i]
        if c == "\\" and not single:
            i += 2
            continue
        if c == "'" and not double:
            single = not single
        elif c == '"' and not single:
            double = not double
        elif not single and not double:
            depth += {"{": 1, "}": -1}.get(c, 0)
            if depth == 0:
                return i
        i += 1
    return -1


def _expansion(text: str, i: int, line: int, subs: list, quoted: bool):
    """The end (excluded) of the substitution or expansion starting at `i`, or None; the commands it holds are added to `subs`."""
    if text[i] == "`":
        end = text.find("`", i + 1)
        if end < 0 or "\\" in text[i + 1:end]:   # nested backticks: zsh does not close where this reader does
            raise FormRefused(line, "`")
        subs.append((line, text[i + 1:end]))
        return end + 1
    if text.startswith(("$((", "${"), i) and quoted:
        # Between quotes zsh reads an apostrophe as a character, the two closing searches as a quote: refused.
        end = _fin_parenthese(text, i + 2) if text[i + 1] == "(" else _closing_brace(text, i)
        if "'" in re.sub(r'\\.|"(?:\\.|[^"\\])*"', "", text[i:end + 1]):   # between nested quotes both read it alike
            raise FormRefused(line, "'")
    if text.startswith("$((", i):
        end = _fin_parenthese(text, i + 2)
        if end >= len(text):
            raise FormRefused(line, "$((")
        _scan_text(text[i + 3:end - 1], line, subs)
        return end + 1
    if text.startswith("$(", i) or (not quoted and text[i:i + 2] in ("<(", ">(")):
        end = _fin_parenthese(text, i + 2)
        if end >= len(text):
            raise FormRefused(line, text[i:i + 2])
        subs.append((line, text[i + 2:end]))
        return end + 1
    if text.startswith("${", i):
        end = _closing_brace(text, i)
        if end < 0:
            raise FormRefused(line, "${")
        _check_flags(text, i, line)
        inner = i + 2
        if text.startswith("(", inner):
            inner = text.index(")", inner) + 1
        if ASSIGNING_EXPANSION.match(text, inner):
            raise FormRefused(line, text[i:end + 1])
        _scan_text(text[inner:end], line, subs, parentheses=quoted)
        return end + 1
    return None


def _scan_text(text: str, line: int, subs: list, parentheses: bool = True) -> None:
    """The inside of an expansion: its substitutions are read; outside quotes, a bare parenthesis is refused unless `parentheses`."""
    i, single, double = 0, False, False
    while i < len(text):
        c = text[i]
        if single:
            single = c != "'"
            i += 1
            continue
        if c == "\\":
            i += 2
            continue
        end = _expansion(text, i, line, subs, double)
        if end is not None:
            i = end
            continue
        if c == "'" and not double:
            single = True
        elif c == '"':
            double = not double
        elif c in "()" and not double and not parentheses:
            raise FormRefused(line, c)
        i += 1


def _tokens(lines: list, first: int):
    """([(kind, text, line, glued)], [(line, inner command text, index of the token that holds it)]): kinds are word, op, redirection, "(", ")" and newline."""
    tokens, subs = [], []
    owned = []   # one token index per entry of `subs`

    def own():
        owned.extend([len(tokens)] * (len(subs) - len(owned)))

    for number, text in enumerate(lines, first):
        word, i, glued, continued = "", 0, False, False
        single = double = False

        def finish():
            nonlocal word
            own()
            if word:
                tokens.append(("word", word, number, True))
                word = ""

        while i < len(text):
            c = text[i]
            if single:
                word += c
                single = c != "'"
                i += 1
                continue
            if c == "\\":
                if i + 1 == len(text):
                    continued = True
                else:
                    word += text[i:i + 2]
                i += 2
                continue
            end = _expansion(text, i, number, subs, double)
            if end is not None:
                word += text[i:end]
                i = end
                continue
            if c == '"':
                double = not double
                word += c
            elif double:
                word += c
            elif text.startswith("$'", i):
                raise FormRefused(number, "$'")
            elif c == "'":
                single = True
                word += c
            elif c in " \t":
                finish()
            elif c == "#" and not word:
                if text.endswith("\\"):
                    raise FormRefused(number, "\\")
                break
            elif c == "(" and ARRAY_HEAD.fullmatch(word):
                end = _fin_parenthese(text, i + 1)
                if end >= len(text):
                    raise FormRefused(number, word + "(")
                inner, inner_subs = _tokens([text[i + 1:end]], number)
                if any(kind not in ("word", "newline") for kind, *_ in inner):
                    raise FormRefused(number, word + "(")
                subs.extend((line, command) for line, command, _ in inner_subs)
                word += text[i:end + 1]
                i = end + 1
                continue
            elif c in "()":
                glued = bool(word) or (i > 0 and text[i - 1] not in " \t")
                finish()
                tokens.append((c, c, number, glued))
            elif (operator := REDIRECTION_OPERATOR.match(text, i)):
                if word.isdigit():
                    word = ""
                finish()
                tokens.append(("redirection", operator.group(), number, False))
                i = operator.end()
                continue
            elif (operator := CONTROL_OPERATOR.match(text, i)):
                finish()
                tokens.append(("op", operator.group(), number, False))
                i = operator.end()
                continue
            else:
                word += c
            i += 1
        if single or double:
            raise FormRefused(number, "'" if single else '"')
        # A continued line joins the next one; an even number of final backslashes is read otherwise by the checks above: refused.
        if not continued and text.endswith("\\"):
            raise FormRefused(number, "\\")
        if continued and word and text[-2] not in " \t":   # zsh joins the two halves of the word
            raise FormRefused(number, word + "\\")
        finish()
        if not continued:
            tokens.append(("newline", "", number, False))
    return tokens, [(line, command, index) for (line, command), index in zip(subs, owned)]


def _unbalanced_braces(word: str) -> bool:
    """A brace outside quotes and expansions without its pair: zsh reads it as the end or the start of a group."""
    bare = re.sub(r"\\.|'[^']*'|\"(?:\\.|[^\"\\])*\"", "", word)
    while (inner := re.sub(r"\{[^{}]*\}", "", bare)) != bare:
        bare = inner
    return "{" in bare or "}" in bare


class _FormReader:
    """Reads the tokens of a body and refuses the first shape that is not admitted."""

    def __init__(self, tokens: list, functions: frozenset):
        self.tokens, self.functions, self.i = tokens, functions, 0
        self.stack = []   # [kind, state, line, word] ; a function body adds (name, first token, at the top level)
        self.calls = []   # (name, token index, line) of every call of a function of the body
        self.definitions = []   # (name, first token, last token, defined for what follows)
        self.header = None

    def at(self, offset: int = 0):
        j = self.i + offset
        return self.tokens[j] if j < len(self.tokens) else ("newline", "", self.tokens[-1][2] if self.tokens else 0, False)

    def refuse(self, token=None):
        _, text, line, _ = token or self.at()
        raise FormRefused(line, text or "end of line")

    def top(self, *kinds):
        return bool(self.stack) and self.stack[-1][0] in kinds

    def close(self, *kinds):
        if not self.top(*kinds):
            self.refuse()
        entry = self.stack.pop()
        closer = self.i
        self.i += 1
        self.after_closing()
        if len(entry) > 4:
            name, start, top = entry[4]
            self.definitions.append((name, start, closer, top and self.at()[1] not in SUBSHELL_OPERATORS))

    def after_closing(self):
        """After a closer only an operator, a redirection (with its target), another closer or the end of the line."""
        while self.at()[0] == "redirection":
            self.redirection()
        kind, text, _, _ = self.at()
        if not (kind in ("op", "newline", ")") or (kind == "word" and text == "}")):
            self.refuse()

    def read(self):
        start = True   # command position
        while self.i < len(self.tokens):
            if self.top("case") and self.stack[-1][1] == "pattern":
                self.pattern()
                start = True
                continue
            kind, text, line, glued = self.at()
            if kind == "newline":
                start = True
                self.i += 1
            elif kind == "op":
                if text in (";;", ";&", ";|"):
                    if not self.top("case"):
                        self.refuse()
                    self.stack[-1][1] = "pattern"
                start = True
                self.i += 1
            elif kind == "redirection":
                self.redirection()
            elif kind == "(":
                if not start or (self.at(1)[0] == "(" and self.at(1)[3]):
                    self.refuse()
                self.stack.append(["(", "", line, text])
                self.i += 1
            elif kind == ")":
                self.close("(")
                start = False
            elif text == "}":
                self.close("{")
                start = False
            elif start:
                start = self.command()
            else:
                if text == "{" or _unbalanced_braces(text):
                    self.refuse()
                self.i += 1
        if self.stack:
            _, _, line, word = self.stack[-1]
            raise FormRefused(line, word)

    def redirection(self) -> None:
        """An operator and its target: an input, a duplication of descriptors, /dev/null or a path under $ETAPE_DIR."""
        _, operator, line, _ = self.at()
        self.i += 1
        kind, target, _, _ = self.at()
        if kind != "word":
            self.refuse()
        self.i += 1
        if operator == "<" or (operator in (">&", "<&") and re.fullmatch(r"[0-9]+|-", target)):
            return
        if operator in ("<<", "<<<", "<>") or not _cible_admise(target) or ".." in re.sub(r"[\"'\\]", "", target):
            raise RedirectionRefused(line, target)

    def arguments(self) -> list:
        """The words of the simple command that starts here, redirections left out; nothing is consumed."""
        words, j = [], self.i
        while j < len(self.tokens) and self.tokens[j][0] in ("word", "redirection") and self.tokens[j][1] != "}":
            if self.tokens[j][0] == "redirection":
                j += 2
                continue
            words.append(self.tokens[j][1])
            j += 1
        return words

    def check_command(self) -> None:
        """Every simple command, wherever it stands: the closed list, git, « command -v » or a function of the body."""
        line = self.at()[2]
        name, *args = self.arguments()
        if name == "command":
            refused = args[:1] != ["-v"]
        elif name == "git":
            refused = _verifier_git(args) is not None
        else:
            refused = name not in MOTS_LIBRES and name not in self.functions
        if refused:
            raise CommandRefused(line, name)
        if name in self.functions or name == "play_steps":
            self.calls.append((name, self.i, line))
        if name == "local" and not all(LOCAL_ARGUMENT.fullmatch(arg) for arg in args):
            raise FormRefused(line, name)
        if name in ("print", "printf"):
            for arg in args:
                option = re.sub(r"[\"'\\]", "", arg)
                if option in ("-", "--"):
                    break
                if WRITING_OPTION.match(option):
                    raise FormRefused(line, f"{name} {option}")

    def command(self) -> bool:
        """A word at command position; True when a command is still expected."""
        _, text, line, _ = self.at()
        if text in REFUSED_WORDS:
            self.refuse()
        if self.function_header():
            return True
        if text in ("if", "while", "until"):
            self.stack.append([text, "condition", line, text])
        elif text in ("then", "elif", "else", "do"):
            kinds, states, state = {"then": (("if",), ("condition",), "body"), "elif": (("if",), ("body",), "condition"),
                                    "else": (("if",), ("body",), "else"), "do": (("while", "until"), ("condition",), "body")}[text]
            if not self.top(*kinds) or self.stack[-1][1] not in states:
                self.refuse()
            self.stack[-1][1] = state
        elif text in ("fi", "done"):
            if not self.stack or self.stack[-1][1] == "condition":
                self.refuse()
            self.close(*(("if",) if text == "fi" else ("while", "until", "for")))
            return False
        elif text == "esac":
            self.close("case")
            return False
        elif text == "{":
            self.stack.append(["{", "", line, text, *([self.header] if self.header else [])])
            self.header = None
        elif text == "[[":
            self.condition()
            return False
        elif text == "for":
            self.loop()
            return True
        elif text == "case":
            if self.at(1)[0] != "word" or self.at(2)[:2] != ("word", "in"):
                self.refuse()
            self.stack.append(["case", "pattern", line, text])
            self.i += 3
            return True
        elif text == "function" or _unbalanced_braces(text):
            self.refuse()
        elif AFFECTATION.match(text):
            if SPECIAL_TABLES.match(text):
                raise CommandRefused(line, text)
        elif text not in ("!", "time"):
            self.check_command()
            self.i += 1
            return False
        self.i += 1
        return True

    def function_header(self) -> bool:
        """« name() { », « name () { », « function name { » at the head of a line: reads the header up to the « { »."""
        _, text, _, _ = self.at()
        named = text == "function"
        name = 1 if named else 0
        parentheses = self.at(name + 1)[0] == "(" and self.at(name + 2)[0] == ")"
        if not (named or parentheses):
            return False
        brace = name + (3 if parentheses else 1)
        at_head = self.i == 0 or self.tokens[self.i - 1][0] == "newline"
        if not (at_head and self.at(name)[0] == "word" and FUNCTION_NAME.fullmatch(self.at(name)[1]) and self.at(brace)[:2] == ("word", "{")):
            self.refuse()
        before = next((token[1] for token in reversed(self.tokens[:self.i]) if token[0] != "newline"), "")
        self.header = (self.at(name)[1], self.i, not self.stack and before not in CONDITIONAL_OPERATORS)
        self.i += brace
        return True

    def loop(self):
        """« for name in words » then « do », nothing else."""
        line = self.at()[2]
        if not (self.at(1)[0] == "word" and FUNCTION_NAME.fullmatch(self.at(1)[1]) and self.at(2)[:2] == ("word", "in")):
            self.refuse()
        self.i += 3
        while self.at()[0] == "word":
            if self.at()[1] in ("{", "}"):
                self.refuse()
            self.i += 1
        if self.at()[0] != "newline" and self.at()[:2] != ("op", ";"):
            self.refuse()
        while self.at()[0] == "newline" or self.at()[:2] == ("op", ";"):
            if self.i >= len(self.tokens):
                break
            self.i += 1
        if self.at()[:2] != ("word", "do"):
            self.refuse()
        self.stack.append(["for", "body", line, "for"])
        self.i += 1

    def condition(self):
        """« [[ … ]] » : grouping parentheses stand alone; nothing but an operator, a redirection or a closer follows."""
        opening = self.at()
        self.i += 1
        while self.at()[:2] != ("word", "]]"):
            kind, _, _, glued = self.at()
            if self.i >= len(self.tokens):
                self.refuse(opening)
            if kind == "(" and glued and self.at(-1)[0] == "word":
                self.refuse()
            self.i += 1
        self.i += 1
        self.after_closing()

    def pattern(self):
        """A case pattern up to its « ) », then the first command of the arm, checked like any command; or « esac »."""
        while self.at()[0] == "newline" and self.i < len(self.tokens):
            self.i += 1
        if self.i >= len(self.tokens):
            raise FormRefused(self.stack[-1][2], "case")
        if self.at()[:2] == ("word", "esac"):
            self.close("case")
            return
        if self.at()[0] == "(":
            self.i += 1
        while True:
            if self.at()[0] != "word":
                self.refuse()
            self.i += 1
            if self.at()[:2] != ("op", "|"):
                break
            self.i += 1
        if self.at()[0] != ")":
            self.refuse()
        self.i += 1
        self.stack[-1][1] = "arm"   # the commands of the arm are read like any other


class CommandRefused(FormRefused):
    """A command outside the closed list, or a function called before its definition."""


class RedirectionRefused(FormRefused):
    """A redirection whose target is not admitted."""


def _check_protected(tokens: list) -> None:
    """A word that writes A_BLANC or ETAPE_DIR, or that would run a command hidden in a value."""
    for kind, text, line, _ in tokens:
        if kind != "word":
            continue
        if GLOB_SUBSTITUTION.search(text) or HIDDEN_SUBSTITUTION.search(text):
            raise FormRefused(line, text)
        for found in PROTECTED_NAME.finditer(text):
            if not READ_PREFIX.search(text, 0, found.start()):
                raise FormRefused(line, text)


def _check_call_order(definitions: list, calls: list, steps: list) -> None:
    """A function is called only once it is defined at the top level, with everything it calls; `avant_fin` runs at any exit after its definition."""
    defined = {}
    for name, _, end, top in definitions:
        if top:
            defined[name] = min(end, defined.get(name, end))
    inside, outside = {}, []
    for name, position, line in calls:
        holders = [holder for holder, start, end, _ in definitions if start <= position <= end]
        for holder in holders:
            inside.setdefault(holder, set()).add((name, line))
        if not holders:
            outside.append((name, position, line))
        elif name != "play_steps" and name not in defined and name not in MOTS_LIBRES:
            raise CommandRefused(line, name)
    outside += [("avant_fin", end + 1, 0) for name, _, end, _ in definitions if name == "avant_fin"]
    for called, position, line in outside:
        pending, seen = [(step, line) for step in steps] if called == "play_steps" else [(called, line)], set()
        while pending:
            name, where = pending.pop()
            if name in seen or name == "play_steps":
                continue
            seen.add(name)
            if defined.get(name, END_OF_BODY) >= position:
                if name in MOTS_LIBRES:   # « sortir » of the block, or a plain read, until the body redefines it
                    continue
                raise CommandRefused(where, name)
            pending.extend(inside.get(name, ()))


def check_forms(lines: list, first: int = 1):
    """None, or (kind, line number, word) of the first refusal: kind « forme », « commande » or « redirection ». The reader decides by itself,
    whatever `verifier_corps` read."""
    functions = frozenset(m.group(1) or m.group(2) for m in (DEFINITION.match(line) for line in lines) if m)
    steps = [name for line in lines if (match := STEP_LIST_LINE.fullmatch(line)) for name in match.group(1).split()]
    try:
        tokens, subs = _tokens(lines, first)
        _check_protected(tokens)
        reader = _FormReader(tokens, functions)
        reader.read()
        calls = reader.calls
        pending = [(number, text, index) for number, text, index in subs]
        while pending:
            number, text, position = pending.pop(0)
            tokens, inner = _tokens([text], number)
            _check_protected(tokens)
            sub_reader = _FormReader(tokens, functions)
            sub_reader.read()
            calls += [(name, position, line) for name, _, line in sub_reader.calls]
            pending.extend((line, command, position) for line, command, _ in inner)
        _check_call_order(reader.definitions, calls, steps)
    except CommandRefused as refusal:
        return ("commande", refusal.line, refusal.word)
    except RedirectionRefused as refusal:
        return ("redirection", refusal.line, refusal.word)
    except FormRefused as refusal:
        return ("forme", refusal.line, refusal.word)
    return None


def corps_du_script(texte: str):
    """(lignes du corps, numéro de la première) après la ligne « CORPS DU FICHIER », ou None."""
    lignes = texte.split("\n")
    for i, ligne in enumerate(lignes):
        if ligne.strip() == MARQUEUR_CORPS:
            return lignes[i + 1:], i + 2
    return None


def verifier_corps(lignes: list, premiere: int = 1):
    """None, ou (genre, numéro de ligne, mot) de la première commande ou redirection refusée hors de la liste fermée. Une ligne qui finit par « \\ » est jointe à la suivante."""
    fonctions = frozenset(m.group(1) or m.group(2) for m in (DEFINITION.match(ligne) for ligne in lignes) if m)   # les fonctions du corps : leurs lignes sont vérifiées comme les autres
    i = 0
    while i < len(lignes):
        debut, logique = i, lignes[i]
        while logique.endswith("\\") and i + 1 < len(lignes):
            i += 1
            logique = logique[:-1] + " " + lignes[i]
        refus = verifier_ligne(logique, fonctions)
        if refus:
            return (refus[0], premiere + debut, refus[1])
        i += 1
    return None


def bloc_du_gabarit(texte: str):
    """Les lignes du début du bloc à la ligne « CORPS DU FICHIER » (exclue), ou None."""
    lignes = texte.split("\n")
    debut = next((i for i, ligne in enumerate(lignes) if ligne.startswith(MARQUEUR_BLOC)), None)
    fin = next((i for i, ligne in enumerate(lignes) if ligne.strip() == MARQUEUR_CORPS), None)
    return None if debut is None or fin is None or fin < debut else lignes[debut:fin]


def bloc_conforme(texte: str) -> bool:
    """Le bloc du geste est celui du gabarit suivi, et le corps ne redéfinit aucune de ses fonctions."""
    try:
        attendu = bloc_du_gabarit(GABARIT.read_text(encoding="utf-8"))
    except (OSError, UnicodeError):
        return False
    if attendu is None or bloc_du_gabarit(texte) != attendu:
        return False
    lignes = _lignes_logiques(*corps_du_script(texte))
    return not any(REDEFINITION.search(ligne) for _, ligne in lignes if not ligne.lstrip().startswith("#"))


# --- La liste des étapes : décisions pures sur le corps --------------------------------------------------------------------------------------

class StepListRefused(Exception):
    """A list of steps that cannot be trusted: the text is the reason printed."""


def _words(line: str) -> list:
    """The simple commands of a logical line, each a list of unquoted words; those of the sub-commands follow. Comments are dropped."""
    elements, inner = decouper(line)
    commands, current = [], []
    for kind, value in elements:
        if kind == "op":
            commands.append(current)
            current = []
        else:
            current.append(_sans_guillemets(value))
    commands.append(current)
    for text in inner:
        commands.extend(_words(text))
    return [command for command in commands if command]


def step_list(lines: list):
    """The names of `STEPS=(…)`, or None when the body never writes STEPS. One assignment, on one line, at the start of the line."""
    writes = [line for _, line in lines if not line.lstrip().startswith("#") and STEP_LIST_WRITE.search(line)]
    if not writes:
        return None
    match = STEP_LIST_LINE.fullmatch(writes[0]) if len(writes) == 1 else None
    if match is None:
        raise StepListRefused("unreadable list")
    names = match.group(1).split()
    if not names:
        raise StepListRefused("empty list")
    for name in names:
        if not STEP_NAME.fullmatch(name):
            raise StepListRefused("unreadable list")
        if names.count(name) > 1:
            raise StepListRefused(f"duplicate name: {name}")
    return names


def functions_of(lines: list) -> dict:
    """{name: [definitions]}; a definition is (first index, last index, [lines inside its braces])."""
    found, i = {}, 0
    while i < len(lines):
        header = FUNCTION_HEADER.match(lines[i][1])
        if not header:
            i += 1
            continue
        name = header.group(1) or header.group(2)
        start, depth, inside, text = i, 0, [], lines[i][1][header.end():]
        while True:
            depth += sum(1 if word == "{" else -1 if word == "}" else 0 for kind, word in decouper(text)[0] if kind == "w")
            if depth <= 0:
                break
            inside.append(text)
            i += 1
            if i >= len(lines):
                raise StepListRefused(f"unreadable function: {name}")
            text = lines[i][1]
        inside.append(text[:text.rfind("}")])
        inside[0] = inside[0].lstrip()[1:] if inside[0].lstrip().startswith("{") else inside[0]
        found.setdefault(name, []).append((start, i, inside))
        i += 1
    return found


def _check_steps_functions(names: list, functions: dict) -> None:
    for name in names:
        definitions = functions.get(name, [])
        if not definitions:
            raise StepListRefused(f"step without a function: {name}")
        if len(definitions) > 1:
            raise StepListRefused(f"step function defined twice: {name}")
        if any("A_BLANC" in word for line in definitions[0][2] for command in _words(line) for word in command):
            raise StepListRefused(f"dry run tested inside the step {name}")


def _calls(line: str, command: list) -> int:
    """How many simple commands of the line hold the words of `command` in a row; the first word may be written with a folder before it."""
    size = len(command)
    return sum(1 for words in _words(line) if any(
        (words[i] == command[0] or words[i].endswith("/" + command[0])) and words[i + 1:i + size] == command[1:] for i in range(len(words) - size + 1)))


def _command_words(words: list, headers: bool = True) -> list:
    """A simple command from its name on: keywords, assignments, redirections, case patterns, function headers (when `headers`) and prefixes dropped."""
    while words:
        first, redirection = words[0], REDIRECTION.match(words[0])
        body = _after_function_header(words) if headers else words
        if body != words:
            words = body
        elif redirection:
            words = words[1 if redirection.group(3) else 2:]
        elif AFFECTATION.match(first) or first in MOTS_CLES_DEBUT or first in PREFIX_WORDS:
            words = words[1:]
        elif first == "case":
            words = words[words.index("in") + 1:] if "in" in words else []
            words = words[2:] if words[1:2] == [")"] else words
        elif len(words) > 1 and first.endswith(")") and "(" not in first:
            words = words[1:]
        else:
            break
    return words


def _called_name(words: list, headers: bool = True) -> str:
    """The name of the function or command a simple command runs, through `faire` too."""
    words = _command_words(words, headers)
    while words[:1] == ["faire"]:
        words = _command_words(words[1:], headers)
    return words[0].rstrip(")") if words else ""


def _short_form_bodies(words: list) -> list:
    """The command and what may be run after its condition or list in a short form of zsh: after `{`, `]]`, and the `)` that ends a condition or a list."""
    opened = any(word in SHORT_FORM_WORDS for word in words[:2])
    return [words] + [words[i + 1:] for i, word in enumerate(words) if word in ("{", "]]") or (opened and word.endswith(")"))]


def _check_step_calls(names: list, lines: list) -> None:
    """A step function is run by `play_steps` alone: any other call, wherever it is written, is refused."""
    for _, line in lines:
        if line.lstrip().startswith("#"):
            continue
        header = FUNCTION_HEADER.match(line)
        for command in _words(line[header.end():] if header else line):
            for body in _short_form_bodies(command):
                for name in (_called_name(body), _called_name(body, False)):   # read both ways: `record "()"` is a call, not a header
                    if name in names:
                        raise StepListRefused(f"step called outside the loop: {name}")


def _follow_blocks(elements: list, open_blocks: list) -> None:
    """Push and pop, in `open_blocks`, the word that closes each block, subshell and brace opened by a logical line."""
    command_position, previous = True, ""
    for kind, word in elements:
        if kind == "op":
            command_position = True
            continue
        if command_position:
            if word in BLOCK_CLOSERS:
                open_blocks.append(BLOCK_CLOSERS[word])
                command_position = word in ("if", "while", "until")
            elif word == "(":
                open_blocks.append(")")
            elif word not in MOTS_CLES_DEBUT and word not in BLOCK_CLOSERS.values():
                command_position = False
        closes_subshell = open_blocks[-1:] == [")"] and word.endswith(")") and "(" not in word and previous != "("
        if word == "{":
            open_blocks.append("}")
        elif closes_subshell or (word in ("}", "fi", "done", "esac", "end") and open_blocks[-1:] == [word]):
            open_blocks.pop()
        previous = word


def _leaves_command_open(elements: list) -> bool:
    """True when the next line belongs to the command of this one: a trailing `&&`, `||` or pipe, or a function header without its body."""
    values = [value for _, value in elements]
    if elements[-1][0] == "op":
        return values[-1] in ("&&", "||", "|") or values[-2:] == ["|", "&"]
    return values[-1].endswith("()") or values[-2:] == ["(", ")"] or (values[0] == "function" and "{" not in values)


def _loop_line(lines: list):
    """The index of the one `play_steps`, or None when it is never named (the trial is then red). Any other line that names it is refused."""
    open_blocks, continued, named, alone = [], False, [], None
    for index, (_, line) in enumerate(lines):
        elements = decouper(line)[0]
        if not elements:
            continue
        here = any("play_steps" in word for command in _words(line) for word in command)   # comments are not words
        if here:
            named.append(index)
        if here and not open_blocks and not continued and re.fullmatch(r"play_steps\s*(#.*)?", line):
            alone = index
        _follow_blocks(elements, open_blocks)
        continued = _leaves_command_open(elements)
    if named and named != [alone]:
        raise StepListRefused("play_steps is not alone at the start of a line, once, outside a condition, loop, function or pipe")
    return alone


def _outside_steps(names: list, functions: dict, lines: list) -> list:
    """The numbers of the lines that call `faire` outside the step functions: the trial may skip them without a word."""
    inside = {i for name in names for i in range(functions[name][0][0], functions[name][0][1] + 1)}
    return [number for i, (number, line) in enumerate(lines)
            if i not in inside and any(_command_words(command)[:1] == ["faire"] for command in _words(line))]


def _check_fingerprints(names: list, functions: dict, lines: list, command: list, loop) -> None:
    """The recording, when the body calls it: once, alone in the last step, and nothing after the loop but `sortir`."""
    total = sum(_calls(line, command) for _, line in lines)
    if not total:
        return
    if any(_calls(line, command) for _, _, inside in functions.get(END_HOOK, []) for line in inside):
        raise StepListRefused(f"fingerprints in {END_HOOK}")
    if total > 1:
        raise StepListRefused(f"fingerprints called {total} times")
    inside = [line for line in functions[names[-1]][0][2] if _words(line)]
    if not any(_calls(line, command) for line in inside):
        raise StepListRefused("fingerprints outside the last step")
    words = _words(inside[0])
    if len(inside) != 1 or len(words) != 1 or words[0][0] != "faire":
        raise StepListRefused("fingerprints not alone in the last step")
    if loop is None:
        return   # never played: the trial is red
    for number, line in lines[loop + 1:]:
        after = _words(line)
        if after and not (len(after) == 1 and after[0][0] == "sortir" and len(after[0]) == 2):
            raise StepListRefused(f"command after the loop, line {number}")


def check_steps(body: tuple, root: Path):
    """(declared names, numbers of the `faire` lines outside the steps), (None, []) without a list; StepListRefused or SettingRefused otherwise."""
    lines = _lignes_logiques(*body)
    names = step_list(lines)
    if names is None:
        return None, []
    command = load_fingerprint_command(root).split()
    functions = functions_of(lines)
    _check_steps_functions(names, functions)
    _check_step_calls(names, lines)
    loop = _loop_line(lines)
    if command:
        _check_fingerprints(names, functions, lines, command, loop)
    return names, _outside_steps(names, functions, lines)


def steps_verdict(names, output: str, code: int):
    """(line about the list, red line or None): every declared step started, in the declared order."""
    if names is None:
        return "list: absent", None
    played = PLAYED_STEP.findall(output)
    if played != names:
        return None, None if code else f"simulation : rouge (étapes jouées : {', '.join(played) or 'aucune'} ; liste : {', '.join(names)})"
    return f"list: {len(names)} step(s) played in order", None


# --- Writes to main: the finish lock and a named commit --------------------------------------------------------------------------------------

def _without_redirections(words: list) -> list:
    kept, i = [], 0
    while i < len(words):
        redirection = REDIRECTION.match(words[i])
        if redirection:
            i += 1 if redirection.group(3) else 2
            continue
        if not DUPLICATION.match(words[i]):
            kept.append(words[i])
        i += 1
    return kept


def _words_from_command(words: list) -> list:
    """The words from the command name on: assignments, keywords, a definition header and a case pattern dropped."""
    while words and (AFFECTATION.match(words[0]) or words[0] in MOTS_CLES_DEBUT or words[0].endswith(")")):
        words = words[1:]
    return words


def _quoted_text(word: str) -> str:
    """The text a shell receives from a word, piece by piece: single, double and $'…' quotes, and escapes outside quotes. Substitutions are
    copied as written. Of the escapes of $'…', \\n separates commands and those of \\ and quotes are removed; the others stay."""
    text, i, double = "", 0, False
    while i < len(word):
        char, following = word[i], word[i + 1:i + 2]
        if char == "\\":
            text += following if not double or following in ("\\", '"', "$", "\x60") else char + following
            i += 2
        elif char == '"':
            double = not double
            i += 1
        elif char == "\x60" or word.startswith("$(", i):
            end = word.find("\x60", i + 1) if char == "\x60" else _fin_parenthese(word, i + 2)
            end = len(word) if end < 0 else end
            text += word[i:end + 1]
            i = end + 1
        elif not double and char == "'":
            end = word.find("'", i + 1)
            end = len(word) if end < 0 else end
            text += word[i + 1:end]
            i = end + 1
        elif not double and char == "$" and following == "'":
            i += 2
            while i < len(word) and word[i] != "'":
                if word[i] == "\\":
                    escaped = word[i + 1:i + 2]
                    text += ";" if escaped == "n" else escaped if escaped in ("\\", "'", '"') else "\\" + escaped
                    i += 2
                else:
                    text += word[i]
                    i += 1
            i += 1
        else:
            text += char
            i += 1
    return text


def _segment_git_calls(words: list, relays: frozenset, acting: bool) -> list:
    """The git calls of one simple command: after `faire`, or passed to a function of the body, which may relay them to `faire`."""
    words = _without_redirections(words)
    inner = decouper(" ".join(words))[1]
    calls = [call for text in inner for call in _git_calls(text, relays, acting)]
    if not acting:
        command = _words_from_command(words)
        if command and command[0] in relays:
            words = command[1:]
        elif "faire" in words:
            words = words[words.index("faire") + 1:]
        else:
            return calls
    command = _words_from_command(words)
    if command and _sans_guillemets(command[0]) in FILE_COMMANDS:
        return calls
    for i, word in enumerate(words):
        bare = _sans_guillemets(word)
        if bare.rsplit("/", 1)[-1] == "git":
            rest = words[i + 1:]
            while rest and rest[0].startswith("-"):
                rest = rest[2 if rest[0] in GIT_VALUE_OPTIONS else 1:]
            if rest:
                calls.append((_sans_guillemets(rest[0]), [_sans_guillemets(a) for a in rest[1:]]))
            break
        ansi = word.startswith("$'")   # ${'…'} quoting: its \n separates commands; other escapes are not decoded
        if (ansi or word[:1] in "\"'") and "git" in bare and any(INLINE_SCRIPT_OPTION.fullmatch(w) for w in words[:i]):
            calls.extend(_git_calls(_quoted_text(word), relays, True))
    return calls


def _git_calls(line: str, relays: frozenset = frozenset(), acting: bool = False) -> list:
    """[(subcommand, arguments)] of every git call of this line, substitutions and `sh -c` / `eval` texts included."""
    return [call for words, _ in _segments(decouper(line)[0]) for call in _segment_git_calls(words, relays, acting)]


def _literal_value(name: str, lines: list):
    """The literal value of a variable that the body sets once, and nowhere else; None when it cannot be proved."""
    code = [line for line in lines if not line.lstrip().startswith("#")]
    if any(re.search(rf"(?:\b(?:read|for|getopts|unset)\b[^;&|]*|-v\s+)\b{name}\b|\$\{{(?:\([^)]*\))?{name}:{{0,2}}=", line) for line in code):
        return None
    setters = [line for line in code if re.search(rf"(?<![\w$\{{]){name}\+?=", line)]
    if len(setters) != 1:
        return None
    value = re.fullmatch(rf"{name}=(.*)", setters[0])
    return _valeur_litterale(value.group(1)) if value else None


def _expand_ref(text: str, lines: list) -> str:
    """`text` with every variable replaced that holds a plain literal reference name; the others stay."""
    def value(match):
        found = _literal_value(match.group(1) or match.group(2), lines)
        return found if found and PLAIN_REF.fullmatch(found) else match.group(0)

    return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)", value, text)


def _split_refspec(refspec: str):
    """(source, colon, destination), cut at the last ":" outside ${…}, $(…) and backquotes; without one, colon is ""."""
    cut, depth, quoted = -1, 0, False
    for i, char in enumerate(refspec):
        if char == "\x60":
            quoted = not quoted
        elif char in "{(" and (depth or refspec[i - 1:i] == "$"):
            depth += 1
        elif char in "})" and depth:
            depth -= 1
        elif char == ":" and not depth and not quoted:
            cut = i
    if cut < 0:
        return "", "", refspec
    return refspec[:cut], ":", refspec[cut + 1:]


def _push_refspecs(arguments: list, lines: list):
    """The sources of a push that may write main, [None] when nothing names one; empty when it cannot write main."""
    positional, options, i = [], set(), 0
    while i < len(arguments):
        argument = arguments[i]
        if argument.startswith("-"):
            options.add(argument)
            i += 2 if argument in PUSH_VALUE_OPTIONS else 1
            continue
        positional.append(argument)
        i += 1
    if options & {"--all", "--mirror", "--branches"}:
        return [None]
    refspecs = positional[1:]
    if not refspecs:
        return [] if "--tags" in options else [None]
    found = []
    for refspec in refspecs:
        refspec = refspec.removeprefix("+")
        source, colon, destination = _split_refspec(refspec)
        if not colon:
            source = destination = refspec
        destination = _expand_ref(destination, lines)
        deleted = bool(options & {"-d", "--delete"})
        if destination in MAIN_DESTINATIONS:
            found.append(None if deleted or not colon else source)
        elif destination in ("", "HEAD", "@") or "*" in destination or not LITERAL_ARGUMENT.fullmatch(destination):
            found.append(None if deleted else source)
    return found


def _fetch_writes_main(arguments: list, lines: list) -> bool:
    """A `git fetch` whose refspec writes the local main, or a destination that cannot be read."""
    for argument in arguments:
        if argument.startswith("-") or ":" not in argument:
            continue
        destination = _expand_ref(_split_refspec(argument)[2], lines)
        if "$" in destination or "\x60" in destination or any(fnmatch.fnmatchcase(main, destination) for main in MAIN_DESTINATIONS):
            return True
    return False


def _main_write(subcommand: str, arguments: list, lines: list):
    """None when this git call needs no lock: its arguments are all literal and it manifestly leaves main alone. Else the sources of a push,
    which must name their commit; empty for the other writes."""
    if subcommand not in ("push", "fetch", "merge", "pull"):
        return None
    literal = all(LITERAL_ARGUMENT.fullmatch(_expand_ref(argument, lines)) for argument in arguments)
    if subcommand == "push":
        sources = _push_refspecs(arguments, lines)
        return sources if sources or not literal else None
    if literal and (not _fetch_writes_main(arguments, lines) if subcommand == "fetch" else set(arguments) & {"--abort", "--quit"}):
        return None
    return []


def _called_names(words: list) -> set:
    """The words that may call a function of the body: each word, those of its substitutions, and the texts given to eval."""
    names = {_sans_guillemets(w) for w in words}
    texts = decouper(" ".join(words))[1]
    if "eval" in names:
        texts = texts + [_sans_guillemets(w) for w in words[words.index("eval") + 1:]] if "eval" in words else texts
    for text in texts:
        for inner, _ in _segments(decouper(text)[0]):
            names |= _called_names(inner)
    return names


def _is_named_commit(source, lines: list) -> bool:
    """A literal 40-character commit, or a variable that the body sets once, to such a literal, and nowhere else."""
    if source is None:
        return False
    if SHA_LITTERAL.match(source):
        return True
    variable = re.fullmatch(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?", source)
    return bool(variable) and SHA_LITTERAL.match(_literal_value(variable.group(1), lines) or "") is not None


def _depth_change(line: str) -> int:
    change = 0
    for words, _ in _segments(decouper(line)[0]):
        while words and words[0] in ("then", "else", "do", "!", "time"):
            words = words[1:]
        first = words[0] if words else ""
        change += (first in ("if", "for", "while", "until", "case", "select")) - (first in ("fi", "done", "esac"))
        change += sum((w in ("{", "(")) - (w in ("}", ")")) for w in words)
    return change


def _stops_on_failure(line: str) -> bool:
    """`faire finish_lock_acquire … || sortir <n>`, or `|| { …; sortir <n>; }`, with n other than 0."""
    segments = _segments(decouper(line)[0])
    if len(segments) < 2 or segments[0][1] != "||":
        return False
    after = [word for words, _ in segments[1:] for word in words]
    if after[:1] != ["{"]:
        after = after[:2]
    return any(a in ("sortir", "exit") and re.fullmatch(r"[1-9][0-9]*", b) for a, b in zip(after, after[1:]))


def _follow_definition(words: list, open_definition):
    """(name, state): the function whose definition holds this segment, or None; state = (name, brace depth, a brace was opened) until it closes."""
    header = DEFINITION_HEADER.match(" ".join(words))
    if open_definition is None and not header:
        return None, None
    name, depth, opened = open_definition or (header.group(1) or header.group(2), 0, False)
    opening = sum(w == "{" or (w.startswith(name) and w.endswith("){")) for w in words)
    depth += opening - words.count("}")
    opened = opened or opening > 0
    body = [w for w in words if w not in ("function", name, name + "()", "(", ")")]
    closed = depth <= 0 if opened else bool(body)
    return name, None if closed else (name, depth, opened)


def _releases(words: list, releasing: set, name) -> bool:
    """Whether this segment, in the definition of `name` (or None), releases the lock: directly or by calling a releasing function."""
    return any(LOCK_RELEASE in w or (_sans_guillemets(w) != name and _sans_guillemets(w) in releasing) for w in words)


def _function_bodies(texts: list) -> dict:
    """{name: [words of each segment]} of the functions the body defines."""
    bodies, definition = {}, None
    for text in texts:
        if text.lstrip().startswith("#"):
            continue
        for words, _ in _segments(decouper(text)[0]):
            name, definition = _follow_definition(words, definition)
            if name:
                bodies.setdefault(name, []).append(words)
    return bodies


def _releasing_functions(bodies: dict) -> set:
    """avant_fin, and every function of the body that releases the lock, itself or through another one."""
    releasing, size = {EXIT_FUNCTION}, 0
    while size != len(releasing):
        size = len(releasing)
        releasing |= {name for name, body in bodies.items() if any(_releases(words, releasing, name) for words in body)}
    return releasing


def _writing_functions(bodies: dict, relays: frozenset, texts: list) -> set:
    """Every function of the body that may write main, itself or through another one."""
    writing = {name for name, body in bodies.items() if any(
        "$" in subcommand or "\x60" in subcommand or _main_write(subcommand, arguments, texts) is not None
        for words in body for subcommand, arguments in _segment_git_calls(words, relays, False))}
    size = 0
    while size != len(writing):
        size = len(writing)
        writing |= {name for name, body in bodies.items() if any((_called_names(words) - {name}) & writing for words in body)}
    return writing


def check_main_writes(lines: list, first: int, lock_tool: str | None):
    """None, or (kind, line number) of the first refused write to main. Kinds: "subcommand" (git subcommand not literal), "setting" (no
    lock_tool), "lock" (lock not taken before the write, or released before it), "commit" (push that does not name its commit).

    The lock counts only as two top-level `faire` lines before the write: one sources `lock_tool`, then one calls finish_lock_acquire and stops
    the gesture on failure. A release is finish_lock_release, or a call of avant_fin or of a function of the body that releases,
    outside a definition; inside a definition it also refuses the writes that follow it there. A function that writes main is admitted
    only when defined and called while the lock is held; avant_fin runs at the exit, so it writes main only if nothing released before.
    Static limits: the folder given to the lock is not checked; a command held in a variable or in a project script is not seen."""
    logical = _lignes_logiques(lines, first)
    texts = [text for _, text in logical]
    relays = frozenset(m.group(1) or m.group(2) for m in (DEFINITION.match(line) for line in lines) if m) - FONCTIONS_DU_BLOC
    bodies = _function_bodies(texts)
    steps = [name for text in texts if (match := STEP_LIST_LINE.fullmatch(text)) for name in match.group(1).split()]
    if steps:   # the loop of the block calls every step: it writes or releases as they do
        bodies["play_steps"] = [[name] for name in steps]
    releasing = _releasing_functions(bodies)
    writing = _writing_functions(bodies, relays, texts)
    write_after_release = any(step in releasing and writing.intersection(steps[i + 1:]) for i, step in enumerate(steps))
    exit_write = None
    depth, sourced, held = 0, False, False
    released, released_inside, definition = False, False, None
    for number, text in logical:
        if text.lstrip().startswith("#"):
            continue
        for position, (words, _) in enumerate(_segments(decouper(text)[0])):
            for subcommand, arguments in _segment_git_calls(words, relays, False):
                if "$" in subcommand or "\x60" in subcommand:
                    return "subcommand", number
                sources = _main_write(subcommand, arguments, texts)
                if sources is None:
                    continue
                if lock_tool is None:
                    return "setting", number
                if not held or released or released_inside:
                    return "lock", number
                if not all(_is_named_commit(source, texts) for source in sources):
                    return "commit", number
            if position == 0 and depth == 0 and lock_tool is not None and text.startswith("faire "):
                if re.match(r"faire\s+(?:emulate\s+sh\s+-c|source|\.)\s", text) and re.search(
                        r"(?:^|[/\s\"'])" + re.escape(lock_tool) + r"(?=$|[\s\"';])", " ".join(words)):
                    sourced = True
                elif sourced and words[1:2] == [LOCK_ACQUIRE] and _stops_on_failure(text):
                    held, released = True, False
            inside = released_inside
            name, definition = _follow_definition(words, definition)
            releases = _releases(words, releasing, name)
            released_inside = definition is not None and (released_inside or releases)
            called = (_called_names(words) - {name}) & writing
            if called and (not held or released or inside or ("play_steps" in called and write_after_release)):
                return "lock", number
            if name == EXIT_FUNCTION and EXIT_FUNCTION in writing:
                exit_write = number
            # A definition of avant_fin releases nothing where it stands; in another one, a direct release still counts.
            if held and releases and (name is None or (name != EXIT_FUNCTION and any(LOCK_RELEASE in w for w in words))):
                released = True
        depth += _depth_change(text)
    if exit_write and released:
        return "lock", exit_write
    return None


# --- Les quatre contrôles : décisions pures sur des textes ---------------------------------------------------------------------------------

class ServeurIndisponible(Exception):
    """Le serveur PostgreSQL jetable n'a pas pu démarrer ou répondre."""


def _valeur_litterale(brut: str):
    """Le texte d'une valeur d'affectation (guillemets ôtés), ou None quand elle contient $ ou une apostrophe inverse."""
    brut = brut.strip()
    if len(brut) >= 2 and brut[0] == brut[-1] and brut[0] in "\"'":
        brut = brut[1:-1]
    return None if ("$" in brut or "\x60" in brut) else brut


def declarations(lignes: list) -> dict:
    """Les affectations BR=… et TIP=… du corps (clés présentes seulement si le corps les affecte) ; valeur littérale, ou None si elle n'en est pas une."""
    trouve = {}
    for ligne in lignes:
        m = re.match(r"^(BR|TIP)=(.*)$", ligne)
        if m:
            trouve[m.group(1)] = _valeur_litterale(m.group(2))
    return trouve


def requetes(lignes: list) -> list:
    """[(NOM, valeur|None)] : une entrée par affectation d'une variable REQ_* du corps, dans l'ordre."""
    trouve = []
    for ligne in lignes:
        m = re.match(r"^(REQ_[A-Za-z0-9_]*)=(.*)$", ligne)
        if m:
            trouve.append((m.group(1), _valeur_litterale(m.group(2))))
    return trouve


def controle_agents(processus: str | None, conteneurs, *, settings: dict) -> str:
    if processus is None:
        return "contrôle agents : rouge (processus illisibles)"
    if processus.strip():
        return f"contrôle agents : rouge ({Path(settings['launcher_process']).stem} en cours)"
    if conteneurs is None:
        return "contrôle agents : rouge (Docker injoignable)"
    if conteneurs.strip():
        return f"contrôle agents : rouge ({settings['container_label']} en cours)"
    return "contrôle agents : vert"


def controle_revue(decl: dict, code_plage, code_clearance) -> str:
    if not decl:
        return "contrôle revue : sans objet (aucune branche déclarée)"
    br, tip = decl.get("BR"), decl.get("TIP")
    if not br or tip is None or not SHA_LITTERAL.match(tip):
        return "contrôle revue : rouge (BR et TIP littéraux attendus)"
    if code_plage == 0:
        return "contrôle revue : sans objet (aucun chemin de masquage)"
    if code_plage != 1:
        return f"contrôle revue : rouge (clearance illisible, code {code_plage})"
    if code_clearance == 0:
        return "contrôle revue : vert (clearance admise)"
    if code_clearance == 1:
        return "contrôle revue : rouge (clearance non admise : revue d'Argus absente du registre)"
    return f"contrôle revue : rouge (clearance illisible, code {code_clearance})"


def _lignes_logiques(lignes: list, premiere: int):
    """[(numéro de la première ligne, texte joint)] : une ligne qui finit par « \\ » est jointe à la suivante."""
    i, resultat = 0, []
    while i < len(lignes):
        debut, logique = i, lignes[i]
        while logique.endswith("\\") and i + 1 < len(lignes):
            i += 1
            logique = logique[:-1] + " " + lignes[i]
        resultat.append((premiere + debut, logique))
        i += 1
    return resultat


def controle_mot_de_passe(lignes: list, premiere: int = 1, *, settings: dict) -> str:
    concernees = 0
    rehearsal_up = re.escape(settings["rehearsal_script"]) + r"[\"']?\s+up(\s|$)"
    for numero, logique in _lignes_logiques(lignes, premiere):
        if not re.search(r"(^|[\s;&|(])faire\s", logique) or not re.search(rehearsal_up, logique):
            continue
        concernees += 1
        for variable in settings["password_variables"]:
            if not re.search(r"(^|\s)" + re.escape(variable) + r"=(\"[^\"]+\"|'[^']+'|[^\s\"']+)", logique):
                return f"contrôle mot de passe : rouge (ligne {numero} : {variable} absente)"
    if not concernees:
        return "contrôle mot de passe : sans objet (aucune copie de répétition)"
    return "contrôle mot de passe : vert"


def controle_requete(liste: list, planifier_sql) -> str:
    if not liste:
        return "contrôle requête : sans objet (aucune requête déclarée)"
    for nom, valeur in liste:
        if valeur is None:
            return f"contrôle requête : rouge ({nom} non littérale)"
    for nom, valeur in liste:
        try:
            erreur = planifier_sql(valeur)
        except ServeurIndisponible:
            return "contrôle requête : rouge (serveur jetable indisponible)"
        if erreur:
            return f"contrôle requête : rouge ({nom} : {erreur})"
    return f"contrôle requête : vert ({len(liste)} requête(s))"


def planifier(sql: str, executeur):
    """None si la requête est planifiée par EXPLAIN, sinon la première ligne ERROR de psql. executeur(entree) -> (code, sortie) envoie entree sur l'entrée standard de psql."""
    code, sortie = executeur("EXPLAIN " + sql.strip().rstrip(";") + ";\n")
    if code == 0:
        return None
    for ligne in sortie.splitlines():
        if "ERROR" in ligne:
            return ligne[ligne.index("ERROR"):].strip()
    return f"ERROR:  psql refused the query (code {code})"


def conclure(echos: int, controles: list, essai_rouge=None):
    """(lignes à imprimer, code de sortie) : les quatre lignes de contrôle puis la ligne finale ; l'essai à blanc rouge prime."""
    if essai_rouge:
        return controles + [essai_rouge], 1
    rouges = sum(1 for ligne in controles if ": rouge" in ligne)
    if rouges:
        return controles + [f"simulation : rouge ({rouges} contrôle(s) rouge(s))"], 1
    return controles + [f"simulation : verte ({echos} commande(s) en écho)"], 0


# --- Les lectures des contrôles --------------------------------------------------------------------------------------------------------

def _racine() -> Path:
    return Path(__file__).resolve().parent.parent


def _lancer(arguments: list, entree=None, cwd=None):
    """(code, sortie) d'une commande, ou (None, "") quand elle est introuvable ou dépasse son délai."""
    try:
        r = subprocess.run(arguments, input=entree, capture_output=True, text=True, timeout=DELAI_LECTURE, cwd=cwd, stdin=None if entree is not None else subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None, ""
    return r.returncode, r.stdout + r.stderr


def lire_processus(settings: dict) -> str | None:
    code, sortie = _lancer(["pgrep", "-f", settings["launcher_process"]])
    return sortie if code == 1 else (sortie if code == 0 else None)


def lire_conteneurs(settings: dict):
    """Les noms des conteneurs en cours de preuve (texte), ou None quand Docker est injoignable."""
    filters = [argument for name in settings["container_filters"] for argument in ("--filter", f"name={name}")]
    code, sortie = _lancer(["docker", "ps", *filters, "--format", "{{.Names}}"])
    return sortie if code == 0 else None


def lire_clearance(decl: dict, settings: dict):
    """(code de masking-range, code de clearance|None) ; (None, None) tant que BR et TIP ne sont pas littéraux."""
    br, tip = decl.get("BR"), decl.get("TIP")
    if not br or tip is None or not SHA_LITTERAL.match(tip):
        return None, None
    racine = _racine()
    outil = str(racine / settings["clearance_tool"])
    code_plage, _ = _lancer([sys.executable, "-I", outil, "masking-range", f"main...{tip}", "--repo", str(racine)], cwd=racine)
    if code_plage != 1:
        return (code_plage if code_plage is not None else 4), None
    code, _ = _lancer([sys.executable, "-I", outil, "clearance", f"--branch={br}", f"--tip={tip}", "--json"], cwd=racine)
    return code_plage, (code if code is not None else 4)


def image_jetable(settings: dict) -> str:
    """L'image fixée par le fichier `image_file` (sa première ligne image:)."""
    try:
        texte = (_racine() / settings["image_file"]).read_text(encoding="utf-8")
    except OSError:
        return ""
    m = re.search(r"^\s+image:\s*(\S+)", texte, re.M)
    return m.group(1).strip("\"'") if m else ""


class ServeurJetable:
    """Un serveur PostgreSQL vide, démarré à la première requête : étiquette propre, ni port ni volume, aucune variable de la vraie base ; retiré à tout arrêt."""

    def __init__(self, settings: dict):
        self.settings = settings
        self.nom = f"{settings['throwaway_server']}-{os.getpid()}-{int(time.time())}"
        self.tente = False
        self.pret = False

    def demarrer(self):
        image = image_jetable(self.settings)
        if not image:
            raise ServeurIndisponible("image not found")
        self.tente = True
        code, _ = _lancer(["docker", "run", "-d", "--rm", "--network", "none", "--pull", "never", "--name", self.nom, "--label", f"{self.settings['throwaway_server']}=1", "-e", "POSTGRES_HOST_AUTH_METHOD=trust", image])
        if code != 0:
            raise ServeurIndisponible("start refused")
        fin = time.time() + DELAI_LECTURE
        while time.time() < fin:
            code, _ = _lancer(["docker", "exec", self.nom, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"])
            if code == 0:
                self.pret = True
                return
            time.sleep(1)
        raise ServeurIndisponible("not ready")

    def executeur(self, entree: str):
        code, sortie = _lancer(["docker", "exec", "-i", self.nom, "psql", "-U", "postgres", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-f", "-"], entree=entree)
        if code is None:
            return 1, "ERROR:  psql gave no answer"
        return code, sortie

    def planifier(self, sql: str):
        if not self.pret:
            self.demarrer()
        return planifier(sql, self.executeur)

    def retirer(self):
        if self.tente:
            self.tente = False
            _lancer(["docker", "rm", "-f", "-v", self.nom])   # n'échappe jamais : introuvable ou délai dépassé rendent (None, "")


def _arret_demande(numero, cadre):
    raise SystemExit(128 + numero)


def lancer_controles(corps: tuple, settings: dict) -> list:
    """Les quatre lignes de contrôle, dans l'ordre. Le serveur jetable est retiré à tout arrêt (interruption comprise)."""
    lignes, premiere = corps
    decl = declarations(lignes)
    serveur = ServeurJetable(settings)
    anciens = {s: signal.signal(s, _arret_demande) for s in (signal.SIGTERM, signal.SIGINT)}
    try:
        plage, clearance = lire_clearance(decl, settings)
        return [controle_agents(lire_processus(settings), lire_conteneurs(settings), settings=settings), controle_revue(decl, plage, clearance),
                controle_mot_de_passe(lignes, premiere, settings=settings),
                controle_requete(requetes(lignes), serveur.planifier)]
    finally:
        try:
            serveur.retirer()
        finally:
            for s, ancien in anciens.items():
                signal.signal(s, ancien)


# --- La simulation ----------------------------------------------------------------------------------------------------------------------

def _zsh():
    for chemin in ("/bin/zsh", "/usr/bin/zsh"):
        if os.path.exists(chemin):
            return chemin
    return shutil.which("zsh")


def simuler(chemin: str, settings: dict) -> int:
    try:
        texte = Path(chemin).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        print("simulation: unreadable file")
        return 2
    if MARQUEUR not in (ligne.strip() for ligne in texte.split("\n")):
        print("simulation: script not from the template (modele-geste marker missing)")
        return 3
    corps = corps_du_script(texte)
    if corps is None:
        print("simulation: script not from the template (\"CORPS DU FICHIER\" missing)")
        return 3
    if not bloc_conforme(texte):
        print("simulation: script not from the template (the block is not the one of tools/etapes/modele-geste.zsh)")
        return 3
    if not step_header_matches(texte, settings):
        print("simulation: script not from the template (password names differ from the setting)")
        return 3
    zsh = _zsh()
    if zsh is None:
        print("simulation: zsh not found")
        return 4
    r = subprocess.run([zsh, "-n", chemin], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
    if r.returncode != 0:
        premiere = (r.stderr.strip().splitlines() or ["syntax error"])[0]
        print(f"simulation: zsh syntax refused: {premiere}")
        return 3
    refus = verifier_corps(*corps)
    if refus:
        genre, numero, mot = refus
        if genre == "redirection":
            print(f"simulation: redirection outside faire, line {numero}")
        else:
            print(f"simulation: command outside faire, line {numero}: {mot}")
        return 3
    try:
        names, outside = check_steps(corps, _racine())
    except SettingRefused as refusal:
        print(f"simulation: setting absent or unreadable: {refusal}")
        return 2
    except StepListRefused as refusal:
        print(f"simulation: step list refused: {refusal}")
        return 3
    found = check_forms(*corps)
    if found:
        kind, number, word = found
        if kind == "redirection":
            print(f"simulation: redirection outside faire, line {number}")
        else:
            print(f"simulation: {'command outside faire' if kind == 'commande' else 'form not admitted'}, line {number}: {word}")
        return 3
    refused_write = check_main_writes(*corps, settings.get("lock_tool"))
    if refused_write:
        kind, number = refused_write
        if kind == "setting":
            print("simulation: setting absent or unreadable: lock_tool")
            return 2
        reason = {"subcommand": "git subcommand not literal", "lock": "write to main without a lock", "commit": "push without a named commit"}[kind]
        print(f"simulation: {reason}, line {number}")
        return 3
    with tempfile.TemporaryDirectory(prefix="simulation-geste-") as dossier:
        env = {"HOME": os.environ.get("HOME", dossier), "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8", "ETAPE_A_BLANC": "1", "ETAPE_DIR": dossier}
        p = subprocess.Popen([zsh, "-f", str(Path(chemin).resolve())], env=env, cwd=dossier, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, start_new_session=True)
        try:
            sortie, _ = p.communicate(timeout=DELAI_ESSAI)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            p.communicate()
            lignes, code = conclure(0, lancer_controles(corps, settings), "simulation : rouge (délai dépassé)")
            print("\n".join(lignes))
            return code
    print(sortie, end="" if sortie.endswith("\n") or not sortie else "\n")
    rouge = f"simulation : rouge (code {p.returncode} à blanc)" if p.returncode != 0 else None
    echos = sum(1 for ligne in sortie.split("\n") if ligne.startswith("à blanc : "))
    about_list, list_red = steps_verdict(names, sortie, p.returncode)
    if about_list:
        print(about_list)
    if outside:
        print(f"faire outside a step: line(s) {', '.join(map(str, outside))}")
    lignes, code = conclure(echos, lancer_controles(corps, settings), rouge or list_red)
    print("\n".join(lignes))
    return code


def version_line():
    """The version of this very file, or None. In a project that names its version (workshop.version), the commit, given only when the list of laid
    copies holds this file with that commit and its present Git identifier; else the line says that nothing is proved. A VERSION file is never read: a
    number does not say which files ran, and the one of a project is its own."""
    tool = Path(__file__).resolve()
    root = tool.parents[1]
    if not os.path.lexists(root / "workshop.version"):
        return None
    try:
        commit = (root / "workshop.version").read_text(encoding="utf-8").strip()
        content = tool.read_bytes()
        blob = hashlib.sha1(b"blob %d\0" % len(content) + content, usedforsecurity=False).hexdigest()
        rows = [row for row in (root / LAID_COPIES).read_text(encoding="utf-8").splitlines() if row.startswith(f"tools/{tool.name}\t")]
    except (OSError, UnicodeError):
        commit, blob, rows = "", "", []
    if re.fullmatch(r"[0-9a-f]{40}", commit) and rows == [f"tools/{tool.name}\t{commit}\t{blob}"]:
        return f"simulation_geste : version {commit}"
    return f"simulation_geste : version NON PROUVÉE (copie différente de {LAID_COPIES} ou de workshop.version)"


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or argv[0].startswith("-"):
        print("usage: simulation_geste.py <zsh step file>")
        return 2
    line = version_line()
    if line:
        print(line)
    try:
        settings = load_settings(_racine())
    except SettingRefused as refusal:
        print(f"simulation: setting absent or unreadable: {refusal}")
        return 2
    return simuler(argv[0], settings)


if __name__ == "__main__":
    sys.exit(main())
