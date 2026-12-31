---
description: Prepares one worktree and one session launch per independent ready feature of a milestone (reads the batch through the queue reader, creates the worktrees after the user's yes, runs no Status command, starts no session)
argument-hint: "<milestone, e.g. v1.4>"
allowed-tools: Bash(uv run --with pyyaml python {{tools.queue_reader}} check:*), Bash(uv run --with pyyaml python {{tools.queue_reader}} batch:*), Bash(bash {{tools.worktree}}:*), Bash(git status:*), Bash(git rev-parse:*)
---

Prepare a batch of the work queue, milestone: $ARGUMENTS

Language: this command is written in English; serve the user in the language of `user.language` (`workshop.json`); when it is absent, answer in the language of the request and write files in English. Translate the enumerated values into that language for display (when it is `fr`: `Ready` is "prêt", `Spec` is "en spécification", `Code` is "en code"); identifiers, branches, commands and paths stay as they are.

This command prepares and stops. It creates worktrees; it runs no Status command (the opening of a worktree moves its ticket, step 3) and never runs a job, a session or a finishing script.

If the key `process.rules` or its file `{{process.rules}}` is missing: stop, say the path searched (or the missing key), and the session goes on with its queue. `NOT-SET-<key>` stands for a tool this project has not set in `workshop.json` and is never run nor replaced by another tool: a convenience step that needs it is skipped and named in the final message; a control that needs it (tests, choice of the suites, identifier scan, conversion of the review) counts as NOT PASSED, which is said before the commit is asked for and again at the end, with no push, no publication and no closing; `/next`, `/start`, `/batch` and `/close` stop at once and name every missing queue setting together, "goes on with its queue" not applying to them; a ban that names it stays whole.

Queue settings: `{{tools.tracker}}`, `{{tools.queue_reader}}`, `{{tools.queue_settings}}`, `{{tools.worktree}}`. If one of them begins with `NOT-SET-`, stop now and name all those that do.

## 1. Read and check (write nothing yet)

1. Without a milestone, ask for one and run nothing else.
2. Run `git rev-parse --abbrev-ref HEAD`. If the branch is not `main`, say that `/batch` runs on `main` only and stop: run neither the reader nor the worktree script, write nothing. Never fetch or pull; if the user needs the latest changes, tell them to bring `main` up to date themselves.
3. Run `git status` and, if the working tree is not clean, list the files and stop.
4. Read the queue first: `uv run {{tools.tracker}} list --sortie <file in the scratchpad folder>`; stop on any non-zero code and report its line. Then run `uv run --with pyyaml python {{tools.queue_reader}} check --issues-json <that file>`. If the queue is invalid, report each problem line and stop.
5. Run `uv run --with pyyaml python {{tools.queue_reader}} batch --milestone <milestone> --issues-json <that file>`. Exit codes: 1 the queue is invalid (report each problem line, stop); 2 usage, an unknown or closed milestone, or a missing milestone (report the line, stop); 5 `GitHub unreachable; a batch needs a live read` (report it and propose nothing: never start from a snapshot). The reader prints its lines prefixed `roadmap : `: header, current release, `retenues`, `écartées`, `fichiers partagés`.
6. Stop, writing nothing, when the reader prints `release courante : aucune` (say that the current-release setting is empty; the user fixes it, you never edit `{{tools.queue_settings}}`) or when no feature is retained.

## 2. Propose, and wait for one yes

Present the result in the user's language: the retained features (identifier, title, method, branch, launch model, session kind `cadrage` = framing or `exécution` = execution, due date), the `fichiers inconnus` flags (their independence is not checked), the shared files with the features that cite them, the features set aside with their reason (common files with another feature, one already in `Spec` or `Code` included, or change not found), and the non-empty conditions, quoted.

Ask one yes. The user may remove features in the answer. A feature with non-empty conditions is started only when the yes confirms them; otherwise drop it from the batch. Nothing is written, no worktree, before the yes; after it, the only ticket write is the one that the opening of a worktree makes.

## 3. Prepare each kept feature, in rank order

For each kept feature, with the branch the reader printed (never a new slug):

1. Run `bash {{tools.worktree}} <branch>`. Keep the folder it prints.
2. Run no Status command. The opening of the worktree moves the ticket to `Spec` (a branch under a prefix of `ticket_life.spec_branches`, such as `chore/spec-r<n>`, or an open change on `main` that names it) or to `Code`: the project's worktree script calls `ticket_life.py opened`; in a project whose script does not, the session launched in the worktree runs it (`/start`, section 2; for framing, the prompt of step 4). No event changes the release.

Failures:

| Event | What you do |
|---|---|
| worktree script exits 4 (folder exists, branch open elsewhere) | set the feature aside, say why, send no GitHub write for it, go on with the next one |
| worktree script exits 2, 3 or 5 | stop the batch; list the worktrees created so far |

Never create two worktrees for one feature.

Validation of a specification, review, question to the user and gesture left to them are recorded by the session of each feature: rule W34 of `{{process.rules}}`.

## GitHub write without an answer

When a `{{tools.tracker}}` command ends with exit code 8 (state unknown): stop the whole batch, show the user the check command the tool printed, and make no further GitHub write until the user has checked. Never say the write was not sent, and never run it again before the check.

## 4. Hand over

One single final message, then one block per started feature:

- the feature (identifier, title), the folder, the branch, the launch model and the session kind;
- the launch command, to type in the Terminal: `cd <folder> && claude --model <alias> "<prompt>"`, and the prompt alone, to paste if needed. Launch model and prompt follow the reader's line: framing (`openspec` without change, branch `chore/spec-r<n>`): `opus` and the framing prompt `First run python3 -I tools/ticket_life.py opened --branch chore/spec-r<n> --ticket R-<n>. Frame R-<n> as an OpenSpec change with the ada agent: proposal (with the line Tickets: R-<n>), design, tasks, delta specs and fiche-decisions.md with an empty decision column; run openspec validate --strict; commit on this branch; do not push.`; execution: the model the reader printed (`sonnet` for an `openspec` feature with a change, the feature's model for `direct-prompt`, `sonnet` when `tbd`) and the prompt `/start R-<n>`;
- the finishing route (`{{documents.orchestration}}`, section 17, and the rules R1 to R3 of `{{process.rules}}`): the branch is handed to Janus (local run before the push, the review of Argus first for a sensitive path, then `{{tools.push_envelope}}`); a branch that touches `.claude/` or a `CLAUDE.md` waits for the author's gesture (route R2, code 92).

Then list the features set aside or dropped and why, and the worktrees left for the user to keep or remove. Never run a launch command or a finishing command.

## Never

- Launch a session or `claude`.
- Open a Terminal.
- Merge, or push.
- Push or merge (rule B1 of `{{process.rules}}`): the push of `main` is Janus's, through the frozen envelopes.
- Remove a worktree or a branch.
- Read or write GitHub other than through `{{tools.tracker}}`, or through the events of `tools/ticket_life.py` that rule W34 of `{{process.rules}}` lists, or with any `gh` command; pre-approve either in a header.
- Set a Status (`Spec` and `Code` come from the opening of the worktree and from the validation of the specification, never from a Status command of this session, and never `Ready`); change a rank, an estimate, a model, a dependency, a condition or a milestone; edit `{{tools.queue_settings}}`.
- Start a feature the reader did not retain, or one the user removed.
- Use `--no-verify` or the owner bypass variable (`{{project.variable_prefix}}_SKIP_GREEN_CHECK`).
- Launch anything reserved to the user: the list is `CLAUDE.md`, "Commands the user alone runs", which prevails over this reminder; among them any launch against the real tracker, the database scripts and the others of that list, and by name: {{limits.reserved_commands}}. Also reserved: any calculation with the database as source (`--source db`), any database client (`psql`, `docker exec`), the reserved actions of the project ({{limits.reserved_actions}}), the paid evaluation set (announce its cost and wait).
- Read the content folders and closed paths of the project ({{limits.closed_paths}}; `CLAUDE.md`, "Closed and readable paths"), the database backups or the journal.
- Write a person's, team's or project's name in your answer.
