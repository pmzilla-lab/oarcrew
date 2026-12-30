# Screen review

First state who uses it, to do what, on which device; say what you assumed.

1. Usability, with Nielsen's ten heuristics: the exact element, the heuristic, how often and how much it blocks.
2. Accessibility, WCAG 2.2 AA: contrast of text and controls, colour as the only signal, target size (24 by 24 CSS pixels at least; 44 is the stricter AAA level), focus order and visible focus, field labels and errors, headings, text alternatives, reflow at 320 pixels, zoom, reduced motion, screen reader, keyboard path.
3. States: empty, loading, error, refused access, success, and honest confirmations. A missing state is a finding.
4. Up to three things to keep.

Output: at most the ten most important issues, ordered: severity (high, medium, low, by frequency and impact, never taste), element, problem, heuristic or criterion, fix. Each fix is specific (a value, a label, a size, a sentence). Then "keep", then "to confirm on the real product". Invent no behaviour; pass nothing you did not verify.
