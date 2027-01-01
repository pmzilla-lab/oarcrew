---
name: ticket-triage
description: Sort the tickets of a project by what was really delivered, with proof, and close what is done without ever deleting. Use when the user asks to triage, sort or clean up the tickets.
---

# Ticket triage

Read the tickets, open and closed, through `{{tools.tracker}}`, each with its text and comments; if that names a missing setting instead of a tool, stop and name it. If it cannot give a ticket's text, say so and ask the user how to get it; a ticket whose text was not read is Doubt, never Delivered. Triage changes no code and runs no test. Nothing is written to a ticket before the inventory is shown.

## 1. Inventory (a script, or Haiku)

Say first which tickets are in scope; those left out are counted, not listed. One line per ticket, open and closed: number, short title, state, release, and where its number is cited: main branch, another branch, version tag, version notes, or nowhere. Read what each tag contains rather than guessing the release from a title.

## 2. Classify (Sonnet)

Each ticket gets one group.

| Group | Proof | Proposed action |
|---|---|---|
| Delivered | a commit on the main branch, a version tag or a version note that shows the ticket's "done when" is met | close an open ticket with that proof; keep a closed one closed |
| Branch only | the only commits are outside the main branch | keep |
| Not delivered | no citation and no evidence found | keep |
| Doubt | partial delivery, contradiction, or closed with no proof | the user decides |
| Duplicate, obsolete or useless | the other ticket or version named, or why it is no longer needed | the user decides; drop after their yes |
| To correct | release differs from the title, or one number used twice | propose the correction |

- A citation is not a proof: check the "done when" of the ticket against the main branch.
- No citation shows that nothing was found, not that nothing was done.

## 3. Settle the doubts (one Opus call)

Send all remaining doubts together, once, each with its ticket text and the evidence found. What stays in doubt goes to the user.

These three models are defaults; the user may name others.

## Bugs and improvements

- A bug: something the spec or the documentation promises does not work.
- An improvement: it works as intended and we want better.
- In doubt: improvement.
- In a product, a wrong figure or verdict is a bug that goes into a patch release, even if nothing crashes.

A bug carries the label `type:bug`, beside `type:idea` and `type:feature`, with the same label and definition for the workshop and the product. The label replaces the title prefix "Bug: ".

A bug that prevents working, or touches security or real data, goes into a patch release; other bugs and improvements wait for the next release.

New and open tickets are typed, not closed ones. A ticket that mixes both kinds is split only if one of its bugs must leave before the rest.

## 4. Report, then write

Give the counts by group, one row per ticket (number, title, state, kind, proof or "none found", proposed action), then the questions for the user, one line each; the tickets to give up stand in one single list, each with its reason, that the user answers in one go. End with what was not read or checked. The kind, bug or improvement, is a proposal for new and open tickets, empty for closed ones; its label is set by the project's ticket commands, only after the user's yes.

Never delete a ticket. A delivered ticket keeps closing by itself, with no question: the green pass closes it, or `python3 -I tools/ticket_life.py close --ticket <key> --proof-file <file>` with its proof. A ticket judged useless, duplicate or obsolete is closed only with the user's yes, asked on that single list, with `python3 -I tools/ticket_life.py drop --ticket <key> --reason-file <file>`, the user told that `drop` also removes the ticket's worktrees. Without the `ticket_life` section of `workshop.json` or `tools/ticket_life.py`, say so and leave both as proposals. A correction of release or number stays a proposal. Never use a `gh` command.
