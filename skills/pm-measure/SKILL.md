---
name: pm-measure
description: Define how a new feature or screen is judged - one indicator, its counter-indicator and the threshold at which the work is dropped. Use when writing the measure of a proposal.
---

# Measure

Every measure answers: if this number changes, what will we do differently? Nothing: drop it. Totals that only go up (views, sign-ups, downloads) are vanity numbers.

## Write, in the measure and stop sections of the proposal

- One indicator of what people do, not of what was shipped, with its exact formula and how it can be obtained.
- Its current value, or "unknown". No target is set before the current value is known.
- The target.
- A counter-indicator that must not get worse. The indicator up and the counter-indicator down is a failure.
- When the result is looked at (a release or an event, not an invented date).
- The stop threshold, fixed before launch: under it, the work is changed or dropped.

With few users give counts ("3 out of 5"), not percentages, and recommend asking them; no A/B test without enough traffic. Delivery figures do not measure value. Never copy real data, names or tracker extracts to fill a measure: say where the source is.

An expected outcome with no observable signal is cut, or written as an open question. A measure that cannot be obtained is said to be so: the design has to make it possible, or another one is chosen.

## Sources

- assimovt/productskills, commit `66f9cee`, MIT: `metrics-framework`.
- Stop threshold, counts over percentages and confidentiality: the workshop's own rules.
- License texts: `LICENSE-third-party.txt` beside this file.
