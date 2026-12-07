# rename_03: FilenameUtils

`rename03_1.java` has 91 lines and `rename03_2.java` has 90. Both compile with `javac`.

## Source

Adapted from Apache Commons IO, `org.apache.commons.io.FilenameUtils`
(Apache License 2.0): https://github.com/apache/commons-io/blob/master/src/main/java/org/apache/commons/io/FilenameUtils.java

Rewritten from a few of the upstream methods (indexOfLastSeparator,
indexOfExtension, getName, getBaseName, getExtension, removeExtension,
getPath, isExtension) without the prefix handling, NTFS stream checks and
null-byte checks. It is not a verbatim copy; method names and behaviour follow
the upstream class.

## What this pair tests

3 renames:

- method name, declaration and every call site: `indexOfLastSeparator` to `lastSeparatorIndex` (4 lines)
- local variable: `extensionPos` to `dotIndex` (2 lines)
- method parameter of `isExtension`: `extension` to `ext` (3 lines)

2 non-rename edits (added, deleted or changed lines), so the tool also has to cope with shifted line numbers around the renames.

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- old line 3 deleted (unused import removed)
- old line 19 modified, now new line 18 (renamed `indexOfLastSeparator` to `lastSeparatorIndex`)
- old line 32 modified, now new line 31 (renamed `extensionPos` to `dotIndex`)
- old line 33 modified, now new line 32 (renamed `indexOfLastSeparator` to `lastSeparatorIndex`)
- old line 34 modified, now new line 33 (renamed `extensionPos` to `dotIndex`)
- old line 41 modified, now new line 40 (renamed `indexOfLastSeparator` to `lastSeparatorIndex`)
- old line 75 modified, now new line 74 (renamed `indexOfLastSeparator` to `lastSeparatorIndex`)
- old line 76 modified, now new line 75 (uses the named constant)
- old line 82 modified, now new line 81 (renamed `extension` to `ext`)
- old line 86 modified, now new line 85 (renamed `extension` to `ext`)
- old line 89 modified, now new line 88 (renamed `extension` to `ext`)
