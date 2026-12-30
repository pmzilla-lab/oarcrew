#!/usr/bin/env python3
"""Lecteur des blocs d'exigences d'OpenSpec et empreinte du bloc de base d'un bloc MODIFIED (bibliothèque standard seulement).

    python3 -I tools/spec_drift.py <sous-commande>

Sous-commandes : « check » (sans argument) et « stamp <change> ». check, qui n'écrit rien, rend rouge (code 1) chaque bloc MODIFIED d'un change
ouvert dont le bloc de base a dérivé depuis l'empreinte notée ou est absent de main, et chaque ligne de bases.txt orpheline ou illisible ; l'absence
de base, le texte de plus de 500 caractères d'une exigence ADDED ou MODIFIED (mesuré comme OpenSpec le mesure une fois le delta fusionné, jamais
sur les specs de base) et les exigences modifiées par plusieurs changes ne sont que des signalements (le code ne change pas) ; rouges triés par
change, capacité et nom, puis signalements, puis la ligne de fin ; code 3 si un fichier de openspec/ est illisible. stamp lit le bloc de base de chaque bloc MODIFIED du change,
imprime la différence unifiée du bloc de base au bloc du change (étiquettes main et <change>), puis écrit le seul bases.txt du change : une
ligne « <capacité>, <nom de base>, <empreinte> » séparée par des tabulations, triée, sous une ligne de commentaire ; rien n'est écrit si un bloc
est absent de main et ajouté par aucun autre change ouvert (code 1) ; un bloc absent de main mais ajouté par un autre change ouvert est ignoré :
sa ligne d'attente « <capacité>, <nom de base>, attente, <changes qui l'ajoutent> » est écrite, avec un signalement, et check la signale puis la rend
rouge (« sans base après archive ») quand un change nommé n'est plus ouvert ; sans bloc MODIFIED, un bases.txt existant est retiré. Codes : 0, 1, 2 (usage, change inconnu ou archivé),
3 (fichier de openspec/ illisible, ou stamp devant un lien sur bases.txt ou sur le dossier du change : rien n'est écrit ni retiré). Ne lit que les fichiers de openspec/ de l'arbre du dossier courant, où que soit installé l'outil : ni réseau, ni base, ni commande Git.

Bloc : les lignes d'un titre « ### Requirement: <nom> » jusqu'à la ligne qui précède le titre suivant de niveau 2 ou 3, ou la fin du
fichier, les titres écrits dans un bloc de code clos par des barrières ne comptant pas ; un fichier dont les barrières sont douteuses est illisible
(code 3) : bloc jamais fermé, barrière sur la ligne d'une puce, d'une liste numérotée ou d'une citation, ou indentée de plus de 3 espaces, titre d'exigence
ou de section écrit dans un bloc de code ; illisible aussi, hors bloc de code : un titre de niveau 2 ou 3 sans espace puis texte après les « # »,
ou un titre d'exigence ou de section de delta écrit autrement que « ### Requirement: » ou « ## MODIFIED Requirements » (casse, espaces, pluriel), un
titre « ## Requirement: » ; illisible, dans un delta : une exigence hors d'une section ADDED, MODIFIED, REMOVED ou RENAMED ;
une marque d'ordre des octets en tête de fichier est ignorée ; un dossier que les droits empêchent de lire est illisible (code 3) ;
fins de ligne lues comme « \\n », lignes blanches finales retirées ; le nom est le texte après « ### Requirement: », rogné, et deux noms
ne se correspondent que s'ils sont égaux. Nom de base d'un bloc MODIFIED : son nom, ou, s'il est la cible (TO) d'un renommage de la section
« RENAMED Requirements » du même delta, l'ancien nom (FROM), car OpenSpec applique les renommages avant les blocs MODIFIED. Empreinte :
SHA-256 hexadécimal des octets UTF-8 du bloc de base.

Lancé en commande dans un projet qui a workshop.version, check écrit d'abord « spec_drift : version <commit> » si l'outil est dans la version installée
de ce commit, encore en lecture seule ; sinon « spec_drift : version NON PROUVÉE (…) ». Sans workshop.version, pas de ligne. Le code ne change jamais.

Exemple (contrôler la dérive des changes ouverts depuis la racine d'un arbre ; sans sous-commande, l'outil imprime son usage et sort avec
le code 2 ; l'outil se lance sous python3 -I) :
    python3 tools/spec_drift.py check
    python3 tools/spec_drift.py stamp mon-change
"""
# Portions of this file (code fence detection and requirement text extraction: _TITRE_QUELCONQUE, _METADONNEE, _BARRIERE, _BARRIERE_FERMANTE,
# _lignes_de_code, longueur) are translated from OpenSpec 2.3.0, https://github.com/Fission-AI/OpenSpec, under the MIT License:
#
# MIT License
#
# Copyright (c) 2025 FISSION AI INC
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
from __future__ import annotations

import difflib
import hashlib
import os
import re
import stat
import sys
from collections import namedtuple
from pathlib import Path

ENTETE = "### Requirement:"
SECTIONS = ("ADDED", "MODIFIED", "REMOVED", "RENAMED")
_TITRE_N2_N3 = re.compile(r"^#{2,3}(?!#)")
_SECTION = re.compile(r"^##\s+(ADDED|MODIFIED|REMOVED|RENAMED)\s+Requirements\s*$")
_RENOMMAGE = re.compile(r"^\s*-\s*(FROM|TO):\s*`?###\s*Requirement:\s*(.*?)\s*`?\s*$")


def _lignes(texte):
    return texte.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def lire_blocs(texte):
    """Liste ordonnée de (nom, texte du bloc) des blocs d'exigence du texte d'un fichier de spec."""
    blocs = []
    nom = None
    courant = []

    def clore():
        if nom is not None:
            while courant and not courant[-1].strip():
                courant.pop()
            blocs.append((nom, "\n".join(courant)))

    lignes = _lignes(texte)
    for ligne, dans_le_code in zip(lignes, _lignes_de_code(lignes)):
        if not dans_le_code and ligne.startswith(ENTETE):
            clore()
            nom = ligne[len(ENTETE):].strip()
            courant = [ligne]
        elif not dans_le_code and _TITRE_N2_N3.match(ligne):
            clore()
            nom = None
            courant = []
        elif nom is not None:
            courant.append(ligne)
    clore()
    return blocs


def bloc_de(blocs, nom):
    """Texte du bloc de ce nom exact dans la liste de lire_blocs, ou None."""
    for n, texte in blocs:
        if n == nom:
            return texte
    return None


def lire_delta(texte):
    """Sections d'un delta : ADDED, MODIFIED et REMOVED en listes de (nom, bloc) ; RENAMED en dictionnaire {TO: FROM}."""
    resultat = {"ADDED": [], "MODIFIED": [], "REMOVED": [], "RENAMED": {}}
    morceaux = {}
    section = None
    lignes_du_delta = _lignes(texte)
    for ligne, dans_le_code in zip(lignes_du_delta, _lignes_de_code(lignes_du_delta)):
        m = None if dans_le_code else _SECTION.match(ligne)
        if m:
            section = m.group(1)
            morceaux.setdefault(section, [])
        elif not dans_le_code and re.match(r"^##(?!#)", ligne):
            section = None
        elif section is not None and not (dans_le_code and section == "RENAMED"):
            morceaux[section].append(ligne)
        elif section is None and not dans_le_code and ligne.startswith(ENTETE):
            raise CalculImpossible("unreadable delta: requirement outside an ADDED, MODIFIED, REMOVED or RENAMED section")
    for nom_section, lignes in morceaux.items():
        if nom_section == "RENAMED":
            ancien = None
            for ligne in lignes:
                m = _RENOMMAGE.match(ligne)
                if not m:
                    continue
                if m.group(1) == "FROM":
                    ancien = m.group(2)
                elif ancien is not None:
                    resultat["RENAMED"][m.group(2)] = ancien
                    ancien = None
        else:
            resultat[nom_section] = lire_blocs("\n".join(lignes))
    return resultat


def nom_de_base(nom, renommages):
    """Nom du bloc de base d'un bloc MODIFIED : l'ancien nom (FROM) si le nom est la cible d'un renommage du même delta, sinon le nom."""
    return renommages.get(nom, nom)


def bloc_de_base(racine, capacite, nom):
    """Bloc de ce nom dans openspec/specs/<capacité>/spec.md de l'arbre `racine`, ou None (fichier ou bloc absent)."""
    fichier = Path(racine) / "openspec" / "specs" / capacite / "spec.md"
    if not _existe(fichier):
        return None
    texte = _lire(fichier)
    return bloc_de(lire_blocs(texte), nom)


def _existe(chemin):
    """Vrai si le chemin existe ; un refus de lecture lève au lieu de passer pour une absence."""
    try:
        os.stat(chemin)
    except (FileNotFoundError, NotADirectoryError):
        return False
    return True


def _is_folder(path):
    """Vrai si le chemin est un dossier ; un refus d'accès lève au lieu de passer pour une absence."""
    try:
        return stat.S_ISDIR(os.stat(path).st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False


def _deltas(dossier):
    """Fichiers specs/<capacité>/spec.md d'un change, triés. Un glob rendrait vide un dossier sans droit de lecture."""
    specs = dossier / "specs"
    try:
        noms = sorted(os.listdir(specs))
    except FileNotFoundError:
        return []
    return [specs / nom / "spec.md" for nom in noms if _existe(specs / nom / "spec.md")]


def empreinte(bloc):
    """SHA-256 hexadécimal des octets UTF-8 du bloc."""
    return hashlib.sha256(bloc.encode("utf-8")).hexdigest()


LONGUEUR_MAX = 500
_TITRE_QUELCONQUE = re.compile(r"^#{1,6}\s")
_METADONNEE = re.compile(r"^\*\*[^*]+\*\*:")
_BARRIERE = re.compile(r"^\s*(`{3,}|~{3,})(.*)")
_BARRIERE_FERMANTE = re.compile(r"^\s*(`{3,}|~{3,})\s*$")
# Une barrière précédée de blancs, de puces, de numéros de liste ou de « > » ; en place, elle n'a que 3 espaces au plus devant elle.
_BARRIERE_EN_TETE = re.compile(r"^((?:\s|>|[-*+]\s|\d{1,9}[.)]\s)*)(`{3,}|~{3,})(.*)")
_BARRIERE_EN_PLACE = re.compile(r" {0,3}")
# Un titre de niveau 2 ou 3 sûr : des « # », un espace ou une tabulation, puis du texte.
_TITRE_SUR = re.compile(r"^#{2,3}[ \t]+\S")
_TITRE_D_EXIGENCE_APPROCHANT = re.compile(r"^[\s\N{ZERO WIDTH NO-BREAK SPACE}]*###(?!#)[\s\N{ZERO WIDTH NO-BREAK SPACE}]*requirement[\s\N{ZERO WIDTH NO-BREAK SPACE}]*:", re.IGNORECASE)
_TITRE_DE_SECTION_APPROCHANT = re.compile(
    r"^[\s\N{ZERO WIDTH NO-BREAK SPACE}]*##(?!#)[\s\N{ZERO WIDTH NO-BREAK SPACE}]*(added|modified|removed|renamed)[\s\N{ZERO WIDTH NO-BREAK SPACE}]*requirement", re.IGNORECASE
)
# « ## Requirement: » : une exigence écrite au niveau d'une section.
_EXIGENCE_A_DEUX_DIESES = re.compile(r"^[\s\N{ZERO WIDTH NO-BREAK SPACE}]*##(?!#)[\s\N{ZERO WIDTH NO-BREAK SPACE}]*requirement[\s\N{ZERO WIDTH NO-BREAK SPACE}]*:", re.IGNORECASE)


def _lignes_de_code(lignes):
    """Pour chaque ligne, vrai si elle fait partie d'un bloc de code clos par des barrières (barrières comprises), comme OpenSpec."""
    masque = [False] * len(lignes)
    ouverte = None
    for i, ligne in enumerate(lignes):
        if ouverte is None:
            m = _BARRIERE.match(ligne)
            if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
                ouverte = (m.group(1)[0], len(m.group(1)))
                masque[i] = True
            continue
        masque[i] = True
        m = _BARRIERE_FERMANTE.match(ligne)
        if m and m.group(1)[0] == ouverte[0] and len(m.group(1)) >= ouverte[1]:
            ouverte = None
    return masque


def _exiger_blocs_surs(fichier, texte):
    """Lève CalculImpossible dès qu'un bloc de code pourrait faire disparaître une exigence : le Markdown n'est pas interprété plus finement."""
    lignes = _lignes(texte)
    # La ligne vide ajoutée n'est dans le code que si un bloc est resté ouvert.
    masque = _lignes_de_code(lignes + [""])
    if masque[-1]:
        raise CalculImpossible(f"{fichier.name} unreadable: code block never closed")
    for numero, (ligne, dans_le_code) in enumerate(zip(lignes, masque), 1):
        m = _BARRIERE_EN_TETE.match(ligne)
        if m and not _BARRIERE_EN_PLACE.fullmatch(m.group(1)) and not (m.group(2)[0] == "`" and "`" in m.group(3)):
            raise CalculImpossible(f"{fichier.name} unreadable: displaced code fence, line {numero}")
        if dans_le_code and (ligne.startswith(ENTETE) or _SECTION.match(ligne)):
            raise CalculImpossible(f"{fichier.name} unreadable: heading inside a code block, line {numero}")
        if not dans_le_code and _titre_douteux(ligne):
            raise CalculImpossible(f"{fichier.name} unreadable: doubtful heading, line {numero}")


def _titre_douteux(ligne):
    """Vrai pour un titre que cet outil et OpenSpec pourraient lire différemment : il est refusé plutôt que deviné."""
    if _TITRE_N2_N3.match(ligne) and not _TITRE_SUR.match(ligne):
        return True
    if _TITRE_D_EXIGENCE_APPROCHANT.match(ligne) and not ligne.startswith(ENTETE):
        return True
    if _EXIGENCE_A_DEUX_DIESES.match(ligne):
        return True
    return bool(_TITRE_DE_SECTION_APPROCHANT.match(ligne)) and not _SECTION.match(ligne)


def longueur(bloc):
    """Longueur du texte d'une exigence, comme `openspec validate --strict` la mesure une fois le delta fusionné (la fixture de l'oracle fait foi).

    Le texte est fait des lignes qui suivent le titre jusqu'au premier titre de niveau 1 à 6 hors bloc de code (le plus souvent « #### Scenario: »),
    rognées, jointes par « \\n », sans les lignes blanches, les lignes d'un bloc de code ni les lignes « **Clé** : » (gardées seulement si rien d'autre
    ne reste) ; un corps vide laisse le titre sans « ### ». Unités UTF-16 comme JavaScript."""
    lignes = _lignes(bloc)
    corps = lignes[1:]
    masque = _lignes_de_code(corps)
    gardees, metadonnees = [], []
    for ligne, dans_le_code in zip(corps, masque):
        if dans_le_code:
            continue
        if _TITRE_QUELCONQUE.match(ligne):
            break
        rognee = ligne.strip()
        if not rognee:
            continue
        (metadonnees if _METADONNEE.match(rognee) else gardees).append(rognee)
    texte = "\n".join(gardees or metadonnees) or lignes[0].lstrip("#").strip()
    return len(texte.encode("utf-16-le")) // 2


USAGE = "spec_drift: usage: spec_drift.py check | stamp <change>"
ENTETE_BASES = "# written by tools/spec_drift.py stamp; do not edit by hand"


class CalculImpossible(Exception):
    """Un fichier de openspec/ est absent ou illisible : code 3."""


def _lire(fichier):
    try:
        texte = fichier.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as erreur:
        raise CalculImpossible(f"{fichier.name} unreadable: {type(erreur).__name__}") from erreur
    _exiger_blocs_surs(fichier, texte)
    return texte


def _dossier_du_change(racine, change):
    """Dossier d'un change ouvert, ou None (inconnu, archivé ou nom qui sort de openspec/changes/)."""
    changes = Path(racine) / "openspec" / "changes"
    if not changes.is_dir():
        raise CalculImpossible("openspec/changes is missing")
    if change in ("", "archive") or change.startswith(".") or "/" in change or "\\" in change:
        return None
    dossier = changes / change
    return dossier if _is_folder(dossier) else None


def blocs_modified(racine, change):
    """Liste triée de (capacité, nom de base, nom, bloc du change) des blocs MODIFIED du change, deltas lus par capacité."""
    resultat = []
    dossier = _dossier_du_change(racine, change)
    for fichier in _deltas(dossier):
        delta = lire_delta(_lire(fichier))
        for nom, bloc in delta["MODIFIED"]:
            resultat.append((fichier.parent.name, nom_de_base(nom, delta["RENAMED"]), nom, bloc))
    return sorted(resultat, key=lambda e: (e[0], e[1]))


def stamp(racine, change, sortie):
    """Sous-commande stamp : écrit (ou retire) le seul bases.txt du change nommé ; rend le code de sortie."""
    try:
        if _dossier_du_change(racine, change) is None:
            sortie(f"spec_drift: unknown or archived change: {change}")
            return 2
        bases = Path(racine) / "openspec" / "changes" / change / "bases.txt"
        if bases.parent.is_symlink() or bases.is_symlink() or (bases.is_file() and bases.stat().st_nlink > 1):
            raise CalculImpossible("link on bases.txt or on the change folder: nothing is written")
        blocs = blocs_modified(racine, change)
        if not blocs:
            if bases.is_file():
                bases.unlink()
                sortie(f"spec_drift: no MODIFIED block: {change}: bases file removed")
            else:
                sortie(f"spec_drift: no MODIFIED block: {change}")
            return 0
        lignes = []
        attentes = []
        absents = []
        ajouts = _ajouts_des_autres(racine, change)
        nombre = 0
        for capacite, base, _, bloc in blocs:
            texte_base = bloc_de_base(racine, capacite, base)
            if texte_base is None:
                ajouteurs = ajouts.get((capacite, base), [])
                if ajouteurs:
                    lignes.append(f"{capacite}\t{base}\tattente\t{','.join(ajouteurs)}")
                    attentes.append(
                        f"spec_drift: notice: block skipped, requirement added by an open change: "
                        f"{change}: {capacite}: \"{base}\": {', '.join(ajouteurs)}"
                    )
                else:
                    absents.append(f"spec_drift: nothing is written: {change}: {capacite}: \"{base}\" missing from main")
                continue
            for ligne in difflib.unified_diff(
                texte_base.split("\n"), bloc.split("\n"), fromfile="main", tofile=change, lineterm=""
            ):
                sortie(ligne)
            lignes.append(f"{capacite}\t{base}\t{empreinte(texte_base)}")
            nombre += 1
        if absents:
            for phrase in absents:
                sortie(phrase)
            return 1
        bases.write_bytes(("\n".join([ENTETE_BASES] + lignes) + "\n").encode("utf-8"))
        for phrase in attentes:
            sortie(phrase)
        sortie(f"spec_drift: base recorded: {change}: {nombre} requirement(s)")
        return 0
    except (CalculImpossible, OSError, UnicodeDecodeError) as erreur:
        sortie(f"spec_drift: cannot compute ({erreur})")
        return 3


Constat = namedtuple("Constat", "genre change capacite exigence detail rouge")

_LIGNE_DE_BASE = re.compile(r"^([^\t]+)\t([^\t]+)\t([0-9a-fA-F]{64})$")
_LIGNE_D_ATTENTE = re.compile(r"^([^\t]+)\t([^\t]+)\tattente\t([^\t]+)$")
_RANG_SIGNALEMENT = {
    "no base": 0,
    "missing from main, added by an open change": 0,
    "too long": 1,
    "modified by several changes": 2,
}


def blocs_a_mesurer(racine, change):
    """Liste triée de (capacité, nom affiché, bloc) des blocs ADDED et MODIFIED du change ; le nom d'un bloc MODIFIED renommé dans son delta dit aussi son nom de base."""
    resultat = []
    dossier = _dossier_du_change(racine, change)
    for fichier in _deltas(dossier):
        delta = lire_delta(_lire(fichier))
        for nom, bloc in delta["ADDED"]:
            resultat.append((fichier.parent.name, nom, bloc))
        for nom, bloc in delta["MODIFIED"]:
            base = nom_de_base(nom, delta["RENAMED"])
            affiche = nom if base == nom else f"{nom} (renamed from {base})"
            resultat.append((fichier.parent.name, affiche, bloc))
    return sorted(resultat, key=lambda e: (e[0], e[1]))


def blocs_ajoutes(racine, change):
    """Ensemble des (capacité, nom) des blocs ADDED du change."""
    resultat = set()
    dossier = _dossier_du_change(racine, change)
    for fichier in _deltas(dossier):
        for nom, _ in lire_delta(_lire(fichier))["ADDED"]:
            resultat.add((fichier.parent.name, nom))
    return resultat


def _ajouts_des_autres(racine, change):
    """Dictionnaire {(capacité, nom): noms triés des autres changes ouverts qui l'ajoutent} (le change nommé est exclu)."""
    resultat = {}
    for autre in changes_ouverts(racine):
        if autre == change:
            continue
        for cle in blocs_ajoutes(racine, autre):
            resultat.setdefault(cle, []).append(autre)
    for noms in resultat.values():
        noms.sort()
    return resultat


def changes_ouverts(racine):
    """Noms triés des changes ouverts : les dossiers de openspec/changes/ autres que archive et les dossiers cachés."""
    changes = Path(racine) / "openspec" / "changes"
    if not changes.is_dir():
        raise CalculImpossible("openspec/changes is missing")
    return sorted(d.name for d in changes.iterdir() if d.name != "archive" and not d.name.startswith(".") and _is_folder(d))


def lire_bases(texte):
    """Lecture d'un bases.txt : (lignes lisibles (n, capacité, nom, valeur), numéros des lignes illisibles) ; les commentaires sont sautés.

    La valeur est l'empreinte (chaîne) d'une ligne de base, ou le tuple des noms de changes d'une ligne d'attente."""
    lignes = _lignes(texte)
    if lignes and lignes[-1] == "":
        lignes.pop()
    lisibles, illisibles = [], []
    for n, ligne in enumerate(lignes, 1):
        if ligne.startswith("#"):
            continue
        m = _LIGNE_DE_BASE.match(ligne)
        if m:
            lisibles.append((n, m.group(1), m.group(2), m.group(3)))
            continue
        m = _LIGNE_D_ATTENTE.match(ligne)
        if m:
            lisibles.append((n, m.group(1), m.group(2), tuple(x for x in m.group(3).split(",") if x)))
        else:
            illisibles.append(n)
    return lisibles, illisibles


def _cle_de_tri(constat):
    ligne = int(constat.detail) if constat.genre == "unreadable base line" else 0
    return (constat.change, constat.capacite, constat.exigence, ligne)


def constats(racine):
    """Constats de check sur l'arbre `racine` : liste de Constat, les rouges triés (change, capacité, nom) puis les signalements. N'écrit rien."""
    rouges, signalements = [], []
    modifiees = {}
    ouverts = changes_ouverts(racine)
    for change in ouverts:
        blocs = blocs_modified(racine, change)
        fichier = Path(racine) / "openspec" / "changes" / change / "bases.txt"
        lisibles, illisibles = lire_bases(_lire(fichier)) if fichier.is_file() else ([], [])
        notees = {}
        orphelines = []
        for _, capacite, nom, valeur in lisibles:
            if (capacite, nom) in notees:
                orphelines.append((capacite, nom))
            else:
                notees[(capacite, nom)] = valeur
        for capacite, nom, bloc in blocs_a_mesurer(racine, change):
            n = longueur(bloc)
            if n > LONGUEUR_MAX:
                signalements.append(Constat("too long", change, capacite, nom, str(n), False))
        presents = {(capacite, base) for capacite, base, _, _ in blocs}
        for n in illisibles:
            rouges.append(Constat("unreadable base line", change, "", "", str(n), True))
        for cle in notees:
            if cle not in presents:
                orphelines.append(cle)
        for capacite, nom in orphelines:
            rouges.append(Constat("orphan base line", change, capacite, nom, "", True))
        ajouts = _ajouts_des_autres(racine, change)
        for capacite, base in sorted(presents):
            modifiees.setdefault((capacite, base), []).append(change)
            texte_base = bloc_de_base(racine, capacite, base)
            valeur = notees.get((capacite, base))
            if isinstance(valeur, tuple):
                archives = [n for n in valeur if n not in ouverts]
                if archives:
                    rouges.append(Constat("no base after archive", change, capacite, base, ", ".join(archives), True))
                    continue
            if texte_base is None:
                ajouteurs = ajouts.get((capacite, base), [])
                if ajouteurs:
                    signalements.append(
                        Constat("missing from main, added by an open change", change, capacite, base, ", ".join(ajouteurs), False)
                    )
                    continue
                rouges.append(Constat("missing from main", change, capacite, base, "", True))
                if valeur is None or isinstance(valeur, tuple):
                    signalements.append(Constat("no base", change, capacite, base, "", False))
                continue
            if valeur is None or isinstance(valeur, tuple):
                signalements.append(Constat("no base", change, capacite, base, "", False))
            elif empreinte(texte_base) != valeur.lower():
                rouges.append(Constat("drift", change, capacite, base, "", True))
    for (capacite, base), noms in modifiees.items():
        if len(noms) > 1:
            signalements.append(Constat("modified by several changes", "", capacite, base, ", ".join(sorted(noms)), False))
    rouges.sort(key=_cle_de_tri)
    signalements.sort(key=lambda c: (_RANG_SIGNALEMENT[c.genre],) + _cle_de_tri(c))
    return rouges + signalements


def phrase(constat):
    """Phrase d'un constat."""
    c = constat
    tete = f"spec_drift: {'' if c.rouge else 'notice: '}{c.genre}: "
    if c.genre == "unreadable base line":
        return f"{tete}{c.change}: line {c.detail}"
    if c.genre == "modified by several changes":
        return f"{tete}{c.capacite}: \"{c.exigence}\": {c.detail}"
    if c.genre == "too long":
        return f"{tete}{c.change}: {c.capacite}: \"{c.exigence}\": {c.detail} characters (more than {LONGUEUR_MAX})"
    if c.genre in ("no base after archive", "missing from main, added by an open change"):
        return f"{tete}{c.change}: {c.capacite}: \"{c.exigence}\": {c.detail}"
    suite = ": the requirement of main has changed since the recorded base" if c.genre == "drift" else ""
    return f"{tete}{c.change}: {c.capacite}: \"{c.exigence}\"{suite}"


def check(racine, sortie):
    """Sous-commande check : ne met en forme que les constats, n'écrit rien ; rend le code de sortie."""
    try:
        trouves = constats(racine)
    except (CalculImpossible, OSError, UnicodeDecodeError) as erreur:
        sortie(f"spec_drift: cannot compute ({erreur})")
        return 3
    for constat in trouves:
        sortie(phrase(constat))
    rouges = sum(1 for c in trouves if c.rouge)
    sortie(f"spec_drift: {rouges} difference(s)" if rouges else "spec_drift: no difference in the parts read")
    return 1 if rouges else 0


def version_line(project):
    """The line that proves which version ran on `project`, or None when the project names no version (no workshop.version). The commit is given only
    when this file is in the installed version of that commit (the folder has its name) and still read-only, as install_version.py left it."""
    pinned = Path(project) / "workshop.version"
    if not os.path.lexists(pinned):
        return None
    tool = Path(__file__).resolve()
    try:
        commit = pinned.read_text(encoding="utf-8").strip()
        sealed = not tool.stat().st_mode & 0o222
    except (OSError, UnicodeError):
        commit, sealed = "", False
    if re.fullmatch(r"[0-9a-f]{40}", commit) and tool.parents[1].name == commit and sealed:
        return f"spec_drift : version {commit}"
    return "spec_drift : version NON PROUVÉE (outil hors de la version installée que nomme workshop.version, ou modifiable)"


def main(argv, root=None, output=print):
    """Point d'entrée ; l'arbre lu est le dossier courant. `root` (arbre) et `output` (une ligne à la fois) ne servent qu'aux tests."""
    if root is None:
        root = Path.cwd()
        line = version_line(root) if argv == ["check"] else None
        if line:
            output(line)
    if argv == ["check"]:
        return check(root, output)
    if len(argv) == 2 and argv[0] == "stamp":
        return stamp(root, argv[1], output)
    output(USAGE)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
