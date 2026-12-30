---
name: pm-discovery
description: Frame a need before any solution - state the problem, check the evidence, weigh whether it is worth solving and name the riskiest assumptions. Use for a new feature or a new screen.
---

# Product discovery

Start from the problem, not from a solution. Invent nothing and keep it short. You recommend; the author decides. Stay at the level of the proposal: a screen or design detail goes to the questions, for Nausicaa or Epeios.

## Evidence

Write the level next to each claim: observed, measured, published, reported or assumed. A published claim also says strong (several independent studies agree, method readable), medium (one serious study, or current official documentation) or weak (open survey, single case, study paid by a seller). An opinion is reported; a claim whose origin cannot be found is assumed. What people did weighs more than what they say they would do: a struggle seen or time spent on a workaround counts for more than an opinion. Roles only, never names. No real data.

## Published studies and market

One search, run by Telemachus. Its rules, from the questions to write before asking for it to the way to read it back, are in the skill `research` (`.claude/skills/research/SKILL.md`): read it with Read.

## 1. The need behind the request

- Phrase the problem as something a person cannot do ("I cannot..."), never as a feature.
- A request is one solution: write the need behind it, then group requests that share a need.
- Name the desired outcome, one only.
- List the workarounds used today. None found counts against the need.

## 2. Is it worth solving

Rate each from 1 to 5, each with its evidence:

| Criterion | 5 | 1 |
|---|---|---|
| Frequency | daily | rarely |
| Intensity | blocks critical work, real loss | barely noticeable |
| Workarounds | built or paid for one | never tried |
| Fourth, product sold to others: willingness to pay | already pays for a partial solution | never considered it |
| Fourth, internal tool: time saved or risk avoided | large recurring time, or a serious risk removed | none that can be named |

For an internal tool never use willingness to pay: it would reject every good internal tool.

Score = the four multiplied. 250 or more: strong signal. 100 to 249: promising, name the criterion that lacks evidence. Under 100: recommend reframing or not doing it. A score built on assumptions is labelled so and decides nothing alone. Saying no is a normal result: it is raised when the release is composed.

## 3. Opportunities and answers

- Opportunities are needs, not features. To compare them, with importance and satisfaction between 0 and 1: score = importance x (1 - satisfaction).
- Name at least three answers to the chosen need, "do nothing" included, before recommending one. Name them; do not design them.

## 4. Assumptions

List what must be true: value (will people use it), usability (will they manage), viability (is it worth its cost, is it compliant), feasibility (ask Epeios), ethics (should it be done at all). For a new product only, add go-to-market, strategy and team.

Give each a confidence from 1 to 10. Order them for testing:

- impact = opportunity score x number of people affected;
- risk = (1 - confidence / 10) x effort, effort from 1 to 10 as Epeios estimates it, or marked assumed.

Divide the confidence by 10 first: "1 - confidence" on a 1 to 10 scale is negative.

| | Low risk | High risk |
|---|---|---|
| High impact | proceed | test first |
| Low impact | wait | drop |

The grid never drops an assumption about compliance, ethics or security: whatever its impact and risk, it is tested or put to the author.

For each assumption to test: the cheapest test that observes behaviour, its metric, its success threshold, and what would disprove the assumption. An interview is an option, only when existing sources do not settle the question.

## Output, in the sections of the proposal

Problem, hypotheses (riskiest first, each with what would disprove it) and questions, with one recommendation per question of the author's domain.

## Sources

- phuryn/pm-skills, commit `9af7bfd`, MIT: `opportunity-solution-tree`, `analyze-feature-requests`, `identify-assumptions-new`, `prioritize-assumptions` (risk formula corrected).
- assimovt/productskills, commit `66f9cee`, MIT: `problem-validation` (fourth criterion changed for internal tools).
- License texts: `LICENSE-third-party.txt` beside this file.
