#!/usr/bin/env python3
"""Reproducible parameterized evaluation using P1's loader and P2's scorer.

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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import similarity
import simhash
import split
from dataset_loader import evaluation_pairs, load_dataset
from lhdiff import DEFAULT_THRESHOLD
from preprocess import preprocess
from resolve import resolve
from scorer import Score, score_mapping


@dataclass(frozen=True)
class Settings:
    threshold: float = DEFAULT_THRESHOLD
    split_cutoff: float = split.SPLIT_THRESHOLD
    k: int = simhash.DEFAULT_K
    content_weight: float = similarity.CONTENT_WEIGHT

    def __post_init__(self):
        for name in ('threshold', 'split_cutoff', 'content_weight'):
            value = getattr(self, name)
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f'{name} must be finite and in [0, 1]')
        if self.split_cutoff == 0:
            raise ValueError('split_cutoff must be greater than zero')
        if isinstance(self.k, bool) or not isinstance(self.k, int) or self.k < 1:
            raise ValueError('k must be a positive integer')


@contextmanager
def parameters(settings):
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
    def __init__(self, backend='difflib', max_k=30, cache=True):
        self.backend = backend
        self.max_k = max_k
        self.cache = cache
        self.prepared = {}
        self.candidates = {}
        self.best_runs = lru_cache(maxsize=8192)(self._best_run)
        self.content = lru_cache(maxsize=100000)(similarity.content_similarity)
        self.context = lru_cache(maxsize=50000)(similarity.context_similarity)
        self.original_best_run = split._best_run

    def prepare(self, root):
        key = str(Path(root))
        if key not in self.prepared:
            self.prepared[key] = [
                (f'{test.xml_path.relative_to(root).as_posix()}:v{pair.version}', pair,
                 preprocess(str(pair.old_path), str(pair.new_path), backend=self.backend))
                for test in load_dataset(root) for pair in evaluation_pairs(test)]
            if not self.prepared[key]:
                raise ValueError(f'{root}: no scored pairs')
        return self.prepared[key]

    def _best_run(self, dataset, index, target, allowed, cutoff):
        result = self.prepared[dataset][index][2]
        new = [split._squash(line) for line in result.new.normalized]
        return self.original_best_run(target, set(allowed), new)

    def evaluate(self, root, settings):
        root = Path(root)
        dataset = str(root)
        prepared = self.prepare(root)
        rows = []
        total = Score()
        old_content, old_context = similarity.content_similarity, similarity.context_similarity
        old_split_content, old_best = split.content_similarity, split._best_run
        try:
            if self.cache:
                similarity.content_similarity = self.content
                similarity.context_similarity = self.context
                split.content_similarity = self.content
            with parameters(settings):
                for index, (key, pair, result) in enumerate(prepared):
                    cache_key = (dataset, index, settings.content_weight, max(self.max_k, settings.k))
                    if self.cache:
                        if cache_key not in self.candidates:
                            self.candidates[cache_key] = simhash.candidate_sets(result, k=cache_key[-1])
                        candidates = {old: targets[:settings.k]
                                      for old, targets in self.candidates[cache_key].items()}
                        split._best_run = lambda target, allowed, new: self.best_runs(
                            dataset, index, target, tuple(sorted(allowed)), settings.split_cutoff)
                    else:
                        candidates = simhash.candidate_sets(result, k=settings.k)
                    mapping = resolve(result, candidates, threshold=settings.threshold)
                    prediction = split.detect_splits(result, mapping)
                    score = score_mapping(pair.expected, prediction)
                    total += score
                    rows.append(self.row(dataset, key, score, settings))
        finally:
            similarity.content_similarity, similarity.context_similarity = old_content, old_context
            split.content_similarity, split._best_run = old_split_content, old_best
        rows.append(self.row(dataset, 'TOTAL', total, settings))
        return rows

    def row(self, dataset, pair, score, settings):
        return dict(dataset=dataset, file=pair, total=score.total,
                    correct=score.correct, incorrect=score.total - score.correct,
                    change=score.change, spurious=score.spurious, eliminate=score.eliminate,
                    accuracy=score.percent_correct, backend=self.backend, **asdict(settings))


def write_csv(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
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
