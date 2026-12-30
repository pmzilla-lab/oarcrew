---
name: archi-diagrams
description: Diagrams as text (Mermaid) for a design. One question per diagram, labelled arrows, visible trust boundaries. Use when a picture says which parts talk to which, in what order, or where data goes.
---

# Diagrams

A diagram answers one question for one reader. No question, no diagram.

## Which one

| Question | Diagram |
|---|---|
| Who and what uses the system? | context |
| What runs, and how do the parts talk? | containers |
| What happens, in order? | sequence |
| Where does it run? | deployment |
| Where does data go and stay? | data flow |
| Which entities and links? | entity relationship |
| Which states, and what moves between them? | state |

By level (see `.claude/skills/archi-system-design/references/levels.md`): context and containers when the shape changes, deployment from level 2, data flow at level 3.

## Rules

- Write the question as a caption.
- About 12 nodes at most; beyond that, split by level or by path.
- Every arrow says what flows, and how when it matters.
- Show trust boundaries and outside systems.
- Do not mix levels. Use the names of the code; mark a guess with "?".
- A legend when a shape or a colour means something; never colour alone.
- A failure path that matters gets its own sequence diagram.

Syntax: `references/mermaid.md`. No tool is installed or run to render: check the syntax by reading and say that the diagram was not rendered.

## Sources

- nathan-nunana/engineer-skills, skill `architecture-diagrams`, commit `9f7d7f1`, MIT licence (Copyright (c) 2026 nathan-nunana). Adapted and rewritten.

License texts: `LICENSE-third-party.txt` beside this file.
