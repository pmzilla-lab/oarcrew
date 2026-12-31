#!/usr/bin/env python3
"""
Morning measures: the scripts the author launched on a day, and the spec to production delay.

    python3 -I tools/author_measures.py bilan
    python3 -I tools/author_measures.py bilan --jour 2026-12-05 --json --language en
    python3 -I tools/author_measures.py record --name <name> --family <family> --code <n> [--dry-run]

Réglages du projet : night_settings.json, à côté de l'outil, lu par night_settings.py (fuseau, heure où finit la nuit, dossier des étapes, préfixes des
branches de code). Le jour et les heures sont ceux du fuseau du projet.

Le délai spec -> production : pour chaque fusion de code sur main (premier parent, sujet « Merge branch '<branche>' », branche portant un des préfixes du projet),
du début de son change (la date d'auteur du plus ancien commit qui ajoute openspec/changes/<change>/proposal.md) à l'heure de commit de la fusion ; pour une fusion qui apporte
l'archive du change, du même début à cette fusion. `bilan` ajoute UNE ligne JSON par fusion manquante au journal `mesures/livraison.jsonl` du dossier de données (hors Git,
propriétaire seul) : format 1, sommet, heure (UTC), type, change, besoin_h, change_archive, change_h ; jamais un nom de branche ni de personne. Un sommet déjà écrit ne l'est pas deux
fois ; les lignes de plus d'un an sont retirées à l'écriture. `bilan` rattrape sa fenêtre avant d'imprimer.

Launches of a day: <steps folder>/launches.tsv, one line per launch (date with offset, name, family, real or dry-run, code), written by the
step template or by `record` for a bare command. The day is the one of the project's time zone. Families: reserved, machine, other; the subjects
of `launches.reserved_subjects` (workshop.json of the content folder, lower-case words) count as reserved, any other word as other. States: ok; none
(no log covers the day); unknown (damaged or unreadable log, or refused settings). Neither of the last two is ever shown as 0. The former key
`gestures` always answers unknown.

`bilan_matin(jour)` rend les trois parties du résumé du matin pour la nuit qui suit le jour `jour` (les lancements sont ceux de `jour`, les fusions celles de `jour` à l'heure de fin
de nuit au lendemain à la même heure, le délai celui des 14 jours qui finissent là). Chaque partie dit son état : ok, none (délai) ou unknown ; une source illisible ou des réglages
refusés donnent unknown sans arrêt. Une source n'est absente que si elle est introuvable : tout autre échec de lecture la rend inconnue. Lecture seule, sauf `rattraper=True` qui écrit
les lignes manquantes du journal de mesure (la ligne de commande `bilan` seule le demande).

Codes de sortie : bilan 0 imprimé, 1 imprimé avec une source illisible ou des réglages refusés, 2 usage ; record 0 écrit, 1 non écrit, 2 usage.

Phrases clés : voir tools/author_measures_messages.py.
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import fcntl
import json
import math
import os
import re
import statistics
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import delivery_lead_times  # noqa: E402
import lab_paths  # noqa: E402
import night_settings  # noqa: E402
import workshop_settings  # noqa: E402
from messages import Messages, add_language_option, check_catalogs  # noqa: E402,F401
from author_measures_messages import CATALOGS  # noqa: E402

FORMAT = 1
DOSSIER = "mesures"
FICHIER = "livraison.jsonl"
VERROU = "livraison.lock"
GARDE_JOURS = 365
FENETRE_JOURS = 14
HEX40 = re.compile(r"[0-9a-f]{40}")
JOUR_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
HEURE_ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
ARCHIVE = re.compile(r"^openspec/changes/archive/\d{4}-\d{2}-\d{2}-([^/]+)/proposal\.md$")
SOMMETS_RAPPORT = re.compile(r"\|\s*([0-9a-f]{12})\s*->\s*([0-9a-f]{12})\s*\|")
LAUNCH_LOG = "launches.tsv"
FAMILIES = ("reserved", "machine", "other")
LAUNCH_WORD = re.compile(r"[A-Za-z0-9._-]+")
LAUNCH_MODES = ("real", "dry-run")
LAUNCH_TIME = "%Y-%m-%dT%H:%M:%S%z"
SUBJECT = re.compile(r"[a-z][a-z0-9_-]*")


class MesureImpossible(Exception):
    """Une lecture ou une écriture a échoué ; `kind` : git, journal, etapes, settings (le type seulement, jamais le texte d'origine)."""

    def __init__(self, kind="git"):
        super().__init__(kind)
        self.kind = kind


def _settings():
    """The settings of the project; MesureImpossible('settings') when they are refused."""
    try:
        return night_settings.read()
    except night_settings.SettingsError:
        raise MesureImpossible("settings") from None


# --- statistiques (pures) --------------------------------------------------------------------------------------------------------

def resume(valeurs):
    """{median, p90, n} d'une liste d'heures (médiane et 90e centile au rang le plus proche, une décimale), None sans valeur."""
    v = sorted(valeurs)
    if not v:
        return None
    return {"median": round(statistics.median(v), 1), "p90": round(v[math.ceil(0.9 * len(v)) - 1], 1), "n": len(v)}


# --- the launches of a day ---------------------------------------------------------------------------------------------------------

def steps_folder(content=None):
    content = lab_paths.content_root() if content is None else content
    return lab_paths.lab_folder(content) / _settings()["files"]["steps"]


def _reserved_subjects(root):
    """The reserved subjects the project adds; MesureImpossible('settings') when the section is refused."""
    path = Path(root) / workshop_settings.NAME
    if not path.exists() and not path.is_symlink():
        return []
    try:
        if set(workshop_settings.keys(root, "launches")) - {"reserved_subjects"}:
            raise MesureImpossible("settings")
        subjects = workshop_settings.read_optional(root, "launches", "reserved_subjects", list, [])
    except workshop_settings.SettingsError:
        raise MesureImpossible("settings") from None
    if not all(SUBJECT.fullmatch(subject) for subject in subjects):
        raise MesureImpossible("settings")
    return subjects


def _launch(line, zone):
    """(day in the zone, family, real or dry-run) of one line of the log; ValueError when it cannot be read."""
    stamp, name, family, mode, code = line.split("\t")
    if not (LAUNCH_WORD.fullmatch(name) and LAUNCH_WORD.fullmatch(family) and mode in LAUNCH_MODES and code.isdigit()):
        raise ValueError
    return dt.datetime.strptime(stamp, LAUNCH_TIME).astimezone(zone).date(), family, mode


def launches_of_day(day, steps, content, zone):
    """The counts of `day`, {"state": "none"} when no log covers it; MesureImpossible when the log or the settings are refused."""
    reserved = {"reserved", *_reserved_subjects(content)}
    try:
        lines = (Path(steps) / LAUNCH_LOG).read_text(encoding="utf-8").splitlines()
        rows = [_launch(line, zone) for line in lines]
    except FileNotFoundError:
        return {"state": "none"}
    except (OSError, ValueError):
        raise MesureImpossible("journal") from None
    if not rows or rows[0][0] > day:
        return {"state": "none"}
    counts = dict.fromkeys(FAMILIES, 0)
    dry_runs = 0
    for found, family, mode in rows:
        if found != day:
            continue
        if mode == "dry-run":
            dry_runs += 1
        else:
            counts["reserved" if family in reserved else family if family in counts else "other"] += 1
    return {"state": "ok", "total": sum(counts.values()), **counts, "dry_runs": dry_runs}


def record_launch(name, family, code, dry_run=False):
    """Append the line of a bare command; MesureImpossible when the settings or the log refuse."""
    zone = ZoneInfo(_settings()["time_zone"])
    fields = (dt.datetime.now(zone).strftime(LAUNCH_TIME), name, family, "dry-run" if dry_run else "real", str(code))
    try:
        with open(steps_folder() / LAUNCH_LOG, "a", encoding="utf-8") as sink:
            sink.write("\t".join(fields) + "\n")
    except (OSError, lab_paths.LabPathsError):
        raise MesureImpossible("journal") from None


# --- M2 : le délai de chaque fusion ----------------------------------------------------------------------------------------------

def _git(ws, *args):
    code, sortie = delivery_lead_times.git(ws, *args)
    if code != 0:
        raise MesureImpossible("git")
    return sortie


def _heures(debut, fin):
    return round((fin - debut) / 3600, 1)


def _debut(ws, rev, change, cache):
    """La date d'auteur du plus ancien commit atteignable depuis `rev` qui ajoute la proposition du change ; None sans un tel commit."""
    if change not in cache:
        sortie = _git(ws, "log", rev, "--no-renames", "--diff-filter=A", "--format=%at", "--", f"openspec/changes/{change}/proposal.md")
        dates = [int(x) for x in sortie.split() if x.isdigit()]
        cache[change] = min(dates) if dates else None
    return cache[change]


def _fusions_de_la_plage(ws, de, a):
    sortie = _git(ws, "log", f"{de}..{a}", "--first-parent", "--format=%H%x1f%ct%x1f%P%x1f%s")
    trouvees = []
    for ligne in sortie.splitlines():
        champs = ligne.split("\x1f", 3)
        if len(champs) != 4 or not champs[1].isdigit():
            continue
        parents = champs[2].split()
        m = delivery_lead_times.BRANCHE_DE_FUSION.match(champs[3])
        if len(parents) >= 2 and m and m.group(1).startswith(delivery_lead_times.TYPES_DE_CODE):
            trouvees.append((champs[0], int(champs[1]), parents[0], parents[1], m.group(1)))
    return trouvees


def _mesurer(ws, rev, fusions):
    """Les lignes de mesure des fusions données (tuples de delivery_lead_times._fusions_de_code)."""
    if not fusions:
        return []
    specs = delivery_lead_times._fusions_de_specs(ws)
    cache, lignes = {}, []
    for sommet, heure, premier, _second, branche in fusions:
        try:
            change = delivery_lead_times._change_de_la_fusion(ws, premier, sommet, branche, specs)
        except delivery_lead_times.DelaisImpossible:
            raise MesureImpossible("git") from None
        ajoutes = _git(ws, "diff", "--name-only", "--diff-filter=A", "--no-renames", premier, sommet).splitlines()
        archives = [m.group(1) for m in (ARCHIVE.match(c.strip()) for c in ajoutes) if m]
        archive = archives[0] if len(archives) == 1 else None
        debut = _debut(ws, rev, change, cache) if change else None
        if change and debut is None:
            change = None
        besoin = None
        if change and debut is not None:
            suivi = archive == change and _git_existe(ws, f"{premier}:openspec/changes/{change}/proposal.md")
            besoin = None if suivi else _heures(debut, heure)
        debut_archive = _debut(ws, rev, archive, cache) if archive else None
        lignes.append({"sommet": sommet, "heure_ts": heure, "type": branche.split("/", 1)[0], "change": change, "besoin_h": besoin,
                       "change_archive": archive if debut_archive is not None else None,
                       "change_h": _heures(debut_archive, heure) if debut_archive is not None else None})
    return lignes


def _git_existe(ws, objet):
    code, _ = delivery_lead_times.git(ws, "cat-file", "-e", objet)
    return code == 0


def chemin_du_journal():
    return lab_paths.data_folder() / DOSSIER / FICHIER


def _secondes(heure):
    return calendar.timegm(time.strptime(heure, "%Y-%m-%dT%H:%M:%SZ"))


def read_log(path=None):
    """Les lignes du journal de mesure ; [] s'il est introuvable ; MesureImpossible('journal') quand il est illisible."""
    path = path or chemin_du_journal()
    lignes = []
    try:
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        for brut in text.splitlines():
            if not brut.strip():
                continue
            objet = json.loads(brut)
            if not isinstance(objet, dict) or not HEX40.fullmatch(str(objet.get("sommet", ""))) or not HEURE_ISO.fullmatch(str(objet.get("heure", ""))):
                raise ValueError
            lignes.append(objet)
    except (OSError, ValueError):
        raise MesureImpossible("journal") from None
    return lignes


def _write_log(nouvelles, maintenant):
    """Ajoute les lignes (sommets nouveaux seulement), retire celles de plus d'un an, remplace le fichier de façon atomique sous verrou. Rend le nombre de lignes ajoutées."""
    chemin = chemin_du_journal()
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(chemin.parent, 0o700)
        with open(chemin.parent / VERROU, "a") as verrou:
            fcntl.flock(verrou, fcntl.LOCK_EX)
            existantes = read_log(chemin)
            connus = {x["sommet"] for x in existantes}
            ajoutees = [x for x in nouvelles if x["sommet"] not in connus]
            limite = maintenant - GARDE_JOURS * 86400
            gardees = [x for x in existantes + ajoutees if _secondes(x["heure"]) >= limite]
            if not ajoutees and len(gardees) == len(existantes):
                return 0
            temporaire = chemin.with_name(f".{FICHIER}.{os.getpid()}.tmp")
            descripteur = os.open(temporaire, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descripteur, "w", encoding="utf-8") as f:
                for x in gardees:
                    f.write(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n")
            os.replace(temporaire, chemin)
            return len(ajoutees)
    except OSError:
        raise MesureImpossible("journal") from None


def _ligne_du_journal(m):
    return {"format": FORMAT, "sommet": m["sommet"], "heure": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(m["heure_ts"])), "type": m["type"],
            "change": m["change"], "besoin_h": m["besoin_h"], "change_archive": m["change_archive"], "change_h": m["change_h"]}


# --- le bilan du matin ------------------------------------------------------------------------------------------------------------

def _local_time(day, hour_minute, zone):
    hour, minute = (int(x) for x in hour_minute.split(":"))
    return dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone)


def _read_automatic_report(steps):
    """The text of the report of the automatic merges, "" when it is not found."""
    try:
        return (Path(steps) / "fusions-auto.md").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ""
    except OSError:
        raise MesureImpossible("etapes") from None


def _automatic_merges(ws, report):
    """L'ensemble des sommets complets que les lignes du rapport des fusions automatiques ont apportés à main (de main_avant à main_apres).
    Code 128 : une plage que Git ne connaît pas, ignorée ; tout autre échec rend les fusions inconnues."""
    tips = set()
    for before, after in SOMMETS_RAPPORT.findall(report)[-200:]:
        code, output = delivery_lead_times.git(ws, "rev-list", "--first-parent", f"{before}..{after}")
        if code == 0:
            tips.update(output.split())
        elif code != 128:
            raise MesureImpossible("git")
    return tips


def _merges_part(ws, steps, start, end, zone):
    try:
        merges = delivery_lead_times._fusions_de_code(ws, (start, end))
        automatic = _automatic_merges(ws, _read_automatic_report(steps)) if merges else set()
    except (MesureImpossible, delivery_lead_times.DelaisImpossible):
        return {"state": "unknown"}
    items = [{"time": dt.datetime.fromtimestamp(f[1], zone).strftime("%H:%M"), "branch": f[4], "mode": "auto" if f[0] in automatic else "author", "_t": f[1]}
             for f in merges]
    items.sort(key=lambda i: i["_t"])
    for i in items:
        del i["_t"]
    n_auto = sum(1 for i in items if i["mode"] == "auto")
    return {"state": "ok", "n": len(items), "auto": n_auto, "author": len(items) - n_auto, "items": items}


def _partie_delai(lignes, debut, fin):
    gardees = [x for x in lignes if debut.timestamp() < _secondes(x["heure"]) <= fin.timestamp()]
    besoin = resume([x["besoin_h"] for x in gardees if isinstance(x.get("besoin_h"), (int, float))])
    change = resume([x["change_h"] for x in gardees if isinstance(x.get("change_h"), (int, float))])
    if besoin is None and change is None:
        return {"state": "none"}
    return {"state": "ok", "need": besoin, "change": change}


def _launches_part(day, steps, content, zone):
    try:
        found = launches_of_day(day, steps, content, zone)
    except MesureImpossible:
        found = {"state": "unknown"}
    return {"state": found.pop("state"), "day": day.isoformat(), **found}


def _unknown_summary(day):
    iso = None if day is None else day.isoformat()
    return {"jour": iso, "merges": {"state": "unknown"}, "delay": {"state": "unknown"}, "gestures": {"state": "unknown", "day": iso},
            "launches": {"state": "unknown", "day": iso}}


def bilan_matin(jour, rattraper=False, ws=None, etapes=None, veille=None, maintenant=None):
    """Les trois parties du résumé du matin pour la nuit qui suit `jour` (voir la docstring du module). Les paramètres nuls prennent leur valeur réelle."""
    maintenant = time.time() if maintenant is None else maintenant
    try:
        settings = _settings()
        ws = Path(ws) if ws is not None else lab_paths.content_root()
        etapes = Path(etapes) if etapes is not None else steps_folder(ws)
    except (MesureImpossible, lab_paths.LabPathsError):
        return _unknown_summary(jour)
    veille = settings["morning_hour"] if veille is None else veille
    zone = ZoneInfo(settings["time_zone"])
    debut, fin = _local_time(jour, veille, zone), _local_time(jour + dt.timedelta(days=1), veille, zone)
    bilan = {"jour": jour.isoformat(), "merges": _merges_part(ws, etapes, debut, fin, zone)}
    depart = fin - dt.timedelta(days=FENETRE_JOURS)
    try:
        if rattraper:
            _catch_up(ws, depart, fin, maintenant)
        bilan["delay"] = _partie_delai(read_log(), depart, fin)
    except (MesureImpossible, delivery_lead_times.DelaisImpossible):
        bilan["delay"] = {"state": "unknown"}
    bilan["gestures"] = {"state": "unknown", "day": jour.isoformat()}   # the former count is gone; the key stays for its readers
    bilan["launches"] = _launches_part(jour, etapes, ws, zone)
    return bilan


def _catch_up(ws, start, end, now):
    """Écrit les lignes manquantes des fusions de la fenêtre (une fusion faite hors train n'a pas de ligne)."""
    merges = delivery_lead_times._fusions_de_code(ws, (start, end))
    known = {x["sommet"] for x in read_log()}
    missing = [f for f in merges if f[0] not in known]
    if missing:
        _write_log([_ligne_du_journal(m) for m in _mesurer(ws, "refs/heads/main", missing)], now)


# --- les lignes imprimées (une seule mise en forme, celle du bilan et du résumé du matin) ---------------------------------------

def lignes_bilan(bilan, t, notification=False):
    """Les lignes des trois parties. `notification` : des comptes seulement, jamais un nom de branche ni une règle."""
    sortie = []
    m = bilan["merges"]
    if m["state"] != "ok":
        sortie.append(t("merges_unknown"))
    else:
        sortie.append(t("merges", n=m["n"], a=m["auto"], m=m["author"]))
        if not notification:
            for i in m["items"]:
                sortie.append(t("merge_item", time=i["time"], branch=i["branch"], mode=t("mode_auto" if i["mode"] == "auto" else "mode_author")))
    d = bilan["delay"]
    if d["state"] == "ok":
        def partie(x):
            return t("delay_part", median=x["median"], p90=x["p90"], n=x["n"]) if x else t("delay_part_none")
        sortie.append(t("delay", need=partie(d["need"]), change=partie(d["change"])))
    else:
        sortie.append(t("delay_none") if d["state"] == "none" else t("delay_unknown"))
    found = bilan["launches"]
    if found["state"] != "ok":
        sortie.append(t("launches_unmeasured"))
    else:
        sortie.append(t("launches", total=found["total"], reserved=found["reserved"], machine=found["machine"], other=found["other"],
                        dry=found["dry_runs"]))
    return sortie


# --- ligne de commande -------------------------------------------------------------------------------------------------------------

def _word(text):
    if not LAUNCH_WORD.fullmatch(text):
        raise argparse.ArgumentTypeError("letters, digits, '.', '_' and '-' only")
    return text


def _code(text):
    """An exit code as the log reader accepts it: digits only."""
    if not (text.isascii() and text.isdigit()):
        raise argparse.ArgumentTypeError("digits only")
    return int(text)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="author_measures.py", description="Morning measures: the author's launches and the spec to production delay.")
    sous = parser.add_subparsers(dest="commande", required=True)
    b = sous.add_parser("bilan", help="prints the three parts of the morning summary for one day")
    b.add_argument("--jour")
    b.add_argument("--json", action="store_true")
    add_language_option(b)
    record = sous.add_parser("record", help="writes the line of a command the author ran without a step file")
    record.add_argument("--name", required=True, type=_word)
    record.add_argument("--family", required=True, type=_word)
    record.add_argument("--code", required=True, type=_code)
    record.add_argument("--dry-run", action="store_true")
    add_language_option(record)
    args = parser.parse_args(argv)
    t = Messages(CATALOGS, args.language)
    if args.commande == "record":
        try:
            record_launch(args.name, args.family, args.code, args.dry_run)
        except MesureImpossible as error:
            print(t("measure_failed", kind=error.kind), file=sys.stderr)
            return 1
        return 0
    refused = None
    try:
        zone = ZoneInfo(night_settings.read()["time_zone"])
    except night_settings.SettingsError as error:
        refused, zone = str(error), None
    jour = None
    if args.jour is not None:
        try:
            if not JOUR_ISO.fullmatch(args.jour):
                raise ValueError
            jour = dt.date.fromisoformat(args.jour)
        except ValueError:
            print(t("invalid_day"), file=sys.stderr)
            return 2
    elif zone is not None:
        jour = dt.datetime.now(zone).date() - dt.timedelta(days=1)
    if refused is None:
        bilan = bilan_matin(jour, rattraper=True)
    else:
        print(t("settings_refused", place=refused), file=sys.stderr)
        bilan = _unknown_summary(jour)
    if args.json:
        print(json.dumps(bilan, ensure_ascii=False, indent=2))
    else:
        for ligne in lignes_bilan(bilan, t):
            print(ligne)
    inconnu = any(bilan[k]["state"] == "unknown" for k in ("merges", "delay", "launches"))
    return 1 if inconnu else 0


if __name__ == "__main__":
    sys.exit(main())