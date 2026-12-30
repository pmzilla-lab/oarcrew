---
diff_file: '' # set at runtime: path to the diff file
claims_file: '' # set at runtime (path or empty)
plan_file: '' # set at runtime (path or empty)
ticket_file: '' # set at runtime: the story file, else the epic file, of the ticket under review (path or empty)
review_mode: '' # set at runtime: full or no-plan
---

# Step 1: Gather Context

## RULES

- The triggering prompt and the conversation before it name the review target — act on them; do not start from a blank slate.
- No human can answer during this run: never ask and never HALT for input. Wherever an instruction below would ask, take the default it names instead; where it names none, stop and report what is missing.

## INSTRUCTIONS

1. The review lenses read `{diff_file}`; the diff text is never pasted into their prompts. Read `{diff_file}` yourself when you need the diff later in this workflow. If the diff is empty, HALT — there is nothing to review.

2. The claims file is input for one review lens, staged as a file so the other lenses never see it: set `claims_file` to its path, or `''` if there is none. Do not analyze or summarize it.

3. **Set the plan context.** `review_mode` = `no-plan`, `plan_file` = `''`.

4. If `{diff_file}` exceeds about 3000 lines, warn the user.

### CHECKPOINT

Present a summary before proceeding: diff stats (files changed, lines added/removed), `{review_mode}`, and the loaded ticket, plan, and context docs (if any).

## NEXT

Read fully and follow `.claude/skills/argus-review/step-02-review.md`
