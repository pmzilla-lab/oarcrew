---
name: estimation
description: Count the steps of each ticket, propose the capacity of a release from measured durations and fill the release in the order of the queue. Used by Ulysses when the user asks how much fits in a release or what a ticket takes.
---

# Estimation

A step is a run (tests before a push), a pass (complete pass of the main branch) or a review (one review round). A gesture is an action only the user can make. Computing time is machine and agent time, in minutes. Nothing is written to a ticket.

## Measures

The medians and the computing times of releases are read only in this document: {{documents.step_medians}}. If the mark of a setting left out stands there instead of a file, every computing time and the capacity are then `unknown`. It holds two tables:

- medians: type of subject, step, median in minutes, number of measures, end of the 7-day window;
- published releases, oldest first: release, computing time in minutes, number of tickets, number of steps without a measure.

A row of medians is current until its window ended more than 7 days ago; after that it is too old and counts as absent. A past release does not expire.

## 1. One line per ticket

Give for each ticket one line with its type of subject, its numbers of runs, passes, reviews and gestures, its computing time and what blocks it. Count from the `tasks.md` of the ticket when it exists, otherwise from its text. Each count is one number, or a low and a high number with the reason. A count nobody can justify is `unknown`.

The computing time is the sum, over its runs, passes and reviews, of the number of steps times the 7-day median of that step for its type of subject, once with the low counts and once with the high counts. A step counted zero needs no median. A pass shared by several tickets is counted in each.

When one step has no justified count or no current median, the computing time is `unknown` with what is missing: `unknown: no measure for <type of subject>` or `unknown: number of <step>`, and a row that is too old is named as too old. The counts are still given. Never replace it with a guess, a partial sum or the median of another type.

## 2. Gestures, people and dates

Gestures are a number only, outside every computing time, said beside the total of the release. Give no duration, pace or comparison of a person. Do not use a row whose step is `gesture`, or that names a person; say that one row was left out, without its value or the name (with several, say how many).

Give no arrival date, no arrival time and no number of days for a ticket or a release. The end of a window dates a measure, never an arrival. Asked when a ticket will be ready, answer with its remaining steps, its gestures, its blockers and its computing time, and say that no date is given.

## 3. Propose the capacity

1. Leave out a release with a step without a measure, and say which was left out.
2. Take the latest three published releases that remain, or the one or two there are.
3. Propose the median of their computing times; for two, half their sum, rounded down. Write `capacity proposed: <minutes> min, median of <releases>`.
4. With none, write `capacity: unknown, no measured release`, give no figure and fill no release: the author may give one.

Ask the author to accept or change the proposal. Only that answer, or the figure the author gives, is the capacity. Until then, give the lines of the tickets and fill no release.

## 4. Fill the release

Take the tickets in the order of the queue, never moving a later one ahead of one that does not fit.

1. Pass over a ticket whose computing time is unknown, or with an open blocker that is not earlier in the same content.
2. Announced content: add the high times and stop at the first ticket that goes over the capacity. A total equal to the capacity fits.
3. High end: do the same with the low times.
4. List every other ticket in the order of the queue: `possible` for one that fits only with the low times, and the reason for one passed over (unknown, or blocked, with its blocker named).

Give the total of the announced content against the capacity, and its gestures. When nothing fits, say that nothing is announced and how much the first ticket needs at most.
