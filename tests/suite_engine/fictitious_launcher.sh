#!/bin/bash
# Fictitious launcher of the engine tests: it sets the shared variables and the ten ENGINE_ settings with values of its own, defines the
# functions the engine calls, loads tools/suite_engine.sh and runs the suites named in its arguments, in the current folder.
# Usage: bash fictitious_launcher.sh <name:kind>...   (kind: python, shell or npm; a python name may be <suite>--<module>--<Class>--<test>)
#   python suite: tests/<suite>/ ; shell and npm suites: tests/<suite>.sh
# Inputs, all optional: MINI_TASKS, MINI_TIMEOUT, MINI_PHASE, MINI_SERIAL (serial suites, all overlapping), MINI_DURATIONS, MINI_ORDER_TOOL,
# MINI_HELPERS, MINI_DB, MINI_NO_STRIP_LIST (the list RETRAIT is not set), MINI_OVERLAP, MINI_REPORT_LOG, MINI_PATCH (file sourced after the settings, to remove or change one).
# It reads no account folder and no home. bash 3.2.
set -u
engine_file="$(cd "$(dirname "$0")/../.." && pwd -P)/tools/suite_engine.sh"

ENGINE_LABEL=mini
ENGINE_OVERLAP_VARIABLE=MINI_OVERLAP
ENGINE_ORDER_TOOL=${MINI_ORDER_TOOL:-}
ENGINE_PYTHON_PATH=${MINI_HELPERS:-}
ENGINE_SKIP_PHASE=deep
ENGINE_SKIP_REPORT=mini_report
ENGINE_COUNT_LINE='^\([0-9][0-9]*\) passed, \([0-9][0-9]*\) failed.*'
ENGINE_FAILURE_LINE='^BAD'
ENGINE_SKIP_LINE='^skip:'
ENGINE_NAMED_FAILURE='^refused: '
[ -z "${MINI_PATCH:-}" ] || . "$MINI_PATCH"

RACINE=$PWD
TACHES=${MINI_TASKS:-1}
DELAI=${MINI_TIMEOUT:-60}
PHASE_SUITES=${MINI_PHASE:-}
DUREES_FICHIER=${MINI_DURATIONS:-}
DUREES_PANNE=""; DUREES_SUITES_FICHIER=""; ECHECS_FICHIER=""; ROUGES_DIR=""; ROUGES_TEXTE=""; LENTES=""; RANG=0
DEPS=""; BAVARD=0; GENRE="filtré"; DEBUT_TOTAL=""; DATE_DEBUT=$(date +%Y-%m-%dT%H:%M:%S); IDENTIFIANT="$DATE_DEBUT-$$"; POSTE=mini
JOURNAL_COMPLETS=""; PRESENCE_DIR=""; AVERT_PREP=""; AUTRES_MAX=0; AUTRES_GENRES=""; CONCURRENT=0; CHARGE_MAX=""
total=0; ignores=0; suites=0; echecs=0; echouees=(); sautes_python=0; sautes_shell=0; sautes_npm=0; npm_lancees=0
if [ -z "${MINI_NO_STRIP_LIST:-}" ]; then   # else the list is not assigned at all: what the caller exported stays visible
  RETRAIT=()
  [ -n "${MINI_DB:-}" ] || RETRAIT=(-u MINI_DB_PORT)
fi

NB=0; SU_NOM=(); SU_GENRE=(); SU_CHEMIN=(); SU_INTERP=(); SU_ABSENT=(); SU_SERIE=(); SU_CHEV=(); SU_SANS=()
REQUESTED=()
for entry in "$@"; do
  asked=${entry%:*}; kind=${entry##*:}; name=${asked%%--*}
  REQUESTED+=("$asked")
  if [ "$kind" = python ]; then path="tests/$name/"; interpreter=""; else path="tests/$name.sh"; interpreter=bash; fi
  serial=0; case " ${MINI_SERIAL:-} " in *" $name "*) serial=1 ;; esac
  SU_NOM+=("$name"); SU_GENRE+=("$kind"); SU_CHEMIN+=("$path"); SU_INTERP+=("$interpreter"); SU_ABSENT+=(0); SU_SERIE+=("$serial")
  NB=$((NB + 1))
done

mode_serie() { echo chevauche; }
sans_chevauchement() { return 1; }
processus_vivant() { kill -0 "$1" 2>/dev/null; }
ecrire_journal() { :; }
presence_retirer() { :; }
scripts_uv_suivis() { :; }
ids_de_suite() {   # suite: the dotted identifiers of the tests asked for by name, one per line; nothing for a whole suite
  local n
  for n in "${REQUESTED[@]}"; do
    case "$n" in "$1"--*) n=${n#"$1"--}; printf '%s\n' "${n//--/.}" ;; esac
  done
}
lancer_corps_npm() {   # stands in for the npm body: it drops the RETRAIT names itself, then runs the script of the suite
  local word
  for word in ${RETRAIT[@]+"${RETRAIT[@]}"}; do [ "$word" = -u ] || unset "$word"; done
  export TMPDIR="$RUN/tmp.$i"
  bash "${SU_CHEMIN[$i]}"
}
mini_report() {   # suite kind output
  [ -z "${MINI_REPORT_LOG:-}" ] || printf 'called %s %s\n%s\n' "$1" "$2" "$3" >> "$MINI_REPORT_LOG"
}

engine_loaded=0
if [ -r "$engine_file" ] && . "$engine_file"; then
  engine_loaded=1
  for function_name in prepare_overlap order_starts start_suite list_failures failed_tests_line show_suite prepare_uv_environments \
    boucle_des_suites arreter_suites interrompre; do
    declare -F "$function_name" >/dev/null || engine_loaded=0
  done
fi
if [ "$engine_loaded" -eq 0 ]; then echo "mini : engine not found or incomplete"; exit 2; fi

prepare_overlap
order_starts
RUN=$(mktemp -d "${TMPDIR:-/tmp}/mini-suites.XXXXXX") || exit 2
RUNNING=(); WRAP=()
trap 'rm -rf "$RUN"' EXIT
trap 'interrompre INT' INT
trap 'interrompre TERM' TERM
if [ "$TACHES" -gt 1 ] && [ "$NB" -gt 1 ]; then prepare_uv_environments; fi
boucle_des_suites
echo "TOTAL suites=$suites red=$echecs"
[ "$echecs" -eq 0 ] || exit 1
