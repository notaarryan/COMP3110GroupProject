# wrap_01: ConfigReader

## Source

Original Java code authored for this evaluation dataset, not copied or adapted
from an external project. Models an ordinary application component.

`wrap01_1.java`: 48 lines. `wrap01_2.java`: 55 lines.

## Wrapping changes

Two wrap/unwrap operations; added wrapper lines have no old-line identity.
Reindented body lines retain their original identity, including closing braces.

- try/catch: record an I/O failure before propagating it: old lines 13-13 now new lines 14-14.
- if: print diagnostics only in verbose mode: old lines 18-18 now new lines 24-24.

## Edits

Line numbers are 1-indexed. The existing validator reads the entries below.
Every mapped old line not listed as modified is unchanged ignoring whitespace.
There are no splits or merges. The three incidental edits are one content tweak,
one deleted comment, and one added comment; wrapper edits are listed separately.

- old line 9 modified, now new line 9 (`private boolean verbose = true;` -> `private boolean verbose = false;`; incidental content tweak)
- old line 45 deleted (obsolete explanatory comment removed (incidental edit))
- new line 13 added (`try {`; wrapper structure or handler)
- new line 15 added (`} catch (IOException failure) {`; wrapper structure or handler)
- new line 16 added (`warnings.add(failure.getMessage());`; wrapper structure or handler)
- new line 17 added (`throw failure;`; wrapper structure or handler)
- new line 18 added (`}`; wrapper structure or handler)
- new line 23 added (`if (verbose) {`; wrapper structure or handler)
- new line 25 added (`}`; wrapper structure or handler)
- new line 52 added (`// Begin the next configuration read without stale warnings.`; incidental comment)

## Java verification

Both versions compiled separately with `javac --release 17`.
