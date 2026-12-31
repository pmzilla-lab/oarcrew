---
description: Shows the parallel sessions (worktrees, branches, features, state, finish lock, handoff notes) and what needs the user; launches nothing
argument-hint: ""
allowed-tools: Bash(uv run tools/pilot.py status:*), Bash(uv run tools/pilot.py freeze --check:*)
---

Show the state of the parallel sessions.

Language: this command is written in English; serve the user in the language of `user.language` (`workshop.json`); when it is absent, answer in the language of the request and write files in English. Translate the labels of the tool's lines for display; branches, commands and paths stay as they are.

This command reads and presents. It never launches, finishes, removes or writes anything.

If the key `process.rules` or its file `{{process.rules}}` is missing: stop, say the path searched (or the missing key), and the session goes on with its queue. `NOT-SET-<key>` stands for a tool this project has not set in `workshop.json` and is never run nor replaced by another tool: a convenience step that needs it is skipped and named in the final message; a control that needs it (tests, choice of the suites, identifier scan, conversion of the review) counts as NOT PASSED, which is said before the commit is asked for and again at the end, with no push, no publication and no closing; `/next`, `/start`, `/batch` and `/close` stop at once and name every missing queue setting together, "goes on with its queue" not applying to them; a ban that names it stays whole.

## 1. Read

1. Run `uv run tools/pilot.py status`. The tool prints English lines (add `--language fr` only when `user.language` is `fr` or the user asks for that output): a header with the number of worktrees, one line per worktree with the fields folder, branch, link (`R-<n>`, `change <name>` and its feature, or a dash), state, commits ahead of and behind `main`, age of the last commit, `busy` / `free` / `unknown` (a process has its current folder there, none, or the listing is impossible), `merged, to remove`, and the one-line handoff note; then the workspace line, the finish lock line and the run tree line.
2. If the status exits 3, say the command runs inside a clone of the repository and stop.
3. When the user asks whether tests or commits may run now, run `uv run tools/pilot.py freeze --check` (exit 0 free, exit 4 a finish is running) and say which.
4. Run `uv run tools/pilot.py gestes` (read-only; it is not pre-approved, so the user approves it at the permission prompt) and show the pending gestures it prints after the worktree lines; on exit 9 (the gesture queue file is missing, unreadable or has no pending section), say so in one line and go on.

## 2. Present

Show a table in the user's language, one row per worktree, then the finish lock and the run tree. Flag, in a short list under the table, only what needs the user:

- a worktree with modified files whose session has ended (no process in it, last commit old);
- a branch merged into `main` whose worktree is still there ("merged, to remove"): the user removes it;
- a stale finish lock ("stale lock"): the next finishing script takes it over, nothing to do by hand;
- a worktree `busy` while the user wants to finish it: the user closes the session first;
- a worktree whose note says it is ready.

For a worktree whose note says it is ready, give its finishing route by the rules R1 to R3 of `{{process.rules}}`: the branch is handed to Janus (local run before the push, the review of Argus first for a sensitive path, then `{{tools.push_envelope}}`); a branch that touches `.claude/` or a `CLAUDE.md` waits for the author's gesture (route R2, code 92). Only one finish runs at a time: when the finish lock line shows a finish running, say so and give no second finishing command.

## 3. Notes

A note is set with `uv run tools/pilot.py note <branch> "<text>"` and cleared with `--clear`. Propose a note only when the user asks for one, show the exact command, and run it only after the user's yes (it is not pre-approved: the user approves it at the permission prompt). The tool refuses sensitive names, personal identifiers and ticket keys; never write one in a note.

## Never

- Push or merge (rule B1 of `{{process.rules}}`): the push of `main` is Janus's, through the frozen envelopes.
- Write a note without the user's yes, or read a note's file directly (the status shows it).
- Commit, merge, or push; use `--no-verify` or the owner bypass variable (`{{project.variable_prefix}}_SKIP_GREEN_CHECK`).
- Remove a worktree or a branch, or touch the finish lock.
- Write to GitHub, with `{{tools.tracker}}` or any `gh` command.
- Launch a session or `claude`, or open a Terminal.
- Launch anything reserved to the user: the list is `CLAUDE.md`, "Commands the user alone runs", which prevails over this reminder; among them any launch against the real tracker, the database scripts and the others of that list, and by name: {{limits.reserved_commands}}; also any calculation with the database as source (`--source db`) and any database client (`psql`, `docker exec`).
- Read the content folders or closed paths of the project ({{limits.closed_paths}}; `CLAUDE.md`, "Closed and readable paths").
- Write a person's, team's or project's name in your answer.
