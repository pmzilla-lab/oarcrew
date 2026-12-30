---
name: archi-technical-docs
description: Decision record (ADR), README outline and runbook that the reader can act on without asking the author. Use when a choice is hard to undo, or when the brief asks for one of these three texts.
---

# Technical documents

First say who reads it, at what moment, and what they must do. One document, one job.

| Need | Document |
|---|---|
| A choice hard to undo, or likely to be questioned | decision record |
| The entry point of a project | README |
| Something breaks and a person must act | runbook |

Outlines: `references/templates.md`. Delete a heading that does not apply.

## Where it is written

Write it as a draft where your sheet lets you write, and name the path it should take in the project. Another agent carries it there. A README line of a product feature is drafted by the writer of delivery, not here. Change history belongs to the release notes: no changelog.

## Rules

- Plain words, short sentences, the same term for the same thing.
- A command is documented only if it was read in the project; otherwise mark it "not verified". Do not run it to check. Never document as a session's step a command reserved to the user.
- After a step, say what the reader should see and what to do otherwise.
- Absolute dates. Roles, never names of people. No secret.
- An accepted decision record is not rewritten: a new one replaces it.

## Sources

- nathan-nunana/engineer-skills, skill `technical-docs`, commit `9f7d7f1`, MIT licence (Copyright (c) 2026 nathan-nunana). Reduced to three documents and rewritten.

License texts: `LICENSE-third-party.txt` beside this file.
