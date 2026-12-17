# LHDiff: tracking source code lines across file versions

A Python implementation of LHDiff (Asaduzzaman et al., ICSM 2013) for
COMP 3110. Given an old and a new version of a file, it reports where each
old line ended up in the new file, or `-1` if it has no match. It handles
unchanged, added, deleted, modified and moved lines, and lines split across
several new lines. As a bonus (Phase 3), it uses the tracker to find
bug-introducing commits in a real Git history (SZZ).

## Quickstart

Needs only Python 3.9 or newer: no installation, no dependencies.

```
git clone https://github.com/notaarryan/COMP3110GroupProject.git && cd COMP3110GroupProject
python3 lhdiff.py dataset/provided/asdf_1.java dataset/provided/asdf_2.java
python3 scripts/evaluate.py          # accuracy on both datasets, about 30 s
python3 -m unittest discover -s tests
```

| To... | Run |
|---|---|
| Track the lines of two files | `python3 lhdiff.py OLD NEW` |
| Reproduce the accuracy numbers | `python3 scripts/evaluate.py` |
| Run the ablation study | `python3 scripts/ablation.py` (3 to 7 min, depending on the Python version) |
| Rerun the parameter search | `python3 scripts/tune.py` |
| Rebuild the report tables and figures | `.venv/bin/python scripts/make_report_figures.py` (needs matplotlib) |
| Check the dataset's answer keys | `python3 scripts/validate_dataset.py` |
| Find bug-introducing commits (bonus) | `python3 szz.py --repo work/commons-lang` (see [Phase 3](#bug-introducing-changes-bonus)) |
| Run the tests | `python3 -m unittest discover -s tests` |

## Requirements and setup

- Python 3.9 or newer (tested on 3.9, 3.12, 3.13 and 3.14). The tool uses
  only the standard library.
- Optional: GNU diff. The paper specifies Unix diff, so with
  `--backend auto` (the default) the tool uses GNU `diff` (or Homebrew's
  `gdiff`) when it finds one and Python's `difflib` otherwise. Stock macOS
  ships BSD diff, so it uses `difflib`. All reported numbers use `difflib`.
- Optional, for development and the figures:

  ```
  python3 -m venv .venv
  .venv/bin/pip install -r requirements-dev.txt   # pytest, mypy, pyflakes, matplotlib
  ```

## Running the tool

```
python3 lhdiff.py OLD_FILE NEW_FILE [--verbose] [--threshold 0.45] [--backend auto|gnu|difflib]
```

On a pair from the instructor's dataset:

```
$ python3 lhdiff.py dataset/provided/asdf_1.java dataset/provided/asdf_2.java
Old file line    New file line
 1               1
 2               2
 3               3
 4               4
 5               5
 6               6
 7              -1
 8              -1
 9               7
10               8
11               9
12              11
```

Here `public void h();` (old line 7) and the blank line after it were
deleted, and old line 9, `integerthisthingisawesome x;`, was matched to its
edited version on new line 7.

`--verbose` also lists every new line of a split. Here old line 1 was split
into new lines 1 to 3:

```
$ python3 lhdiff.py tests/data/split_old.java tests/data/split_new.java --backend difflib --verbose
Old file line    New file line
1               1  (split: 1,2,3)
2               4
3               5
```

`--backend difflib` gives identical results on every machine. A missing or
unreadable file, or a threshold outside 0 to 1, prints an error and exits
with status 2.

## Output format

The course's table: a header row `Old file line    New file line`, then one
row per old line, in order.

- Both numbers are 1-indexed and right-aligned in their columns.
- The new line is `-1` when the old line has no match in the new file (it
  was deleted, or changed beyond recognition).
- A line split across several new lines prints its **first** new line, the
  same convention as the dataset XML. `--verbose` lists all of them.
- No new line appears in two rows.

## How it works

LHDiff is a hybrid: `diff` maps the lines that did not change, then every
remaining old line is matched to the most similar remaining new line, using
both its own text and its surrounding lines (its context).

| Stage | Module | What it does | Setting |
|---|---|---|---|
| 1 | `preprocess.py` | Normalizes every line (lowercase, whitespace collapsed, trimmed) and runs diff on the normalized lines. Matched lines are final. The rest form the left list (unmatched old lines) and right list (unmatched new lines). | |
| 2 | `similarity.py` | Scores a pair: content = normalized Levenshtein similarity of the two lines; context = cosine similarity of the words in the 4 lines above and 4 below. Combined = 0.7 × content + 0.3 × context. | weights **0.7 / 0.3** |
| 3 | `simhash.py` | 64-bit SimHash fingerprints of each line's content and context; the k right-list lines with the closest fingerprints become the candidates for each left-list line. A fast filter only. | **k = 5** |
| 4 | `resolve.py` | Re-scores every candidate pair with stage 2, then accepts pairs greedily from the highest score down, one-to-one, if the score is above the threshold. | threshold **0.45** |
| 5 | `split.py` | For each old line still unmatched or weakly matched, looks for 2 or more consecutive new lines whose joined text matches it. | split cutoff **0.85** |

`lhdiff.py` chains the stages (`lhdiff.run(old, new)` returns a 0-indexed
`{old line: [new lines]}` mapping) and prints the table. Each setting is
defined once (`similarity.CONTENT_WEIGHT`, `simhash.DEFAULT_K`,
`lhdiff.DEFAULT_THRESHOLD`, `split.SPLIT_THRESHOLD`). `INTERFACE.md` gives
the data types, every stage's signature and the exact rules.

### Worked example

The course slides' example (`tests/data/slide24_*.java`): a `LineReader`
becomes a `BufferedReader`, a comment is added, and `fr.close();` is
appended to a closing brace.

```
old                                              new
1 public void  fileReader(String path){          1 public void  fileReader(String path){
2   FileReader fr = new FileReader(path);        2   //Change the reader
3   LineReader r = new LineReader(fr);           3   FileReader fr = new FileReader(path);
4   String line  =  null;                        4   BufferedReader r = new BufferedReader(fr);
5   while(line = lr.readLine()){                 5   String line  =  null;
6     System.out.println("line: "+line) ;        6   while(line = r.readLine()){
7    }                                           7     System.out.println("line: "+line);
8 }                                              8    } fr.close();
                                                 9 }
```

1. **Diff** (difflib) maps 1→1, 2→3, 4→5 and 7→9. Old 3, 5, 6, 8 and new
   2, 4, 6, 7, 8 are left over. (Old 7 and 8 both normalize to `}`; difflib
   pairs old 7 with new 9.)
2. **SimHash** shortlists 5 candidates for each leftover old line.
3. **Scoring and resolving.** The best combined scores are old 6→new 7
   (0.92), old 5→new 6 (0.91) and old 3→new 4 (0.75), all above 0.45, so all
   three are accepted. Old 8 (`}`) scores at most 0.30, against
   `} fr.close();`, so it stays unmatched.
4. **Splits:** none.

Result: 1→1, 2→3, 3→4, 4→5, 5→6, 6→7, 7→9, 8→-1. (GNU diff pairs old 8
with new 9 instead, the brace the slides pair, which shows how much the
diff step decides.)

### What comes from LHDiff and what we added

From the LHDiff paper: the overall design (diff, then content and context
similarity over the left and right lists), normalized Levenshtein for
content and cosine for context, SimHash to shortlist candidates, the
4-line context window, and split detection.

Our own additions and changes:

- **Tuned parameters.** k = 5 instead of 15, and weights 0.7/0.3 instead
  of 0.6/0.4, chosen by a fixed, pre-registered search on
  the instructor's data only (see [Parameter tuning](#parameter-tuning)).
- **Deterministic resolution.** One-to-one greedy matching with fixed
  tie-breaking, so results never depend on dictionary order.
- **Split rules.** Splits are matched on whitespace-free text, and a split
  may replace a weak stage-4 match but never a diff match.
- **The course-format CLI**, with an optional view of every split line.
- **Evaluation.** Scoring that accepts any `ALT` (as the dataset format
  allows for splits), a plain-diff baseline, crash-safe per-file runs, a
  changed-lines-only accuracy, and an ablation study.
- **A new dataset** of 25 pairs in five change types (see [Dataset](#dataset)).
- **Phase 3.** SZZ with our tracker in place of `git blame`, plus a
  classifier that recognises cosmetic changes (moves, whitespace,
  consistent renames, splits, `final`) so the trace can see through them.

## Dataset

`dataset/provided/` is the instructor's dataset (23 tests, 298 labelled
lines, never edited). `dataset/new/` is ours: **25 pairs, 5 for each of five
change types (`datastruct`, `rename`, `reorder`, `split`, `wrap`), with
1,642 hand-made mappings** (every line of every old file). Both use the
instructor's XML format: `Name_1.java` (old), `Name_2.java` (new),
`Name.xml` (ground truth), plus our `Name_NOTES.md` (the source and every
edit).

**[`dataset/README.md`](dataset/README.md)** describes how the pairs were
built and how the mappings were made and checked, the XML format (`ALT`,
`-1`, `VERSION 1`), and a table of every pair with its change type and
mapping counts.

### Validator

The answer keys were made by hand, never with LHDiff (a tool bug would
otherwise hide in its own key). `scripts/validate_dataset.py`, which
imports none of the project's code, checks them against the files and the
notes:

```
python3 scripts/validate_dataset.py              # dataset/new: 25/25 pass
python3 scripts/validate_dataset.py --provided   # also dataset/provided
```

With `--provided`, `FontData` and `SaveManager` fail because of typos in
the instructor's `VERSION 1` blocks. That is expected: `VERSION 1` is not
scored.

## Evaluation

```
python3 scripts/evaluate.py [--dataset provided|new|all] [--method tool|baseline|all] [--verbose]
```

It runs the tool and a baseline on every scored version, prints the tables
below, and writes `results/evaluation.csv` (one row per file, version and
method) and `results/summary.json`. `--verbose` prints every wrong
prediction with the old and new text.

- **Correct** means the prediction equals `NEW` or any `ALT`, or both say
  `-1`. Only `VERSION` 2 and up, and only the listed old lines, are scored.
  Accuracy is micro-averaged over labelled lines.
- **Baseline:** plain diff, `difflib` on the raw lines, which can only match
  identical lines; every other line counts as deleted.
- **Backend:** the tool runs with `difflib`, pinned in the script, so the
  numbers are the same on every machine.
- If any file fails to load or run, its lines count as incorrect, the script
  prints an `ERROR` line and exits with status 1.

### Results

| Dataset | Lines | Tool correct | Tool | Plain diff correct | Plain diff |
|---|---:|---:|---:|---:|---:|
| Provided | 298 | 260 | **87.25%** | 81 | 27.18% |
| New | 1,642 | 1,619 | **98.60%** | 1,453 | 88.49% |
| Combined | 1,940 | 1,879 | **96.86%** | 1,534 | 79.07% |

**Changed lines only.** Most labelled lines in our dataset never changed,
and any diff gets those right. So the script also reports accuracy over the
labelled old lines whose exact text appears nowhere in the new file:

| Dataset | Changed lines | Tool correct | Tool | Plain diff correct | Plain diff |
|---|---:|---:|---:|---:|---:|
| Provided | 247 | 214 | **86.64%** | 38 | 15.38% |
| New | 170 | 165 | **97.06%** | 23 | 13.53% |
| Combined | 417 | 379 | **90.89%** | 61 | 14.63% |

On the lines that actually changed, plain diff is right only about 14% of
the time (where the right answer is "deleted"); the tool is right on 91%.
This measure leaves out moved lines, whose text is unchanged, so it
understates the `reorder` pairs' difficulty.

Our dataset by change type (tool / plain diff): datastruct 99.69% / 86.15%,
rename 100.00% / 87.81%, reorder 92.45% / 80.66%, split 100.00% / 94.51%,
wrap 97.52% / 91.32%. Reordered code is the hardest (see
[Known limitations](#known-limitations)).

### Parameter tuning

The settings were chosen by `scripts/tune.py`, which searched 47
configurations on `dataset/provided` only: one-at-a-time sweeps of each
setting, their combination, then one coordinate pass. The rule, fixed
before the search, was to adopt the best configuration only if it gained at
least 1 percentage point; the choice was saved before our dataset was
evaluated. Before tuning, the settings were k = 15 and weights 0.6/0.4.

- The instructor-dataset gain, 256/298 (85.91%) to 260/298 (87.25%), was
  measured on the same data used to pick the settings, so it is slightly
  optimistic.
- Our held-out dataset stayed at 1,619/1,642 (98.60%) before and after. It
  is already near the ceiling, so this shows the tuning did no harm there,
  not that it helped.

The threshold mattered most (75.17% to 86.58% over 0.30-0.70), then the
weights (83.22% to 86.91%); k barely mattered, and the split cutoff not at
all over 0.70-1.00. `results/README.md` has the full method, sensitivity and
files; `results/tuning_trials.csv` has every trial.

`scripts/tuning_eval.py` is the fast, cached evaluator the search uses.
`scripts/evaluate.py` stays the source of the reported numbers because it
adds the baseline, crash handling and the changed-lines metric; both score
with `scorer.score_mapping` and agree exactly on every pair
(`make_report_figures.py` checks this against `results/final.csv`).

### Ablation study

```
python3 scripts/ablation.py
```

Each variant changes one part of the pipeline; everything else stays at the
final settings, and all are scored by `evaluate.py`'s code. Results are in
`results/ablation.csv` and `results/report/fig_ablation.pdf`.

| Variant | Provided | New | Changed lines, provided | Changed lines, new | Time, provided |
|---|---:|---:|---:|---:|---:|
| **Full tool** | **260 (87.25%)** | **1,619 (98.60%)** | **214 / 247** | **165 / 170** | 20 s |
| Diff only (stage 1) | 90 (30.20%) | 1,468 (89.40%) | 55 / 247 | 36 / 170 | 0.1 s |
| No SimHash filter (every candidate) | 259 (86.91%) | 1,619 (98.60%) | 213 / 247 | 165 / 170 | 125 s |
| Content only (weights 1.0/0.0) | 249 (83.56%) | 1,613 (98.23%) | 202 / 247 | 160 / 170 | 21 s |
| Context only (weights 0.0/1.0) | 173 (58.05%) | 1,597 (97.26%) | 130 / 247 | 149 / 170 | 23 s |
| No split detection | 260 (87.25%) | 1,615 (98.36%) | 214 / 247 | 161 / 170 | 4 s |

- **Stages 2-4 do most of the work**: 90 → 260 correct on the instructor
  set. Normalizing before diff alone already beats raw diff (90 vs 81).
- **SimHash costs nothing in accuracy and saves 84% of the time.**
  Comparing every pair gives one line *fewer* (259), and takes 6 times as
  long, mostly on two large files (`DialogCustomize`, 535 × 1,072 unmatched
  lines, and `SaveManager`).
- **Both similarity signals matter.** Content alone loses 11 lines; context
  alone loses 87. The tuned mix beats either.
- **Split detection** only matters where splits happen: 4 lines on our
  dataset (all in `split` pairs), none on the instructor's, where only
  one test has splits. It is also most of the run time on the provided set.

### Report tables and figures

```
.venv/bin/pip install matplotlib
.venv/bin/python scripts/make_report_figures.py
```

Writes the tables (CSV and Markdown) and figures (PDF and PNG) to
`results/report/`: tool vs diff, accuracy by change type, error breakdown,
the 10 hardest files, and accuracy against the threshold.
`scripts/ablation.py` adds `fig_ablation`.

## Bug-introducing changes (bonus)

`szz.py` implements SZZ (Śliwerski, Zimmermann and Zeller, 2005) with
**our line tracker in place of `git blame`**, to find the commits that
introduced bugs. `results/szz/summary.md` has the full write-up.

**Approach.**

1. Find fix commits by their message: `fix`/`fixes`/`fixed`, `bug`,
   `defect` or an issue ID such as `LANG-1234`, minus cosmetic messages
   ("fix typo", "fix javadoc", "fix formatting", ...). Merges are skipped.
2. Take the lines each fix deleted or changed in `src/main` Java files
   (skipping blank, comment, brace-only and import lines).
3. Trace each line back to the commit that introduced it.
4. Compare with plain SZZ, which uses `git blame`.

**How it uses the line tracker.** For each buggy line, `szz.py` walks the
file's history (`git log --follow --first-parent`). At every commit it runs
`lhdiff.run()` on the file before and after that commit, and inverts the
mapping to find the older line. Each step is labelled: moved (identical
text), whitespace, `final` added or removed, consistent rename, split, or a
real modification. The answer (the **BIC**) is the line's **last real
edit**: the newest non-cosmetic change, or where the line first appeared
if it never changed. Blame, in contrast, stops at the last commit that
touched the line in any way.

```
git clone https://github.com/apache/commons-lang.git work/commons-lang   # work/ is git-ignored
python3 szz.py --repo work/commons-lang --max-fixes 50 --out results/szz/
```

Options: `--max-depth` (history steps per line, default 300),
`--max-file-lines` (default 12,000), `--issue-pattern` (default `LANG-\d+`),
`--sample`/`--seed` (the assessed sample) and `--resample` (draw a new
sample; otherwise an existing `manual_check.csv` keeps its rows). LHDiff
results are cached in `work/.szz-cache/`: the 50-fix run took 1,011.0 s
with a cold cache (3,287 LHDiff runs) and 120.7 s with a warm one.
`summary.json` records both under `runtime`. A fix that fails is skipped and listed in `summary.json`,
and the run exits with status 1.

**Results** on 50 Apache Commons Lang fix commits:

- 529 buggy lines traced; 514 have a BIC (15 hit the history cap).
- The BIC agrees with blame on **286 of 514 lines (55.6%)**.
- On **215 lines (41.8%)**, blame stopped at a cosmetic commit and LHDiff
  traced through it: 169 moves, 24 whitespace changes, 11 renames, 7 line
  splits and 4 `final` changes. Most moves come from three bulk "Sort
  members" commits.

**Demonstration.** `MethodUtils.java` line 444,
`final List<Method> methods = Stream.of(cls.getDeclaredMethods())`: blame
names "Sort main members" (`dc83c2820b`), which only moved the line; LHDiff
traces it across the move to "Use Stream.of()" (`627a699bd0`), which wrote
it. `summary.md` gives two more (a whitespace fix and a line split).

**Evaluation.** There is no ground truth, so `results/szz/manual_check.csv`
holds 25 randomly sampled lines with both answers and both commits' diffs,
and an **AI-assisted assessment (preliminary, not human-verified)** of
which answer is right. On that estimate both are right on 14, only LHDiff
on 6, only blame on 0, both wrong on 3, and 2 are unclear. About 2 in 10
detected fix commits in the sample are not bug fixes.

**Limitations** (detailed in `summary.md`): SZZ assumes every line a fix
changed is buggy; fixes that only add code (28 of 78) have nothing to
trace; regex fix detection is imprecise; the rename rule is a heuristic;
unrecognised cosmetic changes (removing `this.`, joining lines) count as
real edits; near-identical lines can be matched to a neighbour; and merges
are followed only through first parents.

## Known limitations

- **Merged lines.** Matching is one-to-one, so when several old lines are
  merged into one new line only one of them gets it; the others print -1.
  Splits (one old line to several new lines) are handled; merges are not.
- **Diff can lock in the wrong brace.** Diff's matches are final, and in
  reordered code it often pairs identical lines (`}`, blank lines) from
  different methods. In `reorder02`, old lines 12-13 (`}`) should map to new
  17-18 after a method moved, but diff paired them with new 12-13. This is
  most of the tool's errors on our dataset (16 of 23, all in `reorder`).
- **Short generic lines.** A short line has little text to compare, so it
  can match a lookalike: in `datastruct01`, the deleted
  `completed.add(taskId);` is matched to `pending.remove(taskId);`. Short
  renamed lines are also hard for SimHash to shortlist (`if (num1>num2)`
  renamed: the right line ranks 3rd of 5; a test documents this as an
  expected failure).
- **Ambiguous ground truth.** Annotators disagree on how much a line can
  change before it is "deleted". In the instructor's `asdf`,
  `integerthisthingisawesome x;` → `integerthisthingisawesomenotit y;` is
  labelled deleted, and our tool counts it as modified, which scores as
  wrong.
- **Diff backend.** GNU diff and `difflib` can pair identical lines
  differently (the slides' example above), so results can differ slightly
  between machines with `--backend auto`. All numbers here use `difflib`;
  the tuning was not repeated with GNU diff.
- **Very long lines are slow.** Levenshtein is quadratic in line length: a
  single 6,900-character line takes about 5 seconds.
- **Phase 3** has its own limitations, listed above and in
  `results/szz/summary.md`.

## Repository layout

```
lhdiff.py            the tool (CLI and lhdiff.run)
preprocess.py        stage 1: normalize, diff, left/right lists
similarity.py        stage 2: content and context similarity
simhash.py           stage 3: SimHash candidate sets
resolve.py           stage 4: scoring and one-to-one matching
split.py             stage 5: line-split detection
dataset_loader.py    reads the XML ground truth
scorer.py            scores a mapping against the ground truth
szz.py               Phase 3: bug-introducing commits
scripts/             evaluate, ablation, tune, tuning_eval, make_report_figures, validate_dataset
dataset/             provided/ (instructor) and new/ (ours), see dataset/README.md
results/             evaluation, tuning, ablation, report/ figures, szz/
tests/               unit tests and their fixtures
INTERFACE.md         technical reference: data types, signatures, stage rules
COURSE_REQUIREMENTS.md  the course's project requirements
```

## Tests

```
python3 -m unittest discover -s tests
```

Or `.venv/bin/python -m pytest`. The suite has 217 tests. Two are skipped
unless GNU diff is installed, and one is an expected failure that documents
the SimHash limitation above. The code also passes `mypy --strict` and `pyflakes`.

## Credits

- **LHDiff:** M. Asaduzzaman, C. K. Roy, K. A. Schneider and M. Di Penta,
  "LHDiff: A Language-Independent Hybrid Approach for Tracking Source Code
  Lines", ICSM 2013. Our tool follows its design (see
  [What comes from LHDiff](#what-comes-from-lhdiff-and-what-we-added)).
- **SimHash:** M. Charikar, "Similarity Estimation Techniques from Rounding
  Algorithms", STOC 2002.
- **SZZ:** J. Śliwerski, T. Zimmermann and A. Zeller, "When Do Changes
  Induce Fixes?", MSR 2005. The Phase 3 case study uses Apache Commons Lang
  (Apache License 2.0), cloned at run time and not included in this repo.
- **Datasets:** `dataset/provided/` is the instructor's dataset, from
  S. P. Reiss's test suite (ICSE 2008; see `dataset/provided/NOTES.txt`).
  Five of our pairs are adapted from Apache Commons Lang, IO and
  Collections (Apache License 2.0); the rest are original.
- **Libraries:** only the Python standard library (`difflib`, `hashlib`,
  `xml.etree`, `argparse`, `subprocess`, among others), plus GNU diff and
  Git when available. Development uses pytest, mypy and pyflakes; the
  figures use matplotlib.
- **AI assistance:** we used an AI coding assistant (Claude) during
  development, for code review, test writing and documentation. The
  `ai_assessment` column of `results/szz/manual_check.csv` was written by
  it and is labelled as preliminary and not human-verified.
