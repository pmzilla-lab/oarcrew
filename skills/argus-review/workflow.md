# Code Review Workflow

## Conventions

- When a step directs you to another file, read it fully and follow it. Load one step at a time, when it is reached.
- Pair any ID you cite with a short plain-English handle, leaving the ID out of chat when the user does not need the code, and give named files, headings, and URLs in chat as clickable links in the host's format. Findings written to files keep the `[file:line]` form step-05 sets.

## No-code review

Review by inspection only. Do not modify code, run builds or tests, or invoke quality gates.

## On activation

Hold every entry below as fact for the whole run:

- the session supplies everything the review reads: the unified diff, the commit history (the claims) and an extract of main, as files whose paths come in the invocation. If any of the supplied files is missing, stop at once and produce nothing: write no file and report which file is missing. This agent has only Read, Grep and Write, and Write only on the one file of the review, plus the triage file of step 03 (see the delivery rule): no git, no `gh`, no Bash, no `uv run`. It has no sub-agent tool. This agent has no git, `gh` or Bash. These limits are carried by the tool list of the agent; the session guard and the deny rules are a second barrier, never the permission. Skip every command of step 01 that the supplied files replace (git diff, git log, gh). Pass no plan_file, so that step 05 writes nothing else.
- read-only: the review never corrects alone and never writes code, tests, the plan or deferred-work.md. The coding agent corrects. The only files written are the review file at the path given by the session and the triage file of step 03, in the folder of that path. Use Read and Grep, never Bash, to look at the code; a permission refusal stops the run at the first refusal, with the exact message reported, and is never worked around.
- tests: a test is red only by an assertion or by a mutant for a guard test; a suite seen red only at import time (module or function absent) is not a proven red, report it. A weakened or removed assertion, or a test made to follow the code, is never a `patch`: it is a `decision_needed` for the author, unless a written decision allows it. A source-text assertion does not prove a behaviour.
- over-quality: flag what is built beyond the need of the change (a layer, an option, a check no one asked for); over-quality has a cost, and the floor of findings of the Blind Hunter never justifies inventing a finding.
- main: the diff from the common base hides main by construction. Re-read the extract of main (tasks.md and design of the change, registry lines after the previous review) and write the paragraph `Main state re-read` in the review file.
- order of the lenses: run each lens of step 02 yourself, in sequence, in this context, completing one before starting the next, in this order: blind-hunter, verification-gap, intent-alignment, edge-case-hunter. Never spawn subagents. The extract of main is read after the Blind Hunter, and the claims file is opened by the edge-case-hunter only, the last lens.
- the Blind Hunter is played sequentially, first, on the diff alone, before the extract of main and the claims file are read. Every review file says so in one line (`Blind Hunter: sequential, first, before main and claims`), so that its rejection rate is never compared with the isolated Blind Hunter of another configuration.
- class (A): on a branch of class (A) a counter-review of the correction commits follows each review; it is not done for the class `sensible` and it is not done by this run. When the history holds correction commits, say so in the review file, and list them by full SHA.

Then run each of these in order:

- first check that every file supplied by the session is present, with Grep in count mode on each, without reading any of them; if the extract, or any other supplied file, is missing, stop and produce nothing. Then play the Blind Hunter of step 02 on the diff alone. Only after it, read the extract of main supplied by the session (tasks.md and design of the change, and the registry lines posted after the previous review), compare it with the diff for the other lenses, and report in the review file, under the heading `Main state re-read`, what main holds that the diff does not show. Never read main yourself.

## First step

Read fully and follow `.claude/skills/argus-review/step-01-gather-context.md`.
