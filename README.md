# Oarcrew

**Agents row. You steer.**

Oarcrew is a crew of AI agents for Claude Code that takes a change from need to delivery, with some tools your project provides, such as a ticket queue. One writes the spec, another the tests, another the code, and nobody reviews their own work. You keep the decisions that are hard to undo.

## Who it is for

You run a real product with Claude Code, mostly on your own, and you ship often. The agents write fast, but deciding what to build, checking the result and answering every question still falls on you.

## How it helps

- **One role, one agent.** The agent that writes the tests does not write the code, and another one reviews.
- **The spec comes first.** For a change with a spec, tests come from the spec and are seen to fail before the code exists; a small job can run from its ticket's brief, without one.
- **Exit codes, not claims.** `run_suites` runs the test suites you declare and trusts their exit codes. For a private repository, `push_workshop` can push a reviewed commit from a session; any other push gate is a program your project writes.
- **You are asked what matters.** Agents settle what can be undone. Objectives, real data and publication stay with the person, who may let a fully proven version leave on its own after an announcement. Secrets stay with you too.

## Where it stands

Oarcrew is in use on one project. It is designed and tested for Claude Code only. It is installed with scripts, and you copy the filled agent sheets into your project yourself. Python 3.15 required; the install refuses another version.

## How a change moves

1. **Frame**: agree on the need and pick the next one from a single ordered queue.
2. **Specify**: write the spec, then have it challenged by another agent.
3. **Build**: write the tests, see them fail, then write the code.
4. **Check**: run the tests the change touches; sensitive changes also get a dedicated review.
5. **Deliver**: push to the main branch, which comments the ticket; the green pass closes it; write the release note.

The full test suite runs separately, on the main branch. What it finds is fixed forward.

## The crew

| Role | Agents |
|---|---|
| Lead the work | Ulysses |
| Frame the need | Nestor (product), Telemachus (published studies), Nausicaa (UX), Epeios (architecture) |
| Specify and challenge | Ada, Athena |
| Test and build | Penelope, Eumaeus |
| Review what is sensitive | Argus |
| Run the checks and push | Janus |
| Record decisions, measure, write | Themis, Iris, Calliope |

## What is in this repository

The tools below, with their tests, and templates of the agents' definitions, of their commands and of 30 skills. The [working rules](docs/process/rules.md) are in this repository too; other skills are not.

| Here |
|---|
| `spec_drift`: warns when a spec changed after someone started modifying it |
| `push_workshop`: pushes one reviewed commit of a branch to `main` of a private repository from a session (a public one is refused), never by force, then moves the local `main` forward, after the suites the project's settings call for; runs from a folder the owner installs; `workshop_key`, run by the owner, creates and checks its one write key (see [setup](docs/setup.md#push-a-reviewed-branch-from-a-session)) |
| `run_suites`: runs the test suites a project declares in `workshop.json` (see [setup](docs/setup.md)); it trusts each command's exit code |
| `install_version`: installs one fixed version of the workshop, never altered afterwards |
| `release_answers`: keeps the totals of the yes/no answers users give on a release (see [setup](docs/setup.md#the-answers-on-a-release)) |
| `publish_release`, `release_install`: record a proven pass and the reviews of one commit, play a dry run, then publish, from a frozen copy that the author lays (see the header of each file) |
| `lab_paths`: tells a project's tools where its folders and local files are, from a settings file the project writes, in Python, bash and zsh (see [setup](docs/setup.md)) |
| Settings reader: reads one value, or the list of declared suites, of a project's `workshop.json` (a Python module, no command of its own) |
| Exit-code check: finds shell tests that pass the wrong exit code to their assertion (a Python module, no command of its own) |
| Message catalogues: texts by language with a French fallback, and a check that the languages match (a Python module, no command of its own) |
| Strict YAML reader: refuses a key written twice in one block, with both line numbers (a Python module, needs PyYAML) |
| Test launch engine: orders and runs test suites for a launcher script, such as `run_suites` |
| `nuit_trunk`: the day and deadline of a night, counts of red test suites and the morning lines, from a settings file the project writes (see [setup](docs/setup.md)) |
| `delivery_lead_times`: time from the merge of a change's spec to the merge of its code, read from Git (a Python module, no command of its own) |
| `author_measures`: morning measures, the scripts the author launched on a day and the spec-to-production delay |
| `night_file`: a read-only night report in Markdown; the project provides two companion modules |
| `night_settings`: reads and checks the settings of the night tools (a Python module, no command of its own) |
| `relais_session`: hands a session over to the next, with a reminder when the context fills up (see [setup](docs/setup.md)) |
| `pilot`: worktree status, freeze while a branch is being finished, handover notes and pending gestures; the project provides one module |
| `composants`: inventory of a project's components and watch of published versions, installs nothing; the project provides one module |
| `suite_search`: finds which test suites a change calls for and which heavy ones can be put off (a Python module, no command of its own); the project writes the entry that configures it |
| Sheet templates (`agents/`, `commands/`, `skills/`, `docs/agents/`): 13 agents, 7 commands, 30 skills and the block the agents share; `install_sheets` fills them with a project's settings, into a new folder outside it, or checks the project against them; it also lays the models of the documents and settings they need (`models/`), never over an existing file (see [setup](docs/setup.md)) |
| `after_push`: after a successful push, tells each ticket what reached main and removes the worktree of the pushed branch when nothing is left in it (never forced, with an archive tag); lists merged worktrees; a body for a push step comes with it (see [setup](docs/setup.md)) |
| `ticket_life`: the scripts move a ticket as the work goes (opening, validated specification, review, question to the user, push, green pass), through the project's own commands (see [setup](docs/setup.md)) |
| `tickets_export`: writes every ticket of the project's tracker to one file, through the project's own commands, and checks it by counting; writes nothing to the tracker (see [setup](docs/setup.md)) |
| `container_cleanup`: lists, and with `--apply` removes, the stopped containers, unused images and build cache that the CI and the tests leave on the container engine, only those a project's settings name (never a volume, never forced) |
| `simulation_geste`: dry run of a zsh step file that a person will launch, with four checks; two step templates come with it; settings in `workshop.json` (see [setup](docs/setup.md)) |
| `settings_assemble`: assembles the deny rules of Claude Code from fragments, checks or writes the settings file, and lists what each rule protects |
| `third_party_skill_check`: compares a third-party skill, in quarantine then installed, with the file tree of its upstream commit, both ways (read-only, offline; see [setup](docs/setup.md)) |
| Example project: runs each tool of an installed version on a small fictitious bike rental project (`tests/example_project`) |

See [setup](docs/setup.md) and [versions](docs/versions.md).

## Try it

Python 3.15 required, the version written in `.python-version`; you also need Git. If `python3` is another version, write `python3.15` in the other commands too. The two tools below use nothing else, while `run_suites` also needs `/bin/bash` and the usual Unix commands. Their messages are in English, except a few status strings that other programs read.

First install a fixed version of the workshop. Clone this repository:

```
git clone https://github.com/pmzilla-lab/oarcrew oarcrew
```

From your clone, get the commit of its latest version, then install it:

```
git log -1 --format=%H -- VERSION
python3.15 -I tools/install_version.py <full commit id> --into <versions folder>
```

Give `<versions folder>` as an absolute path, such as `"$HOME/oarcrew-versions"`: the commands below run from another folder. The installed version is the folder `<versions folder>/<full commit id>`, called `<version>` below.

In a project that uses OpenSpec, from its root folder: note the state of the specs a change modifies, then check later that they have not moved.

```
python3 -I <version>/tools/spec_drift.py stamp <change>
python3 -I <version>/tools/spec_drift.py check
```

To run your own tests, declare them in `workshop.json` and follow [setup](docs/setup.md).

The agents are what makes it a workshop: they are delivered as sheet templates that you fill with your project's settings and copy into it. See [the sheet settings](docs/setup.md#the-sheet-settings), then [start the workshop](docs/setup.md#start-the-workshop).

## Built with

[Claude Code](https://claude.com/claude-code) and [OpenSpec](https://github.com/Fission-AI/OpenSpec) for the specs.

## License

Apache License 2.0: see `LICENSE` and `NOTICE`.

## Trademarks

Claude and Claude Code are trademarks of Anthropic, PBC. GitHub is a trademark of GitHub, Inc. Python is a trademark of the Python Software Foundation. Docker is a trademark of Docker, Inc. Jira is a trademark of Atlassian. Apple, Mac, macOS and Xcode are trademarks of Apple Inc. Node.js is a trademark of the OpenJS Foundation. Other names are the property of their respective owners.

Oarcrew is not affiliated with, endorsed by or sponsored by any owner of the names cited in this repository.

## Status

Used by a first project. Listed below are the tools that no running code of that project calls or imports, and that have never been run for it by hand:

- `push_workshop`
- `run_suites`
- `lab_paths`
- Strict YAML reader
- Exit-code check
- `author_measures`
- `night_file`
- `pilot`
- `after_push`
- `tickets_export`
- `container_cleanup`
- `simulation_geste`
- `settings_assemble`
- `third_party_skill_check`
- `publish_release`
- `release_install`
- `ticket_life`
