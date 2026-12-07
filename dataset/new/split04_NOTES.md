# split_04: UserValidator

`split04_1.java` has 67 lines and `split04_2.java` has 73. Both compile with `javac`.

## Source

Original code written for this dataset. It is not copied or adapted from an
existing open-source project; it follows the shape of ordinary application
code (input validation that collects error messages).

## What this pair tests

3 line splits:

- `if` condition split at `||` (3 lines)
- string concatenation split at `+` (3 lines)
- list initializer (`List.of` arguments) (2 lines)

2 non-split edits (added, deleted or changed lines), so the tool also has to cope with shifted line numbers around the splits.

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- new line 15 added (new constant)
- old line 24 split into new lines 25-27 (`if` condition split at `||`)
- old line 34 split into new lines 37-39 (string concatenation split at `+`)
- old line 36 modified, now new line 41 (literal 13 replaced by MIN_AGE)
- old line 65 split into new lines 70-71 (list initializer (`List.of` arguments))
