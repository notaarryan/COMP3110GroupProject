# rename_01: StopWatch

`rename01_1.java` has 111 lines and `rename01_2.java` has 112. Both compile with `javac`.

## Source

Adapted from Apache Commons Lang 3, `org.apache.commons.lang3.time.StopWatch`
(Apache License 2.0): https://github.com/apache/commons-lang/blob/master/src/main/java/org/apache/commons/lang3/time/StopWatch.java

Rewritten from the upstream class and cut down to its core state machine
(start, stop, split, suspend, resume, reset); the split state, formatting
helpers and wall-clock times were dropped. It is not a verbatim copy; method
names and behaviour follow the upstream class.

## What this pair tests

3 renames:

- field: `startTime` to `startNanos` (6 lines)
- local variable: `sw` to `watch` (3 lines)
- method parameter: `timeUnit` to `unit` (2 lines)

2 non-rename edits (added, deleted or changed lines), so the tool also has to cope with shifted line numbers around the renames.

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- old line 16 modified, now new line 16 (renamed `startTime` to `startNanos`)
- old line 22 modified, now new line 22 (renamed `sw` to `watch`)
- old line 23 modified, now new line 23 (renamed `sw` to `watch`)
- old line 24 modified, now new line 24 (renamed `sw` to `watch`)
- old line 32 modified, now new line 32 (error message expanded)
- old line 34 modified, now new line 34 (renamed `startTime` to `startNanos`)
- new line 51 added (reset() also clears the stop time)
- old line 73 modified, now new line 74 (renamed `startTime` to `startNanos`)
- old line 79 modified, now new line 80 (renamed `startTime` to `startNanos`)
- old line 84 modified, now new line 85 (renamed `startTime` to `startNanos`)
- old line 91 modified, now new line 92 (renamed `timeUnit` to `unit`)
- old line 92 modified, now new line 93 (renamed `timeUnit` to `unit`)
- old line 99 modified, now new line 100 (renamed `startTime` to `startNanos`)
