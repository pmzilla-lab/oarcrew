---
name: archi-system-design
description: Design method for the architect. Problem and limits, numbers, two or three options with the simplest among them, decision, failure modes, rollout and rollback. Use for a design.md of a new feature or screen, or for an architecture framing.
---

# System design

Aim for the simplest architecture that holds the expected load, with the thresholds at which to change it.

## Where the result goes

- A new feature or a new screen: the change's `design.md`, except `## Tests` and the demo data, which belong to Ada. Sections: options, choice, new or changed public interfaces (name, inputs, outputs, errors), thresholds, errors and exit codes, risks, rollout and rollback, "{{documents.consumer_section}}".
- A framing: the file the brief names, with options, consequences and one recommendation per question. The author decides.

No other design document is created.

## Steps

1. **Read before asking.** The proposal, `ux.md` if a screen changes, the register, the specs in force and the code. What they settle is not asked again; a contradiction goes back to its author, it is not resolved here.
2. **Stop cases.** Stop and report before designing if the goal is unclear, if requirements are incompatible, or if the design would collect or process health data that no recorded decision of the author covers. A project that holds no health data as such, or a processing already decided, goes on; masking and the other protections apply unchanged.
3. **Gather the evidence** as in `references/evidence.md`.
4. **Set the depth** with `references/levels.md`, and read the matching part of `references/products.md`.
5. **Put numbers.** Every load or performance requirement has a number, or the word "assumed" with what changes if it is ten times wrong. Show the inputs of an estimate, peak included.
6. **Compare two or three real options,** the simplest one among them and, when it is real, doing nothing. For each: what it is good at, what it costs to build and run, what breaks first.
7. **Decide or recommend.** For each structuring choice: one credible alternative, the reason that tipped it, what is given up, and the threshold at which to revisit.
8. **Detail the choice.** Components, data and their owner, interfaces, then, for every dependency, what a slowdown, an outage or a wrong answer does to the user. Read `.claude/skills/archi-security-review/SKILL.md` when data crosses a trust boundary.
9. **Plan the change from today's state.** Migration of existing data, rollback at each step, and the check that allows the next step. Say what must be observed to know the thresholds hold.
10. **Order the page.** Riskiest hypotheses first. Dependencies between parts are flagged for the slicing: Ada proposes the slices, Ulysses orders them.

## Limits of the design

- Decide the points where parts built separately would fail to fit together; what stays within one module belongs to whoever writes it.
- Prefer what the project already runs. A new technology or a separate service needs a measurable need.
- Size for about ten times today's load, not a thousand.
- Never describe tables or interfaces for work that is only foreseen.
- Put no secret, no real data and no personal name in the page.
- A real limit that breaks the screen goes back to Nausicaa.

## Done when

- Two builders following the page could not build incompatible things.
- Each number is measured, sourced or marked "assumed"; each claim about the code is cited.
- Each choice that is hard to undo has its alternative and its threshold.
- Every requirement of the proposal and every state of the screen has a place in the design, or is written as not built, with the reason.

## Sources

- nathan-nunana/engineer-skills, skill `system-design`, commit `9f7d7f1`, MIT licence (Copyright (c) 2026 nathan-nunana). Adapted and rewritten.

License texts: `LICENSE-third-party.txt` beside this file.
