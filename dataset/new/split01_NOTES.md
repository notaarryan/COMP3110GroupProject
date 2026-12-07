# split_01: OrderService

`split01_1.java` has 74 lines and `split01_2.java` has 82. Both compile with `javac`.

## Source

Original code written for this dataset. It is not copied or adapted from an
existing open-source project; it follows the shape of ordinary application
code (a service class with records for its data and a map as its store).

## What this pair tests

3 line splits:

- method signature, one parameter per line (4 lines)
- `if` condition split at `&&` (3 lines)
- string concatenation split at `+` (2 lines)

3 non-split edits (added, deleted or changed lines), so the tool also has to cope with shifted line numbers around the splits.

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- new line 8 added (import needed by the new null check)
- old line 20 split into new lines 21-24 (method signature, one parameter per line)
- new line 28 added (null check on items)
- old line 29 modified, now new line 34 (order ids are now zero-padded)
- old line 36 split into new lines 41-43 (`if` condition split at `&&`)
- old line 56 split into new lines 63-64 (string concatenation split at `+`)
