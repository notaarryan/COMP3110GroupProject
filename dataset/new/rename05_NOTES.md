# rename_05: CircularFifoQueue

`rename05_1.java` has 118 lines and `rename05_2.java` has 118. Both compile with `javac`.

## Source

Adapted from Apache Commons Collections 4, `org.apache.commons.collections4.queue.CircularFifoQueue`
(Apache License 2.0): https://github.com/apache/commons-collections/blob/master/src/main/java/org/apache/commons/collections4/queue/CircularFifoQueue.java

Rewritten from the upstream class without the Queue/Collection interfaces,
iterator and serialization; add() and remove() call increment() directly. It
is not a verbatim copy; method names and behaviour follow the upstream class.

## What this pair tests

3 renames:

- field: `elements` to `buffer` (9 lines)
- method name, declaration and every call site: `increment` to `nextIndex` (3 lines)
- local variable: `sz` to `count` (3 lines)

3 non-rename edits (added, deleted or changed lines), so the tool also has to cope with shifted line numbers around the renames.

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- old line 15 modified, now new line 15 (renamed `elements` to `buffer`)
- new line 16 added (field comment)
- old line 26 modified, now new line 27 (renamed `elements` to `buffer`)
- old line 27 modified, now new line 28 (renamed `elements` to `buffer`)
- old line 57 modified, now new line 58 (renamed `elements` to `buffer`)
- old line 58 modified, now new line 59 (renamed `increment` to `nextIndex`)
- old line 66 modified, now new line 67 (renamed `sz` to `count`)
- old line 67 modified, now new line 68 (renamed `sz` to `count`)
- old line 69 modified, now new line 70 (renamed `sz` to `count`)
- old line 72 modified, now new line 73 (renamed `elements` to `buffer`)
- old line 79 modified, now new line 80 (renamed `elements` to `buffer`)
- old line 86 modified, now new line 87 (renamed `elements` to `buffer`)
- old line 91 modified, now new line 92 (error message reworded)
- old line 93 modified, now new line 94 (renamed `elements` to `buffer`)
- old line 95 modified, now new line 96 (renamed `elements` to `buffer`)
- old line 96 modified, now new line 97 (renamed `increment` to `nextIndex`)
- old line 102 deleted (stale comment removed)
- old line 103 modified, now new line 103 (renamed `increment` to `nextIndex`)
