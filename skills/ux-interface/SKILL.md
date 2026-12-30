---
name: ux-interface
description: Design screens, direction mock-ups and interface wording with exact labels and honest messages. Use when a screen is drawn or a label, message or button is written.
---

# Screens and wording

## Mock-ups

- Directions are different answers, not the same screen recoloured: they differ in hierarchy, density, order of actions or interaction.
- Each shows the same key screen, at a desktop width and a narrow one, with its filled state and at least one empty or error state.
- Use realistic invented content, never filler text and never real data.
- Self-contained SVG or static HTML files, no script, no network resource, written where your brief says. One line per direction says what it bets on.
- Check yourself what can be computed (exact wording, contrast, target sizes) before asking for a judgment. If you cannot render the file, say so.

## Wording

First name the moment: what just happened, who reads, what they need to do next. Then:

1. Say what happened, then what to do, in plain words, the main line under about 20 words.
2. Never claim what the product cannot know ("your mail app should open", not "sent").
3. No blame, no joke where data, money or errors are involved.
4. A button says what it does; a destructive one names the thing ("Delete 3 drafts").
5. A sensitive question says why it is asked and what happens if declined.
6. Clarity wins over personality.

Compare a plain, a warm and a short version, ship one with its reason in one line, and write that exact label in the UX content. Reviewing existing wording: quote each line, say what is wrong, give the rewrite.

## Sources

- miguelclavel/claude-skills-for-designers, commit `d9fa1aa`, MIT: `ux-copy`.
- Mock-up rules: the workshop's own.
- License texts: `LICENSE-third-party.txt` beside this file.
