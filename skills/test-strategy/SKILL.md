---
name: test-strategy
description: Decide what to test and at which level, explore a new feature, and give the final opinion before a merge. Use before writing the tests of a spec and when asked whether a change is ready.
---

# Test strategy

## Rank the risks
1. State the behaviour of the spec as a few plain sentences.
2. For each, ask what can break, how likely it is and how bad it is. Weigh first what is hard to undo: data loss, a figure shown that must be masked, rights, migrations, dates and time zones, concurrent access.
3. Frequent change, missing tests and tangled logic raise the likelihood. A moderate harm in a much changed place can rank above a rare severe one.
4. Order the writing by rank.

## Choose the level
Take the cheapest test that would fail if the risk came true.

| Level | Use for |
|---|---|
| Unit | rules, calculations, parsing, states, edge values |
| Integration | queries, migrations, serialisation, wiring with a real dependency |
| Contract | the agreed shape between two systems that move separately |
| End to end | a few vital paths only |

Ask three questions: which is the cheapest test that catches it; is it already covered lower down (then do not repeat it); when it fails, will we know where to look. Proportions between levels are a landmark, never a target. Coverage shows what is not tested; it never proves the rest is.

Say what you do not test, and why.

## Explore (new feature or screen)
A short session with one mission, "explore <target> with <data or conditions> to find <what>". Start from the normal path, then push: skip a step, go back, repeat, interrupt, leave two windows open, feed damaged or very large input, lose the network. Note what you tried, what you saw and what stays unexplored. Every defect that reproduces becomes a test.

## Final opinion
- **Ready**: every scenario has a green test and nothing important is left.
- **Ready with reservations**: name each remaining risk. Reservations go to the morning report and hold nothing.
- **Not ready**: a scenario has no green test, or a test was skipped, weakened or changed without being listed. It returns the work to the developer (code) or to you (test).

One page at most: the results actually read, scenarios covered, skipped tests, what was not verified, remaining risks. Green tests do not prove the absence of defects.

## Sources

Ideas rewritten from the sources below, all under the MIT licence (read in each repository's LICENSE). Where a source differs from your agent sheet, the sheet prevails.

- nathan-nunana/engineer-skills, `testing-strategy`, commit 9f7d7f1
- petrkindlmann/qa-skills, `risk-based-testing`, `exploratory-testing`, commit 8dc687d

License texts: `LICENSE-third-party.txt` beside this file.
