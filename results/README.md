# P4 parameter tuning and evaluation

Run date: 2026-12-11. Starting revision: `520e2da`.

## Outcome

Production defaults are match threshold **0.45**, split cutoff **0.85**,
**k=5**, and content/context weights **0.70/0.30**. The previous settings
were 0.45, 0.85, k=15, and 0.60/0.40. Weights are shared by P2 similarity
and P3 SimHash ranking. Only k and the weights changed numerically.

| Dataset | Total | Correct before | Incorrect before | Accuracy before | Correct after | Incorrect after | Accuracy after |
|---|---:|---:|---:|---:|---:|---:|---:|
| Instructor: selection | 298 | 256 | 42 | 85.9060% | 260 | 38 | 87.2483% |
| Group: held out | 1,642 | 1,619 | 23 | 98.5993% | 1,619 | 23 | 98.5993% |
| Combined: reporting only | 1,940 | 1,875 | 65 | 96.6495% | 1,879 | 61 | 96.8557% |

The gain on the instructor set is **1.3423 percentage points**, or four
additional correct labeled lines. Group accuracy is unchanged. Its error
categories changed from 17 change / 6 spurious / 0 eliminate to 16 / 6 / 1,
so equal aggregate accuracy does not mean identical predictions.

## Selection method

Selection used only `dataset/provided`: 23 XML tests, 28 non-identity version
pairs, and 298 labeled old lines. The group dataset was not evaluated until
the decision was saved in `tuning_selection.json`; its results never selected
or revised the parameters. Combined accuracy was computed only for reporting.
No dataset, ground truth, loader, or scorer was edited.

The fixed search tested 47 distinct configurations:

1. Vary each setting independently with all others at the original defaults.
2. Evaluate the combination of the independently winning values.
3. Starting at the best observed configuration, run one coordinate pass in
   threshold, split cutoff, k, weight order.

Grids:

- Match threshold: 0.30-0.70 inclusive, step 0.05.
- Split cutoff: 0.70-1.00 inclusive, step 0.05.
- Candidate count: 5, 10, 15, 20, 30.
- Content weight: 0.40-0.90 inclusive, step 0.10. Context is 1 minus content.

The search is not an exhaustive joint grid or cross-validation. Adopt the
best overall configuration only when its instructor gain over the original
baseline is at least **1.0 percentage point**; otherwise retain all defaults.
For ties prefer fewer changed defaults, smaller scaled distance from defaults
(k divided by 30), then Settings field order. This policy and the grids were
fixed before the search, as encoded in `scripts/tune.py`.

## Sensitivity for the report

These are baseline one-at-a-time sweeps; their other parameters stay at the
original defaults. Full precision and every trial are in `tuning_trials.csv`.

| Setting | Instructor accuracy range | Span | Interpretation |
|---|---:|---:|---|
| Match threshold | 75.1678%-86.5772% | 11.4094 pp | 0.50 was best alone; thresholds above it degraded accuracy. Its 0.6711 pp gain alone was too small to adopt. |
| Split cutoff | 85.9060%-85.9060% | 0 pp | No accuracy sensitivity over 0.70-1.00 under this scorer; retain 0.85. |
| k | 85.9060%-86.5772% | 0.6711 pp | k=10 was best alone; the final interaction check favored k=5 with 0.70/0.30 weights. |
| Content/context weighting | 83.2215%-86.9128% | 3.6913 pp | 0.70/0.30 was best alone and in the final k=5 sweep. |

The final threshold/cutoff remain at their original values. The joint winners
are best among the configurations actually tested. A three-line gain would
already clear 1 pp on this small 298-label set; these are empirical point
estimates, not a claim of statistical significance. Held-out accuracy did not
improve. Split-cutoff insensitivity does not establish identical split output.

## Scoring and backend

P1's `dataset_loader.py` and P2's `scorer.py` are reused unchanged. All versions
after VERSION 1 are included (BaseTypes includes versions 2-7). Only annotated
old lines are scored. Correct means deletion agrees, or any predicted target
matches NEW or ALT. Split ALT entries therefore do not require recovering all
fragments. Accuracy is 100 * correct / total, micro-averaged over labels.
Incorrect = change + spurious + eliminate.

All runs use **difflib**. GNU diff is unavailable here, so the numbers do not
establish performance with that backend. The existing dataset validator passes
all 25 group tests. With `--provided`, it reports the known FontData and
SaveManager VERSION 1 identity errors (21/23 instructor tests pass validation).
Those identity blocks are excluded from scoring; no annotations were repaired.

## Reproduction and verification

```sh
python3 scripts/tune.py
python3 scripts/tuning_eval.py dataset/provided dataset/new --backend difflib --output results/final.csv
python3 scorer.py dataset/provided dataset/new --backend difflib
python3 -m unittest discover -s tests
```

The tuning runner temporarily applies settings consistently to P2/P3 and the
split detector, restoring globals afterwards. Run it in its own process; the
temporary parameter scope is not thread-safe. Caches store exact existing
preprocessing, candidate ranks, content/context scores, and split-run results.
They do not use answer keys to generate predictions. The tests compare cached
and uncached synthetic runs and check restoration, invalid settings, the 1 pp
rule, and tie handling.

After applying the defaults, the existing production scorer was run separately
without tuning caches. All **53 pair/version rows and both dataset totals**
matched `final.csv` exactly in total/correct/change/spurious/eliminate.
See `production_check.csv` for that independent check. Regenerate it with:

```sh
python3 scorer.py dataset/provided dataset/new --backend difflib > results/production_check.csv
```

(Checked 2026-12-16: the output is byte-identical, and all 55 rows still match
`final.csv` in total/correct/change/spurious/eliminate.)
The full test suite passed at the time. Its current size and status are in
the main README's "Tests" section, not here, so this write-up does not go stale.

## Files and P5 handoff

- `baseline.csv`: per-pair and dataset totals before tuning.
- `final.csv`: per-pair and dataset totals for selected settings.
- `before_after.csv`: dataset and combined totals, labeled before/after.
- `tuning_trials.csv`: all sweep entries, including cached repeated settings;
  `stage=sensitivity, axis=threshold` gives the baseline threshold curve.
  `stage=coordinate, axis=threshold` gives the interaction curve; each row
  includes the other settings, so label it accordingly.
- `tuning_selection.json`: grids, frozen choice, data digests, starting revision,
  and hashes of the executed sources before applying the new default constants.
- `production_check.csv`: output of the unchanged scorer with final defaults
  (regenerate with the command above).

CSV `accuracy` is a percentage (0-100); P2's production CSV calls the same
metric `percent_correct`. `file=TOTAL` rows are aggregates, so exclude them
when summing per-file rows. Keys include XML filename and version to avoid
repeated TEST NAME values. Results are in deterministic dataset/file order.
P5 can use these files for its tables, charts, and error breakdown; those
figures are outside this P4 change.
