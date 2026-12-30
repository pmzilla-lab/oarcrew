# ![Oarcrew. Agents row. You steer.](docs/images/oarcrew-banner.svg)

> **Early version.** Things will change between versions. One project uses Oarcrew today.
>
> - **Made for Claude Code.** It is designed and tested for Claude Code only.
> - **Python.** Tested with Python 3.15 and 3.14.
> - **Known limits.** `/next`, `/start`, `/batch` and `/close` need a queue tool that your project provides. Some file names, commands and messages are still in French. Several tools have not been used by a real project yet: see [Status](#status). More limits are in the [guide](docs/setup.md#known-limits).

**A software workshop where AI agents do the work and one person keeps the decisions.**

Oarcrew is a way of working with Claude Code, and the tools that support it. The name says how it works: the agents row, one person steers. A lead session, Ulysses, hands each task to a named agent and follows it from the first question to the delivered change.

Today Oarcrew is designed and tested for Claude Code only. Making it independent of the coding agent, so that it can work with others, is a goal, not something it does yet.

## The idea

An AI agent writes code quickly. The hard part is knowing what to build, checking it, and not asking a person about everything. Oarcrew answers with three habits:

- **One role, one agent.** Each agent has a name, a job and limits. Whoever writes a piece of work never reviews it.
- **Write it down before building it.** A change starts as a short spec, with its cases to cover. Tests come from the spec, before the code.
- **Ask only what matters.** Agents settle what is reversible. Objectives, real data and publication stay with the person.

## How a change moves

1. **Frame**: agree on the need and pick the next one from a single ordered queue.
2. **Specify**: write the spec, then have it challenged by another agent.
3. **Build**: write the tests, see them fail, then write the code.
4. **Check**: run the tests the change touches; sensitive changes also get a dedicated review.
5. **Deliver**: push to the main branch, close the ticket, write the release note.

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

The tools below, with their tests, and templates of the agents' definitions, of their commands and of 28 skills. The [working rules](docs/process/rules.md) are in this repository too; other skills are not.

| Here |
|---|
| `spec_drift`: warns when a spec changed after someone started modifying it |
| `push_workshop`: pushes one reviewed commit to a private remote, never by force, from a folder the owner installs (see [setup](docs/setup.md)) |
| `run_suites`: runs the test suites a project declares in `workshop.json` (see [setup](docs/setup.md)); it trusts each command's exit code |
| `install_version`: installs one fixed version of the workshop, never altered afterwards |
| `publish_release`, `release_install`: record a proven pass and the reviews of one commit, play a dry run, then publish, from a frozen copy that the author lays (see the header of each file) |
| `lab_paths`: tells a project's tools where its folders and local files are, from a settings file the project writes, in Python, bash and zsh (see [setup](docs/setup.md)) |
| Settings reader: reads one value, or the list of declared suites, of a project's `workshop.json` (a Python module, no command of its own) |
| Exit-code check: finds shell tests that pass the wrong exit code to their assertion (a Python module, no command of its own) |
| Message catalogues: texts by language with a French fallback, and a check that the languages match (a Python module, no command of its own) |
| Strict YAML reader: refuses a key written twice in one block, with both line numbers (a Python module, needs PyYAML) |
| Test launch engine: orders and runs test suites for a launcher script, such as `run_suites` |
| `nuit_trunk`: the day and deadline of a night, counts of red test suites and the morning lines, from a settings file the project writes (see [setup](docs/setup.md)) |
| `delais_livraison`: time from the merge of a change's spec to the merge of its code, read from Git (a Python module, no command of its own) |
| `mesures_auteur`: morning measures, the author's gestures of a day and the spec-to-production delay |
| `night_file`: a read-only night report in Markdown; the project provides two companion modules |
| `night_settings`: reads and checks the settings of the night tools (a Python module, no command of its own) |
| `relais_session`: hands a session over to the next, with a reminder when the context fills up (see [setup](docs/setup.md)) |
| `pilot`: worktree status, freeze while a branch is being finished, handover notes and pending gestures; the project provides one module |
| `composants`: inventory of a project's components and watch of published versions, installs nothing; the project provides one module |
| `suite_search`: finds which test suites a change calls for and which heavy ones can be put off (a Python module, no command of its own); the project writes the entry that configures it |
| Sheet templates (`agents/`, `commands/`, `skills/`, `docs/agents/`): 13 agents, 7 commands, 28 skills and the block the agents share; `install_sheets` fills them with a project's settings, into a new folder outside it, or checks the project against them (see [setup](docs/setup.md)) |
| `after_push`: after a successful push, removes the worktree of the pushed branch (never forced) and closes its ticket with the project's command; lists merged worktrees; a body for a push step comes with it (see [setup](docs/setup.md)) |
| `tickets_export`: writes every ticket of the project's tracker to one file, through the project's own commands, and checks it by counting; writes nothing to the tracker (see [setup](docs/setup.md)) |
| `container_cleanup`: lists, and with `--apply` removes, the stopped containers, unused images and build cache that the CI and the tests leave on the container engine, only those a project's settings name (never a volume, never forced) |
| `simulation_geste`: dry run of a zsh step file that a person will launch, with four checks; two step templates come with it; settings in `workshop.json` (see [setup](docs/setup.md)) |
| `settings_assemble`: assembles the deny rules of Claude Code from fragments, checks or writes the settings file, and lists what each rule protects |
| `third_party_skill_check`: compares a third-party skill, in quarantine then installed, with the file tree of its upstream commit, both ways (read-only, offline; see [setup](docs/setup.md)) |
| Example project: runs each tool of an installed version on a small fictitious bike rental project (`tests/example_project`) |

See [setup](docs/setup.md) and [versions](docs/versions.md).

## Try it

You need Git and Python 3 (tried with Python 3.15 and 3.14; 3.15 is the version written in `.python-version`); the two tools below use nothing else, while `run_suites` also needs `/bin/bash` and the usual Unix commands. Their messages are in English, except a few status strings that other programs read.

First install a fixed version of the workshop. Clone this repository:

```
git clone https://github.com/pmzilla-lab/oarcrew oarcrew
```

From your clone, get the commit of its latest version, then install it:

```
git log -1 --format=%H -- VERSION
python3 -I tools/install_version.py <full commit id> --into <versions folder>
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
- `mesures_auteur`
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
