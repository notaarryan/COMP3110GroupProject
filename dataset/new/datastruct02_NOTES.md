# datastruct_02: Gradebook

`datastruct02_1.java` has 61 lines and `datastruct02_2.java` has 62. Both compile with `javac`.

## Source

Original code written for this dataset. It is not copied or adapted from an
existing open-source project.

## What this pair tests

2 data structure changes:

- array of scores (with its manual counter) to `List<Double>`, including every line that reads or writes it
- array of letter grade labels to `List<String>`

1 other edit (added, deleted or changed lines).

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- new line 3 added (import for the new list type)
- new line 4 added (import for the new list type)
- old line 10 modified, now new line 12 (array to `List`)
- old line 15 deleted (counter no longer needed with a list)
- old line 14 modified, now new line 16 (array to `List`)
- old line 25 modified, now new line 26 (list append replaces array write)
- old line 26 deleted (counter no longer needed with a list)
- old line 30 modified, now new line 30 (emptiness check on the list)
- old line 34 modified, now new line 34 (list size)
- old line 35 modified, now new line 35 (list read)
- old line 37 modified, now new line 37 (list size)
- old line 42 modified, now new line 42 (list size)
- old line 43 modified, now new line 43 (list read)
- old line 51 modified, now new line 51 (list read)
- old line 54 modified, now new line 54 (list read and size)
- new line 59 added (highest score added to the report)
- old line 59 modified, now new line 60 (report shows the highest score)
