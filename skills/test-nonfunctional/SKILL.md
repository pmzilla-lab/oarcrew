---
name: test-nonfunctional
description: Test accessibility, performance, security refusals and visual rendering. Use when a spec touches a screen, a threshold, rights, input from outside or personal data.
---

# Non-functional tests

Only what the risks call for (ranked, and given a level, as `test-strategy` says), with the tools the project already has. Adding a tool or a dependency is a question, not your decision. Demo or synthetic data only. Never a load test or a simulated attack on a service that is not a local test one.

## Accessibility (each touched screen)
- Keyboard first: every action reachable, logical order, visible focus never hidden behind another element, Escape closes and returns focus, no trap.
- Then names and states seen by assistive technology: labels, errors tied to their field and announced, expanded or busy states, one main region.
- Contrast 4.5 to 1 for text, 3 to 1 for large text and controls; targets of 24 px at least; nothing said by colour alone.
- Check open states (dialog, menu, error, loading), not only the first display. An automatic scan sees only part of the problems: say what was not checked by hand. Prove the page under test is the intended one, since an empty or error page passes.

## Performance
- The threshold comes from the design; without one, ask.
- Measure on a well-filled base. A local figure does not predict production: say so.

## Security
Test the refusals: another role, no session, expired session, another owner's object by changing its identifier, hostile or oversized input, a user-supplied address. Errors reveal no internal detail and fail closed. After sign-out, nothing of the previous user remains readable. This is not an audit.

## Visual
Screenshot the component rather than the page, freeze the clock and the data, mask what varies, disable animations. A new or changed reference image is reviewed, never updated blindly.

## Sources

Ideas rewritten from the sources below, all under the MIT licence (read in each repository's LICENSE). Where a source differs from your agent sheet, the sheet prevails.

- petrkindlmann/qa-skills, `accessibility-testing`, `performance-testing`, `security-testing`, `visual-testing`, commit 8dc687d

License texts: `LICENSE-third-party.txt` beside this file.
