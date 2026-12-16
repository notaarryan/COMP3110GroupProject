#!/usr/bin/env python3
"""Parameterized, cached evaluation for the Phase 2 tuning search.

`scripts/tune.py` uses this to score many settings quickly, and
`scripts/make_report_figures.py` and `scripts/ablation.py` reuse its
`Settings` and `parameters()` override. It scores with the same loader
(`dataset_loader.py`) and scorer (`scorer.score_mapping`) as
`scripts/evaluate.py`, which stays the runner for the report numbers (it adds
the baseline, crash handling and the changed-lines metric); the two agree
exactly on every pair (compare results/final.csv with
results/production_check.csv; see results/README.md).

Only labeled lines in VERSION 2 and higher are scored. Settings are applied
temporarily to the existing algorithms, then restored; run this CLI in its
own process (the temporary module settings are not thread-safe).
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterator

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import similarity
import simhash
import split
from dataset_loader import evaluation_pairs, load_dataset
from lhdiff import DEFAULT_THRESHOLD
from dataset_loader import EvalPair
from preprocess import DiffResult, preprocess
from resolve import resolve
from scorer import Score, score_mapping


Row = dict[str, Any]   # one CSV row: dataset, file, counts, accuracy and settings


@dataclass(frozen=True)
class Settings:
    """One configuration of the four tuned parameters (defaults: the code's)."""
    threshold: float = DEFAULT_THRESHOLD
    split_cutoff: float = split.SPLIT_THRESHOLD
    k: int = simhash.DEFAULT_K
    content_weight: float = similarity.CONTENT_WEIGHT

    def __post_init__(self) -> None:
        for name in ('threshold', 'split_cutoff', 'content_weight'):
            value = getattr(self, name)
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f'{name} must be finite and in [0, 1]')
        if self.split_cutoff == 0:
            raise ValueError('split_cutoff must be greater than zero')
        if isinstance(self.k, bool) or not isinstance(self.k, int) or self.k < 1:
            raise ValueError('k must be a positive integer')


@contextmanager
def parameters(settings: Settings) -> Iterator[None]:
    """Apply weights consistently to P2 and P3, restoring all globals on error."""
    changes = [(similarity, 'CONTENT_WEIGHT', settings.content_weight),
               (similarity, 'CONTEXT_WEIGHT', round(1 - settings.content_weight, 10)),
               (simhash, 'CONTENT_WEIGHT', settings.content_weight),
               (simhash, 'CONTEXT_WEIGHT', round(1 - settings.content_weight, 10)),
               (split, 'SPLIT_THRESHOLD', settings.split_cutoff)]
    previous = [(module, name, getattr(module, name)) for module, name, _ in changes]
    try:
        for module, name, value in changes:
            setattr(module, name, value)
        yield
    finally:
        for module, name, value in previous:
            setattr(module, name, value)


class Evaluator:
    """Cache exact, parameter-independent computations across sweep runs.

    Cached values are computed by the existing project functions. No answer
    keys participate in candidate generation or prediction. Results preserve
    one row per dataset/pair/version, with a micro-averaged TOTAL row.
    """
    def __init__(self, backend: str = 'difflib', max_k: int = 30, cache: bool = True) -> None:
        self.backend = backend
        self.max_k = max_k
        self.cache = cache
        self.prepared: dict[str, list[tuple[str, EvalPair, DiffResult]]] = {}
        self.candidates: dict[tuple[str, int, float, int], dict[int, list[int]]] = {}
        self.best_runs = lru_cache(maxsize=8192)(self._best_run)
        self.content = lru_cache(maxsize=100000)(similarity.content_similarity)
        self.context = lru_cache(maxsize=50000)(similarity.context_similarity)
        self.original_best_run = split._best_run

    def prepare(self, root: Path | str) -> list[tuple[str, EvalPair, DiffResult]]:
        """Load and preprocess every scored pair under `root` (cached)."""
        key = str(Path(root))
        if key not in self.prepared:
            self.prepared[key] = [
                (f'{test.xml_path.relative_to(root).as_posix()}:v{pair.version}', pair,
                 preprocess(str(pair.old_path), str(pair.new_path), backend=self.backend))
                for test in load_dataset(root) for pair in evaluation_pairs(test)]
            if not self.prepared[key]:
                raise ValueError(f'{root}: no scored pairs')
        return self.prepared[key]

    def _best_run(self, dataset: str, index: int, target: str, allowed: tuple[int, ...],
                  cutoff: float) -> Any:
        result = self.prepared[dataset][index][2]
        new = [split._squash(line) for line in result.new.normalized]
        return self.original_best_run(target, set(allowed), new)

    def evaluate(self, root: Path | str, settings: Settings) -> list[Row]:
        """Score `settings` on every pair under `root`; the last row is TOTAL."""
        root = Path(root)
        dataset = str(root)
        prepared = self.prepare(root)
        rows: list[Row] = []
        total = Score()
        old_content, old_context = similarity.content_similarity, similarity.context_similarity
        # split.py imports content_similarity by name, so it is patched there too.
        old_split_content: Callable[..., float] = getattr(split, 'content_similarity')
        old_best: Callable[..., Any] = split._best_run
        try:
            if self.cache:
                similarity.content_similarity = self.content
                similarity.context_similarity = self.context
                setattr(split, 'content_similarity', self.content)
            with parameters(settings):
                for index, (key, pair, result) in enumerate(prepared):
                    cache_key = (dataset, index, settings.content_weight, max(self.max_k, settings.k))
                    if self.cache:
                        if cache_key not in self.candidates:
                            self.candidates[cache_key] = simhash.candidate_sets(result, k=cache_key[-1])
                        candidates = {old: targets[:settings.k]
                                      for old, targets in self.candidates[cache_key].items()}
                        setattr(split, '_best_run', lambda target, allowed, new: self.best_runs(
                            dataset, index, target, tuple(sorted(allowed)),
                            settings.split_cutoff))
                    else:
                        candidates = simhash.candidate_sets(result, k=settings.k)
                    mapping = resolve(result, candidates, threshold=settings.threshold)
                    prediction = split.detect_splits(result, mapping)
                    score = score_mapping(pair.expected, prediction)
                    total += score
                    rows.append(self.row(dataset, key, score, settings))
        finally:
            similarity.content_similarity, similarity.context_similarity = old_content, old_context
            setattr(split, 'content_similarity', old_split_content)
            setattr(split, '_best_run', old_best)
        rows.append(self.row(dataset, 'TOTAL', total, settings))
        return rows

    def row(self, dataset: str, pair: str, score: Score, settings: Settings) -> Row:
        """One CSV row for a pair (or TOTAL)."""
        return dict(dataset=dataset, file=pair, total=score.total,
                    correct=score.correct, incorrect=score.total - score.correct,
                    change=score.change, spurious=score.spurious, eliminate=score.eliminate,
                    accuracy=score.percent_correct, backend=self.backend, **asdict(settings))


def write_csv(path: Path | str, rows: list[Row]) -> None:
    """Write `rows` to `path` as CSV, creating the folder if needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Score the given settings on the datasets and write the CSV."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', nargs='+', type=Path)
    parser.add_argument('--threshold', type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument('--split-cutoff', type=float, default=split.SPLIT_THRESHOLD)
    parser.add_argument('-k', type=int, default=simhash.DEFAULT_K)
    parser.add_argument('--content-weight', type=float, default=similarity.CONTENT_WEIGHT)
    parser.add_argument('--backend', choices=['auto', 'gnu', 'difflib'], default='difflib')
    parser.add_argument('--output', type=Path, default=ROOT / 'results/final.csv')
    args = parser.parse_args()
    try:
        settings = Settings(args.threshold, args.split_cutoff, args.k, args.content_weight)
        engine = Evaluator(args.backend, max_k=args.k)
        rows = [row for dataset in args.dataset for row in engine.evaluate(dataset, settings)]
        write_csv(args.output, rows)
        for row in rows:
            if row['file'] == 'TOTAL':
                print(f"{row['dataset']}: {row['correct']}/{row['total']} ({row['accuracy']:.4f}%)")
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
