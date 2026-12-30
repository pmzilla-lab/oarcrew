#!/usr/bin/env python3
"""Pilotage de plusieurs sessions en parallèle.

    uv run tools/pilot.py [--language fr|en] status
    uv run tools/pilot.py [--language fr|en] freeze --check
    uv run tools/pilot.py [--language fr|en] freeze --wait <minutes>
    uv run tools/pilot.py [--language fr|en] note <branche> "<texte>"
    uv run tools/pilot.py [--language fr|en] note <branche> --clear

`status` liste, depuis Git à chaque appel (jamais un registre), le dépôt et chaque worktree lié autre que le dossier d'exécution :
dossier (relatif au dossier du lab), branche, lien (R-<n> d'après le nom de la branche, `change <nom>` suivi de la ligne que
l'instantané de la file de travail nomme pour ce change), état (propre ou nombre de fichiers modifiés), avance et retard sur main, âge
du dernier commit, processus qui ont leur dossier courant dans le worktree (occupé, libre, inconnu), « fusionnée, à retirer » et la note
de passage de relais ; puis le verrou de fin de branche et le dossier d'exécution. Aucun chemin absolu, aucun nom de fichier, aucun
numéro de processus n'est affiché. Hors ligne : ni réseau, ni `gh`.

`freeze --check` rend 0 quand aucune fin de branche ne tient le verrou, quand l'appelant porte son jeton (FINISH_LOCK_TOKEN) ou quand la
règle du projet ne couvre pas le worktree du dossier courant ; 4 quand elle le couvre. `freeze --wait <minutes>` (1 à 120) répète le
contrôle jusqu'à ce que ce soit libre ou que les minutes soient écoulées. Un verrou que le projet dit périmé compte comme libre et est signalé.
`gestes` liste en lecture seule les gestes du tableau « En attente » du fichier des gestes en attente : identifiant, geste, commande, ce qu'il
débloque, décision ; `status` ajoute la ligne « gestes en attente : <n> » quand le fichier est lisible, rien sinon.
`note` pose ou retire une ligne par worktree (200 caractères au plus), contrôlée par le projet et par le motif des clés de ticket, rangée
dans un dossier du dossier Git commun (propriétaire seul).

La part du projet est lue dans `pilot_project.py`, à côté de l'outil (liens de l'outil suivis, jamais cherché sur le chemin d'import) :
NOTES_FOLDER, SNAPSHOT_FILE, PENDING_FILE (sous le dossier du lab), read_lock, clock_text, freeze_scope, freezes, note_has_name.
docs/setup.md donne leur contrat. Un arrêt ou une réponse hors contrat de ce module n'est jamais lu comme « libre ».

L'outil n'écrit que les notes : jamais dans Git, jamais le verrou de fin, aucun lancement de script.

Codes de sortie : 0 fait ; 1 le module du projet s'est arrêté ou a répondu hors contrat ; 2 usage ; 3 hors d'un dépôt ; 4 gel : une fin de
branche est en cours ; 5 note refusée ; 6 contrôle de la note impossible ; 7 aucun worktree pour la branche de la note ; 8 écriture de la note
impossible ; 9 fichier des gestes introuvable, illisible ou sans section « En attente » (`gestes` seulement) ; 78 module du projet refusé.

Variables : PILOT_NOW (secondes, horloge imposée, tests), PILOT_LSOF (commande qui liste les dossiers courants au format `lsof -F pn`,
défaut `lsof -w -n -P -d cwd -F pn`), PILOT_POLL_SECONDS (intervalle de `--wait`, 30 par défaut), PILOT_WAIT_UNIT_SECONDS (secondes par
« minute » de `--wait`, 60 par défaut ; tests), FINISH_LOCK_TOKEN, PILOT_GESTES (fichier des gestes ; tests).
"""
import argparse
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab_paths  # noqa: E402
from messages import Messages, add_language_option  # noqa: E402
from pilot_messages import CATALOGS  # noqa: E402

PROJECT_FILE = "pilot_project.py"
PROJECT_NAMES = ("NOTES_FOLDER", "SNAPSHOT_FILE", "PENDING_FILE", "read_lock", "clock_text", "freeze_scope", "freezes", "note_has_name")
NOTE_MAX = 200
project = None
GIT_TIMEOUT = 30
# Clé de ticket : deux majuscules ou plus, un tiret, un numéro.
TICKET_KEY = re.compile(r"(?<![A-Za-z0-9_])[A-Z]{2,}-\d+")


class Stop(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def now():
    voulu = os.environ.get("PILOT_NOW", "")
    return int(voulu) if voulu.isdigit() else int(time.time())


def git(dossier, *args):
    """(code, sortie). Lecture seule : les verrous optionnels de Git sont coupés pour ne jamais réécrire l'index."""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    try:
        r = subprocess.run(["git", "-C", str(dossier), *args], capture_output=True, text=True, env=env, timeout=GIT_TIMEOUT,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return r.returncode, r.stdout


# --- le dépôt et ses worktrees ------------------------------------------------------------------------------------------------

def find_common(t):
    code, sortie = git(Path.cwd(), "rev-parse", "--path-format=absolute", "--git-common-dir")
    lignes = sortie.splitlines()
    if code != 0 or len(lignes) != 1 or not os.path.isabs(lignes[0]):
        raise Stop(3, t("no_repo"))
    return Path(lignes[0])


def list_worktrees(main):
    """Les entrées de `git worktree list --porcelain` : dossier (chemin réel), sommet et branche courte (None si détachée)."""
    code, sortie = git(main, "worktree", "list", "--porcelain")
    entrees, courante = [], None
    for ligne in sortie.splitlines() + [""]:
        if ligne.startswith("worktree "):
            courante = {"path": os.path.realpath(ligne[9:]), "head": "", "branch": None}
        elif courante is not None and ligne.startswith("HEAD "):
            courante["head"] = ligne[5:]
        elif courante is not None and ligne.startswith("branch "):
            courante["branch"] = ligne[7:].removeprefix("refs/heads/")
        elif ligne == "" and courante is not None:
            entrees.append(courante)
            courante = None
    return entrees


# --- le module du projet et le verrou de fin de branche (lecture seule) -------------------------------------------------------

def read_file(chemin):
    try:
        return Path(chemin).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def load_project(t):
    """The project module beside the tool, loaded by its file path; code 78 when it cannot serve."""
    def refused(key, **values):
        return Stop(78, t("project_refused", reason=t(key, **values)))

    path = Path(__file__).resolve().parent / PROJECT_FILE
    if not path.is_file():
        raise refused("reason_absent")
    try:
        spec = importlib.util.spec_from_file_location("pilot_project", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules["pilot_project"] = module
        spec.loader.exec_module(module)
    except KeyboardInterrupt:
        raise
    except BaseException:   # a stop of the module, whatever its code, is a failure
        raise refused("reason_unreadable") from None
    for name in PROJECT_NAMES:
        if not hasattr(module, name):
            raise refused("reason_name_missing", name=name)
    return module


def ensure_project(t=None):
    """The project module, loaded at first need: a caller that imports the pilot does not go through main()."""
    global project
    if project is None:
        project = load_project(t or Messages(CATALOGS))
    return project


def call_project(t, name, *args, **kwargs):
    function = getattr(ensure_project(t), name)
    try:
        return function(*args, **kwargs)
    except SystemExit:
        raise Stop(1, t("project_stopped", name=name)) from None


def bad_answer(t, name):
    return Stop(1, t("project_answer", name=name))


def read_lock(common, t):
    lock = call_project(t, "read_lock", common, now())
    if lock is not None and not (isinstance(lock, dict) and {"branch", "start", "stale"} <= set(lock) and type(lock["stale"]) is bool):
        raise bad_answer(t, "read_lock")
    return lock


def read_scope(common, t):
    scope = call_project(t, "freeze_scope", common, now())
    keys = {"branch", "start", "token", "worktrees", "stale", "held"}
    if not (isinstance(scope, dict) and keys <= set(scope) and type(scope["stale"]) is bool and type(scope["held"]) is bool
            and not (scope["stale"] and scope["held"]) and isinstance(scope["worktrees"], list)):
        raise bad_answer(t, "freeze_scope")
    return scope


def clock_text(start, t):
    """The time shown never changes the judgement: any failure of the project gives an unknown time."""
    try:
        text = ensure_project(t).clock_text(start if start is not None else now())
    except KeyboardInterrupt:
        raise
    except BaseException:
        text = None
    return text if isinstance(text, str) and text else t("unknown_time")


# --- status ---------------------------------------------------------------------------------------------------------------------

def load_changes():
    """change -> R-<n> d'après l'instantané du lecteur de la file (lecture du fichier seulement) ; vide si absent ou illisible."""
    try:
        donnees = json.loads((lab_paths.data_folder() / project.SNAPSHOT_FILE).read_text(encoding="utf-8"))
        liens = {}
        for issue in donnees["issues"]:
            titre = re.match(r"R-(\d+)\b", issue.get("title") or "")
            change = re.search(r"^change:[ \t]*(\S+)[ \t]*$", issue.get("body") or "", re.M)
            if titre and change:
                liens.setdefault(change.group(1).strip("'\""), f"R-{titre.group(1)}")
        return liens
    except Exception:   # instantané absent, illisible ou d'une forme inconnue : pas de lien, jamais d'erreur
        return {}


def link_of(branche, liens, t):
    if branche is None:
        return t("link_none")
    m = re.fullmatch(r"chore/spec-r(\d+)", branche) or re.fullmatch(r"chore/r(\d+)-[a-z0-9][a-z0-9-]*", branche)
    if m:
        return f"R-{m.group(1)}"
    m = re.fullmatch(r"feat/(.+)", branche)
    if m:
        texte = t("link_change", change=m.group(1))
        return f"{texte} ({liens[m.group(1)]})" if m.group(1) in liens else texte
    return t("link_none")


def dirty_count(dossier):
    code, sortie = git(dossier, "status", "--porcelain", "--untracked-files=all")
    return len([l for l in sortie.splitlines() if l.strip()]) if code == 0 else 0


def age_text(sommet, dossier, t):
    code, sortie = git(dossier, "log", "-1", "--format=%ct", sommet)
    if code != 0 or not sortie.strip().isdigit():
        return None
    ecart = max(0, now() - int(sortie.strip()))
    if ecart < 3600:
        return t("age_min", n=ecart // 60)
    if ecart < 86400:
        return t("age_hour", n=ecart // 3600)
    return t("age_day", n=ecart // 86400)


def ahead_behind(dossier, sommet):
    code, sortie = git(dossier, "rev-list", "--left-right", "--count", f"main...{sommet}")
    morceaux = sortie.split()
    return (int(morceaux[1]), int(morceaux[0])) if code == 0 and len(morceaux) == 2 else None


def merged_tips(dossier):
    """Sommets de branche entrés dans main par une fusion sans avance rapide (seconds parents de l'historique de premier parent)."""
    code, sortie = git(dossier, "log", "--first-parent", "--merges", "--format=%P", "-n", "2000", "main")
    pris = set()
    if code == 0:
        for ligne in sortie.splitlines():
            pris.update(ligne.split()[1:])
    return pris


def busy_map(worktrees):
    """chemin -> True/False, ou None pour tous si le listage est impossible."""
    commande = os.environ.get("PILOT_LSOF") or "lsof -w -n -P -d cwd -F pn"
    try:
        r = subprocess.run(shlex.split(commande), capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if r.returncode != 0:
        return None
    occupes, pid = set(), ""
    for ligne in r.stdout.splitlines():
        if ligne.startswith("p"):
            pid = ligne[1:]
        elif ligne.startswith("n") and pid != str(os.getpid()):
            chemin = ligne[1:]
            for wt in worktrees:
                if (chemin + "/").startswith(wt + "/"):
                    occupes.add(wt)
    return occupes


def note_file(common, branche):
    return common / project.NOTES_FOLDER / branche.replace("%", "%25").replace("/", "%2F")


def cmd_status(args, t):
    common = find_common(t)
    principal = common.parent
    contenu = principal
    labo = lab_paths.lab_folder(contenu)
    dossier_exec = os.path.realpath(lab_paths.run_tree(contenu))
    entrees = list_worktrees(principal)
    liens = load_changes()
    fusionnes = merged_tips(principal)
    liees = [e for e in entrees[1:] if e["path"] != dossier_exec]
    occupes = busy_map([e["path"] for e in liees])
    lignes = [t("header", n=len(liees))]
    for e in liees:
        nom = os.path.relpath(e["path"], labo)
        if nom.startswith(".."):
            nom = os.path.basename(e["path"])
        branche = e["branch"]
        k = dirty_count(e["path"])
        champs = [nom, branche or t("detached"), link_of(branche, liens, t), t("dirty", k=k) if k else t("clean")]
        ab = ahead_behind(e["path"], e["head"] or "HEAD")
        if ab:
            champs.append(t("ahead_behind", a=ab[0], b=ab[1]))
        age = age_text(e["head"] or "HEAD", e["path"], t)
        if age:
            champs.append(t("last_commit", d=age))
        champs.append(t("unknown") if occupes is None else (t("busy") if e["path"] in occupes else t("free")))
        if branche and e["head"] in fusionnes:
            champs.append(t("merged"))
        if branche:
            texte = read_file(note_file(common, branche))
            if texte:
                champs.append(t("note_field", text=texte))
        lignes.append(" | ".join(champs))
    if entrees:
        principal_branche = entrees[0]["branch"] or t("detached")
        k = dirty_count(entrees[0]["path"])
        lignes.append(t("workspace", branch=principal_branche, state=t("dirty", k=k) if k else t("clean")))
    verrou = read_lock(common, t)
    if verrou is None:
        lignes.append(t("lock_none"))
    elif verrou["stale"]:
        lignes.append(t("lock_stale", branch=verrou["branch"]))
    else:
        lignes.append(t("lock_held", branch=verrou["branch"], time=clock_text(verrou["start"], t)))
    lignes.append(t("run_present") if any(e["path"] == dossier_exec for e in entrees) else t("run_absent"))
    try:
        lignes.append(t("gestes_count", n=len(read_gestes(t))))
    except Stop:   # file absente ou sans section : aucune ligne, jamais d'erreur dans status
        pass
    print("\n".join(lignes))
    return 0


# --- freeze -----------------------------------------------------------------------------------------------------------------------

def freeze_state(common, t=None):
    """('libre', None) ; ('perime', verrou) ; ('tenu', verrou) ; ('autre', verrou). L'appelant qui porte le jeton du verrou est libre.
    Une seule lecture du verrou : le même `scope` est passé à la règle du projet, la décision et le message s'accordent."""
    t = t or Messages(CATALOGS)
    scope = read_scope(common, t)
    verrou = {"branch": scope["branch"], "start": scope["start"], "token": scope["token"], "worktrees": scope["worktrees"]}
    if scope["stale"]:
        return "perime", verrou
    if not scope["held"]:
        return "libre", None
    jeton = os.environ.get("FINISH_LOCK_TOKEN", "")
    if jeton and jeton == scope["token"]:
        return "libre", verrou
    code, sortie = git(Path.cwd(), "rev-parse", "--show-toplevel")
    sommet = sortie.strip() if code == 0 and sortie.strip() else str(Path.cwd())
    answer = call_project(t, "freezes", common, sommet, jeton, protected=True, now=now(), scope=scope)
    if answer is None:
        return "autre", verrou
    if answer is not scope:
        raise bad_answer(t, "freezes")
    return "tenu", verrou


def freeze_report(etat, verrou, t):
    """Écrit la ligne du contrôle et rend le code de sortie."""
    if etat == "tenu":
        print(t("freeze_running", branch=verrou["branch"], time=clock_text(verrou["start"], t)), file=sys.stderr)
        return 4
    if etat == "autre":
        print(t("freeze_other", n=len(verrou["worktrees"])))
        return 0
    print(t("freeze_stale") if etat == "perime" else t("freeze_free"))
    return 0


def cmd_freeze(args, t):
    common = find_common(t)
    if args.check:
        return freeze_report(*freeze_state(common, t), t)
    texte = args.wait
    if not re.fullmatch(r"[1-9][0-9]{0,2}", texte) or not 1 <= int(texte) <= 120:
        raise Stop(2, t("wait_range"))
    minutes = int(texte)
    try:
        unite = float(os.environ.get("PILOT_WAIT_UNIT_SECONDS", "60"))
        intervalle = float(os.environ.get("PILOT_POLL_SECONDS", "30"))
    except ValueError:
        unite, intervalle = 60.0, 30.0
    fin = time.monotonic() + minutes * unite
    while True:
        etat, verrou = freeze_state(common, t)
        if etat != "tenu":
            return freeze_report(etat, verrou, t)
        reste = fin - time.monotonic()
        if reste <= 0:
            print(t("freeze_wait_spent", minutes=minutes), file=sys.stderr)
            return 4
        time.sleep(max(0.0, min(intervalle, reste)))


# --- note -------------------------------------------------------------------------------------------------------------------------

def guard_finds(text):
    """True when the project finds a name or identifier, or the text holds a ticket key; Stop(6) when the check cannot judge."""
    try:
        found = ensure_project().note_has_name(text)
    except KeyboardInterrupt:
        raise
    except BaseException:   # a stop of the module included
        raise Stop(6, "") from None
    if type(found) is not bool:
        raise Stop(6, "")
    return found or TICKET_KEY.search(text) is not None


def cmd_note(args, t):
    if args.clear == (args.text is not None):
        raise Stop(2, t("note_usage"))
    if not args.clear and (len(args.text) > NOTE_MAX or "\n" in args.text or "\r" in args.text or not args.text.strip()):
        raise Stop(2, t("note_usage"))
    common = find_common(t)
    principal = common.parent
    dossier_exec = os.path.realpath(lab_paths.run_tree(principal))
    if not any(e["branch"] == args.branch and e["path"] != dossier_exec for e in list_worktrees(principal)[1:]):
        raise Stop(7, t("note_no_worktree", branch=args.branch))
    fichier = note_file(common, args.branch)
    if args.clear:
        try:
            fichier.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            raise Stop(8, t("note_write_failed")) from None
        print(t("note_cleared"))
        return 0
    try:
        trouve = guard_finds(args.text)
    except Stop as e:
        raise Stop(6, t("note_guard_impossible")) from e
    if trouve:
        raise Stop(5, t("note_refused"))
    try:
        dossier = fichier.parent
        dossier.mkdir(mode=0o700, exist_ok=True)
        os.chmod(dossier, 0o700)
        temporaire = dossier / f".tmp-{os.getpid()}"
        fd = os.open(temporaire, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(args.text.strip() + "\n")
        os.replace(temporaire, fichier)
    except OSError:
        raise Stop(8, t("note_write_failed")) from None
    print(t("note_saved"))
    return 0


# --- gestes en attente ----------------------------------------------------------------------------------------------------------

def gestes_file():
    voulu = os.environ.get("PILOT_GESTES", "")
    if voulu:
        return Path(voulu).expanduser()
    return lab_paths.lab_folder(lab_paths.content_root()) / project.PENDING_FILE


def read_gestes(t):
    """Gestes du tableau « En attente » : liste de dicts (id, geste, commande, debloque, decision), ceux dont l'identifiant est barré exclus.
    Stop(9) si le fichier est absent, illisible ou sans section « En attente »."""
    try:
        lignes = gestes_file().read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError, lab_paths.LabPathsError):
        raise Stop(9, t("gestes_missing")) from None
    dedans, trouve, gestes = False, False, []
    for ligne in lignes:
        if re.match(r"##\s+En attente\s*$", ligne):
            dedans, trouve = True, True
        elif ligne.startswith("## "):
            dedans = False
        elif dedans and ligne.startswith("|") and not re.fullmatch(r"\|[-|: ]+\|?\s*", ligne):
            cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
            if len(cellules) < 5 or cellules[0] == "#" or "~~" in cellules[0]:
                continue
            gestes.append({"id": cellules[0], "geste": cellules[1], "commande": " | ".join(cellules[2:-2]).replace("`", ""),
                           "debloque": cellules[-2], "decision": cellules[-1]})
    if not trouve:
        raise Stop(9, t("gestes_format"))
    return gestes


def cmd_gestes(args, t):
    gestes = read_gestes(t)
    if not gestes:
        print(t("gestes_none"))
        return 0
    lignes = [t("gestes_header", n=len(gestes))]
    for g in gestes:
        lignes += [f"{g['id']} | {g['geste']}", t("gestes_command", text=g["commande"]), t("gestes_unblocks", text=g["debloque"]),
                   t("gestes_decision", text=g["decision"])]
    print("\n".join(lignes))
    return 0


# --- ligne de commande ------------------------------------------------------------------------------------------------------------

def build_parser():
    p = argparse.ArgumentParser(prog="pilot.py", description="Steering several sessions: state of the worktrees, test freeze, notes.")
    add_language_option(p)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="lists the worktrees, the finish lock and the run tree")
    f = sub.add_parser("freeze", help="checks or waits for the end of a branch finish")
    g = f.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--wait", metavar="MINUTES")
    sub.add_parser("gestes", help="lists the pending gestures (file outside the repository, read-only)")
    n = sub.add_parser("note", help="sets or removes the note of a worktree")
    n.add_argument("branch")
    n.add_argument("text", nargs="?")
    n.add_argument("--clear", action="store_true")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    t = Messages(CATALOGS, args.language)
    global project
    try:
        project = load_project(t)
        return {"status": cmd_status, "freeze": cmd_freeze, "note": cmd_note, "gestes": cmd_gestes}[args.cmd](args, t)
    except Stop as e:
        if e.message:
            print(e.message, file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())