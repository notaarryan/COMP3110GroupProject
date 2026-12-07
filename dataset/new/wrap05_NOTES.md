# wrap_05: AuditBuffer

## Source

Original Java code authored for this evaluation dataset, not copied or adapted
from an external project. Models an ordinary application component.

`wrap05_1.java`: 47 lines. `wrap05_2.java`: 45 lines.

## Wrapping changes

Two wrap/unwrap operations; added wrapper lines have no old-line identity.
Reindented body lines retain their original identity, including closing braces.

- if: append only while enabled and below capacity: old lines 11-11 now new lines 12-12.
- unwrap: remove appendChecked try/catch and its failure handler; preserve the append call: old lines 16-16 now new lines 17-17.

## Edits

Line numbers are 1-indexed. The existing validator reads the entries below.
Every mapped old line not listed as modified is unchanged ignoring whitespace.
There are no splits or merges. The three incidental edits are one content tweak,
one deleted comment, and one added comment; wrapper edits are listed separately.

- old line 8 modified, now new line 8 (`private int limit = 100;` -> `private int limit = 200;`; incidental content tweak)
- old line 15 deleted (try/catch wrapper or handler removed by unwrap)
- old line 17 deleted (try/catch wrapper or handler removed by unwrap)
- old line 18 deleted (try/catch wrapper or handler removed by unwrap)
- old line 19 deleted (try/catch wrapper or handler removed by unwrap)
- old line 43 deleted (obsolete explanatory comment removed (incidental edit))
- new line 11 added (`if (enabled && !isFull()) {`; wrapper structure or handler)
- new line 13 added (`}`; wrapper structure or handler)
- new line 42 added (`// Begin the next audit batch without stale failures.`; incidental comment)

## Java verification

Both versions compiled separately with `javac --release 17`.
