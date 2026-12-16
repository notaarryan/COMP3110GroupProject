# Phase 3 (bonus): bug-introducing changes with LHDiff-SZZ

We ran SZZ on Apache Commons Lang, with our line tracker in place of
`git blame`, and compared the result with plain SZZ (blame).

```
python3 szz.py --repo work/commons-lang --max-fixes 50 --out results/szz/
```

- Repository: `apache/commons-lang` at `59ab5996de56` (2026-12-14), 10,336
  commits.
- Settings: issue pattern `LANG-\d+`, at most 300 history steps per line,
  file versions up to 12,000 lines, LHDiff with `difflib` and threshold 0.45.
- Files: `lines.csv` (one row per traced line), `fixes.csv` (one row per
  fix), `summary.json` (the counts below) and `manual_check.csv` (the
  hand-check sample).

## How it works

1. **Fix commits.** A non-merge commit is a fix if its message matches
   `fix`/`fixes`/`fixed`, `bug`, `defect` or a `LANG-n` issue ID, once
   cosmetic phrases ("fix typo", "fix javadoc", "fix formatting", ...) are
   removed. Newest first.
2. **Buggy lines.** Lines the fix deleted or modified in `.java` files under
   `src/main/`, in the parent version. Blank, comment, brace-only, import and
   package lines are skipped.
3. **LHDiff trace.** Walk `git log --follow` back from the fix's parent. At
   each commit C, run `lhdiff.run(file at C^, file at C)` and invert the
   mapping. The first commit where no older line maps to the line is the
   **LHDiff BIC**. Each step is classified as `same` (identical text, i.e.
   the line moved), `whitespace`, `final` (only `final` added or removed),
   `rename` (only identifiers differ), `split` or `modified`. The first five
   are cosmetic.
4. **Blame baseline.** `git blame` on the fix's parent (no `-w`, `-M` or
   `-C`), for the same lines.

The LHDiff BIC is where the line *first appeared*, so it also goes through
real modifications. We therefore report a second answer: **last edit**, the
newest commit that changed the line non-cosmetically (the BIC if no commit
did).

## Results

| | Count |
|---|---:|
| Fix commits scanned (message matched, touches `src/main` Java) | 78 |
| Without traceable lines (only additions, comments or imports) | 28 |
| Fix commits analysed | 50 |
| Buggy lines traced | 529 |
| Lines with an LHDiff BIC | 509 |
| Lines that hit the 300-step limit | 20 |
| Distinct BICs: LHDiff / LHDiff last edit / blame | 86 / 114 / 102 |
| History steps per line, mean / max | 80.8 / 297 |
| Runtime | 909.5 s, 2,669 LHDiff runs, 4,547 cache hits |

The runtime is for the full run. The LHDiff results of the first 5 fixes
were already in the disk cache from a trial run, so a cold run takes about
100 s longer. 792 s of the time is spent inside LHDiff.

### Agreement with blame (509 lines with an LHDiff BIC)

| Compared with blame | Agree | % |
|---|---:|---:|
| LHDiff BIC (origin of the line) | 178 | 35.0% |
| LHDiff last edit | 253 | 49.7% |

The 331 lines where the LHDiff BIC differs from blame, by what LHDiff saw at
the commit blame names:

| What happened to the line at blame's commit | Lines |
|---|---:|
| Moved, text identical (`same`) | 169 |
| Identifier renamed | 39 |
| Whitespace only | 24 |
| Split across lines | 7 |
| `final` added or removed | 4 |
| **Cosmetic: blame stopped, LHDiff traced through** | **243 (73%)** |
| Real modification: LHDiff continued to the origin | 75 |
| Blame's commit is not in LHDiff's trace (LHDiff lost the line earlier) | 13 |

Most blame stops are "Sort members" commits. Commons Lang has reordered
whole classes several times: `dc83c2820b` (2023) moved 18,961 lines in 96
files, and alone accounts for 94 of the disagreements. `fe1c7903a8` (2020)
accounts for 33 and `3bcf738220` (2003) for 23. Plain blame sees moved code
as deleted and re-added, so it reports the reorder as the bug-introducing
commit.

## Examples where LHDiff beats blame

All three were checked against the commits' diffs.

**1. Pure move, "Sort main members".** Fix `dcd9349915` ([LANG-1846]),
`MethodUtils.java` line 444:

```java
final List<Method> methods = Stream.of(cls.getDeclaredMethods())
```

Blame names `dc83c2820b` ("Sort main members"), whose diff deletes this
line at one place and adds the identical line at another. LHDiff maps the
line across the move and continues to `5fef957564` (2016, LANG-1195,
"Enhance MethodUtils to allow invocation of private methods"), through a
rename, a modification and a re-indent. Its "last edit" answer is
`fb6a7e7788`, the modification.

**2. Whitespace, "Format nits".** Fix `d8470d57fd`,
`DurationFormatUtils.java` line 368:

```java
-        if (Token.containsTokenWithValue(tokens, d) ) {
+        if (Token.containsTokenWithValue(tokens, d)) {
```

Blame names `cbdb43f76a` ("Format nits"), which only removed a space. LHDiff
goes through it and an earlier whitespace change to `11ed4603c2` (2004),
which implemented the method.

**3. Line split, "Fix some formatting".** Same fix, line 691 `value = y;`.
Blame names `9e529c7c6a` (2013), which reformatted

```java
case 'y'  : value = y; break;
```

into three lines (`case 'y':`, `value = y;`, `break;`). LHDiff's split
detection maps the three new lines back to the one old line, and the trace
continues to `11ed4603c2` (2004).

## Manual check (preliminary)

`manual_check.csv` holds 25 traced lines sampled at random (seed 3110). For
each one, `claude_assessment` and `claude_reason` are a **preliminary AI
reading** of the two commits' diffs. They are not ground truth.
`human_verdict` is empty, for the group to fill in.

| Preliminary assessment | Rows |
|---|---:|
| Both BICs right (same commit) | 9 |
| LHDiff right, blame stopped at a cosmetic change | 11 |
| Blame right, LHDiff over-traced | 1 |
| Unclear (depends on the issue report) | 4 |

- **Fix detection false positives.** The 25 rows come from 10 distinct fix
  commits. Two of them are not bug fixes:
  - `d8470d57fd` matched only on its issue ID ([LANG-980]) and is a
    refactoring.
  - `8baa356188` rewords exception messages, and matched on "Fix inaccurate
    arithmetic and GCD comments", which our filter does not catch.

  That puts precision at about 8 out of 10, from a sample too small to be
  more than a rough estimate. Those two commits supply 8 of the 25 rows.
- **The "unclear" rows.** In the four unclear rows the fix changed a line
  that a later commit had itself modified, for example by adding a
  `visited` argument or `.clone()`. Whether the bug is in the original line
  or in the modification needs the issue report. In these rows "last edit"
  and blame agree.

## Limitations

SZZ's known issues apply:

- **Not every changed line is buggy.** A fix also changes signatures,
  renames variables and moves code around the real fix (row 3 of the
  sample).
- **Refactoring noise.** Cosmetic changes that our classifier does not
  recognise count as real modifications. Examples are removing `this.` or
  `StrBuilder.this.` and joining a statement that was split over two lines
  (rows 10 and 16). The 243 cosmetic disagreements are therefore a lower
  bound.
- **Fixes that only add code have nothing to trace.** 28 of 78 fix commits
  (36%) were skipped for this reason, e.g. adding a missing null check.
- **Regex fix detection is imprecise.** Issue IDs also mark features and
  refactorings, and "fix" appears in messages about comments (about 2 in 10
  in the sample).

Our tracker adds its own limitations:

- **Generic lines** (`return this;`, `lastOutputSeconds = false;`) can be
  mapped to a sibling copy. The BIC is usually unaffected, because the
  copies were added in the same commit (rows 4, 5 and 22), but not always.
- **Over-tracing.** LHDiff follows any match above the 0.45 threshold, so a
  line can be mapped to a different line that was rewritten nearby (row 8).
  The LHDiff BIC is the line's origin, so it also passes through real
  modifications. "Last edit" is the better answer when the bug came from a
  later change.
- **Lost lines.** In 13 disagreements, blame tracked the line further back
  than LHDiff did.
- **Merges.** The walk follows each commit's first parent along
  `git log --follow`. A change made on a side branch is attributed to the
  merge, or to the line's next version. When consecutive versions don't
  match, the walk bridges them with an extra LHDiff run, and a line that
  doesn't survive it is reported as `lost-at-gap` (none occurred in this
  run).
- **Cost and caps.** A trace runs LHDiff once per commit that touched the
  file (mean 81 steps per line). 20 lines of `StringUtils.java`, which has 794
  commits in its history, hit the 300-step cap.
- Line numbering follows `preprocess.read_lines`, which matches git except
  for files that use a lone CR as a line ending.
