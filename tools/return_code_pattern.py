"""Garde-fou contre le motif `$?` des tests shell.

Motif fautif : `[ condition ]; SORTIE="..."; <fonction> "description" $?`.
Le `$?` transmis à la fonction de test est celui de l'affectation qui précède, pas celui
du test : l'assertion est verte quel que soit le résultat. La forme sûre garde
le code juste après le test (`rc=$?`) ou affecte avant le test.

Le module n'a pas de ligne de commande : il expose `occurrences`, qui lit un
texte de script, et `fichiers_fautifs`, qui parcourt les `*.sh` de `tests/`. Toutes deux exigent le nom de la fonction
de test, sans valeur par défaut. Une racine sans dossier `tests/`, ou dont le dossier `tests/` ne peut pas être lu, est une erreur (OSError) ; de même pour un sous-dossier qui ne peut pas être lu.

Les commandes sont suivies d'une ligne à l'autre ; lignes vides et commentaires sont sautés.
Un `$?` écrit dans une substitution est celui de sa commande interne : il ne compte pas.
Une affectation avec substitution (`X="$(c)"`) n'est signalée que si une commande la précède
sur la même ligne, ou si la commande d'avant est un test (`[`, `test`, `!`).
`local`, `export`, `declare`, `typeset` et `readonly` rendent leur propre code : toute commande qui commence par l'un d'eux,
hors tube, est signalée devant un contrôle qui lit `$?`.

Limites (le shell n'est pas analysé, la lecture peut manquer un cas ou en signaler un juste) :
- `if`, `case`, boucles : les branches sont lues à la suite, `then` ou `else` devant une
  affectation la cachent ;
- `&&`, `||`, `|` et la continuation par `\\` ne découpent pas les commandes : une commande qui
  commence par une affectation suivie de `||` ou `&&` est tenue pour une affectation ;
- fonctions : la définition est lue à sa place, pas là où elle est appelée ;
- heredoc : son contenu est lu comme des commandes ;
- guillemets ou substitutions ouverts sur plusieurs lignes : chaque ligne est lue seule.
"""
import os
import re
import stat
from pathlib import Path

_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_CURRENT_CODE = re.compile(r"\$\?|\$\{\?\}")
_SUBSTITUTION = re.compile(r"\$\((?!\()|`")
_REDIRECTION = re.compile(r"^(\d*|&)(>>|>&|<&|>|<)")
# Ils rendent leur propre code (0) : celui du test, comme celui d'une substitution, est perdu.
_DECLARATORS = ("local", "export", "declare", "typeset", "readonly")
_TEST_COMMAND = re.compile(r"^\s*(\[|test\s|!\s)")


def _split(text, separators, mask_substitutions=False):
    """Découpe sur les séparateurs hors guillemets et substitutions ; un commentaire arrête la lecture.

    Avec `mask_substitutions`, le contenu des substitutions est retiré : ce qui reste est lu par le shell appelant.
    """
    parts = []
    current = []
    stack = []  # contextes ouverts : "'", '"', "`", "$(" (substitution), "(" (groupe, calcul) ou "{" (paramètre)
    i = 0
    length = len(text)
    while i < length:
        c = text[i]
        context = stack[-1] if stack else None
        hidden = mask_substitutions and ("$(" in stack or "`" in stack)
        step = 1
        if context == "'":
            if c == "'":
                stack.pop()
        elif c == "\\" and i + 1 < length:
            step = 2
        elif text.startswith("$((", i):
            stack += ["(", "("]
            step = 3
        elif text.startswith("$(", i):
            stack.append("$(")
            step = 2
        elif c == "`":
            if context == "`":
                stack.pop()
            else:
                stack.append(c)
        elif context == '"':
            if c == '"':
                stack.pop()
        elif text.startswith("${", i):
            stack.append("{")
            step = 2
        elif c == "}" and context == "{":
            stack.pop()
        elif c in "'\"":
            stack.append(c)
        elif c == "(":
            stack.append("(")
        elif c == ")" and stack and context != "{":
            stack.pop()
        elif c == "#" and not stack and (i == 0 or text[i - 1] in " \t;"):
            break
        elif c in separators and not stack:
            parts.append("".join(current))
            current = []
            i += 1
            continue
        if not hidden:
            current.append(text[i:i + step])
        i += step
    parts.append("".join(current))
    return parts


def _is_assignment(command):
    """Vrai si le code de la commande est celui d'une affectation ou d'un mot déclarant.

    Une redirection ne change rien ; après `||` ou `&&`, le résultat d'avant est perdu aussi.
    `VAR=x commande` n'en est pas une : le code est celui de la commande.
    """
    parts = _split(command, "|&")
    end = 0
    for part, following in zip(parts, parts[1:-1]):
        end += len(part)
        if not following and command[end:end + 2] in ("||", "&&"):
            command = command[:end]  # un `|` ou un `&` seul (tube, redirection) ne coupe pas
            break
        end += 1
    words = [word for word in _split(command, " \t") if word]
    if words and words[0] in _DECLARATORS:
        return len(_split(command, "|")) == 1  # dans un tube, le code est celui de la dernière commande
    if not words or not _ASSIGNMENT.match(words[0]):
        return False
    rest = iter(words[1:])
    for word in rest:
        redirection = _REDIRECTION.match(word)
        if redirection:
            if redirection.end() == len(word):
                next(rest, None)  # la cible est le mot suivant
        elif not _ASSIGNMENT.match(word):
            return False
    return True


def _hides_test_code(previous, before):
    """Vrai si le code de l'affectation `previous` remplace celui que le contrôle croit lire."""
    line_number, command = previous
    if not _is_assignment(command):
        return False
    if command.split()[0] in _DECLARATORS:
        return True  # même « local rc=$? » : le contrôle qui suit lit le code de local
    if _CURRENT_CODE.search(command):
        return False
    if not _SUBSTITUTION.search(command):
        return True
    # Avec une substitution, le code est celui de la commande substituée : il n'est faux
    # que si une autre commande, à contrôler, précède l'affectation.
    if before is None:
        return False
    return before[0] == line_number or bool(_TEST_COMMAND.match(before[1]))


def occurrences(texte, fonction):
    """Liste des (numéro de ligne dès 1, ligne telle quelle) portant le motif fautif."""
    test_call = re.compile(r"^\s*%s(\s|$)" % re.escape(fonction))
    found = []
    previous = before = None  # les deux dernières commandes : (numéro de ligne, texte)
    for number, line in enumerate(texte.splitlines(), start=1):
        for command in _split(line, ";"):
            if not command.strip():
                continue
            if (
                previous is not None
                and test_call.match(command)
                and _CURRENT_CODE.search(_split(command, "", mask_substitutions=True)[0])
                and _hides_test_code(previous, before)
                and (not found or found[-1][0] != number)
            ):
                found.append((number, line))
            before, previous = previous, (number, command)
    return found


def _raise(error):
    raise error


def _shell_scripts(folder):
    """Les fichiers `*.sh` sous `folder` ; un refus d'accès lève au lieu de passer pour une absence."""
    for current, _folders, names in os.walk(folder, onerror=_raise):
        for name in names:
            path = Path(current, name)
            try:
                mode = os.stat(path).st_mode  # lève aussi dans un dossier listable mais non traversable
            except (FileNotFoundError, NotADirectoryError):
                continue
            if name.endswith(".sh") and stat.S_ISREG(mode):
                yield path


def fichiers_fautifs(racine, fonction):
    """`<chemin relatif>:<ligne>` pour chaque occurrence des `*.sh` sous `racine/tests/`, trié."""
    racine = Path(racine)
    tests_dir = racine / "tests"
    if not tests_dir.is_dir():
        raise NotADirectoryError("tests/ folder missing or unreadable: %s" % tests_dir)
    resultat = []
    for chemin in _shell_scripts(tests_dir):
        texte = chemin.read_text(encoding="utf-8", errors="replace")
        relatif = chemin.relative_to(racine).as_posix()
        for numero, _ligne in occurrences(texte, fonction):
            resultat.append((relatif, numero))
    return ["%s:%d" % (relatif, numero) for relatif, numero in sorted(resultat)]
