---
name: archi-security-review
description: Security questions of a design, before code exists. Assets, trust boundaries, who must be refused, plausible threats and their control. Use when a design handles sign-in, rights, personal data, files, incoming calls from outside or a language model. It does not replace the review of the code.
---

# Security of a design

Defensive work only. The review of the code stays with Argus; this finds what the design must settle.

## Steps

1. **Assets and attackers.** What someone would want (data, credentials, money, the power to act as another), and who could try: anonymous, signed-in user, administrator of another client, a compromised dependency. Say what is out of scope.
2. **Trust boundaries.** Each flow that crosses one: user to service, service to database, code to outside package, untrusted text to a model. For each, say how the caller is known and **who must be refused**.
3. **Threats on those flows only:** pretending to be another, altering, denying having acted, reading what should be hidden, blocking the service, gaining rights. Write a threat only with a plausible path, and its control or "none".
4. **Write in design.md:** for each threat without control, who can do what, with what effect, the control chosen and the test that would fail without it. Ada turns it into a scenario.

## Questions

- Are access rights checked on the server, on every entry to the same object (list, export, search, background job)?
- Is the identity of the client taken from the session, never from what the caller sends?
- Is every route closed by default? Does a failed check refuse?
- Where does input end up: query, command line, file path, outside address, page?
- Where are secrets kept, and can one be replaced without stopping everything? None in code, logs, addresses or error messages.
- What is logged for a sensitive action, and what must never be logged? How long is data kept, and how is it deleted?
- On a mobile device: where are tokens stored, and what is left after sign-out?
- With a language model: does one session hold private data, untrusted text and a way to send data out? If so, remove one. Model output is untrusted input; an action with outside effect needs an approval enforced in code, not in the instructions.

## Limits

- A protection of real data already in place is never removed or lowered by a design.
- No attack code, no secret and no real data in the page.
- A point that cannot be checked is written "not verified", with what would settle it.

## Sources

- nathan-nunana/engineer-skills, skill `security-review`, commit `9f7d7f1`, MIT licence (Copyright (c) 2026 nathan-nunana). Adapted to design and rewritten.

License texts: `LICENSE-third-party.txt` beside this file.
