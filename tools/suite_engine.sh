#!/bin/bash
# Moteur du lanceur des suites : ordre de départ, parallèle et série, délais, sortie et durées.
# Chargé par « . » dans le processus du lanceur (bash 3.2, « set -u » admis) : il ne définit que des fonctions, le charger ne lance rien.
#
# Lancé directement, il ne fait rien :
#
#     bash tools/suite_engine.sh    ne fait rien (fichier de fonctions à charger)
#
# Code de sortie : 0, lancé directement comme chargé.
#
# Réglages, tous posés par le lanceur avant prepare_overlap, sans aucune valeur par défaut ici (contrôlés dans cet ordre) :
#   ENGINE_LABEL              début des lignes du moteur : lettres ASCII, chiffres, « _ », « - »
#   ENGINE_OVERLAP_VARIABLE   nom de la variable qui, à 0, coupe le chevauchement
#   ENGINE_ORDER_TOOL         outil Python des durées estimées (peut être vide)
#   ENGINE_PYTHON_PATH        ajouté au chemin des modules d'un test nommé (peut être vide)
#   ENGINE_SKIP_PHASE         phase où chaque saut est dit
#   ENGINE_SKIP_REPORT        fonction appelée alors avec la suite, son genre et sa sortie
#   ENGINE_COUNT_LINE         motif sed de la ligne de bilan : deux groupes, les succès puis les échecs, sans « / » ; chaque groupe doit donner
#                             un nombre de 9 chiffres au plus, sinon le bilan est illisible et la suite est rouge
#   ENGINE_FAILURE_LINE       motif grep -E d'une ligne d'échec
#   ENGINE_SKIP_LINE          motif grep d'une ligne de saut
#   ENGINE_NAMED_FAILURE      motif sed du début d'un refus nommé d'une suite npm, sans « / »
# Contrôlée ensuite : RETRAIT, liste (tableau) des variables de la base retirées aux suites ; posée par le lanceur, vide admise.
# Contrôlé ensuite : TACHES, nombre de suites à la fois, en chiffres, au moins 1 (il entre dans des calculs et dans la boucle).
# Checked last: SU_KEEP_OUTPUT, when set, is a list (array) whose values are 0, 1 or empty.
#
# Une suite qui n'a lancé aucun test est rouge, même sortie en code 0 : en Python le nombre de la ligne « Ran », en shell et npm la somme des
# deux groupes de ENGINE_COUNT_LINE. Sa ligne le dit quand le compte est lisible et vaut 0.
#
# Per-file durations (Python discovery suite): when the project has tools/file_times.py and "python3 -m tools.file_times --help" exits 0 within
# 10 s, the suite runs as "python -m tools.file_times discover" from the project root, with RUN_ALL_FILE_TIMES_OUT set; its lines "file, tests,
# seconds, ok|fail" (tabs) are appended after the run identifier and the suite name to RUN_ALL_FILE_DURATIONS (default: file_durations.tsv beside
# DUREES_FICHIER; nothing when DUREES_FICHIER is empty). A recorder that fails after a good probe leaves the suite red. Its duties: docs/setup.md.
#
# Record of the runs: a launcher that sets the array ENGINE_RECORD (the command "test_runs.py record" with --records, --root, --project,
# --launcher and --pass) gets one row per suite; it calls record_pass_open before the suites and record_pass_close after them, then reads
# ENGINE_ROWS_LOST. A launcher that sets no such array records nothing. No call ever changes a verdict, an output or an exit code.
#
# Time limit of a suite: SU_DELAI[i] when the launcher sets it, DELAI otherwise. A launcher that offers a recorder of test files sets
# ENGINE_MEASURED=1: the recorder's result of suite i is $RUN/measured.i, and the line of a suite without one ends with "measured per suite".
#
# First suites: with SU_FIRST[i]=1 (unset, empty or 0: not one), suite i runs alone, serial or not, before every other suite. The launcher gives
# them the lowest indexes, so that they are also shown first and come first when one suite runs at a time.
#
# Output not kept: with SU_KEEP_OUTPUT[i]=0 (unset, empty or 1: kept), no text of the output of suite i is shown, handed to the skip report, added
# to the failures or the red outputs, or copied by the record: its result and counts only. $RUN holds it until the launcher removes it.
#
# Running suite: with ENGINE_SHOW_RUNNING=1, each start is said with the usual duration SU_USUAL[i] (seconds, or unset), and a suite that
# passes ENGINE_OVERRUN_FACTOR times it, and it plus 5 s, is said once; no suite is stopped for that. With ENGINE_CLOSE_LOCK=1 the suites
# do not inherit the launcher's descriptor 9 (its lock).
#
# Variables partagées avec le lanceur, sous leurs noms actuels : RACINE, NB, SU_NOM, SU_GENRE, SU_CHEMIN, SU_INTERP, SU_ABSENT, SU_SERIE, SU_CHEV,
# SU_SANS, TACHES, DELAI, DEPS, BAVARD, RETRAIT, PHASE_SUITES, RUN, RUNNING, WRAP, les durées (DUREES_*), les échecs et les sorties rouges
# (ECHECS_FICHIER, ROUGES_DIR, ROUGES_TEXTE), le journal (GENRE, DEBUT_TOTAL, DATE_DEBUT, IDENTIFIANT, POSTE, JOURNAL_COMPLETS, PRESENCE_DIR,
# AUTRES_MAX, AUTRES_GENRES, CONCURRENT, CHARGE_MAX) et les comptes (total, suites, echecs, echouees, sautes_*, npm_lancees, LENTES, RANG, AVERT_PREP).
#
# Fonctions que le lanceur définit : mode_serie, sans_chevauchement, processus_vivant, ecrire_journal, presence_retirer, ids_de_suite,
# lancer_corps_npm, scripts_uv_suivis et celle que nomme ENGINE_SKIP_REPORT.

# Réglages que le lanceur donne au moteur : contrôlés un à un, dans l'ordre de l'en-tête ; arrêt au premier défaut (code 2), sans jamais dire la valeur.
engine_refuse_setting() {   # reason name
  echo "suite_engine: setting $1: $2"
  exit 2
}

engine_is_word() {   # value: ASCII letters, digits, "_" and "-" only
  local LC_ALL=C
  case $1 in *[!A-Za-z0-9_-]*) return 1 ;; esac
}

engine_is_identifier() {   # value
  local LC_ALL=C
  case $1 in [!A-Za-z_]*|*[!A-Za-z0-9_]*) return 1 ;; esac
}

engine_setting_usable() {   # name value: each pattern is tried once on an empty input, with the command that will read it
  local name=$1 value=$2
  case $name in
    ENGINE_ORDER_TOOL|ENGINE_PYTHON_PATH) return 0 ;;
  esac
  [ -n "$value" ] || return 1
  case $name in
    ENGINE_LABEL) engine_is_word "$value" ;;
    ENGINE_OVERLAP_VARIABLE) engine_is_identifier "$value" ;;
    ENGINE_SKIP_REPORT) case $value in -*) return 1 ;; esac; declare -F "$value" >/dev/null ;;
    *)
      case $value in *$'\n'*) return 1 ;; esac
      case $name in
        ENGINE_COUNT_LINE) case $value in */*) return 1 ;; esac; LC_ALL=C sed -n "s/$value/\1 \2/p" </dev/null >/dev/null 2>&1 ;;
        ENGINE_FAILURE_LINE) grep -E -e "$value" </dev/null >/dev/null 2>&1; [ "$?" -ne 2 ] ;;
        ENGINE_SKIP_LINE) grep -e "$value" </dev/null >/dev/null 2>&1; [ "$?" -ne 2 ] ;;
        ENGINE_NAMED_FAILURE) case $value in */*) return 1 ;; esac; LC_ALL=C sed -n "s/$value//p" </dev/null >/dev/null 2>&1 ;;
      esac ;;
  esac
}

engine_check_settings() {
  local name
  for name in ENGINE_LABEL ENGINE_OVERLAP_VARIABLE ENGINE_ORDER_TOOL ENGINE_PYTHON_PATH ENGINE_SKIP_PHASE ENGINE_SKIP_REPORT \
    ENGINE_COUNT_LINE ENGINE_FAILURE_LINE ENGINE_SKIP_LINE ENGINE_NAMED_FAILURE; do
    [ -n "${!name+x}" ] || engine_refuse_setting absent "$name"
    engine_setting_usable "$name" "${!name}" || engine_refuse_setting invalid "$name"
  done
  # "declare -p", not ${RETRAIT+x}: that test reads element 0 and takes an empty list, which is valid, for an absent one.
  case $(declare -p RETRAIT 2>/dev/null) in
    'declare -a'*) ;;
    *) engine_refuse_setting absent RETRAIT ;;
  esac
  # Only digits may enter a bash computation: it runs a command written inside the computed text.
  [ -n "${TACHES+x}" ] || engine_refuse_setting absent TACHES
  case $TACHES in ''|*[!0123456789]*|??????????*) engine_refuse_setting invalid TACHES ;; esac
  TACHES=$((10#$TACHES))   # base ten: "08" is eight
  [ "$TACHES" -ge 1 ] || engine_refuse_setting invalid TACHES
  # A value that is not understood must not keep a sensitive output; a plain variable would set the first suite only.
  local kept
  case $(declare -p SU_KEEP_OUTPUT 2>/dev/null) in
    '') ;;
    'declare -a'*)
      for kept in ${SU_KEEP_OUTPUT[@]+"${SU_KEEP_OUTPUT[@]}"}; do
        case $kept in ''|0|1) ;; *) engine_refuse_setting invalid SU_KEEP_OUTPUT ;; esac
      done ;;
    *) engine_refuse_setting invalid SU_KEEP_OUTPUT ;;
  esac
}

# One call of the record; ENGINE_RECORDED is then the number it gave. Fails when nothing was written.
record_call() {   # arguments of "record"
  local line
  line=$("${ENGINE_RECORD[@]}" "$@" 2>/dev/null </dev/null) || return 1
  case $line in "recorded: "*) ENGINE_RECORDED=${line#recorded: } ;; *) return 1 ;; esac
}

record_suite_open() {   # index
  RECORD_RUN[$1]=""
  ! record_call --suite="${SU_NOM[$1]}" --open --pid=$$ --limit="${SU_DELAI[$1]:-$DELAI}" --parallel="$TACHES" || RECORD_RUN[$1]=$ENGINE_RECORDED
  RECORD_START[$1]=$(horloge)
}

# The end of a suite shown: its times from fin.<i>, its whole output. Without an opened row, this call writes it.
record_suite_close() {   # index red(0 or 1)
  local i=$1 result=green code=0 timed_out=0 start_ms=0 end_ms=0 output_file="$RUN/sortie.$1" extra
  [ "$2" -eq 0 ] || result=red
  if [ "${SU_ABSENT[$i]}" = 1 ]; then   # nothing could run
    code=1; start_ms=$(horloge); end_ms=$start_ms; output_file="$RUN/absent.$i"
    printf '0 green, 0 red\n' > "$output_file"
  else
    read -r code timed_out start_ms end_ms < "$RUN/fin.$i"
  fi
  [ "$timed_out" -eq 0 ] || result=timeout
  extra=(--suite="${SU_NOM[$i]}" --result="$result" --code="$code" --started="$((start_ms / 1000))"
         --seconds="$(duree_point $((end_ms > start_ms ? end_ms - start_ms : 0)))" --limit="${SU_DELAI[$i]:-$DELAI}" --parallel="$TACHES" --output="$output_file")
  # Test files measured by the launcher's recorder, or else by the engine's; output counted only when it is not kept.
  local times="$RUN/measured.$i"; [ -f "$times" ] || times="$RUN/file_times.$i"
  [ ! -f "$times" ] || extra+=(--file-times="$times")
  [ "${SU_KEEP_OUTPUT[$i]:-1}" != 0 ] || extra+=(--counts-only)
  [ -z "${RECORD_RUN[$i]:-}" ] || extra+=(--run="${RECORD_RUN[$i]}")
  [ ! -s "$RUN/silent.$i" ] || extra+=(--silent="$(cat "$RUN/silent.$i")")
  # A call stopped by the signal that is waiting (Ctrl-C reaches the whole group) is made once more.
  record_call "${extra[@]}" || { [ -n "${ENGINE_PENDING:-}" ] && record_call "${extra[@]}"; } || ENGINE_ROWS_LOST=$((ENGINE_ROWS_LOST + 1))
}

# The suites stopped by a signal, then the pass. A row left open reads as interrupted once this process is gone.
record_interruption() {   # end of the suites, in ms; indexes of the suites finished and not yet shown
  local k=0 i extra times
  while [ "$k" -lt "${#RUNNING[@]}" ]; do
    i=${RUNNING[$k]}
    k=$((k + 1))
    case " $2 " in *" $i "*) continue ;; esac   # finished: recorded with its verdict
    extra=(--suite="${SU_NOM[$i]}" --result=interrupted --seconds="$(duree_point $(($1 - RECORD_START[i])))" --output="$RUN/sortie.$i")
    times="$RUN/measured.$i"; [ -f "$times" ] || times="$RUN/file_times.$i"
    [ ! -f "$times" ] || extra+=(--file-times="$times")
    [ "${SU_KEEP_OUTPUT[$i]:-1}" != 0 ] || extra+=(--counts-only)
    [ -z "${RECORD_RUN[$i]:-}" ] || extra+=(--run="${RECORD_RUN[$i]}")
    record_call "${extra[@]}" || ENGINE_ROWS_LOST=$((ENGINE_ROWS_LOST + 1))
  done
  # A finished suite keeps its verdict, worked out as when it is shown, in a subshell: nothing is printed, nor added to a file of the launcher.
  for i in $2; do
    (
      DUREES_FICHIER=""; DUREES_SUITES_FICHIER=""; ECHECS_FICHIER=""; PHASE_SUITES=""; ENGINE_ROWS_LOST=0
      red_before=$echecs
      show_suite "$i" >/dev/null 2>&1
      record_suite_close "$i" $((echecs - red_before))
      [ "$ENGINE_ROWS_LOST" -eq 0 ]
    ) || ENGINE_ROWS_LOST=$((ENGINE_ROWS_LOST + 1))
  done
  record_pass_close interrupted
}

record_pass_open() {   # further arguments of "record"
  RECORD_BEGAN=$(horloge)
  record_call --open --pid=$$ "$@" || true   # a lost opening loses nothing: the next call creates the row
}

record_pass_close() {   # result
  record_call --result="$1" --seconds="$(duree_point $(($(horloge) - RECORD_BEGAN)))" --not-recorded="$ENGINE_ROWS_LOST" \
    || ENGINE_ROWS_LOST=$((ENGINE_ROWS_LOST + 1))
}

prepare_overlap() {
engine_check_settings
ENGINE_RECORDING=0; ENGINE_ROWS_LOST=0; ENGINE_CLOSING=0; ENGINE_PENDING=""; RECORD_RUN=(); RECORD_START=(); RECORD_BEGAN=""
case $(declare -p ENGINE_RECORD 2>/dev/null) in 'declare -a'*) ENGINE_RECORDING=1 ;; esac
i=0; while [ "$i" -lt "$NB" ]; do
  if [ "${SU_SERIE[$i]}" = 1 ] && [ "$(mode_serie "${SU_NOM[$i]}" "${SU_GENRE[$i]}")" = chevauche ]; then SU_CHEV+=(1); else SU_CHEV+=(0); fi
  if sans_chevauchement "${SU_NOM[$i]}" "${SU_GENRE[$i]}"; then SU_SANS+=(1); else SU_SANS+=(0); fi
  i=$((i + 1))
done
OVERLAP=1
[ "${!ENGINE_OVERLAP_VARIABLE-}" != 0 ] || OVERLAP=0
MAX_OVERLAP=$(( TACHES / 2 )); [ "$MAX_OVERLAP" -ge 1 ] || MAX_OVERLAP=1   # au plus la moitié des tâches, au moins une
}

# Ordre de départ : avec une seule tâche, l'ordre déclaré ; avec plusieurs, les premières suites (SU_FIRST), puis les suites en parallèle (sans mesure d'abord, puis la plus longue
# estimée d'abord), puis les suites en série dans l'ordre déclaré.
order_starts() {
START_ORDER=()
if [ "$TACHES" -le 1 ]; then
  i=0; while [ "$i" -lt "$NB" ]; do START_ORDER+=("$i"); i=$((i + 1)); done
else
  ORDER_LINE=""; order_computed=0
  local first_list=""
  i=0; while [ "$i" -lt "$NB" ]; do
    if [ "${SU_FIRST[$i]:-0}" = 1 ]; then START_ORDER+=("$i"); first_list="${first_list:+$first_list, }${SU_NOM[$i]}"; fi
    i=$((i + 1))
  done
  if [ -n "$DUREES_FICHIER" ] || [ -n "$DUREES_PANNE" ]; then
    ORDER_LINE="$ENGINE_LABEL: declared start order (durations unavailable)"   # sans durées utilisables (fichier absent, illisible, vide, outil muet)
    if [ -z "$DUREES_PANNE" ] && [ -f "$ENGINE_ORDER_TOOL" ]; then
      suite_estimates=$(python3 -I -B "$ENGINE_ORDER_TOOL" --durations "$DUREES_FICHIER" 2>/dev/null); estimates_status=$?
      if [ "$estimates_status" -eq 0 ]; then
        raw_order=$( { printf '%s\n' "$suite_estimates" | awk '{ print "E\t" $0 }'
                        i=0; while [ "$i" -lt "$NB" ]; do
                          [ "${SU_SERIE[$i]}" = 0 ] && [ "${SU_FIRST[$i]:-0}" != 1 ] && printf 'S\t%s\t%s:%s\n' "$i" "${SU_NOM[$i]}" "${SU_GENRE[$i]}"
                          i=$((i + 1))
                        done; } \
          | awk -F'\t' '$1 == "E" { est[$2] = $3; next }
                        $1 == "S" { if ($3 in est) printf "1\t%d\t%d\t%s\n", 100000000 - int(est[$3] * 10 + 0.5), $2, $3; else printf "0\t0\t%d\t%s\n", $2, $3 }' \
          | sort -t $'\t' -k1,1n -k2,2n -k3,3n )
        while IFS= read -r i; do [ -n "$i" ] && START_ORDER+=("$i"); done <<< "$(printf '%s\n' "$raw_order" | cut -f3)"
        measure_counts=$(printf '%s\n' "$raw_order" | awk -F'\t' 'NF == 4 && !seen[$4]++ { if ($1 == 1) k++; else u++ } END { printf "%d %d", k, u }')
        set -- $measure_counts
        ORDER_LINE="$ENGINE_LABEL: start order by measured durations ($1 suites measured, $2 without a measure)"
        order_computed=1
      fi
    fi
  fi
  if [ "$order_computed" -eq 0 ]; then
    i=0; while [ "$i" -lt "$NB" ]; do
      [ "${SU_SERIE[$i]}" = 0 ] && [ "${SU_FIRST[$i]:-0}" != 1 ] && START_ORDER+=("$i")
      i=$((i + 1))
    done
  fi
  serial_list=""
  i=0; while [ "$i" -lt "$NB" ]; do
    if [ "${SU_SERIE[$i]}" = 1 ] && [ "${SU_FIRST[$i]:-0}" != 1 ]; then START_ORDER+=("$i"); serial_list="${serial_list:+$serial_list, }${SU_NOM[$i]}"; fi
    i=$((i + 1))
  done
  [ -z "$first_list" ] || echo "$ENGINE_LABEL: first, one at a time: $first_list"
  echo "$ENGINE_LABEL: $TACHES suites at once, then in series: ${serial_list:-none}"
  if [ "$OVERLAP" -eq 1 ]; then
    overlap_list=""; no_overlap_list=""
    i=0; while [ "$i" -lt "$NB" ]; do
      case ", $overlap_list, " in *", ${SU_NOM[$i]}, "*) ;; *) [ "${SU_CHEV[$i]}" = 1 ] && overlap_list="${overlap_list:+$overlap_list, }${SU_NOM[$i]}" ;; esac
      case ", $no_overlap_list, " in *", ${SU_NOM[$i]}, "*) ;; *) [ "${SU_SANS[$i]}" = 1 ] && no_overlap_list="${no_overlap_list:+$no_overlap_list, }${SU_NOM[$i]}" ;; esac
      i=$((i + 1))
    done
    echo "$ENGINE_LABEL: overlap of the serial phase: ${overlap_list:-none}; never with: ${no_overlap_list:-none}"
  else
    echo "$ENGINE_LABEL: overlap off ($ENGINE_OVERLAP_VARIABLE=0)"
  fi
  [ -z "$ORDER_LINE" ] || echo "$ORDER_LINE"
fi
}

descend_de_ce_lanceur() {   # pid : 0 si ce processus descend de ce lanceur (chaîne des parents lue par ps), 1 sinon ou si la chaîne est illisible
  local p=$1 pp depth=0
  while [ "$depth" -lt 32 ]; do
    pp=$(ps -o ppid= -p "$p" 2>/dev/null) || return 1
    pp=${pp//[[:space:]]/}
    case "$pp" in ''|*[!0-9]*) return 1 ;; esac
    [ "$pp" = "$$" ] && return 0
    [ "$pp" -le 1 ] && return 1
    p=$pp
    depth=$((depth + 1))
  done
  return 1
}
observer_concurrence() {   # à chaque départ de suite et à la fin d'un lancement complet : les autres lancements vivants (hors ce lanceur et ses descendants), la charge
  [ "$GENRE" = complet ] && [ -n "$JOURNAL_COMPLETS" ] || return 0
  local entry_file pid kind count=0 kinds="" remaining_kinds g load
  if [ -d "$PRESENCE_DIR" ]; then
    for entry_file in "$PRESENCE_DIR"/*; do
      [ -f "$entry_file" ] || continue
      pid=${entry_file##*/}
      case "$pid" in ''|*[!0-9]*) continue ;; esac
      [ "$pid" = "$$" ] && continue
      if ! processus_vivant "$pid"; then rm -f "$entry_file" 2>/dev/null; continue; fi   # entrée d'un processus mort : ignorée et retirée
      descend_de_ce_lanceur "$pid" && continue
      kind=$(cat "$entry_file" 2>/dev/null)
      count=$((count + 1))
      case ",$kinds," in *",$kind,"*) ;; *) kinds="${kinds:+$kinds,}$kind" ;; esac
    done
  fi
  if [ "$count" -gt 0 ]; then
    CONCURRENT=1
    [ "$count" -le "$AUTRES_MAX" ] || AUTRES_MAX=$count
    remaining_kinds=$kinds
    while [ -n "$remaining_kinds" ]; do
      g=${remaining_kinds%%,*}
      case "$remaining_kinds" in *,*) remaining_kinds=${remaining_kinds#*,} ;; *) remaining_kinds="" ;; esac
      case ",$AUTRES_GENRES," in *",$g,"*) ;; *) AUTRES_GENRES="${AUTRES_GENRES:+$AUTRES_GENRES,}$g" ;; esac
    done
  fi
  load=$(sysctl -n vm.loadavg 2>/dev/null) || load=""
  if [ -n "$load" ]; then set -- $load; load=${2:-}; else load=$(cut -d' ' -f1 /proc/loadavg 2>/dev/null) || load=""; fi
  case "$load" in ''|*[!0-9.]*) load="" ;; esac
  if [ -n "$load" ]; then
    CHARGE_MAX=$(LC_ALL=C awk -v a="$CHARGE_MAX" -v b="$load" 'BEGIN { if (a == "" || b + 0 > a + 0) print b; else print a }')
  fi
  return 0
}

# Arrête les suites en cours : TERM puis KILL sur le groupe de chacune et sur son chien de garde.
arreter_suites() {
  local k=0 i pid watchdog
  while [ "$k" -lt "${#RUNNING[@]}" ]; do
    i=${RUNNING[$k]}
    pid=$(cat "$RUN/pid.$i" 2>/dev/null); watchdog=$(cat "$RUN/garde.$i" 2>/dev/null)
    [ -n "$watchdog" ] && kill -TERM -- "-$watchdog" >/dev/null 2>&1
    [ ! -s "$RUN/over.$i" ] || kill -TERM -- "-$(cat "$RUN/over.$i")" >/dev/null 2>&1
    kill -TERM "${WRAP[$i]}" >/dev/null 2>&1
    [ -n "$pid" ] && kill -TERM -- "-$pid" >/dev/null 2>&1
    k=$((k + 1))
  done
  sleep 1
  k=0
  while [ "$k" -lt "${#RUNNING[@]}" ]; do
    i=${RUNNING[$k]}
    pid=$(cat "$RUN/pid.$i" 2>/dev/null); watchdog=$(cat "$RUN/garde.$i" 2>/dev/null)
    [ -n "$watchdog" ] && kill -KILL -- "-$watchdog" >/dev/null 2>&1
    kill -KILL "${WRAP[$i]}" >/dev/null 2>&1
    [ -n "$pid" ] && kill -KILL -- "-$pid" >/dev/null 2>&1
    k=$((k + 1))
  done
}
interrompre() {   # signal : arrêt des suites, nettoyage, sortie par le signal reçu (comme un lanceur interrompu d'avant)
  # A shown suite is being recorded: the signal waits for the end of it, or the suite would be recorded twice.
  [ "${ENGINE_CLOSING:-0}" != 1 ] || { ENGINE_PENDING=$1; return 0; }
  trap '' INT TERM
  local stopped_ms="" finished=""
  # Read before the stop: a suite stopped here has not finished.
  if [ "${ENGINE_RECORDING:-0}" = 1 ]; then
    stopped_ms=$(horloge)
    local i=${shown:-0}
    while [ "$i" -lt "$NB" ]; do
      [ ! -f "$RUN/fin.$i" ] || finished="$finished $i"
      i=$((i + 1))
    done
  fi
  arreter_suites
  [ -z "$stopped_ms" ] || record_interruption "$stopped_ms" "$finished"
  # Un lancement complet interrompu écrit sa ligne de journal (verdict « interrompu ») ; une panne du journal n'y change rien.
  if [ "$GENRE" = complet ] && [ -n "$DEBUT_TOTAL" ]; then ecrire_journal interrompu "$(duree_point $(( $(horloge) - DEBUT_TOTAL )))"; fi
  rm -rf "$RUN"
  presence_retirer
  trap - EXIT; trap - "$1"
  kill -s "$1" $$
}

ligne() { printf "%-22s %5s tests · %s%s\n" "$1" "$2" "$3" "${SUITE_NOTE:-}"; }

garder_rouge() {   # étiquette verdict sortie
  [ -n "$ROUGES_DIR" ] || return 0
  ROUGES_TEXTE="$ROUGES_TEXTE=== $1 : $2"$'\n'"$3"$'\n\n'
  return 0
}

# Mesures. Horloge en millisecondes par perl (Time::HiRes), à défaut les secondes entières du shell.
horloge() {
  local t
  t=$(perl -MTime::HiRes=time -e 'printf "%d\n", time() * 1000' 2>/dev/null) || t=""
  case "$t" in ''|*[!0-9]*) t=$(( $(date +%s) * 1000 )) ;; esac
  printf '%s' "$t"
}
duree() { printf '%d,%d' $(( $1 / 1000 )) $(( ($1 % 1000) / 100 )); }          # 12,3 (virgule décimale, pour l'affichage)
duree_point() { printf '%d.%d' $(( $1 / 1000 )) $(( ($1 % 1000) / 100 )); }    # 12.3 (point décimal, pour le fichier)

noter_suite() { # nom étiquette type verdict temps-unittest : liste des plus lentes et ligne du fichier des durées
  RANG=$((RANG + 1))
  LENTES="$LENTES$MS"$'\t'"$RANG"$'\t'"$2"$'\n'
  # Durée de la suite pour le lanceur : une panne d'écriture ne change rien (ni code, ni ligne, ni ordre). $code vient de l'appelant (show_suite) ; vide : 0 si ok, 1 sinon ; jamais 0 pour un verdict autre que ok.
  if [ -n "$DUREES_SUITES_FICHIER" ] && [ "$1" != preparation ]; then
    local suite_code=${code:-}
    if [ "$4" = ok ]; then suite_code=${suite_code:-0}; elif [ "${suite_code:-0}" = 0 ]; then suite_code=1; fi
    # Départ réel : `start_ms` (ms, horloge) lu par l'appelant dans fin.<i> ; vide ou non numérique : calcul depuis la fin de la mesure.
    local suite_start=${start_ms:-}
    case "$suite_start" in ''|*[!0-9]*) suite_start=$(( $(date +%s) - MS / 1000 )) ;; *) suite_start=$(( suite_start / 1000 )) ;; esac
    { printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$PHASE_SUITES" "$suite_start" "$(duree_point "$MS")" "$suite_code"; } 2>/dev/null >> "$DUREES_SUITES_FICHIER" || true
  fi
  [ -n "$DUREES_FICHIER" ] && [ -z "$DUREES_PANNE" ] || return 0
  if [ ! -s "$DUREES_FICHIER" ]; then
    ( umask 077; mkdir -p "$(dirname "$DUREES_FICHIER")" ) 2>/dev/null \
      && printf 'lancement\tidentifiant\tgenre\tposte\tsuite\ttype\tsecondes\tsecondes_unittest\tverdict\traison\n' >> "$DUREES_FICHIER" 2>/dev/null \
      || { DUREES_PANNE="cannot write"; return 0; }
  fi
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t\n' "$DATE_DEBUT" "$IDENTIFIANT" "$GENRE" "$POSTE" "$1" "$3" "$(duree_point "$MS")" "$5" "$4" \
    >> "$DUREES_FICHIER" 2>/dev/null || DUREES_PANNE="cannot write"
}

duration_words() {   # whole seconds
  if [ "$1" -lt 60 ]; then echo "$1 s"; else echo "$(($1 / 60)) min $(($1 % 60)) s"; fi
}
say_running() {   # index
  local usual=unknown
  [ -z "${SU_USUAL[$1]:-}" ] || usual=$(duration_words "${SU_USUAL[$1]}")
  echo "$ENGINE_LABEL: running $(($1 + 1))/$NB: ${SU_NOM[$1]}, since $(date +%H:%M:%S), usual duration $usual"
}
say_overrun() {   # index start_ms: waits until the suite is over its usual duration, then says it once
  local i=$1 after silent
  after=$(LC_ALL=C awk -v u="${SU_USUAL[$i]}" -v f="${ENGINE_OVERRUN_FACTOR:-1.5}" 'BEGIN { a = u * f; b = u + 5; printf "%.1f", (a > b ? a : b) }')
  sleep "$after"
  # The age of the output tells a slow suite from a hung one.
  silent=$(perl -e 'my @s = stat $ARGV[0] or exit 1; my $d = time - $s[9]; print $d > 0 ? $d : 0' "$RUN/sortie.$i") || silent=unknown
  echo "$ENGINE_LABEL: over its usual duration: ${SU_NOM[$i]}, $(duration_words $((($(horloge) - $2) / 1000))) elapsed, usual $(duration_words "${SU_USUAL[$i]}"), limit ${SU_DELAI[$i]:-$DELAI} s, last output $silent s ago"
}

# Lance la suite d'indice $1 en arrière-plan : un processus relais qui met la suite dans son propre groupe de processus (set -m ; pas de
# commande timeout sur le bash 3.2 de macOS) avec un chien de garde : TERM sur le groupe à l'échéance, puis KILL après 2 s. Le relais
# écrit fin.<i> (code, délai dépassé, horloge de début, horloge de fin) quand plus aucun processus de la suite ne reste.
start_suite() {
  local i=$1
  mkdir "$RUN/tmp.$i"
  (
    [ "${ENGINE_CLOSE_LOCK:-0}" != 1 ] || exec 9>&-
    local over="" start_ms end_ms pid watchdog code timed_out=0 timeout_flag="$RUN/delai.$i"
    start_ms=$(horloge)
    # Per-file durations: no RUN_ALL_FILE_* variable of the caller reaches a suite (this subshell only; show_suite still reads them).
    unset ${!RUN_ALL_FILE_@}
    set -m
    local verbose=""
    [ "$PHASE_SUITES" != "$ENGINE_SKIP_PHASE" ] || verbose=-v   # each skip reason is printed, for the skip report
    if [ "${SU_GENRE[$i]}" = python ]; then
      # shellcheck disable=SC2086
      test_ids=$(ids_de_suite "${SU_NOM[$i]}")
      if [ -n "$test_ids" ]; then   # nom(s) au niveau du test : seulement ces tests, dans un seul processus (le dossier de la suite sur le chemin des modules, comme discover -s ; et le chemin ajouté par le lanceur, qu'une suite entière peut poser par un autre de ses fichiers)
        # shellcheck disable=SC2086
        env ${RETRAIT[@]+"${RETRAIT[@]}"} PYTHONDONTWRITEBYTECODE=1 TMPDIR="$RUN/tmp.$i" PYTHONPATH="${SU_CHEMIN[$i]}${ENGINE_PYTHON_PATH:+:$ENGINE_PYTHON_PATH}${PYTHONPATH:+:$PYTHONPATH}" \
          uv run $DEPS python -W ignore -m unittest $verbose $test_ids >"$RUN/sortie.$i" 2>&1 &
      else
      # The project's recorder of per-file durations runs the discovery when it is there and answers --help; plain unittest otherwise.
      local discovery="-m unittest discover" times_out="" probe probe_guard
      if [ -f tools/file_times.py ]; then
        # The probe has its own process group and is recorded like a suite, so that an interruption stops it; killed after 10 s.
        env ${RETRAIT[@]+"${RETRAIT[@]}"} PYTHONDONTWRITEBYTECODE=1 python3 -m tools.file_times --help </dev/null >/dev/null 2>&1 &
        probe=$!
        printf '%s' "$probe" > "$RUN/pid.$i"
        ( sleep 10; kill -KILL -- "-$probe" ) >/dev/null 2>&1 &
        probe_guard=$!
        printf '%s' "$probe_guard" > "$RUN/garde.$i"
        if { wait "$probe"; } 2>/dev/null; then
          discovery="-m tools.file_times discover"; times_out="$RUN/file_times.$i"
        fi
        kill -TERM -- "-$probe_guard" >/dev/null 2>&1
        { wait "$probe_guard"; } 2>/dev/null
        kill -KILL -- "-$probe" >/dev/null 2>&1   # descendants left by the probe
      fi
      # shellcheck disable=SC2086
      env ${RETRAIT[@]+"${RETRAIT[@]}"} PYTHONDONTWRITEBYTECODE=1 TMPDIR="$RUN/tmp.$i" ${times_out:+RUN_ALL_FILE_TIMES_OUT="$times_out"} \
        uv run $DEPS python -W ignore $discovery $verbose -s "${SU_CHEMIN[$i]}" >"$RUN/sortie.$i" 2>&1 &
      fi
    elif [ "${SU_GENRE[$i]}" = npm ]; then
      # Suite npm : même relais, même groupe de processus. Les variables de la base retirées par RETRAIT (paires « -u NOM ») le sont ici par unset,
      # avant l'appel. C'est au lanceur (lancer_corps_npm) d'assurer que npm ne contacte aucun registre, ne vérifie rien en ligne et n'écrit aucune notice.
      (
        for word in ${RETRAIT[@]+"${RETRAIT[@]}"}; do
          [ "$word" = -u ] || unset -v "$word" || exit 1   # a name that cannot be dropped: the suite does not run
        done
        lancer_corps_npm
      ) >"$RUN/sortie.$i" 2>&1 &
    else
      env ${RETRAIT[@]+"${RETRAIT[@]}"} PYTHONDONTWRITEBYTECODE=1 TMPDIR="$RUN/tmp.$i" \
        "${SU_INTERP[$i]}" "${SU_CHEMIN[$i]}" >"$RUN/sortie.$i" 2>&1 &
    fi
    pid=$!
    printf '%s' "$pid" > "$RUN/pid.$i"
    # Au délai, avant l'arrêt : une ligne par processus encore vivant du groupe (5 au plus), ajoutée à la sortie de la suite. Diagnostic
    # seulement, aucun refus ; il nomme le programme, jamais les arguments, ils peuvent porter un secret. Pas de pile native : elle noierait la sortie
    # de la suite que le détail d'échec doit encore montrer.
    ( sleep "${SU_DELAI[$i]:-$DELAI}"; : >"$timeout_flag"
      [ ! -f "$RUN/measured.$i" ] || printf 'stopped\t%s\n' "$(duree_point "$(horloge)")" >>"$RUN/measured.$i"
      # Silence before the timeout: read from the last write, before the lines added below.
      [ "${ENGINE_RECORDING:-0}" != 1 ] || perl -e 'my @s = stat $ARGV[0] or exit 1; my $d = time - $s[9]; print $d > 0 ? $d : 0' \
        "$RUN/sortie.$i" >"$RUN/silent.$i" 2>/dev/null
      { alive=$(pgrep -g "$pid" 2>/dev/null | head -5)
        [ -n "$alive" ] && ps -o pid=,ppid=,stat=,etime=,ucomm= -p "$(printf '%s' "$alive" | tr '\n' ',')" 2>/dev/null | sed "s/^/$ENGINE_LABEL: alive at the timeout: /"
      } >>"$RUN/sortie.$i" 2>/dev/null
      kill -TERM -- "-$pid"; sleep 2; kill -KILL -- "-$pid" ) >/dev/null 2>&1 &
    watchdog=$!
    printf '%s' "$watchdog" > "$RUN/garde.$i"
    if [ "${ENGINE_SHOW_RUNNING:-0}" = 1 ] && [ -n "${SU_USUAL[$i]:-}" ]; then
      say_overrun "$i" "$start_ms" 2>/dev/null &
      over=$!
      printf '%s' "$over" > "$RUN/over.$i"
    fi
    set +m
    { wait "$pid"; code=$?; } 2>/dev/null
    [ -z "$over" ] || { kill -TERM -- "-$over"; wait "$over"; } 2>/dev/null
    if [ -f "$timeout_flag" ]; then
      timed_out=1
      { wait "$watchdog"; } 2>/dev/null   # le chien de garde finit son KILL : plus aucun processus de la suite
    else
      kill -TERM -- "-$watchdog" >/dev/null 2>&1
      { wait "$watchdog"; } 2>/dev/null
      kill -KILL -- "-$pid" >/dev/null 2>&1   # descendants éventuels restés après la fin normale
    fi
    end_ms=$(horloge)
    printf '%s %s %s %s\n' "$code" "$timed_out" "$start_ms" "$end_ms" > "$RUN/fin.$i.ecrit"
    mv "$RUN/fin.$i.ecrit" "$RUN/fin.$i"
  ) &
  WRAP[$i]=$!
}

# Liste complète des échecs d'une suite rouge, avant l'extrait de fin : genre et sortie de la suite. Python : chaque ligne
# « FAIL: » ou « ERROR: » avec la première ligne d'exception qui la suit ; shell : les lignes d'échec (ENGINE_FAILURE_LINE) de son bilan.
# Rien que ce que la suite imprime déjà ; rien d'imprimé s'il n'y en a aucune.
list_failures() {
  local failures
  if [ "$1" = python ]; then
    failures=$(printf '%s\n' "$2" | awk '
      /^(FAIL|ERROR): / { print "    " $0; awaiting = 1; next }
      /^(=====|-----)/ { next }
      awaiting && /^[^ \t]/ && !/^(Traceback|Ran |During handling|The above exception|OK|FAILED)/ { print "        " $0; awaiting = 0 }')
  else
    failures=$(printf '%s\n' "$2" | grep -E -e "$ENGINE_FAILURE_LINE" | sed 's/^/    /')
  fi
  [ -n "$failures" ] || return 0
  echo "    All the failures of the suite:"
  printf '%s\n' "$failures"
}

# Ligne des tests en échec d'une suite Python rouge : « <libellé> : tests en échec : <suite> : <id> <id> … », les identifiants pointés <module>.<Classe>.<méthode> des entrées
# FAIL ou ERROR, dans l'ordre de première apparition, une fois chacun ; les deux formes d'unittest (« test_x (mod.C.test_x) » et « test_x (mod.C) »). Aucune ligne si une entrée n'est pas une méthode de test
# (setUpClass, échec d'import…), si un composant n'est pas un identifiant ASCII, ou au-delà de 50 identifiants : la suite est alors relancée entière. Ne change ni verdict, ni compte, ni code. Argument : nom de la suite, sortie.
# Elle sert à rejouer les seuls tests échoués.
failed_tests_line() {
  local ids awk_output kind_lines real_root
  real_root=$(cd "$RACINE" 2>/dev/null && pwd -P) || real_root=$RACINE
  awk_output=$(printf '%s\n' "$2" | LC_ALL=C ROOT_A="$RACINE" ROOT_B="$real_root" awk '
    BEGIN { a = ENVIRON["ROOT_A"]; b = ENVIRON["ROOT_B"]; if (length(a) >= length(b)) { long_root = a; short_root = b } else { long_root = b; short_root = a } }
    /^UNEXPECTED SUCCESS: / || /unexpected successes=/ { unusable = 1 }   # un succes inattendu est rouge sans etre un FAIL ni un ERROR : le rejeu des seuls FAIL le perdrait
    function replace_all(s, r, m,   i, result) { if (r == "") return s; result = ""; while ((i = index(s, r)) > 0) { result = result substr(s, 1, i - 1) m; s = substr(s, i + length(r)) } return result s }
    /^(FAIL|ERROR): / {
      open_report = 0; current = ""
      line = $0; line_kind = ($0 ~ /^FAIL: /) ? "echec" : "erreur"; sub(/^(FAIL|ERROR): /, "", line)
      if (!match(line, /^[A-Za-z0-9_]+ \([^)]*\)/)) { unusable = 1; next }
      test_name = line; sub(/ .*$/, "", test_name)
      inner = substr(line, length(test_name) + 3, RLENGTH - length(test_name) - 3)
      if (test_name !~ /^test/) { unusable = 1; next }
      if (substr(inner, length(inner) - length(test_name)) == "." test_name) id = inner; else id = inner "." test_name
      n = split(id, parts, ".")
      for (k = 1; k <= n; k++) if (parts[k] !~ /^[A-Za-z_][A-Za-z0-9_]*$/) { unusable = 1 }
      if (id ~ /^unittest\.loader\./) unusable = 1
      if (!(id in seen)) { seen[id] = 1; ordered[++total] = id; kind_of[id] = line_kind; current = id; open_report = 1; dash_seen = 0 }
      next
    }
    # Message du test : la derniere ligne non vide de son rapport, entre la ligne de tirets sous son en-tete et la ligne suivante de signes egal ou de tirets.
    open_report {
      if ($0 ~ /^-+$/ && length($0) >= 40 && !dash_seen) { dash_seen = 1; next }
      if ($0 ~ /^[=-]+$/ && length($0) >= 40) { open_report = 0; next }
      if (dash_seen && $0 ~ /[^ \t\r]/) { m = $0; gsub(/[\t\r]/, " ", m); message_of[current] = m }
    }
    END { if (unusable || total == 0 || total > 50) exit; s = ""; for (k = 1; k <= total; k++) s = s (k > 1 ? " " : "") ordered[k]; print s; for (k = 1; k <= total; k++) { m = message_of[ordered[k]]; m = replace_all(m, long_root, "<racine>"); m = replace_all(m, short_root, "<racine>"); print ordered[k] "\t" kind_of[ordered[k]] "\t" m } }')
  ids=${awk_output%%$'\n'*}
  kind_lines=${awk_output#*$'\n'}
  [ -z "$ids" ] || echo "$ENGINE_LABEL: failed tests: $1: $ids"
  # Quand le lanceur donne un fichier des échecs (ECHECS_FICHIER), les mêmes tests avec leur genre (echec|erreur) et leur message (racine de l'arbre remplacée par <racine>) y sont ajoutés ; aucune sortie ne change.
  if [ -n "$ids" ] && [ -n "$ECHECS_FICHIER" ]; then
    printf '%s\n' "$kind_lines" | awk -F'\t' -v s="$1" '{ print s "\t" $1 "\t" $2 "\t" $3 }' >> "$ECHECS_FICHIER" 2>/dev/null
  fi
}

# Affiche la ligne de la suite d'indice $1 (sa suite et toutes les précédentes ont fini) et compte son résultat.
show_suite() {
  local i=$1 name kind label code timed_out start_ms end_ms n unittest_seconds summary passed failed skipped no_test_note
  name=${SU_NOM[$i]}; kind=${SU_GENRE[$i]}
  if [ "$kind" = python ]; then label=$name; elif [ "$kind" = npm ]; then label="$name (npm)"; else label="$name (shell)"; fi
  if [ "${SU_ABSENT[$i]}" = 1 ]; then
    if [ "$kind" = npm ]; then
      ligne "$label" "?" "ÉCHEC: npm suite missing: $name"
      echouees+=("$name (npm suite missing)")
    else
      ligne "$label" "?" "ÉCHEC: script listed but missing: ${SU_CHEMIN[$i]}"
      garder_rouge "$label" "script missing" ""
      echouees+=("$name (${SU_CHEMIN[$i]} missing)")
    fi
    suites=$((suites + 1)); echecs=$((echecs + 1))
    return
  fi
  [ "$kind" != npm ] || npm_lancees=$((npm_lancees + 1))
  local SUITE_NOTE=""
  if [ "${ENGINE_MEASURED:-0}" = 1 ] && ! LC_ALL=C awk -F'\t' 'NF == 4 { found = 1 } END { exit !found }' "$RUN/measured.$i" 2>/dev/null; then
    SUITE_NOTE=" · measured per suite"
  fi
  read -r code timed_out start_ms end_ms < "$RUN/fin.$i"
  MS=$(( end_ms - start_ms )); [ "$MS" -ge 0 ] || MS=0; DURATION_TEXT=$(duree "$MS")
  output=$(cat "$RUN/sortie.$i")
  # "output" is read for the verdict and the counts; "said" is what may be repeated of it.
  local hidden=0 said=$output
  [ "${SU_KEEP_OUTPUT[$i]:-1}" != 0 ] || { hidden=1; said=""; }
  # Per-file durations, before any verdict so that a suite cut at its time limit keeps them. No durations file, nothing written; a failure changes nothing.
  if [ -n "$DUREES_FICHIER" ] && [ -s "$RUN/file_times.$i" ]; then
    local per_file=${RUN_ALL_FILE_DURATIONS:-$(dirname "$DUREES_FICHIER")/file_durations.tsv}
    ( umask 077; mkdir -p "$(dirname "$per_file")" &&
      PREFIX="$IDENTIFIANT"$'\t'"$name" LC_ALL=C awk -F'\t' 'NF == 4 { print ENVIRON["PREFIX"] "\t" $0 }' "$RUN/file_times.$i" >> "$per_file" ) 2>/dev/null || true
  fi
  [ "$PHASE_SUITES" != "$ENGINE_SKIP_PHASE" ] || "$ENGINE_SKIP_REPORT" "$name" "$kind" "$said"
  if [ "$timed_out" -eq 1 ]; then
    noter_suite "$name" "$label" "$kind" "délai" ""
    local limit=${SU_DELAI[$i]:-$DELAI}
    ligne "$label" "?" "ÉCHEC: timeout exceeded ($limit s) · $DURATION_TEXT s"
    [ "$hidden" = 1 ] || printf '%s\n' "$output" | tail -30 | sed 's/^/    /'
    garder_rouge "$label" "ÉCHEC: timeout exceeded ($limit s)" "$said"
    suites=$((suites + 1)); echecs=$((echecs + 1)); echouees+=("$name (timeout exceeded)")
    return
  fi
  if [ "$kind" = python ]; then
    n=$(printf '%s\n' "$output" | sed -n 's/^Ran \([0-9][0-9]*\) test.*/\1/p' | tail -1)
    unittest_seconds=$(printf '%s\n' "$output" | sed -n 's/^Ran [0-9][0-9]* tests\{0,1\} in \([0-9][0-9]*\.[0-9]*\)s.*/\1/p' | tail -1)
    summary=$(printf '%s\n' "$output" | tail -1)
    skipped=$(printf '%s\n' "$summary" | sed -n 's/.*skipped=\([0-9][0-9]*\).*/\1/p' | tail -1)
    # Counts come from the output of the suite: digits only, read in base ten, before any computation.
    case $skipped in ''|*[!0123456789]*|??????????*) skipped=0 ;; esac
    case $n in *[!0123456789]*|??????????*) n="" ;; esac
    [ -z "$n" ] || n=$((10#$n))
    sautes_python=$((sautes_python + 10#$skipped))
    suites=$((suites + 1)); total=$((total + ${n:-0}))
    if [ "$hidden" = 1 ]; then   # of the last line, the skipped count only
      summary=""
      if [ "$((10#$skipped))" -gt 0 ]; then
        summary="skipped=$((10#$skipped))"
        [ "$code" -ne 0 ] || summary="OK ($summary)"
      fi
    fi
    if [ "$code" -eq 0 ] && [ "${n:-0}" -gt 0 ]; then   # a suite that ran no test is red
      noter_suite "$name" "$label" python ok "$unittest_seconds"
      ligne "$label" "$n" "${summary:-OK} · $DURATION_TEXT s"
      [ "$BAVARD" -eq 1 ] && [ "$hidden" = 0 ] && printf '%s\n' "$output"
    else
      noter_suite "$name" "$label" python "échec" "$unittest_seconds"
      no_test_note=""; [ "$n" != 0 ] || no_test_note="no test ran, "
      local reason=": $no_test_note$summary"
      if [ "$hidden" = 1 ]; then reason="$no_test_note$summary"; reason=${reason%, }; reason=${reason:+: $reason}; fi
      ligne "$label" "${n:-?}" "ÉCHEC (code $code)$reason · $DURATION_TEXT s"
      list_failures python "$said"
      failed_tests_line "$name" "$said"
      [ "$hidden" = 1 ] || printf '%s\n' "$output" | tail -30 | sed 's/^/    /'
      garder_rouge "$label" "ÉCHEC (code $code)" "$said"
      echecs=$((echecs + 1)); echouees+=("$name")
    fi
  else
    passed=$(printf '%s\n' "$output" | LC_ALL=C sed -n "s/$ENGINE_COUNT_LINE/\1/p" | tail -1)
    failed=$(printf '%s\n' "$output" | LC_ALL=C sed -n "s/$ENGINE_COUNT_LINE/\2/p" | tail -1)
    # Same rule as above: a count that is not a number is unreadable, so the suite is red.
    case $passed in *[!0123456789]*|??????????*) passed=""; failed="" ;; esac
    case $failed in *[!0123456789]*|??????????*) passed=""; failed="" ;; esac
    [ -z "$passed" ] || passed=$((10#$passed))
    [ -z "$failed" ] || failed=$((10#$failed))
    n=$(( ${passed:-0} + ${failed:-0} ))
    suite_skips=$(printf '%s\n' "$output" | grep -c -e "$ENGINE_SKIP_LINE")   # une ligne de saut par branche sautée, comptée une fois
    if [ "$kind" = npm ]; then sautes_npm=$((sautes_npm + suite_skips)); else sautes_shell=$((sautes_shell + suite_skips)); fi   # les sauts npm à part
    skip_note=""; failure_skip_note=""
    if [ "$suite_skips" -gt 0 ]; then skip_note=" (skipped=$suite_skips)"; failure_skip_note=", skipped=$suite_skips"; fi
    suites=$((suites + 1)); total=$((total + n))
    named_failure=""
    [ "$kind" != npm ] || named_failure=$(printf '%s\n' "$output" | LC_ALL=C sed -n "s/$ENGINE_NAMED_FAILURE//p" | head -1)   # suite npm : un contrôle a refusé de la lancer
    if [ -n "$named_failure" ]; then
      noter_suite "$name" "$label" "$kind" "échec" ""
      [ "$hidden" = 0 ] || named_failure="refused"
      ligne "$label" "?" "ÉCHEC: $named_failure · $DURATION_TEXT s"
      [ "$hidden" = 1 ] || printf '%s\n' "$output" | tail -30 | sed 's/^/    /'
      garder_rouge "$label" "ÉCHEC: $named_failure" "$said"
      echecs=$((echecs + 1)); echouees+=("$name")
    elif [ "$code" -eq 0 ] && [ -n "$passed" ] && [ "${failed:-1}" -eq 0 ] && [ "$n" -gt 0 ]; then
      noter_suite "$name" "$label" "$kind" ok ""
      ligne "$label" "$n" "OK$skip_note · $DURATION_TEXT s"
      [ "$BAVARD" -eq 1 ] && [ "$hidden" = 0 ] && printf '%s\n' "$output"
    else
      noter_suite "$name" "$label" "$kind" "échec" ""
      no_test_note=""; { [ -z "$passed" ] || [ "$n" -ne 0 ]; } || no_test_note=", no test ran"
      ligne "$label" "$n" "ÉCHEC (code $code, ${failed:-?} failure(s)$failure_skip_note$no_test_note) · $DURATION_TEXT s"
      list_failures shell "$said"
      [ "$hidden" = 1 ] || printf '%s\n' "$output" | tail -30 | sed 's/^/    /'
      garder_rouge "$label" "ÉCHEC (code $code)" "$said"
      echecs=$((echecs + 1)); echouees+=("$name")
    fi
  fi
}

# Une suite en série peut-elle partir maintenant ? Toujours quand plus rien ne tourne. Sinon seulement une entrée « chevauche », le
# chevauchement permis, au plus la moitié des tâches (au moins une) en cours, aucune d'elles en série ni exclue du chevauchement. Que toutes les
# suites en parallèle aient démarré tient à l'ordre de départ : les suites en série sont à la fin, la boucle les atteint après la dernière.
serie_peut_partir() {   # indice
  local i=$1 k=0 j
  [ "${#RUNNING[@]}" -gt 0 ] || return 0
  [ "$OVERLAP" -eq 1 ] && [ "${SU_CHEV[$i]}" = 1 ] || return 1
  [ "${#RUNNING[@]}" -le "$MAX_OVERLAP" ] || return 1
  while [ "$k" -lt "${#RUNNING[@]}" ]; do
    j=${RUNNING[$k]}
    [ "${SU_SERIE[$j]}" = 0 ] || return 1
    [ "${SU_SANS[$j]}" = 0 ] || return 1
    k=$((k + 1))
  done
  return 0
}

prepare_uv_environments() {
  local script start_ms end_ms n=0 prep_output code=0 had_lock
  local uv_scripts=()
  while IFS= read -r script; do
    [ -n "$script" ] && uv_scripts+=("$script")
  done < <(scripts_uv_suivis)
  [ "${#uv_scripts[@]}" -gt 0 ] || return 0
  start_ms=$(horloge)
  for script in "${uv_scripts[@]}"; do
    had_lock=0; [ -e "$script.lock" ] && had_lock=1
    if [ "$had_lock" -eq 1 ]; then
      prep_output=$(uv sync --script "$script" --frozen 2>&1); code=$?
    else
      prep_output=$(uv sync --script "$script" 2>&1); code=$?
      rm -f "$script.lock" 2>/dev/null   # verrou créé par la préparation : retiré, l'arbre reste propre
    fi
    n=$((n + 1))
    if [ "$code" -ne 0 ]; then   # avertissement, pas un rouge : les autres scripts sont préparés, aucune suite n'est sautée
      AVERT_PREP="${AVERT_PREP:+$AVERT_PREP, }$script"
      echo "$ENGINE_LABEL: warning: uv preparation failed: $script (code $code)"
      printf '%s\n' "$prep_output" | tail -10 | sed 's/^/    /'
    fi
  done
  end_ms=$(horloge)
  MS=$(( end_ms - start_ms )); [ "$MS" -ge 0 ] || MS=0
  if [ -n "$AVERT_PREP" ]; then
    noter_suite preparation "uv preparation" uv "échec" ""
  else
    noter_suite preparation "uv preparation" uv ok ""
  fi
  echo "$ENGINE_LABEL: uv environments prepared: $n script(s) · $(duree "$MS") s"
}

# Boucle de planification : terminer, lancer, afficher dans l'ordre déclaré, attendre.
boucle_des_suites() {
STATE=()   # 0 à lancer, 1 en cours, 2 fini
i=0; while [ "$i" -lt "$NB" ]; do STATE+=(0); i=$((i + 1)); done
next_start=0; shown=0; start_count=${#START_ORDER[@]}
while [ "$shown" -lt "$NB" ]; do
  remaining=(); k=0
  while [ "$k" -lt "${#RUNNING[@]}" ]; do
    i=${RUNNING[$k]}
    if [ -f "$RUN/fin.$i" ]; then STATE[$i]=2; else remaining+=("$i"); fi
    k=$((k + 1))
  done
  RUNNING=(); k=0
  while [ "$k" -lt "${#remaining[@]}" ]; do RUNNING+=("${remaining[$k]}"); k=$((k + 1)); done
  while [ "$next_start" -lt "$start_count" ] && [ "${#RUNNING[@]}" -lt "$TACHES" ]; do
    i=${START_ORDER[$next_start]}
    # une suite en série tourne seule, sauf une entrée « chevauche » sous les quatre conditions de serie_peut_partir
    if [ "$TACHES" -gt 1 ] && [ "${SU_SERIE[$i]}" = 1 ] && ! serie_peut_partir "$i"; then break; fi
    # A first suite runs alone: it waits for the one before it, and every other suite waits for it.
    if [ "${#RUNNING[@]}" -gt 0 ] && { [ "${SU_FIRST[$i]:-0}" = 1 ] || [ "${SU_FIRST[${RUNNING[0]}]:-0}" = 1 ]; }; then break; fi
    next_start=$((next_start + 1))
    if [ "${SU_ABSENT[$i]}" = 1 ]; then STATE[$i]=2; continue; fi
    observer_concurrence
    [ "$ENGINE_RECORDING" != 1 ] || record_suite_open "$i"
    [ "${ENGINE_SHOW_RUNNING:-0}" != 1 ] || say_running "$i"
    start_suite "$i"
    STATE[$i]=1; RUNNING+=("$i")
  done
  while [ "$shown" -lt "$NB" ] && [ "${STATE[$shown]}" = 2 ]; do
    red_before=$echecs
    show_suite "$shown"
    ENGINE_CLOSING=$ENGINE_RECORDING
    [ "$ENGINE_RECORDING" != 1 ] || record_suite_close "$shown" $((echecs - red_before))
    shown=$((shown + 1))
    ENGINE_CLOSING=0
    [ -z "$ENGINE_PENDING" ] || interrompre "$ENGINE_PENDING"
  done
  [ "$shown" -lt "$NB" ] || break
  if [ "$TACHES" -eq 1 ] && [ "${#RUNNING[@]}" -eq 1 ]; then
    { wait "${WRAP[${RUNNING[0]}]}"; } 2>/dev/null   # une seule tâche : pas de sondage, la suite finie réveille le lanceur
  else
    sleep 0.1
  fi
done
}
