---
name: test-design
description: Walk the cases of a spec and derive test cases by a systematic technique. Use before a spec is validated, and before writing the tests of a rule, a form, a calculation or a workflow.
---

# Test design

## Can it be tested?
- Each scenario has an observable result, pass or fail, one behaviour.
- Flag every word that cannot be checked ("fast", "appropriate", "all", "if needed", an undefined term) and propose a precise wording.
- A rule or an expected value you do not know is a question, never an invention.

## Pick the technique by the shape of the rule
| Shape | Technique |
|---|---|
| number, date, length | classes of values, then just below, on and just above each limit |
| several conditions together | decision table |
| object that changes status | states and transitions, forbidden and repeated ones included |
| many independent options | pairs |
| calculation, sorting, encoding | a property true for every input, plus hand-computed examples and rounding edges |
| list | none, one, many, maximum, duplicates, order |
| access rights | role by action, the refusals first |

Show the model (classes, table or states) before the cases.

## Missing cases to look for
Empty or null, too long, duplicates, double action, two users at once, a failing dependency, partial write, retry, cancel, data created before the change, time zones and date or decimal formats.

## Where the case must hold

- When a default or a bound moves, act as a reader of the error texts, the examples and the pages would: do what they advise and see that it still works.
- Where the rule limits what may be typed or sent, add an input that a lenient parser would happily turn into something valid, although the rule says no.
- List the ways in that the spec promises for a named case, shortcuts and blank screens among them, and test each one as the user sees it; a green test on an internal function says nothing about them.

One invalid value per case, so a failure points to one cause. Every case has an exact expected result taken from the spec.

## Sources

Ideas rewritten from the sources below, all under the MIT licence (read in each repository's LICENSE). Where a source differs from your agent sheet, the sheet prevails.

- RobinBeraud/claude-qa-skills, `test-design-techniques`, `story-testability-review`, commit 1f963f2
- petrkindlmann/qa-skills, `exploratory-testing`, commit 8dc687d

License texts: `LICENSE-third-party.txt` beside this file.
