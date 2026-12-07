# reorder_05: ReceiptExporter

## Source

Original Java code written for this dataset. Not copied or adapted from an external project.

`reorder05_1.java`: 40 lines. `reorder05_2.java`: 41 lines.

## Reorder edits

- Put List before Locale in the utility imports: old 1 → new 5; old 2 → new 4.
- Move the java.time import group ahead of java.util: old 4–6 → new 1–3.

## Edits

Line numbers are 1-indexed. The validator reads the incidental edits below. All mapped lines not listed as modified retain their text. No splits or merges.

- old line 26 modified, now new line 26 (add a colon between the item name and price)
- new line 38 added (explain use of Locale.ROOT)
