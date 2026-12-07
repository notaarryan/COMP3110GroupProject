# split_03: RequestFactory

`split03_1.java` has 63 lines and `split03_2.java` has 69. Both compile with `javac`.

## Source

Original code written for this dataset. It is not copied or adapted from an
existing open-source project; it follows the shape of ordinary application
code (a small HTTP client helper built on java.net.http).

## What this pair tests

3 line splits:

- array initializer (3 lines)
- constructor signature, two parameters per line (2 lines)
- builder chain, one call per line (5 lines)

2 non-split edits (added, deleted or changed lines), so the tool also has to cope with shifted line numbers around the splits.

## Edits

Line numbers are 1-indexed. `scripts/validate_dataset.py` reads this list,
so keep the wording of each entry if you edit it. Every old line not listed
here is unchanged.

- old line 15 split into new lines 15-17 (array initializer)
- old line 16 modified, now new line 18 (timeout raised from 10 to 30 seconds)
- old line 22 split into new lines 24-25 (constructor signature, two parameters per line)
- old line 25 deleted (client header no longer sent)
- old line 33 split into new lines 35-39 (builder chain, one call per line)
