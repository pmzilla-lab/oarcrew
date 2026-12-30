# Quality grid

A documented rule of the project wins over every line below. Skip what a tool already enforces. Each sign is a judgement, not a violation: report it with the place and the harm.

| Sign | Usual remedy |
|---|---|
| A name that does not say what the thing does or holds | rename; no honest name means the design is unclear |
| The same logic in two places | extract it, or reuse the existing helper |
| A function busier with another object's data than its own | move it to that data |
| Values that always travel together | make them one type |
| A bare string or number standing for a domain idea | give the idea its type |
| The same branching repeated on the same value | one table or one dispatch point |
| One change forcing edits in many places | gather what changes together |
| One file changed for unrelated reasons | split it |
| Option, hook or layer that nothing uses now | delete it |
| Long chain of accesses the caller should not know | one method that hides the walk |
| Something that only passes calls on | call the target directly |
| A child that ignores most of what it inherits | compose instead |

Also:

- An error swallowed, a failure case ignored, a silent fallback that hides an unclear rule.
- Logic of one feature placed in a shared module; a new condition bolted onto an unrelated flow.
- For a simplification, say how, and whether complexity shrinks or only moves.
- What is built beyond the need of the change (a layer, an option, a check nobody asked for).

## Sources

- mattpocock/skills, `code-review`, commit `a4351dd`, MIT: two separate axes and the twelve signs, after M. Fowler, _Refactoring_.
- addyosmani/agent-skills, `code-review-and-quality`, commit `702dac3`, MIT: remedies, complexity moved or removed, pre-existing defects apart, zero findings.

Both reworded.
