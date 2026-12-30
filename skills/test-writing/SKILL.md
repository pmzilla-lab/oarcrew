---
name: test-writing
description: Write tests from a spec, see them fail for the right reason, and keep them honest. Use for every test you write, bug reproductions included.
---

# Test writing

## Fail first
- Write the test from the spec, never from the code.
- See it fail on an assertion, for the missing behaviour. An import, syntax or setup error is not a red.
- A test that passes at once tests nothing new: fix it, unless it pins existing behaviour before a refactoring.
- Before writing the body, name the change in the product code that would make it fail. No such change, or only a deliberate decision (a constant, a message wording): test the behaviour that depends on it.
- Bug: first the smallest test that reproduces the exact symptom reported.

## What a good test is
- It goes through the public interface and survives a refactoring.
- One behaviour; the name carries the scenario and reads as a sentence.
- Expected values are literals or hand-checked, never recomputed the way the code computes them.
- Real code. Replace only what is outside (network, clock, third party), and give the double the shape the real thing has. Never assert on the double itself.
- Precise assertions: the exact value; for a refusal, its code or message and the absence of side effect; order only when order matters.
- Each test builds its own data, synthetic, and cleans it. No shared state, no dependence on run order.
- Wait for a condition, never for a fixed delay.
- No method added to product code for the tests alone.

## When a new test fails
Say which it is: the test is wrong, the harness is wrong (start-up, fixtures) or the product is wrong. A product defect is reported; the assertion is not softened, and the test is not marked as expected to fail.

## Before handing over
For each realistic mistake (wrong constant, wrong branch, missing side effect, empty return, missing check of zero, empty or unauthorised) one of your tests fails. Run the new tests twice with no retry.

## Sources

Ideas rewritten from the sources below, all under the MIT licence (read in each repository's LICENSE). Where a source differs from your agent sheet, the sheet prevails.

- obra/superpowers, `test-driven-development`, commit 522986d
- mattpocock/skills, `tdd`, commit a4351dd
- RobinBeraud/claude-qa-skills, `assertion-quality`, `ai-tests-audit`, commit 1f963f2
- petrkindlmann/qa-skills, `exploratory-testing`, commit 8dc687d

License texts: `LICENSE-third-party.txt` beside this file.
