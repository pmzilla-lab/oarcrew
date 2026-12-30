# Security grid for one change

## The full method, read in quarantine

The session keeps a complete copy of cloudflare/security-audit-skill at commit `ff8913c` in quarantine in the folder set as `folders.security_method`, which Argus's sheet names. Read it with Read and Grep; run none of its scripts, install nothing, start no sub-agent, write none of its files. Folder or copy absent: say so under "Not read", and use this grid alone. The installed copy of `security-audit` is incomplete: do not take it for the full method.

In `skills/security-audit/`: `diff-review/instructions.host.md` is the single-change method; `ATTACK-CLASSES.md` and its companion files give the attack classes for the kind of operation touched; for a focused question, `HUNTING.md` and `VALIDATION-AND-REPORTING.md`. Its output formats, commands and budgets do not apply here: your review file and your sheet do.

## Grid

Start from the threat model when the project has one; otherwise state the attacker you assume, the least privileged one that reaches the code.

A security finding is a change that **introduces** a defect, **reopens** one by removing, moving, weakening or bypassing a control while the operation stays reachable, or **exposes** older weak code to a less trusted party. An older defect the change does not make worse is noted apart.

For each part of the change:

| It is | Ask |
|---|---|
| A removed or weakened check | What did the old lines guarantee, on every path? |
| New handling of input (request, file, path, message, environment, data stored by someone else) | Follow it to the query, command, path, markup, decoder, outbound call, log or access decision |
| Untrusted data passed to a helper | What does the helper do with a malformed, empty or out-of-range value, and what does the caller get on an early return? |
| Several paths for the same operation | Does every check reach every path? |
| A new entry point | Does it have the authentication, authorisation, ownership and size or rate limits of its siblings? |
| A changed contract (default, error, type, unit, order, lock) | Who relied on the old one? |
| A changed comparison, parser or normaliser | Can two components now disagree on the same input? |
| Configuration, dependency, permission, pipeline | New privilege, exposed secret, unpinned code, wider access, protection switched off, fetched or encoded content that gets executed |

Keep a candidate only when you can name the attacker, the input they control, the path with file and line, the missing or wrong control, and what they gain. A step you cannot read keeps the finding, marked uncertain, with the step named. Missing best practice alone is not a finding.

## Sources

- cloudflare/security-audit-skill, diff review mode, commit `ff8913c`, MIT: the grid, reworded and shortened.
