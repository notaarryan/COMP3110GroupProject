# Project status

Last updated: 2026-12-11. Signatures and conventions are in `INTERFACE.md`.

## Stages

| Stage | File | Owner | Status |
|---|---|---|---|
| P1 preprocessing and diff | `preprocess.py` | Ujwal | Done; recent fixes awaiting owner review |
| P2 similarity | `similarity.py` | Tobi | Done; recent fixes awaiting owner review |
| P3 SimHash candidates | `simhash.py` | Aryan | Done; awaiting review |
| P4 conflict resolution | `resolve.py` | Nand | Implemented; policy and P1-P4 integration tests pass |
| P5 line splits | `split.py` | Nifemi | Done; recent fixes awaiting owner review |
| P5 CLI | `lhdiff.py` | Nifemi | Done |

## Tests

```
python -m unittest discover -s tests
```

140 tests run: 2 skipped, 1 expected failure, the rest pass. The skipped tests
need GNU diff.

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

- P4 tuning: `scripts/evaluate.py` and `scripts/tune.py` reuse the existing
  loader/scorer. Selected k=5 and content/context weights 0.70/0.30; retained
  match threshold 0.45 and split cutoff 0.85. Instructor-only search improved
  accuracy from 256/298 to 260/298; held-out group accuracy stayed 1619/1642.
  Trial data, final counts and the before/after report table are in `results/`.
  All runs used difflib; see `INTERFACE.md` for the selection rule and sensitivity.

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

## Known limitations

- The GNU diff backend has not been re-run since the detection change, because
  the development machine has no GNU diff.
- Short renamed lines are hard for SimHash. In the `if (num1>num2)` test file
  the true match beats `return list;` but ties for 3rd of 5 when every changed
  line is a candidate. It still falls within k = 15; P4 re-scores it.
- On slide 24 with difflib, stage 1 maps old 7 to new 9, so old 8 cannot
  reach its true match. See `INTERFACE.md`.
- Very long lines are slow. Levenshtein (P2, also used by `split.py`) is pure
  Python and its cost grows with the square of the line length: one
  6,900-character line split in two took about 5 s in P4 and 4 s in
  `split.py`. Normal source lines are far shorter. A compiled library such
  as `rapidfuzz` would fix this but would be the first third-party
  dependency.

## To do

- [x] Evaluation scorer: P2's `scorer.py` scores all non-identity versions and
      counts predictions matching NEW or ALT as correct.
- [ ] Ujwal and Tobi review the P1 and P2 changes
- [ ] Run the tests on a machine with GNU diff
- [x] P4 parameter tuning on the instructor dataset and held-out group check.
- [ ] Review blank-line semantics (`content_similarity("", "")` is 1.0);
      tuning did not change this policy.
- [x] P5: line splits and CLI
- [x] End-to-end run on the slide examples and `dataset/new` (all 5 split
      pairs fully correct with difflib; slide 24 has the brace issue above)
- [ ] Nifemi reviews the `split.py` changes
