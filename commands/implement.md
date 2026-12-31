---
description: Implements an OpenSpec change task by task on its own branch (tests first, one commit per group, no push, no merge)
argument-hint: "<change name>"
model: sonnet
allowed-tools: Read, Grep, Glob, Edit, Write, Agent, Bash(git status:*), Bash(git diff:*), Bash(git log:*), Bash(git branch:*), Bash(git add:*), Bash(ls:*), Bash(openspec list:*), Bash(bash {{tools.suites}}:*), Bash(uv run {{tools.identifier_scan}}:*)
---

Implement the OpenSpec change: $ARGUMENTS

Recommended model: frame and specify on Opus, then `/model sonnet` in the same session to execute while the context is useful (the header sets Sonnet).

Language: this command is written in English; serve the user in the language of `user.language` (`workshop.json`); when it is absent, answer in the language of the request and write files in English.

If the key `process.rules` or its file `{{process.rules}}` is missing: stop, say the path searched (or the missing key), and the session goes on with its queue. `NOT-SET-<key>` stands for a tool this project has not set in `workshop.json` and is never run nor replaced by another tool: a convenience step that needs it is skipped and named in the final message; a control that needs it (tests, choice of the suites, identifier scan, conversion of the review) counts as NOT PASSED, which is said before the commit is asked for and again at the end, with no push, no publication and no closing; `/next`, `/start`, `/batch` and `/close` stop at once and name every missing queue setting together, "goes on with its queue" not applying to them; a ban that names it stays whole.

## Start

1. Read `openspec/changes/<change>/` (proposal, design, tasks, delta specs). If the folder does not exist, or the change is archived (it sits under `openspec/changes/archive/`), say so, name the change and write nothing.
   Review point: check that the proposal has the section "{{documents.consumer_section}}" and that the design leaves no business logic only in the formatting of a command's output. If not, say so to the user before the first commit; do not invent the section.
2. If the current branch is `main` in the workspace, refuse: write nothing and change no Status; print, labelled as the user's commands, `bash {{tools.worktree}} feat/<change>` (a branch whose last name segment is the change name), then `cd <worktree folder printed by the script> && claude` and `/implement <change>` in that new session; then stop. Never write or commit on `main`.
3. Follow `tasks.md` in order. Its section "Order, commits and parallel work" decides the commits and what may run in parallel: launch agents in ONE message and only for work on distinct files; edit shared files (installation guide, the shell list of the runner, the settings file) yourself, one group at a time.

## Permanent rules

- Tests first, then code. While working, run only the suites touched, quietly and stopping at the first failure, with the dependencies of `{{tools.suites}}`.
- Before each commit: run `uv run {{tools.identifier_scan}}` on the files you wrote; stage files by name; commit only when the suites touched are green, with `git commit` alone (no `NAME=value` before it). The pre-commit hook keeps only the fast checks (names and secrets, format). Never set `{{project.variable_prefix}}_AFTER_COMMIT`; the variables a commit needs come from the session's environment (worktree script `{{tools.worktree}}`). One commit per coherent unit, with its documentation in the same commit (rule P1 of `{{process.rules}}`).
- If a commit stumbles on a test that needs the network, do not work around it: stop and give the user the exact command to run in their Terminal, without a pipe.
- Tick a task only when the suite it names passes in the current state. A task that names no suite stays unticked, with the short reason given by the user (a user step, a manual check). Never tick on your own judgement. A task is one or more commits, its box ticked in the last one (rule W14 of `{{process.rules}}`).
- When a change is implemented in parallel branches, no group branch modifies openspec/changes/<change>/; the last branch, or a specification branch, ticks the boxes, carries the design amendments and archives the change.
- Roles, never names: write no person's, team's or project's name in any file.

## Stop and hand over to the user (print the command and its purpose, run nothing)

- Any command reserved to the user: the list is `CLAUDE.md`, "Commands the user alone runs", which prevails over this reminder; among them any launch against the real tracker, the database scripts and the others of that list, and by name: {{limits.reserved_commands}}. Also reserved: every other command of that list, any calculation with the database as source (`--source db`), any database client (`psql`, `docker exec`).
- The reserved actions of the project ({{limits.reserved_actions}}); edits of the settings file that the change assigns to the user.
- The paid evaluation set: announce its cost first and run nothing until the user agrees.

## Never

- Push or merge (rule B1 of `{{process.rules}}`): the push of `main` is Janus's, through the frozen envelopes.
- Use `--no-verify` or the owner bypass variable (`{{project.variable_prefix}}_SKIP_GREEN_CHECK`).
- Edit `CLAUDE.md`, unless the change's tasks say so and the evaluation cost was announced and accepted (rules R2 and B6 of `{{process.rules}}`).
- Read the content folders and closed paths of the project ({{limits.closed_paths}}; `CLAUDE.md`, "Closed and readable paths"), the database backups or the journal.

## End

One single final message: tasks ticked by group with their suite, remaining tasks and why, then the finishing route, not run, by rule R2 of `{{process.rules}}`: the branch is handed to Janus (local run before the push, the review of Argus first for a sensitive path, then `{{tools.push_envelope}}`); a branch that touches `.claude/` or a `CLAUDE.md` waits for the author's gesture (route R2, code 92).
