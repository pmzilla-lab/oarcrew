# Project instructions

This is a model of the instructions of your project: adapt it. These are rules of text, which a session reads; nothing here blocks a command by itself. A deny rule in `.claude/settings.json` or a hook does, and none comes with this file.

## Commands the user alone runs

A session never runs, by any route (direct call, script, wrapper or scheduled job):

- a command listed in `limits.reserved_commands` of `workshop.json` (none is listed until you list it);
- a command that reads or changes real data: a real tracker, a real database or its copy, a production service;
- a command that reads, prints or changes a secret: password, key or token, in the system's secret store or in a file.

## Closed and readable paths

Always closed to a session: secrets and real data, wherever they are. Also closed: every path listed in `limits.closed_paths` of `workshop.json` (none is listed until you list it). A closed path is never read, listed, copied or searched.

## Confidentiality

Write roles, never names of people, in every file and message. No secret and no real data in a file, a commit message, a ticket or a message to a service.

## What goes back to the user

A session stops and asks the user before anything that touches:

- real data or a secret;
- a publication, a release or a tag;
- the settings under `.claude/` and every `CLAUDE.md`;
- lowering a protection of real data, a deny rule or a hook.

## Switchover

No session pushes, except through the program named in `tools.push_envelope`, held by Janus, in its single form, and never with `--no-verify`. Without a push envelope, which a new project does not have, no session pushes and the push is the user's own gesture.
