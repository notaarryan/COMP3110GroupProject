# datastruct_04: TrafficMeter

`datastruct04_1.java` has 65 lines and `datastruct04_2.java` has 66. Both compile with `javac`.

## Source

Original code written for this dataset. It is not copied or adapted from an
existing open-source project.

## What this pair tests

3 type changes:

- `int` to `long` for the byte total, including its local copies and return type
- `int` to `long` for the request counter
- `int` to `Integer` for the largest response, so "nothing seen yet" is `null`

2 other edits (added, deleted or changed lines).

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- old line 9 modified, now new line 9 (`int` to `long`)
- old line 10 modified, now new line 10 (`int` to `long`)
- old line 11 modified, now new line 11 (`int` to `Integer`)
- old line 20 modified, now new line 20 (error message includes the value)
- old line 24 modified, now new line 24 (`Integer` can be `null`)
- old line 32 modified, now new line 32 (return type `int` to `long`)
- old line 36 modified, now new line 36 (return type `int` to `long`)
- old line 44 modified, now new line 44 (`Integer` can be `null`)
- old line 55 modified, now new line 55 (local `int` to `long`)
- old line 62 modified, now new line 62 (`Integer` reset to `null`)
- new line 64 added (log the reset)
