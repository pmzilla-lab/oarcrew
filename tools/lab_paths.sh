# Shared resolution of the folders of a lab for shell scripts. Twin of tools/lab_paths.py: same settings file, same names, same
# order, same failures. To be SOURCED, under bash as under zsh:
#
#     . "$(dirname "$0")/lab_paths.sh"      (or the path of the file)
#     lab_paths_init || exit $?             sets LAB_CODE_ROOT, LAB_CONTENT_ROOT, LAB_FOLDER, LAB_RUN_TREE, LAB_DATA_FOLDER,
#                                           LAB_BACKUPS_FOLDER, LAB_CONTEXT_FOLDER, LAB_WORKTREES_FOLDER, LAB_PINNED_TREE
#     lab_paths_worktrees_folder <content root>    worktrees folder of a given root, without Git
#     list=$(lab_paths_local_file price_list)      path of a declared local file (never opened here); after lab_paths_init
#
# Run directly, it writes eight folders, one line `name=path` each:
#
#     bash tools/lab_paths.sh
#
# Rules and form of hooks/lab_paths.tsv: see tools/lab_paths.py. Failure: a message in English on the error output (never a path),
# return 78. Exit codes: 0 folders set; 78 settings file missing or wrong, content folder not found, its variable on a missing
# folder, or the value of a variable refused (see tools/lab_paths.py). This file changes neither the options of the calling shell nor its current folder.

# Which shell reads this file is asked to the shell itself: ZSH_VERSION or BASH_VERSION may come from the environment. Only zsh
# accepts this expansion.
if (eval ': "${(%):-%x}"') >/dev/null 2>&1; then _lp_zsh=1; else _lp_zsh=0; fi

# Path of this file, links followed (bash: BASH_SOURCE; zsh: %x).
if [ "$_lp_zsh" = 1 ]; then
  _lp_file=$(eval 'printf %s "${(%):-%x}"')
else
  _lp_file=${BASH_SOURCE[0]}
fi
while [ -L "$_lp_file" ]; do
  _lp_target=$(readlink "$_lp_file")
  case "$_lp_target" in /*) _lp_file=$_lp_target ;; *) _lp_file="$(dirname "$_lp_file")/$_lp_target" ;; esac
done
# Empty when the folder of this file is not found: every call then refuses. CDPATH would send cd elsewhere.
_lp_tools=""
if [ -n "$_lp_file" ]; then _lp_tools=$(CDPATH='' cd -P "$(dirname "$_lp_file")" >/dev/null 2>&1 && pwd -P) || _lp_tools=""; fi
unset _lp_file _lp_target
_lp_tab=$(printf '\t')

# Checks the whole settings file, then prints its entries; a refusal prints the number of the line (0: a folder is missing).
_lp_rules='
# A name of "written" is set by this module itself: a project cannot declare it.
function variable(v) { return v ~ /^[A-Z_][A-Z0-9_]*$/ && !(v in written) }
# No empty element (hence no absolute path), no "." nor "..": both languages then write the same text.
function inside(p) { return p !~ /(^|\/)(\.\.?)?(\/|$)/ }
function refuse() { wrong = NR; exit 1 }
BEGIN { FS = "\t"; total = split("content data backups run context worktrees pinned", names, " "); for (i in names) known[names[i]] = 1
  split("CODE_ROOT CONTENT_ROOT FOLDER RUN_TREE DATA_FOLDER BACKUPS_FOLDER CONTEXT_FOLDER WORKTREES_FOLDER PINNED_TREE", list, " ")
  for (i in list) written["LAB_" list[i]] = 1 }
/[^\t -~]/ { refuse() }
$0 == "" || /^#/ { next }
NF != 4 || $1 == "" || $2 == "" || $3 == "" || $4 == "" { refuse() }
($1, $2) in seen { refuse() }
$1 == "folder" {
  if (!($2 in known) || !variable($3) || ($2 == "content" ? $4 != "-" : ($4 == "-" || !inside($4)))) refuse()
  seen[$1, $2] = 1; folders++; entries = entries $0 "\n"; next
}
$1 == "file" {
  if ($2 == "-" || $3 == "-" || !inside($3)) refuse()
  if ($4 != "-") { count = split($4, list, ","); for (i = 1; i <= count; i++) if (!variable(list[i])) refuse() }
  seen[$1, $2] = 1; entries = entries $0 "\n"; next
}
{ refuse() }
END {
  if (wrong) { print wrong; exit 1 }
  if (folders != total) { print 0; exit 1 }
  printf "%s", entries
}
'

_lp_unreadable() { printf 'lab paths: lab_paths.tsv unreadable, line %s\n' "$1" >&2; return 78; }

# Reads hooks/lab_paths.tsv under the folder of this file into _lp_entries; 78 with its line when it is missing or refused.
_lp_load() {
  local _lp_settings _lp_text
  [ -n "$_lp_tools" ] || { _lp_unreadable 0; return 78; }
  _lp_settings="$_lp_tools/hooks/lab_paths.tsv"
  if [ ! -e "$_lp_settings" ]; then
    if [ -d "$_lp_tools/hooks" ] && [ ! -x "$_lp_tools/hooks" ]; then _lp_unreadable 0; return 78; fi
    echo "lab paths: lab_paths.tsv missing" >&2
    return 78
  fi
  # A null byte, which the shell would lose, becomes a refused character; the final "x" keeps the last line feeds.
  if [ ! -f "$_lp_settings" ] || ! _lp_text=$(LC_ALL=C tr '\000' '\001' 2>/dev/null <"$_lp_settings" && printf x); then
    _lp_unreadable 0
    return 78
  fi
  if ! _lp_entries=$(printf %s "${_lp_text%x}" | LC_ALL=C awk "$_lp_rules"); then
    _lp_unreadable "${_lp_entries:-0}"
    return 78
  fi
}

# Sets _lp_third and _lp_fourth from the entry of kind $1 and name $2; 1 when it is not declared, 78 when the search fails.
_lp_entry() {
  local _lp_found
  _lp_found=$(printf '%s\n' "$_lp_entries" | _lp_kind=$1 _lp_name=$2 LC_ALL=C awk -F '\t' \
    '$1 == ENVIRON["_lp_kind"] && $2 "" == ENVIRON["_lp_name"] "" { print $3 "\t" $4 }') || { _lp_unreadable 0; return 78; }
  [ -n "$_lp_found" ] || return 1
  _lp_third=${_lp_found%%"$_lp_tab"*}
  _lp_fourth=${_lp_found#*"$_lp_tab"}
}

_lp_tilde() { case "$1" in "~") printf %s "$HOME" ;; "~/"*) printf %s "$HOME/${1#\~/}" ;; *) printf %s "$1" ;; esac; }

# Refusal of the value of the variable $1: the value must be absolute, "~" or "~/...".
_lp_not_absolute() { printf 'lab paths: %s expects an absolute path, "~" or "~/..."\n' "$1" >&2; return 78; }
_lp_absolute() { case "$2" in "~"|"~/"*|/*) return 0 ;; *) _lp_not_absolute "$1" ;; esac; }

# Folder $1: its variable when not empty (exported or not), else its default under $2. The name of the variable was checked by
# _lp_rules before it reaches eval.
_lp_folder() {
  local _lp_value
  _lp_entry folder "$1" || return 78
  eval "_lp_value=\${$_lp_third:-}"
  if [ -n "$_lp_value" ]; then
    _lp_absolute "$_lp_third" "$_lp_value" || return 78
    _lp_tilde "$_lp_value"
  else
    printf %s "$2/$_lp_fourth"
  fi
}

# Common Git folder of the given folder, within 5 seconds; writes only when the output is one absolute line.
_lp_git_common() {
  local _lp_tmp _lp_pid _lp_guard _lp_line _lp_rc
  _lp_tmp=$(mktemp "${TMPDIR:-/tmp}/lab_paths.XXXXXX") || return 1
  # The background task writes the exit code of git itself (line "rc=N" at the end): the code given by wait is wrong under zsh when
  # the task was already reaped. A task killed by the time limit leaves no rc line, hence a failure.
  { { env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE -u GIT_COMMON_DIR git -C "$1" rev-parse --path-format=absolute --git-common-dir 2>/dev/null </dev/null; printf 'rc=%s\n' "$?"; } >"$_lp_tmp" & } 2>/dev/null
  _lp_pid=$!
  { ( sleep 5; pkill -P "$_lp_pid"; kill "$_lp_pid" ) >/dev/null 2>&1 & } 2>/dev/null
  _lp_guard=$!
  { wait "$_lp_pid"; } 2>/dev/null
  { kill "$_lp_guard"; } >/dev/null 2>&1
  _lp_line=$(cat "$_lp_tmp"); rm -f "$_lp_tmp"
  case "$_lp_line" in *rc=*) ;; *) return 1 ;; esac
  _lp_rc=${_lp_line##*rc=}
  _lp_line=${_lp_line%rc=*}
  _lp_line=${_lp_line%$'\n'}
  [ "$_lp_rc" = 0 ] || return 1
  case "$_lp_line" in
    *$'\n'*|"") return 1 ;;
    /*) printf %s "$_lp_line" ;;
    *) return 1 ;;
  esac
}

# Worktrees folder of a given content root, under the lab folder (parent of the root). Runs no Git, creates and opens nothing.
lab_paths_worktrees_folder() {
  _lp_load || return $?
  _lp_folder worktrees "$(dirname "$1")"
}

lab_paths_init() {
  local _lp_wanted _lp_common _lp_parent _lp_variable
  _lp_load || return $?
  LAB_CODE_ROOT=$(dirname "$_lp_tools")
  _lp_entry folder content || return 78
  _lp_variable=$_lp_third
  eval "_lp_wanted=\${$_lp_variable:-}"
  if [ -n "$_lp_wanted" ]; then
    # The content folder alone may be relative: it is resolved below. "~account" is refused.
    case "$_lp_wanted" in "~"|"~/"*) ;; "~"*) _lp_not_absolute "$_lp_variable"; return 78 ;; esac
    _lp_wanted=$(_lp_tilde "$_lp_wanted")
    if [ ! -d "$_lp_wanted" ]; then
      echo "lab paths: $_lp_variable names a missing folder" >&2
      return 78
    fi
    LAB_CONTENT_ROOT=$(CDPATH='' cd -P "$_lp_wanted" >/dev/null 2>&1 && pwd -P) || {
      echo "lab paths: $_lp_variable names a missing folder" >&2
      return 78
    }
  else
    _lp_common=$(_lp_git_common "$LAB_CODE_ROOT") && _lp_parent=$(dirname "$_lp_common") && [ -d "$_lp_parent" ] || {
      echo "lab paths: content folder not found; set $_lp_variable or run from a Git clone of the repository" >&2
      return 78
    }
    LAB_CONTENT_ROOT=$_lp_parent
  fi
  LAB_FOLDER=$(dirname "$LAB_CONTENT_ROOT")
  LAB_RUN_TREE=$(_lp_folder run "$LAB_FOLDER") || return 78
  LAB_DATA_FOLDER=$(_lp_folder data "$HOME") || return 78
  LAB_BACKUPS_FOLDER=$(_lp_folder backups "$LAB_DATA_FOLDER") || return 78
  LAB_CONTEXT_FOLDER=$(_lp_folder context "$LAB_FOLDER") || return 78
  LAB_WORKTREES_FOLDER=$(_lp_folder worktrees "$LAB_FOLDER") || return 78
  # Pinned copy: never printed nor created here.
  LAB_PINNED_TREE=$(_lp_folder pinned "$LAB_FOLDER") || return 78
  export LAB_CODE_ROOT LAB_CONTENT_ROOT LAB_FOLDER LAB_RUN_TREE LAB_DATA_FOLDER LAB_BACKUPS_FOLDER LAB_CONTEXT_FOLDER LAB_WORKTREES_FOLDER LAB_PINNED_TREE
}

# Absolute path of a declared local file; return 2 for a name that is not declared. After lab_paths_init. The file is never opened.
# Only exported variables are read.
lab_paths_local_file() {
  local _lp_list _lp_variable _lp_value
  _lp_load || return $?
  _lp_entry file "$1" || { [ $? = 1 ] && return 2; return 78; }
  _lp_list=$_lp_fourth
  [ "$_lp_list" != "-" ] || _lp_list=""
  while [ -n "$_lp_list" ]; do
    _lp_variable=${_lp_list%%,*}
    case "$_lp_list" in *,*) _lp_list=${_lp_list#*,} ;; *) _lp_list="" ;; esac
    _lp_value=$(printenv "$_lp_variable") || :   # unset: no error for a caller under set -e
    if [ -n "$_lp_value" ]; then
      _lp_absolute "$_lp_variable" "$_lp_value" || return 78
      _lp_tilde "$_lp_value"; echo; return 0
    fi
  done
  printf '%s\n' "$LAB_CONTENT_ROOT/$_lp_third"
}

# Writes eight folders, one line `name=path` each (same output as `python3 tools/lab_paths.py`).
lab_paths_print() {
  lab_paths_init || return $?
  printf 'code_root=%s\ncontent_root=%s\nlab_folder=%s\nrun_tree=%s\ndata_folder=%s\nbackups_folder=%s\ncontext_folder=%s\nworktrees_folder=%s\n' \
    "$LAB_CODE_ROOT" "$LAB_CONTENT_ROOT" "$LAB_FOLDER" "$LAB_RUN_TREE" "$LAB_DATA_FOLDER" "$LAB_BACKUPS_FOLDER" "$LAB_CONTEXT_FOLDER" "$LAB_WORKTREES_FOLDER"
}

# Run directly (not sourced): writes the folders.
_lp_direct=0
if [ "$_lp_zsh" = 1 ]; then
  case "${ZSH_EVAL_CONTEXT:-}" in *:file*|file*) ;; *) _lp_direct=1 ;; esac
elif [ "${BASH_SOURCE[0]}" = "$0" ]; then
  _lp_direct=1
fi
if [ "$_lp_direct" = 1 ]; then lab_paths_print; exit $?; fi
unset _lp_direct _lp_zsh
