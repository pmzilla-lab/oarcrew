---
name: pm-prioritization
description: Decide what a problem is worth, then cut the scope to fit, with exclusions and risks named. Use to set the scope of a new feature or a new screen. It never orders the queue.
---

# Worth, then scope

Ulysses orders the queue and proposes each release, the author decides it: never rank subjects here.

## 1. What the problem is worth

Say first how much work the problem deserves (small, medium, large), then shape the scope to fit. This is not an estimate: give no duration and no date. If the smallest useful version does not fit, cut again or recommend dropping it.

Say whether the choice can be undone. Hard to undo (stored data, a public commitment, a core technology): name it, it needs more care and the author's decision. Easy to undo: keep the framing light.

## 2. Cut

For every item, in order:

1. Do people still get the value without it? Then it is not a must-have.
2. Can a working version ship without it? Then it leaves the first version.
3. Is it off the main path? Then defer it and write that it is deferred.
4. Compare with the baseline, which is nothing at all, not the ideal version.

Cut breadth, not quality: one case done well rather than three done badly; drop a whole surface (a settings page, a dashboard) in favour of a sensible default. More than five must-haves: the scope is not cut yet.

Never cut a protection of data, a permission, a refusal, accessibility, or the empty, loading, error and success states of what remains.

## 3. Write it down

- The scope, and what is excluded, as clearly as what is included. Test each exclusion: who would miss it, and what breaks for them.
- The known risks that could blow up the work, each with how to contain it.
- What would leave if something were added.

When the developer proposes a simpler need, assess it against the problem and give one recommendation.

## Sources

- assimovt/productskills, commit `66f9cee`, MIT: `scope-cutting`, `bet-sizing`.
- License texts: `LICENSE-third-party.txt` beside this file.
