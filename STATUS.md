# Project status

Last updated: 2026-12-16. Signatures and conventions are in `INTERFACE.md`.

## Stages

| Stage | File | Owner | Status |
|---|---|---|---|
| P1 preprocessing and diff | `preprocess.py` | Ujwal | Done; recent fixes awaiting owner review |
| P2 similarity | `similarity.py` | Tobi | Done; recent fixes awaiting owner review |
| P3 SimHash candidates | `simhash.py` | Aryan | Done; awaiting review |
| P4 conflict resolution | `resolve.py` | Nand | Implemented; policy and P1-P4 integration tests pass |
| P5 line splits | `split.py` | Nifemi | Done; recent fixes awaiting owner review |
| P5 CLI | `lhdiff.py` | Nifemi | Done; prints the course table (header, one row per old line, -1 for no match) |
| Dataset loader | `dataset_loader.py` | Ujwal | Done |
| Scoring library | `scorer.py` | Tobi | Done |
| Evaluation runner | `scripts/evaluate.py` | Aryan | Done; LHDiff vs plain-diff baseline, CSV/JSON in `results/` |
| Parameter tuning | `scripts/tune.py`, `scripts/tuning_eval.py` | Nand | Done; k=5, weights 0.7/0.3 |
| Report tables and figures | `scripts/make_report_figures.py` | Nifemi | Done; `results/report/` |
| Phase 3 (bonus): bug-introducing changes | `szz.py` | Aryan | Implemented and run on Commons Lang; manual check awaiting the group |

## Tests

```
python -m unittest discover -s tests
```

195 tests run: 2 skipped, 1 expected failure, the rest pass. The skipped tests
need GNU diff. `README.md` has the setup, usage and evaluation instructions.

## Dataset

`dataset/new/` holds our 25 hand-made pairs (5 each of datastruct, rename,
reorder, split and wrap) with 1,642 scored mappings, in the instructor's
format (see `INTERFACE.md`, Dataset format). `dataset/provided/` is the
instructor's dataset and is not edited. Check the ground truth with:

```
python3 scripts/validate_dataset.py              # dataset/new
python3 scripts/validate_dataset.py --provided   # also dataset/provided
```

With `--provided`, `FontData` and `SaveManager` fail because of typos in the
instructor's VERSION 1 (identity) blocks. VERSION 1 is not scored, so these
don't affect evaluation.

P4's 20 tests can also be run separately:

```
python3 -m unittest discover -s tests -p test_resolve.py -v
```

These cover stub-scored conflict policy and real P1-P4 integration, including
the slide 24 fixture with difflib. No third-party dependencies were added.

## Recent changes to review

- P4 tuning: `scripts/tuning_eval.py` (moved from `scripts/evaluate.py` in the merge) and `scripts/tune.py` reuse the existing
  loader/scorer. Selected k=5 and content/context weights 0.70/0.30; retained
  match threshold 0.45 and split cutoff 0.85. Instructor-only search improved
  accuracy from 256/298 to 260/298; held-out group accuracy stayed 1619/1642.
  Trial data, final counts and the before/after report table are in `results/`.
  All runs used difflib; see `INTERFACE.md` for the selection rule and sensitivity.

- `lhdiff.py`: the CLI prints the course's table (a header, then every old
  line with its new line right-aligned, -1 for no match); a split prints its
  first new line, and `--verbose` lists the whole split. `lhdiff.run()` is
  unchanged.
- `scorer.py`: docstrings; a file that fails to load or run is reported and
  skipped instead of stopping the run (exit status 1). Scores are unchanged.
- `dataset_loader.py`: `TestCase.__test__ = False`, so pytest doesn't try to
  collect it.
- `dataset/new/`: converted from per-pair folders with `mapping.txt` to the
  instructor's flat XML format (`split_01/old.java` became `split01_1.java`,
  and so on). The mappings were converted unchanged; a split's first new line
  is `NEW` and the rest are `<ALT>` children. `scripts/validate_dataset.py`
  was rewritten for the XML format.
- `split.py`: a split no longer replaces a better existing match; it can take
  a fragment from a weak P4 match (see `INTERFACE.md`, P5 split rules); and
  it skips runs that provably can't reach the threshold, which made a
  400-line rewrite about 60x faster with the same results.
- `preprocess.py`: checks that `diff` is really GNU diff (macOS ships BSD
  diff) and strips a UTF-8 BOM.
- `similarity.py`: different punctuation-only contexts no longer score 1.0.
- `INTERFACE.md`: diff fallback wording and the P3 entry.

## Phase 3 (bonus)

`szz.py` runs SZZ with LHDiff in place of `git blame` (see `INTERFACE.md`,
"Phase 3", and the README). The results are in `results/szz/`, with the
write-up in `results/szz/summary.md`. To do:

Latest run, after the code-review fixes: on 50 fixes (529 lines), the BIC
(the line's last real edit) agrees with blame on 276 of 512 lines (53.9%).
In 223 of the 236 disagreements, blame stopped at a cosmetic change. The
changes in this round:

- The history is now walked along first parents, and lines that came from
  another branch are followed into it.
- A word swap only counts as a cosmetic rename if the file change makes it
  consistently, and a method swap never does.
- The last real edit is the primary answer.
- The manual-check sample is frozen.
- The cache is written atomically.
- Lines are numbered the way git numbers them.

To do:

- [ ] Group: fill `human_verdict` in `results/szz/manual_check.csv` (25
      rows, redrawn for this run). `claude_assessment` is a preliminary AI
      reading of the primary answer, not ground truth.
- [ ] Update `results/szz/summary.md` with the verified precision.

## Known limitations

- The GNU diff backend has not been re-run since the detection change, because
  the development machine has no GNU diff.
- Short renamed lines are hard for SimHash. In the `if (num1>num2)` test file
  the true match beats `return list;` but ties for 3rd of 5 when every changed
  line is a candidate. It still falls within k = 5; P4 re-scores it.
- On slide 24 with difflib, stage 1 maps old 7 to new 9, so old 8 cannot
  reach its true match. See `INTERFACE.md`.
- Very long lines are slow. Levenshtein (P2, also used by `split.py`) is pure
  Python and its cost grows with the square of the line length: one
  6,900-character line split in two took about 5 s in P4 and 4 s in
  `split.py`. Normal source lines are far shorter. A compiled library such
  as `rapidfuzz` would fix this but would be the first third-party
  dependency.

## To do

Done:

- [x] P1-P5 pipeline and CLI, with the course's output format
- [x] Dataset: 25 pairs in the instructor's XML format, validated
- [x] Dataset loader (`dataset_loader.py`), scoring library (`scorer.py`)
      and evaluation runner (`scripts/evaluate.py`)
- [x] README with setup, usage, dataset and evaluation instructions
- [x] P4 parameter tuning on the instructor dataset and held-out group check
      (Nand): k=5, weights 0.7/0.3, threshold 0.45 and split cutoff 0.85 kept
- [x] Report tables and figures (`scripts/make_report_figures.py`, Nifemi)
- [x] End-to-end run on the slide examples and `dataset/new` (all 5 split
      pairs fully correct with difflib; slide 24 has the brace issue above)

Left:

- [ ] Decide the blank-line policy: two blank lines score at least 0.7, so
      blank lines pair up by context alone (group); tuning did not change it
- [ ] Optional: merge detection, the mirror of split detection (Nifemi)
- [ ] Optional: let stage 4 revisit diff matches of lone `}` and blank
      lines, which reordered code can pin to the wrong place
- [ ] Optional: add a merge pair and a multi-version pair to the dataset
- [ ] Run the GNU diff backend once on Linux (Ujwal); tuning used difflib only
- [ ] Ujwal, Tobi and Nifemi review the recent changes to their modules
- [ ] Write the report and make the team slide (group)
