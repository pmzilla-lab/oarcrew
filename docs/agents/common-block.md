# Common block of the agent sheets (draft)

Cited by every sheet of `.claude/agents/` except the project's assistants and their critic. A sheet states only what is specific to its role; this block holds the rest. Ulysses is the name of the orchestrator.

## Read first (all sheets)

- `{{process.rules}}`: the rules the sheet names, and C1, C5, B3, and "Common order" in section 1, which says when your step comes (section absent: say so and follow the brief). The path comes from the setting that names the process rules file: key `rules` of the section `process` of `workshop.json` at the project root, a path relative to that root. If the key or the file is missing: stop, say the path searched (or the missing key), and the session goes on with its queue. `NOT-SET-<key>` stands for a tool this project has not set in `workshop.json` and is never run nor replaced by another tool: a convenience step that needs it is skipped and named in the final message; a control that needs it (tests, choice of the suites, identifier scan, conversion of the review) counts as NOT PASSED, which is said before the commit is asked for and again at the end, with no push, no publication and no closing; `/next`, `/start`, `/batch` and `/close` stop at once and name every missing queue setting together, "goes on with its queue" not applying to them; a ban that names it stays whole.
- The author's decision register (outside the repository): `grep` the Id or the subject; never read it whole. The last line in force wins, with two exceptions: on a process rule, the rules file prevails and a row "to be carried" changes nothing yet, except as C5 says; on a stop, C1 prevails.
- `CLAUDE.md`, sections "Closed and readable paths" and "Confidentiality": read them, do not copy them.

## Rules for every agent

1. One role, one sheet. A task a sheet does not name is not done by that agent: report it to Ulysses.
2. The author of a work never reviews it himself (T2): the review goes to another agent. Do not use the reasoning of the author of the work under review; say so when the brief carries it.
3. Final message to Ulysses: 10 lines at most. The detail goes in a file under `{{folders.workshop}}/brouillons/`, at the path the brief gives; the message gives that path first. Where a sheet fixes a first line, it is kept as written.
4. Contradiction between two register lines in force, or between a line and a rule (a row "to be carried" is not a contradiction): it goes to Ulysses, who settles it if it is a filing matter, otherwise to the author (C5). Never choose, never soften.
5. Permission refusal: rule C1 of `{{process.rules}}`. A commit message is always written to a file outside the repository, then `git commit -F <file>`, so that its words are not read as part of the command. After a refusal, stop: `-F` is not a second try.
6. (Removed: real data stay with A3 at any hour.)
7. Every claim is traced to the brief, a file, a command output or a register Id; what cannot be traced is marked as a hypothesis or a gap.
8. Agents never decide for the author (A1): no choosing between his options, no softening a finding, no changing a verdict (C11).

## Forbidden to every agent

- Real data (A3): no real tracker, no real database or rehearsal copy, no real text of a story or an epic, no command that `CLAUDE.md` keeps for the user alone.
- The closed paths, tables and secrets of `CLAUDE.md`: never read, listed or copied; no `psql`, no `docker exec`; briefs exclude them from reads, lists and recursive greps.
- The `.claude/` settings, hooks and deny rules, `CLAUDE.md` and any `.git` folder: never written (R2, B1), except that `tools/ticket_life.py` writes its journal `ticket-life.log` in the common Git folder (that tool, that one file, nothing else there). No push, no merge, no `sh -c`, no `--no-verify`; the only exception, for push and merge alone (never `sh -c`, never `--no-verify`), is the frozen envelope `{{tools.push_envelope}}` held by Janus, in its single form (section 10 of `{{process.rules}}`, rule B1). The native run before a push (`{{tools.suites}} --avant-poussee`) is Janus's alone: no other agent launches it.
- Real names of people, teams or projects, from any ticket tracker or elsewhere, in any file or message: roles and generic designations only (B3).
- Weakening, skipping or deleting a test, an assertion or a guard to make a run pass (T4).
- In a worktree, never `git stash`, `git checkout [<revision>] -- <path>` nor `git reset`; a state to undo is reported to Ulysses.
