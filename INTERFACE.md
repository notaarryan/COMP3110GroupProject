# LHDiff technical reference

The data every stage passes along, each module's signatures and the exact
rules behind them. The README explains how to run everything; this file is
for reading or changing the code.

## Modules and authors

- `preprocess.py` (P1, Ujwal): normalizes lines, runs diff, builds the left
  and right lists, and provides `get_context`.
- `similarity.py` (P2, Tobi): Levenshtein, cosine and the combined score.
- `simhash.py` (P3, Aryan): SimHash fingerprints, Hamming distance and the
  top-k candidate sets.
- `resolve.py` (P4, Nand): re-scores candidates, picks the best match and
  resolves conflicts.
- `split.py` (P5, Nifemi): line-split detection.
- `lhdiff.py` (P5, Nifemi): the CLI. It runs every stage and prints a table
  with one row per old line (see "Output format").
- `dataset_loader.py` (P1, Ujwal): reads the XML ground truth.
- `scorer.py` (Tobi): the scoring library (see "Evaluation").
- `scripts/evaluate.py` (Aryan): the runner that produces the report numbers.
- `scripts/tuning_eval.py`, `scripts/tune.py` (Nand): the Phase 2 parameter
  search (see "Phase 2 parameter tuning").
- `scripts/make_report_figures.py` (Nifemi): the report tables and figures.
- `scripts/ablation.py`: the ablation study (see "Evaluation").
- `szz.py` (Aryan): Phase 3 bonus, bug-introducing commits (see "Phase 3").

Each stage takes the previous stage's mapping and returns a new one. Nobody
mutates `old`, `new` or `result.mapping`.

## Conventions

- Line indices are 0-indexed everywhere in code. They become 1-indexed only
  when printed, and only `lhdiff.py` does that conversion.
- A mapping is a `dict[int, list[int]]` from an old index to new indices.
  The values are lists so a line split can be recorded as
  `{39: [19, 20, 21]}`. After stage 1 every list has exactly one element.
- An old line missing from the mapping was deleted. A new index that appears
  in no mapping value was added.
- A line's context is the 4 lines above it and the 4 below, not counting the
  line itself.
- The combined score is `0.7 * content + 0.3 * context`. Tobi owns this.
- Candidate sets hold k = 5 lines. Aryan owns this.
- Defaults, selected by Phase 2 tuning on `dataset/provided` (see "Phase 2
  parameter tuning"): match threshold 0.45 (`lhdiff.DEFAULT_THRESHOLD`, a
  score must be strictly greater), split cutoff 0.85 (`split.SPLIT_THRESHOLD`),
  k = 5 (`simhash.DEFAULT_K`) and weights 0.7/0.3 (`similarity.CONTENT_WEIGHT`).
  Each is defined once and imported wherever it is needed.

## Stage 1 data

```python
@dataclass
class FileVersion:
    path: str
    original: list[str]     # lines as written, newlines stripped
    normalized: list[str]   # same length, same indices

@dataclass
class DiffResult:
    old: FileVersion
    new: FileVersion
    mapping: dict[int, list[int]]   # old index -> new indices
    left_list: list[int]            # unmatched OLD indices, ascending
    right_list: list[int]           # unmatched NEW indices, ascending
    backend: str                    # "gnu" or "difflib"
```

`DiffResult` also has `old_context(i)` and `new_context(i)`, which call
`get_context` on the right file.

## Functions

```python
# preprocess.py
normalize(line: str) -> str
read_lines(path: str) -> list[str]
preprocess_file(path: str) -> FileVersion
get_context(lines: list[str], index: int, window: int = 4) -> str
detect_unchanged(old, new, backend="auto") -> DiffResult
preprocess(old_path, new_path, backend="auto") -> DiffResult   # entry point

# similarity.py
content_similarity(a: str, b: str) -> float       # normalized Levenshtein, 0..1
context_similarity(a: str, b: str) -> float       # cosine over tokens, 0..1
combined_similarity(content_a, content_b, context_a, context_b) -> float
                                                  # 0.7 * content + 0.3 * context

# simhash.py
candidate_sets(result, k=5) -> dict[int, list[int]]
    # left index -> up to k right indices, best first, ranked by
    # 0.7 * content + 0.3 * context SimHash similarity (1 - hamming / 64)
generate_candidates(left, right, norm_old, norm_new, k=5) -> dict[int, list[int]]
    # same thing from plain lists; candidate_sets calls this

# resolve.py
resolve(result, candidates, threshold) -> dict[int, list[int]]

# split.py
detect_splits(result, mapping) -> dict[int, list[int]]
```

`resolve` and `detect_splits` return a new mapping and leave their inputs
alone. `resolve` takes the threshold as a required argument (a finite value
in [0, 1]); the pipeline passes `lhdiff.DEFAULT_THRESHOLD`, the tuned default 0.45.
Everything else inside these modules is private and up to its owner.

### Tokenizers

P2 and P3 tokenize differently, on purpose. P2's cosine context score uses
`\w+` word tokens (underscores kept), and Levenshtein works on characters.
P3 fingerprints content as character 3-grams and context as letter/digit runs
(`[^\W_]+`, underscores split). The difference doesn't affect results: P3
only shortlists the top 5 candidates, and P4 re-scores every one of them
with P2's functions, so P2 alone decides which match is accepted. P3 uses
3-grams because a single line has too few words for a useful word-based
fingerprint, while 3-grams still overlap after an identifier is renamed.

## P4 behavior and P5 handoff

`resolve` returns the unchanged mapping merged with accepted singleton pairs.
It copies the dict and its value lists. It only considers supplied P3 pairs
whose endpoints are in `left_list` / `right_list` and are not already mapped.
Duplicate pairs are scored once using P2's `combined_similarity` and P1's
`old_context` / `new_context` helpers on normalized lines. P3's hash ranking is
not the final similarity score. Blank lines retain P2's existing semantics
(two blank contents score 1.0); no special blank-line filter is applied.

Scores must be strictly greater than the threshold. Pairs are sorted by
descending score, ascending old index, then ascending new index, and accepted
only if both endpoints remain free. Losing old lines can use fallback
candidates. This deterministic greedy policy does not guarantee a globally
maximum-weight or maximum-cardinality assignment. For M candidate pairs,
sorting costs O(M log M) time and O(M) auxiliary space, excluding scoring and
copying the existing mapping. P4 neither expands P3's candidates nor detects
splits or prints line numbers.

P5 integration (the caller supplies `threshold`):

```python
from resolve import resolve
from simhash import candidate_sets

mapping = resolve(result, candidate_sets(result), threshold=threshold)
used_new = {j for targets in mapping.values() for j in targets}
remaining_old = [i for i in result.left_list if i not in mapping]
remaining_new = [j for j in result.right_list if j not in used_new]
mapping = detect_splits(result, mapping)
```

The original unmatched lists stay unchanged; P5 must use the merged mapping to
exclude endpoints already claimed by P4. P1-P4 integration is tested with the
slide 24 files using difflib.

## P5 split rules

`detect_splits` checks every line in `left_list` for a run of 2 or more
consecutive new lines whose joined text (whitespace removed) has content
similarity of at least `SPLIT_THRESHOLD` (0.85). A split is accepted only if
it scores higher than the line's current match, if it has one.

A split may take a fragment that P4 matched to a different old line when that
match's content similarity is below `SPLIT_THRESHOLD`, so weaker than any
accepted split. That other old line then has no entry in the returned mapping
(deleted). Lines matched by diff are never taken.

## Stage 1 decisions

- Lines are lowercased, whitespace runs collapsed to one space, ends
  stripped, and diff runs on these normalized lines.
- Blank lines stay as `""` so indices don't shift.
- `get_context` returns a space-joined string of normalized lines, excludes
  the target line, clamps at file edges and skips blanks.
- Normalization keeps `a+b` and `a + b` different (a run of spaces becomes
  one space; no space is added), but makes `a  +  b` and `a + b` identical.

We use GNU diff because the paper specifies Unix diff and the two disagree on
roughly 2% of unchanged pairs. It falls back to `difflib` when no GNU diff
(`diff` or Homebrew's `gdiff`) is on PATH, which includes stock macOS since
its `diff` is BSD diff. `DiffResult.backend` records which ran.

## Output format

`python3 lhdiff.py OLD NEW` prints the course's table: the header
`Old file line    New file line`, then one row per old line, in order. Both
numbers are 1-indexed and right-aligned in their columns, and the new line is
-1 when the old line has no match in the new file (it was deleted or changed
beyond recognition).

A line split across several new lines prints its **first** new line, the
same convention as the dataset XML (`NEW` is the first line, the others are
`ALT`s). `--verbose` adds the full split after that row, e.g.
`(split: 64,65)`. No new line ever appears in two rows.

`lhdiff.run()` returns the 0-indexed mapping; only `lhdiff.format_mapping`
converts it to the printed rows.

## Worked example (slides 24 to 28)

With difflib:

```
python lhdiff.py tests/data/slide24_old.java tests/data/slide24_new.java --backend difflib

Old file line    New file line
1                1
2                3
3                4
4                5
5                6
6                7
7                9
8               -1
```

Old line 8 has no match because of the difflib brace choice explained below.

Stage 1 on its own, with GNU diff:

```
python preprocess.py tests/data/slide24_old.java tests/data/slide24_new.java

mapping     1-1, 2-3, 4-5, 8-9
left_list   3, 5, 6, 7
right_list  2, 4, 6, 7, 8
```

Old lines 7 and 8 both normalize to `}`. GNU diff pairs the closing brace with
the closing brace (`8-9`); `difflib` picks `7-9`, which later becomes a crossing.

## Dataset format

`dataset/provided/` is the instructor's dataset and `dataset/new/` is ours.
Both use the same flat layout. Test `<name>` is `<name>_1.java` (old),
`<name>_2.java` (new) and `<name>.xml` (ground truth). Our pairs also have a
`<name>_NOTES.md` describing the edits.

```xml
<TEST NAME="split01" FILE="split01.java">
 <VERSION NUMBER="1" CHECKED="TRUE">
    <LOCATION ORIG="1" NEW="1" />
 </VERSION>
 <VERSION NUMBER="2" CHECKED="TRUE">
    <LOCATION ORIG="1" NEW="1" />
    <LOCATION ORIG="5" NEW="-1" />
    <LOCATION ORIG="20" NEW="21" >
      <ALT NEW="22"/>
      <ALT NEW="23"/>
    </LOCATION>
 </VERSION>
</TEST>
```

- Line numbers in the XML are 1-indexed. `NEW="-1"` means the old line was
  deleted. There is one `LOCATION` per old line, in ascending `ORIG` order.
- VERSION N maps lines of `<name>_1` to lines of `<name>_N`. VERSION 1 is
  the old file compared with itself (identity) and is **not scored**.
  Evaluation uses VERSION 2 (the instructor's `BaseTypes` goes up to 7).
- **Scoring:** a prediction for an old line counts as correct if it equals
  `NEW` or any of that `LOCATION`'s `<ALT NEW=".."/>` children. Only
  VERSION 2 (and higher) is scored; VERSION 1 is not.
- A line split across several new lines has its **first** new line as `NEW`
  and each of the others as an `ALT`, the same syntax as the instructor's
  `RefreshLocal.xml`. The range is also recorded in `<name>_NOTES.md`
  (e.g. "old line 20 split into new lines 21-23"), and the validator checks
  that the two agree.
- Several old lines merged into one new line each get their own `LOCATION`
  pointing to that new line.

`scripts/validate_dataset.py` checks this structure, the line ranges (`NEW`
and `ALT`), that each `ALT` differs from `NEW`, that split ranges agree with
the notes, that a split's joined new lines equal the old line with whitespace
removed (unless the notes say "and modified"), and the course minimum
(5 pairs, 50 mappings). It does not import the LHDiff code.

`dataset_loader.py` (P1, Ujwal) reads both trees and hands back the ground
truth. It does not run LHDiff or score anything. `Location` mirrors the XML
and is 1-indexed, so it can be checked against the file by eye.
`EvalPair.expected` is the scoring interface and is 0-indexed, matching the
convention above and the mapping `lhdiff.run()` returns, so the two compare
directly. XML line N is index N - 1 there.

```python
load_test(xml_path) -> TestCase               # one XML and its .java versions
load_dataset(root) -> list[TestCase]          # every *.xml under root, sorted by path
evaluation_pairs(test) -> Iterator[EvalPair]  # one per version other than 1
```

```python
@dataclass
class Location:
    orig: int                  # 1-indexed line in version 1
    new: int | None            # 1-indexed line in this version, None if deleted
    alts: list[int]            # other acceptable NEW values

@dataclass
class Version:
    number: int
    checked: bool              # the CHECKED attribute, carried through only
    locations: list[Location]  # as written, duplicates kept

@dataclass
class TestCase:
    name: str                  # TEST NAME, e.g. "TEST10"
    file: str                  # TEST FILE, e.g. "RefreshLocal.java"
    stem: str                  # xml filename without .xml, e.g. "RefreshLocal"
    xml_path: Path
    sources: dict[int, Path]   # version number -> <stem>_<N>.java
    versions: list[Version]    # as written, version 1 included

@dataclass(frozen=True)
class EvalPair:
    stem: str
    name: str
    old_path: Path             # always <stem>_1.java
    new_path: Path             # <stem>_<version>.java
    version: int
    expected: dict[int, set[int]]  # 0-indexed old -> acceptable 0-indexed new
```

`expected` holds only the lines the XML lists. An unlisted line is not part
of the ground truth and should not be scored. An empty set means the line
was deleted. Use `stem` to tell tests apart, since `name` repeats (`TEST3`
names three of the instructor's tests). A malformed XML, a missing `.java`
version or a `VERSION` with no `LOCATION` raises `DatasetError` (a
`ValueError`) naming the file. `evaluation_pairs` also refuses a scored
version that lists one `ORIG` twice or puts an `ALT` on a deleted line,
because neither fits one set per old line.

After `from dataset_loader import load_dataset, evaluation_pairs`, a scorer
walks the pairs like this:

```python
for test in load_dataset("dataset/provided"):
    for pair in evaluation_pairs(test):
        for old_line, acceptable in pair.expected.items():
            deleted = not acceptable  # empty set: the line was deleted
```

## Evaluation

`scorer.py` is the scoring library and `scripts/evaluate.py` is the runner
that produces the numbers in the report. Both read the ground truth through
`dataset_loader.py`.

```python
# scorer.py
@dataclass(frozen=True)
class Score:                      # correct, change, spurious, eliminate
    total: int                    # property: all four added up
    percent_correct: float        # property: 0.0 when total is 0
score_mapping(expected, predicted) -> Score
    # expected: EvalPair.expected (0-indexed old -> acceptable new lines,
    # empty set = deleted); predicted: lhdiff.run()'s mapping
score_dataset(root, threshold=0.45, backend="auto", errors=None) -> dict[str, Score]
    # "<xml path>:v<N>" -> Score for every version >= 2 under root. With an
    # `errors` list, a file that fails to load or run is skipped and described
    # there; without one, the error is raised.
```

`python3 scorer.py DATASET...` prints one CSV row per test version and a
TOTAL row, and exits with status 1 if a file was skipped.

`scripts/evaluate.py` imports `score_mapping` and adds the plain-diff
baseline, crash handling per file (a crashed version's lines count as
incorrect, "missing"), summary tables per dataset and per change type, and
`results/evaluation.csv` and `results/summary.json`. It runs LHDiff with
`backend="difflib"` (`TOOL_BACKEND`, pinned so results don't depend on
whether the machine has GNU diff, and match `scripts/make_report_figures.py`)
and exits with status 1 if any file failed, since the totals then leave it
out. A line counts as correct
if any predicted new line equals `NEW` or an `ALT`, or if both prediction and
ground truth are -1. VERSION 1 is never scored.

```python
# scripts/evaluate.py
evaluate(dataset, methods, verbose, registry=None) -> list[Row]
    # registry: method name -> (old path, new path) -> mapping; default METHODS
changed_lines(pair: EvalPair) -> set[int]
    # labelled old lines whose exact text is not a line of the new file
totals(rows, changed=False) -> Counts   # changed=True: changed lines only
```

Each `Row` has `counts` (all labelled lines) and `changed` (the changed
lines only). `summary.json` reports both; the changed-lines numbers are
under `changed_lines_only` and never alter the main ones.

`scripts/ablation.py` defines `VARIANTS` (name -> description, method) and
scores them with `evaluate.evaluate(..., registry=...)`, so the variants
share every line of the scoring code. Weights are changed with
`tuning_eval.parameters(Settings(...))`, which sets them in P2 and P3 and
restores them afterwards. The `full` variant must reproduce the reported
totals; `main` exits with status 1 if it does not.

## Phase 2 parameter tuning (Nand, P4)

On 2026-12-11, `scripts/tune.py` tested 47 distinct configurations using only
`dataset/provided` (28 version pairs, 298 annotated old lines). The search
used baseline one-at-a-time sweeps, the joint axis winners, then one
coordinate pass; it was not an exhaustive joint grid. VERSION 1 was excluded;
all later versions were included. P1's loader and P2's scorer were reused
unchanged, including NEW/ALT alternatives and the Reiss error categories.

The predefined decision rule required at least 1.0 percentage point improvement
over baseline on the instructor data for the overall configuration. Ties
favored fewer changes from defaults, smaller scaled distance from defaults,
then field order. The decision was written to `results/tuning_selection.json`
before evaluating the group dataset; group labels did not select parameters.

| Setting | Before | Selected | Tested values |
|---|---|---|---|
| Match threshold (`lhdiff.DEFAULT_THRESHOLD`) | 0.45 | 0.45 | 0.30 to 0.70, step 0.05 |
| Split cutoff (`split.SPLIT_THRESHOLD`) | 0.85 | 0.85 | 0.70 to 1.00, step 0.05 |
| Candidates (`simhash.DEFAULT_K`) | 15 | 5 | 5, 10, 15, 20, 30 |
| Content/context weights (P2 and P3) | 0.60/0.40 | 0.70/0.30 | content 0.40 to 0.90, step 0.10; context = 1 - content |

All measurements used `difflib` because GNU diff was unavailable. Accuracy is
micro-averaged over labeled old lines, not averaged per file. Any predicted
target matching NEW or ALT counts as correct under the existing scorer; this
metric does not require recovering every fragment of a split.

| Dataset | Total | Correct before | Correct after | Incorrect before | Incorrect after | Accuracy before | Accuracy after |
|---|---:|---:|---:|---:|---:|---:|---:|
| Instructor (selection) | 298 | 256 | 260 | 42 | 38 | 85.9060% | 87.2483% |
| Group (held out) | 1,642 | 1,619 | 1,619 | 23 | 23 | 98.5993% | 98.5993% |
| Combined (reporting only) | 1,940 | 1,875 | 1,879 | 65 | 61 | 96.6495% | 96.8557% |

The selected configuration improves instructor accuracy by 1.3423 percentage
points and leaves group accuracy unchanged. This is four additional correct
instructor labels; the small selection set limits how broadly to generalize
the gain. The group error mix changes despite its unchanged accuracy (see
`results/before_after.csv`).

Sensitivity with all other settings held at the original defaults:

- Match threshold: accuracy ranged from 75.1678% to 86.5772%; 0.50 was best
  alone, but its 0.6711-point gain did not clear the adoption rule.
- Split cutoff: accuracy stayed at 85.9060% throughout 0.70-1.00 under this
  scoring rule; retain 0.85. This does not imply split predictions are identical.
- Candidate count: accuracy ranged from 85.9060% to 86.5772%; k=10 was best
  alone. With 0.70/0.30 weights, k=5 gave the best joint score, 87.2483%.
- Content/context weighting: accuracy ranged from 83.2215% to 86.9128%;
  0.70/0.30 was best alone and remained best in the final k=5 sweep.

Reproduce the fixed search with `python3 scripts/tune.py`. Re-evaluate the
selected production defaults with:

```
python3 scripts/tuning_eval.py dataset/provided dataset/new --backend difflib --output results/final.csv
```

`results/tuning_trials.csv` records every sweep entry and its accuracy;
`baseline.csv` and `final.csv` contain per-pair counts and dataset totals;
`before_after.csv` supplies the report table. See `results/README.md` for
the evaluation contract, provenance, validation and P5 handoff. No ground
truth or dataset source files were changed.

## Phase 3: bug-introducing changes (`szz.py`)

SZZ with LHDiff in place of `git blame`. It only calls `lhdiff.run()` and
never changes the tracker. All line numbers below are 0-indexed, except
`Row.line`, which is 1-indexed like the CSV output.

```python
is_fix(message, issue_re=None) -> bool
    # FIX_RE (fix/fixes/fixed, bug, defect) or issue_re matches, after the
    # cosmetic phrases in NOT_FIX_RE ("fix typo", "fix javadoc", ...) are removed
is_traceable(text) -> bool        # False: blank, comment, brace-only, import, package
is_main_source(path) -> bool      # a .java file under src/main/
change_kind(old, new, split=False, renames=frozenset()) -> str
    # "same" | "whitespace" | "final" | "rename" | "split" | "modified";
    # all but "modified" are in COSMETIC
consistent_renames(old_lines, new_lines, old_of) -> frozenset[tuple[str, str]]
    # identifier swaps one file change makes on 2+ lines, never conflicting

Repo(path)                        # git command-line wrapper
find_fixes(repo, rev="HEAD", issue_re=None, max_fixes=None) -> Iterator[Fix]
    # non-merge fix commits that change main .java files, newest first
buggy_lines(repo, fix, old_path, new_path) -> list[tuple[int, str]]
    # traceable lines of old_path in fix.parent that the fix deleted or changed
Tracker(repo, cache_dir, max_file_lines, backend="difflib")
    .line_map(old_blob, new_blob) -> LineMap   # lhdiff.run, inverted, cached
trace_lines(tracker, start, path, lines, max_depth) -> dict[int, Trace]
blame_lines(repo, commit, path) -> list[Blame]  # plain `git blame`, per line
analyse(repo, fixes, tracker, max_depth, max_fixes=None, log=True, failures=None)
    -> (analysed fixes, rows, counts)
write_manual_check(repo, rows, path, size, seed, resample=False) -> (kept, drawn)
```

**Answers.** `Row.bic` is the primary answer: the line's last real edit,
meaning the newest step whose kind is `modified`, or the commit where the line
first appeared if it never changed. `Row.first_appeared` (`Trace.bic`) is the
secondary answer. `agree`, `disagree` and the cosmetic counts in
`summary.json` use the primary answer; the `*_first_appeared` keys use the
secondary one.

**History.** `trace_lines` walks `git log --follow --first-parent` from
`start`, so consecutive entries are consecutive versions of the file. At each
commit C it runs LHDiff on (file at C's first parent, file at C) and inverts
the mapping. A line that no older line maps to was introduced by C.
Otherwise the step is recorded with its `change_kind`, and the walk goes on
to the older line. At a merge, a line that another parent already had
(unchanged, or at all when the first parent lacks it) is followed into that
parent's history, recursively.

**Renames.** A word swap counts as a cosmetic `rename` only if the same
old -> new swap happens on at least one other matched line of the same file
change, the old word is never swapped for anything else there, the reverse
swap does not occur, and the old word no longer appears in the changed hunk
(the changed lines plus `HUNK_CONTEXT` = 3 lines each side, in the new
version). A swapped word followed by `(` (a method call or declaration, such
as `Math.min` -> `Math.max`) or a swap between two type names (UpperCamel,
such as `Object` -> `String`) is never a rename.

**Line numbers.** Blobs are passed to LHDiff with any lone CR replaced by a
space (`git_numbered`), so the tracker numbers lines the way git does (LF
only). Otherwise a stray CR would shift every later line.

`Trace.status` is `introduced` when the origin was found. Otherwise it is
`depth-limit` (more than `max_depth` steps), `too-large` (a version longer
than `max_file_lines`), `lost-at-gap` (the line vanished between two
consecutive history entries) or `history-end`.

**Robustness.** A fix that raises (a git error, or LHDiff failing on one
version) is skipped and counted in `fixes_failed`, with the message in
`summary.json`'s `failures`; the run goes on and exits with status 1.
LHDiff runs with `backend="difflib"` and the default threshold. Results are
cached in memory and in `<cache_dir>/<hash of the tracker's source>-<backend>/`,
so a change to the tracker or the backend invalidates the cache.
`summary.json`'s `runtime` holds `this_run` plus the latest `cold_cache` run
(one that called LHDiff) and `warm_cache` run (served entirely from the
cache); `record_runtime` carries the other kind over from the previous file. Entries are
written atomically (temp file, then `os.replace`), and a damaged entry is
treated as a miss and recomputed.

**Assessed sample.** `manual_check.csv` is frozen once written: a rerun keeps
its rows, recomputing their LHDiff and blame columns, unless `--resample` is
passed. The assessment columns (`ai_assessment`, `ai_reason`: an AI-assisted
assessment, preliminary and not human-verified) are never written by the
script, only carried over. The file is replaced atomically.
