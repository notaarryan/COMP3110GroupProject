# LHDiff: tracking source code lines across file versions

A Python implementation of LHDiff for COMP 3110. Given an old and a new
version of a file, it reports where each old line ended up in the new file,
or `-1` if it has no match. It handles unchanged, added, deleted, modified
and moved lines, and lines split across several new lines. Like the
original LHDiff, it is a hybrid approach: `diff` maps the unchanged lines,
then every remaining old line is matched to the most similar remaining new
line using both its own text and its surrounding context.

## Pipeline

1. `preprocess.py`: reads both files, normalizes lines (lowercase,
   whitespace collapsed) and runs diff to map the unchanged ones. What is
   left forms the left (old) and right (new) lists.
2. `similarity.py`: scores a candidate pair as 0.7 × content similarity
   (normalized Levenshtein) + 0.3 × context similarity (cosine over the 4
   lines above and below).
3. `simhash.py`: SimHash fingerprints and Hamming distance pick the 5 most
   likely new lines for each unmatched old line.
4. `resolve.py`: re-scores those candidates with the real similarity and
   accepts the best pairs above the 0.45 threshold, so no new line is used
   twice.
5. `split.py`: finds old lines split across 2 or more consecutive new lines
   (content similarity of at least 0.85 against the joined lines).
   `lhdiff.py` runs all five stages and prints the result.

`INTERFACE.md` describes every stage's inputs and outputs, and `STATUS.md`
tracks progress and known limitations.

## Requirements

- Python 3.9 or newer (tested on 3.12, 3.13 and 3.14).
- No runtime dependencies: only the standard library.
- Optional: GNU diff. The paper specifies Unix diff, so LHDiff uses GNU
  `diff` (or Homebrew's `gdiff`) when it finds one and Python's `difflib`
  otherwise. Stock macOS ships BSD diff, so it uses `difflib`.

For development (tests and type checks):

```
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

## Usage

```
python3 lhdiff.py OLD_FILE NEW_FILE [--verbose] [--threshold 0.45] [--backend auto|gnu|difflib]
```

Example, using the slides' example files:

```
$ python3 lhdiff.py tests/data/slide24_old.java tests/data/slide24_new.java --backend difflib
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

`--verbose` also shows every new line of a split. Here old line 1 was split
into new lines 1 to 3:

```
$ python3 lhdiff.py tests/data/split_old.java tests/data/split_new.java --backend difflib --verbose
Old file line    New file line
1               1  (split: 1,2,3)
2               4
3               5
```

`--backend difflib` makes results identical on every machine. A missing or
unreadable file prints an error and exits with status 2.

## Output format

The output is a table, as in the course's example: a header row
`Old file line    New file line`, then one row per old line, in order.

- Both numbers are 1-indexed and right-aligned in their columns, so `-1`
  lines up under the other numbers.
- `new` is `-1` when the old line has no match in the new file: it was
  deleted or changed beyond recognition.
- A line split across several new lines prints its **first** new line, the
  same rule as the dataset's XML. `--verbose` lists all of them after the
  row, e.g. `(split: 64,65)`.
- No new line appears in two rows.

## Dataset

`dataset/provided/` is the instructor's dataset (23 tests). `dataset/new/` is
ours: 25 pairs, 5 each of five change types (`datastruct`, `rename`,
`reorder`, `split`, `wrap`), with 1,642 hand-made ground-truth mappings. Both
use the same flat layout:

- `Name_1.java` is the original, `Name_2.java` (up to `Name_N.java`) the
  later versions, and `Name.xml` the ground truth.
- Our pairs also have `Name_NOTES.md`, which describes every edit.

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

- `ORIG` is a line of `Name_1.java`. In `VERSION N`, `NEW` is its line in
  `Name_N.java`, or `-1` if it was deleted.
- `<ALT>` lists other acceptable answers: a split line has its first new
  line as `NEW` and the rest as `ALT`s.
- `VERSION 1` compares the file with itself and is **not scored**.
- Only the listed `ORIG` lines are scored.

The answer keys are made by hand, never with LHDiff itself. To check them:

```
python3 scripts/validate_dataset.py              # dataset/new
python3 scripts/validate_dataset.py --provided   # also dataset/provided
```

The second command reports `FontData` and `SaveManager` as failing. That is
expected: their `VERSION 1` blocks contain typos in the instructor's files,
and `VERSION 1` is not scored.

## Evaluation

```
python3 scripts/evaluate.py [--dataset provided|new|all] [--method tool|baseline|all] [--verbose]
```

- The script runs LHDiff and a baseline on every scored version and prints
  the summary tables.
- LHDiff runs with `backend="difflib"`, pinned in the script, so the numbers
  are the same on every machine and match the report figures. (With `auto`,
  a machine with GNU diff would use it, and the two backends can pair lines
  differently.)
- If any file fails to load or run, the script prints an `ERROR` line and
  exits with status 1, because the totals are then incomplete.
- The baseline is plain diff: `difflib` on the raw lines, which can only
  match identical lines.
- It writes `results/evaluation.csv` (one row per file, version and method)
  and `results/summary.json` (the tables).
- `--verbose` prints every wrong prediction with the old and new text.
- `scorer.py` is the underlying scoring library; `python3 scorer.py
  dataset/provided dataset/new` prints per-file CSV scores.

A line counts as correct if LHDiff's answer equals `NEW` or any `ALT`, or if
both say `-1`. Current results with the default settings:

| Dataset | Lines | LHDiff correct | LHDiff | Plain diff correct | Plain diff |
|---|---|---|---|---|---|
| Provided | 298 | 260 | 87.25% | 81 | 27.18% |
| New | 1,642 | 1,619 | 98.60% | 1,453 | 88.49% |
| Combined | 1,940 | 1,879 | 96.86% | 1,534 | 79.07% |

### Parameter tuning

The defaults (k = 5 candidates, weights 0.7 content / 0.3 context, match
threshold 0.45, split cutoff 0.85) were chosen by `scripts/tune.py`, which
searched 47 configurations on `dataset/provided` only. Before tuning, the
defaults were k = 15 and weights 0.6/0.4.

- The gain on the instructor dataset, 256/298 (85.91%) to 260/298 (87.25%),
  was measured on the same data used to pick the settings. It is therefore
  slightly optimistic.
- Our dataset was held out and stayed at 1,619/1,642 (98.60%) before and
  after tuning. It is already near the ceiling, so it shows that tuning
  did no harm there, not that it helped.

`INTERFACE.md` ("Phase 2 parameter tuning") and `results/README.md` give the
selection rule and the sensitivity of each setting. `scripts/tuning_eval.py`
is the cached evaluator the tuning uses.

### Report tables and figures

```
.venv/bin/pip install matplotlib
.venv/bin/python scripts/make_report_figures.py
```

This writes the tables (CSV and Markdown) and figures (PDF and PNG) to
`results/report/`. They use the same plain-diff baseline as `evaluate.py`.

## Bug-introducing changes (bonus)

`szz.py` finds the commits that introduced bugs, using SZZ with LHDiff in
place of `git blame`:

1. It finds fix commits by their message (`fix`, `bug`, `defect` or an issue
   ID such as `LANG-1234`, minus cosmetic "fix typo"-style messages).
2. It takes the lines each fix deleted or changed in `src/main` Java files.
3. It walks each line back through the file's first-parent history, running
   LHDiff on every pair of consecutive versions. Each step is labelled as a
   move, whitespace, `final`, a consistent rename, a split, or a real
   modification. At a merge, a line that came from the other branch is
   followed there.
4. Its answer (the BIC) is the line's **last real edit**: the newest commit
   that changed it non-cosmetically, or the commit where it first appeared
   if it never changed. The commit where it first appeared is reported as a
   second column.

Plain blame is run on the same lines for comparison.

```
git clone https://github.com/apache/commons-lang.git work/commons-lang   # work/ is git-ignored
python3 szz.py --repo work/commons-lang --max-fixes 50 --out results/szz/
```

Options: `--max-depth` (history steps per line, default 300),
`--max-file-lines` (default 12,000), `--issue-pattern` (default `LANG-\d+`),
`--sample` and `--seed` (the hand-check sample), `--resample` (draw a new
sample; without it an existing `manual_check.csv` keeps its rows, and rows
with a `human_verdict` are always kept). LHDiff results are cached in
`work/.szz-cache/`, so a rerun is much faster (about 2 minutes instead of
18). A fix that fails is skipped and listed in `summary.json`, and the run
exits with status 1.

On 50 Commons Lang fixes (529 lines):

- LHDiff's BIC agrees with blame on 276 of 512 lines (53.9%). Where the
  line first appeared agrees with blame on 178 of 509 (35.0%).
- In 223 of the 236 disagreements, blame stopped at a cosmetic change and
  LHDiff traced through it. That is 43.6% of all 512 lines. The cosmetic
  changes were mostly "Sort members" commits that moved whole methods,
  plus whitespace changes, consistent renames, line splits and added
  `final`.

`results/szz/summary.md` has the full numbers, the examples and the
limitations. `results/szz/manual_check.csv` is a 25-line sample with a
preliminary AI assessment, for the group to verify by hand.

## Tests

```
python3 -m unittest discover -s tests
```

Or, with the development tools installed, `.venv/bin/python -m pytest`. Two
tests are skipped unless GNU diff is installed, and one is an expected
failure that documents a known SimHash limitation.

## Credits

- SZZ: J. Sliwerski, T. Zimmermann and A. Zeller, "When Do Changes Induce
  Fixes?", MSR 2005. The Phase 3 case study uses Apache Commons Lang
  (Apache License 2.0), cloned at run time and not included in this repo.
- Based on LHDiff: M. Asaduzzaman, C. K. Roy, K. A. Schneider and
  M. Di Penta, "LHDiff: A Language-Independent Hybrid Approach for Tracking
  Source Code Lines", ICSM 2013.
- `dataset/provided/` is the instructor's dataset, from S. P. Reiss's test
  suite (see `dataset/provided/NOTES.txt`).
- Libraries: only the Python standard library (`difflib`, `hashlib`,
  `xml.etree`, `argparse`, among others), plus GNU diff when available.
  Development uses pytest, mypy and pyflakes; the report figures use
  matplotlib.
