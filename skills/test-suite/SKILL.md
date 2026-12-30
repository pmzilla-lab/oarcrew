---
name: test-suite
description: Diagnose a flaky test and improve an existing suite without losing detection. Use when a test fails now and then, or the suite is slow, duplicated or unbalanced.
---

# Test suite

## Flaky test
A flaky test is a defect. Rerunning until green is not a repair, and a test never repairs itself.

Reproduce it (run it repeatedly, record the rate and the messages), then classify.

| Signal | Cause |
|---|---|
| Passes alone but not with others | shared data or order |
| Fails more on a loaded machine | timing or environment |
| Fails at some hours or dates | real clock or time zone |
| Calls something outside | external service |

Fix the cause: isolate the data, wait for a condition, set the clock, replace the outside service. Then run it many times in a row with no failure. Setting a test aside follows the rules of your sheet and always appears in the final opinion.

## Improving a suite, in this order
How risks are ranked and which level a test takes: `test-strategy` (load it for these steps).

1. Measure: count per level, duration, unstable tests, risks with no test.
2. Repair the unstable ones.
3. Move down to the level `test-strategy` gives; one whole path stays.
4. Fill the high risks that have no test.
5. Speed up: run in parallel, run only what the change touches.
6. Propose removals, never do them silently.

Two tests over the same lines are not necessarily duplicates (one may check rounding, the other rights). Before proposing a removal, show that the test that stays catches the same mistakes. Compare counts before and after.

## Sources

Ideas rewritten from the sources below, all under the MIT licence (read in each repository's LICENSE). Where a source differs from your agent sheet, the sheet prevails.

- petrkindlmann/qa-skills, `test-reliability` (automatic repair left out), commit 8dc687d
- RobinBeraud/claude-qa-skills, `test-pyramid-assessment`, commit 1f963f2
- nathan-nunana/engineer-skills, `testing-strategy`, commit 9f7d7f1

License texts: `LICENSE-third-party.txt` beside this file.
