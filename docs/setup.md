# Oarcrew

Work tools for a project. The project that uses them names a fixed version of this repository by its commit, extracted into one folder per version; going back means reverting, in that project, the commit that changed version.

- The number is in the file `VERSION`; the commit that writes it is the version. Note that commit in your project, in `workshop.version` at the root: five tools then say whether they are indeed of that version ([The version that ran](#the-version-that-ran)). No tool reads the number.
- To change version, install the new one ([Install a version](#install-a-version)), change the path `<version>` (its folder), and make again in your project the copies you had made of it:
  - the tools copied into `tools/`, with the modules copied beside them: `lab_paths`, session relay, pilot, component watch (with its lock), night tools, end of a push (`after_push.py`, its reader and `etapes/corps-poussee.zsh`), simulation of a gesture and assembly of the settings (with their reader and the two templates of `tools/etapes/`); make them writable after the copy, and update their lines of `tests/laid_copies/laid_files.tsv` if you keep that list;
  - the blocks copied from the templates into your own scripts, if they have changed;
  - the sheets: render them again with `install_sheets.py` ([The sheet settings](#the-sheet-settings)).

  The settings files you wrote remain yours: do not overwrite them.

## Install a version

You need Git and Python 3 (tried with Python 3.15 and 3.14; 3.15 is the version written in `.python-version`). Clone the Oarcrew repository, then, from that clone, note the commit to install and install it:

    git clone https://github.com/pmzilla-lab/oarcrew oarcrew
    cd oarcrew
    git log -1 --format=%H -- VERSION
    python3 -I tools/install_version.py <40-character commit> --into "$HOME/oarcrew-versions"

`git log -1 --format=%H -- VERSION` shows the 40-character commit of the most recent version of the clone. The installed version is the folder `<versions folder>/<commit>`, here `$HOME/oarcrew-versions/<commit>`: it is this folder that the rest of this page calls `<version>`. Its files are read-only.

An installed version has no `.git`: to install another one with the tool of an installed version, name the repository (your clone, up to date) with `--from`. The tool applies the Git settings of that repository, filters included: name a repository of your own.

    python3 -I <version>/tools/install_version.py <40-character commit> --into "$HOME/oarcrew-versions" --from <clone>

Without `--from`, the repository is the one that holds the tool; launched from an installed version, it refuses with code 3. The first version that has `--from` is still installed from a clone.

## The version that ran

Put in `workshop.version`, at the root of your project, the 40-character commit of the version. `spec_drift.py check`, `install_sheets.py --check`, `settings_assemble.py --check` or `--write`, `simulation_geste.py` and `run_suites.sh` then write a first line:

- "<tool> : version <commit>" when it is proven;
- "<tool> : version NON PROUVÉE (…)" in all other cases.

The exit code does not change: it is up to whoever launches the tool to require the first form. Without `workshop.version`, no line: nothing is proven.

| Tool | Proven when |
|---|---|
| `spec_drift.py`, `install_sheets.py`, `run_suites.sh`, launched from the installed version | the folder of the tool bears the commit of `workshop.version`, and the tool is still read-only |
| `settings_assemble.py`, `simulation_geste.py`, copied into your project | `tests/laid_copies/laid_files.tsv` contains the copy, exactly once: `path`, commit of `workshop.version` and Git identifier of the content (`git hash-object <file>`), separated by tabs |
| `settings_assemble.py --root <project>` | the version is the one that `<project>` names, with one of the two proofs above: launched from the installed version, or a copy of that project noted in its list |

Without `--root`, `settings_assemble.py` handles the project that holds it and admits only the noted copy.

## Run your project's tests

`run_suites.sh` runs the tests of your project and says whether they are green. A **suite** is a name, a folder and a command. You need a Mac or a Unix with `/bin/bash` and Python 3 (to read the settings), even if your project is written in another language.

**The launcher believes the exit code of your command: it is up to your project's script to count the tests.** A command that exits with 0 having tested nothing, but printing text, is wrongly green. Hence the two model scripts below, strict by default. Node counts as passed a test file that contains no test: the model cannot see it. The [JavaScript example script](#complete-example-in-another-language-javascript) refuses it.

### 1. Declare your suites

Create `workshop.json` at the root of the project. This example has a Python suite and a shell suite:

```json
{"launcher": {"timeout": 600, "suites": [
  {"name": "unit", "folder": "tests/unit", "command": "sh ci/count_unittest.sh python3 -m unittest discover -s tests/unit"},
  {"name": "shell", "folder": "tests/shell", "command": "sh ci/count_sh.sh sh tests/shell/test_exemple.sh"}
]}}
```

- `name`: unaccented letters, digits, `_`, `-` (not first); unique.
- `folder`: the folder of the tests, relative to the root, without `..`.
- `command`: a single line, run by `/bin/sh -c` from the root of the project (not from `folder`), without a keyboard.
- `timeout`: maximum duration of each suite, in seconds; mandatory.

These three fields, and only these: any other field is refused.

### 2. Copy the script that counts

Save each script in your project, under the path written in its first line (`ci/count_unittest.sh`, `ci/count_sh.sh`), relative to the root. Both are called `sh <script> <test command>`. They return a code other than 0 if the command fails, if the count cannot be found, or if there are more skipped tests than expected. A command may print several summaries (several chained runs): **each one** must have at least one passed test and no failure, and the skipped tests of all the summaries add up. The expected number is `EXPECTED_SKIPS` (0 by default); to accept two, write the command `EXPECTED_SKIPS=2 sh ci/...`.

For `unittest` tests (Python):

```sh
# unittest model: ci/count_unittest.sh
PYTHONUNBUFFERED=1
export PYTHONUNBUFFERED
output=$("$@" 2>&1)
code=$?
printf '%s\n' "$output"
[ "$code" -eq 0 ] || exit "$code"
result=$(printf '%s\n' "$output" | LC_ALL=C awk -v allowed="${EXPECTED_SKIPS:-0}" '
function number(key, text) {
  if (!match($0, "[( ]" key "=[0-9]+")) return 0
  text = substr($0, RSTART, RLENGTH); sub(/.*=/, "", text); return text + 0
}
/^Ran [0-9]+ tests? in / { if (open) lost = 1; ran = $2 + 0; open = 1; next }
open && /^(OK|FAILED|NO TESTS RAN)( \(.*\))?$/ {
  open = 0; summaries++
  if ($1 != "OK") failed = 1
  skipped = number("skipped"); total += skipped
  if (ran - skipped - number("expected failures") <= 0) empty = 1
}
END {
  if (open || lost || !summaries) print "count: unittest summary not found"
  else if (failed) print "count: a summary in failure"
  else if (empty) print "count: a summary without any passed test"
  else if (total > allowed + 0) print "count: " total " test(s) skipped, " allowed + 0 " expected"
}') || exit 1
[ -z "$result" ] || { echo "$result"; exit 1; }
```

A whole class skipped by `setUpClass` counts as one skip, but not in "Ran": the model then removes one passed test too many and may wrongly refuse a nearly empty suite.

For any other language: your test script ends by printing a line `N passed, M failed, K skipped`, and this model reads it:

```sh
# sh model: ci/count_sh.sh
output=$("$@" 2>&1)
code=$?
printf '%s\n' "$output"
[ "$code" -eq 0 ] || exit "$code"
result=$(printf '%s\n' "$output" | LC_ALL=C awk -v allowed="${EXPECTED_SKIPS:-0}" '
/^[0-9]+ passed, [0-9]+ failed, [0-9]+ skipped$/ {
  summaries++; total += $5
  if ($1 + 0 == 0) empty = 1
  if ($3 + 0 > 0) failed = 1
}
END {
  if (!summaries) print "count: no line \"N passed, M failed, K skipped\""
  else if (failed) print "count: a summary with failed tests"
  else if (empty) print "count: a summary without any passed test"
  else if (total > allowed + 0) print "count: " total " test(s) skipped, " allowed + 0 " expected"
}') || exit 1
[ -z "$result" ] || { echo "$result"; exit 1; }
```

The line must be exactly of this form, with nothing before or after: another form is not read.

To try the example as it is, add these two test files:

- `tests/unit/test_exemple.py`:

  ```python
  import unittest

  class Example(unittest.TestCase):
      def test_sum(self):
          self.assertEqual(1 + 1, 2)
  ```

- `tests/shell/test_exemple.sh`:

  ```
  [ $((1 + 1)) -eq 2 ] || { echo "0 passed, 1 failed, 0 skipped"; exit 1; }
  echo "1 passed, 0 failed, 0 skipped"
  ```

#### Complete example in another language: JavaScript

This example uses the test runner built into Node.js (`node --test`, tried with Node 26). It reuses `ci/count_sh.sh`; a small script of your project translates Node's summary into a count line.

Add this entry to the `suites` list of `workshop.json` (after a comma):

```json
  {"name": "web", "folder": "web", "command": "cd web && sh ../ci/count_sh.sh sh run_tests.sh"}
```

The script `web/run_tests.sh`:

```bash
report=$(node --test --test-reporter=tap 2>&1)
code=$?
printf '%s\n' "$report"
# Node names a test after the path of a file that holds none.
empty=$(printf '%s\n' "$report" | sed -n 's/^ok [0-9][0-9]* - //p' | while IFS= read -r name; do [ -f "$name" ] && printf '%s ' "$name"; done)
[ -z "$empty" ] || { echo "test file(s) without any test: $empty"; exit 1; }
count() { printf '%s\n' "$report" | sed -n "s/^# $1 \([0-9][0-9]*\)$/\1/p" | tail -n 1; }
echo "$(count pass) passed, $(( $(count fail) + $(count cancelled) )) failed, $(( $(count skipped) + $(count todo) )) skipped"
exit "$code"
```

And a test, `web/sum.test.js`:

```javascript
const test = require("node:test");
const assert = require("node:assert");

test("sum", () => assert.strictEqual(1 + 1, 2));
```

For another tool, keep the same principle: your script writes the line `N passed, M failed, K skipped` from the tool's report, then returns the tool's code. Without a script that counts, the launcher knows only what the exit code says, and some tools exit with 0 when all tests are skipped. Also avoid a pipe in the command: `tool | tee log` returns the code of `tee`, and a test failure turns green.

### 3. Run

From the root of your project, where `<version>` is the folder of the installed version (see "Install a version" above):

    /bin/bash <version>/tools/run_suites.sh

Without a name, all the suites start, in series, in the declared order. To run only some: `/bin/bash <version>/tools/run_suites.sh unit`. There is no option.

### 4. Read the result

In a project that has `workshop.version`, the first line says the version of the launcher ([The version that ran](#the-version-that-ran)). Then one line per suite, with its output (the last 30 lines only if it is red), then a summary line. The cut output is kept nowhere: to see everything, run the command of the suite again by hand.

    run_suites: 2 asked of 2 declared, 2 shown, 0 red: VERT

| Exit code | Meaning |
|---|---|
| 0 | all the suites asked for are shown and green |
| 1 | all shown, at least one red |
| 2 | nothing run, or incomplete result: setting absent or refused, unknown or repeated name, engine not found, suite not shown |

The line of a suite says "(shell)" and "1 tests" whatever the language: the launcher counts the command, not its tests. The real number is in the output of the suite. The line "1 green, 0 red" (or "0 green, 1 red", "0 green, 0 red") at the end of that output is added by the launcher: it counts the command, not your tests.

A suite is red if its folder is missing or contains no file, if the command cannot be found or fails, if it exceeds `timeout`, or if it exits with 0 without printing anything.

The launcher removes no environment variable: if your tests touch a database, check before running that it is a test database.

## Saying where your project's folders are

From the root of your project, copy the two modules into its `tools/` folder, and make the copies writable: the installed version is read-only, and without this the copy of the next version fails ("Permission denied"). To do again at each change of version.

    mkdir -p tools/hooks
    cp <version>/tools/lab_paths.py <version>/tools/lab_paths.sh tools/
    chmod u+w tools/lab_paths.py tools/lab_paths.sh

Then write `tools/hooks/lab_paths.tsv`: one entry per line, fields separated by **one tab**, ASCII characters only, empty lines and lines beginning with `#` ignored, `-` for "nothing". Complete example: `tests/example_project/lab_paths.tsv`.

| Line | Fields | Rule |
|---|---|---|
| `folder` | name, variable, default | the seven names `content`, `data`, `backups`, `run`, `context`, `worktrees`, `pinned`, once each; default `-` for `content` only |
| `file` | name, location, variables | location under the content folder; variables in order of priority, separated by a comma, or `-` |

Also refused: a variable name that is not made of unaccented capital letters, digits and `_` (no digit first); the names that the shell module sets itself (`LAB_CONTENT_ROOT`, `LAB_FOLDER` and the others, listed at the head of the module); an absolute location or default, or one that contains a `..`, `.` or empty element (`a//b`, `a/`).

The variable prevails when it is not empty. Its value is an absolute path, `~` or `~/...`; otherwise, stop with code 78. Only the variable of `content` can also be relative to the current folder. `~account` is always refused. Without it, `content` is the main Git repository of the project, `data` starts from the home folder, `backups` starts from `data`, the others start from the parent of `content`. Settings file absent or refused: the modules stop with code 78 with the line at fault.

    python3 tools/lab_paths.py

This command writes eight lines `name=path`. To use these paths:

- in shell (bash or zsh): `. tools/lab_paths.sh`, then `lab_paths_init || exit $?` (sets `LAB_CONTENT_ROOT`, `LAB_DATA_FOLDER` and the other variables listed at the head of the module);
- in Python, with `tools/` in the import path: `lab_paths.resolve_or_exit()` returns a dictionary (`content_root`, `data_folder`, ...);
- for a declared file: in shell, after `lab_paths_init`, `lab_paths_local_file <name>`; in Python, `lab_paths.local_file_or_exit("<name>")`.

The `.workshop/` folder at the root of your project receives the reports of `/audit` (`.workshop/audit/`). It is local: add the line `.workshop/` to your `.gitignore`.

## The session relay

Create the folder first if your project has none:

    mkdir -p tools/hooks

Copy `relais_session.py` and `lab_paths.py` into `tools/`, write `tools/hooks/lab_paths.tsv` (above), then `tools/hooks/session_relay.json`, a file that is neither executable nor run as a hook:

    {"folder": "drafts/relays", "time_zone": "Asia/Tokyo"}

`folder` is a folder under the lab folder, outside the content folder: names of unaccented letters, digits, `_`, `-` and `.` (never first), separated by `/`. `time_zone`: letters, digits, `_`, `-`, `+`, `/`. File absent or wrong: `ecrire` and `reprendre` stop with code 78 (nothing with `--hook`).

The notes file holds four sections. Their headings are still in French; write each one exactly like this, on its own line (without them: "relay refused: missing section", code 2):

    ## Travail en cours
    ## File
    ## Questions en attente
    ## Prochaine étape

They mean: work in progress, queue, pending questions, next step.

    python3 -I tools/relais_session.py ecrire --notes <file>
    python3 -I tools/relais_session.py reprendre

### The automatic reminder and resume

Declare three hooks in the Claude Code settings of your project (`.claude/settings.json`; if you assemble that file, see "Assembling the Claude Code settings", in `.claude/settings.base.json`):

```json
{"hooks": {
  "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "python3 -I \"$CLAUDE_PROJECT_DIR/tools/relais_session.py\" rappel --hook"}]}],
  "PostToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "python3 -I \"$CLAUDE_PROJECT_DIR/tools/relais_session.py\" rappel --hook"}]}],
  "SessionStart": [{"hooks": [{"type": "command", "command": "python3 -I \"$CLAUDE_PROJECT_DIR/tools/relais_session.py\" reprendre --hook"}]}]
}}
```

The reminder needs the percentage of context filled, which the hook does not compute. Your status line (`statusLine` of Claude Code) must write it, as an integer from 0 to 100 and nothing else, into `<data folder>/sessions/contexte-<session identifier>`. **Oarcrew does not provide this status line**: without this file, no reminder, and no message says so. `<data folder>` is the `data_folder=` line of `python3 tools/lab_paths.py`. The session identifier is the `session_id` of Claude Code (letters, digits, `_`, `-`, 128 at most).

The threshold is 80%. To change it, write an integer from 1 to 99 into `<data folder>/sessions/seuil`. At the threshold or above, the reminder is given at each message, and only once per session after a tool call. It is not given to sub-agents. `reprendre --hook` gives the path of the last unread relay without marking it read. A session that opens on a relay checks first that its working folder is on the version the relay announces; `relais_session.py` does not check it. The files of `sessions/` older than seven days, except `seuil`, are removed by `ecrire` and by `reprendre` without `--hook`.

## The pilot

Create the folder first if your project has none:

    mkdir -p tools/hooks

Copy `pilot.py`, `pilot_messages.py`, `messages.py` and `lab_paths.py` into `tools/`, with `hooks/lab_paths.tsv`, and write `tools/pilot_project.py` (model: `tests/pilot/invented_pilot_project.py`):

| Name | Role |
|---|---|
| `NOTES_FOLDER` | folder of the notes, in the common Git folder |
| `SNAPSHOT_FILE` | snapshot of the work queue, in the data folder |
| `PENDING_FILE` | list of pending gestures, under the lab folder |
| `read_lock(common, now)` | `None` (no lock), or a dictionary with `branch`, `start`, `stale` (`True` or `False`) |
| `clock_text(start)` | non-empty text; on failure, the tool writes "unknown time" and keeps its judgement |
| `freeze_scope(common, now)` | dictionary with `branch`, `start`, `token`, `worktrees` (list), `stale`, `held` (`True` or `False`, never both `True`) |
| `freezes(common, worktree, token, protected, now, scope)` | `None` (not frozen), or the `scope` received |
| `note_has_name(text)` | `True` or `False`; raises an error when it cannot judge |

Module absent, unreadable or incomplete: code 78. A stop of the module or an answer outside this contract: code 1, never "free".

    python3 -I tools/pilot.py freeze --check

## The component watch

Copy `composants.py` and its lock into `tools/`, and write `tools/components_project.py` (model: `tests/composants/invented_components_project.py`):

| Names | Type |
|---|---|
| `INVENTORY`, `GUIDE`, `NODE_VERSION_FILE`, `NODE_COMPONENT`, `NODE_LABEL`, `NPM_ROOT`, `SKILLS_FOLDER`, `EXTERNAL_MODULE`, `TEST_LAUNCHER`, `CI_IMAGE_FILE`, `INSTALL_SCRIPT`, `INSTALL_PREREQUISITES`, `VARIABLES_PREFIX`, `TODAY_VARIABLE`, `USER_AGENT` | non-empty text |
| `NPM_WORKSPACES`, `MODULE_SCRIPTS` | tuple of texts |
| `LIBRARY_MODEL`, `SORTING_MODEL` | tuple of two texts: a file and the name of its constant |
| `PRIVATE_TOOLS` | set of texts |
| `data_folder(env)` | function that returns the path of the data folder |

A place that names an absent file is ignored or reported. Without the `GUIDE` file, the procedures are not checked: `inventory` says so, and `inventory --verify` fails. Module absent or wrong: code 2.

You also need `uv` and Python 3.11 at least (declared by the tool); at the first launch, `uv` downloads PyYAML.

`INVENTORY` names a YAML file whose only key is `components`, a list. With the names of the model (`INVENTORY = "docs/components.yaml"`, `GUIDE = "docs/updating.md"`), the minimal inventory of a project that has only this tool in `tools/` is:

```yaml
components:
  - name: pyyaml
    kind: python-package
    pinned_in: lock files
    upstream: PyPI
    procedure: PyYAML
```

and `docs/updating.md` contains the heading that `procedure` names, word for word:

```markdown
## PyYAML

How to update PyYAML in this project.
```

| Field | Value |
|---|---|
| `name`, `kind`, `pinned_in`, `upstream`, `procedure` | mandatory |
| `kind` | `python-package`, `python-runtime`, `node-runtime`, `npm-package`, `npm-runtime`, `tool`, `docker-image`, `ollama-model`, `bmad-module` |
| `pinned_in` | `lock files`, `.python-version`, the value of `NODE_VERSION_FILE`, `<NPM_ROOT>/package.json`, `<NPM_ROOT>/package-lock.json`, `docker-compose.yml`, `bmod.toml`, `module.yaml`, `BMAD script header`, `library tool constant`, `sorting configuration`, `CI Dockerfile`, `not pinned` |
| `upstream` | `PyPI`, `uv Python list`, `npm registry`, `Homebrew API`, `GitHub releases`, `Docker Hub tags`, `Ollama registry`, `Node.js releases`, `local version only` |
| `channel` | mandatory with `not pinned`, refused otherwise: `Homebrew formula`, `Homebrew cask`, `official installer`, `npm registry`, `Xcode Command Line Tools`, `fnm` |
| `flags` | optional, list: `requires-reindex`, `major-watch-only` |
| `pin` | optional, only with `BMAD script header`: `==X.Y.Z` |

`--verify` compares the inventory with the files of the project and names what must be added or removed (code 1); an absent or unreadable inventory exits with code 2.

    uv run tools/composants.py inventory --verify

## A project that follows other conventions

| The project does otherwise | Effect |
|---|---|
| main branch other than `main` | ahead, behind and "merged" are missing, without a message |
| other branch names | no link to a line of work or a change |
| another form of ticket key | a note that contains one is not refused for that |
| relay without the four sections | relay refused, code 2 |
| gesture list without "En attente" | `gestes` returns 9 |

## The night tools

Copy `tools/nuit_trunk.py`, `tools/delais_livraison.py` and `tools/night_settings.py` into the `tools/` folder of your project, then write `tools/night_settings.json` beside them. For the morning measures and the night file, also copy `tools/mesures_auteur.py`, `tools/night_file.py`, their two message modules, `tools/lab_paths.py` (with `tools/hooks/lab_paths.tsv`, see "Saying where your project's folders are") and `tools/messages.py`. Launched from an installed version, which is read-only, they do not find your settings and refuse. The copies keep that mode: after each copy, make them writable (`chmod u+w tools/<file>`), otherwise the copy of the next version fails. Example:

```json
{
  "time_zone": "America/New_York",
  "place": "New York",
  "night_start": 21,
  "deadline": "05:00",
  "late_until": "05:45",
  "morning_hour": "04:00",
  "code_branches": ["feature/", "repair/"],
  "proof_phases": ["unit", "web"],
  "lane_days": {"A": 1, "B": 4},
  "push_target": 300,
  "files": {"steps": "steps", "deliveries": "steps/deliveries.tsv", "heavy_proof": "ci/heavy.tsv", "night_conf": "steps/night.conf",
            "pass_reports": "ci", "push_records": "ci/before-push", "push_journal": "ci/push.jsonl"},
  "notes": {"fr": {"proofs_note": "Preuves du projet.", "wt_lane": "Voie du projet."},
            "en": {"proofs_note": "Proofs of the project.", "wt_lane": "Lane of the project."}}
}
```

All the keys are mandatory and no other is admitted.

| Key | Value |
|---|---|
| `time_zone` | IANA name known to the machine |
| `place` | word shown with the hours, not empty, on one line, without `{` or `}` |
| `night_start` | whole hour from 12 to 23: a night is dated by the day on which it ends. It is an evening hour, even when the night begins after midnight (23, for example) |
| `deadline`, `late_until`, `morning_hour` | `HH:MM` |
| `code_branches` | non-empty list of prefixes that end with `/` |
| `proof_phases` | non-empty list of names in lowercase letters and digits |
| `lane_days` | non-empty object: name of a lane in capital letters, whole number of days, at least 1 |
| `push_target` | whole number of seconds, at least 1 |
| `files` | the seven locations of the example, relative, without `..` |
| `notes` | `fr` and `en`, each with `proofs_note` and `wt_lane`: non-empty texts, without `{` or `}` |

Both languages of `notes` are mandatory, even in a project that uses only one. The notes repeat values of `proof_phases` and `lane_days`: it is up to the project to keep them in agreement.

Refused settings (file absent, unreadable, a link, duplicate, unknown or missing key, or wrong value) give the place of the first fault, never the value, and no result that depends on it: `nuit_trunk: unreadable source (night_settings.json : deadline)`, code 4.

    python3 -I tools/nuit_trunk.py jour-de-nuit --instant 1796936400
    python3 -I tools/mesures_auteur.py bilan --jour 2026-12-10
    python3 -I tools/night_file.py --from "2026-12-10 21:00" --until "2026-12-11 06:00"

### The files read

The locations of `files` are relative: `steps`, `deliveries`, `heavy_proof` and `night_conf` start from the parent of the content folder; `pass_reports`, `push_records` and `push_journal` from the data folder.

| Key | Content |
|---|---|
| `steps` | folder of the steps: logs `train-fin-*.log`, `fusions-auto.md`, `.zsh` scripts, answers under `decisions/` |
| `deliveries` | deliveries of the agents: date, agent, branch, review, separated by tabs |
| `heavy_proof` | heavy proof of the night: a header line that names at least `fin` and `verdict`, then one line per proof (`vert`, `rouge`, `impossible` or `inchangé`) |
| `night_conf` | configuration of the night |
| `pass_reports` | folder of the reports per pass `rapport-*.txt` |
| `push_records` | folder of the records `<tree>.json` of the pass before a push |
| `push_journal` | log of the pushes, eight fields separated by tabs |

A source that cannot be found is "no data"; an unreadable source is said, with a code other than 0.

### The two companion modules of the night file

`night_file.py` looks for them in its folder. They are to be written by the project. `echappements` is required: without it, the tool stops with code 4. `backlog` is optional: without it, each lane is "not read"; present but unreadable, it also stops the tool.

| Module | What it provides |
|---|---|
| `backlog` | `voie_de_branche(ws, branche)`: the name of a lane of `lane_days`, or `None` |
| `echappements` | `lignes_matin(donnees, jour, racine, configuration, (debut, fin))`: a list of lines; exception `Illisible`, with its `source` attribute |

Examples under `tests/night_file/companions/`.

## The sheet settings

The agent sheets, commands and skills of the folders `agents/`, `commands/`, `skills/` and `docs/agents/` are templates: a mark `{{section.key}}` in them holds the place of a setting of `workshop.json`, at the root of your project. `install_sheets.py` fills them:

    python3 -I <version>/tools/install_sheets.py <project> --into <new folder>
    python3 -I <version>/tools/install_sheets.py <project> --check
    python3 -I <version>/tools/install_sheets.py <project> --unset

The `color` of a sheet, shown by Claude Code, is the colour of its step in a ticket; an agent added later takes the colour of its step:

| Step | `color` | Sheets |
|---|---|---|
| Framing | `blue` | Nestor, Nausicaa, Epeios, Telemachus |
| Spec | `cyan` | Ada |
| Tests | `yellow` | Penelope |
| Code | `green` | Eumaeus |
| Review | `orange` | Athena, Argus |
| Push | `red` | Janus |
| Delivery | `purple` | Calliope |
| Support | `pink` | Themis, Iris |

`--into` writes the filled files into a new folder, outside the project: `.claude/` and the common block. Reread them, then copy them into your project; the tool never writes in the project. `--check` renders again and compares byte by byte with the files of the project: a correction is made in the template or in the setting, never in the laid sheet. Your own sheets are neither touched nor reported.

| Code | Meaning |
|---|---|
| 0 | render written in full; with `--check`, files identical to the render; with `--unset`, the optional settings not filled, one per line, nothing written |
| 1 | `--check`: list of the files that differ or are missing |
| 2 | usage, or output folder already there or inside the project |
| 3 | read or write impossible |
| 78 | settings or templates refused: all the faults at once, nothing written |

```json
{"process": {"rules": "docs/process-rules.md"},
 "sandbox": {"signal": "/path/to/signal-file.json"},
 "documents": {"common_block": "docs/agents/bloc-commun.md", "features": "docs/index-features.md",
               "orchestration": "docs/orchestration.md", "test_strategy": "docs/strategie-tests.md",
               "installation": "docs/installation.md", "front_checklist": "docs/agents/front-list.md",
               "application_slices": "docs/application-tranches.md",
               "consumer_section": "What the application will consume"},
 "folders": {"workshop": "~/My-Lab", "data": "~/.my-lab", "local": ".workshop", "security_method": "~/My-Lab/quarantine/security-audit"},
 "project": {"application": "app", "workshop_label": "workshop", "variable_prefix": "MYLAB", "agent_tag": "Workshop"}}
```

The settings of this table are mandatory; [the optional ones](#the-optional-settings) follow.

| Key | Value |
|---|---|
| `process.rules` | file of the process rules |
| `sandbox.signal` | absolute path of the file whose presence says that the sandbox is active |
| `documents.common_block` | place of the common block of the sheets; the tool brings it: `.md` file, outside `.claude/`, distinct from the other documents |
| `documents.features` | list of the features and their names |
| `documents.orchestration` | sequence of the work |
| `documents.test_strategy` | test strategy |
| `documents.installation` | installation guide |
| `documents.front_checklist` | review list of the interface |
| `documents.application_slices` | slices of the application |
| `documents.consumer_section` | name of the section that `/implement` checks in a proposal: words separated by a space |
| `folders.workshop` | work folder, outside the repository |
| `folders.data` | folder of the local data |
| `folders.security_method` | folder of the quarantined copy of the security audit method that Argus reads |
| `folders.local` | local folder of the project, relative, without a space; with five optional settings, the only ones admitted in a list of tools |
| `project.application` | name and folder of the application |
| `project.workshop_label` | name of the workshop in the work queue |
| `project.variable_prefix` | prefix of the environment variables |
| `project.agent_tag` | tag between brackets at the head of the description of the agent sheets |

The values fit on one line, without quote, backtick, `$`, `\`, angle bracket, brace or pattern character. A document is a path relative to the root, without `..`, to an existing file that is not a link. A folder is relative or begins with `~/`; it never goes through `.claude`, `.git` or `tools`, whatever the case. The signal is never in a home folder written out. `project.*`: unaccented letters, digits, `_`, `-`.

Security audit: Argus's sheet asks for a full copy of [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) at commit `ff8913c`, kept in quarantine and never run; set its folder in `folders.security_method`. The installed `security-audit` skill does not replace it: without the copy, Argus gives no favourable opinion on security.

A mandatory setting that is missing stops the render; an optional one does not, and nothing warns you. List the optional settings that are not filled before you use the sheets:

    python3 -I <version>/tools/install_sheets.py <project> --unset

Limit: a sheet removed from the templates by a new version stays in your project; the tool deletes nothing and does not report it.

Limit: `folders.local` accepts a code folder other than `tools` (`tests`, for example); the right to write bears only on its `audit/` subfolder. Give it a hidden folder, such as `.workshop`. `workshop.json` carries this right and the sandbox signal: reread each of its changes.

If a key or the rules file is missing, the agent stops, says the path searched or the absent key, and the session carries on with its queue. An absent signal file is not a fault: it means "no sandbox".

### The documents the settings name

Each `documents.*` path must be an existing file. Oarcrew delivers two of them; copy each to the path your settings give (here, the paths of the example), from the root of your project:

    mkdir -p docs
    cp <version>/docs/process/rules.md docs/process-rules.md
    cp <version>/docs/process/orchestration.md docs/orchestration.md
    chmod u+w docs/process-rules.md docs/orchestration.md

The first is the path of `process.rules`, the second of `documents.orchestration`. Do not create them empty: the render accepts an empty file, and the sheets then cite rules that are not there.

On the push, read the two copies together. The orchestration file is the one of Oarcrew's own repository: "this workshop" there is not your project, and "there is no push envelope here" does not speak of yours. In your project, rules B1 and TD1 apply: no session pushes, except through a push envelope held by Janus (`tools.push_envelope`, optional). Without one, the push is your own gesture.

Known limits of this early version:

- Oarcrew delivers no model of the other documents (`features`, `test_strategy`, `installation`, `front_checklist`, `application_slices`): you write them.
- The delivered orchestration file is short: the sections the sheets cite in it do not exist, and a step that needs one of them is not run.
- The sheets and commands cite sections of your project's `CLAUDE.md`, such as "Commands the user alone runs", "Closed and readable paths" and "Confidentiality". No step creates them and no model is delivered: you write them.

### The optional settings

Each names a tool or a page of your project, your reserved commands, or a list of your own. Fill those your project has; `--unset` lists the others. A missing tool or page renders as `NOT-SET-<key>`: it is never run, and the sheets say what follows (a convenience step is skipped, a control counts as not passed, the four queue commands stop). A missing or empty list renders as "none named in `<section.key>`", and the ban or the rule around it stays. An unknown key in `tools` or `limits` is refused.

| Key | Value | What it is |
|---|---|---|
| `tools.tracker` | script | writes and reads the tickets |
| `tools.queue_reader` | script, admitted in a list of tools | reads the work queue |
| `tools.queue_settings` | document | settings of the queue |
| `tools.worktree` | script, admitted in a list of tools | creates the worktree of a job |
| `tools.run_tree` | script, admitted in a list of tools | state of the run tree, for `/audit` |
| `tools.suites` | script, admitted in a list of tools | runs the test suites |
| `tools.suite_selector` | script | chooses the suites of a change |
| `tools.suite_list` | document | list of the suites |
| `tools.identifier_scan` | script, admitted in a list of tools | looks for personal identifiers |
| `tools.review_converter` | script | turns a review into the record read before a push |
| `tools.doctor` | script | health check of the project |
| `tools.morning_summary` | script | computed measures of the morning report |
| `tools.edition_rules` | document | rules of what is published |
| `tools.added_guards` | document | guards added, with their dates |
| `tools.push_envelope` | program | the only way to push |
| `tools.test_database_envelope` | program | tests against a throwaway database |
| `tools.image_envelope` | program | builds the container image |
| `documents.audit_checks` | document | your own checks of `/audit` |
| `limits.reserved_commands` | list | commands the user alone runs, each a program name and optional words |
| `limits.reserved_actions` | list | other actions reserved to the user, in a few words each |
| `limits.closed_paths` | list | content folders and paths that the commands and Ada never read |
| `limits.audit_closed_paths` | list | folders that `/audit` never reads, in addition |
| `limits.audit_readable_files` | list | the only files of these folders that `/audit` may read |
| `limits.structure_only_files` | list | files that Ada describes by structure, never by value |
| `limits.protective_suites` | list | suites run at every push; none named: the control counts as not passed |
| `limits.masking_threshold` | list | one number, 5 or more, under which a displayed figure is masked |
| `documents.demo_journey` | list | the demo journey test that receives the step of each product feature |
| `documents.readme_sections` | list | the sections of your README |
| `limits.required_settings` | list | names (`section.key`) of the optional settings your project cannot do without |

`limits.protective_suites` has no "none" value yet: a missing or empty list stays a control not passed, so Janus does not push. Name at least one of your test suites, for example `{"limits": {"protective_suites": ["unit"]}}`, where `unit` is the name of that suite. With no test suite at all, push yourself.

A setting you list in `limits.required_settings` makes the install fail when it is missing or empty: `install_sheets.py` then stops with code 78, with `--into`, `--check` or `--unset`, and writes nothing. Left out, nothing is required. The list may name optional settings only, and `--unset` never lists the list itself.

A script is a relative path to an existing `.py`, `.sh` or `.zsh` file of the project: not a link, without a space, never through `.claude` or `.git`, and never the program of a reserved command. A program is a bare file name, not checked on disk: it may live outside the project. An entry of a list, a reserved command included, holds only letters, digits, `_`, `.`, `/`, `-` and single spaces: no `*`.

For running suites by name, `tools.suites` can be one line that calls the launcher of the installed version:

    exec /bin/bash <version>/tools/run_suites.sh "$@"

That line does not cover the run before a push (`--avant-poussee`) or the record it must write: `run_suites.sh` takes only suite names and refuses this argument. `/close` also asks for a suite named `build_edition`, which you must declare.

What the commands call:

| Tool | Subcommands | Exit codes the sheets read |
|---|---|---|
| `tools.tracker` | `list --sortie`, `sync-tasks`, `status`, `close-step` | 7 nothing was sent, 8 state unknown |
| `tools.queue_reader` | `check`, `show`, `next`, `batch` | 1 the queue is invalid, 2 usage, 5 the tracker is unreachable |

`/close` also grants `release-notes` of the queue reader, which its text does not call.

A right names the script of your setting and the subcommand of the template. A tool left out keeps its right with its `NOT-SET-` word, which covers nothing that exists. `workshop.json` carries these rights: reread each of its changes.

### Start the workshop

Ulysses, the lead session, has no sheet: it is the name the sheets give to your own Claude Code session, the one that calls the agents. Once the rendered files are copied into your project, open Claude Code at its root.

Known limit of this early version: no command starts Ulysses, and no delivered file tells the session that it is Ulysses or what to read first. Say it yourself in your first message, and give it the path of your process rules.

## Simulating a gesture and assembling the settings

A **gesture** is a zsh step file that a session writes and that a person launches. `simulation_geste.py` tries it dry before handing it over; `settings_assemble.py` assembles the deny rules of Claude Code and says what each one protects. You need Python 3 and zsh; the checks of the simulation also call `pgrep` and `docker`, and the `clearance_tool` of your project. The templates use `basename`, `date`, `ln`, `mkfifo`, `mktemp` and `tee`; `osascript` (macOS) is only the end notification.

### Lay the tools

`simulation_geste.py` reads the `workshop.json` of the tree that holds it: copy it into your project, with its reader and its templates, and make the copies writable.

    mkdir -p tools/etapes
    cp <version>/tools/simulation_geste.py <version>/tools/settings_assemble.py <version>/tools/workshop_settings.py tools/
    cp <version>/tools/etapes/modele-geste.zsh <version>/tools/etapes/modele-piege-fin.sh tools/etapes/
    chmod u+w tools/simulation_geste.py tools/settings_assemble.py tools/workshop_settings.py tools/etapes/modele-geste.zsh tools/etapes/modele-piege-fin.sh

### The settings

Add these two sections to `workshop.json`. The values below are invented.

```json
{"simulation_geste": {
   "password_prefix": "EXAMPLE_DB_PASSWORD",
   "password_variables": ["EXAMPLE_DB_PASSWORD", "EXAMPLE_DB_PASSWORD_READER"],
   "launcher_process": "ci/start.sh",
   "container_filters": ["example-ci-", "example-test-db"],
   "container_label": "test container",
   "rehearsal_script": "rehearse.sh",
   "clearance_tool": "tools/clearance.py",
   "image_file": "compose.yml",
   "throwaway_server": "example-simulation",
   "fingerprint_command": "", "lock_tool": "tools/finish_lock.sh"},
 "settings_assemble": {"guard_marks": ["08", "12 except send token", "22 only lock-in-progress"]}}
```

The first nine keys of `simulation_geste` are mandatory; `fingerprint_command` is mandatory for a step file that has a list of steps. `lock_tool` is required only of a gesture that writes to `main` (see below); the tool it names is your project's, Oarcrew provides none.


| Key | Value |
|---|---|
| `password_prefix` | common start of the names of the password variables |
| `password_variables` | their names, without duplicate, each beginning with the prefix |
| `launcher_process` | pattern given to `pgrep -f`: a proof in progress |
| `container_filters` | one `docker ps --filter name=` filter per entry |
| `container_label` | word of the message when one of these containers is running |
| `rehearsal_script` | script whose call `… up` requires the password variables |
| `clearance_tool` | tool of your project, path relative to the root: `masking-range main...<tip> --repo <root>` exits with 1 if the range touches masking, then `clearance --branch=<br> --tip=<tip> --json` exits with 0 if it is admitted |
| `image_file` | file relative to the root; its first `image:` line is the PostgreSQL image of the throwaway server, already present on the machine |
| `throwaway_server` | name and label of that server: lowercase, digits, `_`, `-`, `.` |
| `fingerprint_command` | command of your project that records the fingerprints of its frozen tooling, for example `tools/envelope.sh record`; empty (`""`) if the project has none |
| `lock_tool` | relative path of the lock tool, loaded by the gesture; it defines `finish_lock_acquire <common Git folder> <name>` (non-zero code if the lock is held) and `finish_lock_release` |

Refused: an empty text, surrounded by spaces, with a control character or that begins with `-`; an empty list; an absolute path or one with `..`. A well-formed but wrong value is not seen: see "Known limits".

`guard_marks` is a non-empty list of entries `NN` (the whole fragment `.claude/deny/NN-*.txt` is a guard), `NN except <text>` (a guard, except a rule that contains the text) or `NN only <text>` (a guard only for a rule that contains the text). A fragment not named protects real data.

### Write and try a gesture

Copy `tools/etapes/modele-geste.zsh`, change `ETAPE_NOM` and `ETAPE_VERSION`, then fill in the header line of the passwords, **exactly** from the settings, in the same order:

    STEP_PASSWORD_PREFIX=(EXAMPLE_DB_PASSWORD); STEP_PASSWORD_NAMES=(EXAMPLE_DB_PASSWORD EXAMPLE_DB_PASSWORD_READER)

The body comes under "CORPS DU FICHIER"; each command that acts goes through `faire`. Then:

    python3 -I tools/simulation_geste.py <file>

A gesture that writes to `main` (`git push` to `main` or with no readable destination, `git fetch` with `main` as destination, such as `main:main`, `git merge`, `git pull`, and any `push`, `fetch`, `merge` or `pull` one of whose arguments is not literal: expansion, brace or escape, other than a variable set a single time to a simple name) is refused with code 3 if it has not taken the lock first, and a push if it does not name its commit: the form is at the head of the zsh template. Without `lock_tool`, the refusal is with code 2. A function of the body that writes to `main` is admitted only if defined and called with the lock held, `avant_fin` included. The reading is static: the folder given to the lock is not checked, and a write made by a script of the project, by `gh` or by a command held in a variable is not seen. The other writes of `main` are not covered, for example `commit`, `reset`, `update-ref`, `branch -f main`, `checkout -B main`, `rebase`, `cherry-pick`, `revert` or `am`, and the end scripts do not go through the simulation. Other forms are not seen: a zsh modifier on a variable (`"$BR:t"`); the word `git` placed before the command (`env GIT=/usr/bin/git git push`, `sudo -u git git push`); a line that follows a comment ending with `\`; a release of the lock in a loop, followed by a push at the next turn; `git subtree push` and `git send-pack`. With the lock taken, an option held in a variable in front of the repository (`git push "$OPT" origin`) is admitted without a named commit. A push placed after a `\'` in a `$'…'` text (`sh -c $'echo \'a\'\ngit push origin main'`) is not seen.

Intended limit: every `git merge` and every `git pull` require the lock, even outside `main`, because the current branch cannot be read in the file. To merge or pull in the worktree of a branch, the gesture therefore takes the same lock, in the same form, and `lock_tool` must be set.

### The admitted forms in the body

After the other checks and before the trial, each line of the body must be written in an admitted form. The rest is refused with code 3, "simulation: form not admitted, line <n>: <word>": rewrite the line.

| Admitted | Precision |
|---|---|
| `if …; then`, `elif …; then`, `while …; do`, `until …; do` | `then` or `do` mandatory |
| `for name in …; do` | no other form of `for` |
| `case word in`, on one or several lines | the command that follows a pattern is checked like the others |
| `name() {`, `name () {`, `function name {` | at the head of a line only |
| `{ … }`, `( … )` | in command position |
| `[[ … ]]` | nothing after `]]` except an operator, a redirection or a closing |

After `fi`, `done`, `esac`, `}` or `)`, only an operator, a redirection or another closing are admitted. Refused as a result: `always`, `repeat`, `select`, `foreach`, `coproc`, `((…))` as a command and the short forms without `then` or `do`.

In words: a parenthesis outside quotes is admitted only in `$(…)`, `<(…)`, `>(…)`, `NAME=(…)` and `${(…)…}` without the `e` flag; `$'…'`, a quote not closed at the end of a line, a brace without its pair, and a comment or an even number of "\" at the end of a line are refused.

This same reader also checks, on its own:

| Checked | Rule |
|---|---|
| each command, subcommands included | the closed list, `git`, `command -v` or a function of the body; no assignment to `functions`, `aliases`, `commands` |
| each function called | defined before the call, at the first level, with what it calls; `avant_fin` counts as called from its definition |
| each redirection target | `/dev/null` or a path under `$ETAPE_DIR` without `..`; `<>`, `<<` and `<<<` are refused |
| `A_BLANC` and `ETAPE_DIR` | read only (`$NAME`, `${NAME}`): any other mention, outside comments, is refused |
| writes through a computed name | `${x:=…}`, `${x::=…}`, `print -v`, `printf -v` and a computed name after `local` are refused |
| values that execute | `${~x}`, `$~x` and a subscript `[$(…)]` between apostrophes are refused |

A "\" that cuts a word at the end of a line is refused: leave a space before it.

This list closes the known forms of zsh; it does not prove that no other exists. In particular, a value drawn from a file or a command then evaluated in an arithmetic comparison (`-eq`) is not seen.

### The list of steps

A body can declare its steps: a list, one function per name, then the loop of the template.

    STEPS=(prepare apply record)
    prepare() {
      faire echo preparation
    }
    apply() {
      faire echo application
    }
    record() {
      faire bash tools/envelope.sh record
    }
    play_steps
    sortir 0

As for the finish lock, `play_steps` writes to `main` and releases it as its steps do: it is refused without the lock, like a list where a step releases it before a step that writes.

`play_steps` plays the same list at the real launch and at the dry run, writes "étape <name> : début" and "étape <name> : fin … code <n>", and stops the gesture at the first step that fails, with its code. The simulation is red if the trial does not play all the steps in order, and refuses, with code 3:

- an unreadable list (a single line, at the head of a line, assigned once), empty, with a duplicate name, without a function, or a step function defined twice;
- `A_BLANC` in a step function (outside a step, it may supply an example value);
- a step function called otherwise than by `play_steps` (body, other step, helper function, `avant_fin`, `faire`);
- any line that names `play_steps`, comments aside, except a single one: `play_steps` alone, at the head of a line, outside any condition, loop, function, subshell or pipe (a message that contains this word is refused too);
- if `fingerprint_command` is filled in and the body calls it: a second call, a call outside the last step or in `avant_fin`, a last step that does something other than `faire <command>`, or a command after `play_steps` other than `sortir <code>`.

The line "faire outside a step: line(s) …" names the `faire` commands written outside the step functions: they are not refused, and the dry run may skip them. Reread them.

A step returns the code of its last command: a `faire` that fails in the middle does not stop it, and the following steps, fingerprints included, are played. Write `|| return` after each command that must stop.

A file without a list is tried as before; the simulation adds the line "list: absent".

Limits: a branch on `A_BLANC` in a function called by a step is not seen, nor is a fingerprint command written through a variable or passed to `sh -c`, nor a write of the frozen tooling in `avant_fin` by another command. A step called through a variable or by `faire eval` is not seen. A value drawn from `A_BLANC` outside a step (`mode=$A_BLANC`) then tested in a step is not seen. An early end outside a step under a condition on `A_BLANC` (`sortir`, `return`, `exit`) remains admitted: what it skips at the real launch is not tried.

The dry run sets `ETAPE_DIR` itself, the folder where the gesture writes its log. For the real launch, it is up to you to set it, on a folder **that exists**, here:

    mkdir -p "$HOME/etapes"
    ETAPE_DIR="$HOME/etapes" zsh -f <file>

Without the variable, the templates stop before any command. Likewise if the folder is absent, is not a folder or is not writable: "pas encore prêt : dossier des étapes absent ou non inscriptible", code 78, nothing is launched. A relative path is made absolute at the start: the body may change folder. This check is in the block of both templates: a step file written with the old block does not have it, copy the block again.

At the end, the templates read the log back: lost, replaced by another file, emptied, read-only or without a final banner, the code is not zero (9 if the body had succeeded, otherwise its own) and "(OK)" is not written. A line that `ecrire` could not put in the log during the gesture also counts as a lost log, even if `ecrire` is called in a subshell or a pipe: it warns the gesture through the USR2 signal, which the body must neither trap nor ignore. Code 9 says that actions may have been done: check the state before launching again. Set `MESSAGE_PERDU` in the body, before the action that matters, so that the end says which one. At the start, if the first line cannot be written to the log, the gesture stops with code 78, nothing is launched.

Limit: the templates check the first line, the lines of `ecrire` and the banner, not the output of the commands of the body. If the log refuses some of these lines during the body (disk full) then accepts them again before the end, these lines are lost and the gesture still ends with "code 0 (OK)". Likewise for an `ecrire` left in the background that fails after the last check of the end.

The number of the marker is not enough to recognise a block: "BLOC-GESTE v2" and "BLOC-PIEGE-FIN v2" designate different blocks depending on the version of the workshop (with or without these checks), and a v2 block copied from elsewhere may not have them. Compare the block with that of the template of your version; the simulation does it for zsh gestures, not for end scripts.

| Code | Meaning |
|---|---|
| 0 | dry run green, four checks without red |
| 1 | trial or check red |
| 2 | usage, unreadable file, or `simulation: setting absent or unreadable: <key>` |
| 3 | file outside the template (including a header that differs from the settings), zsh syntax or command outside `faire`: nothing is tried |
| 4 | zsh not found |

At run time, the template stops with code 2 if the header is empty or badly formed, with code 78 if the steps folder or the log is unusable at the start, with code 9 if the log is lost afterwards, and with code 7 if it cannot mask a value.

`tools/etapes/modele-piege-fin.sh` is the block to copy into a bash script that must write its end to the log even when interrupted.

### Assembling the Claude Code settings

`settings_assemble.py` puts the rules of the fragments `.claude/deny/` (in the order of `.claude/deny/ORDRE`) into `.claude/settings.base.json`, and compares or writes `.claude/settings.json`.

Three files are needed first. Minimal example:

- `.claude/settings.base.json`: the whole settings file, with `permissions.deny` present and empty.

  ```json
  {"permissions": {"deny": []}}
  ```

- `.claude/deny/ORDRE`: one fragment name per line, of the form `nn-subject.txt` (two digits; lowercase letters, digits, `-`).

  ```
  10-secrets.txt
  ```

- `.claude/deny/10-secrets.txt`: one rule `Tool(pattern)` per line.

  ```
  Read(./.env)
  ```

No empty line and no space at the start or end of a line. Each fragment of the folder must be in `ORDRE`, and conversely. A duplicate rule, `Write` or `NotebookEdit` is refused.

    python3 tools/settings_assemble.py --check
    python3 tools/settings_assemble.py --list --json

On a project without `.claude/settings.json`, `--check` exits with 1 ("missing or unreadable"): run `python3 tools/settings_assemble.py --write` yourself once, then `--check` exits with 0. `--write` replaces the whole file: first carry your existing settings over into `settings.base.json`. If the number of deny rules goes down, `--write` refuses, except with `--allow-fewer`.

`--write` writes the file: run it yourself, not a session. `--list` needs `guard_marks`; `--check` and `--write` do not. Codes: 0 identical or written; 1 different; 2 usage or refusal (including an absent or wrong setting), nothing is written.

## The end of a push

After a successful push, `after_push.py` removes the worktree of the pushed branch (`git worktree remove`, never forced) then closes its ticket with your project's command. You need Git, Python 3 and zsh for the push file. The push goes to the branch named by the `main_ref` setting.

    cp <version>/tools/after_push.py <version>/tools/workshop_settings.py tools/
    cp <version>/tools/etapes/corps-poussee.zsh tools/etapes/
    chmod u+w tools/after_push.py tools/workshop_settings.py tools/etapes/corps-poussee.zsh

Add to `workshop.json` (the commands are invented; the ticket key is added as the last word, without a shell):

```json
{"after_push": {
   "main_ref": "refs/remotes/origin/main",
   "close_ticket": ["python3", "ci/ticket.py", "close"],
   "wait_ticket": ["python3", "ci/ticket.py", "wait"]}}
```

- **Push file**: copy `modele-geste.zsh` and replace its line `sortir 0` with the content of `etapes/corps-poussee.zsh`, with the folder (`REPO`), the branch (`BR`), the reviewed commit in 40 characters (`TIP`) and the ticket key (`TICKET`). Only that commit is pushed: a commit added afterwards stays on its branch, and the end then removes and closes nothing. Do not take this body into a body with a list of steps (`STEPS`): its traps return "code=0; exit 0", and the interruption of a step played afterwards would end with "code 0 (OK)". `main_ref` must be a branch of a declared remote (`refs/remotes/<remote>/<branch>`), otherwise nothing is pushed.
- **The push is a gesture of the author**: `after_push.py push` refuses inside a session (variable `CLAUDECODE` set, whatever its value), code 1, nothing is pushed. No session pushes ([orchestration](process/orchestration.md), rule B1 of the [rules](process/rules.md)): it is you who launch the push file.
- **Review**: the simulation checks the review on `BR` and `TIP` with the settings of `simulation_geste` (it compares with the local branch `main`). Without them, it is red.
- **File ready**: `python3 -I tools/after_push.py ready --ticket <key> --step <file>` refuses a file without `BR` or `TIP`, or of another ticket key; otherwise it runs the simulation and, only if it is green, puts the ticket on hold. `simulation_geste.py` is needed beside the tool.
- **After the push**: `done --branch <branch> --ticket <key>` (`--gesture-left`: on hold instead of closed). Nothing is done if the branch is not in `main_ref`. A failure gives a warning line and the code stays 0.
- **What already exists**: `worktrees` lists the linked worktrees; `worktrees --remove` removes those that are on a branch, merged into `main_ref`, without modification and carrying at least one commit made on the branch. The others are kept, with the reason.

A worktree that contains another worktree, or a file ignored by Git (outside `__pycache__/*.pyc`, which Python rewrites), is kept and listed: the removal would delete it. Also kept: a file hidden from `git status` (assume-unchanged, skip-worktree) and a folder that Git cannot read. After a successful push, an interruption during the end does not change the code.

A worktree just created, or only updated, is kept and listed ("no commit of the branch's own"), as is one whose branch reference log is empty or expired. Limit: nothing says whether a session is working in an already merged worktree (lock it with `git worktree lock`, or read the list before `--remove`).

## Exporting the tickets

`tickets_export.py` writes every ticket of your tracker, open and closed, to one file, then checks it by counting. It knows no service: your project provides two commands, lists of words run at the root, with no shell. Copy `tickets_export.py` and `workshop_settings.py` into your `tools/`, then add to `workshop.json` (invented names):

```json
{"tickets_export": {"list_command": ["python3", "tools/my_tickets.py", "list"],
  "count_command": ["python3", "tools/my_tickets.py", "count"]}}
```

`list_command` prints `{"issues": [...]}`, each ticket with an integer `number`, a `state` (`open` or `closed`) and, if you export them, its list `comments`. `count_command` prints what the tracker itself counts, `{"total": n, "open": n, "closed": n}`, with `"comments": n` when the comments are exported. Ask the tracker for these numbers in another way than by counting the list: otherwise a truncated list confirms itself.

    python3 -I tools/tickets_export.py export --into <new file>
    python3 -I tools/tickets_export.py check <file>

An existing file is never replaced, a file that does not match is removed, and the written file is readable by its owner only. The tickets hold what their authors typed: keep this file out of any repository. `export` refuses a path inside a Git repository (a folder that holds `.git`, or any folder below it). Exit codes: 0 the file matches, 1 a mismatch or a failed command, 2 usage or setting.

## Push Oarcrew from a session

`tools/push_workshop.py` sends a reviewed commit to the `main` of a private remote repository, without a forced push. Besides `main`, the remote holds only branches `version-<number>` and tags `v<x.y.z>` that `workshop_repository` knows under the same name and the same object identifier (annotated tag: the tag object and its form `^{}`); a tag must in addition appear in the `admitted_tags` setting, since a `git fetch` from the remote can drop it into `workshop_repository`. An unknown, not admitted, moved, recreated or differently formed branch or tag makes it refuse (code 95), and the message names the reference. The command never pushes, changes or deletes them. **It works only once the author has enabled it.** It does not protect against a malicious session, which runs under the same account.

A session has only two forms: `python3 -I -B <folder>/push_workshop.py <full commit>`, and the same with `--check` (pushes nothing). `--second <commit>` (second push of the day) is launched by the author, in their Terminal. Codes: 0 done; 94 push refused; 95 missing condition, nothing pushed; 96 argument; 97 fingerprint or tool; 98 perhaps pushed, to be checked.

**Laying, by the author**, from a published version; the folder must not exist:

    python3 -I -B tools/push_install.py lay <folder> --settings reglages.json --suites workshop.json --hook pre-push --known-hosts known_hosts --control <each file of the search tool>
    python3 -I -B tools/push_install.py activate <folder> --review revue.md --release-published

No value has a default. The settings:

| Setting | Content |
|---|---|
| `active` | `false` at laying; `activate` sets it to `true` |
| `remote_url`, `anonymous_url`, `control_url` | SSH address of the repository; the same repository, same host, in `https://`, whose anonymous reading must be refused for lack of access; that of a public repository, which must succeed |
| `workshop_repository`, `reviews_folder`, `copies_folder` | repository the commit comes from; folder of the reviews; folder of the copies, outside the repository |
| `masked_address`, `refused_commits` | only admitted address; refused commits ("label identifier", full identifier) |
| `admitted_tags` | optional: tags admitted on the remote, `{"v1.0.0": "<full identifier>"}`, the identifier given by `git rev-parse refs/tags/v1.0.0` (annotated tag: the tag object). Absent: no tag is admitted. The laid settings have a fingerprint: adding one requires a new laying in a new folder, then `activate` and `--check` |
| `keychain_service` | Keychain entry, which contains the private key encoded in base64 |
| `suite_path`, `suites_time_limit` | `PATH` of the suites; total time limit in seconds |
| `scan_command`, `scan_environment` | command that searches for names and secrets (it receives `<commit> --repo <folder> --json`) and its variables. Each element is a simple option (`-I`, `--strict`) or an absolute, real path (no link), named by `--control`: the program, interpreter included, and its scripts. Also name with `--control` the files it loads |
| `programs` | absolute paths of `git`, `security`, `ssh`, `ssh_agent`, `ssh_add` |

The review carries a line `revue : <name> ; sha=<commit> ; base=<remote main> ; verdict=passe ; bloquants=0`. It is the only form that passes, for the range as for the activation. Any other "revue : " line that names this commit (`sommet=`, short identifier, without `base=`) blocks it. A session can write the review: the command proves that it names the right commit, not its author.

**Order of putting into service**: lay, enable, run `--check` with the author, then only push. As long as the log does not carry a successful `--check`, the first push is refused.

**The key** is loaded only after the suites, to read the remote, unloaded during the local checks, then reloaded for the push; the agent keeps it no more than 600 s, even if the command is killed. The folder of the name search and the Keychain are those of the account, whatever `HOME` is. The laid `pre-push` hook has access to the agent: it is self-sufficient and runs no file of the pushed commit.

**Storing the key, by the author (not tried)**: neither as an argument of a program nor in the Terminal history. `security -i` reads its commands on its input, and `printf` is built into the shell:

    printf 'add-generic-password -s %s -a %s -w %s\n' <service> <account> "$(base64 -i <key file>)" | security -i

Create the key file in a temporary folder of your own only, and delete it as soon as it is stored.

The key is a repository key (deploy key) with write access, limited to this repository; the author creates it, stores it in the Keychain and removes it on GitHub. A deny rule on reading it directly is to be laid in the Claude Code settings. The log `journal.tsv` of the laid folder counts the pushes of the day.



## Contents

| File | Role | Settings |
|---|---|---|
| `tools/spec_drift.py` | drift check of the OpenSpec MODIFIED blocks | none |
| `tools/install_sheets.py` | filling and checking of the sheets, commands and skills templates (see "The sheet settings") | `workshop.json` at the root of the project |
| `tools/install_version.py` | extraction of a version into a folder of its own name | versions folder: argument `--into`, never a default value; repository: argument `--from`, otherwise the one that holds the tool |
| `tools/publish_release.py`, `tools/release_install.py` | records a proven pass and the reviews of one commit, plays a dry run, then publishes; `release_install.py` lays the frozen copy it runs from, a gesture of the author refused in a session (see the header of each file) | the file given by `--settings`, laid as `settings.json` beside the copy |
| `tools/queue_check.py` | check of the queue (order and composition of the releases) against an export of the tickets, read only (see `docs/queue.md`) | section `queue` of `workshop.json` |
| `tools/run_suites.sh` | small launcher: runs in series the suites declared in `workshop.json` (see "Run your project's tests") | section `launcher` of `workshop.json` |
| `tools/workshop_settings.py` | reading of a setting of `workshop.json` and of the list of suites (read by `run_suites.sh`) | `workshop.json` at the root of the tree processed |
| `tools/lab_paths.py`, `tools/lab_paths.sh` | the folders and local files of a project, in Python and in bash or zsh; the modules open no local file (see "Saying where your project's folders are") | `hooks/lab_paths.tsv`, beside the two modules, written by the project; no default value |
| `tools/relais_session.py` | relay from one session to the next: reminder when the context fills up, writing then resuming of a relay | `hooks/session_relay.json` and `hooks/lab_paths.tsv`, beside the tool (see "The session relay") |
| `tools/pilot.py`, `tools/pilot_messages.py` | state of the worktrees, freeze during the finishing of a branch, handover notes, pending gestures | `pilot_project.py`, beside the tool, written by the project (see "The pilot") |
| `tools/composants.py`, `tools/composants.py.lock` | component watch: inventory and published versions, installing nothing | `components_project.py`, beside the tool, written by the project (see "The component watch") |
| `tools/messages.py` | message catalogues by language, fallback to French, check of their consistency (Python module; the `--language` option of `add_language_option` offers only `fr` and `en`) | none; catalogues supplied by the caller |
| `tools/yaml_strict.py` | reading of a YAML text that refuses a key written twice in one same block, with both line numbers (requires PyYAML) | name of the file to cite in the message, as an argument (`YAML` otherwise) |
| `tools/return_code_pattern.py` | search for shell tests that pass on the wrong exit code | name of the test function, as an argument |
| `tools/nuit_trunk.py` | night of the trunk: day and deadline of a night, counts of red suites, morning lines (see "The night tools") | `night_settings.json`, beside the tool |
| `tools/delais_livraison.py` | lead time of a change, from the merge of its spec to the merge of its code, read in Git (Python module) | `night_settings.json` (`code_branches`) |
| `tools/mesures_auteur.py`, `tools/mesures_auteur_messages.py` | morning measures: gestures of the author on a day and spec → production lead time, with a log of the measured merges | `night_settings.json` (time zone, end of the night, steps folder, prefixes); `hooks/lab_paths.tsv` |
| `tools/night_file.py`, `tools/night_file_messages.py` | night file in Markdown, read only: merges, proofs, deliveries, measures, lead times, night of the trunk, push path | `night_settings.json`; `hooks/lab_paths.tsv`; the companion module `echappements` of the project, and `backlog` if there is one |
| `tools/night_settings.py` | reading and checking of `night_settings.json` (Python module) | `night_settings.json`, beside the module, written by the project; no default value |
| `tools/simulation_geste.py`, `tools/etapes/modele-geste.zsh`, `tools/etapes/modele-piege-fin.sh` | dry run of a gesture and templates of the step files (see "Simulating a gesture and assembling the settings") | section `simulation_geste` of `workshop.json` |
| `tools/settings_assemble.py` | assembly and list of the Claude Code deny rules | section `settings_assemble` of `workshop.json` (`--list` only) |
| `tools/container_cleanup.py` | cleaning of the container machine: throwaway containers and images of the CI and the tests, build cache; list only without `--apply`, no volume (settings described at the head of the file) | section `container_cleanup` of `workshop.json` |
| `tools/suite_search.py` | search for the suites a change calls for (path or name, families, learned links, imports) and the heavy suites to defer (Python module) | all values through `configure()`, from an entry written by the project; no default value (list at the head of the module) |
| `tools/third_party_skill_check.py` | read-only, offline check of a third-party skill: same files and same fingerprints as the tree of the upstream commit given by `git ls-tree -r`, in quarantine (`--quarantine`) then installed (`--skill-path`, `--installed`); set-aside files written in `set-aside.tsv`; codes 0 identical, 1 gap, 2 unusable reference or wrong usage; no file of the skill is run (quarantine folder described at the head of the tool). After an installation, the check is made on a fresh extraction of the commit (clone or `git archive`): a green on the folder that has just been copied proves nothing about the commit. `adapted.tsv` is read only with `--installer` (skill laid by an installer); a green names the files of the skill set aside and each adapted file | none |
| `tools/suite_engine.sh` | engine that runs the test suites, loaded by a launcher (used by `run_suites.sh`) | `ENGINE_*` variables, `RETRAIT` list and `TACHES` (at least 1), set by the launcher; a suite that ran no test is red; the two groups of `ENGINE_COUNT_LINE` give numbers of 9 digits at most |
| `tools/push_workshop.py`, `tools/push_install.py` | push of a reviewed commit to the private repository, and laying of the command by the author (see "Push Oarcrew from a session") | `settings.json` of the laid folder; no default value |
| `tools/loosened_tests.py` | before a publication, lists the tests that accept what they refused between two commits, are gone, or whose code or helper changed; with the review file, fails on one the review does not name | its arguments: `REPO BASE TIP [REVIEW]` |
| `tools/tickets_export.py` | writes every ticket of the project's tracker to one file, through the project's own commands, and checks it by counting (see "Exporting the tickets") | section `tickets_export` of `workshop.json` |

The tests are under `tests/`. `tests/example_project/` runs each tool of an installed version on a small fictitious bike rental project. The specs of `tests/spec_drift/oracle/` are fictitious: they serve as trial data.

## Tools usable only as a copy

These tools read their settings beside them (or in the tree that holds them), not in the project from which they are launched: launched from the installed version, they do not see your settings. Copy them into your project.

| Tool | What it reads beside it |
|---|---|
| `simulation_geste.py` | `workshop.json` of the tree that holds it |
| `after_push.py`, called by `etapes/corps-poussee.zsh` | `workshop.json` of the tree that holds it |
| `tickets_export.py` | the `workshop.json` of the tree that holds it |
| `lab_paths.py`, `lab_paths.sh`, `relais_session.py` | the settings of `hooks/` |
| `pilot.py`, `composants.py` | the project's settings module |
| `night_settings.py`, and `nuit_trunk.py`, `delais_livraison.py`, `mesures_auteur.py`, `night_file.py` which read it | `night_settings.json` |

## Known limits

- `spec_drift.py check` can stay green despite a drift in the cases below. Its green message bears only on the parts read.
  - A "## Notes" or a "### Other" placed in a comment or in HTML still cuts the requirement: what follows is not watched.
  - Likewise for a "## Notes" written after a comment, HTML or a code block opened in a list.
  - A code fence alone in an HTML comment, before and after a real block that contains "## Notes", also gives a green.
  - A false requirement of the same name, in a comment before the real one, is watched in its place.
  - Two requirements of the same name in a base spec: only the first is watched.
  - A renaming written in an HTML comment is taken into account.
  - Badly written headings are ignored without a message: "### Requirements:" or "### Requirement" without ":" under MODIFIED; "### MODIFIED Requirements" or "# MODIFIED Requirements" after ADDED.
  - A broken link in place of the `spec.md` of a delta or of its `specs` folder, with no noted base, is not reported.
  - A broken link in place of the folder of a change is not reported, with or without a noted base.
- `spec_drift.py stamp` refuses a link on `bases.txt` or on the folder of the change, but follows a link placed higher up (`openspec/`, `openspec/changes/`): run it only on a controlled tree.
- `simulation_geste.py` does not check the lines placed before "DEBUT DU BLOC", but the dry run plays them: a command set there acts for real. Reread them.
- The body of a gesture can reassign `NOM_SECRET` without refusal: the masking of names given as arguments, outside the list of the settings, would fall.
- The "version" line bears only on the file of the tool: not on its settings reader, nor on the templates. For an installed version, it proves the name of the folder and the permissions, not the content: a tool made writable, changed, then put back to read-only passes, as does a tool changed by root without touching the permissions, or a folder made by hand under the name of the commit; in case of doubt, reinstall the version into another folder and compare. The line of `run_suites.sh` bears neither on its settings reader nor on its engine. For a copy, the tool and its line of `laid_files.tsv` changed together by hand pass: compare the list with the installed version.
- A well-formed but wrong setting (another filter, another clearance tool that returns 0) gives a false green: compare the values by hand when they change.
- `install_version.py`: a hard link deliberately placed in an abandoned partial folder would make the targeted file writable (`git archive` produces none).
- `install_version.py` compares the extracted files with the commit (names, bytes, execute permission) and refuses with code 3, "content differs from the commit: <file>", if a Git attribute (`.git/info/attributes` of the clone, `.gitattributes` of the commit) or a filter removes or changes one: remove the attribute from the clone, or install from a fresh clone. A version already installed is not compared again.
- The refusal to push of `after_push.py push` in a session rests on the `CLAUDECODE` variable: `env -u CLAUDECODE` gets round it. It is a safeguard against error, not a barrier.

## Test Oarcrew itself (from its clone)

Python standard library, Git, bash (`/bin/bash`), zsh (suites `lab_paths`, `simulation_geste` and `example_project`) and `sh`, and the usual Unix commands (`awk`, `basename`, `cat`, `cut`, `date`, `dirname`, `env`, `find`, `grep`, `head`, `ln`, `ls`, `mkdir`, `mkfifo`, `mktemp`, `mv`, `pgrep`, `pkill`, `printenv`, `ps`, `readlink`, `rm`, `sed`, `sleep`, `sort`, `tail`, `tee`, `tr`); neither container nor database. Only `tools/yaml_strict.py`, `tools/composants.py` and the suites `yaml_strict`, `composants` and `example_project` require PyYAML: `uv` adds it for the duration of the command (download at the first launch), because `python3 -I` does not see a package installed for a single user. Never during a run or a complete pass of the project that uses Oarcrew, on the same machine.

    python3 -I -B -m unittest discover -s tests/after_push -q
    python3 -I -B -m unittest discover -s tests/delais_livraison -q
    python3 -I -B -m unittest discover -s tests/night_file -q
    python3 -I -B -m unittest discover -s tests/install_sheets -q
    python3 -I -m unittest discover -s tests/install_version -q
    python3 -I -B -m unittest discover -s tests/lab_paths -q
    python3 -I -B -m unittest discover -s tests/mesures_auteur -q
    python3 -I -m unittest discover -s tests/messages -q
    python3 -I -B -m unittest discover -s tests/night_settings -q
    python3 -I -B -m unittest discover -s tests/nuit_trunk -q
    python3 -I -W ignore -m unittest discover -s tests/pilot -q
    python3 -I -m unittest discover -s tests/relais_session -q
    uv run --with pyyaml==6.0.5 python -I -B -m unittest discover -s tests/composants -q
    python3 -I -B -m unittest discover -s tests/publish_release -q
    python3 -I -B -m unittest discover -s tests/loosened_tests -q
    python3 -I -B -m unittest discover -s tests/push_workshop -q
    python3 -I -B -m unittest discover -s tests/queue_check -q
    python3 -I -B -m unittest discover -s tests/tickets_export -q
    python3 -I -m unittest discover -s tests/run_suites -q
    python3 -I -m unittest discover -s tests/spec_drift -q
    python3 -I -B -m unittest discover -s tests/third_party_skill_check -q
    python3 -I -B -m unittest discover -s tests/version_line -q
    python3 -I -m unittest discover -s tests/workshop_settings -q
    python3 -I -B -m unittest discover -s tests/container_cleanup -q
    python3 -m unittest discover -s tests/return_code_pattern -q
    python3 -m unittest discover -s tests/suite_engine -q
    python3 -I -B -m unittest discover -s tests/suite_search -q
    uv run --with pyyaml==6.0.5 python -I -B -m unittest discover -s tests/yaml_strict -q
    python3 -I -B -m unittest discover -s tests/simulation_geste -k test_simulation_geste. -k .Declarations. -k .Requetes. -k .ControleAgents. -k .ControleRevue. -k .ControleMotDePasse. -k .ControleRequete. -k .Planifier. -k .Conclure. -k .EchoMasque. -k .MasqueEtenduModele. -k .ValeursModele. -k .ArretModele. -k .BlocModele. -k .TemplateTest. -k .SimulationBloc.test_un_ -k .SimulationBloc.test_le_bloc -k .SimulationBloc.test_redefinition -k .SimulationBloc.test_sortir -k .Refusals. -k .Uses. -k .Blanks. -k .Code. -k .Header. -k .Simulated. -k test_dossier_etapes. -k test_lost_journal. -k test_step_list. -k test_admitted_forms. -k test_main_writes. -q
    python3 -I -B -m unittest discover -s tests/settings_assemble -k .Assemblage. -k .ModeWrite. -k .ModeCheck. -k .Refus. -k .Marks. -k .MissingReader. -q
    bash tests/fin_piege/test_fin_piege.sh
    bash tests/fin_piege/test_dossier_etapes.sh
    uv run --with pyyaml==6.0.5 python -I -B -m unittest discover -s tests/example_project -q
