# wrap_04: SessionRegistry

## Source

Original Java code authored for this evaluation dataset, not copied or adapted
from an external project. Models an ordinary application component.

`wrap04_1.java`: 50 lines. `wrap04_2.java`: 54 lines.

## Wrapping changes

Two wrap/unwrap operations; added wrapper lines have no old-line identity.
Reindented body lines retain their original identity, including closing braces.

- if: reject new registrations while the registry is closed: old lines 11-11 now new lines 12-12.
- synchronized: protect the refresh read/check/write sequence: old lines 15-18 now new lines 18-21.

## Edits

Line numbers are 1-indexed. The existing validator reads the entries below.
Every mapped old line not listed as modified is unchanged ignoring whitespace.
There are no splits or merges. The three incidental edits are one content tweak,
one deleted comment, and one added comment; wrapper edits are listed separately.

- old line 7 modified, now new line 7 (`private long ttlMillis = 30000L;` -> `private long ttlMillis = 60000L;`; incidental content tweak)
- old line 43 deleted (obsolete explanatory comment removed (incidental edit))
- new line 11 added (`if (accepting) {`; wrapper structure or handler)
- new line 13 added (`}`; wrapper structure or handler)
- new line 17 added (`synchronized (lock) {`; wrapper structure or handler)
- new line 22 added (`}`; wrapper structure or handler)
- new line 47 added (`// Invalidate every session during shutdown.`; incidental comment)

## Java verification

Both versions compiled separately with `javac --release 17`.
