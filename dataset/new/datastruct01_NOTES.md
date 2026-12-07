# datastruct_01: TaskQueue

`datastruct01_1.java` has 65 lines and `datastruct01_2.java` has 67. Both compile with `javac`.

## Source

Original code written for this dataset. It is not copied or adapted from an
existing open-source project.

## What this pair tests

2 data structure changes:

- `ArrayList` to `LinkedList` for the pending queue, including the lines that take from its front
- `ArrayList` to `LinkedHashSet` for the completed ids, including the duplicate check it replaces

2 other edits (added, deleted or changed lines).

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- new line 4 added (import for the new set type)
- new line 5 added (import for the new queue type)
- new line 7 added (import for the new set type)
- old line 12 deleted (unused constant removed)
- old line 14 modified, now new line 16 (`ArrayList` to `LinkedList`)
- old line 15 modified, now new line 17 (`ArrayList` to `LinkedHashSet`)
- old line 34 modified, now new line 36 (`LinkedList` front removal)
- old line 39 modified, now new line 41 (`LinkedList` front access)
- old line 44 deleted (now done by `Set.add` in the condition)
- old line 43 modified, now new line 45 (`Set.add` replaces the duplicate check)
- new line 46 added (a finished task is dropped from the queue)
