# Workshop versions

The commit that writes the number in `VERSION` is the version: a project names it by its identifier.

## Version 2.3.0

A session can push a reviewed branch of any private repository, with the project's own suites and protections. A push command laid from 2.2.0 must be laid again, with new settings.

1. **Push from a session.** `push_workshop.py` pushes one reviewed commit to `main` of any private repository, then moves the local `main` forward. It no longer makes a tag, a release page or an installed version (see the [guide](setup.md#push-a-reviewed-branch-from-a-session)).
2. **Which suites.** A push runs the suites the change calls for, plus those your settings require (`required_suites`, `floor`, `selector`, `guide_section`); when in doubt, all of them. A red `main` takes only a push that repairs it.
3. **Your protections.** The section `push` of `workshop.json` holds refusal checks and a database pass. Removing or weakening one needs a review by Argus.
4. **Local trial.** `--local-trial` tries the command against a bare repository of the same machine, without a key.
5. **Launcher.** `run_suites.sh` takes `--database`, and the settings `removed_variables`, `data_checks` and `first_suites`.
6. **Check of main.** `after_push.py check` records its runs with the trigger `check`.
7. **Installed versions.** `install_version.py` now compares a version already installed, and refuses it when it differs.

What to know when changing version:

- Do not run `settings_assemble.py --write` on an existing installation before 2.4.0: it can remove deny rules without saying so.
- Lay the push command again in a new folder, activate it and run `--check`. The setting `installed_versions` is gone, and the commands of a guide section run only if `guide_section` names it.

## Version 2.2.0

The delivered ticket triage skill tells bugs from improvements. The test engine records its runs. Some exit codes change even without a new setting: a pass during which a commit is made ends with code 2 instead of 0 (item 14), an unknown `RUN_SUITES_TRIGGER` is refused (item 13), and both publication tools refuse a wrong `VERSION`.

1. **Bugs and improvements.** The skill `ticket-triage` gives one definition of each, the label `type:bug` and the release rule.
2. **Compose files.** The component watch reads every compose file listed in the optional setting `COMPOSE_FILES` of the project module, and names a listed file that is missing or unreadable (see the [guide](setup.md#the-component-watch)); without the setting, nothing changes.
3. **Announcement left open.** The morning report shows a publication announcement still open after its scheduled time (row QUEUE-11, `open_announcement.py`, see the [guide](setup.md#the-scheduled-departure)).
4. **Estimation.** The new skill `estimation` counts the steps of each ticket, proposes the capacity of a release from measured durations and fills it in the order of the queue; new optional setting `documents.step_medians` (see the [guide](setup.md#the-optional-settings)). Render the sheets again.
5. **Answers on a release.** The release notes end with three yes/no questions, `tools/release_answers.py` keeps the totals (see the [guide](setup.md#the-answers-on-a-release)) and Nestor quotes them. Render the sheets again.
6. **Names check.** New tool `tools/check_names.py` and model `models/names-check.json` (see the [guide](setup.md#the-names-check)). Nothing calls it yet: compare it with your present check before laying it. It refuses a setting or a list entry that can never match, and counts each names file apart: with several files, run `count` again. It also refuses a non-empty shell default on a declared secret variable (`${VAR:-value}` and its variants).
7. **Record.** `run_suites.sh` writes one row per suite run and per pass, with the cause of each red, and keeps the full output of the red suites for 30 days (settings `launcher.records`, `launcher.project`, `launcher.red_output_days`; a kept output above `launcher.red_output_kb`, 1024 KiB by default, keeps its start, its end and its errors; see the [guide](setup.md#5-the-record-of-the-runs)). Nothing is recorded without `launcher.records` or `folders.workshop`.
8. **Summary.** `test_runs.py summary` says where the minutes are lost, by cause and by suite.
9. **Another launcher** records into the same place with one command, `test_runs.py record` (see the [guide](setup.md#recording-test-runs-from-another-launcher)).
10. **Time per file and per-suite limit.** When a record is set or the output of the suite is kept, `run_suites.sh` runs a plain `unittest discover` through the delivered `file_times.py` and offers it to wrappers (`TEST_RECORDER`); with a record, a suite line without a result ends with `measured per suite`. A pass also says, under the count of skipped tests, each reason with its count (`run_suites: skipped in <suite>: <count> x <reason>`), for the suites whose output is kept and that run through `file_times.py` or are verbose (`-v`). A suite may carry its own `timeout`, and the summary proposes one. Back: remove the suite `timeout` fields.
11. **End of a push.** `after_push.py done` gives the launcher the trigger, the branch and the ticket of the pass.
12. **One pass at a time.** With `launcher.heavy_lock`, a second full pass exits 75 and says who holds the place (see the [guide](setup.md#before-the-suites)). A session may launch the full pass.
13. **Before the suites.** `launch_checks`, `user_gestures`, `needs` and the field `needs` of a suite; a suite not proven makes the pass incomplete (code 2). `RUN_SUITES_TRIGGER` with an unknown value is now refused.
14. **During the pass.** The running suite is shown with its usual duration and flagged once over it; a commit made during the run is said, and the pass exits 2 without a red.
15. **Callers.** After a code 2 or 75, `after_push.py` delivers nothing and `push_workshop.py` pushes nothing, neither calling it red. Back: remove `launch_checks`, `user_gestures`, `overrun_factor`, `needs` and `--refused-by`.

The check of main (see the [guide](setup.md#the-check-of-main)). Copy `test_runs.py` beside `after_push.py`. Back: revert, and remove `after_push.check`.

16. **A push leads to a check of the tip of main.** `after_push.py done` runs the full suites on the commit of `main_ref`, and `after_push.py check` does the same on demand, can wait for the place, and takes every push made since the last check. No suite runs again on a commit already proven green; suites ended by a signal are said interrupted, not red.
17. **A red names candidates.** Each red suite is shown with the commits since its last green run, read by `test_runs.py reds`; nothing is reverted.
18. **The project chooses when.** `after_push.check`: `"each"` (as before) or `"grouped"`.
19. **State.** `after_push.py state` says whether main is green, red or not checked, since when, and the last green commit.
20. **Linear main.** With `after_push.linear_main` set to `true` (off when absent), `ready` and `push` refuse a branch that main has moved past or that brings a merge commit, and give the `git rebase` command; the branch is never replayed by the tool. Copy `tools/workshop_settings.py` beside `after_push.py`. Back: revert, and remove `after_push.linear_main`.
21. **Switches.** `workshop_settings.py switch <name>`, or `workshop_settings.switch(root, name)` in Python, says whether a subject on main is turned on: the section `switches` of `workshop.json` holds `"on"` or `"off"`, absent is off, and an error is never on (see the [guide](setup.md#switches)). Copy `tools/workshop_settings.py` into your `tools/`. Back: remove every question to a switch from your code, then revert.
22. **A page to decide.** `test_dashboard.py` writes one HTML page from the record: reds against the period before, causes, candidate needs, runs again on the same code and slowest tests (see the [guide](setup.md#5-the-record-of-the-runs)). Back: revert, and delete the page.
23. **Suites at once.** `launcher.parallel` runs several suites at once, a suite with `"serial": true` runs alone after them, and `launcher.launch_check_seconds` gives a named launch check its own time limit. Copy `tools/workshop_settings.py` into your `tools/` if you keep a copy. Back: remove `parallel`, `serial` and `launch_check_seconds`, then revert.

What to know when changing version:

- Your project's ticket tool must accept the label `type:bug`.
- If your project has a scheduled departure, set `publication.laid_copy` in `workshop.json`.
- Render and copy the skills and the sheets again (`install_sheets.py`).
- Both publication tools now refuse a wrong `VERSION`; lay both frozen copies again (see the [guide](setup.md#the-version-a-release-carries)).

## Version 2.1.0

The version delivers document models and requires Python 3.15; a session publishes a version of the workshop, the morning measure counts the scripts the author launches, the scripts move the tickets, and the process rules are one list.

**Python 3.15 required.** Another version is refused by the install (`install_version.py`, `install_sheets.py` in every mode), which names the version found and writes nothing.

1. **Models.** The version delivers a model of each document the settings name, of `workshop.json` and of the cited sections of `CLAUDE.md` (folder `models/`).
2. **New options** of `install_sheets.py`: `--models` lists what is missing, `--lay settings|documents|instructions` copies the missing models and never touches an existing file (see the [guide](setup.md#the-documents-the-settings-name)). Exit code 4: `--lay instructions` refused inside a session.
3. **Orchestration document.** It now holds sections 12, 13, 14, 17 and 19. A project that kept the short file of 2.0.2 replaces it by hand.
4. **Publication from a session.** `push_workshop.py <full commit>` does five things: push of `main`, installed version, tag `v<VERSION>`, release page, fast-forward of the local `main`. A second call does only what is missing. It serves the private workshop repository only and refuses a public one. The limit per day is gone. The command works only once the author has laid and enabled it (see the [guide](setup.md#push-a-reviewed-branch-from-a-session)).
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

