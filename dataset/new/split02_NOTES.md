# split_02: SalesReport

`split02_1.java` has 65 lines and `split02_2.java` has 76. Both compile with `javac`.

## Source

Original code written for this dataset. It is not copied or adapted from an
existing open-source project; it follows the shape of ordinary application
code (a reporting class that mixes loops with stream pipelines).

## What this pair tests

3 line splits:

- stream pipeline, one call per line (9 lines)
- `while` condition split at `||` (2 lines)
- long constructor argument list (3 lines)

2 non-split edits (added, deleted or changed lines), so the tool also has to cope with shifted line numbers around the splits.

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- old line 22 deleted (debug print removed)
- new line 36 added (comment)
- old line 37 split into new lines 37-45 (stream pipeline, one call per line)
- old line 52 split into new lines 60-61 (`while` condition split at `||`)
- old line 59 split into new lines 68-70 (long constructor argument list)
