---
name: code-refactor
description: Restructure code without changing behaviour, or make room for a new need. Use when asked to simplify or clean up, and before a change the current structure resists.
---

# Refactoring

Three different requests, never mixed in one commit: make the code clearer (behaviour unchanged); make room for a new need (first the structural change, then the new behaviour); restate the need (you propose it, nothing is coded).

## Steps
- Start from green tests. No test on the code you touch: ask for tests that pin its current behaviour first.
- Understand why odd code exists before removing it.
- One transformation, then the tests. A failure: go back.
- Wide change of a signature or a shape: add the new form, move the callers, remove the old one.
- Never edit a test to make a refactoring pass: the behaviour changed.

## What to simplify
Dead code and leftovers of earlier attempts, deep nesting, boolean flags, unclear names, duplicated logic, wrappers that add nothing. Delete an abstraction rather than polish it, when removing it does not spread its complexity over the callers. Never remove a check at a trust boundary, a deliberate second line of defence, an error path or a test seam.

A small interface hiding much behaviour is better than a thin one passing everything through. Introduce a seam only when something really varies across it.

Stay within the scope; note the rest.

## Sources

Ideas rewritten from the sources below, all under the MIT licence (read in each repository's LICENSE). Where a source differs from your agent sheet, the sheet prevails.

- addyosmani/agent-skills, `code-simplification`, commit 702dac3
- mattpocock/skills, `codebase-design`, commit a4351dd

License texts: `LICENSE-third-party.txt` beside this file.
