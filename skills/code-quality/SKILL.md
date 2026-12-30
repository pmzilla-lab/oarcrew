---
name: code-quality
description: Write code another developer understands at first reading, and handle review findings. Use while tidying before a commit and on receiving any review.
---

# Code quality

## When principles collide
Correct, then clear, then free of repetition, then short.
- The most direct solution first; an abstraction must remove more complexity than it adds.
- Group at the third repetition; a business rule lives in one place from the second.
- Names state the intent with the product's words. No honest name: the function does too much.
- Comments give the why, a constraint or a trap. No commented-out code.
- One responsibility per function, early exits over nesting, errors never swallowed and their message says what to do.
- Conventions, in order: written project rules, neighbouring code, the language's habits, then this page. What a tool checks, leave to the tool.

## Review findings
- Read them all; ask about any unclear one before changing anything.
- A finding is a claim: check it against the current code and reproduce it.
- Right: fix, one at a time, blocking first, test each. Wrong: say why, with the line or the test. Already fixed: say so.
- A finding that conflicts with the spec or a decision goes back through your sheet's route, not into the code.
- Answer with what changed, without praise or apology.

## Sources

Ideas rewritten from the sources below, all under the MIT licence (read in each repository's LICENSE). Where a source differs from your agent sheet, the sheet prevails.

- obra/superpowers, `receiving-code-review`, commit 522986d
- addyosmani/agent-skills, `code-simplification`, commit 702dac3

License texts: `LICENSE-third-party.txt` beside this file.
