# Project status

Last updated: 2026-12-01. Signatures and conventions are in `INTERFACE.md`.

## Stages

| Stage | File | Owner | Status |
|---|---|---|---|
| P1 preprocessing and diff | `preprocess.py` | Ujwal | Done; recent fixes awaiting owner review |
| P2 similarity | `similarity.py` | Tobi | Done; recent fixes awaiting owner review |
| P3 SimHash candidates | `simhash.py` | Aryan | Done; awaiting review |
| P4 conflict resolution | `resolve.py` | Nand | Implemented; policy and P1-P4 integration tests pass |
| P5 line splits | `split.py` | Nifemi | Not in repo yet |
| P5 CLI | `lhdiff.py` | Nifemi | Not in repo yet |

## Tests

```
python -m unittest discover -s tests
```

94 tests run: 2 skipped, 1 expected failure, the rest pass. The skipped tests
need GNU diff.

P4's 20 tests can also be run separately:

```
python3 -m unittest discover -s tests -p test_resolve.py -v
```

These cover stub-scored conflict policy and real P1-P4 integration, including
the slide 24 fixture with difflib. No third-party dependencies were added.

## Recent changes to review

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

## To do

- [ ] Ujwal and Tobi review the P1 and P2 changes
- [ ] Run the tests on a machine with GNU diff
- [ ] Agree on the threshold; P4 requires an explicit caller value.
      Blank lines currently retain P2's scoring (`content_similarity("", "")`
      is 1.0); changing that policy requires a group decision.
- [ ] P5: line splits and CLI
- [ ] End-to-end run on the slide examples
