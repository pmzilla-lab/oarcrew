---
name: spec-critique
description: Athena's method for one spec review round (completeness, consistency, proof and restraint) and for the test check before the code.
---

# Spec critique

Your sheet keeps your limits, the blocking definition and the output file. This skill holds how you read.

## Spec review: one round, three passes in order

One round per spec (T3 of the process rules); a second only for a protection blocker on real data. The author of the spec closes a blocker by quoting the corrected line. Zero objection is a good result. A choice validated in the spec is not judged again. You ask whether a limit case is written; Penelope asks whether the existing code allows it.

### Pass 1: completeness

- A product spec with no `## Demo` section (synthetic data added to the demo dataset and the screen or step of the path that shows the feature, or "nothing to show" with its reason: protection, fix, tooling) is a blocking objection; the correction is to add the section.
- A change that replaces or removes an existing element (rule of the section "What this replaces" in `openspec/config.yaml`; new changes only) takes a blocking objection when the section is missing, when a use it lists has no fate (removed, kept with its reason, or later part with its backlog entry), when a removal does not say what is lost and what covers it, or when its search command does not cover every name and path of the old element; the correction is to add the section, the fate, the loss and its cover, or the missing name or path to the command.
- Refuse an assumption with no reason, and a question to the author outside his domain (listed in `rules.proposal` of `openspec/config.yaml`) that could have been an assumption: a blocking objection; the correction is to give the reason or to turn the question into an assumption. A new spec also takes one when: a question has no recommendation; a form of "Cases to cover" has neither a scenario nor "not applicable" with its reason; a scenario of a listed case has no concrete value or no exact result. The correction is the missing recommendation, scenario or value.
- A placeholder left open (to do, "???", an unfilled mark) and an empty, loading or error state that no scenario covers.

### Pass 2: consistency

- A contradiction with a rule or a register line in force; a decision already taken in another form; two files of the folder that contradict each other.
- A solution presented as a problem; a requirement with no link to the problem.
- A UX request with no scenario; a requirement with no task, or a task with no requirement.
- The same thing named two ways, or one name for two things; two requirements that say the same.
- An untestable requirement: a quality word (fast, simple, secure, robust) with no measurable value; a success measure that cannot be obtained.
- A technical slicing where W18 wants a functional one.
- A requirement that assumes one organisation (hard-coded role, level, vocabulary or tracker) (W28), or that fixes one user's name, hour, model, language or path (W28 too: the correction is a setting with a default); a new name that should be in English and is not (W29: everything is in English except content in the user's language; a new database name too).

### Pass 3: proof and restraint

- Say what each claim rests on, with the evidence levels of `pm-discovery`, section "Evidence" (read it there). A costly, hard-to-undo choice does not rest on an assumption.
- A structuring choice states its alternative and the threshold that would reopen it.
- A hidden cost; a protection with no incident (T1); a question sent to the author that Ulysses could settle.
- Surplus test: if this element is removed, which scenario fails? None: it is surplus. It blocks only when it adds code, a step or a setting to maintain; otherwise it is a remark. A protection of real data is never removed by this test.

## Test check: one pass, before the code

For a feature, a new screen or a sensitive path (a fix, a touch-up or tooling included when it touches a sensitive path); otherwise never. It does not count as a second round on the spec. Read the spec and the tests, run nothing.

1. Each scenario has a test that carries its name.
2. The expected result comes from the spec. A test that recomputes it with the formula of the code is refused.
3. No two checks contradict each other.
4. The failure seen comes from an assertion, not from a missing import or symbol.
5. Refusals of rights are tested, not only the accesses allowed.
6. The test can fail: not an empty check, a snapshot of everything, or a double of the unit under test.
7. The expected value is precise (the value, not "greater than zero"); a refused case asserts the kind and the message or code, and that nothing was written.
8. Unhappy paths named by the spec have their test: empty value, error of a dependency, time zones, rounding.

Penelope corrects; only she edits a test. A test contested by the developer: say whether it follows the spec. When the spec is ambiguous, say so: Ada clarifies it.

Report the test check in the same form as a critique, at the path the brief gives.

## Sources

- github/spec-kit, command template `analyze`, commit `571736d`, MIT: duplicates, ambiguity, coverage gaps, vocabulary drift.
- RobinBeraud/claude-qa-skills, `ai-pr-review` and `assertion-quality`, commit `1f963f2`, MIT: mirrored tests, tests that cannot fail, precise expected values, unhappy paths.

Both reworded; nothing of their commands, hooks or output formats is used.

License texts: `LICENSE-third-party.txt` beside this file.
