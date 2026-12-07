# datastruct_03: Inventory

`datastruct03_1.java` has 70 lines and `datastruct03_2.java` has 68. Both compile with `javac`.

## Source

Original code written for this dataset. It is not copied or adapted from an
existing open-source project.

## What this pair tests

2 data structure changes:

- `HashMap` to `TreeMap` for the stock counts, including the code that relied on sorting the keys
- `HashMap` to `TreeMap` for the unit prices

1 other edit (added, deleted or changed lines).

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- old line 4 deleted (sorting no longer needed)
- old line 5 modified, now new line 4 (`HashMap` import replaced by `TreeMap`)
- old line 14 modified, now new line 13 (`HashMap` to `TreeMap`)
- old line 15 modified, now new line 14 (`HashMap` to `TreeMap`)
- new line 35 added (sanity check after a sale)
- old line 50 modified, now new line 50 (`TreeMap` keys are already sorted)
- old line 51 deleted (sorting no longer needed)
- old line 52 deleted (temporary list no longer needed)
- old line 56 modified, now new line 54 (`TreeMap` first key)
