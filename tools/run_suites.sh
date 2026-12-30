#!/bin/bash
# Simple launcher: runs, in series, the suites a project declares in workshop.json (section "launcher").
# Usage, from the root of the project: /bin/bash <version>/tools/run_suites.sh [name...]   (no name: every suite, declared order)
# Exit code: 0 every asked suite shown and green; 1 every one shown, at least one red; 2 nothing run, or incomplete result.
# In a project that names its version (workshop.version), the first line says which version runs, or that nothing proves it.
# The return code of a command decides; a missing or empty folder, or a silent success, is red. The engine does the rest (bash 3.2).
set -u

refuse() {   # reason
  echo "run_suites: $1"
  exit 2
}

tools=$(CDPATH='' cd "$(dirname "$0")" && pwd -P) || refuse "tools folder not found"

# The commit is given only when this file is in the installed version of that commit (the folder has its name) and still read-only.
version_reader='
import os
import re
import sys
from pathlib import Path
pinned = Path("workshop.version")
if not os.path.lexists(pinned):
    sys.exit(0)
tool = Path(sys.argv[1]) / "run_suites.sh"
try:
    commit = pinned.read_text(encoding="utf-8").strip()
    sealed = not tool.stat().st_mode & 0o222
except (OSError, UnicodeError):
    commit, sealed = "", False
if re.fullmatch(r"[0-9a-f]{40}", commit) and tool.parents[1].name == commit and sealed:
    line = "version " + commit
else:
    line = "version NON PROUVÉE (outil hors de la version installée que nomme workshop.version, ou modifiable)"
sys.stdout.buffer.write(("run_suites : " + line + "\n").encode("utf-8"))
'
python3 -I -B -c "$version_reader" "$tools"

# Prints the timeout, then three lines per suite; a refused setting is said and nothing runs.
reader='
import sys
sys.path.insert(0, sys.argv[1])
import workshop_settings as settings
try:
    declared = settings.suites(".")
    timeout = settings.read(".", "launcher", "timeout", int)
    if timeout < 1:
        raise settings.SettingsError(settings.NAME + ": setting launcher.timeout: at least 1")
    lines = [str(timeout)] + [suite[field] for suite in declared for field in settings.SUITE_FIELDS]
    sys.stdout.buffer.write("".join(line + "\n" for line in lines).encode("utf-8"))
except (settings.SettingsError, UnicodeError) as error:
    sys.stderr.buffer.write(("run_suites: " + str(error) + "\n").encode("utf-8", "backslashreplace"))
    sys.exit(2)
'
declared=$(python3 -I -B -c "$reader" "$tools") || exit 2

names=(); folders=(); commands=(); declared_count=0; known=" "; DELAI=""
{
  IFS= read -r DELAI
  while IFS= read -r name && IFS= read -r folder && IFS= read -r command; do
    names+=("$name"); folders+=("$folder"); commands+=("$command")
    known="$known$name "
    declared_count=$((declared_count + 1))
  done
} <<< "$declared"
[ "$declared_count" -gt 0 ] || refuse "no suite read"

asked=" "
for name in "$@"; do
  case $name in ''|*' '*) refuse "unknown suite: $name" ;; esac
  case $known in *" $name "*) ;; *) refuse "unknown suite: $name" ;; esac
  case $asked in *" $name "*) refuse "suite asked twice: $name" ;; esac
  asked="$asked$name "
done

engine_loaded=0
if [ -r "$tools/suite_engine.sh" ] && . "$tools/suite_engine.sh"; then
  engine_loaded=1
  for function_name in prepare_overlap order_starts boucle_des_suites interrompre; do
    declare -F "$function_name" >/dev/null || engine_loaded=0
  done
fi
[ "$engine_loaded" -eq 1 ] || refuse "engine missing or incomplete: tools/suite_engine.sh"

# Settings of the engine. A project suite reports only through its return code: the three line patterns match nothing it needs.
ENGINE_LABEL=run_suites
ENGINE_OVERLAP_VARIABLE=RUN_SUITES_OVERLAP
ENGINE_ORDER_TOOL=""
ENGINE_PYTHON_PATH=""
ENGINE_SKIP_PHASE=skips
ENGINE_SKIP_REPORT=report_no_skip
ENGINE_COUNT_LINE='^\([0-9][0-9]*\) green, \([0-9][0-9]*\) red$'
ENGINE_FAILURE_LINE='^run_suites: failure$'
ENGINE_SKIP_LINE='^run_suites: skip$'
ENGINE_NAMED_FAILURE='^run_suites: refused: '
RETRAIT=()
TACHES=1

# Shared variables of the engine, under its names.
RACINE=$PWD; BAVARD=1; PHASE_SUITES=""; DEPS=""; GENRE="filtré"; DEBUT_TOTAL=""; DATE_DEBUT=""; IDENTIFIANT=""; POSTE=""
DUREES_FICHIER=""; DUREES_PANNE=""; DUREES_SUITES_FICHIER=""; ECHECS_FICHIER=""; ROUGES_DIR=""; ROUGES_TEXTE=""; LENTES=""; RANG=0
JOURNAL_COMPLETS=""; PRESENCE_DIR=""; AVERT_PREP=""; AUTRES_MAX=0; AUTRES_GENRES=""; CONCURRENT=0; CHARGE_MAX=""
total=0; suites=0; echecs=0; echouees=(); sautes_python=0; sautes_shell=0; sautes_npm=0; npm_lancees=0
NB=0; SU_NOM=(); SU_GENRE=(); SU_CHEMIN=(); SU_INTERP=(); SU_ABSENT=(); SU_SERIE=(); SU_CHEV=(); SU_SANS=()

# Functions the engine calls.
mode_serie() { echo chevauche; }
sans_chevauchement() { return 1; }
processus_vivant() { kill -0 "$1" 2>/dev/null; }
ecrire_journal() { :; }
presence_retirer() { :; }
scripts_uv_suivis() { :; }
ids_de_suite() { :; }
lancer_corps_npm() { return 1; }
report_no_skip() { :; }

RUNNING=(); WRAP=()
RUN=$(mktemp -d "${TMPDIR:-/tmp}/run_suites.XXXXXX") || refuse "cannot create a temporary folder"
trap 'rm -rf "$RUN"' EXIT
trap 'interrompre INT' INT
trap 'interrompre TERM' TERM

# The script of every suite: it reads its folder and its command in files beside it, so that no text of the project enters any code.
# It ends with the count line the engine reads, after a newline, so that a line printed by the suite never wins.
relay='here=${0%/*}; number=${0##*.}
folder=$(cat "$here/folder.$number"); command=$(cat "$here/command.$number")
no_test() { printf "\n0 green, 0 red\n"; exit 1; }
[ -n "$(find "./$folder/" -type f -print -quit 2>/dev/null)" ] || no_test
/bin/sh -c "$command" </dev/null 2>&1
code=$?
if [ "$code" -ne 0 ]; then printf "\n0 green, 1 red\n"; exit "$code"; fi
[ -s "$here/sortie.$number" ] || no_test
printf "\n1 green, 0 red\n"'

rank=0
while [ "$rank" -lt "$declared_count" ]; do
  name=${names[$rank]}; folder=${folders[$rank]}
  if [ "$#" -eq 0 ] || case $asked in *" $name "*) true ;; *) false ;; esac; then
    printf '%s' "$relay" > "$RUN/relay.$NB"
    printf '%s' "$folder" > "$RUN/folder.$NB"
    printf '%s' "${commands[$rank]}" > "$RUN/command.$NB"
    SU_NOM+=("$name"); SU_GENRE+=(shell); SU_INTERP+=(/bin/bash); SU_SERIE+=(0)
    # The engine names the path of an absent suite: the declared folder then, the relay otherwise.
    if [ -d "./$folder" ]; then SU_CHEMIN+=("$RUN/relay.$NB"); SU_ABSENT+=(0); else SU_CHEMIN+=("$folder"); SU_ABSENT+=(1); fi
    NB=$((NB + 1))
  fi
  rank=$((rank + 1))
done

prepare_overlap
order_starts
boucle_des_suites

# Every asked suite must have been shown: otherwise the result is incomplete, never green.
if [ "$suites" -ne "$NB" ]; then verdict=INCOMPLET; code=2
elif [ "$echecs" -gt 0 ]; then verdict=ROUGE; code=1
else verdict=VERT; code=0
fi
echo "run_suites: $NB asked of $declared_count declared, $suites shown, $echecs red: $verdict"
exit "$code"
