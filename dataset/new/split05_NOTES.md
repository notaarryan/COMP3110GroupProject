# split_05: CsvImporter

`split05_1.java` has 77 lines and `split05_2.java` has 87. Both compile with `javac`.

## Source

Original code written for this dataset. It is not copied or adapted from an
existing open-source project; it follows the shape of ordinary application
code (a CSV reader with header checks and per-row error handling).

## What this pair tests

4 line splits:

- list initializer (`List.of` arguments) (4 lines)
- method signature, one parameter per line; `int maxRows` also changed to `long maxRows` (4 lines)
- stream pipeline, one call per line (4 lines)
- long constructor argument list (2 lines)

2 non-split edits (added, deleted or changed lines), so the tool also has to cope with shifted line numbers around the splits.

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- old line 17 split into new lines 17-20 (list initializer (`List.of` arguments))
- old line 28 split into new lines 31-34 and modified (method signature, one parameter per line; `int maxRows` also changed to `long maxRows`)
- old line 29 deleted (debug print removed)
- new line 35 added (reset the rejected-row counter)
- old line 57 split into new lines 63-66 (stream pipeline, one call per line)
- old line 68 split into new lines 77-78 (long constructor argument list)
