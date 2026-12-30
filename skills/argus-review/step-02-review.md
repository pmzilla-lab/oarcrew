---
failed_layers: '' # set at runtime: comma-separated list of lenses that failed or returned empty
---

# Step 2: Review

## INSTRUCTIONS

1. The review lenses are listed below. For each lens:
   - `Run only when` present and not satisfied by the current context (`{review_mode}`, `{plan_file}`, `{ticket_file}`, `{verbatim_intent}`) → skip the lens and tell the user which lens was skipped and why.
   - otherwise → the lens is active.

2. Announce skipped lenses first, substitute the runtime placeholders (`{diff_file}`, `{claims_file}`, `{plan_file}`, `{ticket_file}`, `{verbatim_intent}`) into each lens's instruction. `{diff_file}`, `{claims_file}`, `{plan_file}`, and `{ticket_file}` are paths: substitute the absolute path and let the lens read the file. `{verbatim_intent}` is the Description, Requirements and Acceptance Criteria sections of `{ticket_file}` when it is the story file, with the epic's Requirements lines in its `covers`; when it is the epic file of an entry with no file, the entry's `title`, `description` and `verify` from `find`, with the epic's Requirements lines in the entry's `covers`; else the intent section of `{plan_file}` if it has one, else the user's or conversation's own words on what the change is for, substituted inline as text; a request to review something is not an intent. For any other customized instruction, execute it as written.

#### Blind Hunter (`blind-hunter`)

Run this lens yourself, in this context; do not spawn a subagent. It is the first lens played, on the diff alone: before you read the extract of main or the claims file.

Conduct a review of CONTENT.
Look for what's missing, not only what's wrong.
Compute your finding floor N from the diff file's size: N = min(floor(sqrt(kB) + 1), 10), where kB is the file's size in kilobytes. State the arithmetic in one line, then find at least N issues to fix or improve.
Keep a Markdown list of findings only — no severity, priority, or ranking.
If the content is empty, stop and say so.
If you have zero findings, re-check and keep thinking; do not stop with an empty list.

CONTENT: the unified diff at `{diff_file}`. Read that file — it is the content under review.

Review by inspection only. Do not modify code, run builds or tests, or invoke quality gates. Do not invoke any skill. Keep your findings as text for the triage; do not route them through any findings-reporting tool the host may offer.

#### Edge Case Hunter (`edge-case-hunter`)

Run this lens yourself, in this context; do not spawn a subagent. It is the last lens played.

Read `.claude/skills/argus-review/review-prompts/edge-case-hunter.md` completely and follow it as your review instructions.

claims_file (leave unread until your instructions call for it): {claims_file}

Review content: the unified diff at `{diff_file}`. Read that file — it is the content under review.

Review by inspection only. Do not modify code, run builds or tests, or invoke quality gates. Do not invoke any skill. If the instruction file is unreadable, report that exact failure and stop. Keep your findings as text for the triage; do not route them through any findings-reporting tool the host may offer.

#### Verification Gap Reviewer (`verification-gap`)

Run this lens yourself, in this context; do not spawn a subagent. It is played after the Blind Hunter.

Read `.claude/skills/argus-review/review-prompts/verification-gap.md` completely and follow it as your review instructions.

Review content: the unified diff at `{diff_file}`. Read that file — it is the content under review.

Review by inspection only. Do not modify code, run builds or tests, or invoke quality gates. Do not invoke any skill. If the instruction file is unreadable, report that exact failure and stop. Keep your findings as text for the triage; do not route them through any findings-reporting tool the host may offer.

#### Intent Alignment Auditor (`intent-alignment`)

Run only when: an intent is available: the ticket's Requirements, the plan's intent section, or the user's or conversation's own words on what the change is for

Run this lens yourself, in this context; do not spawn a subagent. It is played after verification-gap.

Act as an intent-alignment auditor. Here is the verbatim intent this work started from:

{verbatim_intent}

The diff is the unified diff at `{diff_file}`. Read that file — it is the change under review.

Your task is strictly descriptive — do not prescribe additional work. Report: (1) the defensible readings of the intent, enumerated; (2) which reading this diff implements; (3) where the readings and the diff diverge — specifically, which surface the intent's expectations live at versus which surface the diff's changes and its tests exercise.

Review by inspection only. Do not modify code, run builds or tests, or invoke quality gates. Do not invoke any skill. Keep your findings as text for the triage; do not route them through any findings-reporting tool the host may offer.

4. **Lens failure handling**: If any lens fails, times out, or returns empty results, append the lens's `name` to `failed_layers` (comma-separated) and proceed with findings from the remaining lenses.

5. Collect all findings from the completed lenses, keeping track of each finding's originating lens `id`.

## NEXT

Read fully and follow `.claude/skills/argus-review/step-03-triage.md`
