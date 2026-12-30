# What to compare and what is often forgotten

## Contradictions

| Between | Example |
|---|---|
| Problem and screen | the screen shows a function the scope excludes |
| Problem and design | the success measure needs data the design does not keep |
| Screen and design | the screen expects an immediate answer, the work is deferred |
| Any of them and what exists | a decision or spec in force already says otherwise |

## Forgotten cases

Go through each and write the case, or why it does not apply.

- Empty, loading, error and refused states.
- Roles: who may, who must be refused.
- Data: identity and uniqueness, life cycle, volume, retention, deletion.
- Limits: zero, one, many, the maximum, a missing or malformed value.
- A fixed set of values (statuses, types): the members the change does not mention.
- Twice at once, repeated, interrupted halfway.
- Outside service slow, down or wrong.
- What is observed (logs, measures) and what must never appear in it.
- Existing data and callers at the moment of the change, and the way back.

## Look for

The same requirement written twice; a term that drifts between files; a task naming a part that no file defines; a task ordered before what it needs; a placeholder left open.
