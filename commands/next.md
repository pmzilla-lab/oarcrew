---
description: Proposes the jobs of the work queue that fit the time you have (reads the GitHub features through the queue reader, edits nothing)
argument-hint: "<duration, e.g. 2h, 1h30, 45min> [{{project.application}}|{{project.workshop_label}}]"
model: sonnet
allowed-tools: Bash(uv run --with pyyaml python {{tools.queue_reader}} next:*)
---

Work queue, time available: $ARGUMENTS

Language: this command is written in English; serve the user in the language of `user.language` (`workshop.json`); when it is absent, answer in the language of the request and write files in English.

If the key `process.rules` or its file `{{process.rules}}` is missing: stop, say the path searched (or the missing key), and the session goes on with its queue. `NOT-SET-<key>` stands for a tool this project has not set in `workshop.json` and is never run nor replaced by another tool: a convenience step that needs it is skipped and named in the final message; a control that needs it (tests, choice of the suites, identifier scan, conversion of the review) counts as NOT PASSED, which is said before the commit is asked for and again at the end, with no push, no publication and no closing; `/next`, `/start`, `/batch` and `/close` stop at once and name every missing queue setting together, "goes on with its queue" not applying to them; a ban that names it stays whole.

Queue settings: `{{tools.tracker}}`, `{{tools.queue_reader}}`, `{{tools.queue_settings}}`. If one of them begins with `NOT-SET-`, stop now and name all those that do.

## What you do

1. Only once a duration is given and the product, if any, is `{{project.application}}` or `{{project.workshop_label}}`: Read the queue first: `uv run {{tools.tracker}} list --sortie <file in the scratchpad folder>`; stop on any non-zero code and report its line. Then run `uv run --with pyyaml python {{tools.queue_reader}} next --budget <the duration given> --issues-json <that file>`, followed by `--product {{project.application}}` or `--product {{project.workshop_label}}` when the user names a product (`{{project.application}}`: the features labelled `product:{{project.application}}`; `{{project.workshop_label}}`: the features without a `product:` label; no product named: the whole queue, as before; any other value: say it is unknown and ask again, run nothing). Blockers are still computed over the whole queue, so an application feature blocked by a workshop feature stays blocked. The reader reads the features from GitHub (Status `Ready`, blockers, `rank`); a closed blocker counts as done. These two are the only commands you run. The duration uses the same syntax as an estimate (`45min`, `2h`, `1h30`). Without a duration, ask for one and run nothing.
2. Present the result in the user's language and translate the enumerated values into that language for display (when `user.language` is `fr`: `Ready` is "prêt", `Spec` is "en spécification", `Code` is "en code", `Done` is "fait"); `direct-prompt` and `openspec` stay as they are. For each proposed job give the identifier, the title, the estimate, the method, the model, the conditions the user must confirm and the due date when there is one, then the total of the time used.
3. List the jobs too long for the remaining time, and, apart, the jobs without an estimate (they are never counted in the budget).
4. Ask the user which job to start. Starting it is the user's decision, in a new request.

Exit codes of the reader: 1 means the queue is invalid (report each problem line as printed and propose nothing); 2 means a malformed duration or an unknown product (say so and ask again).

## What you never do

- Write to GitHub or to the repository; start a job; change a rank.
- Propose a job that is blocked, done, in `Spec` or `Code`, waiting for a dependency or before its start date: the reader already leaves them out, so do not add them back.
- Invent an estimate or a model, or count an unestimated job inside the budget.
- Run anything other than the queue tool's `list` read and the reader's `next`: no other subcommand of either tool, no test suite, no evaluation set.
- Launch anything reserved to the user: the list is `CLAUDE.md`, "Commands the user alone runs", which prevails over this reminder; among them any launch against the real tracker, the database scripts and the others of that list, and by name: {{limits.reserved_commands}}. Also reserved: any calculation with the database as source (`--source db`), any database client (`psql`, `docker exec`), the reserved actions of the project ({{limits.reserved_actions}}), the owner bypass variable (`{{project.variable_prefix}}_SKIP_GREEN_CHECK`).
- Write a person's, team's or project's name in your answer.
