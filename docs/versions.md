# Workshop versions

The commit that writes the number in `VERSION` is the version: a project names it by its identifier.

## Version 2.1.0

The version delivers document models and requires Python 3.15; a session publishes a version of the workshop, the morning measure counts the scripts the author launches, the scripts move the tickets, and the process rules are one list.

**Python 3.15 required.** Another version is refused by the install (`install_version.py`, `install_sheets.py` in every mode), which names the version found and writes nothing.

1. **Models.** The version delivers a model of each document the settings name, of `workshop.json` and of the cited sections of `CLAUDE.md` (folder `models/`).
2. **New options** of `install_sheets.py`: `--models` lists what is missing, `--lay settings|documents|instructions` copies the missing models and never touches an existing file (see the [guide](setup.md#the-documents-the-settings-name)). Exit code 4: `--lay instructions` refused inside a session.
3. **Orchestration document.** It now holds sections 12, 13, 14, 17 and 19. A project that kept the short file of 2.0.2 replaces it by hand.
4. **Publication from a session.** `push_workshop.py <full commit>` does five things: push of `main`, installed version, tag `v<VERSION>`, release page, fast-forward of the local `main`. A second call does only what is missing. It serves the private workshop repository only and refuses a public one. The limit per day is gone. The command works only once the author has laid and enabled it (see the [guide](setup.md#push-oarcrew-from-a-session)).
5. **One write key.** The new `workshop_key.py`, run by the author, creates the one write key of the private repository and checks that it opens this repository and no other.
6. **What the author launches.** Each step file launched in a terminal writes one line in `launches.tsv`; a command given without one is written with `author_measures.py record`. The morning measure counts these lines under `launches`; `gestures` now always answers `unknown`.
7. **Rules.** A0, A6, B1 and C1 say that the publication command of the workshop repository pushes and tags from a session, and that frozen copies and machine settings stay with the author.
8. **Git hooks.** `lab_paths`, in Python and shell, no longer lets the Git variables inherited from a hook mislead the search for the content folder.
9. **Life of a ticket.** `tools/ticket_life.py` gives a ticket its status at each event: opening of a worktree, validated specification, review, question to the user, push, green pass, revert, setting aside, drop, reopening and closing by hand (see the [guide](setup.md#the-life-of-a-ticket)).
10. **A push no longer closes a ticket.** It comments it "On main"; the green pass delivers and closes it.
11. **End of a push.** A worktree stays while a ticket of its branch has code left. Before a removal, a tag `archive/<branch>` is set, and the local branch is removed with the worktree.
12. **Waiting.** A question, or a gesture only the user can make, puts the ticket in Waiting; only a recorded answer or a withdrawal takes it out, and `set-aside`, `drop`, `reopen` and `close` are refused until then.
13. **Release.** No event gives or changes the release of a ticket, except a delivered ticket reverted after its release was published.
14. **Free texts are checked.** A question, gesture, reason or proof reaches a ticket only after your check of names and secrets (`text_check`) accepts it, or when the project declares `"none"`. `/start`, `/batch` and `/close` may write a ticket through the events that rule W34 lists, a widening of their ban on other writes.
15. **One need, one ticket, one branch.** The process rules and the morning report say so, and the number of open worktrees is the setting `worktrees.limit` (5 when absent).
16. **Scheduled departure of a public edition.** `publish_release.py` gains `announce`, `stop` and `depart`: a version leaves without the typed "y" when six conditions hold (see the [guide](setup.md#the-scheduled-departure)). It also gains `trigger`, which prepares and announces a release once its last ticket is delivered, and sends nothing. `publish` keeps its "y".
17. **One list.** The process rules file says it is the only list, and that it prevails over a sheet, a command, a skill or a brief that differs, the stricter text holding for a protection.
18. **"To be carried".** A process decision applies only once written on `main` (C5, A1).
19. **Count.** The morning report gives the number of decisions still to be carried (PROC-7).
20. **Common order.** A table in section 1 of the rules. The sheets no longer repeat it.
21. **No paid evaluation at night.** Rows B6, R2 and A2 of the process rules change: no night task launches the paid evaluation set, the author launches it; it stays required before a merge that needs it, with its ceiling of spend per pass.
22. **Per-file test durations.** The engine runs a Python discovery suite through your project's `tools/file_times.py` when it has one, and appends its lines to a per-file duration file (`RUN_ALL_FILE_DURATIONS`).
23. **A waiting session takes the next subject.** Line 11 of C1 says so, and has the queue reread at its source before a session says there is nothing to do. The morning report (QUEUE-4) gives the hours without work while the queue is not empty.
24. **Release page compared.** `push_workshop.py` warns when the release page already there is a draft, or has another title or other notes; the page and the exit code do not change.
25. **Trial of the built edition.** New tool `tools/edition_trial.py` and section `edition_trial` of `workshop.json`: your project writes the install and demo commands, the tool runs them in an empty folder and writes the result file of the trial (see the [guide](setup.md#trying-the-built-edition)).
26. **Protective suites, explicit "none".** `limits.protective_suites` also takes the text `"none"`, for a project with nothing to protect; only the user chooses it (see the [guide](setup.md#the-optional-settings)). Such a project writes it in the same change that adopts 2.1.0, since an earlier version refuses it. An entry `none` in the list is now refused. A run of your own that reads the setting must accept a text. Render and copy the sheets again.
27. **Ticket triage skill.** The new skill `ticket-triage` sorts the tickets of a project by what was really delivered, with proof, and closes what is done without ever deleting.
28. **A user's choices are settings.** The delivered texts name the event and the role of a machine, never a time of day, a brand or one user's language. Five optional settings of `workshop.json` carry the language and the rhythm (see the [guide](setup.md#the-users-settings)); rule W28 now covers the user as well as the organisation.

What to know when changing version:

- Three tools and the test folders with French names are renamed: `delais_livraison.py` is now `delivery_lead_times.py`, `mesures_auteur.py` is `author_measures.py` and `mesures_auteur_messages.py` is `author_measures_messages.py`. Delete your old copies and copy the new ones, with `night_file.py` if you use it.
- Copy again the tools you use among `lab_paths.py`, `lab_paths.sh`, `author_measures.py`, `author_measures_messages.py`, `simulation_geste.py` and `etapes/modele-geste.zsh`; with `author_measures.py`, copy `tools/workshop_settings.py`, which it imports.
- In each of your step files, copy the block of the template again (`BLOC-GESTE v3`) and set `STEP_FAMILY` in its head (`reserved`, `machine`, `other` or one of your subjects). The simulation refuses the former block; a step already handed over still runs, without a line.
- If your project installed a night job that launches the paid evaluation set, remove it.
- Render and copy the sheets, commands and skills again (`install_sheets.py`), and the rules: `janus.md`, the morning report, the commands and the skills changed. Janus's sheet now gives the whole path of the review record: it is in the subfolder `revue-poussee/` of `folders.data`: check that your push envelope reads that subfolder.
- If something of yours reads `gestures`, make it read `launches` in the same commit that adopts this version. A day with no log, or a damaged one, reads "not measured", never 0.
- Optional settings of `workshop.json`: `tools.route_check` (your script that returns the reserved part of a laying; without it the whole laying goes to the author) and `launches.reserved_subjects` (your own reserved subjects; none by default).
- If you use the publication command, lay it again in a new folder, `activate` it (`--release-published` is no longer an option), then run `--check` before the first publication.
- Its settings file needs two new entries: `installed_versions` (folder of the installed versions) and the program `gh` in `programs`; the key script also needs `ssh_keygen` there. Optional, with no default value: `quiet_hours` (nothing is published then), `free_command` (without it, "machine not checked") and `required_files`.
- `after_push.close_ticket` and `after_push.wait_ticket` are no longer read. Without the section `ticket_life`, no ticket is written, and a gesture of the user no longer puts the ticket in Waiting; one line names the missing setting.
- Adoption of 2.1.0: fill the section `ticket_life`, its `read_command` and `write_command` included, and stop your ticket tool from filling the release. A project that has a check of names and secrets fills it only after the trial of the last item below.
- The opening of a worktree moves the ticket by itself only where your project has an opener that calls `opened`; otherwise the session runs it.
- Copy `ticket_life.py` beside `after_push.py` and `workshop_settings.py`, and copy `etapes/corps-poussee.zsh` again: `done` now receives both ends of the push.
- Before the first green pass, list the open tickets already cited by a commit on `main` (subject or `Tickets:` line) and set aside those to keep open, or the pass delivers and closes them.
- A ticket is delivered only when `passed` runs: set `ticket_life.suites_command`, or have your own pass run `python3 -I tools/ticket_life.py passed --commit <commit>` once green.
- Set `ticket_life.statuses.todo` to the status your queue reader calls startable (such as `Ready`), and move the open tickets to that one status; otherwise an opening moves nothing.
- Before the first pass, list the open parents whose sub-tickets are all closed, one at least Delivered; give those to keep open an open sub-ticket or a `set-aside`.
- A change merged and validated before adoption has no recorded validation: `/start` records it on the yes already written, or asks you.
- Before a tracker open to the public is wired, check that `read_command` returns no comment of another account.
- Fill `text_check`: a project that has a check of names and secrets declares it, never `"none"`; only a project without one declares `"none"`, and its texts then go to the ticket service as they are.
- Required before the tool is wired in a project that has such a check: `text_check` names it and is not `"none"` (`"none"` or an absent setting: the tool is not wired). Try it first in a copy of the project with a fake write command: an ordinary text is accepted (the check exits 0); an invented name and an invented secret are each refused with code 1, the tool says "text not accepted by the check of names and secrets", never "check of names and secrets not available", and the write command is not called. Argus rereads the result; only then is the section `ticket_life` of the project filled.
- Off by default. It exists only when the settings of the laid copy hold `departure` (`tell`, and `delay_hours`, 12 when left out).
- Two optional keys of `departure`: `trigger` (absent: no automatic start) and `wait_for_y` (`true`: `depart` sends nothing and the version waits for the author's `publish`).
- What belongs to the project: the scheduled task and its time, the program that reaches the author, the install and demo commands of the trial, the audit and its review file, the lines of the morning report, the scheduled task of `trigger` and its programs (`read_command`, `prepare`), and laying the new copy.
- Rules A0 (c) and C19 (new), line 3 of C1 and the sheets of Janus and Argus changed: copy them again.
- Copy the opening paragraph, C5, A1 and "Common order" into your own process rules file.
- Render the sheets, the common block and the morning report skill again, and copy them.
- Copy line 11 of C1 into your own rules file, and render the morning report skill again.
- Before C5 applies, or in the same commit, write the process decisions you already made effective at once: C5 would otherwise suspend them.
- Check that your register tool accepts the status "to be carried", or its word in the language of your register.
- New optional settings of `workshop.json`, with their defaults: `user.language` (none: answers follow the request, files are in English), `rhythm.slot_end` (none), `rhythm.last_push` (none), `rhythm.quiet_hours` (none), `rhythm.heavy_computations` (1). To keep your present rhythm, write your own hours in the three hour settings and your number of heavy computations if it is not 1. A report written in French until now needs `user.language` at `fr`, as do the file of questions and the answers of the commands.
- Render and copy the sheets, commands and skills again, and copy rows W28, W32 and C1 into your own process rules file.
- Rule B1 and the common block now except one file from the ban on writing in a `.git` folder: the journal `ticket-life.log` that `tools/ticket_life.py` writes. Copy row B1 into your own process rules file, then render and copy the sheets again.
- Rules A0, A3 and T1 are reworded without a user's machine or brand, with the same reach (what A0 newly excepts for publications is in points 7 and 16). Copy A0, A3 and both T1 rows again (A0 now says "unattended merges" where it said "night merges").

## Version 2.0.2

The first public version. What held for one product only is now a setting or generic text.

1. **New optional settings** of `workshop.json`: `limits.reserved_actions`, `limits.closed_paths`, `limits.audit_closed_paths`, `limits.audit_readable_files`, `limits.structure_only_files`, `limits.protective_suites`, `limits.masking_threshold`, `limits.required_settings`, `documents.demo_journey` and `documents.readme_sections` (see the [guide](setup.md#the-optional-settings)).
2. **Generic text.** The sheets, commands, common block and process rules say "the real tracker", "the paid evaluation set", "the project's assistants" and "the push envelope".

What to know when changing version:

- Fill the new settings in the same change that adopts this version: an earlier version refuses a key it does not know in the sections `tools` and `limits`.
- List in `limits.required_settings` the optional settings your project cannot do without: the install then fails when one is missing or empty.
- Without `limits.protective_suites`, the control of the protective suites counts as NOT PASSED.
- The own checks of `/audit` no longer name any item of one product: add yours to the file of `documents.audit_checks`.
- Run `install_sheets.py <project> --unset`, then copy the rendered sheets, commands, skills and common block again.

Tested with Python 3.14 and 3.15.
