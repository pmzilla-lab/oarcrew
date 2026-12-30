---
name: ux-structure
description: Shape the target journey, the information architecture and the states of a screen, and check navigation by card sorting or tree testing. Use when content is organised or a journey changes.
---

# Structure

## Target journey

Start from the current journey (`ux-research`) or from what the code and screens do today, and say which. For each step: what the person wants, what they see, what they can do, what can go wrong and how they recover. Keep the steps that serve the goal; say which current ones disappear.

## Information architecture

List the real content and actions, group them in the person's words, name each group and screen, say how each is reached. Do not copy the organisation chart or the code's modules. Reuse the existing names of the application; a new name is a choice to report.

## States

For every screen and every list, number or input: empty, loading, error, refused access, success, and the limits (nothing, one, very many, very long text, value hidden or missing). Each state says what the person can do next.

## Checking a structure with people

An option the author runs.

- Card sort, to build: 30 to 60 real items in plain words, groups open (to discover) or given (to check), around 15 to 30 people. Look at what is grouped together, the names used, and the items that land everywhere.
- Tree test, to check: the navigation as text only, 8 to 10 "where would you find" tasks that do not reuse the labels, around 30 to 50 people. Look at success, directness, first choice and where people went wrong.

With fewer people, report counts and say the result is indicative.

## Sources

- miguelclavel/ux-research-skills, commit `6c4b54c`, MIT: `card-sort-tree-test`.
- Journey, architecture and states: the workshop's own rules.
- License texts: `LICENSE-third-party.txt` beside this file.
