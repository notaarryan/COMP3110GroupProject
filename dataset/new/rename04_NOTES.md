# rename_04: MutableInt

`rename04_1.java` has 112 lines and `rename04_2.java` has 113. Both compile with `javac`.

## Source

Adapted from Apache Commons Lang 3, `org.apache.commons.lang3.mutable.MutableInt`
(Apache License 2.0): https://github.com/apache/commons-lang/blob/master/src/main/java/org/apache/commons/lang3/mutable/MutableInt.java

Rewritten from the upstream class without the Mutable interface, the Number-
typed overloads and the getAndAdd/decrementAndGet family. It is not a verbatim
copy; method names and behaviour follow the upstream class.

## What this pair tests

2 renames:

- class name, declaration, constructors and every use: `MutableInt` to `MutableCounter` (8 lines)
- method parameter of `add`, `addAndGet` and `subtract`: `operand` to `delta` (6 lines)

2 non-rename edits (added, deleted or changed lines), so the tool also has to cope with shifted line numbers around the renames.

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- old line 9 modified, now new line 9 (renamed `MutableInt` to `MutableCounter`)
- old line 15 modified, now new line 15 (renamed `MutableInt` to `MutableCounter`)
- old line 18 modified, now new line 18 (renamed `MutableInt` to `MutableCounter`)
- old line 22 modified, now new line 22 (renamed `MutableInt` to `MutableCounter`)
- old line 26 modified, now new line 26 (renamed `MutableInt` to `MutableCounter`)
- new line 38 added (comment)
- old line 57 modified, now new line 58 (renamed `operand` to `delta`)
- old line 58 modified, now new line 59 (renamed `operand` to `delta`)
- old line 61 modified, now new line 62 (renamed `operand` to `delta`)
- old line 62 modified, now new line 63 (renamed `operand` to `delta`)
- old line 66 modified, now new line 67 (renamed `operand` to `delta`)
- old line 67 modified, now new line 68 (renamed `operand` to `delta`)
- old line 92 modified, now new line 93 (renamed `MutableInt` to `MutableCounter`)
- old line 93 modified, now new line 94 (renamed `MutableInt` to `MutableCounter`)
- old line 104 modified, now new line 105 (renamed `MutableInt` to `MutableCounter`)
- old line 110 modified, now new line 111 (toString uses Integer.toString)
