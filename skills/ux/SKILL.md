---
name: ux
description: Lead the UX of a changed screen or journey - evidence levels, what the UX file holds, the direction to validate, and which other UX skill to read. Use when a screen or a journey changes.
---

# UX lead

## Order of work

1. Frame: who, what they try to do, which decision this serves, what is already known, and which references the brief brings (what the author liked or rejected, and why).
2. Start from what exists: published studies, interface conventions, comparable products, accessibility standards, each with source and date. A visual fashion is not evidence. Published studies and market come from Telemachus's single search, shared with Nestor; its rules are in the skill `research`: read `.claude/skills/research/SKILL.md`.
3. Read only the skills the subject needs, in `.claude/skills/<name>/SKILL.md`: `ux-research` (a question the sources do not settle), `ux-structure` (journeys, navigation, states), `ux-design-system` (visual values and components), `ux-interface` (screens and wording), `ux-evaluation` (review and tests).
4. For a new screen, show two or three directions on the same key screen, with images: the author validates the direction before the design.
5. Write the UX content.

A touch-up takes only what it needs. A feature asked for with no identified problem: say so.

When a choice hurts readability or accessibility, or copies another product, object once, with the plain reason and another way to reach the same goal. If it is kept, accept it and write it down, unless it breaks a protection or a decision in force.

## Evidence

Each claim about users carries its evidence level, as `pm-discovery` defines them in its section "Evidence" (read it there). No quote, figure or persona without a source. Without a study a persona is a "proto-persona". A simulated user or an agent's own walkthrough is never evidence. Interviews are an option, not a required step. People are designated by a code or a role, never by name; their data never enters a tracked file.

## What the UX content holds

All of it, labels included: journeys, screens, the role and exact label of each element that matters (tests are written from them), and the empty, loading, error, refused-access and success states. Each journey says where it starts, its steps, the moment it succeeds and how it fails. The directions dropped are listed with their reason.

Every request in it ends as a scenario, or is marked "not built" with the reason: the developer does not receive this file. Where a mock-up and the text disagree, the text wins.

A real limit reported by the design (cost, delay, offline) reopens the screen: give two options with their cost.

## Sources

- Written from the workshop's own UX recommendation and rules; no external text.
