# Phase 3 (bonus): bug-introducing changes with LHDiff-SZZ

The course asks us to "extend the line tracker to identify bug-introducing
changes by analyzing bug-fixing changes". We implemented SZZ (Śliwerski,
Zimmermann and Zeller, 2005) with **our LHDiff tracker in place of
`git blame`**, ran it on Apache Commons Lang, and compared it with plain
SZZ (blame).

```
python3 szz.py --repo work/commons-lang --max-fixes 50 --out results/szz/
```

- Repository: `apache/commons-lang` at `59ab5996de56` (2026-12-14), 10,336
  commits. Clone it into `work/` (git-ignored) first:
  `git clone https://github.com/apache/commons-lang work/commons-lang`.
- Settings: issue pattern `LANG-\d+`, 50 fix commits, at most 300 history
  steps per line, file versions up to 12,000 lines, LHDiff with `difflib`
  and the default threshold 0.45.
- Output: `lines.csv` (one row per traced line), `fixes.csv` (one row per
  fix), `summary.json` (every count below) and `manual_check.csv` (the
  assessed sample).

## 1. Approach

SZZ finds bug-introducing commits (BICs) in three steps: find the commits
that fix bugs, take the lines each fix deleted or changed (the "buggy
lines"), and find the commit that introduced each of those lines. Plain SZZ
does the last step with `git blame`. Blame's weakness is well known: it
stops at the last commit that touched a line *in any way*, so a reformat, a
re-indent, a rename or a "sort members" commit gets blamed for the bug.

Our idea is that a line tracker which maps lines across moves, whitespace
changes, renames and splits can trace a buggy line back through those
cosmetic commits to the commit that really wrote it.

1. **Fix commits.** A non-merge commit is a fix if its message matches
   `fix`/`fixes`/`fixed`, `bug`, `defect` or a `LANG-n` issue ID, after
   cosmetic phrases ("fix typo", "fix javadoc", "fix formatting", "fix
   whitespace", ...) are removed; "prefix" and "debug" do not match.
2. **Buggy lines.** The lines the fix deleted or modified in `.java` files
   under `src/main/`, numbered in the parent version. Blank, comment,
   brace-only, import and package lines are skipped.
3. **Trace with LHDiff** (next section).
4. **Baseline.** `git blame` on the fix's parent (no `-w`, `-M` or `-C`),
   for the same lines.

## 2. How it uses the line tracker

For each buggy line, `szz.py` walks the file's history backwards
(`git log --follow --first-parent`, so renamed files are followed). At each
commit C it runs **`lhdiff.run(file at C's parent, file at C)`**, unchanged
from the tool we evaluate, and inverts the mapping to find which older line
became the current one. If no older line maps to it, C introduced the line.
Otherwise it classifies the step by comparing the two versions of the line:

| Kind | Meaning | Cosmetic? |
|---|---|---|
| `same` | identical text; the line only moved | yes |
| `whitespace` | only whitespace differs | yes |
| `final` | only `final` was added or removed | yes |
| `rename` | only identifiers differ, and the swap is a consistent rename (below) | yes |
| `split` | LHDiff mapped the line to several new lines (its split detection) | yes |
| `modified` | anything else | no |

A swap counts as a **rename** only if the same old → new swap happens on at
least two lines of that file change, the old word is never swapped for
anything else, the reverse swap does not occur, the old name no longer
appears in the changed hunk (the changed lines plus 3 lines each side), and
it is not a method call (`Math.min` → `Math.max`) or a swap between two type
names (`Object` → `String`).

LHDiff gives two answers per line:

- **BIC (primary): the line's last real edit**, the newest step whose kind
  is `modified`, or the commit where the line first appeared if it never
  changed. This is the answer SZZ wants, and what blame would give if it
  saw through cosmetic changes. All agreement figures below use it.
- **First appeared (secondary).** The commit where no older line maps to
  the line. We keep it because it shows why "last real edit" is the right
  primary answer (it agrees with blame far less: 35.0%), and because in the
  three "both wrong" sample rows below it is the right commit.

At a merge, a line that another parent already had is followed into that
parent's history. LHDiff results are cached per file-version pair.

## 3. Results

| | Count |
|---|---:|
| Fix commits scanned (message matched, touches `src/main` Java) | 78 |
| Without traceable lines (only additions, comments or imports) | 28 |
| Failed (skipped with an error) | 0 |
| **Fix commits analysed** | **50** |
| **Buggy lines traced** | **529** |
| **Lines with a BIC** (last real edit) | **514** |
| Lines that hit the 300-step cap before any answer | 15 |
| Distinct BICs: LHDiff / first appeared / blame | 126 / 86 / 102 |
| History steps per line to the first-appeared commit, mean / max | 80.1 / 295 |
| Runtime, cold cache (every LHDiff result computed) | 1,011.0 s (3,287 LHDiff runs, 888.7 s inside LHDiff) |
| Runtime, warm cache (every LHDiff result read from the cache) | 120.7 s |

### Agreement with blame

| Compared with blame | Lines | Agree | % |
|---|---:|---:|---:|
| **BIC (last real edit)** | 514 | **286** | **55.6%** |
| First appeared | 509 | 178 | 35.0% |

The 228 lines where the BIC differs from blame, by what the LHDiff trace
saw happen to the line at the commit blame names:

| What happened to the line at blame's commit | Lines |
|---|---:|
| Moved, text identical (`same`) | 169 |
| Whitespace only | 24 |
| Identifier consistently renamed | 11 |
| Split across lines | 7 |
| `final` added or removed | 4 |
| **Cosmetic: blame stopped there, LHDiff traced through** | **215** |
| Blame's commit is not in LHDiff's trace | 13 |

So in **215 of the 514 lines (41.8%) plain SZZ blames a commit that only
moved, re-indented, renamed or reformatted the line**. (Because the BIC is
the last *real* edit, a disagreement can only arise where blame's commit is
cosmetic or off LHDiff's trace, so the share of cosmetic disagreements,
94%, is high by construction; the 41.8% is the meaningful figure.)

Most of the moved cases come from a few bulk "Sort members" commits, which
reorder whole classes. Blame sees moved code as deleted and re-added:

- `dc83c2820b` (2023, 18,961 lines moved in 96 files) alone accounts for 94
  disagreements;
- `fe1c7903a8` (2020) for 33, and `3bcf738220` (2003) for 23.

### How the rename rule affects the numbers

The rename rule decides whether a commit that swaps identifiers is cosmetic,
so we measured three versions of it:

| Rename rule | Renames | Cosmetic | Agree with blame |
|---|---:|---:|---:|
| Any identifier swap | 19 | 223 | 276 / 512 (53.9%) |
| Consistent swap, old name gone from the whole file | 1 | 205 | 296 / 514 (57.6%) |
| **Consistent swap, old name gone from the hunk (used)** | **11** | **215** | **286 / 514 (55.6%)** |

The first rule counted real type changes (`Object` → `CharSequence`) as
renames; the second rejected genuine parameter renames (`object` → `obj`)
because the old name was still used by other methods in these large files.
The final rule keeps those renames and rejects type changes. The headline
result does not depend on the choice: blame stops at a cosmetic commit for
40-44% of lines under all three.

## 4. Demonstration: examples where LHDiff beats blame

All three were checked against the commits' diffs.

**1. A pure move: "Sort main members".** Fix `dcd9349915` (LANG-1846),
`MethodUtils.java` line 444:

```java
final List<Method> methods = Stream.of(cls.getDeclaredMethods())
```

Blame names `dc83c2820b` ("Sort main members"), whose diff deletes this line
in one place and adds the identical line in another. LHDiff maps the line
across the move. Its BIC is `627a699bd0` ("Use Stream.of()", 2021), which
changed `Arrays.stream(...)` to `Stream.of(...)` on this line. The trace
continues to where the line first appeared, `5fef957564` (2016, LANG-1195).

**2. Whitespace: "Format nits".** Fix `d8470d57fd`,
`DurationFormatUtils.java` line 368:

```java
-        if (Token.containsTokenWithValue(tokens, d) ) {
+        if (Token.containsTokenWithValue(tokens, d)) {
```

Blame names `cbdb43f76a` ("Format nits"), which only removed a space. LHDiff
goes through it and an earlier whitespace change to `11ed4603c2` (2004),
which wrote the method.

**3. A line split: "Fix some formatting".** Same fix, line 691,
`value = y;`. Blame names `9e529c7c6a` (2013), which reformatted

```java
case 'y'  : value = y; break;
```

into three lines (`case 'y':`, `value = y;`, `break;`). LHDiff's split
detection maps the three new lines back to the one old line, and the trace
continues to `11ed4603c2` (2004).

## 5. Evaluation on a sample

There is no ground truth for which commit introduced a bug, so we drew 25
traced lines at random (seed 3110) and judged each answer from the diffs.
`manual_check.csv` has, per row: the fix, the line, the LHDiff BIC
(`lhdiff_bic`), the first-appeared commit, the blame commit, both commits'
diff snippets, and `ai_assessment` / `ai_reason`.

**`ai_assessment` is an AI-assisted assessment (preliminary, not
human-verified).** It was written by an AI assistant reading the diffs, and
it is an estimate, not ground truth. The sample is frozen: a rerun keeps
these rows unless `--resample` is passed.

| AI-assisted assessment (preliminary, not human-verified) | Rows |
|---|---:|
| Both right (same commit) | 14 |
| Only LHDiff right (blame stopped at a cosmetic change) | 6 |
| Only blame right | 0 |
| Both wrong | 3 |
| Unclear | 2 |

On this estimate, LHDiff's BIC is right on 20 of 25 rows and blame's on 14.
LHDiff and blame disagree on 8 rows: LHDiff is right on 6 and 2 are unclear.

- **Both wrong (rows 10, 16 and 24).** Both stop at a cosmetic change that
  our classifier does not recognise: removing `this.`, or joining a
  statement split over two lines. LHDiff's first-appeared answer is the
  right commit in each.
- **Unclear (rows 4 and 15).** `lastOutputSeconds = false;` occurs in every
  branch of a long `if`/`else if`; LHDiff's snippet marks a copy in another
  branch, so it may have followed the wrong copy. Blame's answer is a move.
- **Fix detection.** The 25 rows come from 10 distinct fix commits, and 2
  are not bug fixes: `d8470d57fd` matched only on its issue ID (LANG-980) and
  is a refactoring; `8baa356188` corrects comments and exception messages
  ("Fix inaccurate arithmetic and GCD comments"). That puts fix-detection
  precision at about 8 in 10, a rough estimate from a small sample. These two
  commits supply 8 of the 25 rows.

## 6. Limitations

SZZ's own assumptions:

- **Every line a fix changes is assumed buggy.** A fix also changes
  signatures, renames variables and moves code around the real fix, and
  those lines are traced too.
- **Fixes that only add code have nothing to trace.** 28 of 78 fix commits
  (36%) were skipped for this, for example one that adds a missing null
  check.
- **Regex fix detection is imprecise.** Issue IDs also mark features and
  refactorings, and "fix" appears in messages about comments: about 2 in 10
  detected fixes in the sample are not bug fixes.

The cosmetic-change classifier:

- **The rename rule is a heuristic.** Chained swaps are treated as real
  edits: "Better parameter names" (`064de495`) renamed `str` → `repeat` and
  `repeat` → `count` in one change, so `repeat` is still in the hunk and the
  rule rejects it. In the other direction, Range's "Micro optimization"
  (`cc1aed9b`, lines 648 and 651) replaced a local `result` with the field
  `toString`; it looks like a consistent rename and is counted as one,
  though the local copy was there for thread safety (LANG-481), so it was a
  real change.
- **Type changes are treated as real edits, by design.** `Object` →
  `String` changes behaviour, so it is never a rename, even when it is
  made consistently.
- **Unrecognised cosmetic changes.** Removing `this.` and joining a
  statement split over two lines count as real edits (sample rows 10, 16
  and 24), so 215 is a lower bound on blame's cosmetic stops.

The line tracker:

- **Near-identical lines can match a neighbour.** In a run of similar lines
  (`} else if (value.equals(M)) {`, `lastOutputSeconds = false;`) LHDiff can
  map a line to a sibling copy. Often the copies were added together and the
  answer is unaffected, but not always (DurationFormatUtils 279 and 297,
  sample rows 4 and 15).
- **Lost lines.** In 13 disagreements blame tracked the line further back
  than LHDiff did.
- **Merges.** The walk follows first parents, and at a merge follows a line
  into another parent only if that parent already had it. A line edited
  differently on both sides of a merge is credited to the merge. No BIC in
  this run is a merge commit.
- **Cost.** A trace runs LHDiff once per commit that touched the file (80
  steps per line on average). 15 lines of `StringUtils.java` (794 commits of
  history) hit the 300-step cap with no answer. Results are cached, so a
  rerun takes 120.7 s instead of 1,011.0 s (both figures are in
  `summary.json` under `runtime`).
