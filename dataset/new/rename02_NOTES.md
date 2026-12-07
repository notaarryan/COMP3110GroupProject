# rename_02: StringUtils

`rename02_1.java` has 85 lines and `rename02_2.java` has 85. Both compile with `javac`.

## Source

Adapted from Apache Commons Lang 3, `org.apache.commons.lang3.StringUtils`
(Apache License 2.0): https://github.com/apache/commons-lang/blob/master/src/main/java/org/apache/commons/lang3/StringUtils.java

Rewritten from a handful of the upstream methods (isEmpty, isBlank,
abbreviate, countMatches, repeat, leftPad, defaultIfEmpty), each reduced to
its simplest overload. It is not a verbatim copy; method names and behaviour
follow the upstream class.

## What this pair tests

2 renames:

- method name, declaration and every call site: `isEmpty` to `isNullOrEmpty` (5 lines)
- method parameter of `abbreviate`: `str` to `text` (6 lines)

2 non-rename edits (added, deleted or changed lines), so the tool also has to cope with shifted line numbers around the renames.

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- old line 12 deleted (unused constant removed)
- old line 17 modified, now new line 16 (renamed `isEmpty` to `isNullOrEmpty`)
- old line 22 modified, now new line 21 (renamed `isEmpty` to `isNullOrEmpty`)
- old line 33 modified, now new line 32 (renamed `str` to `text`)
- old line 35 modified, now new line 34 (renamed `isEmpty` to `isNullOrEmpty`; renamed `str` to `text`)
- old line 36 modified, now new line 35 (renamed `str` to `text`)
- old line 41 modified, now new line 40 (renamed `str` to `text`)
- old line 42 modified, now new line 41 (renamed `str` to `text`)
- old line 44 modified, now new line 43 (renamed `str` to `text`)
- new line 46 added (comment)
- old line 48 modified, now new line 48 (renamed `isEmpty` to `isNullOrEmpty`)
- old line 83 modified, now new line 83 (renamed `isEmpty` to `isNullOrEmpty`)
