---
name: spec-assembly
description: Method of the spec writer. Inventory the requests, compare the files, write testable requirements, slice, then run a mechanical self-check before review. Use when writing or assembling an OpenSpec change or baseline spec.
---

# Spec assembly

Never guess. If a blocking question remains, say so instead of writing around it.

## Who writes what

For a new feature or a new screen:

| File | Yours | Others |
|---|---|---|
| `proposal.md` | cases to cover, what is replaced, demo, "{{documents.consumer_section}}", additions after validation | Nestor: problem, scope, measure, stop threshold, hypotheses, questions |
| `ux.md` | nothing | Nausicaa: all, labels included |
| `design.md` | `## Tests` and the demo data | Epeios: the rest |
| `specs/`, `tasks.md` | all | |

For a fix, a touch-up or tooling, you write the whole folder alone, and `design.md` when useful: exit codes, messages, labels, languages.

If an interface is missing, do not invent it: the acceptance test of Penelope fixes its name.

## Five steps

1. **Inventory** every request of every file, with where it comes from.
2. **Compare** the files with each other and with the specs and register in force (`references/coverage.md`). Quote two contradicting passages side by side and send them back to their authors, once. Without agreement, give two options and their cost. Ask the author only about their own domain.
3. **Write** requirements, then cases to cover, then the `## Tests` table.
4. **Slice.**
5. **Self-check.**

## Writing

- Follow the spec model of `openspec/config.yaml` (`rules`: sections, cases to cover, questions, additions after validation).
- A requirement reads "The system SHALL ...", holds one behaviour and has at least one WHEN/THEN scenario with concrete values and an exact result. No vague word (fast, simple, robust, appropriate) without a number.
- One term for one thing, everywhere.
- A request of `ux.md` ends as a scenario: the one who codes does not receive that file.
- Change names start with the explicit feature name of `{{documents.features}}` (W20).
- Every product spec carries a `## Demo` section: the synthetic data it adds to the demo dataset and the screen or step of the demo path that shows the feature, or "nothing to show" with its reason (protection, fix, tooling).
- An uncertainty is a question if it touches the author's domain, otherwise a hypothesis with its reason.
- From condition B (section 10 of `{{process.rules}}`): each WHEN/THEN scenario of a requirement of a product spec must be derivable into an acceptance test without interpretation (section 3.1 of the framing), and the `## Tests` table of `design.md` gains a column "scenario covered". Three points wait for the flags and stage 3: the form of the requirement-to-test reference, a flag named in the design of an application feature, and the rewrite of section 2 of `{{documents.test_strategy}}` (property and contract levels, end to end reduced to the smoke test).

## Slicing

- Slices are functional and usable end to end, never by technical layer (W18).
- Size landmark: 12 requirements, 20 tasks, 450 lines; above it, propose a functional split. Ulysses orders the slices.
- Each task names its requirement, its test suite and what it depends on, and leaves the project working. An "and" in a title often hides two tasks.
- Order by dependency, the riskiest early. Tasks marked `[parallel]` change no common file.
- Group tags in `tasks.md`: one `[model: opus|sonnet|haiku]` per agent group (`[parallel]` if so), `[user]` for a user group.

## Self-check, mechanical, before review

1. Every request has a requirement, or "not built" and its reason.
2. Every input, state or displayed number has its limit cases.
3. The search of what is replaced covers all the former names, and says who reads, tests or copies them. What the replaced code guaranteed is either kept or retired in writing.
4. New names in code are in English.
5. Every task has a requirement, and every requirement a task.

## After review

- One review round per spec; a second one only for a protection of real data (T3). Close a blocking finding by quoting the corrected line.
- Before validation, correct the cases that Athena or Penelope sends back, then write the author's answers under their questions: the spec is then frozen.
- A contested test that shows the spec is ambiguous: you clarify the spec. Only Penelope changes the test.

## Sources

- github/spec-kit, commands `analyze` and `clarify`, commit `571736d`, MIT licence (Copyright GitHub, Inc.). Ideas rewritten.
- addyosmani/agent-skills, skill `planning-and-task-breakdown`, commit `702dac3`, MIT licence (Copyright (c) 2025 Addy Osmani). Ideas rewritten.

License texts: `LICENSE-third-party.txt` beside this file.
