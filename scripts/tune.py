#!/usr/bin/env python3
"""Tune on instructor labels only, freeze the choice, then check group data.

The fixed search is baseline one-at-a-time sweeps, their joint winner, then
one coordinate pass. It is not an exhaustive joint grid or cross-validation.
Keep production defaults if the best instructor gain is below 1 percentage
point. All trial accuracies and final per-file scores are saved for P5.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from tuning_eval import Evaluator, ROOT, Row, Settings, write_csv

Trial = tuple[Settings, Row]   # a configuration and its TOTAL row

# Fixed pre-search values; never derive the search or decision from group data.
BASELINE = Settings(0.45, 0.85, 15, 0.6)
GRIDS: dict[str, list[Any]] = {
    'threshold': [0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70],
    'split_cutoff': [0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 1.0],
    'k': [5, 10, 15, 20, 30],
    'content_weight': [0.4, 0.5, 0.6, 0.7, 0.8, 0.9],
}
MIN_GAIN_PP = 1.0


def preference(settings: Settings) -> tuple[Any, ...]:
    """Tie policy: fewer default changes, smaller distance, then field order."""
    values, base = asdict(settings), asdict(BASELINE)
    return (sum(values[key] != base[key] for key in values),
            sum(abs(values[key] - base[key]) / (30 if key == 'k' else 1) for key in values),
            tuple(values.values()))


def best(trials: list[Trial]) -> Trial:
    """The trial with the most correct lines; ties broken by `preference`."""
    return min(trials, key=lambda trial: (-trial[1]['correct'], preference(trial[0])))


def select(trials: list[Trial]) -> tuple[Settings, Settings, float]:
    """(selected, best candidate, its gain in pp): keep the baseline below MIN_GAIN_PP."""
    candidate, score = best(trials)
    baseline_score = next(score for settings, score in trials if settings == BASELINE)
    gain = score['accuracy'] - baseline_score['accuracy']
    return (candidate if gain >= MIN_GAIN_PP else BASELINE), candidate, gain


def data_digest(root: Path) -> str:
    """SHA-256 over every file under `root` (paths and bytes), for provenance."""
    digest = hashlib.sha256()
    for path in sorted(Path(root).rglob('*')):
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(b'\0')
            digest.update(path.read_bytes())
    return digest.hexdigest()


def main() -> None:
    """Run the fixed search, freeze the choice, then score the held-out set."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provided', type=Path, default=Path('dataset/provided'))
    parser.add_argument('--group', type=Path, default=Path('dataset/new'))
    parser.add_argument('--output', type=Path, default=Path('results'))
    parser.add_argument('--backend', choices=['gnu', 'difflib'], default='difflib')
    args = parser.parse_args()
    if args.provided.resolve() == args.group.resolve():
        parser.error('selection and held-out evaluation datasets must differ')
    args.output.mkdir(parents=True, exist_ok=True)
    engine = Evaluator(args.backend, max_k=max(GRIDS['k']))
    measured: dict[Settings, list[Row]] = {}
    runs: list[Row] = []
    trials: list[Trial] = []

    def run(settings: Settings, stage: str, axis: str) -> Row:
        """Score `settings` once (cached), record the trial and return its TOTAL row."""
        if settings not in measured:
            rows = engine.evaluate(args.provided, settings)
            measured[settings] = rows
            trials.append((settings, rows[-1]))
        total = measured[settings][-1]
        runs.append(dict(stage=stage, axis=axis, **total))
        write_csv(args.output / 'tuning_trials.csv', runs)
        print(f"{stage}/{axis}: {asdict(settings)} -> "
              f"{total['correct']}/{total['total']} ({total['accuracy']:.4f}%)", flush=True)
        return total

    run(BASELINE, 'baseline', 'all')
    joint = BASELINE
    for axis, values in GRIDS.items():
        axis_trials = [(replace(BASELINE, **{axis: value}),
                        run(replace(BASELINE, **{axis: value}), 'sensitivity', axis))
                       for value in values]
        winner, _ = best(axis_trials)
        joint = replace(joint, **{axis: getattr(winner, axis)})
    run(joint, 'joint', 'all')
    current, _ = best(trials)
    for axis, values in GRIDS.items():
        anchor = current
        options = [(replace(anchor, **{axis: value}),
                    run(replace(anchor, **{axis: value}), 'coordinate', axis))
                   for value in values]
        current, _ = best(options)

    selected, candidate, gain = select(trials)
    manifest = {
        'baseline': asdict(BASELINE), 'best_candidate': asdict(candidate),
        'selected': asdict(selected), 'candidate_gain_percentage_points': gain,
        'minimum_gain_percentage_points': MIN_GAIN_PP, 'backend': args.backend,
        'selection_dataset': str(args.provided), 'held_out_dataset': str(args.group),
        'grids': GRIDS, 'unique_configurations': len(measured),
        'search': 'baseline OFAT sweeps; joint axis winners; one coordinate pass',
        'tie_policy': 'fewest changes from defaults; smallest scaled distance; field order',
        'metric': 'micro accuracy on XML-labeled old lines; any predicted NEW/ALT overlap counts',
        'scored_versions': 'all versions >= 2; VERSION 1 excluded',
        'code_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'scorer_source': 'origin/p2-scorer commit 2042ba4 (copied unchanged)',
        'selection_data_sha256': data_digest(args.provided),
        'source_sha256': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                          for name in ['scorer.py', 'dataset_loader.py', 'lhdiff.py',
                                       'resolve.py', 'split.py', 'simhash.py', 'similarity.py',
                                       'scripts/tuning_eval.py', 'scripts/tune.py']},
        'group_labels_used_for_selection': False,
    }
    # Persist the frozen decision BEFORE opening/evaluating the group dataset.
    (args.output / 'tuning_selection.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(f'Selection frozen: {asdict(selected)}; now checking held-out group data.', flush=True)
    baseline_rows = measured[BASELINE] + engine.evaluate(args.group, BASELINE)
    final_rows = measured[selected] + engine.evaluate(args.group, selected)
    write_csv(args.output / 'baseline.csv', baseline_rows)
    write_csv(args.output / 'final.csv', final_rows)
    comparison: list[Row] = []
    for phase, rows in [('before', baseline_rows), ('after', final_rows)]:
        totals = [row for row in rows if row['file'] == 'TOTAL']
        comparison.extend(dict(phase=phase, **row) for row in totals)
        combined = dict(totals[0], dataset='combined')
        for key in ['total', 'correct', 'incorrect', 'change', 'spurious', 'eliminate']:
            combined[key] = sum(row[key] for row in totals)
        combined['accuracy'] = 100 * combined['correct'] / combined['total']
        comparison.append(dict(phase=phase, **combined))
    write_csv(args.output / 'before_after.csv', comparison)
    manifest['held_out_data_sha256'] = data_digest(args.group)
    (args.output / 'tuning_selection.json').write_text(json.dumps(manifest, indent=2) + '\n')
    for row in comparison:
        print(f"{row['phase']} {row['dataset']}: {row['correct']}/{row['total']} "
              f"({row['accuracy']:.4f}%)", flush=True)


if __name__ == '__main__':
    main()
