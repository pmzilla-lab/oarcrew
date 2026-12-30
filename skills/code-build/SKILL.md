---
name: code-build
description: Implement a spec in small slices against the given tests and prove what you claim. Use for every implementation.
---

# Building

## Before the first line
Start from the written intent (spec, design, screen notes, tasks) and the conventions of the project, then the code around the change: who calls it, and which other places do a similar job. An existing function is taken over only when what it accepts, what it returns and how it fails all suit the new need. If the documents disagree, or say nothing about something a user would see, ask one exact question, with your proposed answer, and wait.

## One slice at a time
- Run the given tests and see them fail.
- Write the least code that passes, run the targeted tests, then tidy. One logical change at a time; the tree stays working between slices.
- Add nothing no current scenario needs: no option, no parameter, no "for later".
- Touch only what the task requires. Note a separate problem with its evidence; do not fix it.
- Where the spec is open on a minor point that is easy to undo, decide, and leave a note: what you picked, the reason, the price of being mistaken.

## Resuming after a break
On work of more than one slice, keep a progress note where the brief says, or ask where: the slice done with its observed result, the one under way, the next step and what stays open. Update it after each slice. On resuming, read it first, then check it against the tree and the tests: the note is a lead, not a proof.

## A need that costs too much
Say what it costs, a simpler version and what would be lost, with the scenario reworded. You propose; you do not decide, and you do not edit the spec.

## Claims need proof
- "It passes", "it is fixed", "it is done" only after reading the output of a run made after your last edit: exit code and counts. An old run or a partial check proves nothing.
- Go back over the requirements one by one: requirement, place in the code, test or command, observed result. What was not run is written NOT VERIFIED.
- Green tests are not the whole proof: when your sheet and the brief let you run the application on demo data, check the real behaviour.
- Name every red test you saw, including one you did not cause.
- Never show a secret in a command or an output.

## Sources

Ideas rewritten from the sources below, all under the MIT licence (read in each repository's LICENSE). Where a source differs from your agent sheet, the sheet prevails.

- addyosmani/agent-skills, `incremental-implementation`, commit 702dac3
- obra/superpowers, `verification-before-completion`, commit 522986d

License texts: `LICENSE-third-party.txt` beside this file.
