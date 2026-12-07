# wrap_02: NotificationQueue

## Source

Original Java code authored for this evaluation dataset, not copied or adapted
from an external project. Models an ordinary application component.

`wrap02_1.java`: 48 lines. `wrap02_2.java`: 52 lines.

## Wrapping changes

Two wrap/unwrap operations; added wrapper lines have no old-line identity.
Reindented body lines retain their original identity, including closing braces.

- loop: repeat delivery for the configured number of rounds: old lines 16-16 now new lines 17-17.
- synchronized: keep queue transfer and clearing in one critical section: old lines 20-21 now new lines 23-24.

## Edits

Line numbers are 1-indexed. The existing validator reads the entries below.
Every mapped old line not listed as modified is unchanged ignoring whitespace.
There are no splits or merges. The three incidental edits are one content tweak,
one deleted comment, and one added comment; wrapper edits are listed separately.

- old line 8 modified, now new line 8 (`private int rounds = 1;` -> `private int rounds = 2;`; incidental content tweak)
- old line 45 deleted (obsolete explanatory comment removed (incidental edit))
- new line 16 added (`for (int attempt = 0; attempt < rounds; attempt++) {`; wrapper structure or handler)
- new line 18 added (`}`; wrapper structure or handler)
- new line 22 added (`synchronized (lock) {`; wrapper structure or handler)
- new line 25 added (`}`; wrapper structure or handler)
- new line 49 added (`// Release references to previously delivered messages.`; incidental comment)

## Java verification

Both versions compiled separately with `javac --release 17`.
