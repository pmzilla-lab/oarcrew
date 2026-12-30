---
---

# Step 5: Present and Act

## RULES

- `{triage_file}` is the source for every finding below: its verdict, evidence, route, options, and rejection reason. Render from it, not from memory.
- No human can answer during this run: never ask and never HALT. The report text is the deliverable -- everything a reader must act on is in it, not only in files the run writes.

## INSTRUCTIONS

### 1. Clean review shortcut

If zero findings remain after triage (all rejected or none raised): state that.
Then proceed to section 5.

### 3. Present summary

Announce what was written:

> **Code review complete.** <D> `decision-needed`, <P> `patch`, <W> `defer`, <R> rejected.

The `Rejected` appendix is one line per rejected finding: `false` with its refutation, `low` with why it was not worth fixing. Without `plan_file`, it ends the chat listing.

The listing is the review itself. List `decision-needed` entries first, then `patch`, then `defer`, then the `Rejected` appendix, highest severity first within each. Each `decision-needed` entry carries its options and the recommended one and is marked open -- nothing was decided. Each `patch` entry carries its location and the fix.

If `plan_file` is set, add: `Findings written to {plan_file}.`
Otherwise add: `Findings are listed above. No plan was provided, so nothing was persisted.`

### 5. Handle `patch` findings

The first line of the file is the header of a review file, written exactly, in lowercase ASCII, fields in this order, separated by ` ; `:

`revue : forme=<forme> ; modele=<modele> ; sommet=<sommet> ; verdict=<verdict> ; bloquants=<n>`

The closed lists of `forme`, `modele`, `sommet` and `verdict` and the rule that links `verdict` to `bloquants` are those of the design of the change that defines the review header: copy no list from memory, read them in that design. The `sommet` field is the reviewed commit, from the full SHA below.

Then, right after the header, write one line per blocking finding, exactly `constat : <nature> ; <path> ; <reason>`, with `nature` one of `bug`, `faille`, `code-mort`, `garde-affaiblie` and a non-empty path and reason; the number of these lines equals `bloquants`, and there is none when the verdict is `passe`. The converter `{{tools.review_converter}}` reads these lines and refuses the review otherwise.

Then write one Markdown block a coding agent can fix the findings from without redoing the review. Name the base it was compared to by full SHA, and the reviewed commit the same way, or say that the change is uncommitted on top of the base. Then, for each `patch` finding (including any resolved from `decision-needed`): what is wrong and how you know; the files or symbols it touches; what the fixed code should do, as an outcome, not a recipe; and how to check the fix, including anything that has to be run to confirm the defect. If there are no `patch` findings, say so. Then, under their own headings, list the `decision-needed` findings still unresolved and the `defer` findings, each with its reason, so the agent knows they are not its to fix.

Nothing was run in this review, so never claim a fix works or a check passed.

Write the block with Write, only to the single path `brouillons/<key>/revue-<suffix>.md` that the session gives in the invocation as an absolute path (`<key>` and `<suffix>` are given, never invented). The triage file of step 03 (`{triage_file}`) is the review path with `.triage` before `.md`, in the same folder. Write no other file: no plan_file, no deferred-work.md, no other temporary file. If no path was given, show the block in this chat and say that no path was supplied.
