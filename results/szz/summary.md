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
3. **LHDiff trace.** Walk the file's first-parent history
   (`git log --follow --first-parent`) back from the fix's parent. At each
   commit C, run `lhdiff.run(file at C's first parent, file at C)` and invert
   the mapping. Each step is classified:
   - `same`: identical text, so the line only moved.
   - `whitespace`
   - `final`: only `final` was added or removed.
   - `rename`: only identifiers differ, and the same swap happens on other
     lines of the same change. A swapped method name, such as `Math.min` →
     `Math.max`, never counts.
   - `split`
   - `modified`

   The first five are cosmetic. At a merge, a line that another parent
   already had is followed into that parent's history.
4. **Blame baseline.** `git blame` on the fix's parent (no `-w`, `-M` or
   `-C`), for the same lines.

LHDiff gives two answers per line:

- **BIC (primary): the line's last real edit.** This is the newest commit
  that changed the line non-cosmetically, or the commit where it first
  appeared if it never changed. It is what SZZ asks for, and what blame
  would say if it saw through cosmetic changes.
- **First appeared (secondary).** The commit where no older line maps to
  the line.

## Results

| | Count |
|---|---:|
| Fix commits scanned (message matched, touches `src/main` Java) | 78 |
| Without traceable lines (only additions, comments or imports) | 28 |
| Failed (skipped with an error) | 0 |
| Fix commits analysed | 50 |
| Buggy lines traced | 529 |
| Lines with a BIC (last real edit) | 512 |
| Lines with a first-appeared commit | 509 |
| Lines that hit the 300-step cap before any answer | 17 |
| Distinct BICs: LHDiff (primary) / first appeared / blame | 120 / 86 / 102 |
| History steps per line to the first-appeared commit, mean / max | 80.1 / 295 |
| Runtime, cold cache | 1,058.5 s (3,287 LHDiff runs, 918 s inside LHDiff) |
| Runtime, warm cache (the run in `summary.json`) | 130.5 s |

### Agreement with blame

| Compared with blame | Lines | Agree | % |
|---|---:|---:|---:|
| **BIC (last real edit)** | 512 | **276** | **53.9%** |
| First appeared | 509 | 178 | 35.0% |

The 236 lines where the BIC differs from blame, by what the LHDiff trace
saw at the commit blame names:

| What happened to the line at blame's commit | Lines |
|---|---:|
| Moved, text identical (`same`) | 169 |
| Whitespace only | 24 |
| Identifier consistently renamed | 19 |
| Split across lines | 7 |
| `final` added or removed | 4 |
| **Cosmetic: blame stopped, LHDiff traced through** | **223 (94.5%)** |
| Blame's commit is not in LHDiff's trace | 13 |

Because the BIC is the last *real* edit, a disagreement can only happen
where blame's commit is cosmetic or isn't on LHDiff's trace at all. That is
why the share is so high. The more telling figure is that in **223 of the
512 lines (43.6%)**, plain SZZ blames a cosmetic commit.

Most blame stops are "Sort members" commits. Commons Lang has reordered
whole classes several times:

- `dc83c2820b` (2023) moved 18,961 lines in 96 files, and alone accounts for
  94 of the disagreements.
- `fe1c7903a8` (2020) accounts for 33.
- `3bcf738220` (2003) accounts for 23.

Plain blame sees moved code as deleted and re-added, so it reports the
reorder as the bug-introducing commit.

### Changes since the first run

The code review found ten problems, and the run was repeated after they
were fixed. These are the changes in the numbers:

| | Before | After |
|---|---:|---:|
| Lines with a BIC (last real edit) | 509 | 512 |
| BIC agrees with blame | 253 (49.7%) | 276 (53.9%) |
| Disagreements | 256 | 236 |
| Cosmetic disagreements | 243 | 223 |
| ... moved (`same`) | 169 | 169 |
| ... whitespace | 24 | 24 |
| ... rename | 39 | 19 |
| ... split | 7 | 7 |
| ... `final` | 4 | 4 |
| Blame's commit not in LHDiff's trace | 13 | 13 |
| First appeared agrees with blame | 178 (35.0%) | 178 (35.0%) |
| First-appeared disagreements that are cosmetic | 243 (73.4%) | 223 (67.4%) |

- **Stricter renames.** 20 lines moved from "blame stopped at a cosmetic
  rename" to agreeing with blame. Before, any identifier swap counted as a
  rename. Now a swap only counts if it is made consistently across the file
  change and is not a method name. In all 20 lines, blame's commit was a
  real edit, for example `ToStringBuilder`'s
  `style.append(..., Boolean.valueOf(...))` calls (`9adc5370`) or
  `MethodUtils`' `!MemberUtils.isPublic(method)` (`1d5ba7a1`).
- **Lines that hit the cap.** 3 lines that hit the 300-step cap now have a
  BIC, because a real edit was found before the cap. Before, the answer
  needed the full trace to the line's origin, so these lines had none.
- **First-parent history.** The walk used to follow `git log` in date order
  across branches. That changed 4 answers:
  - **Better (MethodUtils 444 and 451).** The BIC is now `627a699bd0` "Use
    Stream.of()" (2021), which wrote these two lines. The old walk skipped
    it.
  - **Worse (DurationFormatUtils 279 and 297, `} else if (value.equals(M))
    {`).** The BIC is now `85959a4570`, where git shows these lines as
    unchanged. LHDiff matched each one to a neighbouring `else if` in the
    same block of near-identical branches. The old code called that swap a
    rename and skipped it, which only hid the mismatch. This is the
    generic-lines limitation below.

## Examples where LHDiff beats blame

All three were checked against the commits' diffs.

**1. A pure move: "Sort main members".** Fix `dcd9349915` ([LANG-1846]),
`MethodUtils.java` line 444:

```java
final List<Method> methods = Stream.of(cls.getDeclaredMethods())
```

Blame names `dc83c2820b` ("Sort main members"). Its diff deletes this line
at one place and adds the identical line at another. LHDiff maps the line
across the move. Its BIC is `627a699bd0` ("Use Stream.of()", 2021), which
changed the line. The trace then continues through `fb6a7e7788` (a
modification) and a re-indent, back to where the line first appeared:
`5fef957564` (2016, LANG-1195).

**2. Whitespace: "Format nits".** Fix `d8470d57fd`,
`DurationFormatUtils.java` line 368:

```java
-        if (Token.containsTokenWithValue(tokens, d) ) {
+        if (Token.containsTokenWithValue(tokens, d)) {
```

Blame names `cbdb43f76a` ("Format nits"), which only removed a space. LHDiff
goes through it and an earlier whitespace change to `11ed4603c2` (2004),
which implemented the method.

**3. A line split: "Fix some formatting".** Same fix, line 691,
`value = y;`. Blame names `9e529c7c6a` (2013), which reformatted

```java
case 'y'  : value = y; break;
```

into three lines (`case 'y':`, `value = y;`, `break;`). LHDiff's split
detection maps the three new lines back to the one old line, and the trace
continues to `11ed4603c2` (2004).

## Manual check (preliminary)

`manual_check.csv` holds 25 traced lines sampled at random (seed 3110), with
the BIC (last real edit) as `lhdiff_bic` and the first-appeared commit as
`lhdiff_first_appeared`.

- `claude_assessment` and `claude_reason` are a **preliminary AI reading**
  of the diffs, judging the BIC. They are not ground truth.
- `human_verdict` is empty, for the group to fill in.
- The sample is frozen. A rerun keeps these rows, and rows with a
  `human_verdict` survive even `--resample`.

| Preliminary assessment | Rows |
|---|---:|
| Both right (same commit) | 13 |
| LHDiff right, blame stopped at a cosmetic change | 6 |
| Blame right | 1 |
| Both wrong | 3 |
| Unclear | 2 |

LHDiff and blame disagree on 9 of the 25 rows. LHDiff is right on 6 of
them, blame on 1, and 2 are unclear.

- **Blame right (row 25).** `9b2a3771a2` changed a return type from
  `Object` to `CharSequence`, a real change. It made the same swap on other
  lines too, so the rename rule called it cosmetic.
- **Both wrong (rows 10, 16 and 24).** Both tools stop at a cosmetic change
  that our classifier does not recognise: removing `this.` or joining a
  statement split over two lines. In each case, LHDiff's first-appeared
  answer is the right commit.
- **Unclear (rows 4 and 15).** `lastOutputSeconds = false;` occurs in every
  branch of a long `if`/`else if`. LHDiff's snippet marks a copy in a
  different branch, so it may have followed the wrong copy. Blame's answer
  there is a move.
- **Fix detection false positives.** The 25 rows come from 10 distinct fix
  commits, and two of them are not bug fixes:
  - `d8470d57fd` matched only on its issue ID ([LANG-980]) and is a
    refactoring.
  - `8baa356188` corrects documentation and exception messages. It matched
    on "Fix inaccurate arithmetic and GCD comments", which our filter does
    not catch.

  That puts precision at about 8 in 10, from a sample too small to be more
  than a rough estimate. Those two commits supply 8 of the 25 rows.

## Limitations

SZZ's known issues apply:

- **Not every changed line is buggy.** A fix also changes signatures,
  renames variables and moves code around the real fix.
- **Refactoring noise.** Cosmetic changes that our classifier does not
  recognise count as real edits. Examples are removing `this.` and joining
  a statement split over two lines (rows 10, 16 and 24). The 223 cosmetic
  disagreements are therefore a lower bound.
- **Fixes that only add code have nothing to trace.** 28 of 78 fix commits
  (36%) were skipped for this reason, e.g. one that adds a missing null
  check.
- **Regex fix detection is imprecise.** Issue IDs also mark features and
  refactorings, and "fix" appears in messages about comments (about 2 in 10
  in the sample).

Our tracker adds its own limitations:

- **Generic lines.** Lines such as `return this;`, `lastOutputSeconds =
  false;` or a run of `else if (value.equals(X))` can be mapped to a sibling
  copy. Often the copies were added in the same commit and the answer is
  unaffected, but not always (DurationFormatUtils 279 and 297, rows 4 and
  15).
- **Rename rule.** The rule asks for a consistent swap, which separates a
  variable renamed throughout a file from a one-off swap. It cannot tell a
  consistent *type* change (row 25) from a rename. Method names are never
  renames, which is conservative.
- **Lost lines.** In 13 disagreements, blame tracked the line further back
  than LHDiff did.
- **Merges.** The walk follows first parents. At a merge, a line that
  another parent already had (unchanged, or at all when the first parent
  lacks it) is followed into that parent's history. No BIC in this run is a
  merge commit. A line edited differently on both sides of a merge is
  credited to the merge.
- **Cost and caps.** A trace runs LHDiff once per commit that touched the
  file (mean 80 steps per line). 17 lines of `StringUtils.java`, which has
  794 commits in its history, hit the 300-step cap with no answer.
