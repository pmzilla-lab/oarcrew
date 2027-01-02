#!/bin/bash
# Simple launcher: runs the suites a project declares in workshop.json (section "launcher"), in series unless launcher.parallel.
# Usage, from the root of the project: /bin/bash <version>/tools/run_suites.sh [--database] [name...]   (no name: every suite, declared order)
# The suites of launcher.first_suites run before the others, one at a time. The checks of launcher.data_checks are tried at every launch, and the
# variables of launcher.removed_variables are absent from every command of the project. --database keeps them, and runs one suite at a time.
# Exit code: 0 every asked suite shown and green; 1 every one shown, at least one red; 2 nothing run, or incomplete result;
# 75 another full pass holds the place (launcher.heavy_lock), nothing was started.
# In a project that names its version (workshop.version), the first line says which version runs, or that nothing proves it.
# The return code of a command decides; a missing or empty folder, or a silent success, is red. The engine does the rest (bash 3.2).
set -u

refuse() {   # reason
  echo "run_suites: $1"
  exit 2
}

# What a caller says of the run, for the record; removed so that no suite inherits it.
trigger=${RUN_SUITES_TRIGGER:-}; branch=${RUN_SUITES_BRANCH:-}; ticket=${RUN_SUITES_TICKET:-}
unset RUN_SUITES_TRIGGER RUN_SUITES_BRANCH RUN_SUITES_TICKET
case $trigger in
  session|push|night|author|check) ;;
  '') trigger=${CLAUDECODE+session} ;;
  *) refuse "RUN_SUITES_TRIGGER: one of session, push, night, author, check" ;;
esac

database=0
if [ "${1:-}" = --database ]; then database=1; shift; fi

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

# Prints the timeout, the folder of the record (empty: nothing is recorded), the project, the days and the size of a red output, the total
# size of the kept outputs, the folder of
# the lock (empty: none), the number of places, the overrun factor, the number
# of suites at once, the variables to remove, then nine lines per suite, the first suites ahead (whether it is a first one, whether it is serial, whether its output is kept, its time limit or nothing, the two parts of a plain unittest command or nothing, name, folder, command); a refused setting is said and nothing runs.
reader='
import os
import sys
sys.path.insert(0, sys.argv[1])
import workshop_settings as settings

def record():
    days = settings.read_optional(".", "launcher", "red_output_days", int, None)
    if days is not None and days < 1:
        raise settings.SettingsError(settings.NAME + ": setting launcher.red_output_days: at least 1")
    size = settings.read_optional(".", "launcher", "red_output_kb", int, None)
    if size is not None and size < 16:
        raise settings.SettingsError(settings.NAME + ": setting launcher.red_output_kb: at least 16")
    total = settings.read_optional(".", "launcher", "red_outputs_total_kb", int, None)
    if total is not None and total < 1:
        raise settings.SettingsError(settings.NAME + ": setting launcher.red_outputs_total_kb: at least 1")
    records, project = settings.record_place(".")
    if records == "none":
        return ["", "", "", "", ""]
    place = [records, project] + ["" if value is None else str(value) for value in (days, size, total)]
    # A place or a name that cannot be handed to the shell as one line: nothing is recorded, the run goes on.
    if any(mark in value for value in place for mark in "\n\r\0"):
        return ["", "", "", "", ""]
    try:
        "".join(place).encode("utf-8")
    except UnicodeEncodeError:
        return ["", "", "", "", ""]
    return place

def places():
    lock = settings.read_optional(".", "launcher", "heavy_lock", str, None)
    if lock is not None and (not lock.startswith(("/", "~/")) or any(mark in lock for mark in "\n\r\0")):
        raise settings.SettingsError(settings.NAME + ": setting launcher.heavy_lock: a full path or \"~/...\"")
    number = settings.read_optional(".", "rhythm", "heavy_computations", int, 1)
    if number < 1:
        raise settings.SettingsError(settings.NAME + ": setting rhythm.heavy_computations: at least 1")
    factor = settings.read_above(".", "launcher", "overrun_factor", 1, 1.5)
    parallel = settings.read_optional(".", "launcher", "parallel", int, 1)
    if parallel < 1:
        raise settings.SettingsError(settings.NAME + ": setting launcher.parallel: at least 1")
    return ["" if lock is None else os.path.expanduser(lock), str(number), str(factor), str(parallel)]

try:
    declared = settings.suites(".")
    needs = settings.read_commands(".", "launcher", "needs")
    checks = settings.read_commands(".", "launcher", "launch_checks")
    settings.read_seconds(".", "launcher", "launch_check_seconds", checks)
    settings.read_names(".", "launcher", "data_checks", checks)
    settings.read_commands(".", "launcher", "user_gestures")
    removed = settings.read_variables(".", "launcher", "removed_variables")
    first = settings.read_names(".", "launcher", "first_suites", [suite["name"] for suite in declared])
    declared.sort(key=lambda suite: first.index(suite["name"]) if suite["name"] in first else len(first))
    for suite in declared:
        for need in suite.get("needs", []):
            if need not in needs:
                who = suite["name"]
                raise settings.SettingsError(f"{settings.NAME}: suite {who}: need {need} is not declared in launcher.needs")
    timeout = settings.read(".", "launcher", "timeout", int)
    if timeout < 1:
        raise settings.SettingsError(settings.NAME + ": setting launcher.timeout: at least 1")
    lines = [str(timeout)] + record() + places() + [" ".join(removed)]
    for suite in declared:
        lines += ["1" if suite["name"] in first else "0"]
        lines += ["1" if suite.get("serial", False) else "0", "1" if suite.get("keep_output", True) else "0", str(suite.get("timeout", ""))] + list(settings.split_plain(suite["command"]) or ("", ""))
        lines += [suite[field] for field in settings.SUITE_FIELDS]   # last, never empty: "$(...)" drops the trailing lines
    sys.stdout.buffer.write("".join(line + "\n" for line in lines).encode("utf-8"))
except (settings.SettingsError, UnicodeError) as error:
    sys.stderr.buffer.write(("run_suites: " + str(error) + "\n").encode("utf-8", "backslashreplace"))
    sys.exit(2)
'
declared=$(python3 -I -B -c "$reader" "$tools") || exit 2

firsts=(); serials=(); keeps=(); names=(); folders=(); commands=(); limits=(); heads=(); tails=(); declared_count=0; known=" "; DELAI=""; records=""; project=""; output_days=""; output_kb=""; output_total=""; heavy_lock=""; place_count=1; overrun_factor=""; parallel=""; removed=""
{
  IFS= read -r DELAI
  IFS= read -r records
  IFS= read -r project
  IFS= read -r output_days
  IFS= read -r output_kb
  IFS= read -r output_total
  IFS= read -r heavy_lock
  IFS= read -r place_count
  IFS= read -r overrun_factor
  IFS= read -r parallel
  IFS= read -r removed
  while IFS= read -r first && IFS= read -r serial && IFS= read -r keep && IFS= read -r limit && IFS= read -r head && IFS= read -r tail \
    && IFS= read -r name && IFS= read -r folder && IFS= read -r command; do
    firsts+=("$first"); serials+=("$serial"); keeps+=("$keep"); names+=("$name"); folders+=("$folder"); commands+=("$command"); limits+=("$limit"); heads+=("$head"); tails+=("$tail")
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
ENGINE_MEASURED=0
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
TACHES=$parallel
if [ "$database" -eq 1 ]; then
  TACHES=1
else
  for name in $removed; do RETRAIT+=(-u "$name"); done   # identifiers only, checked by the reader
fi

# Shared variables of the engine, under its names.
RACINE=$PWD; BAVARD=1; PHASE_SUITES=""; DEPS=""; GENRE="filtré"; DEBUT_TOTAL=""; DATE_DEBUT=""; IDENTIFIANT=""; POSTE=""
DUREES_FICHIER=""; DUREES_PANNE=""; DUREES_SUITES_FICHIER=""; ECHECS_FICHIER=""; ROUGES_DIR=""; ROUGES_TEXTE=""; LENTES=""; RANG=0
JOURNAL_COMPLETS=""; PRESENCE_DIR=""; AVERT_PREP=""; AUTRES_MAX=0; AUTRES_GENRES=""; CONCURRENT=0; CHARGE_MAX=""
total=0; suites=0; echecs=0; echouees=(); sautes_python=0; sautes_shell=0; sautes_npm=0; npm_lancees=0
NB=0; SU_NOM=(); SU_GENRE=(); SU_CHEMIN=(); SU_INTERP=(); SU_ABSENT=(); SU_SERIE=(); SU_CHEV=(); SU_SANS=()

# Functions the engine calls.
mode_serie() { echo seul; }   # a serial suite never overlaps another
sans_chevauchement() { return 1; }
processus_vivant() { kill -0 "$1" 2>/dev/null; }
ecrire_journal() { :; }
presence_retirer() { :; }
scripts_uv_suivis() { :; }
ids_de_suite() { :; }
lancer_corps_npm() { return 1; }
report_no_skip() { :; }

RUNNING=(); WRAP=(); SU_DELAI=(); SU_USUAL=(); SU_KEEP_OUTPUT=(); SU_FIRST=()
ENGINE_SHOW_RUNNING=1; ENGINE_OVERRUN_FACTOR=$overrun_factor; ENGINE_CLOSE_LOCK=0
RUN=$(mktemp -d "${TMPDIR:-/tmp}/run_suites.XXXXXX") || refuse "cannot create a temporary folder"
watcher=""
stop_watcher() {
  [ -z "$watcher" ] || { kill "$watcher"; wait "$watcher"; } 2>/dev/null
  watcher=""
}
trap 'stop_watcher; rm -rf "$RUN"' EXIT
trap 'stop_watcher; interrompre INT' INT
trap 'stop_watcher; interrompre TERM' TERM

kind=named
[ "$#" -gt 0 ] || kind=full
# The record of the run (tools/test_runs.py), when a place is set for it.
if [ -n "$records" ]; then
  ENGINE_RECORD=(python3 -I -B "$tools/test_runs.py" record --records="$records" --root="$PWD" --project="$project" --launcher=run_suites
                 --pass="$(date +%Y%m%d-%H%M%S)-$$" --kind="$kind")
  [ -z "$trigger" ] || ENGINE_RECORD+=(--trigger="$trigger")
  [ -z "$branch" ] || ENGINE_RECORD+=(--branch="$branch")
  [ -z "$ticket" ] || ENGINE_RECORD+=(--ticket="$ticket")
  [ -z "$output_days" ] || ENGINE_RECORD+=(--red-output-days="$output_days")
  [ -z "$output_kb" ] || ENGINE_RECORD+=(--red-output-kb="$output_kb")
  [ -z "$output_total" ] || ENGINE_RECORD+=(--red-outputs-total-kb="$output_total")
fi
# The single row of a start that is refused.
record_refusal() {   # arguments of "record" beside the result
  [ -n "$records" ] || return 0
  record_call --result=refused --seconds=0 "$@" || echo "run_suites: 1 rows not recorded"
}

# Before the lock and the suites: launch checks and gestures of the user (a full pass, or a run for a push; the data checks at every launch),
# then the needs of the asked suites. Each command has 10 s (a launch check: its own limit when one is set) and its own process group. Writes the names of the refusing checks and the suites a need sets aside.
preflight='
import os
import signal
import subprocess
import sys
import tempfile
sys.path.insert(0, sys.argv[1])
import workshop_settings as settings

run, checked, asked = sys.argv[2], sys.argv[3] == "1", sys.argv[4:]

def stop(*_):
    raise SystemExit(130)

for number in (signal.SIGINT, signal.SIGTERM):
    signal.signal(number, stop)

def attempt(command, limit=10):
    """(None when the command answered 0, else what it answered; the last 30 lines of its output)."""
    with tempfile.TemporaryFile() as sink:
        child = subprocess.Popen(["/bin/sh", "-c", command], stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT,
                                 start_new_session=True)
        try:
            code = child.wait(timeout=limit)
            answer = None if code == 0 else f"code {code if code > 0 else 128 - code}"
        except subprocess.TimeoutExpired:
            answer = f"no answer in {limit} s"
        finally:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            child.wait()
        sink.seek(0, os.SEEK_END)
        sink.seek(max(sink.tell() - 65536, 0))
        return answer, sink.read().splitlines(keepends=True)[-30:]

def tried(commands, limits={}):
    found = []
    for name, command in commands.items():
        answer, output = attempt(command, limits.get(name, 10))
        if answer:
            sys.stdout.flush()
            sys.stdout.buffer.write(b"".join(line if line.endswith(b"\n") else line + b"\n" for line in output))
            found.append((name, answer))
    return found

suites = [suite for suite in settings.suites(".") if not asked or suite["name"] in asked]
checks = settings.read_commands(".", "launcher", "launch_checks")
limits = settings.read_seconds(".", "launcher", "launch_check_seconds", checks)
always = settings.read_names(".", "launcher", "data_checks", checks)
refused = tried({name: command for name, command in checks.items() if checked or name in always}, limits)
wanted = {need for suite in suites for need in suite.get("needs", [])}
absent = {name for name, command in settings.read_commands(".", "launcher", "needs").items()
          if name in wanted and attempt(command)[0]}
reserved = tried(settings.read_commands(".", "launcher", "user_gestures")) if checked else []
unproven = [(suite["name"], ", ".join(need for need in suite.get("needs", []) if need in absent)) for suite in suites]
unproven = [(name, needs) for name, needs in unproven if needs]

def listed(pairs):
    return ", ".join(f"{name} ({what})" for name, what in pairs)

for label, pairs in (("refused before any suite", refused), ("cannot be proven here", unproven), ("reserved to the user", reserved)):
    if pairs:
        print(f"run_suites: {label}: {listed(pairs)}", flush=True)
for file, lines in (("refused", [name for name, _ in refused]), ("unproven", [f"{name} {needs}" for name, needs in unproven])):
    with open(os.path.join(run, file), "w", encoding="utf-8") as handle:
        handle.write("".join(line + "\n" for line in lines))
sys.exit(2 if refused else 0)
'
# The commit of the pass, fixed before anything of the project runs, then read again beside the suites.
commit_reader='
import os
import signal
import subprocess
import sys
import time

def head():
    """The commit; None when there is no Git project; "" when a Git tree does not give it, git absent included."""
    here = os.getcwd()
    while not os.path.lexists(os.path.join(here, ".git")):
        if os.path.dirname(here) == here:
            return None
        here = os.path.dirname(here)
    env = {name: value for name, value in os.environ.items()
           if name not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE")}
    try:
        found = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=5, encoding="ascii", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return ""
    return found.stdout.strip() if found.returncode == 0 else ""

if len(sys.argv) == 1:
    now = head()
    print("unreadable" if now == "" else now or "")
    sys.exit(0)
start, flag, launcher = sys.argv[1], sys.argv[2], int(sys.argv[3])

def say_changed(now):
    print(f"run_suites: the commit changed during the run: {start[:12]} at the start, {now[:12]} now", flush=True)
    open(flag, "w").close()

# A launcher of 0 is the final reading: code 0 for the start commit itself, 3 for anything else, once said.
if not launcher:
    now = head()
    if now == start:
        sys.exit(0)
    if not now:
        print("run_suites: the commit cannot be read at the end of the run", flush=True)
    elif not os.path.exists(flag):
        say_changed(now)
    sys.exit(3)
while not os.path.exists(flag):
    now = head()
    if now and now != start:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        say_changed(now)
    elif os.getppid() != launcher:
        break
    else:
        time.sleep(4)
'
start_commit=$(python3 -I -B -c "$commit_reader") || start_commit=unreadable
if [ "$start_commit" = unreadable ]; then
  echo "run_suites: the commit cannot be read at the start of the run"
  : > "$RUN/changed"
  start_commit=""
fi

checked=0
if [ "$kind" = full ] || [ "$trigger" = push ]; then checked=1; fi
env ${RETRAIT[@]+"${RETRAIT[@]}"} python3 -I -B -c "$preflight" "$tools" "$RUN" "$checked" "$@"
case $? in
  0) ;;
  2) refusals=()
     while IFS= read -r name; do refusals+=(--refused-by="$name"); done < "$RUN/refused"
     record_refusal "${refusals[@]}"
     exit 2 ;;
  *) refuse "the launch checks could not be run" ;;
esac
unproven=" "; unproven_names=(); unproven_text=""
while IFS=' ' read -r name needs; do
  unproven="$unproven$name "; unproven_names+=("$name"); unproven_text="${unproven_text:+$unproven_text, }$name ($needs)"
done < "$RUN/unproven"

# One place per full pass: a lock on an open file, freed by the system when its holders are gone; the suites do not inherit it.
taker='
import fcntl
import os
import subprocess
import sys
import time

trigger, branch, ticket = sys.argv[1:]
try:
    fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    held = os.pread(9, 1000, 0).decode("utf-8", "replace").splitlines()
    print("run_suites: another full pass holds the place: " + (held[0] if held else "holder not known yet"))
    sys.exit(1)
except OSError:
    sys.exit(2)
os.ftruncate(9, 0)
if not branch:
    try:
        branch = subprocess.run(["git", "branch", "--show-current"], stdin=subprocess.DEVNULL, capture_output=True, timeout=5,
                                encoding="utf-8", errors="replace").stdout.strip()
    except (OSError, subprocess.SubprocessError):
        branch = ""
trigger, branch, ticket = [value or "unknown" for value in (trigger, branch, ticket)]
line = "trigger %s, branch %s, ticket %s, since %s\n" % (trigger, branch, ticket, time.strftime("%H:%M"))
os.pwrite(9, line.encode("utf-8", "replace"), 0)
'
cannot_check() { refuse "the place cannot be checked"; }
waited=""
if [ "$kind" = full ] && [ -n "$heavy_lock" ]; then
  ( umask 077; mkdir -p "$heavy_lock" ) 2>/dev/null || { echo "run_suites: the place cannot be checked"; exit 2; }
  taken=0; holders=""; place=1
  while [ "$place" -le "$place_count" ] && [ "$taken" -eq 0 ]; do
    ( umask 077; : >> "$heavy_lock/place.$place" ) 2>/dev/null || { echo "run_suites: the place cannot be checked"; exit 2; }
    exec 9<> "$heavy_lock/place.$place"
    holder=$(python3 -I -B -c "$taker" "$trigger" "$branch" "$ticket")
    case $? in
      0) taken=1 ;;
      1) holders="${holders:+$holders
}$holder"; exec 9>&- ;;
      *) echo "run_suites: the place cannot be checked"; exit 2 ;;
    esac
    place=$((place + 1))
  done
  if [ "$taken" -eq 0 ]; then
    printf '%s\n' "$holders"
    record_refusal
    exit 75
  fi
  ENGINE_CLOSE_LOCK=1
  if [ -n "$records" ]; then
    waited=$(python3 -I -B "$tools/test_runs.py" waited --records="$records" --root="$PWD" --project="$project" ${branch:+--branch="$branch"} 2>/dev/null) || waited=""
  fi
fi

# The script of every suite: it reads its folder and its command in files beside it, so that no text of the project enters any code.
# It ends with the count line the engine reads, after a newline, so that a line printed by the suite never wins.
relay='here=${0%/*}; number=${0##*.}
folder=$(cat "$here/folder.$number"); command=$(cat "$here/command.$number")
no_test() { printf "\n0 green, 0 red\n"; exit 1; }
[ -n "$(find "./$folder/" -type f -print -quit 2>/dev/null)" ] || no_test
# The recorder of test files: offered to every command, and put in place of "-m unittest" in a plain one that can start it.
unset TEST_RECORDER TEST_RECORDER_OUT
if [ -r "$here/recorder.$number" ]; then
  export TEST_RECORDER="$(cat "$here/recorder.$number")" TEST_RECORDER_OUT="$here/measured.$number"
  if [ -f "$here/head.$number" ]; then
    head=$(cat "$here/head.$number")
    /bin/sh -c "exec $head \"\$TEST_RECORDER\" --help" </dev/null >/dev/null 2>&1 &
    probe=$!
    ( sleep 10; kill -KILL "$probe" ) >/dev/null 2>&1 &
    guard=$!
    if { wait "$probe"; } 2>/dev/null; then command="$head \"\$TEST_RECORDER\" $(cat "$here/tail.$number")"; fi
    { kill "$guard"; wait "$guard"; } 2>/dev/null
  fi
fi
/bin/sh -c "$command" </dev/null 2>&1
code=$?
if [ "$code" -ne 0 ]; then printf "\n0 green, 1 red\n"; exit "$code"; fi
[ -s "$here/sortie.$number" ] || no_test
printf "\n1 green, 0 red\n"'

rank=0
while [ "$rank" -lt "$declared_count" ]; do
  name=${names[$rank]}; folder=${folders[$rank]}
  if { [ "$#" -eq 0 ] || case $asked in *" $name "*) true ;; *) false ;; esac; } && case $unproven in *" $name "*) false ;; *) true ;; esac; then
    printf '%s' "$relay" > "$RUN/relay.$NB"
    printf '%s' "$folder" > "$RUN/folder.$NB"
    printf '%s' "${commands[$rank]}" > "$RUN/command.$NB"
    # The recorder gives the times of the test files, for the record, and the reasons of the skips, unless the output is not kept.
    if { [ -n "$records" ] || [ "${keeps[$rank]}" = 1 ]; } && [ -r "$tools/file_times.py" ]; then
      printf '%s' "$tools/file_times.py" > "$RUN/recorder.$NB"
      if [ -n "${heads[$rank]}" ]; then
        printf '%s' "${heads[$rank]}" > "$RUN/head.$NB"
        printf '%s' "${tails[$rank]}" > "$RUN/tail.$NB"
      fi
    fi
    SU_NOM+=("$name"); SU_GENRE+=(shell); SU_INTERP+=(/bin/bash); SU_FIRST+=("${firsts[$rank]}"); SU_SERIE+=("${serials[$rank]}"); SU_DELAI+=("${limits[$rank]:-$DELAI}"); SU_KEEP_OUTPUT+=("${keeps[$rank]}")
    # The engine names the path of an absent suite: the declared folder then, the relay otherwise.
    if [ -d "./$folder" ]; then SU_CHEMIN+=("$RUN/relay.$NB"); SU_ABSENT+=(0); else SU_CHEMIN+=("$folder"); SU_ABSENT+=(1); fi
    NB=$((NB + 1))
  fi
  rank=$((rank + 1))
done

# The usual duration of each suite, for the lines of the running suite: 5 s at most, "unknown" on any failure.
if [ -n "$records" ]; then
  ENGINE_MEASURED=1
  while read -r name median _; do
    i=0
    while [ "$i" -lt "$NB" ]; do
      [ "${SU_NOM[$i]}" != "$name" ] || SU_USUAL[$i]=$median
      i=$((i + 1))
    done
  done <<< "$(python3 -I -B "$tools/test_runs.py" usual --records="$records" --project="$project" 2>/dev/null)"
fi

prepare_overlap
order_starts
if [ "$ENGINE_RECORDING" = 1 ]; then
  record_pass_open ${waited:+--waited="$waited"}
  if [ "${#unproven_names[@]}" -gt 0 ]; then
    for name in "${unproven_names[@]}"; do
      record_call --suite="$name" --result=not-proven || ENGINE_ROWS_LOST=$((ENGINE_ROWS_LOST + 1))
    done
  fi
fi
if [ -n "$start_commit" ]; then
  python3 -I -B -c "$commit_reader" "$start_commit" "$RUN/changed" $$ 9>&- &
  watcher=$!
fi
boucle_des_suites
stop_watcher
# Once more after the last suite (no launcher to wait for: one reading).
if [ -n "$start_commit" ]; then
  python3 -I -B -c "$commit_reader" "$start_commit" "$RUN/changed" 0
  case $? in
    0) ;;
    3) : > "$RUN/changed" ;;
    *) echo "run_suites: the commit cannot be read at the end of the run"; : > "$RUN/changed" ;;
  esac
fi

# Every asked suite must have been shown: otherwise the result is incomplete, never green.
not_proven=${#unproven_names[@]}
if [ "$suites" -ne "$NB" ]; then verdict=INCOMPLET; code=2
elif [ "$echecs" -gt 0 ]; then verdict=ROUGE; code=1
elif [ "$not_proven" -gt 0 ] || [ -e "$RUN/changed" ]; then verdict=INCOMPLET; code=2
else verdict=VERT; code=0
fi
[ "$not_proven" -eq 0 ] || echo "run_suites: not proven: $unproven_text"
# The skipped tests each suite reports itself, read as the record reads them.
skips='
import ast
import collections
import re
import sys
sys.path.insert(0, sys.argv[1])
import test_runs

found, reasons = [], []

def one_line(reason):
    return "".join(filter(str.isprintable, " ".join(reason.split())))

def noted(path):   # by the recorder
    try:
        with open(path, encoding="utf-8", errors="replace", newline="\n") as handle:
            fields = [line.rstrip("\n").split("\t") for line in handle]
    except OSError:
        return []
    return [one_line(found[1]) for found in fields if len(found) == 2 and found[0] == "skipped"]

# A verbose run says each reason itself, as Python writes a text.
VERBOSE_SKIP = re.compile(r"(?m)(?:\.\.\. |^)skipped (\x27.*\x27|\x22.*\x22)$")

def shown(text):
    for written in VERBOSE_SKIP.findall(text):
        try:
            yield one_line(str(ast.literal_eval(written)))
        except (ValueError, SyntaxError):
            pass

for name, path, measured in zip(sys.argv[2::3], sys.argv[3::3], sys.argv[4::3]):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            output = handle.read()
    except OSError:
        continue
    skipped = test_runs.read_output(output)[3]
    if not skipped:
        continue
    found.append((name, skipped))
    # No path: the output of the suite is not kept, so no reason is read.
    if measured:
        said = collections.Counter(noted(measured) or shown(output))
        reasons += [f"run_suites: skipped in {name}: {number} x {reason}\n" for reason, number in said.items()]
if found:
    total = sum(number for _, number in found)
    print(f"run_suites: {total} tests skipped: " + ", ".join(f"{name} {number}" for name, number in found), flush=True)
sys.stdout.buffer.write("".join(reasons).encode("utf-8", "replace"))
'
outputs=(); i=0
while [ "$i" -lt "$NB" ]; do
  measured="$RUN/measured.$i"; [ "${SU_KEEP_OUTPUT[$i]}" != 0 ] || measured=""
  outputs+=("${SU_NOM[$i]}" "$RUN/sortie.$i" "$measured"); i=$((i + 1))
done
[ "$NB" -eq 0 ] || [ ! -r "$tools/test_runs.py" ] || python3 -I -B -c "$skips" "$tools" "${outputs[@]}"
if [ "$ENGINE_RECORDING" = 1 ]; then
  case $code in 0) record_pass_close green ;; 1) record_pass_close red ;; *) record_pass_close incomplete ;; esac
  [ "$ENGINE_ROWS_LOST" -eq 0 ] || echo "run_suites: $ENGINE_ROWS_LOST rows not recorded"
fi
not_proven_count=""
[ "$not_proven" -eq 0 ] || not_proven_count=", $not_proven not proven"
echo "run_suites: $((NB + not_proven)) asked of $declared_count declared, $suites shown, $echecs red$not_proven_count: $verdict"
exit "$code"
