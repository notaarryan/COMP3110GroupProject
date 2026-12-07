# wrap_03: MetricImporter

## Source

Original Java code authored for this evaluation dataset, not copied or adapted
from an external project. Models an ordinary application component.

`wrap03_1.java`: 49 lines. `wrap03_2.java`: 55 lines.

## Wrapping changes

Two wrap/unwrap operations; added wrapper lines have no old-line identity.
Reindented body lines retain their original identity, including closing braces.

- try/catch: skip an invalid metric and record its original input: old lines 10-11 now new lines 11-12.
- loop: import all input rows instead of only the first: old lines 16-17 now new lines 21-22.

## Edits

Line numbers are 1-indexed. The existing validator reads the entries below.
Every mapped old line not listed as modified is unchanged ignoring whitespace.
There are no splits or merges. The three incidental edits are one content tweak,
one deleted comment, and one added comment; wrapper edits are listed separately.

- old line 47 modified, now new line 53 (`return "metrics=" + count();` -> `return "imported=" + count();`; incidental content tweak)
- old line 46 deleted (obsolete explanatory comment removed (incidental edit))
- new line 10 added (`try {`; wrapper structure or handler)
- new line 13 added (`} catch (NumberFormatException failure) {`; wrapper structure or handler)
- new line 14 added (`errors.add(raw);`; wrapper structure or handler)
- new line 15 added (`}`; wrapper structure or handler)
- new line 20 added (`while (index < rows.size()) {`; wrapper structure or handler)
- new line 23 added (`}`; wrapper structure or handler)
- new line 48 added (`// Begin the next import without stale parse errors.`; incidental comment)

## Java verification

Both versions compiled separately with `javac --release 17`.
