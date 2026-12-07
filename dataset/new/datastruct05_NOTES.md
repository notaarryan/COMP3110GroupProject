# datastruct_05: InvoiceFormatter

`datastruct05_1.java` has 64 lines and `datastruct05_2.java` has 64. Both compile with `javac`.

## Source

Original code written for this dataset. It is not copied or adapted from an
existing open-source project.

## What this pair tests

3 data structure changes, all `String` concatenation to `StringBuilder`:

- the header
- the item rows built in a loop
- the CSV line, including its separator handling

2 other edits (added, deleted or changed lines).

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- old line 19 modified, now new line 19 (`String` to `StringBuilder`)
- old line 20 modified, now new line 20 (`+=` to `append`)
- old line 21 modified, now new line 21 (`+=` to `append`)
- old line 22 modified, now new line 22 (convert the builder)
- old line 29 modified, now new line 29 (`String` to `StringBuilder`)
- old line 32 modified, now new line 32 (`+=` to `append`)
- old line 34 modified, now new line 34 (convert the builder)
- old line 42 deleted (debug print removed)
- old line 47 modified, now new line 46 (`String` to `StringBuilder`)
- old line 49 modified, now new line 48 (builder length check)
- old line 50 modified, now new line 49 (`+=` to `append`)
- old line 52 modified, now new line 51 (`+=` to `append`)
- old line 54 modified, now new line 53 (convert the builder)
- new line 57 added (total formatted to two decimals)
- old line 62 modified, now new line 62 (uses the formatted total)
