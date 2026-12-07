# reorder_02: ReleaseSummary

## Source

Original Java code written for this dataset. Not copied or adapted from an external project.

`reorder02_1.java`: 46 lines. `reorder02_2.java`: 45 lines.

## Reorder edits

- Move the notice-rendering loop ahead of the independent fix-rendering loop: old 9–13 → new 14–18; old 14–18 → new 9–13.
- Move the notice-counting block before the fix-counting block: old 30–34 → new 25–29.

## Edits

Line numbers are 1-indexed. The validator reads the incidental edits below. All mapped lines not listed as modified retain their text. No splits or merges.

- old line 39 modified, now new line 39 (trim surrounding spaces on the display name)
- old line 43 deleted (remove a comment that repeated the ternary expression)
