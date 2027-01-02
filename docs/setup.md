# Oarcrew

Work tools for a project. The project that uses them names a fixed version of this repository by its commit, extracted into one folder per version; going back means reverting, in that project, the commit that changed version.

- The number is in the file `VERSION`; the commit that writes it is the version. Note that commit in your project, in `workshop.version` at the root: five tools then say whether they are indeed of that version ([The version that ran](#the-version-that-ran)). No tool reads the number.
- To change version, install the new one ([Install a version](#install-a-version)), change the path `<version>` (its folder), and make again in your project the copies you had made of it:
  - the tools copied into `tools/`, with the modules copied beside them: `lab_paths`, session relay, pilot, component watch (with its lock), night tools, end of a push (`after_push.py`, `ticket_life.py`, their reader and `etapes/corps-poussee.zsh`), simulation of a gesture and assembly of the settings (with their reader and the two templates of `tools/etapes/`); make them writable after the copy, and update their lines of `tests/laid_copies/laid_files.tsv` if you keep that list;
  - the blocks copied from the templates into your own scripts, if they have changed;
  - the sheets: render them again with `install_sheets.py` ([The sheet settings](#the-sheet-settings)).

  The settings files you wrote remain yours: do not overwrite them.

## What Oarcrew does

This part is for one person who works alone with Claude Code and has never used Oarcrew. The rest of this page is the reference.

### In short

Oarcrew is a way of working with Claude Code, and the tools that support it. Your own session leads the work (the sheets call it Ulysses). It hands each task to a named agent, and each agent has one job and written limits. A change goes from a need to a short spec, to tests, to code, to a review and to the main branch. Whoever writes a piece of work never reviews it.

Words used below:

- **Push envelope**: the program that is the only way a session may push. You write it, or, for a private repository, you lay [`push_workshop`](#push-a-reviewed-branch-from-a-session).
- **Sensitive path**: a part of your project whose change Argus reviews before the push; you list them.
- **Protective suites**: tests run at every push.
- **Suite selector**: your script that picks the tests a change needs.
- **Review converter**: your script that turns Argus's review into the record the envelope reads.
- **Green pass**: a full test run on main that ends green.
- **Gesture**: a command only you can run.

**What it does**

- Gives you 13 agent sheets, 7 commands, skills and a block of common rules, as templates that you fill with your project's settings.
- Has the spec written and challenged before the code, and the tests written from the spec before the code.
- Asks you about your objectives, your protections, your new features, real data, `.claude/` and `CLAUDE.md`, each with a recommendation. It settles every other question with its recommendation and records it in a decision register for you to reread.
- Gives you tools to run your tests, watch specs that moved, move your tickets, try a script before you launch it, hand a session over to the next, and publish a version.

**What it does not do**

- It does not adapt the models to your project: it delivers a model of each document the settings name, of `workshop.json` and of the cited sections of `CLAUDE.md`, copies the missing ones when you ask, and never overwrites a file you have. It does not write your test command or your ticket commands, and its only push tool, [`push_workshop`](#push-a-reviewed-branch-from-a-session), serves a private repository (see [What you cannot do without writing files](#what-you-cannot-do-without-writing-files)).
- It does not schedule anything. A night run or a scheduled departure starts from a task that you schedule.
- It does not replace your judgement on objectives, real data, secrets or publication.
- Its guards protect against errors and accidents, not against a malicious session or agent.
- It works with Claude Code only. It is an early version: see the [Status](../README.md#status) section for the tools that no real project has used yet.

**What it asks of you**

- Have Claude Code, Git, [OpenSpec](https://github.com/Fission-AI/OpenSpec) and Python 3.15 (the install refuses another version); to run your tests with Oarcrew, a Mac or a Unix with `/bin/bash`.
- Install a version, have the models of `workshop.json` and of your documents copied into your project (`install_sheets.py --lay`), adapt them, render the sheets and copy them ([the commands](#the-documents-the-settings-name)).
- Run `--lay instructions` yourself, in a terminal: inside a session the install does not create `CLAUDE.md` and prints the command instead.
- Tell your session that it is Ulysses, and where your process rules are. No command does it for you.
- Validate specs, and answer the questions that are yours.
- Do yourself what is reserved to you: secrets, real data, `.claude/` outside the sheets, commands and skills, `CLAUDE.md`, publication (unless you turn on the [scheduled departure](#the-scheduled-departure)), and the push when your project has no push envelope.

### The path

Ten steps. The hexagons are yours. Framing is for a new feature or a new screen.

```mermaid
flowchart TD
    S1["1. Batch<br/>Ulysses takes the next need from one ordered queue"] --> S2["2. Framing<br/>Nestor, Telemachus, Iris"]
    S2 --> S3["3. Spec<br/>Ada; Nausicaa and Epeios for a new feature or screen"]
    S3 --> S4["4. Review and approval<br/>Athena, Penelope, Themis; Argus on request"]
    S4 --> S5["5. Ready<br/>spec valid, answers given"]
    S5 --> S6["6. Tests and code<br/>Penelope, Athena checks the tests, Eumaeus"]
    S6 --> S7["7. Checks before push<br/>your tests; Argus on a sensitive path"]
    S7 --> S8["8. Push<br/>Janus through your push envelope"]
    S8 --> S9["9. Full run and morning<br/>your task; Janus, Argus, Iris"]
    S9 --> S10["10. Delivery<br/>Calliope; Argus audits before a release"]
    Y1{{"You: the order of the queue and the releases"}} -.-> S1
    Y2{{"You: any new feature"}} -.-> S2
    Y3{{"You: the direction of a new screen"}} -.-> S3
    Y4{{"You: approve the spec, answer"}} -.-> S4
    Y8{{"You: the push, if you have no envelope"}} -.-> S8
    Y9{{"You: read the morning report"}} -.-> S9
    Y10{{"You: publication, or the scheduled departure you set"}} -.-> S10
    S9 -. "red: fixed forward" .-> S6
    S10 -. "next need" .-> S1
```

### One change from start to end

The need is invented. A community garden has a small script that books plots. It accepts two bookings of the same plot for the same week. The script holds members' contact details, so this project has written its folder in its own list of sensitive paths. The steps below assume that the settings and tools they name are in place.

| Step | Who acts | What is produced | What can stop it |
|---|---|---|---|
| Batch (framing is skipped: this is a fix) | You: "two members booked plot 7 for the same week". Ulysses takes it as one ticket | A need, and a ticket if you have a tracker | The question is about your objective or a protection: only the tasks that depend on your answer wait |
| Framing: skipped, this is a fix, not a new feature or screen | No one | Nothing | Nothing |
| Branch | Your worktree script, or you | One branch and one worktree for the need, spec included | 5 worktrees already open (the default of `worktrees.limit`): the session reads the limit, no tool blocks a sixth |
| Spec | Ada | `openspec/changes/<change>/`: proposal, tasks, the cases to cover (same week, overlapping weeks, cancelled booking), delta specs | `openspec validate --strict` fails |
| Review and approval | Athena reviews the spec; Penelope walks each case against the existing code | A verdict with objections; the cases sent back to Ada | A blocking objection, or a case the code contradicts |
| Your decision | Themis brings it, you decide | Your yes on the spec, which says whether a cancelled booking frees the week | No answer: the code does not start |
| Ready | Ulysses | The spec passes `openspec validate --strict` and your answers are given: code starts in the same branch | A missing answer |
| Tests | Penelope, then Athena reads them once (sensitive path) | At least one test per scenario, seen failing for the right reason | A scenario that cannot be tested as written goes back to Ada |
| Code | Eumaeus | The change, staged; the targeted tests green | A test he believes wrong: he says why and stops. He never edits a test |
| Review | Argus | A review of the exact commit: what is wrong, how he knows, how to check | Any finding at the first round; only a blocking one afterwards |
| Push | Janus, if your project has a push envelope; otherwise you | The commit on the main branch, with the change already archived (`openspec archive` is in its last commit); with the ticket settings, a comment on the ticket | With an envelope: red tests, no green review for a sensitive path, or the main branch moved |
| Full run and morning | A task you scheduled; Janus watches it | The list of red suites | Nothing is frozen: a red is fixed forward |
| Delivery | Calliope; the ticket is closed by the green pass | A line in your README, a draft of release notes | A feature with no name in your feature list: she reports it and does not invent one |

`/implement` follows a spec task by task. With a queue tool, `/next` proposes what fits your time, `/start` opens a job and `/close` archives the change. The other commands are `/batch` (several independent jobs), `/pilot` (state of the parallel sessions) and `/audit` (read-only check of the repository).

### The agents

| Agent | When it steps in | What it may not do |
|---|---|---|
| Nestor, product | A new feature or screen: the problem, the scope, the measure | Write code or requirements; decide for you; rank the queue |
| Telemachus, research | A decision needs what is already known outside | Write code or specs; decide; he has no web tool, the pages come with his brief |
| Nausicaa, UX | A new feature or screen: flows and screens | Write code or requirements; decide |
| Epeios, architecture | A new feature or screen: the design | Write code, tests, requirements or tasks; decide |
| Ada, specs | Every change that needs a spec | Write anywhere but `openspec/`; write code or edit a test |
| Athena, critic of texts | Before you are asked: spec, plan, process text; the tests of a feature, a new screen or a sensitive path | Rewrite the text, decide or choose between options; review code |
| Penelope, tester | Walks the cases, then writes all tests before the code | Write product code; change a test to make it pass |
| Eumaeus, developer | After the tests are red | Write or change a test; touch `.claude/`, `CLAUDE.md` or `openspec/`; push or merge |
| Argus, code review | Before the push of a sensitive path; reads the changes of `main` after the night run; audit before a release | Correct anything; run commands |
| Janus, pushes and main | Before and after each push; holds the heavy runs | Push outside your envelope; write a correction or product code |
| Themis, decisions | Questions that may be yours | Answer in your place; rewrite or delete a line of the register |
| Iris, surveys | Counts, measures, reads public pages, morning report | Recommend or decide; write code |
| Calliope, delivery and texts | At each merge; drafts the workshop's texts | Edit anything but the README line and her drafts; invent a feature or a date; run commands |

Themis writes the file of questions, and Iris the morning report, in the language of `user.language` (English when it is absent). Themis expects `o` (yes) or `n` (no) in every language.

### The mechanics

| Mechanism | What it does | What it avoids | What you bring |
|---|---|---|---|
| Checks before a push | Your tests for what the change touches, the protective suites, and Argus on a sensitive path | A broken or unreviewed change on main | A suites command that runs before a push, a suite selector, a list of protective suites (or `"none"`), a review converter and your own list of sensitive paths (for `push_workshop`, its setting `protected_files`) |
| Test launcher `run_suites.sh` | Runs your declared suites; a suite that prints nothing is red | A green that tested nothing and said nothing | Your suites and a script that counts ([models](#run-your-projects-tests)) |
| Dry run of a script (`simulation_geste.py`) | Tries a script before you launch it | A script that does something else than announced | Its settings ([Simulating a gesture](#simulating-a-gesture-and-assembling-the-settings)) |
| Night pass | The whole suite on main, apart from the push; reds go to the morning report | Waiting for the whole suite before each push | The task that runs it; Oarcrew gives the [night tools](#the-night-tools) that date and report it |
| Ticket life | Scripts move the ticket: spec, code, review, waiting, delivered | A tracker updated by memory | A command that reads your tickets and one that writes them ([The life of a ticket](#the-life-of-a-ticket)) |
| Scheduled departure | A version of your public edition leaves without your typed "y" when six conditions hold: checks green, audit without blocker, empty-folder trial green, announcement made, delay passed (12 hours by default), no stop | A ready version that waits for you to type "y" | Off by default. The scheduled task, the program that reaches you, the trial, the audit file ([details](#the-scheduled-departure)) |
| Start by the last delivered ticket | Once every ticket of the current release is closed, prepares and announces it; sends nothing. Off by default (`departure.trigger`) | A finished release that nobody announces | The same, plus the commands that read tickets and prepare |
| Stop a publication | `publish_release.py stop <tag>`, run by anyone, stops the automatic sending of an announced version, and no command lifts it. `publish` with your typed "y" can still send it. Once the version is public, a stop has no effect | A version that leaves on its own against your will | Your word |
| Stop a piece of work | You name it to Ulysses and give the end of the stop | A task that goes on against your will | Your word |

### The rules that matter

The full text is in the [process rules](process/rules.md).

1. **One role, one agent; no one reviews their own work.** A review gets the diff and the decision, never the author's reasoning (T2).
2. **Spec, then tests, then code**, in one branch for one need (W1, W12, W24).
3. **A test is never weakened to pass**; a removed or loosened assertion is reviewed one by one (T4).
4. **Agents do not decide for you**: your objectives, your protections, your new features (C1, A1).
5. **No session pushes or merges** outside the push envelope or the publication command of the workshop repository (B1). If you have no envelope, you push.
6. **A refusal is never worked around** (C1).

### Settings per project

| Where | What it sets | Reference |
|---|---|---|
| `workshop.json`: `process`, `documents`, `folders`, `project`, `sandbox` | What the sheets need to be rendered; required, except `documents.audit_checks`, `documents.step_medians`, `documents.demo_journey` and `documents.readme_sections` | [The sheet settings](#the-sheet-settings) |
| `workshop.json`: `tools`, `limits` | Your own tools, reserved commands, closed paths, protective suites, masking threshold; optional | [The optional settings](#the-optional-settings) |
| `workshop.json`: `launcher` | Your test suites | [Run your project's tests](#run-your-projects-tests) |
| `workshop.json`: `after_push`, `ticket_life` | Main branch, ticket commands, check of names and secrets | [The life of a ticket](#the-life-of-a-ticket) |
| `workshop.json`: `user`, `rhythm` | The user's language and rhythm; optional | [The user's settings](#the-users-settings) |
| `workshop.json`: `worktrees` | Worktrees open at once (5 by default) | [The life of a ticket](#the-life-of-a-ticket) |
| `tools/night_settings.json` | Hours and files of the night | [The night tools](#the-night-tools) |
| Settings laid beside the publication script | Publication and scheduled departure | [The scheduled departure](#the-scheduled-departure) |

Other sections of `workshop.json` belong to one tool each; see its section.

### What you cannot do without writing files

Installing, laying the models and rendering is not enough. Some things a new project has to write or adapt itself:

| You want | You write |
|---|---|
| Documents and settings that fit your project | Nothing from scratch: `--lay settings`, `--lay documents` and `--lay instructions` copy the models of `workshop.json`, of the documents it names and of `CLAUDE.md`. Adapt them: the feature list model, for one, lists no feature. A file you already have is kept as it is; `--models` names the files and cited sections that are missing, and you add missing sections by hand |
| Specs | Install [OpenSpec](https://github.com/Fission-AI/OpenSpec) |
| Your own rules for specs in `openspec/config.yaml` | The file itself: no model of it is delivered yet. No agent or skill that cites it stops without it, but `ada`, `spec-assembly`, `penelope` and `spec-critique` each lose part of their guidance ([details](#the-documents-the-settings-name)) |
| Tests run by Oarcrew | Your suites and a script that counts the tests |
| `/next`, `/start`, `/batch`, `/close` | A tracker command, a queue reader and the queue settings; `/start` and `/batch` also need a worktree script. Without them these commands stop at once. `/close` also asks for a suite named `build_edition` |
| Agents that may close work and have it pushed | A suites command, a suite selector, a list of protective suites (`limits.protective_suites`, or `"none"`), an identifier scan and a review converter. While one is missing, the control counts as not passed: the agents say so, and do not push, publish or close |
| Janus pushing | A push envelope, and everything in the row above. Without an envelope the push is yours |
| A review by Argus before a push | The list of your sensitive paths. Oarcrew delivers none of yours: write it in your copy of the process rules and apply it in your push envelope (`protected_files` for `push_workshop`) |
| The decisions kept for you to reread | A folder outside the repository for the decision register and the file of questions. No setting names it: tell your session where it is |
| A security opinion from Argus | A quarantined copy of the security audit method ([The sheet settings](#the-sheet-settings)) |

### When something blocks

| You see | Do |
|---|---|
| An agent names a missing key or file | Add it to `workshop.json` or create the file, then render the sheets again |
| "a model exists: see --models" | Run `install_sheets.py <project> --models`, then `--lay` with the word it gives |
| `--models` reports `sections missing:` | Add those sections to your file by hand: the install never changes a file you have |
| `--lay instructions` ends with code 4 | You are inside a session: run the printed command in a terminal |
| The install says Python 3.15 is required | Run it with `python3.15` |
| A permission refusal | Do not look for another way. Read the message; if it is yours to do, do it yourself |
| A ticket in Waiting | Answer the question, or do the gesture it names |
| A red full run | Have it fixed on a new change; do not revert |
| Anything else | [Known limits](#known-limits) |

## Install a version

Python 3.15 required, the version written in `.python-version`; you also need Git. If `python3` is another version, write `python3.15` in the other commands too. Clone the Oarcrew repository, then, from that clone, note the commit to install and install it:

    git clone https://github.com/pmzilla-lab/oarcrew oarcrew
    cd oarcrew
    git log -1 --format=%H -- VERSION
    python3.15 -I tools/install_version.py <40-character commit> --into "$HOME/oarcrew-versions"

`git log -1 --format=%H -- VERSION` shows the 40-character commit of the most recent version of the clone. The installed version is the folder `<versions folder>/<commit>`, here `$HOME/oarcrew-versions/<commit>`: it is this folder that the rest of this page calls `<version>`. Its files are read-only.

An installed version has no `.git`: to install another one with the tool of an installed version, name the repository (your clone, up to date) with `--from`. The tool applies the Git settings of that repository, filters included: name a repository of your own.

    python3.15 -I <version>/tools/install_version.py <40-character commit> --into "$HOME/oarcrew-versions" --from <clone>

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
- `timeout`: maximum duration of each suite, in seconds; mandatory. A suite may carry its own `timeout`, a whole number of seconds, which replaces this one for it. After 10 green runs, `test_runs.py summary` proposes a limit per suite (twice the longest, 60 s at least); nothing is applied.

A suite takes `name`, `folder`, `command` and the optional `timeout` and `needs` (see [below](#before-the-suites)), and nothing else: any other field is refused.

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

Without a name, all the suites start, in series, in the declared order (several at once: `launcher.parallel`, [below](#suites-at-once)). To run only some: `/bin/bash <version>/tools/run_suites.sh unit`. The one option, `--database`, comes first: it keeps the [removed variables](#before-the-suites) and runs one suite at a time.

### 4. Read the result

In a project that has `workshop.version`, the first line says the version of the launcher ([The version that ran](#the-version-that-ran)). Then one line per suite, with its output (the last 30 lines only if it is red), then a summary line. The full output of a red suite is kept when a record is set ([below](#5-the-record-of-the-runs)); without one, the cut output is kept nowhere: to see everything, run the command of the suite again by hand.

    run_suites: 2 asked of 2 declared, 2 shown, 0 red: VERT

| Exit code | Meaning |
|---|---|
| 0 | all the suites asked for are shown and green |
| 1 | all shown, at least one red |
| 2 | nothing run, or incomplete result: setting absent or refused, unknown or repeated name, engine not found, suite not shown, launch check that refuses, lock folder that cannot be used, suite not proven, commit changed during the run or not readable |
| 75 | another full pass holds the place: nothing was started |

The line of a suite says "(shell)" and "1 tests" whatever the language: the launcher counts the command, not its tests. The real number is in the output of the suite. The line "1 green, 0 red" (or "0 green, 1 red", "0 green, 0 red") at the end of that output is added by the launcher: it counts the command, not your tests.

A suite is red if its folder is missing or contains no file, if the command cannot be found or fails, if it exceeds its time limit, or if it exits with 0 without printing anything.

The launcher removes only the variables that you list in [`removed_variables`](#before-the-suites): if your tests touch a database, check before running that it is a test database. It also reads then removes `RUN_SUITES_TRIGGER`, `RUN_SUITES_BRANCH` and `RUN_SUITES_TICKET`, which a caller gives for the record.

### Before the suites

These settings of `launcher` are all optional. A command is one line, run from the root of the project, and has 10 s (a launch check: see `launch_check_seconds`). A wrong value exits 2 before anything starts.

| Setting | Value | When absent |
|---|---|---|
| `needs` | `{"<name>": "<command>"}`: code 0 means present. A suite names what it needs in its field `needs`, a list of these names | no need can be named |
| `launch_checks` | same form: code 0 means the run may start, for example a review mark | nothing is checked at launch |
| `launch_check_seconds` | `{"<name of a launch check>": <whole seconds, 1 or more>}`: the time limit of that check | 10 s for each |
| `data_checks` | a list of names of `launch_checks` that are tried at every launch, named suites included: use it for what protects real data | each launch check is tried only on a full pass or a run for a push |
| `user_gestures` | same form: code 0 means no gesture of the user will be needed after this pass | nothing is announced |
| `removed_variables` | a list of names of environment variables, absent from every command of the project (checks, needs and suites), unless the run starts with `--database` | none is removed |
| `first_suites` | a list of suite names that run before all the others, one at a time, in the order of this list | no suite is first |
| `heavy_lock` | folder, full path or `~/`, the same for every project of the machine: one full pass at a time (`rhythm.heavy_computations` places, 1 by default). `~/` follows the `HOME` of the run; `push_workshop.py`, which runs the suites with a throwaway `HOME`, reads it as the home of the account | no lock |
| `overrun_factor` | number above 1: how many times its usual duration a suite may last before it is flagged | 1.5 |

Launch checks and gestures apply to a full pass and to every run made for a push, even of some suites: **the command of your project before a push gives `RUN_SUITES_TRIGGER=push`** (the values are `session`, `push`, `night`, `author`, `check`; another one is refused). The `data_checks` apply to every other run too. A check that does not exit 0 starts no suite; keep the same check in the suite that makes it today. A gesture only announces. A need that is absent sets aside the suites that name it and the others run: without a red, the pass then ends `INCOMPLET`, never green. One start says every refusal, absent need and gesture in one block.

`push_workshop.py` also runs the suites from a temporary copy: for its record, write `launcher.records` as a full path (with `~/` or `folders.workshop` alone under `~/`, the record goes to the throwaway `HOME` and is deleted) and set `launcher.project` (without it, the record is filed under `suites`).

A full pass takes its place after these checks; a launch of named suites takes none. The system frees the place when the launcher stops, even when killed. Each suite says when it starts, with its usual duration (median of its last 10 green runs in the record), and once when it passes it; nothing stops it for that. Limit: that median mixes the serial and the parallel runs. A commit made in the tree during the pass is said, and the pass never ends green; nor does it when, in a Git project, the commit cannot be read at the start or at the end (no `git` program, `.git` gone or a failed reader included); only a copy without Git is not checked. The tests skipped are counted on a line before the summary.

A session may launch the full pass. No suite of a pass may be a reserved command, the kinds being: real database, pinned copy, real data, real ticket tracker, migrations, paid evaluation, project push, write key, machine settings.

### Suites at once

`launcher.parallel` is the number of suites that run at once, a whole number, 1 or more (1 when absent). Above 1, a suite that must not overlap another sets `"serial": true` (`false` when absent): it runs alone, after the others, in the declared order. The `first_suites` run before everything, one at a time. At 1, every suite already runs alone and in the declared order, so `serial` changes nothing. Lines are still shown in the declared order, the first suites ahead.

### 5. The record of the runs

Under the count of skipped tests, a pass says each reason with its count, `run_suites: skipped in <suite>: <count> x <reason>`, for the suites whose output is kept and that run through the recorder below or are verbose (`-v`).

When a record is set, the launcher also measures each test file of the unittest suites, with `tools/file_times.py`; without a record, the recorder serves the reasons only. A plain command (an optional `uv run` and its options, python, its options, `-m unittest discover`, arguments; only letters, digits, spaces and `_ . / = - : ,`) is run through it: same tests, output and exit code. Any other command runs as declared; a wrapper that starts unittest itself can use the recorder with one line:

    if [ -r "${TEST_RECORDER:-}" ]; then set -- "$TEST_RECORDER"; else set -- -m unittest; fi
    python3 "$@" discover -s tests/unit

A container needs the recorder and the folder of `TEST_RECORDER_OUT` mounted, and both variables passed. When no result of the recorder comes back, the line of the suite ends with `measured per suite`.

The launcher writes one row for each suite run and one for each pass in a local database, outside any Git tree, through `tools/test_runs.py`: result, duration, cause of a red, failed tests (identifier and type of the exception, never a message). The full outputs of the red suites are kept beside it, readable by you alone. Recording never changes a run: rows that could not be written are counted on a line before the summary, `run_suites: 3 rows not recorded`.

| Setting of `launcher` | Value | When absent |
|---|---|---|
| `records` | folder, full path or `~/`; `"none"` records nothing | `test-runs` in `folders.workshop`; without that either, nothing is recorded |
| `project` | name of the project in the record, without a space | name of the main folder of the repository |
| `red_output_days` | days a red output is kept, 1 or more | 30 |
| `red_output_kb` | size in KiB (1,024 bytes) above which a kept output is cut, 16 or more: its start, its end and its errors stay, and a line gives the number of bytes at each place cut | 1024 |
| `red_outputs_total_kb` | size in KiB the kept outputs may take together, 1 or more: the oldest are removed first, the newest never | no limit on the size |

A suite of `launcher.suites` may set `"keep_output": false` (`true` when absent) when its output may hold sensitive values: nothing of it is shown or kept, and the record holds its result, its times and its counts only. The output still goes to a file of the temporary folder of the run, readable by you alone and removed when the launcher stops; a launcher killed with `kill -9` leaves it there.

To see where the minutes are lost:

    python3.15 -I -B <version>/tools/test_runs.py summary --records <folder> [--project <name>] [--since YYYY-MM-DD]

To decide what to repair, split or stop running, write a page from the record:

    python3.15 -I -B <version>/tools/test_dashboard.py --records <folder> --project <name> [--days 14] [--main main]

You may run it by hand at any time: it writes `dashboard-<project>.html` in the folder of the record, readable by you alone, and replaces the former page. It holds no script and loads nothing. **Never copy it into a ticket or Git.** It exits 0 when the page is written or no run is recorded, 1 when the record cannot be read or the page cannot be written (the former page stays), 2 on a wrong argument.

The page compares the last days (`--days`) with as many days before, once each period holds 10 finished runs and the record covers both. Its words:

- **Lost minutes:** the sum of the durations of the red suite runs. A run left open by a dead launcher is a red of unknown duration.
- **Need:** the ticket of a run, or else its branch. It is a **candidate** when its run was red, never a proven cause.
- **New:** the last run of the suite on the main branch (`--main`), without uncommitted changes, was green or did not have the same failed test. **Already on main:** it did. **Not the code:** passed on a second attempt, machine or interrupted. **Unknown:** nothing to compare with.
- **Run again:** a suite that had already run on the same commit with the same changes.

**Limit:** the check of main that `after_push.py done` starts (`after_push.check` absent or `"each"`) is recorded under the pushed branch and its ticket, not under the main branch. The page does not take it as a run of main: its reds are not counted on main, and a red can show as **Unknown** where it is **New**. Runs of `after_push.py check` are recorded under the main branch.

A project whose own launcher runs its suites writes into the same record: see [Recording test runs from another launcher](#recording-test-runs-from-another-launcher).

## Recording test runs from another launcher

Format 1. For a project whose own launcher runs its suites and wants them in the same record as the engine of Oarcrew. This page is enough: nothing else needs to be read.

**The rule.** Only add the call. Do not change which suites run, their order, their result or the exit code of your launcher. A failed write never fails a run.

### The smallest change: one call after each suite

    status=0
    out=$(mktemp)
    <your suite command, unchanged> > "$out" 2>&1 || status=$?
    cat "$out"
    python3.15 -I -B <version>/tools/test_runs.py record \
      --records <folder> --root <tree> --project <name> --launcher <name> \
      --pass <id> --suite <suite> --result red --code "$status" \
      --started 1798526428 --seconds 73.4 --limit 600 --output "$out" \
      >/dev/null 2>&1 || true

The examples are written for `sh` and `bash`. The first lines, up to `cat`, are only for a launcher that does not already keep the output of a suite in a file; if yours does, give that file and change nothing. Save the suite's exit code before the call and go on using it. Never capture through a pipe: the code would be the pipe's. With a file, the output appears at the end of the suite, not as it goes.

| To replace | By |
|---|---|
| `python3.15` | nothing: the installed tools require this version. If the launcher's `PATH` does not have it, write its full path |
| `<version>` | the installed version: `<versions folder>/<commit>`, where the commit is the line of `workshop.version` at the root of your project and the versions folder is the one given to `install_version.py --into`. It must hold `tools/test_runs.py`: an earlier version does not |
| `<folder>` | the folder the engine writes, as a full path: `launcher.records` of your `workshop.json`; when it is absent, `test-runs` inside `folders.workshop`. If the value is `"none"`, or neither `launcher.records` nor `folders.workshop` is set, do not call |
| `--project <name>` | `launcher.project` of your `workshop.json`; when it is absent, the name of the main folder of the repository, not of a worktree |
| `--result red` | the result your launcher itself gives the suite: `green`, `red` or `timeout` (other values below) |
| `--started`, `--seconds`, `--limit` | the start, the duration and the time limit your launcher knows; leave out those it does not, except `--seconds` |
| `--launcher <name>` | a name you choose for your launcher, always the same |
| `<suite>` | the name your settings give to the suite, always the same |
| `<id>` | one identifier per launch, for example the start time and the process number: `20261231-140502-4711` |

**Before you hide the output of the call, run it once by hand without `>/dev/null 2>&1 || true`** and read `recorded: <number>`. Hidden, a wrong path or interpreter records nothing and says nothing.

The command exits 0 whatever happens to the record. It prints one line: `recorded: <number>` or `not recorded: <reason>`. It waits 5 s at most for a busy file, 5 s at most for each Git call, and stops by itself after 20 s in all. It writes only in the folder given by `--records`. `|| true` covers the one case the tool cannot: the tool or the interpreter is missing.

**Give `--output`.** It is how the cause is found: the tool reads the unittest text in it, even when unittest ran behind a script or in a container, as long as that script lets the text through.

### Better: open the pass and close it

Two more calls make a pass visible to the others while it runs, and give its result. They are the same command without `--suite`; `...` stands for `python3.15 -I -B <version>/tools/test_runs.py record --records <folder> --root <tree> --project <name> --launcher <name> --pass <id>`:

    ... --open --pid $$ --trigger night >/dev/null 2>&1 || true
    ... --result green --seconds 2710 >/dev/null 2>&1 || true

To see a suite cut by a brutal stop, open it too. Here the printed line is needed: keep it, do not send it to `/dev/null`.

    line=$(... --suite <suite> --open --pid $$ 2>/dev/null) || true
    case $line in "recorded: "*) run="--run ${line#recorded: }" ;; *) run="" ;; esac
    ... --suite <suite> $run --result red --code "$status" --seconds 73.4 --output "$out" >/dev/null 2>&1 || true

If the opening was not recorded, `$run` is empty and the last call writes the whole row.

### The row of the pass

The first recorded call that carries a new `--pass` creates it, whatever that call is. Give `--root`, `--project` and `--launcher` on every call: the first recorded one is kept, the repeats are ignored, so a lost call loses nothing else. A pass that you never close has result "unknown". It reads "interrupted" only if it was opened with `--pid`, never closed, and that process is gone.

### Arguments

| Argument | Value | Needed |
|---|---|---|
| `--records` | full path of the folder of the record, outside any Git tree | always |
| `--pass` | your identifier of the launch, the same for all its suites, never used again; letters, digits, `_`, `-`, `.` | always |
| `--root` | full path of the tree tested: commit, branch and changes are read there | always |
| `--project`, `--launcher` | names, without a space | always |
| `--kind` | `full` or `named` (some suites only) | no |
| `--suite` | name of the suite; without it, the call is about the pass | for a suite |
| `--open` | the run starts now; no result | no |
| `--pid` | process of your launcher | with `--open` |
| `--run` | number given at the opening | to close an opened suite |
| `--result` | suite: `green`, `red`, `timeout`, `interrupted`, `not-proven`; pass: `green`, `red`, `incomplete`, `refused`, `interrupted` | unless `--open` |
| `--code` | exit code of the suite | no |
| `--started` | start, whole seconds since 1970; without it, now minus `--seconds` | no |
| `--seconds` | duration, with a point | with a result |
| `--limit`, `--parallel` | time limit in seconds; number of suites at once | no |
| `--silent` | seconds without output before a timeout | no |
| `--file-times` | full path of the file the recorder of test files wrote (`TEST_RECORDER_OUT`). Gives the time of each test file, the interpreter and, at a timeout, the test in progress | no |
| `--output` | file that holds the full output of the suite. Read for the cause, the failed tests and the counts; copied only when the suite is red | no, but without it most causes are `unknown` |
| `--trigger` | `session`, `push`, `night`, `author`, `check` | no |
| `--ticket`, `--branch` | ticket; branch when the tree is on none | no |
| `--waited` | on a call about the pass, seconds it waited for its place before starting; 0 when it did not wait. Only for a launcher that has a lock | no |
| `--not-recorded` | on the closing of a pass, rows you know were lost | no |
| `--refused-by` | with `--result refused` on a call about the pass, name of a launch check that refused, for example the missing review mark; letters, digits, `_`, `-`, `.`; repeat it for each. Only in a version that has the launch checks: an earlier one records nothing and says so | no |
| `--red-output-days` | days a red output is kept, 1 or more; 30 without it. Give `launcher.red_output_days` of your settings when it is set | no |
| `--red-output-kb` | size L in KiB above which the copy of a red output is cut, 16 or more; 1024 without it. The copy keeps the first quarter and the last three quarters of L, and the errors between them (failing-test blocks of unittest, Python tracebacks) up to L more, each shortened when they are larger; a line `[test_runs: N bytes cut]` marks each gap. The file of `--output` is not changed, and the cause, the failed tests and the counts are read in the whole of it. Give `launcher.red_output_kb` of your settings when it is set | no |
| `--red-outputs-total-kb` | size in KiB the kept outputs may take together, 1 or more; no limit without it. The oldest are removed first, the newest never. Give `launcher.red_outputs_total_kb` of your settings when it is set | no |
| `--counts-only` | the file of `--output` is read for the cause and the counts only: no copy is kept, no failed test nor test in progress is recorded | no |

What is not given reads "unknown". An unknown argument or a wrong value records nothing and says which one.

### Fields

An empty field reads "unknown". Times are in UTC, durations in seconds.

**`pass`**: `id`, `project`, `launcher`, `kind`, `trigger`, `ticket`, `branch`, `commit_id`, `changes` (`none`, or a fingerprint of what differs from the commit), `sandbox` (`yes` or unknown), `pid`, `pid_started`, `started`, `seconds`, `result`, `not_recorded`, `waited_seconds` (wait for a place, not counted in `seconds`).

**`suite_run`**: `id`, `pass_id`, `suite`, `attempt`, `pid`, `pid_started`, `started`, `seconds`, `result` (`green`, `red`, `not-proven`), `cause`, `cause_before`, `code`, `time_limit`, `parallel`, `tests`, `skipped`, `silent_seconds`, `test_in_progress`, `test_seconds`, `interpreter`, `measured` (`suite`, `file`), `other_passes`, `load_start`, `load_end`, `cores`, `output_file`.

**`failing_test`**: `suite_run_id`, `test` (identifier, without the parameters of a subtest), `exception` (its type). Never the message.

**`refused_check`**: `pass_id`, `name`: one row per launch check that refused the pass. A pass `refused` without such a row was refused for another reason, such as a place already taken.

**`file_time`**: `suite_run_id`, `file`, `tests`, `seconds`, `result` (`ok`, `fail`).

`timeout` and `interrupted` are stored as `red` with that cause; the argument `not-proven` is stored under the same spelling. Causes: `assertion`, `error`, `timeout`, `interrupted`, `prerequisite`, `second_attempt`, `machine`, `unknown`. The tool works the cause out; a launcher never gives it. Limit: `machine` does not tell a serial run from a parallel one, and runs of both kinds are compared as they are.

`attempt` is 1 plus the earlier runs of the same suite, project, commit and changes. When a later attempt is green, the earlier reds become `second_attempt` and `cause_before` keeps what was there.

A failed test is read only in unittest's own form: a line of `=`, then `FAIL:` or `ERROR:` with a name and an identifier in brackets, in an output that also holds a `Ran N tests` line. A log line that starts with `ERROR:` is not one.

### What is known for each kind of suite

| Suite | From the output | Stays unknown |
|---|---|---|
| unittest, plain or behind a script that shows its output | cause, failed tests, number of tests and of skipped tests; with `-v`, the test in progress at a timeout | time per file |
| any command that prints `N passed, M failed, K skipped` | numbers of tests | cause, failed tests |
| any other command | nothing | cause, tests |
| script that fails before its first test | nothing: `tests` is unknown | cause |

Result, duration, exit code and timeout are known for all. Time per file is known when the tests run through the recorder, `<version>/tools/file_times.py`: set `TEST_RECORDER` to its full path and `TEST_RECORDER_OUT` to a new file for the suite, start unittest as `python3 "$TEST_RECORDER" discover ...`, then give `--file-times "$TEST_RECORDER_OUT"`. A line `stopped<TAB><seconds since 1970>` that your launcher appends at a timeout also gives the time spent in the test in progress.

### What is promised

- Within format 1, no argument, field or value above is renamed, removed or given another meaning. Fields and arguments may be added.
- The number of the format is in the file. A tool older than the file writes nothing and says `not recorded: later format`.
- Several launchers may write at the same time.
- Read with `test_runs.py summary --records <folder> [--project <name>] [--since YYYY-MM-DD]`, or read-only with any SQLite reader. Never write to the file yourself.

### Confidentiality

The record and the outputs stay on the machine, readable by the user alone, and are never copied into a report, a ticket or Git. A kept output is not filtered: if a suite can print a secret or real data, give `--counts-only` with its `--output` (no copy, no failed test, no test in progress), or do not give `--output` at all.

**Deletion.** The first recorded call of each new `--pass` deletes, in the whole folder, the kept outputs older than its `--red-output-days`. You have nothing to schedule. The rows stay. When two launchers give different ages, the shorter one wins. If nobody records any more, nothing is deleted: remove the folder `outputs/` by hand. `--red-outputs-total-kb` limits the size instead: it counts the kept outputs of the whole folder, so with a record shared by two projects, the limit of one deletes the copies of the other, its newest included. Only the copies the tool wrote are counted and deleted by size.

### To check once in place

1. A green, a red and a timeout each give one row with the right result; a red unittest behind a script gives its failed test.
2. With `--records` on a folder that cannot be written, and with the tool absent, the pass gives the same output and the same exit code as before.
3. The list of suites, their order, the exit code of each suite and that of the launcher are those of before.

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
| `note_has_name(text)` | `True` or `False`; raises an error when it cannot judge, a missing, unreadable or empty list of names included |

Module absent, unreadable or incomplete: code 78. A stop of the module or an answer outside this contract: code 1, never "free".

    python3 -I tools/pilot.py freeze --check

## The component watch

Copy `composants.py` and its lock into `tools/`, and write `tools/components_project.py` (model: `tests/components/invented_components_project.py`):

| Names | Type |
|---|---|
| `INVENTORY`, `GUIDE`, `NODE_VERSION_FILE`, `NODE_COMPONENT`, `NODE_LABEL`, `NPM_ROOT`, `SKILLS_FOLDER`, `EXTERNAL_MODULE`, `TEST_LAUNCHER`, `CI_IMAGE_FILE`, `INSTALL_SCRIPT`, `INSTALL_PREREQUISITES`, `VARIABLES_PREFIX`, `TODAY_VARIABLE`, `USER_AGENT` | non-empty text |
| `NPM_WORKSPACES`, `MODULE_SCRIPTS` | tuple of texts |
| `LIBRARY_MODEL`, `SORTING_MODEL` | tuple of two texts: a file and the name of its constant |
| `PRIVATE_TOOLS` | set of texts |
| `data_folder(env)` | function that returns the path of the data folder |

One name is optional: `COMPOSE_FILES`, a tuple of one or more paths relative to the root, without `..` and without duplicate, for example `("compose.yml", "deploy/compose.test.yml")`. These are the compose files read; without it, `docker-compose.yml` alone. With it, the noted version and digest of a file count for its own images only, `--verify` reports one image with different tags in two files, `--verify` and `check` name an image that its `pinned_in` file does not declare, a file listed twice is read once, and a listed file that is missing or unreadable is named: `inventory` exits with code 1, `check` with code 2 without any request.

A place that names an absent file is ignored or reported, except a path listed in `COMPOSE_FILES` (above). Without the `GUIDE` file, the procedures are not checked: `inventory` says so, and `inventory --verify` fails. Module absent or wrong: code 2.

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
| `pinned_in` | `lock files`, `.python-version`, the value of `NODE_VERSION_FILE`, `<NPM_ROOT>/package.json`, `<NPM_ROOT>/package-lock.json`, `docker-compose.yml`, `bmod.toml`, `module.yaml`, `BMAD script header`, `library tool constant`, `sorting configuration`, `CI Dockerfile`, `not pinned`; with `COMPOSE_FILES`, each listed path, and `docker-compose.yml` only if it is listed |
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

Copy `tools/nuit_trunk.py`, `tools/delivery_lead_times.py` and `tools/night_settings.py` into the `tools/` folder of your project, then write `tools/night_settings.json` beside them. For the morning measures and the night file, also copy `tools/author_measures.py`, `tools/night_file.py`, their two message modules, `tools/workshop_settings.py`, `tools/lab_paths.py` (with `tools/hooks/lab_paths.tsv`, see "Saying where your project's folders are") and `tools/messages.py`. Launched from an installed version, which is read-only, they do not find your settings and refuse. The copies keep that mode: after each copy, make them writable (`chmod u+w tools/<file>`), otherwise the copy of the next version fails. Example:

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
    python3 -I tools/author_measures.py bilan --jour 2026-12-10
    python3 -I tools/night_file.py --from "2026-12-10 21:00" --until "2026-12-11 06:00"

### The files read

The locations of `files` are relative: `steps`, `deliveries`, `heavy_proof` and `night_conf` start from the parent of the content folder; `pass_reports`, `push_records` and `push_journal` from the data folder.

| Key | Content |
|---|---|
| `steps` | folder of the steps: `fusions-auto.md`, `launches.tsv` |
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

    python3.15 -I <version>/tools/install_sheets.py <project> --into <new folder>
    python3.15 -I <version>/tools/install_sheets.py <project> --check
    python3.15 -I <version>/tools/install_sheets.py <project> --unset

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

`--into` writes the filled files into a new folder, outside the project: `.claude/` and the common block. Reread them, then copy them into your project; `--into`, `--check` and `--unset` never write in the project. `--check` renders again and compares byte by byte with the files of the project: a correction is made in the template or in the setting, never in the laid sheet. Your own sheets are neither touched nor reported.

| Code | Meaning |
|---|---|
| 0 | render written in full; with `--check`, files identical to the render; with `--unset`, the optional settings not filled, one per line, nothing written |
| 1 | `--check`: list of the files that differ or are missing |
| 2 | usage, or output folder already there or inside the project |
| 3 | read or write impossible |
| 78 | settings or templates refused: all the faults at once, nothing written; or a Python other than 3.15 |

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
| `folders.data` | folder of the local data, the one your push envelope reads; the review records go to its subfolder `revue-poussee/`. Begin it with `~/`, without a space |
| `folders.security_method` | folder of the quarantined copy of the security audit method that Argus reads |
| `folders.local` | local folder of the project, relative, without a space; with five optional settings, the only ones admitted in a list of tools |
| `project.application` | name and folder of the application |
| `project.workshop_label` | name of the workshop in the work queue |
| `project.variable_prefix` | prefix of the environment variables |
| `project.agent_tag` | tag between brackets at the head of the description of the agent sheets |

The values fit on one line, without quote, backtick, `$`, `\`, angle bracket, brace or pattern character. A document is a path relative to the root, without `..`, to an existing file that is not a link. A folder is relative or begins with `~/`; it never goes through `.claude`, `.git` or `tools`, whatever the case. The signal is never in a home folder written out. `project.*`: unaccented letters, digits, `_`, `-`.

Security audit: Argus's sheet asks for a full copy of [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) at commit `ff8913c`, kept in quarantine and never run; set its folder in `folders.security_method`. The installed `security-audit` skill does not replace it: without the copy, Argus gives no favourable opinion on security.

A mandatory setting that is missing stops the render; an optional one does not, and nothing warns you. List the optional settings that are not filled before you use the sheets:

    python3.15 -I <version>/tools/install_sheets.py <project> --unset

Limit: a sheet removed from the templates by a new version stays in your project; the tool deletes nothing and does not report it.

Limit: `folders.local` accepts a code folder other than `tools` (`tests`, for example); the right to write bears only on its `audit/` subfolder. Give it a hidden folder, such as `.workshop`. `workshop.json` carries this right and the sandbox signal: reread each of its changes.

If a key or the rules file is missing, the agent stops, says the path searched or the absent key, and the session carries on with its queue. An absent signal file is not a fault: it means "no sandbox".

### The documents the settings name

Each `documents.*` path must be an existing file, and the sheets cite sections of your project's `CLAUDE.md`. Oarcrew delivers a model of each, and of `workshop.json`. From an empty Git repository to an install that `--check` accepts, with `<project>` the folder of your project and `<version>` the installed version:

    cd <project>
    python3.15 -I <version>/tools/install_sheets.py . --lay settings
    python3.15 -I <version>/tools/install_sheets.py . --lay documents
    basename <version> > workshop.version
    printf '.workshop/\n' >> .gitignore
    python3.15 -I <version>/tools/install_sheets.py . --into ../rendered-sheets
    cp -Rn ../rendered-sheets/. .
    python3.15 -I <version>/tools/install_sheets.py . --check
    python3.15 -I <version>/tools/install_sheets.py . --lay instructions

Run it in a terminal. `../rendered-sheets` must not exist yet; reread what it holds before you copy it. `cp -n` overwrites nothing. In a Claude Code session the last command writes nothing, ends with code 4 and prints the command to run in a terminal: `CLAUDE.md` is your own gesture, and everything else is already done.

On a project that exists already, ask first what is missing, including the cited sections your files lack; it writes nothing:

    python3.15 -I <version>/tools/install_sheets.py <project> --models

| Command | Writes | Codes |
|---|---|---|
| `--models` | nothing | 0 nothing missing, 1 a file or a cited section is missing, or a document is a link, a folder or outside the project |
| `--lay settings` | `workshop.json`, if absent | 0 |
| `--lay documents` | the missing documents that your settings name | 0 |
| `--lay instructions` | `CLAUDE.md`, and `<application>/CLAUDE.md` when that folder exists, each if absent | 0, or 4 inside a session |

Each also answers 2 (usage, or project folder absent), 3 (read or write impossible; files already laid stay and a second run finishes) or 78 (settings or a place refused, or a Python other than 3.15; nothing written). A file, folder or link that already bears a name is never touched. A missing document is not laid into `.claude`, `.git` or `tools`, under the name of an instruction file, outside a `.md` name, behind a linked folder, or at the same path as another missing document. A refused `--into`, `--check` or `--unset` says "a model exists" on the line of a missing mandatory document; for your own checks of `/audit` (`documents.audit_checks`), your measures (`documents.step_medians`) and `CLAUDE.md`, only `--models` and this page say so.

The laid documents are models: adapt them to your project. They belong to you, and a new version never updates them. A project that kept the short orchestration file of version 2.0.2 replaces it by hand with the model (`--models` names the sections it lacks). The process rules describe guards that a new project does not have: without a push envelope held by Janus (`tools.push_envelope`), no session pushes (except through the publication command of rule B1, which serves the private workshop repository and refuses a public one) and the push is your own gesture.

Scripts stay optional: no model is delivered for the `tools.*` settings. Without them, a convenience step is skipped, a control that needs one counts as not passed, and `/next`, `/start`, `/batch` and `/close` stop and name what is missing.

No model of `openspec/config.yaml` is delivered yet. Four texts cite it, and none of them stops when it is absent:

- `ada` misses the project's rules on language, confidentiality and behaviour, and marks what she cannot trace as a gap;
- `spec-assembly` keeps the names of the sections to write, not the rules on their content or the forms of cases;
- `penelope` cannot walk the forms of cases of a spec validated earlier and not yet coded (writing tests from scenarios does not change);
- `spec-critique` keeps the objections written in the skill, but its two checks of the author's domain and of the forms of cases have no source.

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
| `tools.route_check` | script | returns the reserved part of a laying (see "Separating a laying") |
| `tools.edition_rules` | document | rules of what is published |
| `tools.added_guards` | document | guards added, with their dates |
| `tools.push_envelope` | program | the only way to push |
| `tools.test_database_envelope` | program | tests against a throwaway database |
| `tools.image_envelope` | program | builds the container image |
| `documents.audit_checks` | document | your own checks of `/audit` |
| `documents.step_medians` | document | your measures for the skill `estimation` (see below) |
| `limits.reserved_commands` | list | commands the user alone runs, each a program name and optional words |
| `limits.reserved_actions` | list | other actions reserved to the user, in a few words each |
| `limits.closed_paths` | list | content folders and paths that the commands and Ada never read |
| `limits.audit_closed_paths` | list | folders that `/audit` never reads, in addition |
| `limits.audit_readable_files` | list | the only files of these folders that `/audit` may read |
| `limits.structure_only_files` | list | files that Ada describes by structure, never by value |
| `limits.protective_suites` | list, or `"none"` | suites run at every push; `"none"`: nothing to protect; none named: the control counts as not passed |
| `limits.masking_threshold` | list | one number, 5 or more, under which a displayed figure is masked |
| `documents.demo_journey` | list | the demo journey test that receives the step of each product feature |
| `documents.readme_sections` | list | the sections of your README |
| `limits.required_settings` | list | names (`section.key`) of the optional settings your project cannot do without |

`documents.step_medians` names one Markdown document of your own, with two tables filled from your measures. The skill `estimation` holds the method and no value; without the document, every computing time and the capacity of a release are `unknown`. The values below are invented.

| Type of subject | Step | Median (min) | Measures | Window ends |
|---|---|---|---|---|
| feature | run | 10 | 12 | 2030-01-07 |
| feature | pass | 40 | 7 | 2030-01-07 |
| feature | review | 15 | 9 | 2030-01-07 |

A step is `run`, `pass` or `review`; the types of subject are yours. A median covers 7 days, and its row is no longer used when the window ended more than 7 days ago.

| Release | Computing time (min) | Tickets | Steps without a measure |
|---|---|---|---|
| v1.1.0 | 240 | 4 | 0 |
| v1.2.0 | 300 | 5 | 0 |

Published releases only, oldest first. The time is the sum, over the tickets delivered in the release, of the measured durations of their runs, passes and reviews; a shared pass counts in each of its tickets. Gestures and waiting are left out.

`limits.protective_suites` takes one of two forms. With suites to protect, their names:

```json
{"limits": {"protective_suites": ["access_guard", "export_guard"]}}
```

They run at every push, in full. With nothing to protect, the declaration:

```json
{"limits": {"protective_suites": "none"}}
```

No protective suite is then required and this control passes; the guards, the suites of the selector and the escapes floor run as before. A missing or empty list is not a declaration: the control counts as not passed, so Janus does not push. Only the user chooses `"none"`: no session or agent writes it, or has it written, without that choice.

A setting you list in `limits.required_settings` makes the install fail when it is missing or empty: `install_sheets.py` then stops with code 78, with `--into`, `--check` or `--unset`, and writes nothing. Left out, nothing is required. A `limits.protective_suites` of `"none"` passes only while the list does not name it; named there, it is refused (code 78). The list may name optional settings only, and `--unset` never lists the list itself.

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

### The user's settings

Five optional settings of `workshop.json`, in the sections `user` and `rhythm`. Each has a default. They fill no mark of a sheet: the session reads them where a sheet, a command, a skill or a rule cites the key, and `--unset` never lists them. The install only checks their form: a wrong value or an unknown key in these two sections is refused (code 78, nothing written).

| Key | Value | Default | What it sets |
|---|---|---|---|
| `user.language` | a language code, such as `en` or `fr` | none: answers follow the language of the request, files are in English | language of the answers, the report and the file of questions |
| `rhythm.slot_end` | `HH:MM` | none: the two workshop subjects are counted per day | end of the workshop slot (rule W32) |
| `rhythm.last_push` | `HH:MM` | none | hour of the last push (rule C1) |
| `rhythm.quiet_hours` | `HH:MM-HH:MM` | none: the measure AUTH-4 is not measured | hours in which pushed branches are counted |
| `rhythm.heavy_computations` | a whole number, 1 or more | 1 | heavy computations at once (rule C1); a lock of your own tools prevails |

```json
{"user": {"language": "fr"}, "rhythm": {"slot_end": "12:00", "last_push": "18:00", "quiet_hours": "22:00-07:00", "heavy_computations": 1}}
```

These hours are invented. The publication tool has its own `quiet_hours`, in its own settings file.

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

The number of the marker is not enough to recognise a block: "BLOC-GESTE v3" and "BLOC-PIEGE-FIN v2" designate different blocks depending on the version of the workshop (with or without these checks), and a block of the same number copied from elsewhere may not have them. Compare the block with that of the template of your version; the simulation does it for zsh gestures, not for end scripts.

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

Optional `settings_assemble.minimum_rules` of `workshop.json` (a whole number of 1 or more): `--check` exits with 1 when the assembly holds fewer rules. A project that lays `tests/settings_assemble/test_installed_settings.py` must set it: that test requires it wherever `.claude/` exists; the clone's command below leaves that test out.

`--write` writes the file: run it yourself, not a session. `--list` needs `guard_marks`; `--check` and `--write` do not. Codes: 0 identical or written; 1 different, or fewer rules than the minimum; 2 usage or refusal (including an absent or wrong setting), nothing is written.

## The life of a ticket

`ticket_life.py` moves a ticket as the work goes: the scripts that open a worktree, push or finish a green pass call it, and commands cover the rest. It knows no ticket service: your project provides one command that reads the tickets and one that writes one. It has eight statuses: Backlog, To do, Spec, Code, Review, Waiting, Delivered, Dropped.

Its settings are the section `ticket_life` of `workshop.json`, with `after_push.main_ref` (see the block under [The end of a push](#the-end-of-a-push)). Commands are lists of words, run without a shell from the main folder of the project.

| Setting | Default | What it is |
|---|---|---|
| `read_command` | none, needed | prints the tickets as JSON: the fields of the queue export ([queue](queue.md)), plus `rank`, `expected`, `comments`, `reopened_at`, `status_changed_at`, and the releases with `title`, `current`, `published` (an empty list if the project has none); returns only the comments written by the account that `write_command` uses, text unchanged: with another account, marks are not found again and comments are written twice |
| `write_command` | none, needed | receives one JSON object on its input: the ticket `number` and only the fields to set (`status`, `state`, `rank`, `expected`, `release`, `comment`); exit 0 means all were kept; it must fill no other field by itself; when it makes several calls, it writes the comment first; it applies the same checks on names and secrets as your ticket tool |
| `text_check` | none, needed for any free text | your check of names and secrets, a list of words; it receives the texts (question, gesture, reason, proof) on its input before any write that carries them, and exit 0 accepts. Exit 1: the text is not accepted. Any other non-zero code, a missing command or no answer in 120 seconds: the check is not available. In either case nothing is written on the ticket, one line says so and the work goes on; the output of the check is discarded. Absent: every write that holds a text is stopped. A project without a check declares `"none"`: the text then goes to the ticket service as it is, unchecked. A project that has a check always declares it, never `"none"`. The reason written in the message of a revert is checked too: if it is refused, the same event played again is refused again, so run `set-aside` on an open ticket, or `reopen` with a clean reason on a closed one |
| `statuses` | the eight names above | names of your tracker, keys `backlog`, `todo`, `spec`, `code`, `review`, `waiting`, `delivered`, `dropped`; each replaced alone, an unknown name is refused. Set `todo` to the status that your queue reader calls startable (`queue.ready`): an opening moves a ticket only from `backlog` or `todo` |
| `comments` | "On main", "Reverted by", "no reason given", "Withdrawn" | texts of the comments, keys `on_main`, `reverted`, `no_reason`, `withdrawn` |
| `key_prefix` | `R-` | prefix of a ticket key |
| `spec_branches` | `["spec/", "chore/spec-"]` | branch prefixes under which a ticket opens in Spec |
| `archive_tag_prefix` | `archive/` | prefix of the tag set on a branch before its worktree is removed |
| `remove_command` | none | removes a worktree (receives the branch as its last argument, the archive tag already set); without it, `git worktree remove`, never forced |
| `log_file` | `ticket-life.log` in the common Git folder | absolute path of the local log; refused when it is in the repository and not ignored by Git, since a question may hold a name |
| `suites_command` | none | your full suites, started after a successful push or by `after_push.py check`: exit 0 all green, 75 another run is going on and nothing was started, 2 or an end by a signal nothing proven, any other code red; return 75 only before starting a suite, never the 75 of a child; they run in a worktree of the pushed commit, without the files that Git ignores |
| `changes_folder` | `openspec/changes` | folder of the open changes, read on `main_ref` |

A separate setting, `worktrees.limit` of `workshop.json` (a whole number, 1 or more; 5 when absent), is the number of worktrees open at once (rule W24 of the [rules](process/rules.md)). The session reads it when it opens a subject; no tool reads it and nothing blocks an opening.

**Events.** `python3 -I tools/ticket_life.py <event>`:

| Event | Run by | Arguments |
|---|---|---|
| `opened` | your script that opens a worktree, once it exists; otherwise the session | `--branch <branch>`, `--ticket <key>` (optional, repeatable) |
| `spec-validated` | the session, after the user's validation | `--ticket <key>` |
| `review-opened`, `review-closed` | the session, around the independent review | `--ticket <key>`; for the second, `--result passed` or `--result fixes` |
| `ask`, `answered` | the session; `ask` also the end of a push, for a gesture of the user | `--ticket <key> --text-file <file>`; `--ticket <key>` |
| `withdraw` | the session, when a question or a gesture has become useless | `--ticket <key> --reason-file <file>`, and `--text-file <question as asked>` when several are open |
| `pushed` | the end of a push | `--branch <branch> --from <commit> --to <commit>` |
| `passed` | the pass, once green | `--commit <commit>` |
| `set-aside` | the session; refused while a question is open | `--ticket <key>` |
| `drop` | the session, after the user's yes; refused while a question is open | `--ticket <key> --reason-file <file>` |
| `reopen`, `close` | the session; `reopen` on a closed ticket, both refused while a question is open | `--ticket <key> --reason-file <file>`; `--ticket <key> --proof-file <file>` |

Called by your script that opens a worktree, `opened` needs no confirmation: `/start` and `/batch` pre-approve that script. The call only changes the status of the ticket and carries no free text, which a test checks. Adding a text to it would need a new decision; every other event keeps its rules.

Texts come from files, never from the command line. A comment is found again by a hidden mark, so an event run again completes what is missing and writes nothing twice. When the tracker does not answer, the tool prints one "not updated" line and the calling script goes on. Exit codes: 0 done, "not updated" included; 1 refused (ticket that waits for the user, open ticket at a reopening, uncommitted work, open sub-ticket, log not writable or not readable, reason of a withdrawal not accepted, setting aside a closed ticket); 2 usage; 3 ticket not read or not written (`reopen` and `close` only; run the same command again); 78 settings refused.

The work of a ticket is found by its key: in the subject of a commit, or on a line `Tickets: R-12, R-15` of its message or of the `proposal.md` of a change. A ticket waits for the user when it is in Waiting or the log holds an open question for it: the green pass does not deliver it, even when the tracker did not take the question, and `set-aside`, `drop`, `reopen` and `close` refuse it until the question is answered or withdrawn. `reopen` refuses an open ticket (`set-aside` returns it to Backlog), except to finish an interrupted reopening; `set-aside` takes no reason, so write it with your ticket tool. A parent is delivered by a pass when all its sub-tickets are closed, one at least Delivered, and no work of its own is left.

Push a revert before you commit its rework. Pushed together on a delivered ticket, they leave it in Backlog: close it with a proof after the green pass. Work taken up again from an archive tag needs at least one new commit, or no pass delivers it.

## What the author launches

Every script handed to the author is a step file made from the template `tools/etapes/modele-geste.zsh`, with its family in its head (`STEP_FAMILY="reserved"`, `"machine"` for frozen copies and settings, `"other"`, or a reserved subject added by `launches.reserved_subjects` of `workshop.json`), and its simulation is green first: a script that is not from the template is refused and not handed over. At each launch by the author in a terminal, the step writes one line in `launches.tsv`, in the steps folder: date, name, family, real or dry run, exit code. Nothing is written in a session or without a terminal. A step file with the former block is refused by the simulation until the block is copied again.

A command given without a step file is recorded by the session as soon as the author says it is done:

    python3 -I tools/author_measures.py record --name <name> --family <family> --code <n> [--dry-run]

Limits: a launch refused with 78 before it starts, or killed outright, leaves no line; no tool sees a script given outside these two ways, so a 0 is worth what this rule is worth.

### Separating a laying

The setting `tools.route_check` of `workshop.json` (optional) names the script of your project that returns the reserved part: it is called with `<base>...<tip> --json`. What it returns goes in the author's grouped gesture, with nothing else except a laying that is not separated. The rest is committed by a session and pushed by your usual envelope, first, and green without the reserved part; one full trial lists all the reds before anything is handed over. Without the setting, or if the script fails, the whole laying goes to the author. A file that is refused on an ordinary word goes to the author's gesture: the check is not changed or worked around, and the line and rule are written on the ticket.

The author receives at most one grouped gesture per version: reserved items, frozen copies and machine settings of that version, with a dry run seen green and a rollback. A changed setting is reviewed first.

## The end of a push

After a successful push, `after_push.py` tells each ticket of the pushed commits what reached `main`, then removes the worktree of the pushed branch (never forced) when no ticket of that branch has work left, after setting the tag `<archive_tag_prefix><branch>` on its tip; the local branch goes with it. A push closes no ticket: the green pass does. With `suites_command`, the full suites then run on the commit of `main_ref`, and `passed` follows only when all are green (see [The check of main](#the-check-of-main)). You need Git, Python 3 and zsh for the push file. The push goes to the branch named by the `main_ref` setting.

    cp <version>/tools/after_push.py <version>/tools/ticket_life.py <version>/tools/workshop_settings.py <version>/tools/test_runs.py tools/
    cp <version>/tools/etapes/corps-poussee.zsh tools/etapes/
    chmod u+w tools/after_push.py tools/ticket_life.py tools/workshop_settings.py tools/test_runs.py tools/etapes/corps-poussee.zsh

Add to `workshop.json` (the commands are invented):

```json
{"after_push": {
   "main_ref": "refs/remotes/origin/main"},
 "ticket_life": {
   "read_command": ["python3", "ci/ticket.py", "read"],
   "write_command": ["python3", "ci/ticket.py", "write"],
   "text_check": ["python3", "ci/check_text.py"]}}
```

`ci/check_text.py` stands for your own check ([`text_check`](#the-life-of-a-ticket)). Without the section `ticket_life`, or without one of its two commands, no ticket is written and one line names the missing setting; the worktree is still removed for the other reasons, with its tag.

- **Push file**: copy `modele-geste.zsh` and replace its line `sortir 0` with the content of `etapes/corps-poussee.zsh`, with the folder (`REPO`), the branch (`BR`), the reviewed commit in 40 characters (`TIP`) and the ticket key (`TICKET`). Only that commit is pushed: a commit added afterwards stays on its branch, and the worktree then stays. Do not take this body into a body with a list of steps (`STEPS`): its traps return "code=0; exit 0", and the interruption of a step played afterwards would end with "code 0 (OK)". `main_ref` must be a branch of a declared remote (`refs/remotes/<remote>/<branch>`), otherwise nothing is pushed.
- **The push is a gesture of the author**: `after_push.py push` refuses inside a session (variable `CLAUDECODE` set, whatever its value), code 1, nothing is pushed. No session pushes, except through the publication command of the private workshop repository, which refuses a public one ([Push Oarcrew from a session](#push-a-reviewed-branch-from-a-session); [orchestration](process/orchestration.md), rule B1 of the [rules](process/rules.md)): it is you who launch the push file.
- **Review**: the simulation checks the review on `BR` and `TIP` with the settings of `simulation_geste` (it compares with the local branch `main`). Without them, it is red.
- **File ready**: `python3 -I tools/after_push.py ready --ticket <key> --step <file>` refuses a file without `BR` or `TIP`, or of another ticket key; otherwise it runs the simulation and, only if it is green, puts the ticket in Waiting (`ask`, with the name of the push file). `simulation_geste.py` is needed beside the tool.
- **After the push**: `done --branch <branch> --ticket <key> --from <commit> --to <commit>` (the body of the push file fills both ends). Nothing is done if `--to` is not in `main_ref`. `--gesture-left` puts `--ticket` in Waiting, with the text of `--gesture-file` if given; in the push file, set `GESTURE_LEFT=1` and `GESTURE_FILE`. A failure gives a warning line and the code stays 0.
- **What already exists**: `worktrees` lists the linked worktrees; `worktrees --remove` removes those that are on a branch, merged into `main_ref`, without modification and carrying at least one commit made on the branch. The others are kept, with the reason.

### The check of main

The check runs `suites_command` on the commit that `main_ref` names at that moment, without a fetch, so one run takes every push made since the last one. It never runs in the push path, and nothing is reverted: a red is corrected forward.

    python3 -I tools/after_push.py check [--wait <minutes>] [--again]
    python3 -I tools/after_push.py state

- **When.** The setting `after_push.check`: `"each"` (when absent), `done` starts the check after each push; `"grouped"`, `done` starts nothing and one `check` takes every push made since. A night task may call `check` in both cases, with `RUN_SUITES_TRIGGER=night` (without it, the trigger is `check`).
- **Codes of `check`.** 0 main is green, 1 main is red, 2 nothing proven (incomplete, interrupted, setting absent, wrong argument), 75 the place is taken. `--wait` tries a taken place again every minute. Without `--again`, no suite starts on the last green commit, whose tickets are told again, nor on the last red one.
- **A red.** The commit is kept in `refs/after-push/last-red`, and each red suite gets one line: its cause and, as candidates, the commits since its last green run in the record of test runs (ten at most), with their ticket keys. A candidate is a commit to look at, not a proof. It needs `test_runs.py` beside `after_push.py`, and a record (`launcher.records`); without them the candidates are the commits since the last green commit.
- **`state`** says whether main is green, red or not checked, since when this machine saw it move without a check, and the last green commit; it runs no suite, uses no network and writes nothing. The program or agent that writes your morning report calls it and reports its lines in your language.

**Linear main.** The setting `after_push.linear_main` (`true` or `false`; off when absent) makes `ready` and `push` refuse, before the simulation or the push, a tip that main cannot take as it is. There are two refusals: main has moved (the tip does not contain `main_ref`), and main is linear (the branch brings a merge commit). Both give the command to run, then review and test the new tip; the tool never replays the branch:

    git rebase <main_ref>

The setting needs `workshop_settings.py` beside `after_push.py`.

Limits: main is read as this machine last saw it; a red run made by another command than `check` is not shown by `state`; a suite that fails at random may give candidates that have nothing to do with it.

A worktree that contains another worktree, or a file ignored by Git (outside `__pycache__/*.pyc`, which Python rewrites), is kept and listed: the removal would delete it. Also kept: a file hidden from `git status` (assume-unchanged, skip-worktree) and a folder that Git cannot read. After a successful push, an interruption during the end does not change the code.

A worktree just created, or only updated, is kept and listed ("no commit of the branch's own"), as is one whose branch reference log is empty or expired. Limit: nothing says whether a session is working in an already merged worktree (lock it with `git worktree lock`, or read the list before `--remove`).

## Switches

A switch keeps an unfinished subject on main, turned off. Declare it in `workshop.json` (invented name; letters, digits, `_` and `-`):

    "switches": {"new-report": "off"}

The code of the subject asks for its switch at its entry point and does nothing when it is off. Copy `tools/workshop_settings.py` into your `tools/` (`chmod u+w` after the copy), then ask from a command, which prints `on` or `off` (code 0), or from Python, which gets `True` or `False`:

    python3 -I tools/workshop_settings.py switch new-report
    workshop_settings.switch(root, "new-report")

A switch is on only with the value `"on"`; absent, or without the section, it is off. Another value, or settings that cannot be read, is an error and never "on": code 2 with the setting named, `SettingsError` in Python. A program in another language calls the command or reads the same key. Tests give their own settings file, so both states are tested. When the subject is finished, its last commit removes the question from the code and the name from `switches`: the section lists what is on main and not finished.

A switch is never a protection: masking, rights, guards and hooks do not read one.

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

## Trying the built edition

`edition_trial.py` shows that a built edition installs into an empty folder and plays its demo. It builds nothing: your pass builds the edition and hands it over. Your project writes the install and demo commands; the tool runs them and writes the result file.

    python3 -I -B <version>/tools/edition_trial.py --root <project> --commit <full commit> --edition <folder> --result <file>

Add to `workshop.json` (the commands are invented):

```json
{"edition_trial": {
   "install": ["./install.sh"],
   "demo": ["python3", "demo.py"],
   "demo_done": "demo: 3 steps played",
   "path": "/usr/bin:/bin",
   "time_limit": 600}}
```

| Key | Meaning |
|---|---|
| `install`, `demo` | commands, lists of words, run without a shell from the root of the copied edition |
| `demo_done` | the exact line the demo prints on its standard output once its last step is played |
| `path` | `PATH` of the commands |
| `time_limit` | seconds, 1 or more, for each command |
| `clean` | optional command that removes what the two others leave outside the folder (a container, for one) |

The edition, `.git` left aside, is copied into a new folder, and the given edition is left as it was. Each command runs with an empty standard input, no terminal, an empty home folder and only the variables `PATH`, `HOME` and `TMPDIR`. A command that needs another variable starts with `env NAME=value`; never a secret. What a command prints is shown once it has ended. At the end, the processes the commands started that are still in their process groups are stopped, `clean` runs if the install was started, and the folder is removed. SIGINT and SIGTERM end the trial the same way and leave no result file.

The demo must print its last line: an exit code 0 alone would accept a demo that played nothing. The last line of the tool gives the verdict and the state of each step, for example `edition_trial: green: install green, demo green`.

| Code | Verdict |
|---|---|
| 0 | green: both commands exit with 0 and the demo printed `demo_done` |
| 1 | red: a command failed or reached the time limit, or the line is missing |
| 2 | wrong argument, or `--result` names an existing file that is not a trial result (it is kept); nothing is run |
| 3 | broken: a command could not be started, `clean` failed or the folder could not be removed after two green steps, the result file could not be written, or the trial was interrupted |
| 4 | wrong setting; nothing is run |

The result file holds `commit`, `edition` (the fingerprint `publish_release.py` computes for that folder) and `verdict` (`green`, `red` or `broken`); it is the file of the trial that the publication reads. A former result is removed before the trial starts; an existing file that is not a trial result is never removed. `--result` is never inside the edition.

**This is not a sandbox.** "Synthetic data only" rests on your commands: a command that names an absolute path or a local database reaches it. The demo starts its own throwaway storage.

To count the trial in a green pass, add a phase to `proof_phases` in `night_settings.json` (`trial`, for one). Your recurring pass calls the tool, writes in its report `phase trial : verte` on code 0 and `phase trial : rouge` otherwise, and carries a code other than 0 into its own code (see "The night tools").

## Push a reviewed branch from a session

`tools/push_workshop.py` pushes one reviewed commit of a branch to `main` of a private repository from a session, then moves the local `main` forward, fast-forward only. Nothing is ever forced, moved or deleted, and no tag, release page or installed version is made. It serves any project: it runs from a folder that the author lays, and every value comes from the settings of that folder and from the project's `workshop.json`. It needs Python 3.15. **It works only once the author has enabled it.** It does not protect against a malicious session, which runs under the same account.

A session has these forms, with a full commit of 40 characters; there is no limit per day:

    python3.15 -I -B <folder>/push_workshop.py <full commit>
    python3.15 -I -B <folder>/push_workshop.py --check <full commit>

`--check` runs every check, the suites included, and a push rehearsal, says what would happen to the local `main`, and changes nothing on the remote. As long as the log of the folder carries no successful `--check` or earlier push, a push is refused. A second call on a commit that `main` already holds pushes nothing and does only what is missing; when the log of the folder says that it pushed the commit, a red `main` is not looked at.

| Code | Meaning |
|---|---|
| 0 | `main` holds the commit and the local `main` is on it (with `--check`: every check passed, nothing pushed) |
| 75 | another full run holds the place: no suite was started |
| 94, 95, 96, 97 | push refused, condition missing, argument, fingerprint or tool: nothing pushed |
| 98 | `main` possibly pushed, to be checked; nothing later is tried |
| 99 | `main` pushed, the local `main` is missing: call again |

### What a push does, in order

1. **Before the suites.** A passing review names the commit ([the review](#the-review)); the log is readable; it is not a quiet hour and `free_command`, when set, returns 0. The commit is on a local branch other than `main`, and the worktree of that branch has no modified or staged tracked file (neither is asked of a commit that the remote `main` already holds).
2. **Which suites** ([below](#which-suites-a-push-runs)), then the refusal checks of the project, then the suites, on a fresh copy of the commit: only what Git tracks is there, `HOME` and `TMPDIR` are throwaway, `PATH` is `suite_path`, `PUSH_BASE` and `refs/push/base` name the reviewed base. A red, an incomplete result or a run over `suites_time_limit` pushes nothing.
3. **After the suites**, on another fresh copy: when `main` or the commit holds `VERSION`, it is the number of the newest entry of `docs/versions.md` ([the version](#the-version-a-release-carries)); the commit holds the `required_files`; the reviewed base is the remote `main` and an ancestor of the commit; the range holds no merge commit, no author or committer address other than `masked_address`, no refused commit and no commit whose review did not pass; the [protected changes](#changes-that-need-argus) have their review; every test the range loosens (`tools/loosened_tests.py`) is named in a review of the commit; `scan_command` finds no name or secret; the repository is proven private.
4. **The push.** A copy of the remote `main` is saved as a bundle in `copies_folder` and read back. The remote `main` is read again, the push goes through the `pre-push` hook of the folder, and `main` is read back.
5. **After the push**: `after_push_command`, when set, once for the commit, from `workshop_repository`, with the branch and the commit as its last two arguments. Its failure is a warning and changes no code. Then the local `main` of `workshop_repository` moves forward, with the hooks of that folder.

Besides `main`, the remote may hold only branches `version-<number>` known to `workshop_repository`, annotated tags `v<x.y.z>` of the form the command recomputes, on the commit or an ancestor of it whose `VERSION` is the tag name, and the tags of `admitted_tags` that `workshop_repository` holds on the same object. Anything else makes it refuse (code 95), and the message names the reference.

### Laying the command

The author does it, outside a session, from a published version; the folder must not exist:

    python3.15 -I -B tools/push_install.py lay <folder> --settings reglages.json --suites workshop.json --hook pre-push --known-hosts known_hosts --control <each file of the search tool and of free_command>
    python3.15 -I -B tools/push_install.py activate <folder> --review revue.md

`lay` copies the command and its modules into the folder, with your settings, a copy of your `workshop.json`, your `pre-push` hook (it has access to the key agent: keep it self-sufficient, running no file of the pushed commit) and the pinned host keys, and records the fingerprint of every file: a changed or added file is refused (code 97). `activate` asks for a passing review that names the commit of the repository whose files are the installed ones. To change a setting, lay a new folder, activate it and run `--check`.

No repository, path or command has a default. Settings of the folder:

| Setting | Content |
|---|---|
| `active` | `false` at laying; `activate` sets it to `true` |
| `remote_url`, `anonymous_url`, `control_url` | SSH address of the repository; the same repository, same host, in `https://`, whose anonymous reading must be refused for lack of access; that of a public repository, which must succeed |
| `workshop_repository`, `reviews_folder`, `copies_folder` | clone the commit comes from, whose local `main` is moved forward; folder of the reviews; folder of the copies before push, outside the repository |
| `masked_address`, `refused_commits` | only admitted address; list of refused commits ("label identifier", full identifier), `[]` for none |
| `keychain_service` | Keychain entry, which contains the private key encoded in base64 |
| `suite_path`, `suites_time_limit` | `PATH` of the suites; time limit of a call of the launcher, in seconds |
| `scan_command`, `scan_environment` | command that searches for names and secrets (it receives `<commit> --repo <folder> --json`) and its variables. Each element is a simple option (`-I`, `--strict`) or an absolute, real path (no link), named by `--control` |
| `programs` | absolute paths of `git`, `security`, `ssh`, `ssh_agent`, `ssh_add` (and `gh`, `ssh_keygen` for the key script) |
| `required_suites` | optional: path, in the repository, of a file of `main` that names one suite per line, run at every push |
| `floor` | optional: `{"list": "<path>", "tool": "<path>"}`, both read on `main` (see below) |
| `selector` | optional: a `/bin/sh` command that names the suites of the change (see below) |
| `guide_section` | optional: title of a section of `docs/setup.md` whose commands are suites too (see below) |
| `protected_files` | optional: paths added to the built-in list of files that need Argus; a folder covers all it holds |
| `required_files` | optional list of files the commit must hold |
| `after_push_command` | optional list: an absolute program and its first arguments |
| `command_time_limit` | optional, seconds, for the selector, the floor tool, each refusal check, the database commands and `after_push_command`; without it, `suites_time_limit` |
| `quiet_hours` | optional, `{"from": "HH:MM", "to": "HH:MM"}`: nothing is pushed then |
| `free_command` | optional command that returns 0 when the machine is free; fingerprinted like `scan_command`. Absent: "machine not checked" |
| `admitted_tags` | optional: tags admitted on the remote, of any name (a release or not), `{"v1.0.0": "<full identifier>"}`, the identifier given by `git rev-parse refs/tags/v1.0.0` (annotated tag: the tag object). The command compares the declared object, not its commit, and a tag made by hand needs this declaration even on the right commit: before declaring it, check that the commit `git rev-parse 'v1.0.0^{commit}'` gives is the pushed one. A change requires a new laying in a new folder, then `activate` and `--check` |

### The settings of the project

The suites and the protections come from `workshop.json`. The launcher settings are those of the laid copy, or of the commit when the laid copy cannot be read; suites and `needs` declared by the commit are added or replace those of the same name, and its `first_suites` wins. The data protections (`launch_checks`, `data_checks`, `removed_variables`, `launch_check_seconds`) and the section `push` are read in the `workshop.json` of the reviewed base, or in the laid copy when `main` tracks none: a branch cannot remove them. Only the suites of `push.database_pass` are those of `main` and of the commit together.

For its record of the runs, write `launcher.records` as a full path and set `launcher.project`; `launcher.heavy_lock` may begin with `~/`: the push reads it as the home of the account.

```json
{"push": {
  "refusal_checks": {"dates": {"command": "sh ci/check_dates.sh", "files": ["ci/check_dates.sh"], "returns_to_user": 3}},
  "database_pass": {"suites": ["stored"], "start": "sh ci/db_up.sh", "stop": "sh ci/db_down.sh"}
}}
```

- `refusal_checks`: before the selector and any suite, each `command` runs in a folder that holds only its `files`, as they are on the reviewed base, with `PUSH_COPY` naming the copy of the commit. Any code other than 0, or a time limit passed, refuses the push and shows the last lines; the code of `returns_to_user` says that a gesture of yours is needed.
- `database_pass`: the picked suites it names run after the others, with `run_suites.sh --database`, so one at a time and with the `removed_variables` kept. `start` runs before (what it leaves running stays) and `stop` after, even on a red. A skipped test in that pass refuses the push.

### Which suites a push runs

The suites named by these rules, all added together:

- `launcher.first_suites`.
- `required_suites`: every name of the file of `main`, and any other suite declared on the same folder.
- `floor`: the names that `floor.tool`, a Python script of `main` run in the copy, prints among those of `floor.list`. When that cannot be computed (no tool, a failure, no name, a name outside the list), the whole list runs.
- `selector`, run in the copy: one declared suite name per line, with code 0 or 3. Any other code, a time limit passed, no name or a name that is not declared: every suite runs.
- Without `selector`, the suites the range touches: those whose folder holds a changed file, or holds a file that names it (its path or bare name, as a whole file name). The suites that run anyway are counted by their folder only. A changed file that no suite covers, or an unreadable range: every suite runs. A suite without a folder always runs.
- `guide_section` adds one suite per indented command of that section of `docs/setup.md` that is not declared word for word; each command names its folder under `tests/`.

A list of `main` (`required_suites`, `floor.list`) that is absent, empty, unreadable or names an undeclared suite refuses the push.

**A red `main`.** The command reads the references of [the check of main](#the-check-of-main) in `workshop_repository`, and its record of runs. The red verdicts read are the checks recorded as `check` or `night`, and, on the commit of the red reference, the one of `after_push.py done`. They are read again just before the push, which is refused if they name a suite that was not played. When `main` is red, its red suites are added and must be green in this push: the push that repairs passes, any other is refused ("main is red"). When the red suites are not known, every suite runs; a red suite that is not declared refuses. When `workshop_repository` sets `ticket_life.suites_command` and no check has given a verdict, the push is refused: run `after_push.py check`. For a project whose suites are the commands of its guide, that command can be `python3.15 -I -B tools/guide_suites.py`, which plays the section "Test Oarcrew itself" in the worktree of the checked commit, with the other launcher settings of the main clone.

### The review

The command reads every `.md` file of `reviews_folder`. A line passes in this form only, with both commits in full:

    revue : <name> ; sha=<commit> ; base=<remote main> ; verdict=passe ; bloquants=0

Any other "revue : " line that names this commit, even shortened or as `sommet=`, blocks it, and so does a base that is not the remote `main`. A session can write the review: the command proves that it names the right commit, not its author.

#### Changes that need Argus

A line with `reviewer=Argus` at its end is needed when the range removes or changes a refusal check or the database pass of the `push` section (adding one stays free), and when it changes a protected file (`.claude/`, `tools/hooks/`, `tools/etapes/`, the tools of the push, publication, test launch, names check, sheet install, settings assembly and script simulation with their tests, or `protected_files`), a file or folder that the command of a data check or of a refusal check names (a module in its dotted form included), `launcher.launch_checks`, `data_checks` or `removed_variables`; when it makes `required_suites` or `floor.list` shorter; or when a command leaves `guide_section`. When no tracked file or folder can be read from one of those commands, every range needs it.

### A local trial

For trials only, never by default: `remote_url` is the absolute path of a bare repository of the same machine. Lay with `--local-trial`, and call with it:

    python3.15 -I -B tools/push_install.py lay <folder> --local-trial --settings reglages.json --suites workshop.json --hook pre-push --known-hosts known_hosts --control <each file of the search tool and of free_command>
    python3.15 -I -B <folder>/push_workshop.py --check --local-trial <full commit>

No key is read and no private repository is proven; every other check applies, and the folder is activated like any other. Without the option a local path is refused; with it, an SSH address is refused, and so is any other form of remote.

### The access

**The key** of the repository is read from the Keychain after the suites are over, handed to a private `ssh-agent` for 600 s at most, loaded only to read the remote and to push, and the agent is stopped on every exit. One exception: a commit that is on no branch, or not committed, makes the command read the remote before the suites, to see whether `main` holds it already.

**Creating it.** The key is created once by the author, in their Terminal, never in a session. `--other` is the SSH address of another existing repository on the same host, which the key must not open: the script checks with your `gh` login that it exists, and otherwise stops with nothing created.

    python3 -I -B tools/workshop_key.py --dry-run --settings reglages.json --other <address of another repository> --known-hosts known_hosts
    python3 -I -B tools/workshop_key.py --settings reglages.json --other <address of another repository> --known-hosts known_hosts

The script lists the keys of the repository and stops if one can write. Otherwise it creates one write key for this repository alone, stores it in the Keychain and checks by push rehearsals that it opens this repository and no other; a key that fails is withdrawn, also when the run is interrupted (Ctrl-C, closed terminal, `kill`), and none of these cuts the withdrawal; if the key cannot be seen gone, the script prints the command that removes it. A deny rule on reading it directly is to be laid in the Claude Code settings.

To withdraw the key (leak, end of use), one command; the publication command then pushes nothing:

    gh repo deploy-key delete "$(gh repo deploy-key list --repo <owner>/<repository> --json id,readOnly --jq '.[] | select(.readOnly | not) | .id')" --repo <owner>/<repository>

## The answers on a release

The release notes end with three yes/no questions: I used it; it changed a decision; I would miss it. Each user answers the person who sent the notes, by any means. That person types each answer:

    python3.15 -I -B <version>/tools/release_answers.py <project> <release> [<used> <decision> <miss>]

With three words `yes` or `no`, in the order of the questions, one answer is added; without them, the totals are shown. `<release>` is the name in the notes, 1 to 80 printable characters; the tool does not check that the release exists. Exit codes: 0 added or shown; 2 usage; 3 answers file unreadable or not written; 78 setting missing or refused.

The totals are kept in `release-answers.json`, in the folder of `folders.workshop`, which must exist. It holds four numbers per release and no name, date or comment; nothing is sent. The tool cannot see that a person answers twice. A typing mistake is corrected by hand in the file. Limit: with one answer, or when all agree, the totals show what each person said to anyone who knows who answered.

## The version a release carries

When `main` or the commit holds `VERSION`, `push_workshop.py` refuses (code 95) a commit whose `VERSION` is not the number of the newest entry of `docs/versions.md` (`## Version <number>`, with or without a text in parentheses). `publish_release.py` takes the optional setting `version_file`, a path of the built edition without `..` (for instance `VERSION`): that file must hold the number of the tag, without its `v`. Otherwise, or when the file is absent, `dry-run` ends with code 78 and a sending with code 13, with nothing sent. Without the setting, `dry-run` says that the version file was not checked.

Before anything is sent, `publish` (and `depart`) play the rehearsal again and send nothing unless every pre-push guard is proven to have played: they end with code 78 when a guard of the private or public repository is not verified, with code 15 when a dry push is refused or fails, and with the code of the refusal when the preparation itself is refused. The public copy is checked again after the rehearsal. A version already sent, whose release remains, is not concerned.

## The scheduled departure

Off unless the settings of `publish_release.py` hold the block `departure`. With it, a version of the public edition leaves without the typed "y", and only when all six hold at the moment of the departure:

1. mechanical checks green (the dry run without a gap and with nothing unverified);
2. audit of Argus without blocker on the exact commit;
3. empty-folder trial green, on the edition of that commit;
4. announcement made;
5. delay passed since the announcement;
6. no stop.

One missing: nothing leaves. A record with a written reserve is not announced.

| Setting | Meaning | Default |
|---|---|---|
| `delay_hours` | whole number of hours, 1 or more, between the announcement and the departure | 12 |
| `tell` | `{"command": [...], "time_limit": seconds}`; the command holds `{file}` and returns 0 when the author is reached | none, required in the block |
| `trigger` | `{"read_command", "prepare", "statuses"}`, see "The start by the last delivered ticket" | absent: no automatic start |
| `wait_for_y` | `true` or `false`; `true`: the version is prepared and announced, then waits for `publish` and its "y" | `false`: the version leaves by `depart` |

| Command | Who | Does |
|---|---|---|
| `announce --audit <review file> --trial <result file>` | a session or the author | checks conditions 1 to 3, tells the author, then writes the announcement |
| `stop <tag>` | anyone, at once | writes the stop; no command lifts it |
| `depart` | the scheduled task only (refused in a session and from a terminal) | checks the six conditions, then sends by the code of `publish` |
| `trigger` | a scheduled task only (refused in a session and from a terminal) | once the current release is complete, prepares it and announces it; sends nothing |

Two files. `departures.jsonl`, in `records_folder`, holds the announcements, the stops, the end of each announcement and, for a refusal, the fact that it reached the author, one line per fact; a new laid copy reads the same file. The message given to `tell` is a temporary JSON file: `kind` (`announcement`, `ready`, `refused`, `not_ready` or `stop_too_late`), `tag`, `commit`, `edition`, `notes`, `ships`, `postponed`, `departs_from` (`null` for `ready` and `not_ready`), `stop`, `reasons`, and `publish` (the command to give, for `ready` only). With `trigger`, `departures.jsonl` also holds the preparations started, those that failed and the releases found no longer complete.

The review file of the audit holds one single line `revue : ... ; sommet=<full commit> ; verdict=passe ; bloquants=0` (`sha=` is accepted too), and the registry holds an audit of the four scopes on that commit. The trial result is exactly `{"commit", "edition", "verdict"}`, `edition` being the fingerprint of the record and `verdict` `green`, `red` or `broken`.

An announcement ends when the version leaves, on a red, on a stop, or on a difference with what was announced (commit, edition, notes, release file, record, review, trial result, laid copy, version already published by hand). Any other obstacle (delay, sending hours, network, precondition, absent or slow program, another sending) keeps it open: the author is told and the next run checks everything again.

A refusal that did not reach the author is sent again at each run until `tell` returns 0; it never reopens the announcement. Once the announced commit is public, or may be, the message says so instead of "nothing leaves", and the next run finishes the release, whatever turned red, was stopped or changed in the review and trial since. The release is never made from another text than the announced one: if the notes, the release file or the laid copy changed, the author is told that the version is public and its release is missing, to finish by hand with `publish`.

A stop given once the version is public answers "version already public, stop has no effect", and the author is told the same sentence when `depart` ends the announcement. A public push that is not answered in time is never undone: the version may be public, and the next run reads the public repository, then finishes the release or sends again. A file `depart` cannot write (journal, `departures.jsonl`) sends nothing and is told. In `depart` and `trigger`, a Git call that uses the network is stopped after 120 seconds. For `trigger`, those of the rehearsal included, a dry push stopped that way is "not verified": nothing is written and the next run tries again.

A known limit that is not a red goes in the notes and in a ticket, not in a reserve. The audit, the trial and the announcement are files a session can write: the tool proves that they name the right commit, not who wrote them, and the frozen copy protects against errors, not against a malicious session.

### The start by the last delivered ticket

With `departure.trigger`, a scheduled `trigger` reads the tickets. The current release is complete when each of its tickets, sub-tickets included, is closed as delivered or dropped, one at least delivered. It then prepares the commit of the last green pass (`refs/ticket-life/last-green-pass`, written by `ticket_life.py`) and announces it as `announce` does, once per commit while the release stays complete.

| Key of `trigger` | Meaning |
|---|---|
| `read_command` | list of words that prints the ticket export, in the form `ticket_life.py` reads (issues with `number`, `state`, `status`, `parent`, `milestone`, `reopened_at`; releases with `title`, `current`); 120 seconds at most |
| `prepare` | `{"command", "time_limit"}`; the command holds `{commit}`, `{audit}` and `{trial}`, the last two being the review file and the trial result it writes |
| `statuses` | optional, `{"delivered", "dropped"}`: the names of these statuses in the project ("Delivered" and "Dropped" when left out) |

A preparation that fails is told once; a new green pass, or a release completed again, starts another. An obstacle that passes (network, `tell`) is tried again at the next run. A ticket added (unless dropped) or reopened since the preparation started, even if delivered since, ends the announcement until the commit is public: the message gives ticket numbers, never titles. Once `trigger` has announced a tag, `announce` by hand refuses that tag, whether the announcement is still open or has ended: a line written by hand would lift this hold.

### The "y" kept

With `wait_for_y` at `true`, `depart` sends nothing (code 4) and `trigger` ends the announcement once the version is published, stopped or different from what was announced. For a tag already announced and not yet public, `publish` sends only the announced commit: it refuses, before its question and again after the "y", when that version changed or its release is no longer complete. A stopped version can still be sent by `publish`. A tag never announced is published as without the key. A tag `v<version>` that the private repository (local, remote or both) already holds on exactly the published commit is accepted and never recreated, moved or deleted; on another commit it is refused.

**The project writes itself**: the scheduled tasks that call `depart` and `trigger`, the programs `tell`, `read_command` and `prepare`, the install and demo commands of the trial (`edition_trial.py` runs them and writes its result file), and the lines of its morning report while an announcement is open, before its scheduled time.

**Announcement left open.** Set `publication.laid_copy` in `workshop.json` to the folder of the laid copy (absolute or `~/...`): `{"publication": {"laid_copy": "~/publication-copy"}}`. The morning report then runs `python3.15 -I <version>/tools/open_announcement.py <project>`, which writes nothing. It prints one line and ends with code 1 when an announcement is still open after its scheduled time, the first moment from the announcement plus `delay_hours` that is inside `hours`. It prints nothing (code 0) when there is nothing to show, with `wait_for_y` at `true`, and without the setting. Code 3: the laid copy or `departures.jsonl` cannot be read; code 78: `workshop.json` or the setting is refused.

## The names check

`tools/check_names.py` reads a push, a range of commits, a free text and the published repository with one set of rules for names, identifiers, secrets and identities. A finding is said by its kind and its place, never by its value; what cannot be searched (binary file, submodule, text that is not UTF-8, signature, file embedded as base64) is refused. **Nothing calls it yet.** Before it replaces a check you already have, run both on the same commits: the new one must refuse everything the former one refuses.

The settings are one JSON file kept outside Git; copy `models/names-check.json` and replace every value. All keys are required, and paths are absolute. `labels`, `identifiers`, `workspace_paths`, `secret_variables`, `public_identity`, `tolerated_line`, `forbidden_history` and `other_hooks` also take `"none"`, written on purpose. `python` is a Python that has PyYAML when `labels` is declared. Every section named in `labels` must be in the labels file, even with no entry. `other_hooks` never names the repository's own `pre-push`: `lay` writes that file and keeps the former one aside, so name the file it points to or a copy elsewhere.

The author runs, outside a session: `lay <new folder> --commit <full commit> --settings <file>` (with `--base <full commit>` while there is no state file), then `count`, which records the length of the lists; `accept <public address> <full commit>` sets aside one published finding, `unsearched` lists the labels the rules do not search, and `restore <folder>` puts the former hook back. A change of settings is a new laying in a new folder. The commands `lay` and `restore` act on the repository of the current folder.

A key or a source that is malformed, empty or can never match is refused, for every check and for `count`; it is never ignored:

- **Settings** (`settings: <key>`): a value of another type; a secret variable that is not a bare name, or that ends with `_` with `suffix` at `true`; a branch written with `refs/` or that Git cannot name; a workspace path that is relative, `/` or a pattern; a tolerated file that is not a plain path from the root of the repository, or a sentence of several lines; an identity that no commit can hold (`<`, `>`, a line break, spaces around it); an address with spaces around it.
- **Sources** (the kind of the source): a file that is absent, empty, all comments, not UTF-8 or UTF-16 without its mark (generic names and common words included); an entry made of invisible characters only; a section of `labels` that is not a list of labels.
- **Counts**: each file of `names` must keep at least half of the entries recorded for it by `count`, whatever the others hold. With several files, a state that holds one number only is refused until `count` is run again.

Written limits:

- A shell default on a declared secret variable is refused whatever it holds (`${VAR:-value}`, `-`, `:=`, `=`; a reference or a placeholder too), and the message names the variable; an empty one (`${VAR:-}`) passes. `${VAR:+value}`, `${VAR+value}` and the array index form `${VAR[0]:-v}` are not refused.
- These entries are admitted without a word: a labels section present but empty beside a full one, an identifier under three characters beside a longer one, a generic name or a common word that meets no label, a comment line. A `#` after a value on the same line belongs to the value.
- A well-formed value that names nothing real (misspelt variable, former folder, branch that no longer exists) is not seen.
- For an agreed author, committer or tagger, identifiers (the case author included) are compared only as written: a person's name written without its accent, with its words in another order or without its hyphen passes there. To have it read in every form, add that name to a file of `names`.
- A hook named in `other_hooks` is not fingerprinted: a change of it is not seen here.
- Editing a line next to an accepted name is refused under the new commit until the name is removed.
- A commit that `--base` sets aside and that is not published is not read by the hook: give a base already published.
- The replay reads branches and tags, not pull request references, nor a commit reachable from none of them.
- A project's ticket tool does not show what its `text_check` prints: a register number in a ticket is seen only when `text` is run directly.
- Run outside a repository, `replay` reads everything and gives its usual code and result, but the base stays (`base unchanged: the current folder is not in a repository`): run it from the repository where the hook is laid.

## Contents

| File | Role | Settings |
|---|---|---|
| `tools/check_names.py` | check of names and secrets on a push, a range, a text and the published repository (see "The names check") | its laid `names-check.json`, model `models/names-check.json` |
| `tools/spec_drift.py` | drift check of the OpenSpec MODIFIED blocks | none |
| `tools/install_sheets.py` | filling and checking of the sheets, commands and skills templates (see "The sheet settings") | `workshop.json` at the root of the project |
| `tools/install_version.py` | extraction of a version into a folder of its own name | versions folder: argument `--into`, never a default value; repository: argument `--from`, otherwise the one that holds the tool |
| `tools/edition_trial.py` | installs a built edition into a new empty folder, plays its demo and writes the result file (see "Trying the built edition") | section `edition_trial` of `workshop.json` |
| `tools/publish_release.py`, `tools/release_install.py` | records a proven pass and the reviews of one commit, plays a dry run, then publishes, by hand or by a scheduled departure (see "The scheduled departure"); `release_install.py` lays the frozen copy it runs from, a gesture of the author refused in a session (see the header of each file) | the file given by `--settings`, laid as `settings.json` beside the copy |
| `tools/release_answers.py` | adds the three yes/no answers of one user to the totals of a release, or shows them (see "The answers on a release") | `folders.workshop` in `workshop.json` |
| `tools/open_announcement.py` | one line when a publication announcement is still open after its scheduled time, read only (see "The scheduled departure"); `publish_release.py` and `workshop_settings.py` beside it | `publication.laid_copy` in `workshop.json` |
| `tools/queue_check.py` | check of the queue (order and composition of the releases) against an export of the tickets, read only (see `docs/queue.md`) | section `queue` of `workshop.json` |
| `tools/run_suites.sh` | small launcher: runs, in series or several at once, the suites declared in `workshop.json` (see "Run your project's tests") | section `launcher` of `workshop.json` |
| `tools/file_times.py` | the recorder of test files: runs `unittest discover` and writes the time of each file; `run_suites.sh` uses it, a wrapper may (see "Run your project's tests") | the variable `TEST_RECORDER_OUT` |
| `tools/test_runs.py` | the record of the test runs: one row per suite run and per pass, kept outputs of the reds, summary of the lost minutes (see "Run your project's tests") | `record` and `summary` take everything as arguments |
| `tools/test_dashboard.py` | one HTML page from the record of test runs: reds, causes, candidate needs, runs again and slowest tests (see "Run your project's tests") | everything as arguments |
| `tools/workshop_settings.py` | reading of a setting of `workshop.json` and of the list of suites (read by `run_suites.sh`); command `switch` (see [Switches](#switches)) | `workshop.json` at the root of the tree processed |
| `tools/lab_paths.py`, `tools/lab_paths.sh` | the folders and local files of a project, in Python and in bash or zsh; the modules open no local file (see "Saying where your project's folders are") | `hooks/lab_paths.tsv`, beside the two modules, written by the project; no default value |
| `tools/relais_session.py` | relay from one session to the next: reminder when the context fills up, writing then resuming of a relay | `hooks/session_relay.json` and `hooks/lab_paths.tsv`, beside the tool (see "The session relay") |
| `tools/pilot.py`, `tools/pilot_messages.py` | state of the worktrees, freeze during the finishing of a branch, handover notes, pending gestures | `pilot_project.py`, beside the tool, written by the project (see "The pilot") |
| `tools/composants.py`, `tools/composants.py.lock` | component watch: inventory and published versions, installing nothing | `components_project.py`, beside the tool, written by the project (see "The component watch") |
| `tools/messages.py` | message catalogues by language, fallback to French, check of their consistency (Python module; the `--language` option of `add_language_option` offers only `fr` and `en`) | none; catalogues supplied by the caller |
| `tools/yaml_strict.py` | reading of a YAML text that refuses a key written twice in one same block, with both line numbers (requires PyYAML) | name of the file to cite in the message, as an argument (`YAML` otherwise) |
| `tools/return_code_pattern.py` | search for shell tests that pass on the wrong exit code | name of the test function, as an argument |
| `tools/nuit_trunk.py` | night of the trunk: day and deadline of a night, counts of red suites, morning lines (see "The night tools") | `night_settings.json`, beside the tool |
| `tools/delivery_lead_times.py` | lead time of a change, from the merge of its spec to the merge of its code, read in Git (Python module) | `night_settings.json` (`code_branches`) |
| `tools/author_measures.py`, `tools/author_measures_messages.py` | morning measures: scripts launched by the author on a day and spec → production lead time, with a log of the measured merges | `night_settings.json` (time zone, end of the night, steps folder, prefixes); `hooks/lab_paths.tsv` |
| `tools/night_file.py`, `tools/night_file_messages.py` | night file in Markdown, read only: merges, proofs, deliveries, measures, lead times, night of the trunk, push path | `night_settings.json`; `hooks/lab_paths.tsv`; the companion module `echappements` of the project, and `backlog` if there is one |
| `tools/night_settings.py` | reading and checking of `night_settings.json` (Python module) | `night_settings.json`, beside the module, written by the project; no default value |
| `tools/simulation_geste.py`, `tools/etapes/modele-geste.zsh`, `tools/etapes/modele-piege-fin.sh` | dry run of a gesture and templates of the step files (see "Simulating a gesture and assembling the settings") | section `simulation_geste` of `workshop.json` |
| `tools/settings_assemble.py` | assembly and list of the Claude Code deny rules | section `settings_assemble` of `workshop.json` (`guard_marks` for `--list`, `minimum_rules` for `--check`) |
| `tools/container_cleanup.py` | cleaning of the container machine: throwaway containers and images of the CI and the tests, build cache; list only without `--apply`, no volume (settings described at the head of the file) | section `container_cleanup` of `workshop.json` |
| `tools/suite_search.py` | search for the suites a change calls for (path or name, families, learned links, imports) and the heavy suites to defer (Python module) | all values through `configure()`, from an entry written by the project; no default value (list at the head of the module) |
| `tools/third_party_skill_check.py` | read-only, offline check of a third-party skill: same files and same fingerprints as the tree of the upstream commit given by `git ls-tree -r`, in quarantine (`--quarantine`) then installed (`--skill-path`, `--installed`); set-aside files written in `set-aside.tsv`; codes 0 identical, 1 gap, 2 unusable reference or wrong usage; no file of the skill is run (quarantine folder described at the head of the tool). After an installation, the check is made on a fresh extraction of the commit (clone or `git archive`): a green on the folder that has just been copied proves nothing about the commit. `adapted.tsv` is read only with `--installer` (skill laid by an installer); a green names the files of the skill set aside and each adapted file | none |
| `tools/suite_engine.sh` | engine that runs the test suites, loaded by a launcher (used by `run_suites.sh`) | `ENGINE_*` variables, `RETRAIT` list and `TACHES` (at least 1), set by the launcher; a suite that ran no test is red; a Python discovery suite runs through your `tools/file_times.py` when it has one (see [below](#per-file-test-durations)); the two groups of `ENGINE_COUNT_LINE` give numbers of 9 digits at most |
| `tools/push_workshop.py`, `tools/push_install.py` | push of a reviewed commit of a branch to `main` from a session, then the local `main`, and laying of the command by the author (see "Push a reviewed branch from a session") | `settings.json` and `workshop.json` of the laid folder, and the `workshop.json` of the repository; no default repository |
| `tools/guide_suites.py` | plays the commands of the section "Test Oarcrew itself" of this guide, for the check of main of a project that lists its suites there | `workshop.json` of the main clone (section `launcher`) |
| `tools/workshop_key.py` | the author lists the keys, creates and checks the one write key of that repository; refused in a session | the file given by `--settings` |
| `tools/loosened_tests.py` | before a publication, lists the tests that accept what they refused between two commits, are gone, or whose code or helper changed; with the review file, fails on one the review does not name | its arguments: `REPO BASE TIP [REVIEW]` |
| `tools/tickets_export.py` | writes every ticket of the project's tracker to one file, through the project's own commands, and checks it by counting (see "Exporting the tickets") | section `tickets_export` of `workshop.json` |
| `tools/ticket_life.py` | moves a ticket as the work goes: status, comment, closing, through the project's own commands (see "The life of a ticket") | sections `ticket_life` and `after_push` of `workshop.json` |

### Per-file test durations

The engine can ask a recorder of your project, `tools/file_times.py`, how long each test file takes. It uses the recorder when `python3 -m tools.file_times --help`, run from the project root, exits 0 within 10 s; otherwise plain unittest runs. A named-test run always keeps plain unittest.

The recorder must:

1. Accept `python -m tools.file_times discover [-v] -s <folder>` and run that discovery, with the output and the exit code of `python -m unittest discover`. It is started as a module from the project root, so the tests see the same import path.
2. Read the variable `RUN_ALL_FILE_TIMES_OUT` (the file to write) and remove it from the environment before the tests start.
3. Append one line per test file as soon as that file ends, so that a suite cut at its time limit keeps them: `file<TAB>tests<TAB>seconds<TAB>ok|fail`. A line without four fields is dropped.

A recorder that answers `--help` and then fails at the run leaves the suite red: it is not run again without it. The engine appends the lines, after the run identifier and the suite name, to `RUN_ALL_FILE_DURATIONS` (by default `file_durations.tsv` beside the durations file of the launcher). This recorder of yours serves the Python discovery suites of a launcher that loads the engine; `run_suites.sh` declares commands, never such a suite, and uses the delivered `tools/file_times.py` (see [above](#5-the-record-of-the-runs)).

The tests are under `tests/`. `tests/example_project/` runs each tool of an installed version on a small fictitious bike rental project. The specs of `tests/spec_drift/oracle/` are fictitious: they serve as trial data.

## Tools usable only as a copy

These tools read their settings beside them (or in the tree that holds them), not in the project from which they are launched: launched from the installed version, they do not see your settings. Copy them into your project.

| Tool | What it reads beside it |
|---|---|
| `simulation_geste.py` | `workshop.json` of the tree that holds it |
| `after_push.py`, called by `etapes/corps-poussee.zsh` | `workshop.json` of the tree that holds it |
| `ticket_life.py`, with `after_push.py` and `workshop_settings.py` beside it | `workshop.json` of the tree that holds it |
| `tickets_export.py` | the `workshop.json` of the tree that holds it |
| `lab_paths.py`, `lab_paths.sh`, `relais_session.py` | the settings of `hooks/` |
| `pilot.py`, `composants.py` | the project's settings module |
| `night_settings.py`, and `nuit_trunk.py`, `delivery_lead_times.py`, `author_measures.py`, `night_file.py` which read it | `night_settings.json` |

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
- `install_version.py` compares the extracted files with the commit (names, bytes, execute permission) and refuses with code 3, "content differs from the commit: <file>", if a Git attribute (`.git/info/attributes` of the clone, `.gitattributes` of the commit) or a filter removes or changes one: remove the attribute from the clone, or install from a fresh clone. A version already installed is compared the same way, and refused when it differs.
- The refusal to push of `after_push.py push` in a session rests on the `CLAUDECODE` variable: `env -u CLAUDECODE` gets round it. It is a safeguard against error, not a barrier.

## Test Oarcrew itself (from its clone)

Python standard library, Git, bash (`/bin/bash`), zsh (suites `lab_paths`, `step_simulation` and `example_project`) and `sh`, and the usual Unix commands (`awk`, `basename`, `cat`, `cut`, `date`, `dirname`, `env`, `find`, `grep`, `head`, `ln`, `ls`, `mkdir`, `mkfifo`, `mktemp`, `mv`, `pgrep`, `pkill`, `printenv`, `ps`, `readlink`, `rm`, `sed`, `sleep`, `sort`, `tail`, `tee`, `tr`); neither container nor database. Only `tools/yaml_strict.py`, `tools/composants.py` and the suites `yaml_strict`, `components`, `names_check` and `example_project` require PyYAML: `uv` adds it for the duration of the command (download at the first launch), because `python3.15 -I` does not see a package installed for a single user. Never during a run or a complete pass of the project that uses Oarcrew, on the same machine.

    python3.15 -I -B -m unittest discover -s tests/after_push -q
    python3.15 -I -B -m unittest discover -s tests/ticket_life -q
    python3.15 -I -B -m unittest discover -s tests/delivery_lead_times -q
    python3.15 -I -B -m unittest discover -s tests/night_file -q
    python3.15 -I -B -m unittest discover -s tests/install_sheets -q
    python3.15 -I -B -m unittest discover -s tests/generic_texts -q
    python3.15 -I -B -m unittest discover -s tests/document_models -q
    python3.15 -I -m unittest discover -s tests/install_version -q
    python3.15 -I -B -m unittest discover -s tests/lab_paths -q
    python3.15 -I -B -m unittest discover -s tests/author_measures -q
    python3.15 -I -m unittest discover -s tests/messages -q
    python3.15 -I -B -m unittest discover -s tests/night_settings -q
    python3.15 -I -B -m unittest discover -s tests/night_trunk -q
    python3.15 -I -W ignore -m unittest discover -s tests/pilot -q
    python3.15 -I -m unittest discover -s tests/session_relay -q
    uv run --with pyyaml==6.0.5 python -I -B -m unittest discover -s tests/components -q
    python3.15 -I -B -m unittest discover -s tests/publish_release -q
    python3.15 -I -B -m unittest discover -s tests/edition_trial -q
    python3.15 -I -B -m unittest discover -s tests/loosened_tests -q
    python3.15 -I -B -m unittest discover -s tests/push_workshop -q
    python3.15 -I -B -m unittest discover -s tests/queue_check -q
    python3.15 -I -B -m unittest discover -s tests/open_announcement -q
    python3.15 -I -B -m unittest discover -s tests/release_answers -q
    python3.15 -I -B -m unittest discover -s tests/tickets_export -q
    python3.15 -I -m unittest discover -s tests/run_suites -q
    python3.15 -I -B -m unittest discover -s tests/test_runs -q
    python3.15 -I -B -m unittest discover -s tests/test_dashboard -q
    python3.15 -I -B -m unittest discover -s tests/file_times -q
    python3.15 -I -m unittest discover -s tests/spec_drift -q
    python3.15 -I -B -m unittest discover -s tests/third_party_skill_check -q
    python3.15 -I -B -m unittest discover -s tests/version_line -q
    python3.15 -I -m unittest discover -s tests/workshop_settings -q
    python3.15 -I -B -m unittest discover -s tests/container_cleanup -q
    python3.15 -m unittest discover -s tests/return_code_pattern -q
    python3.15 -m unittest discover -s tests/suite_engine -q
    python3.15 -I -B -m unittest discover -s tests/suite_search -q
    uv run --with pyyaml==6.0.5 python -I -B -m unittest discover -s tests/yaml_strict -q
    uv run --with pyyaml==6.0.5 python -I -B -m unittest discover -s tests/names_check -q
    python3.15 -I -B -m unittest discover -s tests/step_simulation -k test_step_simulation. -k .Declarations. -k .Requetes. -k .ControleAgents. -k .ControleRevue. -k .ControleMotDePasse. -k .ControleRequete. -k .Planifier. -k .Conclure. -k .EchoMasque. -k .MasqueEtenduModele. -k .ValeursModele. -k .ArretModele. -k .BlocModele. -k .TemplateTest. -k .SimulationBloc.test_un_ -k .SimulationBloc.test_le_bloc -k .SimulationBloc.test_redefinition -k .SimulationBloc.test_sortir -k .Refusals. -k .Uses. -k .Blanks. -k .Code. -k .Header. -k .Simulated. -k test_steps_folder. -k test_lost_journal. -k test_step_list. -k test_admitted_forms. -k test_main_writes. -k test_launch_log. -q
    python3.15 -I -B -m unittest discover -s tests/settings_assemble -k .Assemblage. -k .ModeWrite. -k .ModeCheck. -k .Refus. -k .Marks. -k .MissingReader. -q
    bash tests/fin_piege/test_fin_piege.sh
    bash tests/fin_piege/test_dossier_etapes.sh
    uv run --with pyyaml==6.0.5 python -I -B -m unittest discover -s tests/example_project -q
